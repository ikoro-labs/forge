"""F-0003 A15 and A16 (ticket #401, part b): the line `agent-identity` of `factory_slo.py report`.

The PRs that carry the section `Rapport d'agent` and whose author is not `agent-login`, over the PRs that
carry it, on 30 days; target 0. Without the key `agent-login`, the line says "sans objet (clé `agent-login`
absente)". The `gh` answers are fake, the repository is a throwaway one.

Not played: the exact form of the `author` of a PR that an App opened (`gh` writes `app/<slug>`, GitHub's
own API writes `<slug>[bot]`); both are read as the same account.
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path

import support  # noqa: F401
from factory_slo import Factory, Sli, agent_identity, main
from test_factory_slo import SINCE, UNTIL, USINE, World, build, isolate, pr

NOW = datetime(2026, 11, 1, tzinfo=timezone.utc)
REPORT = "## Summary\n\nx\n\n## Rapport d'agent\n\n"
KEY = "- `agent-login` : `mon-app[bot]`\n"


def authored(number: int, created: str, login: str | None, body: str = REPORT) -> dict:
    author = None if login is None else {"login": login, "is_bot": login.startswith("app/")}
    return pr(number, created, body=body, author=author)


def four_prs() -> list[dict]:
    return [
        authored(1, "2026-10-05T00:00:00Z", "app/mon-app"),
        authored(2, "2026-10-06T00:00:00Z", "mon-app[bot]"),
        authored(3, "2026-10-07T00:00:00Z", "kevin"),
        authored(4, "2026-10-08T00:00:00Z", "kevin", body="## Summary\n\nno agent report here\n"),
        authored(5, "2026-09-01T00:00:00Z", "kevin"),
    ]


class TheAgentIdentityLine(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = World(Path(self.tmp.name))
        self.world.answers = {"repo view": {"nameWithOwner": "o/r", "defaultBranchRef": {"name": "main"}}, "pr list": four_prs()}
        isolate(self, self.tmp.name)
        self.asked: list[str] = []

    def keys(self, text: str) -> None:
        (self.world.root / "docs" / "agents" / "usine.md").write_text(USINE + text, encoding="utf-8")

    def sli(self) -> Sli:
        def run(cmd: list[str], cwd: Path) -> str:
            self.asked.append(" ".join(cmd))
            return self.world.runner(cmd, cwd)

        return agent_identity(Factory(self.world.root, SINCE, UNTIL, run))

    def test_a15_it_counts_the_agent_prs_that_another_account_opened_over_the_agent_prs(self) -> None:
        """F-0003 A15: 3 PRs carry the section in the window, 1 is not by `agent-login`: 1 over 3, target 0.

        A PR without the section and one opened before the window are in neither number.
        """
        self.keys(KEY)
        result = self.sli().to_dict()
        self.assertEqual(result["statut"], "calculé")
        self.assertEqual((result["numerateur"], result["denominateur"]), (1, 3))
        self.assertIn("1/3", self.sli().text)
        self.assertIn("cible 0", self.sli().text)

    def test_a15_the_gh_call_asks_for_the_author(self) -> None:
        """F-0003 A15: the author comes from `gh pr list --json`, so the field is in the call."""
        self.keys(KEY)
        self.sli()
        listing = next(call for call in self.asked if call.startswith("gh pr list"))
        self.assertIn("author", listing.split("--json")[1])

    def test_a15_a_pr_without_a_readable_author_is_not_taken_for_the_agents(self) -> None:
        """F-0003 A15: a deleted account (no author) is not `agent-login`: it counts in the numerator."""
        self.keys(KEY)
        self.world.answers["pr list"] = [authored(1, "2026-10-05T00:00:00Z", None), authored(2, "2026-10-06T00:00:00Z", "app/mon-app")]
        result = self.sli().to_dict()
        self.assertEqual((result["numerateur"], result["denominateur"]), (1, 2))

    def test_a15_no_agent_pr_in_the_window_is_sans_objet_not_zero(self) -> None:
        """F-0003 A15: nothing to divide: "sans objet" and why, never 0 of 0."""
        self.keys(KEY)
        self.world.answers["pr list"] = [authored(4, "2026-10-08T00:00:00Z", "kevin", body="## Summary\n")]
        result = self.sli().to_dict()
        self.assertEqual(result["statut"], "sans objet")
        self.assertIn("Rapport d'agent", result["raison"])

    def test_a16_without_the_key_the_line_is_sans_objet_and_names_it(self) -> None:
        """F-0003 A16: no `agent-login`: "sans objet (clé `agent-login` absente)"; the PRs are not even listed."""
        result = self.sli().to_dict()
        self.assertEqual(result["statut"], "sans objet")
        self.assertEqual(result["raison"], "clé `agent-login` absente")
        self.assertEqual(self.asked, [])

    def test_a16_a_key_that_is_not_one_line_is_sans_objet_and_does_not_guess(self) -> None:
        """F-0003 A16: two lines, or an empty one: no login is guessed."""
        for text in (KEY + "- `agent-login` : `autre[bot]`\n", "- `agent-login` : ` `\n"):
            with self.subTest(text=text):
                self.keys(text)
                result = self.sli().to_dict()
                self.assertEqual(result["statut"], "sans objet")
                self.assertIn("`agent-login`", result["raison"])


class TheAgentIdentityInTheReport(unittest.TestCase):
    """`factory_slo.py report` itself prints the line, in markdown and in JSON."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = build(Path(self.tmp.name))
        isolate(self, self.tmp.name, CLAUDE_CONFIG_DIR=str(Path(self.tmp.name) / "claude"))
        self.world.answers["pr list"] = four_prs()

    def configure(self, text: str) -> None:
        usine = USINE + "- `slo` : `accept-round-1 | >= 5 % | 31`\n" + text
        (self.world.root / "docs" / "agents" / "usine.md").write_text(usine, encoding="utf-8")

    def runner(self, cmd: list[str], cwd: Path) -> str:
        if cmd[:2] == ["gh", "api"] and cmd[2].endswith("/check-runs") and cmd[2] not in self.world.answers:
            return json.dumps({"check_runs": []})
        return self.world.runner(cmd, cwd)

    def report(self, *extra: str) -> str:
        out = io.StringIO()
        with redirect_stdout(out):
            main(["report", str(self.world.root), *extra], run=self.runner, now=NOW)
        return out.getvalue()

    def test_a15_the_report_shows_the_line_with_its_numerator_denominator_and_target(self) -> None:
        """F-0003 A15: the section names `agent-identity`, 1 over 3, and the target 0."""
        self.configure(KEY)
        text = self.report()
        section = text[text.index("Identité des agents"):]
        self.assertIn("`agent-identity`", section)
        self.assertIn("1/3", section)
        self.assertIn("cible 0", section)

    def test_a15_the_json_report_carries_the_same_line(self) -> None:
        """F-0003 A15: `report --json` has it under `identite`, with the numbers."""
        self.configure(KEY)
        document = json.loads(self.report("--json"))
        self.assertEqual((document["identite"]["numerateur"], document["identite"]["denominateur"]), (1, 3))

    def test_a16_without_the_key_the_report_says_sans_objet_and_names_the_key(self) -> None:
        """F-0003 A16: the key absent: the line reads « sans objet (clé `agent-login` absente) »."""
        self.configure("")
        text = self.report()
        section = text[text.index("Identité des agents"):]
        self.assertIn("sans objet (clé `agent-login` absente)", section)


if __name__ == "__main__":
    unittest.main()
