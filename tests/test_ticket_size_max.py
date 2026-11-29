"""F-0003 A72 to A75 (ikoro-labs/forge#409, part a): the ticket cut reads its size threshold from the key
`ticket-size-max`, and writes each ticket's estimate on a `Taille estimée : <n> lignes lisibles` line.

- A72: with the key, a ticket over the threshold is cut into parts of the same ticket (`Refs #n`), each at
  most the threshold, and no new ticket is opened;
- A73: each published ticket (and each part) carries the line `Taille estimée : <n> lignes lisibles`;
- A74: without the key the size is still estimated and written, the cut is « sans objet (clé
  `ticket-size-max` absente) », no threshold is written in the skill, and the CHANGELOG entry says that
  such a project loses the 1 000-line cut;
- A75: tickets published before the key and not started are re-cut at the threshold; those in flight
  keep their rules.

The key is documented in `templates/usine.md` (free: `usine.md` holds it, see
`test_usine_keys_classified.py`) and in `docs/usine-autonome.md`.

The seam is the text the model reads: the rule of the skill that cuts the design into tickets, the
template and the page, as the neighbouring content tests (`test_ticket_pr_cap_small.py`) read them.
"""

import re
import unittest

import support
from usine import parse

KEY = "ticket-size-max"
SKILL = support.PLUGIN / "skills" / "feature-design" / "SKILL.md"
TEMPLATE = support.PLUGIN / "templates" / "usine.md"
PAGE = support.REPO_ROOT / "docs" / "usine-autonome.md"
CHANGELOG = support.REPO_ROOT / "CHANGELOG.md"


def flat(text: str) -> str:
    return " ".join(text.split())


def size_rule() -> str:
    """The bullet « La taille. » of the cut, on one line."""
    cut = flat(SKILL.read_text(encoding="utf-8").split("6. **Découper**", 1)[1].split("**The budget.**", 1)[0])
    assert "**La taille.**" in cut, "the skill has no rule « La taille. »"
    return cut.split("**La taille.**", 1)[1].split("- **", 1)[0]


class TheCutReadsTheKey(unittest.TestCase):
    def test_a72_the_threshold_is_the_key_and_a_ticket_over_it_is_cut_into_parts_of_the_same_ticket(self) -> None:
        """F-0003 A72: over `ticket-size-max`, the ticket is cut into parts (`Refs #n`), each at most the threshold."""
        rule = size_rule()
        for phrase in (f"`{KEY}`", "parties du même ticket", "`Refs #n`", "au plus"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, rule)

    def test_a72_a_part_is_never_a_new_ticket(self) -> None:
        """F-0003 A72: no new ticket is opened by the cut."""
        self.assertIn("jamais un ticket nouveau", size_rule())


class EachPublishedTicketCarriesItsSize(unittest.TestCase):
    def test_a73_each_ticket_and_each_part_carries_the_size_line(self) -> None:
        """F-0003 A73: the cut writes `Taille estimée : <n> lignes lisibles` on every ticket and every part it publishes."""
        rule = size_rule()
        for phrase in ("`Taille estimée : <n> lignes lisibles`", "chaque ticket", "chaque partie"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, rule)


class TheTemplateDocumentsTheKey(unittest.TestCase):
    def test_a72_the_template_holds_the_key_line_once(self) -> None:
        """F-0003 A72: `templates/usine.md` has one line `ticket-size-max`, with a number of lines as its value."""
        template = TEMPLATE.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(rf"^- `{KEY}` :", template, re.MULTILINE)), 1)
        self.assertEqual(len(parse(template)[KEY]), 1)

    def test_a72_the_template_words_the_absent_key(self) -> None:
        """F-0003 A72 and A74: the paragraph of the key says the cut is « sans objet » without it, and no value is guessed."""
        template = TEMPLATE.read_text(encoding="utf-8")
        paragraph = flat(template.split(f"- `{KEY}` :", 1)[0].rstrip().rsplit("\n\n", 1)[-1])
        for phrase in (f"`{KEY}`", f"sans objet (clé `{KEY}` absente)", "aucune valeur"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, paragraph)


class TicketsPublishedBeforeTheKey(unittest.TestCase):
    def test_a75_those_not_started_are_recut_at_the_threshold_and_those_in_flight_keep_their_rules(self) -> None:
        """F-0003 A75: published before the key and with no open or merged PR, re-cut at the threshold; in flight, kept."""
        rule = size_rule()
        for phrase in (
            f"publiés avant la clé `{KEY}`",
            "sans PR ouverte ni fusionnée",
            "redécoupés au seuil",
            "en cours gardent leurs règles",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, rule)

    def test_a75_the_page_says_the_same(self) -> None:
        """F-0003 A75: the page of the factory words the re-cut of the tickets not started and the rules of those in flight."""
        page = flat(PAGE.read_text(encoding="utf-8"))
        section = page.split("## La taille d'un ticket", 1)[1].split(" ## ", 1)[0]
        for phrase in ("sans PR ouverte ni fusionnée", "redécoupés au seuil", "gardent leurs règles"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)


class WithoutTheKeyTheCutIsWithoutObject(unittest.TestCase):
    def test_a74_the_size_is_still_estimated_and_written_and_the_cut_is_without_object(self) -> None:
        """F-0003 A74: key absent, the size is estimated and written; the cut is « sans objet (clé `ticket-size-max` absente) »."""
        rule = size_rule()
        for phrase in (f"sans objet (clé `{KEY}` absente)", "estimée et écrite", "aucun seuil"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, rule)

    def test_a74_no_threshold_is_written_in_the_skill(self) -> None:
        """F-0003 A74: no figure of lines stands in the skill: the only value is the key's, in the project."""
        text = SKILL.read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"\d[\d \u00a0\u202f.]*\s*lignes", text), [])

    def test_a74_the_page_words_the_key_its_absence_and_the_loss(self) -> None:
        """F-0003 A74: `docs/usine-autonome.md` lists the key and says a project without it loses the cut at 1 000 lines."""
        page = flat(PAGE.read_text(encoding="utf-8"))
        row = [line for line in PAGE.read_text(encoding="utf-8").splitlines() if line.startswith(f"| `{KEY}` |")]
        self.assertEqual(len(row), 1)
        section = page.split("## La taille d'un ticket", 1)[1].split(" ## ", 1)[0]
        for phrase in (f"sans objet (clé `{KEY}` absente)", "perd la coupe à 1 000 lignes", "`Taille estimée : <n> lignes lisibles`"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)

    def test_a74_the_changelog_entry_of_the_version_says_the_project_loses_the_cut_at_1000_lines(self) -> None:
        """F-0003 A74: the entry that brings the key says a project without it loses the cut at 1 000 lines."""
        entries = re.split(r"^(?=## \[)", CHANGELOG.read_text(encoding="utf-8"), flags=re.MULTILINE)
        brought = [flat(entry) for entry in entries if f"`{KEY}`" in entry and entry.startswith("## [")]
        self.assertTrue(brought, f"no entry of the CHANGELOG names the key `{KEY}`")
        for phrase in ("perd la coupe à 1 000 lignes", f"sans objet (clé `{KEY}` absente)"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, brought[0])
