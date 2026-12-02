"""Trial preflight uses immutable policy and the verified main checkout."""

import os
import unittest

import support  # noqa: F401
from agent_lock import lock_path
from bounded_run import key_budget
from trial.policy import Refusal, Request, prepare
from trial_support import TrialFixture


class TrialPreparation(TrialFixture):
    def test_root_is_the_verified_main_checkout_and_policy_comes_from_the_commit(self) -> None:
        (self.worktree / "docs/agents/usine-gardes.md").write_text("- `agent-slots` : `99`\n", encoding="utf-8")
        policy = self.prepare()
        self.assertEqual(policy.root, self.root.resolve())
        self.assertEqual(policy.base, self.base)
        self.assertEqual(policy.config["agent-slots"], ("2",))
        self.assertEqual(policy.zones, ("scripts",))
        with self.assertRaises(TypeError):
            policy.config["agent-slots"] = ("99",)

    def test_pause_at_main_checkout_refuses_a_launch_from_a_worktree(self) -> None:
        (self.root / ".claude").mkdir()
        (self.root / ".claude/PAUSED").touch()
        with self.assertRaisesRegex(Refusal, "PAUSE"):
            self.prepare()

    @unittest.skipUnless(os.name == "posix", "directory search permissions require POSIX")
    def test_unsearchable_pause_directory_refuses_preparation(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("root bypasses directory search permissions")
        folder = self.root / ".claude"
        folder.mkdir()
        pause = folder / "PAUSED"
        pause.touch()
        original_mode = folder.stat().st_mode
        try:
            folder.chmod(0o600)
            with self.assertRaises(PermissionError):
                pause.lstat()
            with self.assertRaisesRegex(Refusal, "PAUSE"):
                self.prepare()
        finally:
            folder.chmod(original_mode)

    def test_fractional_load_and_zero_wait_budget_matches_bounded_run(self) -> None:
        for value in ("4096 | 1.5 | 2 | 300", "4096 | 12 | 2 | 0", "4096 | 1.5 | 2 | 0"):
            with self.subTest(value=value):
                budget = key_budget({"run-budget": [value]})
                self.assertEqual(budget["min_available_mb"], 4096)
                (self.root / "docs/agents/usine-gardes.md").write_text(
                    f"- `agent-slots` : `2`\n- `run-budget` : `{value}`\n", encoding="utf-8",
                )
                self.git("commit", "-qam", "Set test budget")
                base = self.git("rev-parse", "HEAD")
                self.git("-C", str(self.worktree), "checkout", "--detach", base)
                self.request = Request(self.worktree, "471", "codex", base)
                self.assertEqual(self.prepare().config["run-budget"], (value,))

    def test_no_git_metadata_refuses_without_falling_back_to_cwd(self) -> None:
        self.request = Request(self.home, "471", "codex", self.base)
        with self.assertRaisesRegex(Refusal, "RACINE_INVALIDE"):
            self.prepare()

    def test_main_checkout_is_not_a_dedicated_ticket_worktree(self) -> None:
        self.request = Request(self.root, "471", "codex", self.base)
        with self.assertRaisesRegex(Refusal, "RACINE_INVALIDE"):
            self.prepare()

    def test_missing_access_closed_ticket_or_open_dependency_refuses(self) -> None:
        with self.assertRaisesRegex(Refusal, "ACCES_ABSENT"):
            prepare(self.request, lambda number: self.ticket, lambda tool: "")
        self.ticket["state"] = "CLOSED"
        with self.assertRaisesRegex(Refusal, "TICKET_INVALIDE"):
            self.prepare()
        self.ticket["state"] = "OPEN"
        self.ticket["body"] = "Blocked by: #470"
        with self.assertRaisesRegex(Refusal, "TICKET_INVALIDE"):
            self.prepare()

    def test_preflight_has_no_lock_or_agent_side_effect(self) -> None:
        self.prepare()
        self.assertFalse(lock_path(self.root, "471").exists())

    def test_unreadable_configuration_is_a_named_refusal(self) -> None:
        (self.root / "docs/agents/usine-gardes.md").write_text("- `agent-slots` : `many`\n", encoding="utf-8")
        self.git("commit", "-qam", "Invalid test policy")
        self.git("-C", str(self.worktree), "checkout", "--detach", self.git("rev-parse", "HEAD"))
        self.request = Request(self.worktree, "471", "codex", self.git("rev-parse", "HEAD"))
        with self.assertRaisesRegex(Refusal, "CONFIG_INVALIDE"):
            self.prepare()

