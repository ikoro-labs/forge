"""F-0003 A40, A42, A46, A51, A54, A55 (ikoro-labs/forge#407, part 8b): the claim of a ready ticket and the launch.

`dispatch.main(["tick", project], run=gh, launch=launch, stop=stop)` claims a ready ticket by a local lock (taken first),
an assignee and the `agent-claimed` label, launches the agent by `dispatch-command`, writes the agent's pid over the
lock and then one trace line. A claim that fails at any step is undone, and nothing stays launched. `gh` keeps the
issues in memory, `launch` and `stop` are spies: no agent is started, except by the one test that runs the script as
a process with a stand-in `gh` and a stand-in agent on PATH.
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
from pathlib import Path

import support  # noqa: F401  (puts the plugin's hooks and scripts on the import path)
from agent_lock import lock_path, read
from handoff_header import process_alive, process_start
from test_dispatch_tick import SCRIPT, Gh, Launch, TickCase, selected, ticket, world
from test_usine_guard_file import project

HUMAN_TOKEN = "ghp_the_human_token"
IDENTITY = ("forge-agent[bot]", "printf ghs_installation_token")


class ClaimCase(TickCase):
    def setUp(self) -> None:
        super().setUp()
        self.sleepers: list[subprocess.Popen[bytes]] = []
        self.addCleanup(self.stop_sleepers)

    def stop_sleepers(self) -> None:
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

    def lock_file(self, where: Path, number: int) -> Path:
        return lock_path(Path(os.path.realpath(where)), str(number))

    def events(self, trace: list[dict] | None = None) -> list[tuple[str, int | None, int | None]]:
        return [(line["event"], line.get("ticket"), line.get("attempt")) for line in trace or self.trace()]


class Launching(ClaimCase):
    def test_a40_a_ready_ticket_is_claimed_then_launched_and_the_lock_names_the_agent(self) -> None:
        """F-0003 A40 (launch), A51: assignee, label and lock before the launch; the lock then holds the agent, not the tick."""
        self.launch = Launch(pid=self.agent_pid())
        with project(world()) as where:
            code, out, err, gh = self.tick(where, Gh([ticket(12)]))
            lock = read(self.lock_file(where, 12))
            self.assertEqual(code, 0, err)
            self.assertEqual(gh.assignees(12), ["bot"], "no `agent-login`: the account of the token")
            self.assertIn("agent-claimed", gh.labels(12))
            self.assertEqual(len(self.launch.calls), 1)
            argv, cwd, _ = self.launch.calls[0]
            self.assertEqual((argv, cwd), (["run-agent", "12"], Path(os.path.realpath(where))))
            self.assertIsNotNone(lock)
            assert lock is not None
            self.assertEqual((lock.pid, lock.start, lock.name), (self.launch.pid, process_start(self.launch.pid), "forge-dispatch-12"))
        self.assertEqual(selected(out), [12])
        self.assertIn("agents lancés : 1", out)

    def test_a40_the_command_fields_are_the_feature_the_ticket_and_the_name(self) -> None:
        """F-0003 A40 (launch), G1: `{feature}` from the `Feature:` line of the ticket, `{ticket}`, `{name}`."""
        with project(world(command="run-agent {feature} {ticket} {name}")) as where:
            self.tick(where, Gh([ticket(12)]))
        self.assertEqual(self.launch.calls[0][0], ["run-agent", "F-0003", "12", "forge-dispatch-12"])

    def test_a40_a_ticket_without_a_feature_line_is_skipped_when_the_command_needs_one(self) -> None:
        """F-0003 A40 (launch): a command that names `{feature}` is not filled with a guess; the next ticket goes on."""
        bare = ticket(10) | {"body": "no feature here"}
        with project(world(command="run-agent {feature} {ticket}")) as where:
            code, out, _, gh = self.tick(where, Gh([bare, ticket(20)]))
        self.assertEqual(code, 0)
        self.assertEqual(selected(out), [20])
        self.assertEqual(gh.assignees(10), [], "the skipped ticket is not touched")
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
        self.assertEqual(code, 0, err)
        self.assertEqual(len(self.launch.calls), 1)
        self.assertIn("agents lancés : 0", out)
        self.assertEqual(sum(1 for call in gh.writes() if "assignees" in " ".join(call)), 1)

    def test_a54_a_ready_ticket_whose_lock_is_held_is_left_and_the_next_one_goes(self) -> None:
        """F-0003 A54, A42: a live lock on a ready ticket means a second tick is on it; this tick takes the next one."""
        self.launch = Launch(pid=self.agent_pid())
        with project(world(slots="3")) as where:
            holder = self.agent_pid()
            path = self.lock_file(where, 10)
            path.parent.mkdir(parents=True)
            fields = {"ticket": "10", "pid": holder, "start": process_start(holder), "name": "forge-dispatch-10"}
            path.write_text(json.dumps(fields), encoding="utf-8")
            code, out, err, gh = self.tick(where, Gh([ticket(10), ticket(20)]))
            kept = json.loads(path.read_text(encoding="utf-8"))["pid"]
        self.assertEqual(code, 0, err)
        self.assertEqual(selected(out), [20])
        self.assertEqual(gh.assignees(10), [])
        self.assertEqual(kept, holder, "the held lock is untouched")


class Identity(ClaimCase):
    def with_fake_gh(self) -> None:
        """`lookup_user_id` runs `gh api users/<login>` by itself: a stand-in `gh` first on PATH answers the id."""
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        fake = folder / "gh"
        fake.write_text("#!/bin/sh\necho 4242\n", encoding="utf-8")
        fake.chmod(0o755)
        os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"

    @unittest.skipIf(os.name == "nt", "the stand-in `gh` is a POSIX shell script")
    def test_a51_with_an_identity_the_assignee_is_agent_login_and_the_agent_gets_the_app_environment(self) -> None:
        """F-0003 A51, A13: `agent-login` is the assignee; the agent's `GH_TOKEN` is the installation token, never the human's."""
        self.with_fake_gh()
        os.environ["GH_TOKEN"] = HUMAN_TOKEN
        with project(world(identity=IDENTITY)) as where:
            code, out, err, gh = self.tick(where, Gh([ticket(12)]))
            trace = json.dumps(self.trace())
        self.assertEqual(code, 0, err)
        self.assertEqual(gh.assignees(12), ["forge-agent[bot]"])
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
        self.assertEqual(code, 2, out)
        self.assertIn("agent-token-command", err)
        self.assertEqual(self.launch.calls, [])
        self.assertEqual(gh.writes(), [])


class Undoing(ClaimCase):
    def assert_nothing_stays(self, where: Path, gh: Gh, number: int = 12) -> None:
        self.assertEqual((gh.assignees(number), gh.labels(number)), ([], ["ready-for-agent"]))
        self.assertFalse(self.lock_file(where, number).exists(), "the lock is released")
        self.assertNotIn("claim", [name for name, _, _ in self.events()])

    def test_a46_a_gh_that_fails_on_the_assignee_launches_nothing_and_leaves_no_lock(self) -> None:
        """F-0003 A46, A51: the first write fails; the lock taken before it is released, the exit code is 1."""
        with project(world()) as where:
            code, out, err, gh = self.tick(where, Gh([ticket(12)], fail_on=("assignees[]=",)))
            self.assert_nothing_stays(where, gh)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.launch.calls, [])
        self.assertIn("#12", err)

    def test_a46_a_gh_that_fails_on_the_label_removes_the_assignee_and_the_lock(self) -> None:
        """F-0003 A51: the label is the second step; its failure undoes the assignee, then the lock."""
        with project(world()) as where:
            code, _, _, gh = self.tick(where, Gh([ticket(12)], fail_on=("labels[]=",)))
            self.assert_nothing_stays(where, gh)
        self.assertEqual(code, 1)
        self.assertEqual(self.launch.calls, [])

    def test_a51_an_assignee_github_ignores_counts_as_a_failure(self) -> None:
        """F-0003 A51: GitHub answers 201 and leaves out a login it cannot assign; the claim is not made on that."""
        with project(world()) as where:
            code, _, err, gh = self.tick(where, Gh([ticket(12)], drop_assignee=True))
            self.assert_nothing_stays(where, gh)
        self.assertEqual(code, 1)
        self.assertEqual(self.launch.calls, [])
        self.assertIn("assigné", err)

    def test_a46_a_launch_that_fails_undoes_the_three_locks_in_reverse_order(self) -> None:
        """F-0003 A46, A51: the command cannot start; label, assignee, then the lock, and no claim trace line."""
        self.launch = Launch(fail=OSError("no such program"))
        with project(world()) as where:
            code, _, err, gh = self.tick(where, Gh([ticket(12)]))
            self.assert_nothing_stays(where, gh)
            events = self.events()
        self.assertEqual(code, 1)
        removals = [call[-1] for call in gh.writes() if "DELETE" in call]
        self.assertEqual(removals, ["repos/{owner}/{repo}/issues/12/labels/agent-claimed", "assignees[]=bot"])
        self.assertEqual(events, [("tick", None, None)])
        self.assertIn("no such program", err)

    def test_a46_a_launch_whose_pid_has_no_start_time_is_stopped_and_undone(self) -> None:
        """F-0003 A46: a pid that is already gone cannot be locked by its start; the claim is undone."""
        dead = self.dead_pid()
        self.launch = Launch(pid=dead)
        with project(world()) as where:
            code, _, _, gh = self.tick(where, Gh([ticket(12)]))
            self.assert_nothing_stays(where, gh)
        self.assertEqual(code, 1)
        self.stop.assert_called_once_with(dead)

    def test_a46_a_lock_that_cannot_take_the_agent_pid_stops_the_agent_and_undoes_the_claim(self) -> None:
        """F-0003 A46: the lock vanished between the claim and `attach`; the agent just launched is stopped."""
        where_lock: list[Path] = []

        class Vanishing(Launch):
            def __call__(self, argv: list[str], cwd: Path, env: dict[str, str]) -> int:  # type: ignore[override]
                where_lock[0].unlink()
                return super().__call__(argv, cwd, env)

        agent = self.agent_pid()
        self.launch = Vanishing(pid=agent)
        with project(world()) as where:
            where_lock.append(self.lock_file(where, 12))
            code, _, _, gh = self.tick(where, Gh([ticket(12)]))
            self.assert_nothing_stays(where, gh)
        self.assertEqual(code, 1)
        self.stop.assert_called_once_with(agent)

    def test_a46_an_undo_that_fails_by_gh_goes_on_names_what_is_left_and_exits_1(self) -> None:
        """F-0003 A46 (the undo itself): each step is tried; the lock is released; stderr names what stays to remove.

        The label cannot be set, and the assignee cannot be removed: the ticket keeps its assignee, no label, no lock.
        """
        with project(world()) as where:
            code, out, err, gh = self.tick(where, Gh([ticket(12)], fail_on=("labels[]=", "-X DELETE")))
            self.assertEqual((gh.assignees(12), gh.labels(12)), (["bot"], ["ready-for-agent"]))
            self.assertFalse(self.lock_file(where, 12).exists())
        self.assertEqual(code, 1, out)
        self.assertIn("#12", err)
        self.assertIn("l'assigné `bot`", err)
        self.assertIn("à retirer à la main", err)
        self.assertEqual(self.launch.calls, [])

    def test_a46_an_undo_goes_on_after_a_step_that_fails(self) -> None:
        """F-0003 A46: the label cannot be removed, the assignee still is; stderr names the label."""
        self.launch = Launch(fail=OSError("no such program"))
        with project(world()) as where:
            code, _, err, gh = self.tick(where, Gh([ticket(12)], fail_on=("labels/agent-claimed",)))
            self.assertEqual((gh.assignees(12), gh.labels(12)), ([], ["ready-for-agent", "agent-claimed"]))
            self.assertFalse(self.lock_file(where, 12).exists())
        self.assertEqual(code, 1)
        self.assertIn("l'étiquette `agent-claimed`", err)

    def test_a46_a_failed_claim_stops_the_tick_and_keeps_what_was_launched_before_it(self) -> None:
        """F-0003 A46: a `gh` that fails stops the tick at the first failure; the line of the tick says what was launched."""
        with project(world(slots="3")) as where:
            code, _, _, gh = self.tick(where, Gh([ticket(10), ticket(20)], fail_on=("issues/20/",)))
            trace = self.trace()
        self.assertEqual(code, 1)
        self.assertEqual(len(self.launch.calls), 1)
        self.assertEqual(gh.assignees(10), ["bot"], "the first claim stays")
        self.assertEqual([(line["event"], line.get("launched"), line.get("reason")) for line in trace], [("claim", None, None), ("tick", 1, "gh")])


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


class Relaunching(ClaimCase):
    def dead_lock(self, where: Path, number: int = 12, text: str | None = None) -> None:
        path = self.lock_file(where, number)
        path.parent.mkdir(parents=True, exist_ok=True)
        fields = {"ticket": str(number), "pid": self.dead_pid(), "start": "1", "name": f"forge-dispatch-{number}"}
        path.write_text(json.dumps(fields) if text is None else text, encoding="utf-8")

    def test_a52_an_agent_with_a_dead_lock_is_relaunched_after_a_marker_comment(self) -> None:
        """F-0003 A52, G6: the comment with the number of the relaunch comes before the launch; claim and assignee stay."""
        gh = Gh([claimed()])
        seen: list[list[str]] = []

        class Watching(Launch):
            def __call__(self, argv: list[str], cwd: Path, env: dict[str, str]) -> int:  # type: ignore[override]
                seen.append(list(gh.comments.get(12, [])))
                return super().__call__(argv, cwd, env)

        self.launch = Watching(pid=self.agent_pid())
        with project(world(cap="3")) as where:
            self.dead_lock(where)
            code, out, err, _ = self.tick(where, gh)
            lock = read(self.lock_file(where, 12))
            events = self.events()
        self.assertEqual(code, 0, err)
        self.assertEqual(len(seen), 1)
        self.assertEqual(len(seen[0]), 1, "the comment is there when the agent starts")
        self.assertIn("<!-- forge-dispatch relaunch 1 -->", seen[0][0])
        self.assertEqual(self.launch.calls[0][0], ["run-agent", "12"])
        assert lock is not None
        self.assertEqual(lock.pid, self.launch.pid)
        self.assertEqual(events, [("relaunch", 12, 2), ("tick", None, None)])
        self.assertEqual([call[4] for call in gh.writes()], ["repos/{owner}/{repo}/issues/12/comments"], "no assignee, no label")
        self.assertEqual((gh.assignees(12), gh.labels(12)), (["bot"], ["agent-claimed"]))
        self.assertIn("relance 1", out)

    def test_a52_the_relaunch_count_is_the_number_of_marker_comments(self) -> None:
        """F-0003 A52, C08: one marker already, so this is relaunch 2 and the trace says attempt 3; other comments do not count."""
        gh = Gh([claimed()], comments={12: [*marked(1), "a human comment about <!-- something -->"]})
        with project(world(cap="3")) as where:
            self.dead_lock(where)
            self.tick(where, gh)
            events = self.events()
        self.assertIn("<!-- forge-dispatch relaunch 2 -->", gh.comments[12][-1])
        self.assertEqual(events[0], ("relaunch", 12, 3))

    def test_a52_a_ticket_with_no_lock_and_the_agents_assignee_is_relaunched(self) -> None:
        """F-0003 A52: the lock is absent and the assignee is the account the tick runs under."""
        with project(world(cap="3")) as where:
            self.tick(where, Gh([claimed()]))
        self.assertEqual(len(self.launch.calls), 1)

    def test_a52_a_ticket_with_no_lock_and_another_assignee_is_the_humans_and_left_alone(self) -> None:
        """F-0003 A52: `agent-claimed` set by a session of the human: no lock, someone else assigned; nothing is launched."""
        gh = Gh([claimed(assignees=("kevin",))])
        with project(world(cap="3")) as where:
            self.tick(where, gh)
        self.assertEqual((self.launch.calls, gh.writes()), ([], []))

    def test_a54_a_lock_that_is_alive_or_unreadable_is_not_relaunched(self) -> None:
        """F-0003 A54: a live pid holds the ticket; so does a lock that cannot be read (the prudent side)."""
        for text in (None, "{broken"):
            with self.subTest(lock=text or "alive"), project(world(cap="1")) as where:
                path = self.lock_file(where, 12)
                path.parent.mkdir(parents=True)
                live = {"ticket": "12", "pid": os.getpid(), "start": process_start(os.getpid()), "name": "x"}
                path.write_text(json.dumps(live) if text is None else text, encoding="utf-8")
                gh = Gh([claimed()], comments={12: marked(1)})  # at the cap: a dead agent would be released
                self.tick(where, gh)
                self.assertEqual((self.launch.calls, gh.writes()), ([], []))

    def test_a52_a_pr_that_waits_for_a_human_is_not_relaunched(self) -> None:
        """F-0003 A52 (comment 7247084107): the open PR of the ticket carries `needs-your-attention`; no relaunch, no write."""
        gh = Gh([claimed()], prs=[pull(30, "Refs #12", labels=("needs-your-attention",))])
        with project(world(cap="3")) as where:
            self.dead_lock(where)
            _, out, _, _ = self.tick(where, gh)
        self.assertEqual((self.launch.calls, gh.writes()), ([], []))
        self.assertIn("PR #30", out)

    def test_a52_the_other_prs_do_not_stop_a_relaunch(self) -> None:
        """F-0003 A52: a PR without the label, a PR that waits but cites another ticket, a merged `Refs` and a closed one."""
        prs = [
            pull(30, "Refs #12"), pull(31, "Closes #13", labels=("needs-your-attention",)),
            pull(32, "Refs #12", merged=True, state="closed"), pull(33, "Closes #12", state="closed"),
        ]  # fmt: skip
        with project(world(cap="3")) as where:
            self.dead_lock(where)
            self.tick(where, Gh([claimed()], prs=prs))
        self.assertEqual(len(self.launch.calls), 1)

    def test_a52_a_ticket_whose_closing_pr_is_merged_is_not_relaunched(self) -> None:
        """F-0003 A52: open, claimed, but a merged PR closes it: the work is done, nothing is launched."""
        gh = Gh([claimed()], prs=[pull(30, "Closes #12", merged=True, state="closed")])
        with project(world(cap="3")) as where:
            self.dead_lock(where)
            self.tick(where, gh)
        self.assertEqual((self.launch.calls, gh.writes()), ([], []))

    def test_a53_at_the_cap_the_ticket_is_released_and_waits_for_a_human(self) -> None:
        """F-0003 A53, C08: two relaunches counted, the cap is 2; label and assignee go, `needs-your-attention` comes."""
        gh = Gh([claimed()], comments={12: marked(2)})
        with project(world(cap="2")) as where:
            self.dead_lock(where)
            code, out, err, _ = self.tick(where, gh)
            events = self.events()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.launch.calls, [])
        self.assertEqual((gh.assignees(12), sorted(gh.labels(12))), ([], ["needs-your-attention"]))
        self.assertEqual(len(gh.comments[12]), 3)
        self.assertIn("2 relaunches", gh.comments[12][-1])
        self.assertNotRegex(gh.comments[12][-1], r"forge-dispatch relaunch \d")
        self.assertEqual(events, [("cap", 12, 3), ("tick", None, None)])
        self.assertIn("plafond 2", out)

    def test_a53_a_cap_of_zero_never_relaunches(self) -> None:
        """F-0003 A53: `dispatch-relaunch-cap` at 0 is a value, not an absence: the first death is at the cap."""
        gh = Gh([claimed()])
        with project(world(cap="0")) as where:
            self.dead_lock(where)
            self.tick(where, gh)
        self.assertEqual(self.launch.calls, [])
        self.assertIn("needs-your-attention", gh.labels(12))

    def test_a53_a_ticket_at_the_cap_is_settled_even_when_no_place_is_free(self) -> None:
        """F-0003 A53: the cap launches nothing, so it does not wait for a place."""
        gh = Gh([claimed()], comments={12: marked(1)})
        with project(world(cap="1", slots="1")) as where:
            self.dead_lock(where)
            fields = {"ticket": "8", "pid": os.getpid(), "start": process_start(os.getpid()), "name": "x"}
            self.lock_file(where, 8).write_text(json.dumps(fields), encoding="utf-8")  # the one place is taken
            self.tick(where, gh)
        self.assertIn("needs-your-attention", gh.labels(12))

    def test_a56_without_the_cap_key_nothing_is_relaunched_and_the_ticket_asks_for_a_human(self) -> None:
        """F-0003 A56: an agent dies, the key is absent: `needs-your-attention`, claim and assignee kept, the output says why."""
        gh = Gh([claimed()])
        with project(world()) as where:
            self.dead_lock(where)
            code, out, err, _ = self.tick(where, gh)
            events = self.events()
        self.assertEqual(code, 0, err)
        self.assertIn("sans objet (clé `dispatch-relaunch-cap` absente)", out)
        self.assertEqual(self.launch.calls, [])
        self.assertEqual((gh.assignees(12), sorted(gh.labels(12))), (["bot"], ["agent-claimed", "needs-your-attention"]))
        self.assertEqual(events, [("cap", 12, 1), ("tick", None, None)])

    def test_a56_the_next_tick_does_not_write_again_to_a_ticket_that_waits(self) -> None:
        """F-0003 A56: a ticket that carries `needs-your-attention` is the human's; the tick leaves it."""
        gh = Gh([claimed()])
        with project(world()) as where:
            self.dead_lock(where)
            self.tick(where, gh)
            before = len(gh.writes())
            self.tick(where, gh)
        self.assertEqual(len(gh.writes()), before)

    def test_a52_a_relaunch_that_fails_to_launch_keeps_what_the_tick_did_not_set(self) -> None:
        """F-0003 A52, A46: the launch fails; the lock the tick took is released, the assignee and the label stay, the marker stays."""
        self.launch = Launch(fail=OSError("no such program"))
        gh = Gh([claimed()])
        with project(world(cap="3")) as where:
            self.dead_lock(where)
            code, _, err, _ = self.tick(where, gh)
            self.assertFalse(self.lock_file(where, 12).exists())
        self.assertEqual(code, 1)
        self.assertEqual((gh.assignees(12), gh.labels(12)), (["bot"], ["agent-claimed"]))
        self.assertEqual(len(gh.comments[12]), 1, "a failed relaunch still counts toward the cap")
        self.assertEqual([call for call in gh.writes() if "DELETE" in call], [])
        self.assertIn("no such program", err)

    def test_a52_the_relaunches_take_the_places_before_the_new_claims(self) -> None:
        """F-0003 A52, A40: one place, a dead agent and a ready ticket: the dead agent's ticket goes first."""
        gh = Gh([claimed(), ticket(20)])
        with project(world(cap="3", slots="1")) as where:
            self.dead_lock(where)
            _, out, _, _ = self.tick(where, gh)
        self.assertEqual(selected(out), [12])
        self.assertEqual(gh.assignees(20), [])

    def test_a41_a_relaunch_waits_for_a_free_place_like_a_claim(self) -> None:
        """F-0003 A41, A52: two dead agents and one place: the lower ticket is relaunched, the other is left for the next tick."""
        gh = Gh([claimed(13), claimed(12)])
        with project(world(cap="3", slots="1")) as where:
            self.dead_lock(where, 12)
            self.dead_lock(where, 13)
            _, out, _, _ = self.tick(where, gh)
        self.assertEqual(selected(out), [12])
        self.assertNotIn(13, gh.comments, "no marker comment for the ticket that waits")

    def test_a46_a_gh_that_fails_on_the_claimed_list_launches_nothing(self) -> None:
        """F-0003 A46, section 16 (code 1): the claimed list is a read of the tick; without it nothing is claimed."""
        with project(world(cap="3")) as where:
            code, _, _, gh = self.tick(where, Gh([ticket(20)], fail_on=("labels=agent-claimed",)))
            trace = self.trace()
        self.assertEqual(code, 1)
        self.assertEqual((self.launch.calls, gh.writes()), ([], []))
        self.assertEqual([(line.get("reason"), line["launched"]) for line in trace], [("gh", 0)])


class CapKey(TickCase):
    def test_s16_a_relaunch_cap_that_is_not_an_integer_or_is_repeated_exits_2(self) -> None:
        """F-0003 G1, section 16 (code 2): the cap is read as the other keys are; a fault names it."""
        for value in ("many", "-1", "2.5", ""):
            with self.subTest(value=value), project(world(cap=value)) as where:
                code, _, err, gh = self.tick(where)
                self.assertEqual(code, 2)
                self.assertIn(f"clé `dispatch-relaunch-cap` : `{value}` n'est pas un entier", err)
                self.assertEqual(gh.calls, [])
        twice = world(cap="1")
        twice[next(iter(twice))] += "- `dispatch-relaunch-cap` : `2`\n"
        with project(twice) as where:
            code, _, err, _ = self.tick(where)
        self.assertEqual(code, 2)
        self.assertIn("clé `dispatch-relaunch-cap` : une seule ligne attendue, 2 lignes", err)


@unittest.skipIf(os.name == "nt", "the stand-in `gh` and the stand-in agent are POSIX shell scripts")
class AsAProcess(ClaimCase):
    """The command as the host's timer runs it: the real `spawn`, a `gh` and an agent found as programs."""

    def test_a40_the_tick_hands_back_while_the_agent_runs_and_its_lock_names_the_agent(self) -> None:
        """F-0003 A40 (launch): the tick ends in under 30 s with the agent still alive; the lock holds the agent's pid."""
        with tempfile.TemporaryDirectory() as folder:
            bin_dir, log, agent = Path(folder) / "bin", Path(folder) / "gh.log", Path(folder) / "agent.sh"
            bin_dir.mkdir()
            (Path(folder) / "ready.json").write_text(json.dumps([ticket(12)]), encoding="utf-8")
            fake = bin_dir / "gh"
            fake.write_text(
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
            fake.chmod(0o755)
            agent.write_text("#!/bin/sh\nsleep 60\n", encoding="utf-8")
            agent.chmod(0o755)
            on_main = world(command=f"{agent} {{ticket}}")
            with project(on_main) as where:
                started = time.monotonic()
                env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
                done = subprocess.run(
                    [sys.executable, str(SCRIPT), "tick", str(where)], env=env, capture_output=True, text=True, encoding="utf-8", timeout=60,
                )  # fmt: skip
                took = time.monotonic() - started
                lock = read(self.lock_file(where, 12))
            calls = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertLess(took, 30)
        self.assertIsNotNone(lock)
        assert lock is not None
        self.addCleanup(os.kill, lock.pid, signal.SIGKILL)
        self.assertTrue(process_alive(lock.pid))
        self.assertNotEqual(lock.pid, os.getpid())
        self.assertEqual(lock.name, "forge-dispatch-12")
        self.assertTrue(any("assignees" in call for call in calls), calls)
        self.assertEqual(selected(done.stdout), [12])


if __name__ == "__main__":
    unittest.main()
