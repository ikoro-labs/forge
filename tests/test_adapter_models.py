"""F-0004 A8: resolve the trusted G3 policy, then query the account offer."""

import os
import subprocess
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

import support  # noqa: F401
from adapter_models import ModelError, Offer, resolve, resolve_at


def installed(tool: str) -> Offer:
    models = {
        "gpt-6-astra", "gpt-6.1-sol", "gpt-6-luna", "k3.1-pro", "k3-256k", "kimi-for-coding",
    }
    return Offer(tool, "test-version", {model: frozenset({"low", "medium", "high"}) for model in models}, True)


def fixed_offer(value: Any) -> Callable[[str], Offer]:
    """The external reader may return malformed data; keep that boundary test explicit."""
    def read(tool: str) -> Offer:
        return value
    return read


class AdapterModels(unittest.TestCase):
    def test_a8_coder_uses_explicit_model_and_effort_from_g3(self) -> None:
        calls = []

        def custom_offer(tool):
            calls.append(tool)
            return Offer(tool, "test-version", {"gpt-6.1-sol": frozenset({"high"})}, True)

        result = resolve("codex", "coder", {}, custom_offer)
        self.assertEqual((result.level, result.model, result.effort), ("courant", "gpt-6.1-sol", "high"))
        self.assertIsNone(result.replacement)
        self.assertEqual(calls, ["codex"])

    def test_a8_all_seven_roles_resolve_for_each_adapter_and_translate_kimi_medium(self) -> None:
        roles = {
            "coder": "high", "qc-conf": "medium", "review-judge": "high", "review-recheck": "medium",
            "product-owner": "medium", "staff-engineer": "high", "qc-gate": "low",
        }
        for tool, normal, light in (("codex", "gpt-6.1-sol", "gpt-6-luna"), ("kimi", "k3-256k", "kimi-for-coding")):
            for role, effort in roles.items():
                with self.subTest(tool=tool, role=role):
                    result = resolve(tool, role, {}, installed)
                    expected_effort = "high" if tool == "kimi" and effort == "medium" else effort
                    self.assertEqual((result.model, result.effort), (light if role == "qc-gate" else normal, expected_effort))
                    self.assertEqual(result.level, "leger" if role == "qc-gate" else "courant")

    def test_a8_coder_sync_and_third_round_keep_high_effort(self) -> None:
        for tool, light, strong in (("codex", "gpt-6-luna", "gpt-6-astra"), ("kimi", "kimi-for-coding", "k3.1-pro")):
            for kwargs, expected in (({"mode": "sync"}, ("leger", light)), ({"round": 3}, ("fort", strong))):
                with self.subTest(tool=tool, kwargs=kwargs):
                    result = resolve(tool, "coder", {}, installed, **kwargs)
                    self.assertEqual((result.level, result.model, result.effort), (*expected, "high"))

    def test_a8_override_replaces_only_the_tool_level_pair_for_every_matching_role(self) -> None:
        config = {"adapter-model": ["codex | courant | custom-model"]}
        def custom_offer(tool):
            offer = installed(tool)
            return Offer(tool, offer.version, {**offer.models, "custom-model": frozenset({"medium", "high"})}, True)
        for role in ("coder", "qc-conf", "review-judge", "review-recheck", "product-owner", "staff-engineer"):
            result = resolve("codex", role, config, custom_offer)
            self.assertEqual(result.model, "custom-model")
            self.assertTrue(result.replacement)
        for tool, role, kwargs, expected in (
            ("kimi", "coder", {}, "k3-256k"), ("codex", "qc-gate", {}, "gpt-6-luna"),
            ("codex", "coder", {"mode": "sync"}, "gpt-6-luna"),
            ("codex", "coder", {"round": 3}, "gpt-6-astra"),
        ):
            with self.subTest(tool=tool, role=role, kwargs=kwargs):
                result = resolve(tool, role, config, custom_offer, **kwargs)
                self.assertEqual(result.model, expected)
                self.assertIs(result.replacement, False)

    def test_a8_invalid_or_duplicate_rows_for_either_tool_refuse_before_querying_the_offer(self) -> None:
        rows = [
            ["codex | courant"], ["codex | courant | model | extra"], ["codex | courant | "],
            ["other | courant | model"], ["codex | léger | model"], ["codex | courant | two models"],
            ["codex | courant | model\tname"], ["kimi | fort | "],
            ["codex | courant | one", "codex | courant | two"],
            ["kimi | courant | one", "kimi | courant | one"], [],
        ]
        def not_queried(tool):
            self.fail("an invalid configuration must refuse before querying the offer")
        for values in rows:
            with self.subTest(values=values), self.assertRaisesRegex(ValueError, "CONFIG_INVALIDE"):
                resolve("codex", "coder", {"adapter-model": values}, not_queried)

    def test_a8_invalid_role_tool_or_mode_has_a_named_error(self) -> None:
        for tool, role, kwargs in (
            ("other", "coder", {}), ("codex", "other", {}), ("codex", "coder", {"mode": "unknown"}),
            ("codex", "coder", {"round": 0}), ("codex", "coder", {"round": 4}),
            ("codex", "qc-gate", {"mode": "sync"}), ("codex", "qc-conf", {"round": 3}),
            ("codex", "coder", {"mode": "sync", "round": 3}),
        ):
            with self.subTest(tool=tool, role=role, kwargs=kwargs), self.assertRaisesRegex(ValueError, "CONFIG_INVALIDE"):
                resolve(tool, role, {}, installed, **kwargs)

    def test_a8_absent_model_or_effort_blocks_without_substituting_a_model(self) -> None:
        for models in ({}, {"gpt-6.1-sol": frozenset({"medium"})}, {"gpt-6.2-sol": frozenset({"high"})}):
            with self.subTest(models=models), self.assertRaisesRegex(ModelError, "MODELE_ABSENT") as raised:
                resolve("codex", "coder", {}, fixed_offer(Offer("codex", "test-version", models, True)))
            self.assertEqual((raised.exception.tool, raised.exception.model), ("codex", "gpt-6.1-sol"))
        config = {"adapter-model": ["codex | courant | unavailable"]}
        with self.assertRaisesRegex(ModelError, "MODELE_ABSENT") as raised:
            resolve("codex", "coder", config, installed)
        self.assertEqual(raised.exception.model, "unavailable")

    def test_a8_catalog_cache_missing_reader_or_unverified_account_is_not_an_offer(self) -> None:
        malformed_efforts: Any = "high"
        offers: tuple[Any, ...] = (
            Offer("codex", "test-version", {"gpt-6.1-sol": frozenset({"high"})}, False),
            Offer("kimi", "test-version", {"gpt-6.1-sol": frozenset({"high"})}, True),
            Offer("codex", "", {"gpt-6.1-sol": frozenset({"high"})}, True), None, {},
            Offer("codex", "test-version", {"gpt-6.1-sol": malformed_efforts}, True),
        )
        for offer in offers:
            with self.subTest(offer=offer), self.assertRaisesRegex(ValueError, "OFFRE_ILLISIBLE"):
                resolve("codex", "coder", {}, fixed_offer(offer))
        with self.assertRaisesRegex(ValueError, "OFFRE_ILLISIBLE"):
            resolve("codex", "coder", {}, None)

    def test_a8_reader_failure_does_not_leak_its_output_or_fall_back_to_g3(self) -> None:
        def broken(tool):
            raise TimeoutError("sensitive-provider-output")
        with self.assertRaisesRegex(ValueError, "OFFRE_ILLISIBLE") as raised:
            resolve("codex", "coder", {}, broken)
        self.assertNotIn("sensitive-provider-output", str(raised.exception))

    def test_a8_each_resolution_queries_the_offer_again(self) -> None:
        calls = []
        def disappearing(tool):
            calls.append(tool)
            return installed(tool) if len(calls) == 1 else Offer(tool, "test-version", {}, True)
        resolve("codex", "coder", {}, disappearing)
        with self.assertRaisesRegex(ValueError, "MODELE_ABSENT"):
            resolve("codex", "coder", {}, disappearing)
        self.assertEqual(calls, ["codex", "codex"])


class TrustedBase(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        environment = mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        for key in list(os.environ):
            if key.startswith(("CLAUDE_", "GIT_")):
                del os.environ[key]
        home = self.root / "home"
        home.mkdir()
        os.environ.update(HOME=str(home), USERPROFILE=str(home))
        self.git("init", "-q")
        self.git("config", "user.name", "model-test")
        self.git("config", "user.email", "")
        folder = self.root / "docs/agents"
        folder.mkdir(parents=True)
        (folder / "usine.md").write_text("- `adapter-model` : `codex | courant | gpt-6-luna`\n", encoding="utf-8")
        (folder / "usine-gardes.md").write_text("# Guard policy\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "Initial test configuration")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.root, capture_output=True, check=True, text=True).stdout.strip()

    def test_a8_mutable_worktree_does_not_replace_the_frozen_base_policy(self) -> None:
        (self.root / "docs/agents/usine.md").write_text("- `adapter-model` : `codex | courant | unavailable`\n", encoding="utf-8")
        result = resolve_at(self.root, self.base, "codex", "coder", installed)
        self.assertEqual((result.model, result.effort, result.base), ("gpt-6-luna", "high", self.base))

    def test_a8_unreadable_base_or_guard_configuration_refuses(self) -> None:
        with self.assertRaisesRegex(ModelError, "CONFIG_INVALIDE"):
            resolve_at(self.root, "missing-ref", "codex", "coder", installed)
        guard = self.root / "docs/agents/usine-gardes.md"
        guard.unlink()
        guard.mkdir()
        (guard / "unexpected").touch()
        self.git("add", ".")
        self.git("commit", "-qm", "Unreadable test configuration")
        with self.assertRaisesRegex(ModelError, "CONFIG_INVALIDE"):
            resolve_at(self.root, "HEAD", "codex", "coder", installed)


class ClaudeHeaders(unittest.TestCase):
    def test_a9_the_seven_claude_headers_keep_their_models_and_efforts(self) -> None:
        from test_plugin_content import frontmatter

        for role, model, effort in (
            ("coder", "sonnet", "high"), ("qc-conf", "sonnet", "medium"), ("qc-gate", "haiku", "low"),
            ("review-judge", "sonnet", "high"), ("review-recheck", "sonnet", "medium"),
            ("product-owner", "sonnet", "medium"), ("staff-engineer", "sonnet", "high"),
        ):
            with self.subTest(role=role):
                header = frontmatter(support.PLUGIN / "agents" / (role + ".md"))
                self.assertEqual((header["model"], header["effort"]), (model, effort))


if __name__ == "__main__":
    unittest.main()
