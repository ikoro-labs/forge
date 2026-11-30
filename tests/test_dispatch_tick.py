"""F-0003 A40 to A46, C06, C07 (ikoro-labs/forge#407, parts 8a and 8b): what the tick reads, and where it stops.

`dispatch.main(["tick", project], run=gh, launch=..., stop=...)` reads the keys as `origin/main` holds them,
`.claude/PAUSED`, the ready tickets and the places the local locks leave free, then selects, in order, what a
launch takes (the claim itself is in `test_dispatch_claim.py`). `gh` is a stand-in that keeps the issues in
memory, `launch` a spy that starts nothing; neither is ever the real one. Every repository is a temporary one,
under a temporary HOME, without the CLAUDE_ or GIT_ variables of the session running the tests.
"""

import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Mapping
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (puts the plugin's hooks and scripts on the import path)
from dispatch import Run
from dispatch import main as dispatch_main
from factory_slo import main as factory_slo_main
from handoff_header import process_start
from test_usine_guard_file import USINE, entry, git, project
from usine import GUARD_PATH

KEYS_ON_MAIN = (
    entry("dispatch-command", "run-agent {feature} {ticket} {name}")
    + entry("agent-slots", "2")
    + entry("agent-autonomy", "on")
)
TICK_KEY = entry("dispatch-tick", "5 min")


class Gh:
    """`gh` answered from a copy of the repository's issues: a read answers from it, a write changes it.

    Every call is kept, so a test can say what was asked and what was written. `fail` fails every call, `fail_on`
    the calls whose text holds one of its parts; `drop_assignee` is GitHub quietly ignoring a login it cannot assign.
    """

    def __init__(
        self, items: list[dict] | None = None, fail: bool = False, fail_on: tuple[str, ...] = (),
        comments: dict[int, list[str]] | None = None, prs: list[dict] | None = None, drop_assignee: bool = False,
    ) -> None:  # fmt: skip
        self.issues = {item["number"]: json.loads(json.dumps(item)) for item in items or []}
        self.comments = {number: list(bodies) for number, bodies in (comments or {}).items()}
        self.prs, self.fail, self.fail_on, self.drop_assignee = prs or [], fail, fail_on, drop_assignee
        self.calls: list[list[str]] = []

    def writes(self) -> list[list[str]]:
        return [call for call in self.calls if "-X" in call]

    def labels(self, number: int) -> list[str]:
        return [entry["name"] for entry in self.issues[number]["labels"]]

    def assignees(self, number: int) -> list[str]:
        return [entry["login"] for entry in self.issues[number]["assignees"]]

    def __call__(self, argv: list[str], cwd: Path) -> str:
        self.calls.append(argv)
        text = " ".join(argv)
        if self.fail or any(part in text for part in self.fail_on):
            raise RuntimeError("`gh api` a échoué : stand-in")
        path = next(word for word in argv[2:] if word.startswith("repos/") or word == "user")
        path = path.removeprefix("repos/{owner}/{repo}/")
        method = argv[argv.index("-X") + 1] if "-X" in argv else "GET"
        field = next((word.split("=", 1)[1] for word in argv if word.startswith(("assignees[]=", "labels[]=", "body="))), "")
        parts = path.split("?")[0].split("/")
        if path == "user":
            return "bot\n"
        if parts[0] == "pulls":
            return json.dumps(self.prs)
        if parts[0] == "issues" and len(parts) == 1:
            label = re.search(r"labels=([\w-]+)", path)
            wanted = label.group(1) if label else ""
            return json.dumps([item for item in self.issues.values() if wanted in [x["name"] for x in item["labels"]] and (item["state"] == "open" or "state=open" not in path)])
        number = int(parts[1])
        issue = self.issues[number]
        if len(parts) == 2:
            return json.dumps(issue)
        if parts[2] == "comments":
            if method == "POST":
                self.comments.setdefault(number, []).append(field)
                return "{}"
            return json.dumps([{"body": body} for body in self.comments.get(number, [])])
        kind = "assignees" if parts[2] == "assignees" else "labels"
        key = "login" if kind == "assignees" else "name"
        if method == "DELETE":
            gone = parts[3] if len(parts) > 3 else field
            issue[kind] = [entry for entry in issue[kind] if entry[key] != gone]
        elif not (kind == "assignees" and self.drop_assignee):
            issue[kind].append({key: field})
        return json.dumps(issue)


class Launch:
    """A `launch` that notes the call and answers the pid of a live process: nothing is started."""

    def __init__(self, pid: int | None = None, fail: Exception | None = None) -> None:
        self.pid, self.fail = pid or os.getpid(), fail
        self.calls: list[tuple[list[str], Path, dict[str, str]]] = []

    def __call__(self, argv: list[str], cwd: Path, env: Mapping[str, str], run: Run | None = None) -> int:
        self.calls.append((argv, cwd, dict(env)))
        if self.fail:
            raise self.fail
        return self.pid


def world(
    autonomy: str | None = "on", slots: str = "2", tick: str | None = "5 min", command: str | None = "run-agent {ticket}",
    cap: str | None = None, identity: tuple[str, str] | None = None,
) -> dict[Path, str]:  # fmt: skip
    """The two files on `origin/main`: the guard file holds the keys that bound the agent, `usine.md` the free one.

    `cap` is `dispatch-relaunch-cap`, `identity` the pair (`agent-login`, `agent-token-command`).
    """
    guard = (entry("dispatch-command", command) if command is not None else "") + entry("agent-slots", slots)
    guard += entry("agent-autonomy", autonomy) if autonomy is not None else ""
    guard += entry("dispatch-relaunch-cap", cap) if cap is not None else ""
    guard += entry("agent-login", identity[0]) + entry("agent-token-command", identity[1]) if identity else ""
    return {GUARD_PATH: guard, USINE: entry("dispatch-tick", tick) if tick is not None else "# Usine\n"}


class TickCase(unittest.TestCase):
    """A repository under an isolated HOME, a stand-in `gh`, and a `tick` that returns its code and its output."""

    def setUp(self) -> None:
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in [key for key in os.environ if key.startswith(("CLAUDE_", "GIT_"))]:
            del os.environ[name]
        self.launch, self.stop = Launch(), mock.Mock()

    def tick(self, where: Path, gh: Gh | None = None) -> tuple[int, str, str, Gh]:
        gh = gh if gh is not None else Gh()
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = dispatch_main(["tick", str(where)], run=gh, launch=self.launch, stop=self.stop)
        return code, out.getvalue(), err.getvalue(), gh

    def trace(self) -> list[dict]:
        folder = Path.home() / ".claude" / "hooks" / "state" / "dispatch"
        found: list[dict] = []
        for path in sorted(folder.glob("*.jsonl")):
            found.extend(json.loads(raw) for raw in path.read_text(encoding="utf-8").splitlines())
        return found


class KeysAbsent(TickCase):
    def test_a43_a_key_absent_says_sans_objet_with_its_name_and_exits_0_without_asking_gh(self) -> None:
        """F-0003 A43: `dispatch-tick`, `dispatch-command` or `agent-slots` absent: nothing is asked, nothing is launched."""
        cases: Mapping[str, dict[Path, str]] = {
            "dispatch-tick": world(tick=None),
            "dispatch-command": world(command=None),
            "agent-slots": {GUARD_PATH: entry("dispatch-command", "x") + entry("agent-autonomy", "on"), USINE: TICK_KEY},
        }
        for name, on_main in cases.items():
            with self.subTest(key=name), project(on_main) as where:
                code, out, err, gh = self.tick(where)
                self.assertEqual(code, 0, err)
                self.assertIn(f"sans objet (clé `{name}` absente)", out)
                self.assertEqual(gh.calls, [])
                self.assertEqual([(line["event"], line.get("reason"), line["launched"]) for line in self.trace()], [("tick", "sans objet", 0)])

    def test_a43_every_absent_key_is_named(self) -> None:
        """F-0003 A43 and parcours 1: without a key, the tick says which."""
        with project({USINE: "# Usine\n"}) as where:
            code, out, _, _ = self.tick(where)
        self.assertEqual(code, 0)
        for name in ("dispatch-tick", "dispatch-command", "agent-slots"):
            self.assertIn(f"sans objet (clé `{name}` absente)", out)


class KeysUnreadable(TickCase):
    def assert_unreadable(self, on_main: dict[Path, str], fragment: str) -> None:
        with project(on_main) as where:
            code, out, err, gh = self.tick(where)
        self.assertEqual(code, 2, out + err)
        self.assertIn(fragment, err)
        self.assertEqual(gh.calls, [])
        self.assertNotIn("sans objet", out)

    def test_s16_a_repeated_key_exits_2_and_names_the_key(self) -> None:
        """F-0003 section 16 (code 2) and G1: a line repeated where one is expected fails the command that reads it."""
        guard = entry("dispatch-command", "a") + entry("dispatch-command", "b") + entry("agent-slots", "2")
        self.assert_unreadable({GUARD_PATH: guard, USINE: TICK_KEY}, "clé `dispatch-command` : une seule ligne attendue, 2 lignes")
        self.assert_unreadable(world(slots="2") | {USINE: TICK_KEY + TICK_KEY}, "clé `dispatch-tick` : une seule ligne attendue, 2 lignes")

    def test_t10_a_fault_never_quotes_the_launch_command(self) -> None:
        """F-0003 T10: no complete command in an output: the repeated `dispatch-command` is named, not copied."""
        guard = entry("dispatch-command", "run SECRET-ONE") + entry("dispatch-command", "run SECRET-TWO") + entry("agent-slots", "2")
        with project({GUARD_PATH: guard, USINE: TICK_KEY}) as where:
            code, out, err, _ = self.tick(where)
        self.assertEqual(code, 2)
        self.assertNotIn("SECRET", out + err)

    def test_s16_a_slots_value_that_is_not_an_integer_above_zero_exits_2_and_quotes_it(self) -> None:
        """F-0003 section 16 (code 2), A66's reading: the faulty `agent-slots` line is cited."""
        for value in ("0", "-1", "2.5", "two", ""):
            with self.subTest(value=value):
                fragment = f"clé `agent-slots` : `{value}` n'est pas un entier supérieur à 0"
                self.assert_unreadable(world(slots=value) | {USINE: TICK_KEY}, fragment)

    def test_s16_an_empty_launch_command_exits_2(self) -> None:
        """F-0003 section 16 (code 2): a `dispatch-command` with no text is unreadable, not absent."""
        self.assert_unreadable(world(command="") | {USINE: TICK_KEY}, "clé `dispatch-command` : valeur vide")

    def test_s16_a_tick_delay_that_is_not_a_delay_exits_2_and_quotes_it(self) -> None:
        """F-0003 section 16 (code 2) and G1: `dispatch-tick` reads in the units of `question-default-delay`."""
        self.assert_unreadable(world(tick="often"), "clé `dispatch-tick` : délai illisible `often`")

    def test_s16_a_guard_file_git_cannot_read_exits_2(self) -> None:
        """F-0003 section 16 (code 2): without `origin/main`, git cannot tell what the human merged: nothing is launched."""
        with project(world()) as where:
            git(where, where.parent / "home", "update-ref", "-d", "refs/remotes/origin/main")
            code, out, err, gh = self.tick(where)
        self.assertEqual(code, 2, out + err)
        self.assertIn("docs/agents/usine", err)
        self.assertEqual(gh.calls, [])


LIST_CALL = ["gh", "api", "--paginate", "repos/{owner}/{repo}/issues?state=open&labels=ready-for-agent&per_page=100"]
CLAIMED_CALL = ["gh", "api", "--paginate", "repos/{owner}/{repo}/issues?state=open&labels=agent-claimed&per_page=100"]


def ticket(
    number: int,
    labels: tuple[str, ...] = ("ready-for-agent",),
    assignees: tuple[str, ...] = (),
    blocked_by: int | None = 0,
    created: str | None = "2026-11-20T10:00:00Z",
    pull_request: bool = False,
) -> dict:
    """An issue as the REST list returns it: labels, assignees, creation date and the summary of its blockers."""
    found: dict = {
        "number": number, "state": "open", "labels": [{"name": name} for name in labels],
        "assignees": [{"login": login} for login in assignees], "body": "Feature: F-0003\n",
    }  # fmt: skip
    if created is not None:
        found["created_at"] = created
    if blocked_by is not None:
        found["issue_dependencies_summary"] = {"blocked_by": blocked_by, "total_blocked_by": blocked_by}
    if pull_request:
        found["pull_request"] = {}
    return found


def selected(out: str) -> list[int]:
    """The tickets of the line `SELECTION:` of an output, in its order."""
    line = next(line for line in out.splitlines() if line.startswith("SELECTION:"))
    return [int(number) for number in re.findall(r"#(\d+)", line)]


class ReadyTickets(TickCase):
    def run_tick(self, items: list[dict], on_main: dict[Path, str] | None = None) -> tuple[int, str, str, Gh]:
        with project(on_main or world()) as where:
            return self.tick(where, Gh(items))

    def test_c06_a_ready_ticket_is_selected_by_one_read_of_the_ready_list(self) -> None:
        """F-0003 A40 (selection), C06: an open, `ready-for-agent`, unblocked, unassigned, unclaimed ticket."""
        code, out, err, gh = self.run_tick([ticket(12)])
        self.assertEqual(code, 0, err)
        self.assertEqual(selected(out), [12])
        self.assertEqual(gh.calls[:2], [LIST_CALL, CLAIMED_CALL], "the ready list, then the claimed one")

    def test_c06_what_is_not_ready_is_left_out(self) -> None:
        """F-0003 C06: an assignee, `agent-claimed`, an open blocker, a pull request, an unread graph or an unread date."""
        items = [
            ticket(1, assignees=("someone",)),
            ticket(2, labels=("ready-for-agent", "agent-claimed")),
            ticket(3, blocked_by=1),
            ticket(4, pull_request=True),
            ticket(5, blocked_by=None),
            ticket(6, created=None),
            ticket(7, labels=("needs-info",)),
            ticket(8),
        ]
        code, out, err, _ = self.run_tick(items)
        self.assertEqual(code, 0, err)
        self.assertEqual(selected(out), [8])
        self.assertIn("tickets prêts : 1,", out)

    def test_a46_a_gh_that_fails_exits_1_selects_nothing_and_says_so_in_the_trace(self) -> None:
        """F-0003 A46 (the part reachable before a claim), section 16 (code 1): nothing is selected."""
        with project(world()) as where:
            code, out, err, gh = self.tick(where, Gh(fail=True))
            trace = self.trace()
        self.assertEqual(code, 1, out)
        self.assertIn("a échoué", err)
        self.assertNotIn("SELECTION", out)
        self.assertEqual([(line["event"], line.get("reason"), line["launched"]) for line in trace], [("tick", "gh", 0)])
        self.assertEqual(len(gh.calls), 1)

    def test_a46_an_answer_gh_gives_that_is_not_json_exits_1(self) -> None:
        """F-0003 A46: an unreadable answer is a failed `gh`, never an empty list of tickets."""
        class Garbled(Gh):
            def __call__(self, argv: list[str], cwd: Path) -> str:
                self.calls.append(argv)
                return "<html>502</html>"

        with project(world()) as where:
            code, out, err, _ = self.tick(where, Garbled())
        self.assertEqual(code, 1, out)
        self.assertNotIn("SELECTION", out)

    def test_a40_the_order_is_the_one_of_factory_slo_queue(self) -> None:
        """F-0003 A40 (selection): severity, then the speed label, then the nearest deadline, then the number."""
        free = (
            entry("sla", "sev1 | 4 h | 1 j | 2 j") + entry("sla", "sev3 | 10 j | 20 j | 30 j") + entry("speed-label", "speed")
        )
        on_main = world(slots="9") | {USINE: TICK_KEY + free}
        items = [
            ticket(5, labels=("ready-for-agent", "speed"), created="2026-11-25T10:00:00Z"),
            ticket(10, labels=("ready-for-agent", "sev3"), created="2026-11-22T10:00:00Z"),
            ticket(20, labels=("ready-for-agent", "sev1"), created="2026-11-26T10:00:00Z"),
            ticket(30, created="2026-11-01T10:00:00Z"),
            ticket(40, labels=("ready-for-agent", "sev3"), created="2026-11-21T10:00:00Z"),
            ticket(50, created="2026-11-01T10:00:00Z"),
        ]
        with project(on_main) as where:
            _, out, err, _ = self.tick(where, Gh(items[::-1]))  # the REST list answers newest first
            by_number = {item["number"]: item for item in items}

            def view(argv: list[str], cwd: Path) -> str:
                found = by_number[int(argv[3])]
                return json.dumps({"number": found["number"], "labels": found["labels"], "createdAt": found["created_at"]})

            queue = io.StringIO()
            with redirect_stdout(queue):
                factory_slo_main(["queue", str(where), *map(str, sorted(by_number)), "--json"], run=view)
        expected = [row["ticket"] for row in json.loads(queue.getvalue())["file"]]
        self.assertEqual(expected, [20, 5, 40, 10, 30, 50], "the fixture orders by class, deadline, then number")
        self.assertEqual(selected(out), expected)

    def test_a40_the_selection_is_capped_by_the_places(self) -> None:
        """F-0003 A40 (selection): `agent-slots` at 2 and three ready tickets, the first two in the order."""
        _, out, _, _ = self.run_tick([ticket(30), ticket(10), ticket(20)])
        self.assertEqual(selected(out), [10, 20])
        self.assertIn("tickets prêts : 3,", out)

    def test_s16_a_sla_key_that_cannot_be_read_exits_2_before_asking_gh(self) -> None:
        """F-0003 section 16 (code 2): the order reads `sla`; a line it cannot read fails the tick."""
        on_main = world() | {USINE: TICK_KEY + entry("sla", "sev9 | 1 h | 1 h | 1 h")}
        code, out, err, gh = self.run_tick([ticket(1)], on_main)
        self.assertEqual(code, 2, out)
        self.assertIn("sla", err)
        self.assertEqual(gh.calls, [])


class Places(TickCase):
    def lock(self, where: Path, name: str, pid: int, text: str | None = None) -> None:
        """A ticket lock of the project as the design's data model writes it, in the folder the dispatcher reads."""
        flat = re.sub(r"[\\/:]", "-", os.path.realpath(where))
        folder = Path.home() / ".claude" / "hooks" / "state" / "dispatch" / "locks" / flat
        folder.mkdir(parents=True, exist_ok=True)
        fields = {"ticket": name, "pid": pid, "start": process_start(pid), "name": f"forge-dispatch-{name}"}
        (folder / f"{name}.json").write_text(json.dumps(fields) if text is None else text, encoding="utf-8")

    def dead_pid(self) -> int:
        process = subprocess.Popen([sys.executable, "-c", "pass"])
        process.wait()
        return process.pid

    def three_ready(self) -> list[dict]:
        return [ticket(30), ticket(10), ticket(20)]

    def test_a41_the_places_are_the_slots_less_the_locks_held_by_a_live_pid(self) -> None:
        """F-0003 A41 (C07): `agent-slots` at 3, two live locks: one place is free, and only one ticket is selected."""
        with project(world(slots="3")) as where:
            self.lock(where, "7", os.getpid())
            self.lock(where, "8", os.getpid())
            code, out, err, _ = self.tick(where, Gh(self.three_ready()))
            trace = self.trace()
        self.assertEqual(code, 0, err)
        self.assertIn("places libres : 1,", out)
        self.assertEqual(selected(out), [10])
        self.assertEqual((trace[-1]["ready"], trace[-1]["free"], trace[-1]["launched"]), (3, 1, 1))

    def test_a41_a_lock_of_a_dead_pid_leaves_its_place_free(self) -> None:
        """F-0003 A41 (C07): the dead agent is not counted."""
        with project(world(slots="2")) as where:
            self.lock(where, "7", os.getpid())
            self.lock(where, "8", self.dead_pid())
            _, out, _, _ = self.tick(where, Gh(self.three_ready()))
        self.assertIn("places libres : 1,", out)
        self.assertEqual(selected(out), [10])

    def test_a41_no_free_place_selects_nothing_and_the_trace_says_so(self) -> None:
        """F-0003 A41: every place held, three tickets ready: nothing is selected, the line still tells ready and free."""
        with project(world(slots="1")) as where:
            self.lock(where, "7", os.getpid())
            code, out, _, _ = self.tick(where, Gh(self.three_ready()))
            trace = self.trace()
        self.assertEqual(code, 0)
        self.assertIn("SELECTION: aucune", out)
        self.assertEqual([(line["ready"], line["free"], line["launched"]) for line in trace], [(3, 0, 0)])

    def test_a41_an_unreadable_lock_holds_a_place(self) -> None:
        """F-0003 A41 (C07): a lock that cannot be read counts as held, so one launch fewer."""
        with project(world(slots="2")) as where:
            self.lock(where, "7", os.getpid(), text="{broken")
            _, out, _, _ = self.tick(where, Gh(self.three_ready()))
        self.assertIn("places libres : 1,", out)

    def test_a41_no_ready_ticket_selects_nothing_and_the_trace_says_so(self) -> None:
        """F-0003 A41: free places and nothing ready: one trace line, ready 0, free 2, launched 0, no reason."""
        with project(world(slots="2")) as where:
            code, out, _, _ = self.tick(where, Gh([ticket(1, assignees=("someone",))]))
            trace = self.trace()
        self.assertEqual(code, 0)
        self.assertIn("SELECTION: aucune", out)
        self.assertEqual(len(trace), 1)
        self.assertEqual({key: trace[0].get(key) for key in ("event", "ready", "free", "launched", "reason")},
                         {"event": "tick", "ready": 0, "free": 2, "launched": 0, "reason": None})  # fmt: skip


class AutonomyClosed(TickCase):
    def assert_closed(self, on_main: dict[Path, str], in_tree: dict[Path, str] | None = None) -> str:
        with project(on_main, in_tree) as where:
            code, out, err, gh = self.tick(where)
            trace = self.trace()
        self.assertEqual(code, 0, err)
        self.assertIn("aucun agent lancé", out)
        self.assertEqual(gh.calls, [])
        self.assertEqual([(line["event"], line.get("reason"), line["launched"]) for line in trace], [("tick", "autonomy", 0)])
        return out

    def test_a44_autonomy_absent_launches_nothing_and_says_why(self) -> None:
        """F-0003 A44: no `agent-autonomy` line on `origin/main`."""
        out = self.assert_closed(world(autonomy=None))
        self.assertIn("clé `agent-autonomy` absente sur origin/main", out)

    def test_a44_autonomy_other_than_on_launches_nothing_and_quotes_the_line(self) -> None:
        """F-0003 A44: `off`, and `ON` (the only value is `on`), each named."""
        for value in ("off", "ON"):
            with self.subTest(value=value):
                out = self.assert_closed(world(autonomy=value))
                self.assertIn(f"clé `agent-autonomy` : `{value}`", out)

    def test_a44_autonomy_repeated_launches_nothing(self) -> None:
        """F-0003 A44 and G1: two lines, even two `on`, are not the one line that opens autonomy."""
        twice = world()
        twice[GUARD_PATH] += entry("agent-autonomy", "on")
        out = self.assert_closed(twice)
        self.assertIn("`on` ; `on`", out)

    def test_a44_autonomy_is_read_on_origin_main_not_in_the_working_tree(self) -> None:
        """F-0003 A44 and A7: an agent that writes `on` in its tree does not open autonomy before the merge."""
        self.assert_closed(world(autonomy="off"), in_tree={GUARD_PATH: world(autonomy="on")[GUARD_PATH]})


class Paused(TickCase):
    def assert_paused(self, text: str | None, fragment: str) -> None:
        with project(world()) as where:
            switch = where / ".claude" / "PAUSED"
            switch.parent.mkdir(parents=True)
            if text is None:
                switch.mkdir()  # a switch that exists and cannot be read as a file
            else:
                switch.write_text(text, encoding="utf-8")
            code, out, err, gh = self.tick(where)
            trace = self.trace()
        self.assertEqual(code, 0, err)
        self.assertIn("aucun agent lancé", out)
        self.assertIn(fragment, out)
        self.assertEqual(gh.calls, [])
        self.assertEqual([(line["event"], line.get("reason"), line["launched"]) for line in trace], [("tick", "paused", 0)])
        self.assertNotIn("CI down", json.dumps(trace), "the text of the file stays out of the trace (T10)")

    def test_a45_a_paused_project_launches_nothing_and_cites_the_reason_of_the_file(self) -> None:
        """F-0003 A45: `.claude/PAUSED` present: the text of the file is the reason."""
        self.assert_paused("CI down since 09:00\n", ".claude/PAUSED : CI down since 09:00")

    def test_a45_an_empty_switch_still_pauses_and_says_no_reason_was_written(self) -> None:
        """F-0003 A45: the file alone pauses."""
        self.assert_paused("", "aucune raison écrite")

    def test_a45_a_switch_that_cannot_be_read_pauses(self) -> None:
        """F-0003 A45: the prudent side, as the pause guard has it."""
        self.assert_paused(None, "illisible")


SCRIPT = Path(__file__).resolve().parents[1] / "plugins" / "forge" / "scripts" / "dispatch.py"


@unittest.skipIf(os.name == "nt", "the stand-in `gh` is a POSIX shell script")
class AsAProcess(TickCase):
    """The command as the host's timer runs it: a process, a real `gh` lookup on PATH, the exit code it ends with."""

    def run_script(self, where: Path, gh_exit: int | None) -> tuple[subprocess.CompletedProcess[str], list[str]]:
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "gh.log"
            bin_dir = Path(folder) / "bin"
            bin_dir.mkdir()
            if gh_exit is not None:
                fake = bin_dir / "gh"
                fake.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\nexit {gh_exit}\n', encoding="utf-8")
                fake.chmod(0o755)
            env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
            done = subprocess.run(
                [sys.executable, str(SCRIPT), "tick", str(where)], env=env, capture_output=True, text=True, encoding="utf-8", timeout=60,
            )  # fmt: skip
            calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
        return done, calls

    def test_s16_a_project_without_the_keys_exits_0_and_never_runs_gh(self) -> None:
        """F-0003 A43 and section 16 (code 0): the long session is kept, `gh` is not called."""
        with project({USINE: "# Usine\n"}) as where:
            done, calls = self.run_script(where, gh_exit=1)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("sans objet (clé `dispatch-command` absente)", done.stdout)
        self.assertEqual(calls, [])

    def test_s16_a_gh_that_fails_exits_1_after_one_read(self) -> None:
        """F-0003 A46 (reachable part) and section 16 (code 1)."""
        with project(world()) as where:
            done, calls = self.run_script(where, gh_exit=1)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].startswith("api --paginate"), calls)
        self.assertNotIn("SELECTION", done.stdout)

    def test_s16_a_key_that_cannot_be_read_exits_2_and_never_runs_gh(self) -> None:
        """F-0003 section 16 (code 2)."""
        with project(world(slots="many")) as where:
            done, calls = self.run_script(where, gh_exit=0)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("agent-slots", done.stderr)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
