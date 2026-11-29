"""ikoro-labs/forge#424, F-0003 A5: the clock of a subagent alerts at 20 min and stops it at 45 min.

The key `agent-clock` is read on the `origin/main` of a temporary repository, the state goes to a
temporary `CLAUDE_PLUGIN_DATA`, and the only thing replaced is the host's clock: the hook is played
through its entry point, with the event on standard input.
"""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple
from unittest import mock

import support  # puts the hooks on sys.path and redirects the refusals journal
from guard_agent_clock import STOP, main
from test_usine_guard_file import (
    GUARD_PATH,
    USINE,
    entry,
    environment,
    git,
    lose_the_guard_file,
    project,
)

DECLARED = entry("agent-clock", "20 | 45")
ALERT = (
    "forge (guard_agent_clock): 20 minutes elapsed. At 45, tools are refused, commit and push included."
    " If coding, commit and push green work now. Finish or return, stating what remains."
)
T0 = 1_000_000.0


class Played(NamedTuple):
    code: int
    out: str
    err: str


class Clock:
    """A project that declares the key, and the hook played at a given minute after `T0`."""

    def __init__(self, where: Path, data: Path | None) -> None:
        self.where = where
        self.data = data

    def play(self, minute: float, **event: object) -> Played:
        sent: dict[str, object] = {
            "hook_event_name": "PreToolUse", "tool_name": "Bash", "agent_id": "a1", "cwd": str(self.where),
        }  # fmt: skip
        sent.update(event)
        return self.send(minute, json.dumps({name: value for name, value in sent.items() if value is not None}))

    def send(self, minute: float, raw: str) -> Played:
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_")}
        if self.data is not None:
            env["CLAUDE_PLUGIN_DATA"] = str(self.data)
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch("sys.stdin", io.StringIO(raw)),
            mock.patch("time.time", return_value=T0 + minute * 60),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            code = main()
        return Played(code, out.getvalue(), err.getvalue())


@contextmanager
def clock(on_main: Mapping[Path, str] | None = None, in_tree: Mapping[Path, str] | None = None) -> Iterator[Clock]:
    with project({GUARD_PATH: DECLARED} if on_main is None else on_main, in_tree) as where:
        with tempfile.TemporaryDirectory() as data:
            yield Clock(where, Path(data))


class AgentClock(unittest.TestCase):
    def assertAlert(self, played: Played, text: str) -> None:  # noqa: N802 - named like the assertions of unittest
        """The call passes and hands `text` to the agent as the context of its tool call."""
        self.assertEqual((played.code, played.err), (0, ""))
        self.assertNotEqual(played.out, "", "no alert on standard output")
        expected = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}
        self.assertEqual(json.loads(played.out), expected)


class TheAlert(AgentClock):
    def test_f0003_a5_a_subagent_is_alerted_once_at_20_minutes(self) -> None:
        """F-0003 A5: silent up to 19 min 59, the alert at 20 min, then silent; every call passes."""
        with clock() as agent:
            self.assertEqual(agent.play(0), Played(0, "", ""))
            self.assertEqual(agent.play(19.99), Played(0, "", ""))
            self.assertAlert(agent.play(20), ALERT)
            self.assertEqual(agent.play(21), Played(0, "", ""))


class TheStop(AgentClock):
    def test_f0003_a5_tools_are_refused_from_45_minutes_and_the_refusal_says_what_to_return(self) -> None:
        """F-0003 A5: 44 min 59 passes; at 45 min and after, every call is refused, commit and push included."""
        with clock() as agent:
            agent.play(0)
            self.assertEqual(agent.play(44.99).code, 0)
            for minute in (45, 300):
                stopped = agent.play(minute, tool_input={"command": "git push origin HEAD:feat/x"})
                self.assertEqual((stopped.code, stopped.out), (2, ""), f"minute {minute}")
                for phrase in (
                    "Blocked by the forge plugin (guard_agent_clock): 45 minutes elapsed",
                    "commit and push included",
                    "your worktree stays as it is",
                    "`RESULT: FAILED`",
                    "`COMMAND: agent-clock`",
                    "`STATE:`",
                    "A judge returns no verdict",
                ):
                    self.assertIn(phrase, stopped.err)


class WhoHasAClock(AgentClock):
    def test_f0003_a5_the_main_session_has_no_clock_even_when_the_key_cannot_be_read(self) -> None:
        """F-0003 A5: a call without `agent_id` is the main session's: it passes after 45 min and keeps no state."""
        for on_main in (DECLARED, entry("agent-clock", "broken")):
            with self.subTest(on_main=on_main), clock({GUARD_PATH: on_main}) as agent:
                for minute in (0, 20, 300):
                    self.assertEqual(agent.play(minute, agent_id=None), Played(0, "", ""))
                assert agent.data is not None  # noqa: S101 - narrows the type, `clock` always gives a folder
                self.assertEqual(list(agent.data.iterdir()), [])

    def test_f0003_a5_the_two_tools_that_return_a_report_pass_after_45_minutes(self) -> None:
        """F-0003 A5: a stopped agent still hands its report back (`SubagentHandback`, `SendMessage`)."""
        with clock() as agent:
            agent.play(0)
            for tool in ("SubagentHandback", "SendMessage"):
                with self.subTest(tool=tool):
                    self.assertEqual(agent.play(60, tool_name=tool), Played(0, "", ""))
            self.assertEqual(agent.play(60, tool_name="Read").code, 2)


class EachAgentItsOwnClock(AgentClock):
    def test_f0003_a5_the_clock_runs_per_agent_from_its_first_call_when_no_start_was_seen(self) -> None:
        """F-0003 A5: `a2`, first seen at minute 40, is alerted at 60 and stopped at 85; `a1` is stopped at 45."""
        with clock() as agent:
            agent.play(0, agent_id="a1")
            self.assertEqual(agent.play(40, agent_id="a2"), Played(0, "", ""))
            self.assertEqual(agent.play(45, agent_id="a1").code, 2)
            self.assertEqual(agent.play(59, agent_id="a2"), Played(0, "", ""))
            self.assertAlert(agent.play(60, agent_id="a2"), ALERT)
            self.assertEqual(agent.play(85, agent_id="a2").code, 2)

    def test_f0003_a5_subagent_start_starts_the_clock_again_and_arms_the_alert_again(self) -> None:
        """F-0003 A5: a `SubagentStart` at minute 50 (a resumed agent): alert at 70, stop at 95, nothing printed."""
        with clock() as agent:
            agent.play(0)
            self.assertAlert(agent.play(20), ALERT)
            self.assertEqual(agent.play(45).code, 2)
            started = agent.play(50, hook_event_name="SubagentStart", tool_name=None)
            self.assertEqual(started, Played(0, "", ""))
            self.assertEqual(agent.play(69), Played(0, "", ""))
            self.assertAlert(agent.play(70), ALERT)
            self.assertEqual(agent.play(94).code, 0)
            self.assertEqual(agent.play(95).code, 2)

    def test_f0003_a5_the_clock_runs_from_subagent_start_not_from_the_first_call(self) -> None:
        """F-0003 A5: started at minute 0, first call at minute 30: alerted then, stopped at 45."""
        with clock() as agent:
            agent.play(0, hook_event_name="SubagentStart", tool_name=None)
            self.assertAlert(agent.play(30), ALERT)
            self.assertEqual(agent.play(45).code, 2)


class TheKey(AgentClock):
    def test_f0003_a5_without_the_key_the_step_does_not_apply(self) -> None:
        """F-0003 A5: no `agent-clock` on `origin/main`: nothing is said or refused after 300 min, no state."""
        with clock({GUARD_PATH: entry("run-limits", "2000 | 300")}) as agent:
            for minute in (0, 20, 300):
                self.assertEqual(agent.play(minute), Played(0, "", ""))
            assert agent.data is not None  # noqa: S101 - narrows the type, `clock` always gives a folder
            self.assertEqual(list(agent.data.iterdir()), [])

    def test_f0003_a5_the_working_tree_cannot_lift_the_clock(self) -> None:
        """F-0003 A5: `999 | 1000` written on disk changes nothing: `origin/main` says 20 and 45."""
        lifted = entry("agent-clock", "999 | 1000")
        with clock(in_tree={GUARD_PATH: lifted, USINE: lifted}) as agent:
            agent.play(0)
            self.assertAlert(agent.play(20), ALERT)
            self.assertEqual(agent.play(45).code, 2)

    def test_f0003_a5_a_local_ref_named_origin_main_cannot_lift_the_clock(self) -> None:
        """F-0003 A5: a branch or a tag `origin/main` on a commit without the key: the remote ref still counts."""
        for command in ("branch", "tag"):
            with self.subTest(command=command), clock() as agent:
                home = agent.where.parent / "home"
                git(agent.where, home, "rm", "-q", "--cached", GUARD_PATH.as_posix())
                git(agent.where, home, "commit", "-q", "-m", "a commit without the key")
                git(agent.where, home, command, "origin/main")
                agent.play(0)
                self.assertAlert(agent.play(20), ALERT)
                self.assertEqual(agent.play(45).code, 2)


class FailsClosed(AgentClock):
    def assertRefused(self, played: Played, *phrases: str) -> None:  # noqa: N802 - named like unittest's
        self.assertEqual((played.code, played.out), (2, ""), played.err)
        for phrase in ("Blocked by the forge plugin (guard_agent_clock): ", *phrases):
            self.assertIn(phrase, played.err)

    def test_f0003_a5_a_key_that_is_not_two_ordered_minutes_refuses_the_subagent_s_call(self) -> None:
        """F-0003 A5: any other value than one `<alert> | <stop>`, 0 < alert < stop, refuses at minute 0."""
        values = ["20", "45 | 20", "45 | 45", "0 | 45", "-1 | 45", "20 | x", "20 | 45 | 60", "2.5 | 45", "² | 45"]
        cases = [entry("agent-clock", value) for value in values]
        cases.append(entry("agent-clock", "20 | 45") + entry("agent-clock", "30 | 60"))
        for declared in cases:
            with self.subTest(declared=declared), clock({GUARD_PATH: declared}) as agent:
                self.assertRefused(agent.play(0), "key `agent-clock`", "is not `<alert> | <stop>`")

    def test_f0003_a5_a_clock_that_cannot_be_kept_refuses_the_call(self) -> None:
        """F-0003 A5: no `CLAUDE_PLUGIN_DATA`, or a folder that cannot be made: refused, not let through."""
        with clock() as agent, tempfile.NamedTemporaryFile() as occupied:
            for data in (None, Path(occupied.name)):
                with self.subTest(data=data):
                    agent.data = data
                    self.assertRefused(agent.play(0), "could not keep the clock")

    def test_f0003_a5_a_start_that_cannot_be_read_back_refuses_the_call(self) -> None:
        """F-0003 A5: a state holding no finite number would never expire: it is refused."""
        for text in ("", "soon", "nan", "inf", "-inf"):
            with self.subTest(text=text), clock() as agent:
                agent.play(0)
                assert agent.data is not None  # noqa: S101 - narrows the type, `clock` always gives a folder
                for state in agent.data.rglob("*"):
                    if state.is_file():
                        state.write_text(text, encoding="ascii")
                self.assertRefused(agent.play(1), "could not keep the clock")

    def test_f0003_a5_a_guard_file_git_cannot_read_refuses_when_the_disk_names_the_key(self) -> None:
        """F-0003 A5: the ref lists the guard file and git cannot read it: the declared clock cannot be told."""
        with clock() as agent:
            lose_the_guard_file(agent.where, agent.where.parent / "home")
            self.assertRefused(agent.play(0), "cannot be read", "so the key `agent-clock` cannot be told")
            (agent.where / GUARD_PATH).unlink()
            (agent.where / GUARD_PATH).mkdir()
            self.assertRefused(agent.play(0), "cannot be told")

    def test_f0003_a5_a_project_that_never_named_the_key_is_not_stopped_by_an_unreadable_guard_file(self) -> None:
        """F-0003 A5: git cannot read the guard file and no file on disk names the key: the step does not apply."""
        with clock({GUARD_PATH: entry("run-limits", "2000 | 300")}) as agent:
            lose_the_guard_file(agent.where, agent.where.parent / "home")
            self.assertEqual(agent.play(0), Played(0, "", ""))

    def test_f0003_a5_an_event_that_cannot_be_read_is_refused(self) -> None:
        """F-0003 A5: no JSON object on standard input: the hook cannot tell whose call it is, and refuses."""
        with clock() as agent:
            for raw in ("", "not json", "[1]", "null"):
                with self.subTest(raw=raw):
                    self.assertRefused(agent.send(0, raw), "could not read the event")


class TheStateOfTheClock(unittest.TestCase):
    def test_f0003_a5_the_installation_page_names_both_files_an_alerted_agent_keeps(self) -> None:
        """F-0003 A5: a start per agent, a marker beside it from the alert until the clock starts again."""
        with clock() as agent:
            assert agent.data is not None  # noqa: S101 - narrows the type, `clock` always gives a folder
            folder = agent.data / "agent-clock"
            agent.play(0)
            self.assertEqual(sorted(file.suffix for file in folder.iterdir()), [""])
            agent.play(20)
            self.assertEqual(sorted(file.suffix for file in folder.iterdir()), ["", ".alerted"])
            agent.play(21, hook_event_name="SubagentStart", tool_name=None)
            self.assertEqual(sorted(file.suffix for file in folder.iterdir()), [""])
        page = " ".join((support.REPO_ROOT / "docs" / "installation.md").read_text(encoding="utf-8").split())
        for phrase in (
            "par agent, un fichier de départ",
            "à l'alerte, un second fichier à côté, `<empreinte>.alerted`, retiré quand l'horloge repart",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, page)


def skill(name: str, start: str, end: str) -> str:
    """The text of the skill `name` from `start` to `end`, on one line."""
    text = (support.PLUGIN / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
    part = text[text.index(start) :]
    return " ".join(part[: part.index(end)].split())


class TheSkillsSayWhatAStopDoes(unittest.TestCase):
    def assertSays(self, text: str, *phrases: str) -> None:  # noqa: N802 - named like the assertions of unittest
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def stopped_coder(self) -> str:
        launch = skill("feature-build", "## 2. Lancer les coders", "## 3. Relire et fusionner")
        self.assertIn("- `RESULT: FAILED` avec `COMMAND: agent-clock`", launch)
        return launch.split("- `RESULT: FAILED` avec `COMMAND: agent-clock`", 1)[1]

    def test_f0003_a5_a_first_stop_of_a_coder_is_no_incident_and_a_new_coder_takes_the_pushed_branch(self) -> None:
        """F-0003 A5: no incident; a new coder on the same part, from the pushed branch, the worktree left."""
        self.assertSays(
            self.stopped_coder(),
            "pas un incident",
            "un `forge:coder` neuf sur la même partie",
            "repart de la branche poussée",
            "Le worktree modifié de l'agent arrêté reste",
        )

    def test_f0003_a5_a_second_stop_leaves_the_ticket_to_the_human_and_the_pass_goes_on(self) -> None:
        """F-0003 A5: comment, label on ticket and PR, claim and lock released, next ticket."""
        self.assertSays(
            self.stopped_coder(),
            "Second arrêt sur la même partie",
            "ce qui est poussé et ce qui reste",
            "`needs-your-attention` sur le ticket et sur sa PR",
            "retire `agent-claimed` et l'assignation",
            'agent_lock.py" release . <n>',
            "passes au ticket suivant",
        )

    def test_f0003_a5_a_sync_or_a_fix_stopped_by_the_clock_is_no_incident(self) -> None:
        """F-0003 A5: the incident stops of the review step leave out `COMMAND: agent-clock`."""
        review = skill("feature-build", "## 3. Relire et fusionner", "## 3 bis.")
        self.assertEqual(review.count("`FAILED` hors `COMMAND: agent-clock` (étape 2)"), 3)
        self.assertIn("l'arrêt de l'horloge", review.split("`needs-your-attention` sans fusion", 1)[1])

    def test_f0003_a5_a_pinned_agent_stops_on_the_second_stop(self) -> None:
        """F-0003 A5: a pinned agent has no next ticket: the second stop ends it."""
        pinned = skill("feature-build", "**L'arrêt.** Quand la PR est fusionnée", "sans `--ticket`.")
        self.assertIn("sur un second arrêt de l'horloge", pinned)

    def test_f0003_a5_a_stopped_judge_gives_no_verdict_and_no_round_and_is_launched_once_more(self) -> None:
        """F-0003 A5: the line the refusal asks of a judge is the one `qc` reads; one relaunch, then the label."""
        line = "agent-clock: stopped, no verdict"
        self.assertIn(line, STOP)
        self.assertSays(
            skill("qc", "## Étapes", "## Autonomie"),
            f"**Un juge arrêté par l'horloge.** Un rapport qui s'ouvre par `{line}`",
            "aucun verdict posté, aucun tour de revue consommé",
            "Relance une fois",
            "Second arrêt",
            "`needs-your-attention` sur la PR et sur son ticket",
            "`release-review <projet>`",
        )


def declared(event: str) -> dict[str, object]:
    """The one entry of `hooks.json` that runs the clock on `event`, with its matcher."""
    hooks = json.loads((support.PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    found = [
        {**hook, "matcher": group.get("matcher")}
        for group in hooks.get(event, [])
        for hook in group["hooks"]
        if "guard_agent_clock.py" in hook["command"]
    ]
    assert len(found) == 1, f"{event}: {found}"  # noqa: S101 - a test helper
    return found[0]


class TheWiring(unittest.TestCase):
    def test_f0003_a5_every_tool_but_the_two_that_return_a_report_passes_through_the_clock(self) -> None:
        """F-0003 A5: the matcher leaves out `SubagentHandback` and `SendMessage`, and no other tool."""
        matcher = str(declared("PreToolUse")["matcher"])
        for tool in ("Bash", "Read", "Write", "Edit", "Grep", "Agent", "Skill", "mcp__github__merge_pull_request"):
            self.assertRegex(tool, matcher)
        for tool in ("SubagentHandback", "SendMessage"):
            self.assertNotRegex(tool, matcher)

    def test_f0003_a5_the_entry_turns_a_failure_into_a_refusal(self) -> None:
        """F-0003 A5: `|| exit 2`, `"onFailure": "block"` and a `timeout`; the same script at `SubagentStart`."""
        found = declared("PreToolUse")
        self.assertTrue(str(found["command"]).endswith("|| exit 2"), found["command"])
        self.assertEqual((found["onFailure"], found["timeout"]), ("block", 60))
        self.assertIsNone(declared("SubagentStart")["matcher"])

    @unittest.skipUnless(os.name == "posix", "the command of hooks.json is written for a POSIX shell")
    def test_f0003_a5_the_commands_of_hooks_json_run_the_clock_as_processes(self) -> None:
        """F-0003 A5: the real commands keep a start and pass; a broken key, or no script, exits 2."""
        start = {"hook_event_name": "SubagentStart", "agent_id": "a1", "agent_type": "forge:coder"}
        call = {"hook_event_name": "PreToolUse", "agent_id": "a1", "tool_name": "Bash"}
        with clock() as agent:
            assert agent.data is not None  # noqa: S101 - narrows the type, `clock` always gives a folder
            for event in (start, call):
                done = run_entry(str(event["hook_event_name"]), agent, {**event, "cwd": str(agent.where)})
                self.assertEqual((done.returncode, done.stdout), (0, ""), done.stderr)
            self.assertTrue([path for path in agent.data.rglob("*") if path.is_file()], "no state was kept")
            missing = run_entry("PreToolUse", agent, {**call, "cwd": str(agent.where)}, plugin=agent.data / "none")
            self.assertEqual(missing.returncode, 2, missing.stderr)
        with clock({GUARD_PATH: entry("agent-clock", "broken")}) as agent:
            done = run_entry("PreToolUse", agent, {**call, "cwd": str(agent.where)})
            self.assertEqual(done.returncode, 2, done.stderr)
            self.assertIn("is not `<alert> | <stop>`", done.stderr)


def run_entry(
    event: str, agent: Clock, payload: Mapping[str, object], plugin: Path = support.PLUGIN
) -> subprocess.CompletedProcess[str]:
    """The command `hooks.json` declares for `event`, run by a shell under the temporary HOME of the project."""
    assert agent.data is not None  # noqa: S101 - narrows the type, `clock` always gives a folder
    env = environment(agent.where.parent / "home")
    env.update(CLAUDE_PLUGIN_ROOT=str(plugin), CLAUDE_PLUGIN_DATA=str(agent.data))
    return subprocess.run(  # noqa: S602 - the command line of hooks.json, as Claude Code runs it, in a shell
        str(declared(event)["command"]),
        shell=True,
        input=json.dumps(payload),
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


if __name__ == "__main__":
    unittest.main()
