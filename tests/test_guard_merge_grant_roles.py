"""F-0003 (ticket #402): the coder, the gate and the judges never run `merge_grant.py`, which merges.

The coder may not merge and the judges may not write to GitHub: the script does both behind a name
their guards did not read.
"""

import os
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401  met les hooks sur le chemin d'import
from guard_coder import refusal as coder_refusal
from guard_readonly import refusal as readonly_refusal

SCRIPT = '"${CLAUDE_PLUGIN_ROOT}/scripts/merge_grant.py"'
RUNS = (
    f"uv run --no-project --quiet python {SCRIPT} . 12",
    "python3 plugins/forge/scripts/merge_grant.py . 12",
    "cd /tmp && uv run --no-project /cache/forge/scripts/merge_grant.py . 12",
    "GH_TOKEN=x timeout 90 python scripts/merge_grant.py . 12",
    'bash -c "python scripts/merge_grant.py . 12"',
    "if true; then ./scripts/merge_grant.py . 12; fi",
    "python -m merge_grant . 12",
    f"uv run python scripts/bounded_run.py -- uv run python {SCRIPT} . 12",
)
# The coder writes, reads, lints and tests the file: none of it starts the script.
READS = (
    "cat plugins/forge/scripts/merge_grant.py",
    "git diff origin/main -- plugins/forge/scripts/merge_grant.py",
    "grep -n merge_grant.py docs/usine-autonome.md",
)
WORK = (
    "uv run --no-project --with ruff==0.17.3 ruff check plugins/forge/scripts/merge_grant.py",
    "uv run --no-project --with mypy==2.4.1 mypy plugins/forge/scripts/merge_grant.py",
    "uv run python scripts/bounded_run.py -- uv run python -m pytest tests/test_merge_grant.py",
)


class TheCoder(unittest.TestCase):
    def test_a18_the_coder_never_runs_the_merge_grant(self) -> None:
        """F-0003 A18: a coder that runs the script would post the status and merge its own PR."""
        for command in RUNS:
            with self.subTest(command=command):
                reason = coder_refusal("Bash", {"command": command})
                self.assertIn("`merge_grant.py` merges", reason or "")
        for command in (*READS, *WORK):
            with self.subTest(command=command):
                self.assertIsNone(coder_refusal("Bash", {"command": command}))


class TheGateAndTheJudges(unittest.TestCase):
    def refused(self, agent: str, command: str, project: str) -> str | None:
        event: dict[str, object] = {"agent_type": agent, "tool_name": "Bash", "tool_input": {"command": command}, "cwd": project}
        return readonly_refusal(event)

    def test_a18_the_gate_and_the_judges_never_run_the_merge_grant(self) -> None:
        """F-0003 A18: they never write to GitHub, through this script neither, whatever prefix the
        project lets them run."""
        with tempfile.TemporaryDirectory() as project:
            os.makedirs(os.path.join(project, "docs", "agents"))
            with open(os.path.join(project, "docs", "agents", "usine.md"), "w", encoding="utf-8") as usine:
                usine.write("- `readonly-command` : `uv run`\n")
            with mock.patch.dict(os.environ, {"HOME": project, "USERPROFILE": project, "CLAUDE_PROJECT_DIR": project}):
                for agent in ("forge:qc-gate", "forge:qc-conf", "forge:staff-engineer"):
                    for command in RUNS:
                        with self.subTest(agent=agent, command=command):
                            reason = self.refused(agent, command, project)
                            self.assertIn("`merge_grant.py` merges", reason or "")
                    for command in READS:
                        with self.subTest(agent=agent, command=command):
                            self.assertIsNone(self.refused(agent, command, project))


if __name__ == "__main__":
    unittest.main()
