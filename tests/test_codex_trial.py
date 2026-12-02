"""One explicit trial owns its lock, cleanup and durable terminal outcome."""

import errno
import json
from unittest import mock

import support  # noqa: F401
from agent_lock import claim_trial, lock_path
from trial.launcher import Adapter, Context, launch
from trial.policy import Refusal
from trial_support import TrialFixture


class TrialLifecycle(TrialFixture):
    def launch(self, adapter=None):
        return launch(self.request, lambda number: self.ticket, lambda tool: "test-version", adapter or Adapter())

    def test_missing_protection_proof_refuses_without_running_an_agent(self) -> None:
        result = self.launch()
        self.assertEqual((result.code, result.record["etat"], result.record["erreur"]), (2, "REFUSE", "PREUVE_ABSENTE"))
        self.assertFalse(lock_path(self.root, "471").exists())

    def test_dead_or_unreadable_ticket_lock_is_preserved(self) -> None:
        path = claim_trial(self.root, "471", "previous-attempt", 99999999, "trial")
        for content, error in ((path.read_bytes(), "VERROU_OCCUPE"), (b"{broken", "VERROU_ILLISIBLE")):
            with self.subTest(error=error):
                path.write_bytes(content)
                result = self.launch()
                self.assertEqual(result.record["erreur"], error)
                self.assertEqual(path.read_bytes(), content)

    def test_taken_slot_or_zone_blocks_before_probes(self) -> None:
        claim_trial(self.root, "470", "other", 99999999, "trial", ("scripts",))
        adapter = mock.Mock(spec=Adapter)
        result = self.launch(adapter)
        self.assertEqual(result.record["erreur"], "VERROU_OCCUPE")
        adapter.probe.assert_not_called()

    def test_record_is_outside_the_agent_worktree_and_contains_no_exception_text(self) -> None:
        adapter = mock.Mock(spec=Adapter)
        adapter.probe.side_effect = RuntimeError("secret-like-exception-text")
        adapter.cleanup.return_value = True
        result = self.launch(adapter)
        self.assertFalse(result.path.is_relative_to(self.worktree))
        self.assertNotIn("secret-like-exception-text", result.path.read_text(encoding="utf-8"))
        self.assertEqual(result.record["erreur"], "ERREUR_INTERNE")

    def test_pause_is_rechecked_after_claim_before_the_agent(self) -> None:
        adapter = mock.Mock(spec=Adapter)
        def pause(context):
            (self.root / ".claude").mkdir()
            (self.root / ".claude/PAUSED").touch()
        adapter.probe.side_effect = pause
        adapter.cleanup.return_value = True
        result = self.launch(adapter)
        self.assertEqual(result.record["erreur"], "PAUSE")
        adapter.execute.assert_not_called()

    def test_terminal_states_codes_and_lock_retention_follow_section_16(self) -> None:
        cases: tuple[tuple[dict[str, str], str, bool, bool, str, int, bool], ...] = (
            ({}, "", True, False, "ECHEC", 3, False),
            ({}, "INTERRUPTION", True, False, "ANNULE", 5, False),
            ({}, "PAUSE", True, False, "ANNULE", 5, False),
            ({}, "AGENT_ECHOUE", True, False, "ECHEC", 3, False),
            ({"commit": "abc"}, "PUSH_ECHOUE", True, False, "PUBLICATION_PARTIELLE", 4, False),
            ({"branche": "inconnu"}, "PUSH_ECHOUE", True, False, "PUBLICATION_PARTIELLE", 4, True),
            ({"pr": "inconnu"}, "PR_ECHOUEE", True, False, "PUBLICATION_PARTIELLE", 4, True),
            ({"pr": "draft-reference"}, "", True, False, "PUBLIE", 0, False),
            ({"pr": "draft-reference"}, "", False, False, "ECHEC", 3, True),
            ({}, "", False, False, "ECHEC", 3, True),
            ({}, "", True, True, "ECHEC", 3, True),
        )
        for effects, error, cleanup, survivors, state, code, held in cases:
            with self.subTest(effects=effects, error=error, cleanup=cleanup, survivors=survivors):
                adapter = mock.Mock(spec=Adapter)
                def execute(context: Context, effects=effects, survivors=survivors, error=error) -> None:
                    context.agent_started = True
                    context.record["effets"].update(effects)
                    context.survivors = survivors
                    if error:
                        context.fail(error)
                adapter.execute.side_effect = execute
                adapter.cleanup.return_value = cleanup
                result = self.launch(adapter)
                self.assertEqual((result.record["etat"], result.code), (state, code))
                self.assertEqual(result.record["verrou_conserve"], held)
                self.assertEqual(lock_path(self.root, "471").exists(), held)
                self.assertEqual(json.loads(result.path.read_text(encoding="utf-8")), result.record)
                if code == 0:
                    self.assertEqual(result.record["erreur"], "")
                if held:
                    # Isolate cases without exercising manual recovery of a real attempt.
                    lock_path(self.root, "471").unlink()

    def test_errors_at_each_stage_keep_the_first_cause_and_failed_stage(self) -> None:
        for stage in ("execution", "gel", "controles", "commit", "push", "pr"):
            with self.subTest(stage=stage):
                adapter = mock.Mock(spec=Adapter)
                def execute(context: Context, stage=stage) -> None:
                    context.agent_started = True
                    context.step(stage)
                    raise Refusal("LIMITE")
                adapter.execute.side_effect = execute
                adapter.cleanup.return_value = False
                result = self.launch(adapter)
                self.assertEqual((result.record["erreur"], result.record["etape"]), ("LIMITE", stage))
                self.assertEqual(result.code, 3)
                lock_path(self.root, "471").unlink()

    def test_interruption_after_launch_is_recorded_and_cleanup_runs_once(self) -> None:
        for interruption in (KeyboardInterrupt, SystemExit):
            with self.subTest(interruption=interruption):
                adapter = mock.Mock(spec=Adapter)
                def execute(context: Context, interruption=interruption) -> None:
                    context.agent_started = True
                    raise interruption()
                adapter.execute.side_effect = execute
                adapter.cleanup.return_value = True
                result = self.launch(adapter)
                self.assertEqual((result.code, result.record["erreur"]), (5, "INTERRUPTION"))
                adapter.cleanup.assert_called_once()

    def test_unwritable_terminal_record_keeps_the_lock_and_never_returns_success(self) -> None:
        adapter = mock.Mock(spec=Adapter)
        adapter.cleanup.return_value = True
        def execute(context: Context) -> None:
            context.agent_started = True
            context.path.unlink()
            context.path.mkdir()
        adapter.execute.side_effect = execute
        with self.assertRaises(OSError):
            self.launch(adapter)
        self.assertTrue(lock_path(self.root, "471").exists())
        result = self.launch()
        self.assertEqual(result.record["erreur"], "VERROU_OCCUPE")

    def test_cleanup_is_attempted_even_when_recording_cleanup_runs_out_of_space(self) -> None:
        for persistent in (False, True):
            with self.subTest(persistent=persistent):
                adapter = mock.Mock(spec=Adapter)
                adapter.cleanup.return_value = True

                def execute(context: Context) -> None:
                    context.agent_started = True
                    context.record["effets"]["pr"] = "draft-reference"

                adapter.execute.side_effect = execute
                save = Context.save
                failed = False

                def disk_full(context: Context, persistent=persistent, save=save) -> None:
                    nonlocal failed
                    if (persistent and failed) or (context.record["etape"] == "nettoyage" and not failed):
                        failed = True
                        raise OSError(errno.ENOSPC, "No space left on device")
                    save(context)

                with mock.patch.object(Context, "save", disk_full):
                    if persistent:
                        with self.assertRaises(OSError) as caught:
                            self.launch(adapter)
                        self.assertEqual(caught.exception.errno, errno.ENOSPC)
                    else:
                        result = self.launch(adapter)
                        self.assertEqual((result.code, result.record["erreur"]), (3, "NETTOYAGE_ECHOUE"))
                self.assertTrue(lock_path(self.root, "471").exists())
                lock_path(self.root, "471").unlink()
                adapter.cleanup.assert_called_once()

    def test_cli_requires_explicit_arguments_and_cannot_select_an_adapter(self) -> None:
        from trial.cli import main

        with self.assertRaises(SystemExit) as missing:
            main([])
        self.assertEqual(missing.exception.code, 2)
        with self.assertRaises(SystemExit):
            main(["--adapter", "arbitrary-module"])

    def test_cli_writes_and_returns_the_refusal_record_without_starting_an_agent(self) -> None:
        from trial.cli import main

        with mock.patch("trial.cli.read_ticket", return_value=self.ticket), \
             mock.patch("trial.cli.access", return_value="test-version"), \
             mock.patch("sys.stdout") as output:
            code = main(["--worktree", str(self.worktree), "--ticket", "471", "--tool", "codex", "--base", self.base,
                         "--repo", "example/project"])
        self.assertEqual(code, 2)
        rendered = "".join(call.args[0] for call in output.write.call_args_list)
        record = json.loads(rendered)
        self.assertEqual((record["etat"], record["erreur"]), ("REFUSE", "PREUVE_ABSENTE"))
