"""ikoro-labs/forge#424 A6: one PR spends at most the tokens of the key `pr-token-budget`.

The seam of the behaviour is the commands `ticket_budget.py pr-ajouter` and `pr-controle`, run on a
temporary repository whose `origin/main` is set and on agent logs written in the form Claude Code
writes them, under a temporary configuration folder. The seam of the rules is the text the model
reads: the two skills, the template and the pages, as the neighbouring content tests read them. What
these miss: that a session registers every agent of a PR and runs the control before each launch,
and the tokens a reply logged while it streamed leaves out.
"""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import support
import ticket_budget
from handoff_header import check as check_handoff
from test_usine_guard_file import USINE, entry, project
from usine import GUARD_PATH, SENSITIVE_KEYS, parse

KEY = "pr-token-budget"
QC = support.PLUGIN / "skills" / "qc" / "SKILL.md"
BUILD = support.PLUGIN / "skills" / "feature-build" / "SKILL.md"
TEMPLATE = support.PLUGIN / "templates" / "usine.md"


def flat(text: str) -> str:
    return " ".join(text.split())


def reply(
    agent: str, message: str, tokens: tuple[int, int, int, int], *, final: bool = True, model: str = "claude-sonnet-5-5"
) -> str:
    """One line of an agent log: input, cache write, cache read, output."""
    inp, write, read, out = tokens
    return json.dumps({
        "type": "assistant", "agentId": agent, "attributionAgent": "forge:coder", "isSidechain": True,
        "sessionId": "s1", "requestId": f"req-{message}", "timestamp": "2026-11-29T10:00:00.000Z", "cwd": "/elsewhere",
        "message": {
            "id": message, "model": model, "stop_reason": "end_turn" if final else None,
            "usage": {"input_tokens": inp, "cache_creation_input_tokens": write,
                      "cache_read_input_tokens": read, "output_tokens": out},
        },
    })


class Run:
    """A repository with the key (None: no key) on `origin/main`, a log folder and a ledger."""

    def __init__(self, test: unittest.TestCase, budget: str | None = "1000", *, keys: str | None = None, tree: str = "") -> None:
        folder = tempfile.TemporaryDirectory()
        test.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        guard = keys if keys is not None else ("" if budget is None else entry(KEY, budget))
        repository = project({USINE: "# Usine\n", GUARD_PATH: "# Gardes\n" + guard}, in_tree={USINE: tree} if tree else None)
        self.project = repository.__enter__()
        test.addCleanup(repository.__exit__, None, None, None)
        self.config = self.dir / "config"
        (self.config / "projects").mkdir(parents=True)
        self.ledger = self.dir / "registre.tsv"

    def log(self, agent: str, *lines: str, session: str = "s1", sub: str = "subagents") -> Path:
        path = self.config / "projects" / "-slug" / session / sub / f"agent-{agent}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        return path

    def call(self, *args: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.config)}), redirect_stdout(out), redirect_stderr(err):
            try:
                code = ticket_budget.main(list(args))
            except SystemExit as stop:  # argparse refuses a call
                code = int(stop.code or 0)
        return code, out.getvalue() + err.getvalue()

    def register(self, agent: str, role: str = "coder", pr: str = "#7") -> None:
        code, out = self.call("pr-ajouter", str(self.ledger), "--pr", pr, "--role", role, "--agent", agent)
        assert code == 0, out

    def control(self, pr: str = "#7") -> tuple[int, str]:
        return self.call("pr-controle", str(self.ledger), str(self.project), "--pr", pr)


class TheSumOfAPr(unittest.TestCase):
    def test_a6_input_cache_write_and_output_count_and_cache_read_does_not(self) -> None:
        """#424 A6: 1 + 10 + 5 count; the 100 000 tokens read from the cache do not."""
        run = Run(self, "1000")
        run.log("a1", reply("a1", "m1", (1, 10, 100_000, 5)))
        run.register("a1")
        code, out = run.control()
        self.assertEqual(code, 0, out)
        self.assertIn("BUDGET-PR ok #7 somme=16 budget=1000", out)

    def test_a6_a_sum_equal_to_the_budget_passes_and_one_token_over_stops(self) -> None:
        """#424 A6: « at most »: the budget itself passes, one token more exits 1 with the detail per role."""
        run = Run(self, "100")
        run.log("a1", reply("a1", "m1", (10, 50, 0, 20)))
        run.log("a2", reply("a2", "m2", (5, 5, 0, 10)))
        run.register("a1", "coder")
        run.register("a2", "qc-conf")
        self.assertEqual(run.control()[0], 0)
        run.log("a2", reply("a2", "m2", (5, 5, 0, 11)))
        code, out = run.control()
        self.assertEqual(code, 1, out)
        for line in ("BUDGET-PR depasse #7 somme=101 budget=100", "DETAIL coder 80", "DETAIL qc-conf 21"):
            with self.subTest(line=line):
                self.assertIn(line, out)

    def test_a6_the_agents_of_a_role_add_up_and_those_of_another_pr_do_not_count(self) -> None:
        """#424 A6: the sum is per PR: two coders of #7 add up, the agent of #8 is left out."""
        run = Run(self, "1000")
        for agent, amount in (("a1", 100), ("a2", 200), ("a3", 900)):
            run.log(agent, reply(agent, f"m-{agent}", (amount, 0, 0, 0)))
        run.register("a1")
        run.register("a2")
        run.register("a3", pr="#8")
        code, out = run.control()
        self.assertEqual(code, 0, out)
        self.assertIn("somme=300", out)
        self.assertIn("DETAIL coder 300", out)

    def test_a6_a_reply_written_on_several_lines_counts_once_with_its_final_output(self) -> None:
        """#424 A6: the streamed line and the last line of one reply are one reply."""
        run = Run(self, "1000")
        run.log("a1", reply("a1", "m1", (1, 10, 0, 2), final=False), reply("a1", "m1", (1, 10, 0, 50)), reply("a1", "m1", (1, 10, 0, 50)))
        run.register("a1")
        code, out = run.control()
        self.assertEqual(code, 0, out)
        self.assertIn("somme=61 ", out)
        self.assertNotIn("partielle", out)

    def test_a6_an_agent_registered_twice_counts_once(self) -> None:
        """#424 A6: a coder resumed and registered again is the same agent."""
        run = Run(self, "1000")
        run.log("a1", reply("a1", "m1", (100, 0, 0, 0)))
        run.register("a1")
        run.register("a1")
        run.register("a1", "coder-correction")
        self.assertEqual(run.ledger.read_text(encoding="utf-8").count("a1"), 1)
        self.assertIn("somme=100 ", run.control()[1])

    def test_a6_a_log_is_found_by_the_id_of_the_agent_whatever_its_session_and_folder(self) -> None:
        """#424 A6: the log of an earlier session, or of a workflow, in a worktree outside the project, still counts."""
        run = Run(self, "1000")
        run.log("a1", reply("a1", "m1", (7, 0, 0, 0)), session="earlier")
        run.log("a2", reply("a2", "m2", (8, 0, 0, 0)), sub="subagents/workflows/w1")
        run.register("a1")
        run.register("a2")
        code, out = run.control()
        self.assertEqual(code, 0, out)
        self.assertIn("somme=15 ", out)

    def test_a6_partial_replies_and_unreadable_lines_are_said(self) -> None:
        """#424 A6: what the sum may leave out is printed with it."""
        run = Run(self, "1000")
        run.log("a1", reply("a1", "m1", (1, 1, 0, 1), final=False), '{"type": "assist')
        run.register("a1")
        code, out = run.control()
        self.assertEqual(code, 0, out)
        self.assertIn("1 réponse(s) partielle(s)", out)
        self.assertIn("1 ligne(s) illisible(s)", out)


class NothingToCount(unittest.TestCase):
    def test_a6_an_absent_key_is_without_object_and_reads_no_log(self) -> None:
        """#424 A6: no key, no ceiling, whatever the agents spent and even with a log missing."""
        run = Run(self, None)
        run.register("gone")
        code, out = run.control()
        self.assertEqual(code, 0, out)
        self.assertIn(f"sans objet (clé `{KEY}` absente)", out)

    def test_a6_the_key_counts_only_in_the_protected_file_of_origin_main(self) -> None:
        """#424 A6: protected: a value the working tree writes in `usine.md` does not count."""
        run = Run(self, None, tree=entry(KEY, "1"))
        run.log("a1", reply("a1", "m1", (100, 0, 0, 0)))
        run.register("a1")
        code, out = run.control()
        self.assertEqual(code, 0, out)
        self.assertIn("sans objet", out)

    def test_a6_a_pr_without_a_registered_agent_passes_and_says_so(self) -> None:
        """#424 A6: nothing registered is said, never passed off as a measured sum."""
        code, out = Run(self, "1000").control()
        self.assertEqual(code, 0, out)
        self.assertIn("aucun agent inscrit", out)


class AnAgentThatCannotBeRead(unittest.TestCase):
    def test_a6_a_registered_agent_without_a_log_exits_3(self) -> None:
        """#424 A6: a missing log is never counted as zero."""
        run = Run(self, "1000")
        run.log("a1", reply("a1", "m1", (5, 0, 0, 0)))
        run.register("a1")
        run.register("gone", "qc-gate")
        code, out = run.control()
        self.assertEqual(code, 3, out)
        self.assertIn("BUDGET-PR illisible #7 somme=5 budget=1000", out)
        self.assertIn("ILLISIBLE qc-gate gone", out)

    def test_a6_a_log_without_a_readable_reply_exits_3(self) -> None:
        """#424 A6: an empty log, or one of broken lines only, says nothing of what the agent spent."""
        for lines in ((), ('{"type": "user"}',), ('{"type": "assistant"}',), ("pas du JSON",)):
            with self.subTest(lines=lines):
                run = Run(self, "1000")
                run.log("a1", *lines)
                run.register("a1")
                code, out = run.control()
                self.assertEqual(code, 3, out)
                self.assertIn("ILLISIBLE coder a1", out)

    def test_a6_a_log_the_system_refuses_to_open_exits_3(self) -> None:
        """#424 A6: a folder where the log should be is a log that cannot be read."""
        run = Run(self, "1000")
        (run.config / "projects" / "-slug" / "s1" / "subagents" / "agent-a1.jsonl").mkdir(parents=True)
        run.register("a1")
        code, out = run.control()
        self.assertEqual(code, 3, out)
        self.assertIn("ILLISIBLE coder a1", out)

    def test_a6_a_reply_claude_code_wrote_itself_is_read_and_holds_no_token(self) -> None:
        """#424 A6: an agent the API refused spent nothing: its log is read, not unreadable."""
        run = Run(self, "1000")
        run.log("a1", reply("a1", "m1", (0, 0, 0, 0), model="<synthetic>"))
        run.register("a1")
        code, out = run.control()
        self.assertEqual(code, 0, out)
        self.assertIn("somme=0 ", out)

    def test_a6_an_overrun_already_proven_is_an_overrun_even_with_a_log_missing(self) -> None:
        """#424 A6: a missing log only adds to a sum that is already over."""
        run = Run(self, "10")
        run.log("a1", reply("a1", "m1", (11, 0, 0, 0)))
        run.register("a1")
        run.register("gone")
        code, out = run.control()
        self.assertEqual(code, 1, out)
        self.assertIn("BUDGET-PR depasse #7", out)
        self.assertIn("ILLISIBLE coder gone", out)


class AWrongCallOrKey(unittest.TestCase):
    def test_a6_a_key_that_is_not_a_number_of_tokens_above_zero_exits_2(self) -> None:
        """#424 A6: an unreadable key fails the control."""
        for keys in (entry(KEY, "un million"), entry(KEY, "0"), entry(KEY, "1000000 jetons"), entry(KEY, "1") + entry(KEY, "2")):
            with self.subTest(keys=keys):
                code, out = Run(self, keys=keys).control()
                self.assertEqual(code, 2, out)
                self.assertIn(f"`{KEY}`", out)

    def test_a6_a_configuration_git_cannot_read_exits_2(self) -> None:
        """#424 A6: outside a repository the key cannot be read: refused."""
        run = Run(self, "1000")
        code, out = run.call("pr-controle", str(run.ledger), str(run.dir), "--pr", "#7")
        self.assertEqual(code, 2, out)
        self.assertIn("usine-gardes.md", out)

    def test_a6_a_wrong_pr_role_or_agent_is_refused_and_nothing_is_written(self) -> None:
        """#424 A6: the PR is `#m`, the agent an id of letters, digits, `-` and `_`, the role a word."""
        run = Run(self, "1000")
        for pr, role, agent in (("7", "coder", "a1"), ("#7", "coder", "../a1"), ("#7", "coder", "a*"), ("#7", " ", "a1"), ("#7", "coder", "")):
            with self.subTest(pr=pr, role=role, agent=agent):
                code, out = run.call("pr-ajouter", str(run.ledger), "--pr", pr, "--role", role, "--agent", agent)
                self.assertEqual(code, 2, out)
                self.assertIn("ticket_budget.py : ", out)
                self.assertFalse(run.ledger.exists())

    def test_a6_the_control_of_a_wrong_pr_is_refused(self) -> None:
        """#424 A6: `pr-controle --pr 7` is a wrong call."""
        code, out = Run(self, "1000").control("7")
        self.assertEqual(code, 2, out)
        self.assertIn("`7`", out)


class TheLedgerHoldsBothBudgets(unittest.TestCase):
    def test_a6_the_ticket_commands_keep_the_lines_of_the_prs_and_do_not_count_them(self) -> None:
        """#424 A6: `ajouter` after `pr-ajouter` keeps the PR line; `controle` sums the ticket lines only."""
        run = Run(self, "1000")
        run.register("a1")
        note = run.dir / "n.txt"
        note.write_text("<usage><subagent_tokens>40</subagent_tokens></usage>", encoding="utf-8")
        code, out = run.call("ajouter", str(run.ledger), "--ticket", "#7", "--role", "coder", "--notification", str(note))
        self.assertEqual(code, 0, out)
        self.assertEqual(run.ledger.read_text(encoding="utf-8"), "PR #7\tcoder\ta1\n#7\tcoder\t40\n")
        code, out = run.call("controle", str(run.ledger), str(run.project), "--ticket", "#7")
        self.assertEqual(code, 0, out)
        self.assertIn("somme=40", out)

    def test_a6_a_relay_resumes_the_agents_of_each_pr_from_the_handoff(self) -> None:
        """#424 A6: `jetons_agents` carries `PR #m rôle id`; the successor finds the same sum."""
        first = Run(self, "100")
        first.log("a1", reply("a1", "m1", (60, 0, 0, 0)), session="first")
        first.register("a2", "qc conf", pr="#11")
        first.register("a1", "coder", pr="#7")
        code, lines = first.call("passation", str(first.ledger))
        self.assertEqual(code, 0, lines)
        self.assertEqual(lines, "  - PR #7 coder a1\n  - PR #11 qc conf a2\n")
        handoff = first.dir / "relais.md"
        handoff.write_text(
            "---\nprojet: demo\nfeature: F-0001\npassage_depart: 1792494562\n"
            f"jetons_agents:\n  - #3 coder 12\n{lines}"
            "en_vol: []\nfile_revue: []\nsauvetage: []\nsuccesseur:\nhooks_version: forge@test\n"
            "seuil:\ncontexte_passation: 151000\n---\n",
            encoding="utf-8",
        )
        self.assertEqual(len(check_handoff(handoff)["jetons_agents"]), 3)
        second = first.dir / "second.tsv"
        code, out = first.call("reprendre", str(second), str(handoff))
        self.assertEqual(code, 0, out)
        self.assertIn("3 ligne(s)", out)
        first.ledger = second
        first.log("a3", reply("a3", "m3", (41, 0, 0, 0)), session="second")
        first.register("a3", "qc-gate")
        code, out = first.control()
        self.assertEqual(code, 1, out)
        self.assertIn("somme=101", out)


class TheXmlFormOfANotification(unittest.TestCase):
    def test_a6_ajouter_reads_the_tokens_of_the_xml_usage_block(self) -> None:
        """#424 A6: `<subagent_tokens>41234</subagent_tokens>` is read, the last one when a report quotes another."""
        run = Run(self, "1000")
        note = run.dir / "n.txt"
        note.write_text(
            "<task-notification>\n<result>subagent_tokens: 5</result>\n"
            "<usage><subagent_tokens>41234</subagent_tokens><tool_uses>41</tool_uses><duration_ms>912000</duration_ms></usage>\n"
            "</task-notification>\n",
            encoding="utf-8",
        )
        code, out = run.call("ajouter", str(run.ledger), "--ticket", "#7", "--role", "coder", "--notification", str(note))
        self.assertEqual(code, 0, out)
        self.assertIn("#7 coder 41234", out)


class TheKeyIsProtectedAndDocumented(unittest.TestCase):
    def test_a6_the_key_bounds_the_agent(self) -> None:
        """#424 A6: `pr-token-budget` is read in `usine-gardes.md`."""
        self.assertIn(KEY, SENSITIVE_KEYS)

    def test_a6_the_template_documents_the_key_without_a_default(self) -> None:
        """#424 A6: one line of the key, a placeholder for its value, and the words of its absence."""
        template = TEMPLATE.read_text(encoding="utf-8")
        self.assertEqual(len(parse(template).get(KEY, [])), 1)
        self.assertIn(f"- `{KEY}` : `<", template)
        paragraph = flat(template.split(f"- `{KEY}` :", 1)[0].rstrip().rsplit("\n\n", 1)[-1])
        for phrase in (f"`{KEY}`", f"sans objet (clé `{KEY}` absente)", "aucune valeur", "lecture de cache"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, paragraph)


def qc_section() -> str:
    text = QC.read_text(encoding="utf-8")
    assert "\n## Budget de la PR\n" in text, "the skill qc has no section « Budget de la PR »"
    return flat(text.split("\n## Budget de la PR\n", 1)[1].split("\n## ", 1)[0])


class TheReviewHoldsTheBudget(unittest.TestCase):
    def test_a6_each_agent_is_registered_and_the_control_runs_before_each_launch(self) -> None:
        """#424 A6: the skill registers every agent of the PR and controls before each launch or resumption."""
        section = qc_section()
        for phrase in (
            'ticket_budget.py" pr-ajouter <registre> --pr',
            'ticket_budget.py" pr-controle <registre> <projet> --pr',
            "avant chaque lancement ou reprise d'un agent",
            "Code 0",
            "Code 1",
            "Code 2",
            "Code 3",
            f"sans objet (clé `{KEY}` absente)",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)

    def test_a6_an_overrun_leaves_the_pr_open_and_hands_it_to_the_human(self) -> None:
        """#424 A6: the stop: no new agent or part, an ACCEPT still merges, the human told, the lock released."""
        section = qc_section()
        for phrase in (
            "la PR reste ouverte",
            "aucun nouvel agent",
            "aucune nouvelle partie",
            "ceux en vol finissent",
            "un ACCEPT se fusionne",
            "`needs-your-attention` sur le ticket et sur la PR",
            "la somme, le budget",
            "le détail par rôle",
            "le dernier verdict",
            "l'étape non lancée",
            "finir la PR à la main",
            "la fermer",
            "changer la clé",
            "release-review",
            "aucun agent ne la retire",
            "pas un arrêt sur incident",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)

    def test_a6_the_rule_that_removes_the_label_excepts_the_budget_stop(self) -> None:
        """#424 A6: the general rule that removes `needs-your-attention` names the exception."""
        removal = flat(QC.read_text(encoding="utf-8").split("Retire-la quand la raison", 1)[1].split("\n## ", 1)[0])
        self.assertIn("`BUDGET-PR depasse`", removal)


class ThePassHoldsTheBudget(unittest.TestCase):
    def skill(self) -> str:
        return BUILD.read_text(encoding="utf-8")

    def part(self, start: str, end: str) -> str:
        return flat(self.skill().split(start, 1)[1].split(end, 1)[0])

    def test_a6_no_pass_resumes_a_ticket_stopped_on_the_budget(self) -> None:
        """#424 A6: while the label is there, the ticket is out of the three priorities of the pass."""
        section = self.part("## 1. L'état des tickets", "## 2. Lancer les coders")
        for phrase in ("`BUDGET-PR depasse`", "`needs-your-attention`", "aucun passage ne le reprend", "aucun agent ne retire"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)

    def test_a6_an_overdue_budget_stop_goes_to_no_decider(self) -> None:
        """#424 A6: `due` lists the label: the stop is the human's, no agent is launched on it."""
        step = self.part("9. **Les questions restées sans réponse.**", "## 1. L'état des tickets")
        self.assertIn("`BUDGET-PR depasse`", step)
        self.assertIn("aucun décideur", step)

    def test_a6_the_stop_is_not_an_incident_and_the_queue_goes_on(self) -> None:
        """#424 A6: the label without a merge stops the pass as an incident, except on a budget."""
        after = self.part("Après `/forge:qc` :", "## 3 bis.")
        self.assertIn("les arrêts sur budget", after)
        stops = flat(self.skill())
        self.assertIn("**Le budget d'une PR**", stops)
        rule = stops.split("**Le budget d'une PR**", 1)[1].split("**Plafond atteint**", 1)[0]
        for phrase in (f"`{KEY}`", "pr-ajouter", "pr-controle", "Budget de la PR", "pr-token-budget", "ticket suivant"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, rule)

    def test_a6_the_pinned_agent_stops_on_a_ticket_stopped_on_the_budget(self) -> None:
        """#424 A6: the mode `--ticket` writes nothing on a ticket stopped on the budget."""
        control = self.part("**Le contrôle du ticket.**", "**Ce que tu mènes.**")
        self.assertIn("`BUDGET-PR depasse`", control)

    def test_a6_the_skill_no_longer_says_there_is_no_budget_per_pr(self) -> None:
        """#424 A6: the sentence of round 0 is true again."""
        text = flat(self.skill())
        self.assertNotIn("forge n'a pas de clé de budget par PR", text)
        self.assertIn(f"pas dans celui d'une PR (clé `{KEY}`)", text)


if __name__ == "__main__":
    unittest.main()
