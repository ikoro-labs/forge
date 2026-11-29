"""F-0003 A40 to A56 (ikoro-labs/forge#407, part 8b): the claim of a ready ticket, the launch, the relaunch, the cap.

`dispatch.main(["tick", project], run=gh, launch=launch, stop=stop)` claims a ready ticket by a local lock (taken first),
an assignee and the `agent-claimed` label, launches the agent by `dispatch-command`, writes the agent's pid over the
lock, then one trace line. A claim that fails at any step is undone. `gh` keeps the issues in memory, `launch` and
`stop` are spies: no agent is started, except by the one test that runs the script as a process with a stand-in `gh`
and a stand-in agent on PATH.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from unittest import mock

import support  # noqa: F401  (puts the plugin's hooks and scripts on the import path)
from agent_lock import lock_path, read
from dispatch import spawn, terminate
from handoff_header import process_alive, process_start
from handoff_relay import detached
from handoff_trigger import state_dir
from test_dispatch_tick import SCRIPT, Gh, Launch, TickCase, selected, ticket, world
from test_usine_guard_file import git, project

HUMAN_TOKEN = "ghp_the_human_token"
IDENTITY = ("forge-agent[bot]", "printf ghs_installation_token")
ATTENTION = "needs-your-attention"


def claimed(number: int = 12, labels: tuple[str, ...] = ("agent-claimed",), assignees: tuple[str, ...] = ("bot",)) -> dict:
    """A ticket as a first tick left it: claimed, assigned to the agent's account, no longer `ready-for-agent`."""
    return ticket(number, labels=labels, assignees=assignees)


def marked(count: int) -> list[str]:
    return [f"<!-- forge-dispatch relaunch {n} -->\nforge-dispatch: relaunch {n}" for n in range(1, count + 1)]


def pull(number: int, body: str, labels: tuple[str, ...] = (), state: str = "open", merged: bool = False) -> dict:
    return {
        "number": number, "state": state, "body": body, "labels": [{"name": name} for name in labels],
        "merged_at": "2026-11-28T10:00:00Z" if merged else None,
    }  # fmt: skip


class Vanishing(Launch):
    """A launch after which the lock is gone: `attach` finds nothing to write the agent's pid over."""

    lock: Path

    def __call__(self, argv: list[str], cwd: Path, env: Mapping[str, str], run: object = None) -> int:
        self.lock.unlink()
        return super().__call__(argv, cwd, env)


class ClaimCase(TickCase):
    def setUp(self) -> None:
        super().setUp()
        self.sleepers: list[subprocess.Popen[bytes]] = []
        self.addCleanup(self.reap)

    def reap(self) -> None:
        for process in self.sleepers:
            process.kill()
            process.wait()

    def agent_pid(self) -> int:
        """A live process other than the tick's: the pid a launch answers."""
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.sleepers.append(process)
        return process.pid

    def dead_pid(self) -> int:
        process = subprocess.Popen([sys.executable, "-c", "pass"])
        process.wait()
        return process.pid

    def lock_file(self, where: Path, number: int | str) -> Path:
        return lock_path(Path(os.path.realpath(where)), str(number))

    def put_lock(self, where: Path, number: int | str = 12, live: bool = False, text: str | None = None) -> None:
        """A lock an earlier tick left: dead by default, held by this process when `live`, or `text` as it stands."""
        path = self.lock_file(where, number)
        path.parent.mkdir(parents=True, exist_ok=True)
        pid = os.getpid() if live else self.dead_pid()
        fields = {"ticket": str(number), "pid": pid, "start": process_start(pid) if live else "1", "name": f"forge-dispatch-{number}"}
        path.write_text(json.dumps(fields) if text is None else text, encoding="utf-8")

    def events(self, trace: list[dict] | None = None) -> list[tuple[str, int | None, int | None]]:
        return [(line["event"], line.get("ticket"), line.get("attempt")) for line in trace or self.trace()]

    def with_fake_gh(self) -> None:
        """`lookup_user_id` runs `gh api users/<login>` by itself: a stand-in `gh` first on PATH answers the id."""
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / "gh").write_text("#!/bin/sh\necho 4242\n", encoding="utf-8")
        (folder / "gh").chmod(0o755)
        os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"


class Launching(ClaimCase):
    def test_a40_a_ready_ticket_is_claimed_then_launched_and_the_lock_names_the_agent(self) -> None:
        """F-0003 A40 (launch), A51: claim, then the lock holds the agent; run from a linked worktree, it starts in its own worktree of the main checkout."""
        self.launch = Launch(pid=self.agent_pid())
        with project(world()) as where:
            git(where, Path(os.environ["HOME"]), "worktree", "add", "-q", str(where.parent / "linked"), "-b", "feat/y")
            code, out, err, gh = self.tick(where.parent / "linked", Gh([ticket(12)]))
            lock = read(self.lock_file(where, 12))
            self.assertEqual(code, 0, err)
            self.assertEqual(gh.assignees(12), ["bot"], "no `agent-login`: the account of the token")
            self.assertIn("agent-claimed", gh.labels(12))
            self.assertEqual([(call[0], call[1]) for call in self.launch.calls], [(["run-agent", "12"], Path(os.path.realpath(where)) / ".claude" / "worktrees" / "forge-dispatch-12")])
            assert lock is not None
            self.assertEqual((lock.pid, lock.start, lock.name), (self.launch.pid, process_start(self.launch.pid), "forge-dispatch-12"))
        self.assertEqual(selected(out), [12])
        self.assertIn("agents lancés : 1", out)

    @unittest.skipIf(os.name == "nt", "the child ends by SIGTERM, whose status is read the POSIX way")
    def test_a46_terminate_ends_a_live_process_and_answers_for_one_already_gone(self) -> None:
        """F-0003 A46: the agent launched in vain is stopped for real; a pid already gone is no error."""
        pid = self.agent_pid()
        terminate(pid)
        self.assertEqual(self.sleepers[-1].wait(timeout=30), -signal.SIGTERM)
        terminate(pid)

    def test_a40_the_command_fields_are_the_feature_the_ticket_and_the_name(self) -> None:
        """F-0003 A40 (launch), G1: `{feature}` from the `Feature:` line of the ticket, `{ticket}`, `{name}`."""
        with project(world(command="run-agent {feature} {ticket} {name}")) as where:
            self.tick(where, Gh([ticket(12)]))
        self.assertEqual(self.launch.calls[0][0], ["run-agent", "F-0003", "12", "forge-dispatch-12"])

    def test_a40_a_ticket_without_a_feature_line_is_skipped_when_the_command_needs_one(self) -> None:
        """F-0003 A40 (launch): a command that names `{feature}` is not filled with a guess; the next ticket goes on."""
        with project(world(command="run-agent {feature} {ticket}")) as where:
            code, out, _, gh = self.tick(where, Gh([ticket(10) | {"body": "no feature here"}, ticket(20)]))
        self.assertEqual((code, selected(out), gh.assignees(10)), (0, [20], []))
        self.assertIn("#10", out)

    def test_a55_a_claim_writes_one_trace_line_with_the_ticket_and_the_attempt(self) -> None:
        """F-0003 A55: `claim`, the ticket and attempt 1, before the line of the tick; no command, no token."""
        with project(world()) as where:
            self.tick(where, Gh([ticket(12)]))
            trace = self.trace()
        self.assertEqual(self.events(trace), [("claim", 12, 1), ("tick", None, None)])
        self.assertEqual(trace[1]["launched"], 1)
        self.assertNotIn("run-agent", json.dumps(trace))

    def test_a42_a_second_tick_on_the_same_state_launches_nothing_more(self) -> None:
        """F-0003 A42: the first agent is alive; the tick keeps no state, it reads the assignee, the label and the lock."""
        self.launch = Launch(pid=self.agent_pid())
        gh = Gh([ticket(12)])
        with project(world()) as where:
            self.tick(where, gh)
            code, out, err, _ = self.tick(where, gh)
        self.assertEqual((code, len(self.launch.calls)), (0, 1), err)
        self.assertIn("agents lancés : 0", out)
        self.assertEqual(sum(1 for call in gh.writes() if "assignees" in " ".join(call)), 1)

    def test_a54_a_ready_ticket_whose_lock_is_held_is_left_and_the_next_one_goes(self) -> None:
        """F-0003 A54, A42: a live lock on a ready ticket means a second tick is on it; this tick takes the next one."""
        with project(world(slots="3")) as where:
            self.put_lock(where, 10, live=True)
            before = self.lock_file(where, 10).read_bytes()
            code, out, err, gh = self.tick(where, Gh([ticket(10), ticket(20)]))
            kept = self.lock_file(where, 10).read_bytes()
        self.assertEqual((code, selected(out), gh.assignees(10), kept), (0, [20], [], before), err)

    def test_c06_a_capped_ticket_is_not_ready_again_at_the_next_tick(self) -> None:
        """F-0003 A53, C06 (departure): at the cap the ticket keeps `ready-for-agent` and loses its claim; it is the human's."""
        gh = Gh([claimed(labels=("ready-for-agent", "agent-claimed"))], comments={12: marked(1)})
        with project(world(cap="1")) as where:
            self.put_lock(where)
            self.tick(where, gh)
            writes = len(gh.writes())
            code, out, err, _ = self.tick(where, gh)
        self.assertEqual(sorted(gh.labels(12)), [ATTENTION, "ready-for-agent"])
        self.assertEqual((code, self.launch.calls, len(gh.writes()), selected(out)), (0, [], writes, []), err)


class Identity(ClaimCase):
    @unittest.skipIf(os.name == "nt", "the stand-in `gh` is a POSIX shell script")
    def test_a51_with_an_identity_the_assignee_is_agent_login_and_the_agent_gets_the_app_environment(self) -> None:
        """F-0003 A51, A13: `agent-login` is the assignee; the agent's `GH_TOKEN` is the installation token, never the human's."""
        self.with_fake_gh()
        os.environ["GH_TOKEN"] = HUMAN_TOKEN
        with project(world(identity=IDENTITY)) as where:
            code, out, err, gh = self.tick(where, Gh([ticket(12)]))
            trace = json.dumps(self.trace())
        self.assertEqual((code, gh.assignees(12)), (0, ["forge-agent[bot]"]), err)
        env = self.launch.calls[0][2]
        self.assertEqual(env["GH_TOKEN"], "ghs_installation_token")
        self.assertNotIn(HUMAN_TOKEN, json.dumps(env))
        self.assertIn("CLAUDE_ENV_FILE", env)
        for text in (out, err, trace):
            self.assertNotIn("ghs_installation_token", text)

    def test_a51_an_identity_that_cannot_be_built_claims_nothing_and_exits_2(self) -> None:
        """F-0003 section 16 (code 2), A13: no token, no agent; the ticket is not touched and no lock is left."""
        with project(world(identity=(IDENTITY[0], "exit 1"))) as where:
            code, out, err, gh = self.tick(where, Gh([ticket(12)]))
            self.assertFalse(self.lock_file(where, 12).exists())
        self.assertEqual((code, self.launch.calls, gh.writes()), (2, [], []), out)
        self.assertIn("agent-token-command", err)


class Undoing(ClaimCase):
    def nothing_stays(self, where: Path, gh: Gh) -> None:
        self.assertEqual((gh.assignees(12), gh.labels(12)), ([], ["ready-for-agent"]))
        self.assertFalse(self.lock_file(where, 12).exists(), "the lock is released")
        self.assertNotIn("claim", [name for name, _, _ in self.events()])

    def test_a46_every_step_that_fails_undoes_the_claim_and_launches_nothing_more(self) -> None:
        """F-0003 A46, A51: a `gh` write, a launch, a pid without start time, an `attach` that fails: all is undone, code 1."""
        dead, agent = self.dead_pid(), self.agent_pid()
        vanish = Vanishing(pid=agent)
        cases = {  # name: (gh, launch, error text, the agent that must be stopped, the removals in order)
            "assignee write fails": (Gh([ticket(12)], fail_on=("assignees[]=",)), Launch(), "#12", None, []),
            "label write fails": (Gh([ticket(12)], fail_on=("labels[]=",)), Launch(), "#12", None, ["assignees[]=bot"]),
            "assignee ignored": (Gh([ticket(12)], drop_assignee=True), Launch(), "assigné", None, ["assignees[]=bot"]),
            "launch fails": (Gh([ticket(12)]), Launch(fail=OSError("no such program")), "no such program", None,
                             ["repos/{owner}/{repo}/issues/12/labels/agent-claimed", "assignees[]=bot"]),
            "no start time": (Gh([ticket(12)]), Launch(pid=dead), "#12", dead, ["repos/{owner}/{repo}/issues/12/labels/agent-claimed", "assignees[]=bot"]),
            "attach fails": (Gh([ticket(12)]), vanish, "#12", agent, ["repos/{owner}/{repo}/issues/12/labels/agent-claimed", "assignees[]=bot"]),
        }  # fmt: skip
        for name, (gh, launch, text, stopped, removals) in cases.items():
            with self.subTest(name), project(world()) as where:
                self.launch, self.stop = launch, mock.Mock()
                vanish.lock = self.lock_file(where, 12)
                code, out, err, _ = self.tick(where, gh)
                self.nothing_stays(where, gh)
                self.assertEqual(self.events(), [("tick", None, None)])
            self.assertEqual(code, 1, out)
            self.assertIn(text, err)
            self.assertEqual([call[-1] for call in gh.writes() if "DELETE" in call], removals, "reverse order, only what the tick set")
            if stopped is None:
                self.stop.assert_not_called()
            else:
                self.stop.assert_called_once_with(stopped)

    def test_a46_an_undo_that_fails_by_gh_goes_on_names_what_is_left_and_exits_1(self) -> None:
        """F-0003 A46 (the undo itself): each step is tried, the lock is released, stderr names what stays to remove."""
        cases = {  # the label cannot be set and the assignee not removed; a launch fails and the label is not removed
            "assignee stays": (Launch(), ("labels[]=", "-X DELETE"), (["bot"], ["ready-for-agent"]), "l'assigné `bot`"),
            "label stays": (Launch(fail=OSError("no such program")), ("labels/agent-claimed",), ([], ["ready-for-agent", "agent-claimed"]), "l'étiquette `agent-claimed`"),
        }  # fmt: skip
        for name, (launch, fail_on, left, named) in cases.items():
            with self.subTest(name), project(world()) as where:
                self.launch = launch
                code, out, err, gh = self.tick(where, Gh([ticket(12)], fail_on=fail_on))
                self.assertEqual((gh.assignees(12), gh.labels(12)), left)
                self.assertFalse(self.lock_file(where, 12).exists())
            self.assertEqual(code, 1, out)
            self.assertIn(named, err)
            self.assertIn("à retirer à la main", err)

    def test_a46_a_failed_claim_stops_the_tick_and_keeps_what_was_launched_before_it(self) -> None:
        """F-0003 A46: a `gh` that fails stops the tick at the first failure; the line of the tick says what was launched."""
        with project(world(slots="3")) as where:
            code, _, _, gh = self.tick(where, Gh([ticket(10), ticket(20)], fail_on=("issues/20/",)))
            trace = self.trace()
        self.assertEqual((code, len(self.launch.calls), gh.assignees(10)), (1, 1, ["bot"]), "the first claim stays")
        self.assertEqual([(line["event"], line.get("launched"), line.get("reason")) for line in trace], [("claim", None, None), ("tick", 1, "gh")])

    def test_a46_an_oserror_of_the_lock_or_of_the_env_folder_is_a_failed_claim_with_a_trace_line(self) -> None:
        """F-0003 A46, section 16 (code 1): a full disk is not a traceback; nothing is claimed, the tick line is written."""
        with project(world(identity=IDENTITY)) as where:  # the env folder cannot be made: a file stands in its place
            (state_dir() / "dispatch").mkdir(parents=True)
            (state_dir() / "dispatch" / "env").write_text("in the way", encoding="utf-8")
            blocked = self.tick(where, Gh([ticket(12)]))
        with project(world()) as where, mock.patch("agent_lock.claim", side_effect=OSError("disk full")):
            full = self.tick(where, Gh([ticket(12)]))
            trace = self.trace()
        for code, out, err, gh in (blocked, full):
            self.assertEqual((code, gh.writes(), self.launch.calls), (1, [], []), out)
            self.assertIn("#12", err)
            self.assertNotIn("Traceback", err)
        self.assertIn("disk full", full[2])
        self.assertEqual([(line["event"], line["launched"], line.get("reason")) for line in trace], [("tick", 0, None)])


class Relaunching(ClaimCase):
    def test_a52_an_agent_with_a_dead_lock_is_relaunched_after_a_marker_comment(self) -> None:
        """F-0003 A52, G6: the comment with the number of the relaunch comes before the launch; claim and assignee stay."""
        gh, seen = Gh([claimed()]), []
        pid = self.agent_pid()

        class Watching(Launch):
            def __call__(self, argv: list[str], cwd: Path, env: Mapping[str, str], run: object = None) -> int:
                seen.append(list(gh.comments.get(12, [])))  # what the ticket holds when the agent starts
                return super().__call__(argv, cwd, env)

        self.launch = Watching(pid=pid)
        with project(world(cap="3")) as where:
            self.put_lock(where)
            code, out, err, _ = self.tick(where, gh)
            lock, events = read(self.lock_file(where, 12)), self.events()
        self.assertEqual(code, 0, err)
        self.assertEqual([len(held) for held in seen], [1], "the marker is posted before the launch")
        self.assertIn("<!-- forge-dispatch relaunch 1 -->", seen[0][0])
        self.assertEqual(len(self.launch.calls), 1)
        self.assertEqual(self.launch.calls[0][0], ["run-agent", "12"])
        assert lock is not None
        self.assertEqual((lock.pid, events), (self.launch.pid, [("relaunch", 12, 2), ("tick", None, None)]))
        self.assertEqual([call[4] for call in gh.writes()], ["repos/{owner}/{repo}/issues/12/comments"], "no assignee, no label")
        self.assertEqual((gh.assignees(12), gh.labels(12)), (["bot"], ["agent-claimed"]))
        self.assertIn("relance 1", out)

    def test_a52_the_relaunch_count_is_the_number_of_marker_comments(self) -> None:
        """F-0003 A52, C08: one marker already, so this is relaunch 2 (the last the cap allows) and the trace says attempt 3."""
        gh = Gh([claimed()], comments={12: [*marked(1), "a human comment about <!-- something -->"]})
        with project(world(cap="2")) as where:
            self.put_lock(where)
            self.tick(where, gh)
            events = self.events()
        self.assertIn("<!-- forge-dispatch relaunch 2 -->", gh.comments[12][-1])
        self.assertEqual(events[0], ("relaunch", 12, 3))

    @unittest.skipIf(os.name == "nt", "the stand-in `gh` is a POSIX shell script")
    def test_a52_with_no_lock_only_the_assignee_agent_login_gives_a_relaunch(self) -> None:
        """F-0003 A52 (spec.md:139): no lock and `agent-login` assigned: relaunched. Without the key, or another assignee: left alone."""
        self.with_fake_gh()
        with project(world(cap="3", identity=IDENTITY)) as where:
            self.tick(where, Gh([claimed(assignees=(IDENTITY[0],))]))
        self.assertEqual(len(self.launch.calls), 1)
        for name, on_main, who in (("no key", world(cap="3"), "bot"), ("human", world(cap="3", identity=IDENTITY), "kevin")):
            with self.subTest(name), project(on_main) as where:
                gh = Gh([claimed(assignees=(who,))])
                self.tick(where, gh)
                self.assertEqual((len(self.launch.calls), gh.writes()), (1, []), "nothing launched, nothing written")
                self.assertFalse([call for call in gh.calls if "user" in call], "no `gh api user` is spent on it")

    def test_a54_a_ticket_that_is_not_dead_or_whose_pr_waits_is_left_alone(self) -> None:
        """F-0003 A52, A54: a live lock, an unreadable one, a PR that waits, a merged closing PR, the label itself, a PR that is claimed."""
        waits = pull(30, "Refs #12", labels=(ATTENTION,))
        cases: dict[str, tuple[dict[str, Any], list[dict], tuple[str, ...], str]] = {  # lock, pulls, labels, a word of the output
            "alive": ({"live": True}, [], ("agent-claimed",), ""), "unreadable": ({"text": "{broken"}, [], ("agent-claimed",), ""),
            "pr waits": ({}, [waits], ("agent-claimed",), "PR #30"),
            "pr closes it": ({}, [pull(30, "Closes #12", merged=True, state="closed")], ("agent-claimed",), "#30"),
            "ticket waits": ({}, [], ("agent-claimed", ATTENTION), ""), "claimed pull request": ({}, [], ("agent-claimed",), ""),
        }  # fmt: skip
        for name, (lock, prs, labels, word) in cases.items():
            with self.subTest(name), project(world(cap="1")) as where:
                self.put_lock(where, **lock)
                gh = Gh([claimed(labels=labels) | ({"pull_request": {}} if "pull" in name else {})], comments={12: marked(1)}, prs=prs)  # at the cap: a dead agent would be released
                _, out, _, _ = self.tick(where, gh)
                self.assertEqual((len(self.launch.calls), gh.writes()), (0, []))
                self.assertIn(word, out)

    def test_a52_the_other_prs_do_not_stop_a_relaunch(self) -> None:
        """F-0003 A52: a PR without the label, one that waits but cites another ticket, a merged `Refs`, a closed one, a closed one that waited."""
        prs = [
            pull(30, "Refs #12"), pull(31, "Closes #13", labels=(ATTENTION,)),
            pull(32, "Refs #12", merged=True, state="closed"), pull(33, "Closes #12", state="closed"),
            pull(34, "Refs #12", labels=(ATTENTION,), state="closed"),
        ]  # fmt: skip
        with project(world(cap="3")) as where:
            self.put_lock(where)
            self.tick(where, Gh([claimed()], prs=prs))
        self.assertEqual(len(self.launch.calls), 1)

    def test_a53_at_the_cap_the_ticket_is_released_and_waits_for_a_human(self) -> None:
        """F-0003 A53, C08: two relaunches counted, the cap is 2; label and assignee go, `needs-your-attention` comes."""
        gh = Gh([claimed()], comments={12: marked(2)})
        with project(world(cap="2")) as where:
            self.put_lock(where)
            code, out, err, _ = self.tick(where, gh)
            events = self.events()
        self.assertEqual((code, self.launch.calls, gh.assignees(12), sorted(gh.labels(12))), (0, [], [], [ATTENTION]), err)
        self.assertEqual(len(gh.comments[12]), 3)
        self.assertIn("2 relaunches", gh.comments[12][-1])
        self.assertNotRegex(gh.comments[12][-1], r"forge-dispatch relaunch \d")
        self.assertEqual(events, [("cap", 12, 3), ("tick", None, None)])
        self.assertIn("plafond 2", out)

    def test_a53_a_cap_of_zero_and_a_full_house_still_settle_the_ticket(self) -> None:
        """F-0003 A53: `0` is a value, not an absence; the cap launches nothing, so it does not wait for a place."""
        for name, cap, slots, comments in (("cap zero", "0", "2", []), ("no place", "1", "1", marked(1))):
            with self.subTest(name), project(world(cap=cap, slots=slots)) as where:
                self.put_lock(where)
                self.put_lock(where, 8, live=True)  # a place is taken
                gh = Gh([claimed()], comments={12: comments})
                self.tick(where, gh)
                self.assertEqual((self.launch.calls, ATTENTION in gh.labels(12)), ([], True))

    def test_a56_without_the_cap_key_nothing_is_relaunched_and_the_ticket_asks_for_a_human(self) -> None:
        """F-0003 A56: an agent dies, the key is absent: `needs-your-attention`, claim and assignee kept, the next tick leaves it."""
        gh = Gh([claimed()])
        with project(world()) as where:
            self.put_lock(where)
            code, out, err, _ = self.tick(where, gh)
            events, before = self.events(), len(gh.writes())
            self.tick(where, gh)
        self.assertEqual((code, self.launch.calls, gh.assignees(12), sorted(gh.labels(12))), (0, [], ["bot"], ["agent-claimed", ATTENTION]), err)
        self.assertIn("sans objet (clé `dispatch-relaunch-cap` absente)", out)
        self.assertEqual((events, len(gh.writes())), ([("cap", 12, 1), ("tick", None, None)], before), "a ticket that waits is the human's")

    def test_a52_a_relaunch_that_fails_to_launch_leaves_its_lock_for_the_next_tick(self) -> None:
        """F-0003 A52, A46: the launch fails; assignee, label and marker stay and the tick's lock stays, dead once the tick ends."""
        self.launch = Launch(fail=OSError("no such program"))
        gh = Gh([claimed()])
        with project(world(cap="3")) as where:
            self.put_lock(where)
            code, _, err, _ = self.tick(where, gh)
            lock = read(self.lock_file(where, 12))
            assert lock is not None
            self.assertEqual((code, lock.pid, lock.name), (1, os.getpid(), "forge-dispatch-12"))
            self.put_lock(where)  # the tick has ended: its pid is dead
            self.launch = Launch(pid=self.agent_pid())
            code, out, _, _ = self.tick(where, gh)
            events = self.events()[-2:]
        self.assertEqual((gh.assignees(12), gh.labels(12), [call for call in gh.writes() if "DELETE" in call]), (["bot"], ["agent-claimed"], []))
        self.assertEqual(len(gh.comments[12]), 2, "the failed relaunch counted: this one is the second")
        self.assertEqual((code, len(self.launch.calls), events), (0, 1, [("relaunch", 12, 3), ("tick", None, None)]))
        self.assertIn("no such program", err)

    def test_a52_the_relaunches_take_the_places_before_the_new_claims(self) -> None:
        """F-0003 A52, A41: one place, a dead agent and a ready ticket: the dead agent's ticket goes first; a second dead one waits."""
        gh = Gh([claimed(13), claimed(12), ticket(20)])
        with project(world(cap="3", slots="1")) as where:
            self.put_lock(where, 12)
            self.put_lock(where, 13)
            _, out, _, _ = self.tick(where, gh)
        self.assertEqual((selected(out), gh.assignees(20), 13 in gh.comments), ([12], [], False), "no marker for the ticket that waits")

    def test_a46_a_gh_read_that_fails_outside_a_claim_launches_nothing(self) -> None:
        """F-0003 A46, section 16 (code 1): the claimed list, the pulls and the comments of a dead ticket are reads of the tick."""
        for fail in ("labels=agent-claimed", "pulls", "issues/12/comments"):
            with self.subTest(fail), project(world(cap="3")) as where:
                self.put_lock(where)
                code, _, _, gh = self.tick(where, Gh([claimed(), ticket(20)], fail_on=(fail,)))
                trace = self.trace()
            self.assertEqual((code, self.launch.calls, gh.writes()), (1, [], []))
            self.assertEqual([(line.get("reason"), line["launched"]) for line in trace], [("gh", 0)])


class UndoingTheLock(ClaimCase):
    def test_a46_a_lock_that_cannot_be_released_is_named_and_the_tick_exits_1_without_a_traceback(self) -> None:
        """F-0003 A46 (the undo itself): `release` failing by `OSError` is a step that failed, like a `gh` write."""
        with project(world()) as where, mock.patch("agent_lock.release", side_effect=PermissionError("read-only")):
            code, out, err, gh = self.tick(where, Gh([ticket(12)], fail_on=("labels[]=",)))
            trace = self.trace()
        self.assertEqual((code, gh.assignees(12), self.events(trace)), (1, [], [("tick", None, None)]), out)
        self.assertIn("défait en partie : le verrou local à retirer à la main", err)
        self.assertEqual(trace[-1].get("reason"), "gh")


class Keys(ClaimCase):
    def test_s16_a_relaunch_cap_that_is_not_an_integer_or_is_repeated_exits_2(self) -> None:
        """F-0003 G1, section 16 (code 2): the cap is read as the other keys are; a fault names it."""
        for value in ("many", "-1", "2.5", ""):
            with self.subTest(value=value), project(world(cap=value)) as where:
                code, _, err, gh = self.tick(where)
                self.assertEqual((code, gh.calls), (2, []))
                self.assertIn(f"clé `dispatch-relaunch-cap` : `{value}` n'est pas un entier", err)
        twice = world(cap="1")
        twice[next(iter(twice))] += "- `dispatch-relaunch-cap` : `2`\n"
        with project(twice) as where:
            code, _, err, _ = self.tick(where)
        self.assertEqual(code, 2)
        self.assertIn("clé `dispatch-relaunch-cap` : une seule ligne attendue, 2 lignes", err)

    def test_s16_a_command_that_cannot_be_split_exits_2_names_the_key_and_claims_nothing(self) -> None:
        """F-0003 section 16 (code 2), A40: an unbalanced quote is an unreadable key, not a `gh` that failed; no quote of it."""
        with project(world(command='run-agent "unclosed {ticket}')) as where:
            code, out, err, gh = self.tick(where, Gh([ticket(12)]))
            self.assertFalse(self.lock_file(where, 12).exists())
        self.assertEqual((code, gh.calls, self.launch.calls), (2, [], []), out)
        self.assertIn("clé `dispatch-command`", err)
        self.assertNotIn("run-agent", err + out)


class Spawning(unittest.TestCase):
    def test_a40_spawn_starts_the_agent_with_the_options_of_the_relay(self) -> None:
        """F-0003 A40 (design.md:86): the options are those of `handoff_relay.detached`; no copy of them."""
        with mock.patch("subprocess.Popen") as popen:
            popen.return_value.pid = 77
            self.assertEqual(spawn(["run-agent"], Path("/x"), {"A": "1"}), 77)
        self.assertEqual(popen.call_args, mock.call(["run-agent"], cwd=Path("/x"), env={"A": "1"}, **detached()))

    def test_a40_spawn_starts_without_breakaway_when_a_job_forbids_it(self) -> None:
        """F-0003 A40: under Windows a job may refuse the breakaway: start again without it; elsewhere an error is an error."""
        options = lambda breakaway=True: {"breakaway": breakaway}  # noqa: E731
        with mock.patch("handoff_relay.WINDOWS", True), mock.patch("handoff_relay.detached", options):
            with mock.patch("subprocess.Popen", side_effect=[OSError("job"), mock.Mock(pid=5)]) as popen:
                self.assertEqual(spawn(["run-agent"], Path("/x"), {}), 5)
            self.assertEqual([call.kwargs["breakaway"] for call in popen.call_args_list], [True, False])
        with mock.patch("handoff_relay.WINDOWS", False), mock.patch("subprocess.Popen", side_effect=[OSError("no"), mock.Mock(pid=6)]) as popen:
            with self.assertRaises(OSError):
                spawn(["run-agent"], Path("/x"), {})
            self.assertEqual(popen.call_count, 1, "no second try elsewhere than Windows")


@unittest.skipIf(os.name == "nt", "the stand-in `gh` and the stand-in agent are POSIX shell scripts")
class AsAProcess(ClaimCase):
    """The command as the host's timer runs it: the real `spawn`, a `gh` and an agent found as programs."""

    def test_a40_the_tick_hands_back_while_the_agent_runs_and_its_lock_names_the_agent(self) -> None:
        """F-0003 A40 (launch): the tick ends in under 30 s with the agent still alive; the lock holds the agent's pid."""
        with tempfile.TemporaryDirectory() as folder:
            bin_dir, log, agent = Path(folder) / "bin", Path(folder) / "gh.log", Path(folder) / "agent.sh"
            bin_dir.mkdir()
            (Path(folder) / "ready.json").write_text(json.dumps([ticket(12)]), encoding="utf-8")
            (bin_dir / "gh").write_text(
                f"""#!/bin/sh
echo "$@" >> "{log}"
case "$*" in
  *labels=ready-for-agent*) cat "{folder}/ready.json" ;;
  *labels=agent-claimed*) echo '[]' ;;
  "api user"*) echo bot ;;
  *assignees*) echo '{{"assignees":[{{"login":"bot"}}]}}' ;;
  *) echo '{{}}' ;;
esac
""",
                encoding="utf-8",
            )
            agent.write_text("#!/bin/sh\nsleep 60\n", encoding="utf-8")
            for program in (bin_dir / "gh", agent):
                program.chmod(0o755)
            with project(world(command=f"{agent} {{ticket}}")) as where:
                started = time.monotonic()
                env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
                done = subprocess.run(
                    [sys.executable, str(SCRIPT), "tick", str(where)], env=env, capture_output=True, text=True, encoding="utf-8", timeout=60,
                )  # fmt: skip
                took, lock = time.monotonic() - started, read(self.lock_file(where, 12))
                assert lock is not None, done.stdout + done.stderr
                alive = process_alive(lock.pid)
                os.kill(lock.pid, signal.SIGKILL)
                while not any(line["event"] == "end" for line in self.trace()) and time.monotonic() - started < 60:
                    time.sleep(0.05)  # the process in between writes in this HOME, which must outlive it
            calls = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertLess(took, 30)
        self.assertTrue(alive)
        self.assertNotEqual(lock.pid, os.getpid())
        self.assertEqual(lock.name, "forge-dispatch-12")
        self.assertTrue(any("assignees" in call for call in calls), calls)
        self.assertEqual(selected(done.stdout), [12])


if __name__ == "__main__":
    unittest.main()
