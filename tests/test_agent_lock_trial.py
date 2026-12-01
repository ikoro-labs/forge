"""F-0004 T1: trial locks persist until their owner or explicit recovery releases them."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from typing import IO
from unittest import mock

import support  # noqa: F401
from agent_lock import (
    LockHeld,
    claim,
    claim_trial,
    lock_path,
    main,
    occupied,
    parse,
    recover_trial,
    release,
    release_trial,
    status,
    zones_held,
)
from dispatch import Dispatcher

HOOKS = Path(__file__).resolve().parents[1] / "plugins" / "forge" / "hooks"


class TrialLock(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name)
        self.project = self.home / "repo"
        (self.project / ".git").mkdir(parents=True)
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in [key for key in os.environ if key.startswith(("CLAUDE_", "GIT_"))]:
            del os.environ[name]
        os.environ.update(HOME=str(self.home), USERPROFILE=str(self.home))

    def test_trial_lock_blocks_dispatch_claim_even_when_owner_is_dead(self) -> None:
        path = claim_trial(self.project, "470", "attempt-1", 99999999, "forge-codex-trial", ("hooks",))
        before = path.read_bytes()
        with self.assertRaises(LockHeld):
            claim(self.project, "470", os.getpid(), "forge-dispatch-470")
        self.assertEqual(path.read_bytes(), before)

    def test_unreadable_existing_lock_blocks_trial_claim(self) -> None:
        path = lock_path(self.project, "470")
        path.parent.mkdir(parents=True)
        path.write_text("{broken", encoding="utf-8")
        with self.assertRaises(LockHeld):
            claim_trial(self.project, "470", "attempt-2", os.getpid(), "forge-codex-trial")

    def test_concurrent_trial_claims_have_exactly_one_holder(self) -> None:
        script = textwrap.dedent(
            f"""
            import os, sys
            sys.path.insert(0, {str(HOOKS)!r})
            import agent_lock
            print("ready", flush=True)
            sys.stdin.readline()
            try:
                agent_lock.claim_trial(agent_lock.Path({str(self.project)!r}), "470", sys.argv[1], os.getpid(), "forge-codex-trial")
                print("won", flush=True)
            except agent_lock.LockHeld:
                print("held", flush=True)
            """
        )
        env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home)}
        racers = [
            subprocess.Popen([sys.executable, "-c", script, attempt], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            for attempt in ("attempt-1", "attempt-2")
        ]
        try:
            outputs: list[IO[str]] = []
            inputs: list[IO[str]] = []
            for racer in racers:
                if racer.stdout is None or racer.stdin is None:
                    self.fail("the race processes' pipes are not open")
                outputs.append(racer.stdout)
                inputs.append(racer.stdin)
                self.assertEqual(racer.stdout.readline().strip(), "ready")
            for input_stream in inputs:
                input_stream.write("go\n")
                input_stream.flush()
            results = [output.readline().strip() for output in outputs]
            for racer in racers:
                racer.wait(timeout=60)
            self.assertCountEqual(results, ["won", "held"])
        finally:
            for racer in racers:
                if racer.poll() is None:
                    racer.kill()
                    racer.wait()

    def test_trial_lock_counts_as_a_slot_and_holds_its_zones_after_owner_dies(self) -> None:
        claim_trial(self.project, "470", "attempt-1", 99999999, "forge-codex-trial", ("hooks", "tests"))
        self.assertEqual(occupied(self.project), 1)
        self.assertEqual(zones_held(self.project), {"hooks", "tests"})

    def test_trial_with_unreadable_pid_blocks_another_ticket_in_its_zone_with_a_free_slot(self) -> None:
        path = lock_path(self.project, "470")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({
            "ticket": "470", "pid": "bad", "kind": "trial", "attempt": "attempt-1", "zones": ["hooks"],
        }), encoding="utf-8")
        self.assertEqual(occupied(self.project), 1)
        with self.assertRaisesRegex(LockHeld, "unreadable trial metadata"):
            zones_held(self.project)
        dispatcher = Dispatcher(self.project, {}, mock.Mock(cap=2), mock.Mock(), mock.Mock(), mock.Mock())
        with mock.patch.object(dispatcher, "command", return_value=None) as command:
            self.assertFalse(dispatcher.start(471, {"number": 471, "labels": [{"name": "zone:hooks"}]}, None))
        command.assert_not_called()
        self.assertTrue(path.exists())

    def test_only_matching_attempt_releases_and_generic_release_cannot_remove_trial(self) -> None:
        claim_trial(self.project, "470", "attempt-1", os.getpid(), "forge-codex-trial")
        self.assertFalse(release(self.project, "470"))
        self.assertFalse(release_trial(self.project, "470", "attempt-2"))
        self.assertTrue(lock_path(self.project, "470").exists())
        self.assertTrue(release_trial(self.project, "470", "attempt-1"))
        self.assertFalse(lock_path(self.project, "470").exists())

    def test_generic_release_preserves_an_unreadable_lock(self) -> None:
        path = lock_path(self.project, "470")
        path.parent.mkdir(parents=True)
        path.write_text("{broken", encoding="utf-8")
        self.assertFalse(release(self.project, "470"))
        self.assertTrue(path.exists())

    def test_release_recovers_after_an_interrupted_mutex_write(self) -> None:
        path = claim(self.project, "470", os.getpid(), "forge-dispatch-470")
        key = hashlib.blake2b(path.read_bytes(), digest_size=8).hexdigest()
        mutex = path.with_name(f"{path.name}.takeover-{key}-0")
        mutex.write_bytes(b"")
        self.assertTrue(release(self.project, "470"))
        self.assertFalse(path.exists())

    def test_release_command_reports_a_lock_it_could_not_remove(self) -> None:
        path = claim(self.project, "470", os.getpid(), "forge-dispatch-470")
        key = hashlib.blake2b(path.read_bytes(), digest_size=8).hexdigest()
        mutex = path.with_name(f"{path.name}.takeover-{key}-0")
        mutex.write_text(json.dumps({"ticket": "takeover", "pid": os.getpid()}), encoding="utf-8")
        with mock.patch("agent_lock.handoff_header.main_checkout", return_value=str(self.project)), \
             mock.patch("agent_lock.handoff_header.calling_session", return_value={os.getpid()}), \
             mock.patch("builtins.print") as output:
            code = main(["release", str(self.project), "470"])
        self.assertEqual(code, 1)
        output.assert_called_once_with("VERROU: ticket #470 lock was not released")
        self.assertTrue(path.exists())

    def test_release_review_command_reports_a_turn_it_could_not_remove(self) -> None:
        path = claim(self.project, "review", os.getpid(), "forge-qc")
        key = hashlib.blake2b(path.read_bytes(), digest_size=8).hexdigest()
        mutex = path.with_name(f"{path.name}.takeover-{key}-0")
        mutex.write_text(json.dumps({"ticket": "takeover", "pid": os.getpid()}), encoding="utf-8")
        with mock.patch("agent_lock.session_pid", return_value=os.getpid()), \
             mock.patch("agent_lock.handoff_header.main_checkout_path", return_value=str(self.project)), \
             mock.patch("builtins.print") as output:
            code = main(["release-review", str(self.project)])
        self.assertEqual(code, 1)
        output.assert_called_once_with("RELECTURE: review turn was not released")
        self.assertTrue(path.exists())

    def test_generic_release_preserves_a_trial_that_replaces_the_checked_dispatch_lock(self) -> None:
        path = claim(self.project, "470", os.getpid(), "forge-dispatch-470")
        original_parse = parse
        replaced = False

        def swap_after_parse(raw: bytes):
            nonlocal replaced
            lock = original_parse(raw)
            if not replaced:
                replaced = True
                replacement = path.with_name("replacement.json")
                replacement.write_text(json.dumps({
                    "ticket": "470", "pid": os.getpid(), "start": "", "name": "trial",
                    "kind": "trial", "attempt": "attempt-2", "zones": ["hooks"],
                }), encoding="utf-8")
                os.replace(replacement, path)
            return lock

        with mock.patch("agent_lock.parse", side_effect=swap_after_parse):
            self.assertFalse(release(self.project, "470"))
        remaining = original_parse(path.read_bytes())
        assert remaining is not None
        self.assertEqual(remaining.attempt, "attempt-2")

    def test_trial_release_preserves_a_new_attempt_that_replaces_the_checked_lock(self) -> None:
        path = claim_trial(self.project, "470", "attempt-1", os.getpid(), "forge-codex-trial")
        original_parse = parse
        replaced = False

        def swap_after_parse(raw: bytes):
            nonlocal replaced
            lock = original_parse(raw)
            if not replaced:
                replaced = True
                replacement = path.with_name("replacement.json")
                replacement.write_text(json.dumps({
                    "ticket": "470", "pid": os.getpid(), "start": "", "name": "trial",
                    "kind": "trial", "attempt": "attempt-2", "zones": ["tests"],
                }), encoding="utf-8")
                os.replace(replacement, path)
            return lock

        with mock.patch("agent_lock.parse", side_effect=swap_after_parse):
            self.assertFalse(release_trial(self.project, "470", "attempt-1"))
        remaining = original_parse(path.read_bytes())
        assert remaining is not None
        self.assertEqual(remaining.attempt, "attempt-2")

    def test_invalid_trial_metadata_blocks_claim_and_reports_unreadable(self) -> None:
        path = lock_path(self.project, "470")
        path.parent.mkdir(parents=True)
        for invalid in (
            {"attempt": "attempt-1", "zones": ["hooks"]},
            {"kind": "dispatch", "attempt": "attempt-1", "zones": ["hooks"]},
            {"kind": "other", "zones": ["hooks"]},
            {"kind": "other", "attempt": "attempt-1", "zones": ["hooks"]},
            {"kind": "trial", "attempt": "attempt-1", "zones": "hooks"},
            {"kind": "trial", "attempt": "attempt-1", "zones": ["hooks", 7]},
        ):
            with self.subTest(invalid=invalid):
                path.write_text(json.dumps({"ticket": "470", "pid": 99999999, "start": "", "name": "trial",
                                            **invalid}), encoding="utf-8")
                before = path.read_bytes()
                self.assertEqual(status(self.project, "470"), "unreadable")
                self.assertEqual(occupied(self.project), 1)
                with self.assertRaisesRegex(LockHeld, "unreadable trial metadata"):
                    zones_held(self.project)
                dispatcher = Dispatcher(self.project, {}, mock.Mock(cap=2), mock.Mock(), mock.Mock(), mock.Mock())
                with mock.patch.object(dispatcher, "command", return_value=None) as command:
                    self.assertFalse(dispatcher.start(471, {"number": 471, "labels": []}, None))
                command.assert_not_called()
                with self.assertRaises(LockHeld):
                    claim(self.project, "470", os.getpid(), "forge-dispatch-470")
                self.assertEqual(path.read_bytes(), before)

    def test_attempt_without_kind_is_unreadable_and_blocks_every_launch(self) -> None:
        path = lock_path(self.project, "470")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({
            "ticket": "470", "pid": 99999999, "start": "", "name": "trial",
            "attempt": "attempt-1", "zones": ["hooks"],
        }), encoding="utf-8")
        before = path.read_bytes()
        self.assertIsNone(parse(before))
        self.assertEqual(status(self.project, "470"), "unreadable")
        self.assertEqual(occupied(self.project), 1)
        with self.assertRaisesRegex(LockHeld, "unreadable trial metadata"):
            zones_held(self.project)
        with self.assertRaises(LockHeld):
            claim(self.project, "470", os.getpid(), "forge-dispatch-470")
        self.assertEqual(path.read_bytes(), before)

    def test_empty_attempt_error_is_in_english(self) -> None:
        with self.assertRaisesRegex(ValueError, "^attempt identifier is empty$"):
            claim_trial(self.project, "470", "", os.getpid(), "forge-codex-trial")

    def test_unreadable_trial_zone_message_is_in_english(self) -> None:
        path = lock_path(self.project, "470")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({
            "ticket": "470", "pid": 99999999, "kind": "trial", "attempt": "attempt-1", "zones": "hooks",
        }), encoding="utf-8")
        dispatcher = Dispatcher(self.project, {}, mock.Mock(cap=2), mock.Mock(), mock.Mock(), mock.Mock())
        with mock.patch("builtins.print") as output:
            self.assertFalse(dispatcher.start(471, {"number": 471, "labels": []}, None))
        output.assert_called_once_with("ZONE: #471 skipped: the lock of ticket #470 has unreadable trial metadata")

    def test_readable_kind_and_attempt_combinations_keep_existing_parsing(self) -> None:
        for metadata, zones, expected_kind, expected_attempt, expected_zones in (
            ({}, "hooks", "dispatch", "", ()),
            ({"kind": "dispatch"}, "hooks", "dispatch", "", ()),
            ({"kind": "trial"}, ["hooks"], "trial", "", ("hooks",)),
            ({"kind": "trial", "attempt": "attempt-1"}, ["hooks"], "trial", "attempt-1", ("hooks",)),
        ):
            with self.subTest(metadata=metadata):
                raw = json.dumps({"ticket": "470", "pid": 99999999, "zones": zones, **metadata}).encode()
                lock = parse(raw)
                assert lock is not None
                self.assertEqual((lock.kind, lock.attempt, lock.zones), (expected_kind, expected_attempt, expected_zones))

    def test_explicit_recovery_removes_only_matching_dead_attempt(self) -> None:
        path = claim_trial(self.project, "470", "attempt-1", 99999999, "forge-codex-trial")
        self.assertFalse(recover_trial(self.project, "470", "attempt-2"))
        self.assertTrue(path.exists())
        self.assertTrue(recover_trial(self.project, "470", "attempt-1"))
        self.assertFalse(path.exists())

    def test_explicit_recovery_refuses_while_trial_owner_is_alive(self) -> None:
        path = claim_trial(self.project, "470", "attempt-1", os.getpid(), "forge-codex-trial")
        self.assertFalse(recover_trial(self.project, "470", "attempt-1"))
        self.assertTrue(path.exists())

    def test_release_trial_refuses_a_pid_other_than_the_owner(self) -> None:
        path = claim_trial(self.project, "470", "attempt-1", os.getpid(), "forge-codex-trial")
        self.assertFalse(release_trial(self.project, "470", "attempt-1", pid=os.getpid() + 1))
        self.assertTrue(path.exists())

    def test_dispatch_does_not_relaunch_or_write_github_for_dead_trial_lock(self) -> None:
        claim_trial(self.project, "470", "attempt-1", 99999999, "forge-codex-trial")
        gh = mock.Mock()
        dispatcher = Dispatcher(self.project, {}, mock.Mock(cap=2), gh, mock.Mock(), mock.Mock())
        item = {"number": 470, "labels": [], "assignees": [{"login": "bot"}]}
        with mock.patch.object(dispatcher, "over", return_value=None), mock.patch.object(dispatcher, "relaunches_of", return_value=0):
            self.assertIsNone(dispatcher.review(item))
        self.assertEqual(gh.call_count, 0)

    def test_dispatch_does_not_remove_worktree_for_dead_trial_lock(self) -> None:
        claim_trial(self.project, "470", "attempt-1", 99999999, "forge-codex-trial")
        tree = self.project / ".claude" / "worktrees" / "forge-dispatch-470"
        tree.mkdir(parents=True)
        (tree / ".git").write_text("gitdir: ../.git/worktrees/forge-dispatch-470\n", encoding="utf-8")
        gh = mock.Mock()
        dispatcher = Dispatcher(self.project, {}, mock.Mock(cap=0), gh, mock.Mock(), mock.Mock())
        with mock.patch.object(dispatcher, "git", side_effect=lambda *args, **kwargs: "origin/main" if args[:2] == ("branch", "-r") else "") as git, mock.patch(
            "dispatch.question_delay.read_item", return_value={"state": "closed"}
        ) as read_item:
            dispatcher.sweep()
        read_item.assert_not_called()
        self.assertTrue(tree.exists())
        self.assertEqual(gh.call_count, 0)
        git.assert_not_called()

    def test_recovery_command_is_not_exposed(self) -> None:
        path = claim_trial(self.project, "470", "attempt-1", 99999999, "forge-codex-trial")
        with mock.patch("handoff_header.main_checkout_path", return_value=str(self.project)):
            self.assertEqual(main(["recover-trial", str(self.project), "470", "attempt-1"]), 2)
        self.assertTrue(path.exists())

    def test_dispatch_dead_lock_keeps_its_existing_takeover_behavior(self) -> None:
        path = lock_path(self.project, "470")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"ticket": "470", "pid": 99999999, "start": "", "name": "old"}), encoding="utf-8")
        claim(self.project, "470", os.getpid(), "forge-dispatch-470")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["name"], "forge-dispatch-470")


if __name__ == "__main__":
    unittest.main()
