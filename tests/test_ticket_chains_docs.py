"""F-0003 A80 (ikoro-labs/forge#409, part c): the skill, the design template, the page and the changelog say the chain check.

The seam is the text of the documents, as the neighbouring content tests read it (`test_ticket_zones.py`). The
behaviour itself is held by `test_ticket_chains.py`.
"""

import re
import unittest

import support

SKILL = support.PLUGIN / "skills" / "feature-design" / "SKILL.md"
PAGE = support.REPO_ROOT / "docs" / "usine-autonome.md"
CHANGELOG = support.REPO_ROOT / "CHANGELOG.md"
DESIGN_TEMPLATE = support.PLUGIN / "templates" / "features" / "design.md"


def flat(text: str) -> str:
    return " ".join(text.split())


class TheSkillTheTemplateAndTheDocsSayIt(unittest.TestCase):
    def graph_paragraph(self) -> str:
        text = flat(SKILL.read_text(encoding="utf-8"))
        return text.split("**Le graphe.**", 1)[1].split("**La matrice.**", 1)[0]

    def test_a80_the_design_skill_passes_the_design_to_check_and_says_what_to_do_on_chain(self) -> None:
        """F-0003 A80: the graph paragraph names `--design`, the `CHAIN` line, the line `Chaîne justifiée : ... | <raison>`, and the ways out."""
        paragraph = self.graph_paragraph()
        for phrase in (
            "ticket_graph.py check <suivi> <tickets> --design <design>",
            "`CHAIN`",
            "`Chaîne justifiée : #a > #b > #c > #d | <raison>`",
            "une ligne par chaîne listée",
            "raison vide",
            "recoupe le découpage",
            "`CYCLE #a > #b > #a`",
            "plus de 3 tickets",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, paragraph)

    def test_a80_the_design_template_carries_the_g9_line(self) -> None:
        """F-0003 A80: section 7 of the design template says where the line `Chaîne justifiée` goes, and the threshold."""
        section = flat(DESIGN_TEMPLATE.read_text(encoding="utf-8")).split("## 7. Découpage en tickets", 1)[1].split("## 8.", 1)[0]
        for phrase in ("Chaîne justifiée : #a > #b > #c > #d | <raison>", "plus de 3 tickets", "une ligne par chaîne"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)

    def test_a80_the_page_has_a_section_on_the_chains(self) -> None:
        """F-0003 A80: `docs/usine-autonome.md` says how `check` reads the chain, the option, the line G9, the cycle, and what was not run."""
        text = flat(PAGE.read_text(encoding="utf-8"))
        section = text.split("## Les chaînes de blocage", 1)[1].split(" ## ", 1)[0]
        for phrase in (
            "check <suivi> <tickets> --design <design>",
            "plus de 3 tickets",
            "`CHAIN #a > #b > #c > #d (<n> tickets, <état>)`",
            "Chaîne justifiée : #a > #b > #c > #d | <raison>",
            "sortie est 1 tant qu'une chaîne listée n'a pas sa ligne G9",
            "`CYCLE #a > #b > #a`",
            "écrit dans forge",
            "aucune clé",
            "un ticket fermé compte",
            "Windows",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)

    def test_a80_the_changelog_names_the_chain_check_and_what_was_not_tried(self) -> None:
        """F-0003 A80: the entry that brings the check names `CHAIN`, `Chaîne justifiée`, `--design`, `CYCLE`, and says no real repository was read."""
        entries = re.split(r"^(?=## \[)", CHANGELOG.read_text(encoding="utf-8"), flags=re.MULTILINE)
        brought = [flat(entry) for entry in entries if "`Chaîne justifiée`" in entry and entry.startswith("## [")]
        self.assertTrue(brought, "no entry of the CHANGELOG names the line `Chaîne justifiée`")
        for phrase in ("`CHAIN`", "`Chaîne justifiée`", "`--design`", "`CYCLE`", "aucun vrai dépôt"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, brought[0])


if __name__ == "__main__":
    unittest.main()
