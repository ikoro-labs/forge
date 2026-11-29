"""F-0003, ikoro-labs/forge#455: what a run of `dispatch-command` is given, and the line its end leaves in the trace.

The criteria cited here (`#455 A<n>`) are those of the ticket, not those of the spec of the feature. Every tick runs
on a temporary repository under a temporary HOME, with a stand-in `gh`; no agent and no `claude` is ever started.
"""

import io
import json
import os
import sys
import tempfile
import time
import unittest
from collections.abc import Callable, Mapping
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (puts the plugin's hooks and scripts on the import path)
from agent_lock import read, status
from dispatch import Run, spawn, terminate, watch
from handoff_header import process_alive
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


def result(subtype: object = "success", cost: object = 0.4213, **more: object) -> dict:
    """The object `claude -p --output-format json` prints at its end, with the fields the trace reads and its answer."""
    return {"type": "result", "subtype": subtype, "is_error": subtype != "success", "total_cost_usd": cost, "result": "the answer", **more}


class Printed(RunCase):
    """`dispatch.watch`, the body of `dispatch.py run`, called here on a command that prints a given output."""

    def line(self, output: bytes, code: int = 0) -> dict:
        """The end line of a run that prints `output` and exits `code`, without the fields every end line has."""
        script = self.folder / "agent.py"
        script.write_text(f"import sys\nsys.stdout.buffer.write({output!r})\nsys.exit({code})\n", encoding="utf-8")
        with project(world()) as where, redirect_stdout(io.StringIO()):
            watch(where, 12, 1, [sys.executable, str(script)], sleep=lambda _: None)
            [found] = self.trace()
        self.assertEqual((found["event"], found["ticket"], found["attempt"], found["code"]), ("end", 12, 1, code), found)
        self.assertIn("seconds", found)
        return {name: value for name, value in found.items() if name not in ("date", "project", "event", "ticket", "attempt", "code", "seconds")}

    def test_455_a3_a_json_result_adds_the_cost_in_usd_and_the_kind_of_result(self) -> None:
        """F-0003, #455 A3: the object `result`, alone or last of the messages `--verbose` prints, whatever the exit code."""
        messages = [{"type": "system", "subtype": "init"}, {"type": "assistant"}, result(cost=2), {"type": "system", "subtype": "late"}]
        for name, output, code, expected in (
            ("success", json.dumps(result()) + "\n", 0, {"cost_usd": 0.4213, "result": "success"}),
            ("budget reached", json.dumps(result("error_max_budget_usd", 20.01)), 1, {"cost_usd": 20.01, "result": "error_max_budget_usd"}),
            ("verbose", json.dumps(messages), 0, {"cost_usd": 2, "result": "success"}),
        ):
            with self.subTest(name):
                self.assertEqual(self.line(output.encode("utf-8"), code), expected)

    def test_455_a3_any_other_output_keeps_the_line_of_a2(self) -> None:
        """F-0003, #455 A3: text, nothing, cut or foreign JSON, bytes that are no text: the same line, nothing added."""
        whole = json.dumps(result())
        for name, output in (
            ("text", b"Done: the pull request is open.\n"), ("nothing", b""), ("cut", whole[:-3].encode()),
            ("a line before", f"warning\n{whole}".encode()), ("a stream", f"{whole}\n{whole}\n".encode()),
            ("another object", b'{"total_cost_usd": 3, "subtype": "success"}'), ("a number", b"12"),
            ("messages without a result", b'[{"type": "assistant"}, 3]'), ("not UTF-8", b"\xff\xfe\x00{"),
            ("nested too deep", b"[" * 200_000),
        ):  # fmt: skip
            with self.subTest(name):
                self.assertEqual(self.line(output), {})

    def test_455_a3_a_cost_that_is_no_amount_is_left_out(self) -> None:
        """F-0003, #455 A3: `cost_usd` is a finite number, zero or above; anything else adds no cost, the kind stays."""
        for cost in ("0.4", True, -1, float("nan"), float("inf"), None, [1], {"usd": 1}):
            with self.subTest(cost=cost):
                self.assertEqual(self.line(json.dumps(result(cost=cost)).encode()), {"result": "success"})
        self.assertEqual(self.line(json.dumps(result(cost=0)).encode()), {"cost_usd": 0, "result": "success"})


class SlowToLock(Real):
    """The real launcher, then a second before the tick gets the pid: a command that ends at once has ended by then."""

    def __call__(self, argv: list[str], cwd: Path, env: Mapping[str, str], run: Run | None = None) -> int:
        pid = super().__call__(argv, cwd, env, run)
        time.sleep(1)
        return pid


class TheLock(RunCase):
    def state(self, where: Path) -> str:
        return status(Path(os.path.realpath(where)), "12")

    def stopped_at_the_end(self, pid_file: Path) -> None:
        """Whatever the test finds, the process whose pid the file holds does not outlive it."""

        def stop() -> None:
            if pid_file.exists():
                terminate(int(pid_file.read_text(encoding="utf-8")))

        self.addCleanup(stop)

    def test_455_a4_the_lock_names_the_command_alive_while_it_runs_and_dead_after(self) -> None:
        """F-0003, #455 A4: the pid locked is the command's own, as before the process in between, which the lock never names."""
        own, release = self.folder / "pid", self.folder / "release"
        self.stopped_at_the_end(own)
        command = self.agent(
            "import os, pathlib, time\n"
            f"pathlib.Path({str(own)!r}).write_text(str(os.getpid()))\n"
            "limit = time.monotonic() + 60\n"
            f"while not os.path.exists({str(release)!r}) and time.monotonic() < limit:\n"
            "    time.sleep(0.05)\n"
        )
        with project(world(command=command)) as where:
            code, out, err, _ = self.tick(where, Gh([ticket(12)]))
            self.assertEqual(code, 0, out + err)
            self.assertTrue(until(lambda: own.exists() and own.read_text(encoding="utf-8") != ""))
            lock = read(self.lock_file(where, 12))
            assert lock is not None
            if os.name != "nt":  # a virtual environment of Windows starts Python through a launcher, with its own pid
                self.assertEqual(lock.pid, int(own.read_text(encoding="utf-8")))
            time.sleep(6)  # past the longest the process in between waits for the lock: it now waits for the command
            self.assertEqual((self.state(where), [line["event"] for line in self.trace()]), ("alive", ["claim", "tick"]))
            release.touch()
            self.assertEqual([line["code"] for line in self.ends()], [0])
            self.assertTrue(until(lambda: self.state(where) == "dead"), self.state(where))

    @unittest.skipUnless(sys.platform.startswith("linux"), "only Linux gives the start time of an ended process, from /proc, until it is reaped")
    def test_455_a4_a_command_that_ends_before_it_is_locked_keeps_its_claim_and_reads_dead(self) -> None:
        """F-0003, #455 A4: the command is reaped once the lock names it, so the tick still reads the start it locks."""
        self.launch = SlowToLock()
        with project(world(command=self.agent("raise SystemExit(7)\n"))) as where:
            code, out, err, gh = self.tick(where, Gh([ticket(12)]))
            self.assertEqual((code, gh.assignees(12)), (0, ["bot"]), out + err)
            self.assertEqual([line["code"] for line in self.ends()], [7])
            self.assertTrue(until(lambda: self.state(where) == "dead"), self.state(where))

    def test_455_a4_a_process_the_command_leaves_behind_does_not_keep_the_lock_alive(self) -> None:
        """F-0003, #455 A4: a child of the command that keeps its output open delays neither the end line nor the dead lock."""
        left = self.folder / "left"
        self.stopped_at_the_end(left)
        command = self.agent(
            "import pathlib, subprocess, sys\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            f"pathlib.Path({str(left)!r}).write_text(str(child.pid))\n"
            f"print({json.dumps(result())!r}, flush=True)\n"
        )
        with project(world(command=command)) as where:
            self.tick(where, Gh([ticket(12)]))
            self.assertEqual([(line["code"], line.get("result")) for line in self.ends()], [(0, "success")])
            self.assertTrue(until(lambda: self.state(where) == "dead"), self.state(where))
            child = int(left.read_text(encoding="utf-8"))
            self.assertTrue(process_alive(child), "the child still runs: the end did not wait for it")
            terminate(child)  # it sits in the worktree: gone before the temporary repository is

    def test_455_a4_undoing_a_claim_stops_the_run(self) -> None:
        """F-0003, #455 A4: the pid cannot be written on the lock: the claim is undone and the command itself is stopped."""
        command = self.agent("import time\ntime.sleep(60)\n")
        with project(world(command=command)) as where, mock.patch("agent_lock.attach", side_effect=OSError("disk full")):
            code, out, err, gh = self.tick(where, Gh([ticket(12)]))
            pid = self.launch.pid
            self.addCleanup(terminate, pid)
            self.assertEqual((code, gh.assignees(12), self.state(where)), (1, [], "absent"), out + err)
            self.assertEqual(self.stop.call_args_list, [mock.call(pid)])
            [line] = self.ends()
            self.assertNotEqual(line["code"], 0, "stopped, not ended by itself")
            self.assertLess(line["seconds"], 30)
            self.assertTrue(until(lambda: not process_alive(pid)), "the command still runs")


class NoText(RunCase):
    def test_455_a5_the_trace_holds_no_command_token_or_output_text(self) -> None:
        """F-0003, #455 A5: whatever the command, its environment and what it prints, the trace keeps numbers and known words."""
        os.environ["GH_TOKEN"] = "ghs_of_the_environment"
        for name, output, kept in (
            ("a result", json.dumps(result(result="ghs_in_the_answer", errors=["ghs_in_an_error"])), (0.4213, "success")),
            ("a result that lies", json.dumps(result("ghs_as_a_subtype", "ghs_as_a_cost")), (None, None)),
            ("text", "ghs_in_the_text", (None, None)),
        ):
            command = self.agent(
                f"import sys\nsys.stdout.write({output!r})\nsys.stderr.write('ghs_on_stderr')\n", arguments="--key ghs_in_the_command {ticket}",
            )  # fmt: skip
            with self.subTest(name), project(world(command=command)) as where:
                code, out, err, _ = self.tick(where, Gh([ticket(12)]))
                [line] = self.ends()
                text = "".join(path.read_text(encoding="utf-8") for path in (Path.home() / ".claude" / "hooks" / "state" / "dispatch").glob("*.jsonl"))
                self.assertEqual((code, line["code"]), (0, 0), out + err)
                self.assertEqual((line.get("cost_usd"), line.get("result")), kept)
                for needle in ("ghs_", "agent.py", "--key", sys.executable):
                    self.assertNotIn(needle, text)


if __name__ == "__main__":
    unittest.main()
