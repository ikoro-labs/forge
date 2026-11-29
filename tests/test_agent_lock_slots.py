"""F-0003 C07 (ikoro-labs/forge#407, part 8a): the places the dispatcher's agents take, read from the local locks.

`agent_lock.occupied` counts one place per ticket lock whose process lives, or whose file cannot be read (the
prudent side: fewer launches). A dead pid, a reused pid, and the lock of a decider (`q-<n>.json`) take none.
Every test runs under an isolated HOME and USERPROFILE, without the CLAUDE_ or GIT_ variables of the session.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (puts the plugin's hooks and scripts on the import path)
from agent_lock import held, occupied, parse, status
from handoff_header import process_start


class OccupiedPlaces(unittest.TestCase):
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

    def dead_pid(self) -> int:
        process = subprocess.Popen([sys.executable, "-c", "pass"])
        process.wait()
        return process.pid

    def lock(self, ticket: str, pid: int, start: str | None = None, text: str | None = None, repo: Path | None = None) -> None:
        """The lock of `ticket` as the design's data model writes it; `text` replaces the whole file."""
        project = re.sub(r"[\\/:]", "-", str(repo or self.repo))
        folder = self.home / ".claude" / "hooks" / "state" / "dispatch" / "locks" / project
        folder.mkdir(parents=True, exist_ok=True)
        fields = {"ticket": ticket, "pid": pid, "start": process_start(pid) if start is None else start, "name": "forge-dispatch-x"}
        (folder / f"{ticket}.json").write_text(json.dumps(fields) if text is None else text, encoding="utf-8")

    def test_c07_a_lock_whose_process_lives_takes_one_place(self) -> None:
        """F-0003 A41 (C07): two tickets locked by live processes take two places."""
        self.lock("11", os.getpid())
        self.lock("12", os.getpid())
        self.assertEqual(occupied(self.repo), 2)

    def test_c07_a_lock_of_a_dead_pid_takes_none(self) -> None:
        """F-0003 A41 (C07): a dead agent frees its place."""
        self.lock("11", os.getpid())
        self.lock("12", self.dead_pid())
        self.assertEqual(occupied(self.repo), 1)

    def test_c07_a_pid_reused_by_another_process_takes_none(self) -> None:
        """F-0003 A41 (C07): the pid lives but its start time is not the recorded one: it is another process."""
        self.lock("11", os.getpid(), start="1")
        self.assertEqual(occupied(self.repo), 0)

    def test_c07_an_unreadable_lock_takes_a_place(self) -> None:
        """F-0003 A41 (C07): a lock that cannot be read counts as held, the prudent side for a launch."""
        self.lock("11", os.getpid(), text="{not json")
        self.assertEqual(occupied(self.repo), 1)

    def test_c07_the_lock_of_a_decider_takes_no_place(self) -> None:
        """F-0003 A41 (C07) and design section 3: `q-<n>.json` is held by a decider, which has no place of its own."""
        self.lock("11", os.getpid())
        self.lock("q-12", os.getpid())
        self.assertEqual(occupied(self.repo), 1)

    def test_c07_a_lock_that_holds_no_object_is_unreadable_not_a_crash(self) -> None:
        """F-0003 C07: `[]`, `1`, `"x"` and `null` are valid JSON, not a lock: `parse` says None, and nothing that reads one raises. It passes on the base (`fields["ticket"]` already raised TypeError there); killed by `isinstance(fields, dict)` becoming `False`."""
        for text in ("[]", "1", '"x"', "null"):
            with self.subTest(text=text):
                self.assertIsNone(parse(text.encode()))
                self.lock("11", os.getpid(), text=text)
                self.assertEqual((held(self.repo), status(self.repo, "11"), occupied(self.repo)), ([], "unreadable", 1))

    def test_c07_the_review_turn_is_not_a_lock_of_an_agent_for_the_sessions_that_read_held(self) -> None:
        """F-0003 A65 (C07): `held` feeds `other_sessions` and the stop hook, which take a pid in it for a dispatcher's agent: not the review's."""
        self.lock("review", os.getpid())
        self.lock("q-12", os.getpid())
        self.lock("11", os.getpid())
        self.assertEqual(sorted(lock.ticket for lock in held(self.repo)), ["11", "q-12"])

    def test_c07_the_locks_of_another_project_are_not_counted(self) -> None:
        """F-0003 A41 (C07): the places are the project's own."""
        other = self.home / "other"
        (other / ".git").mkdir(parents=True)
        self.lock("11", os.getpid(), repo=other)
        self.assertEqual(occupied(self.repo), 0)

    def test_c07_no_lock_folder_means_no_place_taken(self) -> None:
        """F-0003 A41 (C07): a project with no lock has all its places."""
        self.assertEqual(occupied(self.repo), 0)


if __name__ == "__main__":
    unittest.main()
