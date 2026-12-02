"""The explicit launcher documents its current refusal and incomplete protection rollout."""

import unittest

import support
from test_codeowners import owned_patterns


class ExplicitTrialDocumentation(unittest.TestCase):
    def test_trial_code_has_a_human_code_owner(self) -> None:
        self.assertTrue(owned_patterns().get("/plugins/forge/scripts/trial/"))

    def test_homepage_links_to_the_launchers_own_runbook(self) -> None:
        text = (support.REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("docs/essai-explicite.md", text)

    def test_runbook_names_the_required_arguments_outcomes_and_unproven_parts(self) -> None:
        text = (support.REPO_ROOT / "docs/essai-explicite.md").read_text(encoding="utf-8")
        for token in ("trial/run.py", "--worktree", "--ticket", "--base", "--tool", "--repo",
                      "PUBLIE", "REFUSE", "ECHEC", "ANNULE", "PUBLICATION_PARTIELLE",
                      "PREUVE_ABSENTE", "usine-gardes.md", "#440", "partie B", "non exécuté"):
            with self.subTest(token=token):
                self.assertIn(token, text)
