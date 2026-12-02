"""F-0004 A8: consumers can configure the free key without mistaking catalogs for proof."""

import unittest

import support
from adapter_models import replacements
from test_usine_keys_classified import FREE_KEYS
from usine import SENSITIVE_KEYS, parse


class AdapterModelDocumentation(unittest.TestCase):
    def test_a8_template_examples_are_valid_and_the_key_is_explicitly_free(self) -> None:
        text = (support.PLUGIN / "templates/usine.md").read_text(encoding="utf-8")
        self.assertIn("adapter-model", FREE_KEYS)
        self.assertNotIn("adapter-model", SENSITIVE_KEYS)
        config = parse(text)
        self.assertIn("adapter-model", config)
        self.assertEqual(len(replacements(config, "codex")), 2)

    def test_a8_documentation_carries_the_key_errors_and_unverified_offer_limit(self) -> None:
        text = (support.REPO_ROOT / "docs/modeles-et-jetons.md").read_text(encoding="utf-8")
        for token in ("adapter-model", "CONFIG_INVALIDE", "MODELE_ABSENT", "OFFRE_ILLISIBLE", "resolve_at"):
            self.assertIn(token, text)
        for page in ("README.md", "docs/sessions.md", "CHANGELOG.md"):
            with self.subTest(page=page):
                self.assertIn("adapter-model", (support.REPO_ROOT / page).read_text(encoding="utf-8"))
