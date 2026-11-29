"""F-0003, ikoro-labs/forge#455: what a run of `dispatch-command` is given, and the line its end leaves in the trace.

The criteria cited here (`#455 A<n>`) are those of the ticket, not those of the spec of the feature. Every tick runs
on a temporary repository under a temporary HOME, with a stand-in `gh`; no agent and no `claude` is ever started.
"""

import json
import os
import sys
import tempfile
import time
import unittest
from collections.abc import Callable, Mapping
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (puts the plugin's hooks and scripts on the import path)
from dispatch import Run, spawn, terminate
from test_dispatch_claim import IDENTITY, ClaimCase, claimed
from test_dispatch_tick import Gh, Launch, ticket, world
from test_usine_guard_file import project

CEILING = "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS"
WAIT = 20  # the longest a test waits for a process apart, in seconds; each one ends well before


def until(done: Callable[[], bool]) -> bool:
    """Poll `done` until it answers true, at most `WAIT` seconds."""
    limit = time.monotonic() + WAIT
    while not done():
        if time.monotonic() > limit:
            return False
        time.sleep(0.05)
    return True


class Real(Launch):
    """The real launcher; `pid` is the one it answered last."""

    def __call__(self, argv: list[str], cwd: Path, env: Mapping[str, str], run: Run | None = None) -> int:
        super().__call__(argv, cwd, env, run)
        self.pid = spawn(argv, cwd, env, run)
        return self.pid


class RunCase(ClaimCase):
    """A tick with the real launcher and stopper: the command it runs is a Python script the test writes."""

    def setUp(self) -> None:
        super().setUp()
        self.launch, self.stop = Real(), mock.Mock(side_effect=terminate)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def agent(self, body: str, arguments: str = "{ticket}") -> str:
        """The `dispatch-command` that runs `body` as the agent."""
        script = self.folder / "agent.py"
        script.write_text(body, encoding="utf-8")
        return f"{sys.executable} {script} {arguments}"

    def ends(self, count: int = 1) -> list[dict]:
        """The end lines of the trace, once there are `count` of them: the runners write them after the tick is gone."""
        until(lambda: sum(line["event"] == "end" for line in self.trace()) >= count)
        return [line for line in self.trace() if line["event"] == "end"]


class BackgroundCeiling(ClaimCase):
    def test_455_a1_a_claim_and_a_relaunch_wait_two_hours_for_background_work(self) -> None:
        """F-0003, #455 A1: the environment of the run holds the ceiling, over an inherited one, with the App's too."""
        self.with_fake_gh()
        for name, issue, identity, inherited in (
            ("claim", ticket(12), None, None),
            ("claim, inherited", ticket(12), None, "600000"),
            ("relaunch", claimed(), None, "0"),
            ("claim, identity of the App", ticket(12), IDENTITY, None),
        ):
            self.launch = Launch(pid=self.agent_pid())
            with self.subTest(name), project(world(cap="3", identity=identity)) as where:
                if name == "relaunch":
                    self.put_lock(where)
                os.environ.pop(CEILING, None)
                if inherited is not None:
                    os.environ[CEILING] = inherited
                code, _, err, _ = self.tick(where, Gh([issue]))
                self.assertEqual([call[2].get(CEILING) for call in self.launch.calls], ["7200000"], f"{code} {err}")


class EndLine(RunCase):
    def test_455_a2_the_end_of_a_claim_and_of_a_relaunch_is_one_line_with_ticket_attempt_code_and_seconds(self) -> None:
        """F-0003, #455 A2: the command gets its arguments, its folder and the ceiling; its end is one line of the trace."""
        seen = self.folder / "seen.json"
        command = self.agent(
            "import json, os, sys, time\n"
            f"open({str(seen)!r}, 'w').write(json.dumps([sys.argv[1:], os.getcwd(), os.environ.get({CEILING!r})]))\n"
            "time.sleep(1.2)\n"
            "sys.exit(3)\n",
            arguments="-p --max 1 -- {ticket}",
        )
        for name, issue, attempt in (("claim", ticket(12), 1), ("relaunch", claimed(), 2)):
            with self.subTest(name), project(world(command=command, cap="3")) as where:
                if name == "relaunch":
                    self.put_lock(where)
                code, out, err, _ = self.tick(where, Gh([issue]))
                lines = self.ends()
                given = json.loads(seen.read_text(encoding="utf-8"))
                folder = str(Path(os.path.realpath(where)) / ".claude" / "worktrees" / "forge-dispatch-12")
                self.assertEqual(code, 0, out + err)
                self.assertEqual(len(lines), 1, self.trace())
                self.assertEqual(sorted(lines[0]), ["attempt", "code", "date", "event", "project", "seconds", "ticket"])
                self.assertEqual((lines[0]["project"], lines[0]["ticket"], lines[0]["attempt"], lines[0]["code"]), (str(where), 12, attempt, 3))
                self.assertIn(lines[0]["seconds"], range(1, WAIT))
                self.assertEqual(given, [["-p", "--max", "1", "--", "12"], folder, "7200000"])

    def test_455_a2_a_command_that_cannot_be_started_still_undoes_the_claim(self) -> None:
        """F-0003, #455 A2 (and A46 of the spec): the process in between says why to the tick; nothing ran, no end line."""
        with project(world(command="/nowhere/no-such-agent {ticket}")) as where:
            code, _, err, gh = self.tick(where, Gh([ticket(12)]))
            self.assertEqual((code, gh.assignees(12), self.lock_file(where, 12).exists()), (1, [], False), err)
            self.assertIn("no-such-agent", err)
            self.assertEqual([line["event"] for line in self.trace()], ["tick"])


if __name__ == "__main__":
    unittest.main()
