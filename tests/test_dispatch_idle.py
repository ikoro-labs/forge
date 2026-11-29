"""ikoro-labs/forge#424 A7: the tick alerts once on a claimed ticket idle past the key `project-idle-max`.

The seam of the behaviour is `dispatch.tick` on a temporary repository whose `origin/main` holds the keys,
with a fixed clock, a stand-in `gh` and a stand-in launcher: no agent is started. The seam of the rules is the
text the model reads: the skill, the template and the page of the factory. What these miss: the `updated_at` a
real `gh` answers, a real timer, and that a session leaves a labelled alert to the human.
"""

import io
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

import support
from dispatch import tick
from test_dispatch_claim import ATTENTION, ClaimCase, claimed, pull
from test_dispatch_tick import Gh, ticket, world
from test_usine_guard_file import USINE, entry, project

KEY = "project-idle-max"
NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


def ago(minutes: float) -> str:
    return (NOW - timedelta(minutes=minutes)).isoformat()


def idle(minutes: float, number: int = 12, **fields: object) -> dict:
    """A claimed ticket whose last activity on GitHub is `minutes` old."""
    return claimed(number, **fields) | {"updated_at": ago(minutes)}  # type: ignore[arg-type]  # the fields of `claimed`


def keys(delay: str | None = "30 min", **main: object) -> dict[Path, str]:
    files = world(**main)  # type: ignore[arg-type]  # the keyword arguments of `world`
    return files | {USINE: files[USINE] + (entry(KEY, delay) if delay is not None else "")}


def message(minutes: int, why: str) -> str:
    return f"forge-dispatch: no activity for {minutes} min. Not resumed: {why}. Nothing stopped. No relaunch while needs-your-attention is set."


class IdleCase(ClaimCase):
    def passes(self, where: Path, gh: Gh) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tick(where, gh, self.launch, self.stop, NOW)
        return code, out.getvalue(), err.getvalue()


class AlertsOnATicketNotResumed(IdleCase):
    def test_424_a7_a_running_agent_idle_31_min_gets_one_comment_and_the_label_and_nothing_is_stopped(self) -> None:
        """#424 A7: the exact comment, the label; the claim, the assignee and the lock stay, no agent is stopped or launched."""
        gh = Gh([idle(31)])
        with project(keys()) as where:
            self.put_lock(where, live=True)
            code, out, err = self.passes(where, gh)
            self.assertTrue(self.lock_file(where, 12).exists())
        self.assertEqual(code, 0, err)
        self.assertEqual(gh.comments.get(12), [message(31, "agent running")])
        self.assertEqual((sorted(gh.labels(12)), gh.assignees(12)), (["agent-claimed", ATTENTION], ["bot"]), out)
        self.assertEqual(self.launch.calls, [])
        self.stop.assert_not_called()

    def test_424_a7_the_reason_is_the_one_that_keeps_the_tick_from_resuming(self) -> None:
        """#424 A7: an unreadable lock, then a ticket with no lock whose assignee is not the agent's account."""
        cases = {"lock unreadable": "{", "no dispatcher lock": None}
        for why, lock in cases.items():
            with self.subTest(why), project(keys()) as where:
                if lock is not None:
                    self.put_lock(where, text=lock)
                gh = Gh([idle(45)])
                code, _, err = self.passes(where, gh)
                self.assertEqual((code, gh.comments.get(12)), (0, [message(45, why)]), err)

    def test_424_a7_the_alert_comes_at_the_delay_of_the_key_and_not_before(self) -> None:
        """#424 A7: 29 min 59 is silent, 30 min alerts; a key of 2 h is silent at 119 min."""
        for delay, minutes, alerted in (("30 min", 29 + 59 / 60, False), ("30 min", 30, True), ("2 h", 119, False), ("2 h", 120, True)):
            with self.subTest(delay=delay, minutes=minutes), project(keys(delay)) as where:
                gh = Gh([idle(minutes)])
                self.passes(where, gh)
                self.assertEqual(bool(gh.writes()), alerted)

    def test_424_a7_the_next_tick_says_nothing_more_about_the_same_stall(self) -> None:
        """#424 A7: once per stall: the label the first tick set silences the next one, and holds the relaunch of a dead agent."""
        gh = Gh([idle(31)])
        with project(keys(cap="3")) as where:
            self.put_lock(where, live=True)
            self.passes(where, gh)
            writes = len(gh.writes())
            self.put_lock(where)  # the agent dies afterwards
            code, _, err = self.passes(where, gh)
        self.assertEqual((code, len(gh.writes()), self.launch.calls), (0, writes, []), err)

    def test_424_a7_activity_on_a_pull_request_that_cites_the_ticket_counts(self) -> None:
        """#424 A7: the ticket is 90 min old, its open PR moved 5 min ago: silent; moved 40 min ago: 40 min are said."""
        for minutes, said in ((5, None), (40, [message(40, "no dispatcher lock")])):
            with self.subTest(minutes=minutes), project(keys()) as where:
                gh = Gh([idle(90)], prs=[pull(50, "Refs #12") | {"updated_at": ago(minutes)}])
                self.passes(where, gh)
                self.assertEqual(gh.comments.get(12), said)


class Silent(IdleCase):
    def test_424_a7_a_ticket_already_labelled_finished_or_waiting_for_a_human_is_left(self) -> None:
        """#424 A7: the label on the ticket or on its open PR, and a merged PR that closes it: no write."""
        old = {"updated_at": ago(90)}
        cases = {
            "ticket labelled": Gh([idle(90, labels=("agent-claimed", ATTENTION))]),
            "open PR labelled": Gh([idle(90)], prs=[pull(50, "Refs #12", labels=(ATTENTION,)) | old]),
            "closing PR merged": Gh([idle(90)], prs=[pull(50, "Closes #12", state="closed", merged=True) | old]),
        }
        for name, gh in cases.items():
            with self.subTest(name), project(keys()) as where:
                self.put_lock(where, live=True)
                code, _, err = self.passes(where, gh)
                self.assertEqual((code, gh.writes()), (0, []), err)

    def test_424_a7_a_paused_factory_or_closed_autonomy_says_nothing(self) -> None:
        """#424 A7: `.claude/PAUSED`, or `agent-autonomy` absent: nothing is written."""
        for name, files, paused in (("paused", keys(), True), ("autonomy off", keys(autonomy=None), False)):
            with self.subTest(name), project(files) as where:
                if paused:
                    (where / ".claude").mkdir()
                    (where / ".claude" / "PAUSED").write_text("stop\n", encoding="utf-8")
                gh = Gh([idle(90)])
                code, _, err = self.passes(where, gh)
                self.assertEqual((code, gh.writes()), (0, []), err)

    def test_424_a7_a_dead_agent_under_the_cap_gets_the_relaunch_comment_only(self) -> None:
        """#424 A7: the existing relaunch resumes it: one comment, its marker, no label."""
        self.launch.pid = self.agent_pid()
        gh = Gh([idle(90)])
        with project(keys(cap="1")) as where:
            self.put_lock(where)
            code, _, err = self.passes(where, gh)
        self.assertEqual((code, len(self.launch.calls)), (0, 1), err)
        self.assertEqual([body.split("\n")[0] for body in gh.comments[12]], ["<!-- forge-dispatch relaunch 1 -->"])
        self.assertNotIn(ATTENTION, gh.labels(12))


class TheKey(IdleCase):
    def test_424_a7_without_the_key_the_tick_says_sans_objet_and_writes_nothing(self) -> None:
        """#424 A7: no default delay: the key absent, no ticket is alerted."""
        gh = Gh([idle(600)])
        with project(keys(None)) as where:
            self.put_lock(where, live=True)
            code, out, err = self.passes(where, gh)
        self.assertEqual((code, gh.writes()), (0, []), err)
        self.assertIn(f"sans objet (clé `{KEY}` absente)", out)

    def test_424_a7_a_key_that_cannot_be_read_exits_2_and_the_tick_still_launches(self) -> None:
        """#424 A7: a repeated or unreadable line is named, code 2; the ready ticket is claimed all the same."""
        base = keys(None)
        for name, lines in (("unreadable", entry(KEY, "soon")), ("repeated", entry(KEY, "30 min") * 2)):
            with self.subTest(name), project(base | {USINE: base[USINE] + lines}) as where:
                self.launch.calls.clear()
                self.launch.pid = self.agent_pid()
                gh = Gh([idle(90), ticket(20)])
                self.put_lock(where, live=True)
                code, _, err = self.passes(where, gh)
                self.assertEqual((code, len(self.launch.calls), gh.comments.get(12)), (2, 1, None))
                self.assertIn(KEY, err)

    def test_424_a7_an_alert_that_gh_refuses_stops_no_launch_and_exits_1(self) -> None:
        """#424 A7: the alert comes after the launches: a refused comment leaves the new claim standing."""
        self.launch.pid = self.agent_pid()
        gh = Gh([idle(90), ticket(20)], fail_on=("issues/12/comments -f",))
        with project(keys()) as where:
            self.put_lock(where, live=True)
            code, _, err = self.passes(where, gh)
        self.assertEqual((code, len(self.launch.calls)), (1, 1), err)
        self.assertNotIn(ATTENTION, gh.labels(12), "no label without its reason: the next stall says it again")


class TheTextsSayIt(IdleCase):
    def test_424_a7_the_template_gives_the_key_its_form(self) -> None:
        """#424 A7: the key has its line and its absence in the template."""
        text = (support.PLUGIN / "templates" / "usine.md").read_text(encoding="utf-8")
        self.assertIn(f"- `{KEY}` : `<30 min>`", text)
        self.assertIn(f"sans objet (clé `{KEY}`", " ".join(text.split()))

    def test_424_a7_the_session_sends_an_alert_to_no_decider(self) -> None:
        """#424 A7: step 0.9 leaves a line raised by the alert to the human."""
        skill = " ".join((support.PLUGIN / "skills" / "feature-build" / "SKILL.md").read_text(encoding="utf-8").split())
        step = skill.split("**Les questions restées sans réponse.**", 1)[1].split("## 1. L'état des tickets", 1)[0]
        for phrase in ("`forge-dispatch: no activity`", "ne va à aucun décideur"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, step)

    def test_424_a7_the_page_lists_the_key_and_what_is_not_checked(self) -> None:
        """#424 A7: a row for the key, and the unread agent result said not checked."""
        page = (support.REPO_ROOT / "docs" / "usine-autonome.md").read_text(encoding="utf-8")
        self.assertEqual(len([line for line in page.splitlines() if line.startswith(f"| `{KEY}` |")]), 1)
        section = " ".join(page.split()).split("## Les alertes d'inactivité et d'usage", 1)[1].split(" ## ", 1)[0]
        self.assertIn("résultat d'agent non lu", section)
