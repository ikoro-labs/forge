"""F-0003 A65, RSQ-9 (ikoro-labs/forge#408, ticket 9): one `forge:qc` review at a time per project, by a lock of `agent_lock`.

`agent_lock.py take-review <project> [--wait SECONDS]` and `release-review <project>` run in the session that reviews.
The lock is `review.json` of the project's lock folder, held by the session's pid: a dead session frees it, as a dead
agent frees its ticket. Every test runs under an isolated HOME, without the CLAUDE_ or GIT_ variables of the session.
"""

import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (puts the plugin's hooks and scripts on the import path)
from agent_lock import REVIEW_POLL, LockHeld, locks_dir, main, occupied, session_pid, status
from handoff_header import parent_pid


class Review(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.home, True)
        self.repo = self.home / "demo"
        (self.repo / ".git").mkdir(parents=True)
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in [key for key in os.environ if key.startswith(("CLAUDE_", "GIT_"))]:
            del os.environ[name]
        os.environ.update(HOME=str(self.home), USERPROFILE=str(self.home))
        self.sessions: list[subprocess.Popen[bytes]] = []
        self.addCleanup(self.reap)

    def reap(self) -> None:
        for process in self.sessions:
            process.kill()
            process.wait()

    def session(self) -> int:
        """A live process standing for a session: its pid is the CLAUDE_PID of a command."""
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.sessions.append(process)
        return process.pid

    def run_as(
        self, pid: int | None, *args: str, sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic,
    ) -> tuple[int, str]:  # fmt: skip
        os.environ.pop("CLAUDE_PID", None)
        if pid is not None:
            os.environ["CLAUDE_PID"] = str(pid)
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(list(args), sleep, clock)
        return code, out.getvalue()

    def test_a65_a_second_review_waits_its_turn_and_takes_it_when_the_first_releases(self) -> None:
        """F-0003 A65: the other session is told who holds the turn, exit 1, and nothing of the holder's is touched."""
        first, second = self.session(), self.session()
        self.assertEqual(self.run_as(first, "take-review", str(self.repo))[0], 0)
        code, out = self.run_as(second, "take-review", str(self.repo))
        self.assertEqual(code, 1)
        self.assertIn(f"pid {first}", out)
        self.assertEqual(status(self.repo, "review"), "alive")
        self.assertEqual(self.run_as(second, "release-review", str(self.repo))[0], 1, "only the holder frees the turn")
        self.assertEqual(status(self.repo, "review"), "alive")
        self.assertEqual(self.run_as(first, "release-review", str(self.repo))[0], 0)
        self.assertEqual(self.run_as(second, "take-review", str(self.repo))[0], 0)

    def test_a65_the_turn_of_a_session_that_died_is_taken_over_and_the_holder_may_take_it_again(self) -> None:
        """F-0003 A65: a dead session needs no release; the holder asking twice keeps one turn."""
        first, second = self.session(), self.session()
        self.run_as(first, "take-review", str(self.repo))
        self.assertEqual(self.run_as(first, "take-review", str(self.repo))[0], 0)
        self.sessions[0].kill()
        self.sessions[0].wait()
        self.assertEqual(self.run_as(second, "take-review", str(self.repo))[0], 0)
        self.assertEqual(status(self.repo, "review"), "alive")

    def test_a65_a_live_review_waits_by_polling_until_the_turn_is_free_or_its_delay_ends(self) -> None:
        """F-0003 A65: with `--wait` the call sleeps between tries; the turn freed meanwhile is taken, a delay ended is exit 1."""
        first, second = self.session(), self.session()
        self.run_as(first, "take-review", str(self.repo))
        slept: list[float] = []

        def freeing(seconds: float) -> None:
            slept.append(seconds)
            self.run_as(first, "release-review", str(self.repo))

        code, _ = self.run_as(second, "take-review", str(self.repo), "--wait", "60", sleep=freeing)
        self.assertEqual((code, slept), (0, [REVIEW_POLL]))
        self.run_as(second, "release-review", str(self.repo))
        self.run_as(first, "take-review", str(self.repo))
        clock, slept = iter([0.0, 3.0, 7.0, 9.0]), []
        code, out = self.run_as(second, "take-review", str(self.repo), "--wait", "8", sleep=slept.append, clock=lambda: next(clock))
        self.assertEqual((code, slept), (1, [REVIEW_POLL, 1.0]), "the last sleep is cut to what is left of the delay")
        self.assertIn("8 s", out)

    def test_a65_a_delay_that_ends_exactly_when_the_turn_is_refused_is_exit_1_without_one_more_sleep(self) -> None:
        """F-0003 A65: nothing is left of the delay, so the review gives up at once instead of sleeping for no time."""
        first, second = self.session(), self.session()
        self.run_as(first, "take-review", str(self.repo))
        clock, slept = iter([0.0, 8.0]), list[float]()
        code, _ = self.run_as(second, "take-review", str(self.repo), "--wait", "8", sleep=slept.append, clock=lambda: next(clock))
        self.assertEqual((code, slept), (1, []))

    def test_a65_the_turn_is_per_project_and_takes_none_of_the_places_of_the_agents(self) -> None:
        """F-0003 A65, C07: another project's review is not held back; `agent-slots` is not reduced by the turn."""
        other = self.home / "other"
        (other / ".git").mkdir(parents=True)
        first, second = self.session(), self.session()
        self.assertEqual(self.run_as(first, "take-review", str(self.repo))[0], 0)
        self.assertEqual(self.run_as(second, "take-review", str(other))[0], 0)
        self.assertEqual(occupied(self.repo), 0)

    def test_a65_a_review_lock_that_stays_unreadable_after_the_wait_is_exit_2_naming_the_file(self) -> None:
        """F-0003 A65: a session killed between creating `review.json` and writing it leaves a file no relaunch can fix: exit 2, not 1 for ever."""
        second = self.session()
        folder = locks_dir(self.repo)
        folder.mkdir(parents=True)
        (folder / "review.json").write_bytes(b"")
        clock = iter([0.0, 3.0, 9.0])
        code, out = self.run_as(second, "take-review", str(self.repo), "--wait", "8", sleep=lambda _: None, clock=lambda: next(clock))
        self.assertEqual(code, 2)
        self.assertIn("review.json", out)
        self.assertIn("illisible", out)
        self.assertEqual((folder / "review.json").read_bytes(), b"", "the file is named, not touched")

    def test_a65_a_review_lock_unreadable_for_an_instant_that_a_holder_then_writes_is_waited_for(self) -> None:
        """F-0003 A65: unreadable at the first try, readable (a live holder) within the wait: the verdict is the holder's, exit 1, not 2."""
        first, second = self.session(), self.session()
        path = locks_dir(self.repo) / "review.json"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"")

        def written(_: float) -> None:
            path.unlink()
            self.run_as(first, "take-review", str(self.repo))

        clock = iter([0.0, 3.0, 4.0, 9.0])
        code, out = self.run_as(second, "take-review", str(self.repo), "--wait", "8", sleep=written, clock=lambda: next(clock))
        self.assertEqual(code, 1)
        self.assertIn(f"pid {first}", out)

    def test_a65_a_review_from_a_linked_worktree_waits_for_the_one_held_from_the_main_checkout(self) -> None:
        """F-0003 A65: agents run in worktrees; the turn is the project's, keyed by its main checkout, whichever folder names it."""
        first, second = self.session(), self.session()
        git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t"]
        shutil.rmtree(self.repo / ".git")
        for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "i"], ["worktree", "add", "-q", "--detach", str(self.home / "tree")]):
            subprocess.run([*git, *args], check=True, capture_output=True)
        self.assertEqual(self.run_as(first, "take-review", str(self.repo))[0], 0)
        code, out = self.run_as(second, "take-review", str(self.home / "tree"))
        self.assertEqual((code, f"pid {first}" in out), (1, True))
        self.assertEqual(self.run_as(second, "release-review", str(self.home / "tree"))[0], 1, "the same turn: not the holder's")
        self.assertEqual(self.run_as(first, "release-review", str(self.home / "tree"))[0], 0, "freed from the worktree it was taken from the main checkout")

    def test_a65_a_turn_freed_between_the_refusal_and_the_read_is_exit_1_not_an_unreadable_file(self) -> None:
        """F-0003 A65: nothing is on disk after the refusal (the holder released): a retry, never the code 2 of a broken file."""
        clock = iter([0.0, 9.0])
        with mock.patch("agent_lock.claim", side_effect=LockHeld("racing")):
            code, out = self.run_as(self.session(), "take-review", str(self.repo), "--wait", "8", clock=lambda: next(clock))
        self.assertEqual(code, 1, out)

    def test_a65_a_wrong_call_exits_2_and_a_release_with_no_turn_exits_1(self) -> None:
        """F-0003 A65: no project, a delay that is no number, no session to name the holder: exit 2; nothing to free: exit 1."""
        first = self.session()
        for args in (("take-review",), ("take-review", str(self.repo), "--wait", "soon"), ("take-review", str(self.repo), "--wait", "-1"), ("release-review",), ("review",)):
            with self.subTest(args=args):
                self.assertEqual(self.run_as(first, *args)[0], 2)
        self.assertEqual(self.run_as(None, "take-review", str(self.repo))[0], 2, "CLAUDE_PID unknown, no ancestor is a session")
        self.assertEqual(self.run_as(first, "release-review", str(self.repo))[0], 1)

    def test_a65_the_session_is_claude_pid_or_else_the_nearest_ancestor_with_a_registry_entry(self) -> None:
        """F-0003 A65: a command without CLAUDE_PID is still a session when an ancestor has an entry in `~/.claude/sessions`."""
        parent = parent_pid(os.getpid())
        assert parent is not None
        os.environ.pop("CLAUDE_PID", None)
        self.assertIsNone(session_pid())
        entry = self.home / ".claude" / "sessions" / f"{parent}.json"
        entry.parent.mkdir(parents=True)
        entry.write_text("{}", encoding="utf-8")
        self.assertEqual(session_pid(), parent)
        os.environ["CLAUDE_PID"] = "999999999"
        self.assertEqual(session_pid(), parent, "a CLAUDE_PID that is not alive is not a session")
        live = self.session()
        os.environ["CLAUDE_PID"] = str(live)
        self.assertEqual(session_pid(), live)

    def test_a65_a_process_tree_that_loops_names_no_session_instead_of_hanging(self) -> None:
        """F-0003 A65: parent links that come back on themselves (a table read mid-change) end the walk, no session."""
        links = {os.getpid(): 900001, 900001: 900002, 900002: 900001}
        with mock.patch("agent_lock.handoff_header.parent_pid", side_effect=links.get):
            self.assertIsNone(session_pid())
        (self.home / ".claude" / "sessions").mkdir(parents=True)
        (self.home / ".claude" / "sessions" / "900002.json").write_text("{}", encoding="utf-8")  # the grandparent alone is a session
        with mock.patch("agent_lock.handoff_header.parent_pid", side_effect={os.getpid(): 900001, 900001: 900002, 900002: 1}.get):
            self.assertEqual(session_pid(), 900002, "the walk goes past the first ancestor")


class Skill(unittest.TestCase):
    def test_a65_the_qc_skill_takes_the_turn_before_its_state_survey_and_frees_it_at_the_end(self) -> None:
        """F-0003 A65: the wait happens before `git rev-parse HEAD` is read, so it cannot fail the state check; the turn is freed."""
        text = (support.PLUGIN / "skills" / "qc" / "SKILL.md").read_text(encoding="utf-8")
        take = text.index("agent_lock.py\" take-review <projet> --wait 540")
        self.assertLess(take, text.index("`git rev-parse HEAD`"))
        self.assertLess(take, text.index("## Une passe ou deux"))
        self.assertIn("release-review <projet>", text)
        self.assertIn("le tour de\nrelecture est libéré", text)

    def test_a65_the_qc_skill_stops_on_code_2_including_an_unreadable_turn_and_relaunches_only_on_code_1(self) -> None:
        """F-0003 A65: the skill's loop is on code 1 alone; an unreadable turn is code 2, which stops with `needs-your-attention`."""
        text = " ".join((support.PLUGIN / "skills" / "qc" / "SKILL.md").read_text(encoding="utf-8").split())
        self.assertIn("relance-la tant que le code est 1", text)
        self.assertIn("Code 2 : appel illisible, session inconnue ou verrou de relecture resté illisible après l'attente", text)
        self.assertIn("pose `needs-your-attention` avec la sortie, arrête-toi", text)

    def test_a65_the_qc_skill_frees_the_turn_at_every_stop_and_takes_it_again_when_the_review_resumes(self) -> None:
        """F-0003 A65: ACCEPT (after the merge or its stop), REJECT, `FAILED` and each `needs-your-attention` stop free the turn; step 1 takes it again."""
        text = " ".join((support.PLUGIN / "skills" / "qc" / "SKILL.md").read_text(encoding="utf-8").split())
        for stop in (
            "sur ACCEPT une fois la fusion faite ou arrêtée", "sur REJECT avant de laisser la correction se faire", "sur `FAILED`",
            "à chaque arrêt par `needs-your-attention` (code 3 et budget compris)", "Tu le reprends à l'étape 1 quand la relecture reprend",
            "Si tu ne tiens plus le tour (libéré au passage précédent) : prends-le d'abord",
        ):
            with self.subTest(stop=stop):
                self.assertIn(stop, text)
        self.assertNotIn("et à chaque autre arrêt de ce skill", text, "the open sentence is gone")


if __name__ == "__main__":
    unittest.main()
