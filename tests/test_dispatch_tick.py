"""F-0003 A40 to A46, C06, C07 (ikoro-labs/forge#407, part 8a): the tick that reads and launches nothing.

`dispatch.main(["tick", project], run=gh)` reads the keys as `origin/main` holds them, `.claude/PAUSED`, the
ready tickets and the places the local locks leave free; it selects what a launch would take and writes one
trace line. It launches nothing, claims nothing and writes nothing to GitHub. `gh` is a stand-in, never the real
one; every repository is a temporary one, under a temporary HOME, without the CLAUDE_ or GIT_ variables of the
session running the tests.
"""

import io
import json
import os
import unittest
from collections.abc import Mapping
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (puts the plugin's hooks and scripts on the import path)
from dispatch import main as dispatch_main
from test_usine_guard_file import USINE, entry, git, project
from usine import GUARD_PATH

KEYS_ON_MAIN = (
    entry("dispatch-command", "run-agent {feature} {ticket} {name}")
    + entry("agent-slots", "2")
    + entry("agent-autonomy", "on")
)
TICK_KEY = entry("dispatch-tick", "5 min")


class Gh:
    """`gh` answered from fixtures; every call is kept, so a test can say what was asked and that nothing was written."""

    def __init__(self, items: list[dict] | None = None, fail: bool = False) -> None:
        self.items = items or []
        self.fail = fail
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], cwd: Path) -> str:
        self.calls.append(argv)
        if self.fail:
            raise RuntimeError("`gh api --paginate` a échoué : stand-in")
        return json.dumps(self.items)


def world(
    autonomy: str | None = "on", slots: str = "2", tick: str | None = "5 min", command: str | None = "run-agent {ticket}"
) -> dict[Path, str]:
    """The two files on `origin/main`: the guard file holds the keys that bound the agent, `usine.md` the free one."""
    guard = (entry("dispatch-command", command) if command is not None else "") + entry("agent-slots", slots)
    guard += entry("agent-autonomy", autonomy) if autonomy is not None else ""
    return {GUARD_PATH: guard, USINE: entry("dispatch-tick", tick) if tick is not None else "# Usine\n"}


class TickCase(unittest.TestCase):
    """A repository under an isolated HOME, a stand-in `gh`, and a `tick` that returns its code and its output."""

    def setUp(self) -> None:
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in [key for key in os.environ if key.startswith(("CLAUDE_", "GIT_"))]:
            del os.environ[name]

    def tick(self, where: Path, gh: Gh | None = None) -> tuple[int, str, str, Gh]:
        gh = gh if gh is not None else Gh()
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = dispatch_main(["tick", str(where)], run=gh)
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


if __name__ == "__main__":
    unittest.main()
