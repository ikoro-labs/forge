"""F-0003 (ticket #402): the coder, the gate and the judges never run `merge_grant.py`, which merges.

The coder may not merge and the judges may not write to GitHub: the script does both behind a name
their guards did not read. The guards refuse a command that names the script unless its raw text
proves a recognized simple read (`guard_coder.may_run_merge_grant`).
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
    "cat plugins/forge/scripts/merge_grant.py | python - . 12",
    "echo `python scripts/merge_grant.py . 12`",
    "python -c 'import merge_grant; merge_grant.main([\".\", \"12\"])'",
    "cp scripts/merge_grant.py /tmp/x.py && python /tmp/x.py . 12",
)
# The three forms a reading of the started program let through: an option value read as a lint, a
# module glued to `-m`, a script read from a heredoc.
WITH_A_LINT_AS_VALUE = "uv run --with ruff python scripts/merge_grant.py . 12"
GLUED_MODULE = "python -mmerge_grant . 12"
HEREDOC = "bash <<EOF\npython scripts/merge_grant.py . 12\nEOF"
SHELL_FORMS = {
    "command substitution": 'echo "$(python scripts/merge_grant.py . 12)"',
    "backtick substitution": "echo `python scripts/merge_grant.py . 12`",
    "assignment substitution": 'out="$(python scripts/merge_grant.py . 12)"',
    "heredoc substitution": 'cat <<EOF\n$(python scripts/merge_grant.py . 12)\nEOF',
    "git bisect run": "git bisect run python scripts/merge_grant.py . 12",
    "git alias": "git -c 'alias.grant=!python scripts/merge_grant.py . 12' grant",
    "gh alias": "gh alias set grant 'python scripts/merge_grant.py . 12'",
}
# These recognized reads do not start the script.
READS = (
    "cat plugins/forge/scripts/merge_grant.py",
    "git diff origin/main -- plugins/forge/scripts/merge_grant.py",
    "grep -n merge_grant.py docs/usine-autonome.md",
    "gh pr diff 12 | grep -n merge_grant | head -5",
)
# These commands do not execute the script, but a literal name in them is not a proven read.
OTHER_WORK = (
    "ruff check plugins/forge/scripts/merge_grant.py",
    "mypy plugins/forge/scripts/merge_grant.py",
    "git add plugins/forge/scripts/merge_grant.py tests/test_merge_grant.py",
)
TEST_OF_ANOTHER_FILE = "uv run python scripts/bounded_run.py -- uv run python -m pytest tests/test_merge_grant.py"
# What names the script through a launcher is refused even when it only lints: the guard does not read
# which program a launcher starts. A lint of the folder names no file.
LAUNCHED_LINT = "uv run --no-project --with ruff==0.17.3 ruff check plugins/forge/scripts/merge_grant.py"


def by_coder(command: str) -> str | None:
    return coder_refusal("Bash", {"command": command})


class TheCoder(unittest.TestCase):
    def assert_refused(self, command: str) -> None:
        self.assertIn("`merge_grant.py` merges", by_coder(command) or "")

    def test_a18_the_coder_never_runs_the_merge_grant(self) -> None:
        """F-0003 A18: a coder that runs the script would post the status and merge its own PR."""
        for command in (*RUNS, LAUNCHED_LINT, *OTHER_WORK):
            with self.subTest(command=command):
                self.assert_refused(command)
        for command in (*READS, TEST_OF_ANOTHER_FILE):
            with self.subTest(command=command):
                self.assertIsNone(by_coder(command))

    def test_a18_a_lint_named_as_an_option_value_does_not_clear_the_run(self) -> None:
        """F-0003 A18: `--with ruff` names a lint the launcher installs, not the program it starts."""
        self.assert_refused(WITH_A_LINT_AS_VALUE)

    def test_a18_a_module_glued_to_its_option_is_refused(self) -> None:
        """F-0003 A18: `-mmerge_grant` is `-m merge_grant` for Python."""
        self.assert_refused(GLUED_MODULE)

    def test_a18_a_script_a_shell_reads_from_a_heredoc_is_refused(self) -> None:
        """F-0003 A18: the body of the heredoc is the script `bash` runs."""
        self.assert_refused(HEREDOC)

    def test_a18_shell_forms_and_dispatchers_are_refused(self) -> None:
        for form, command in SHELL_FORMS.items():
            with self.subTest(form=form):
                self.assert_refused(command)

    def test_a18_powershell_cannot_run_a_named_grant(self) -> None:
        for command in SHELL_FORMS.values():
            with self.subTest(command=command):
                self.assertIn("`merge_grant.py` merges", coder_refusal("PowerShell", {"command": command}) or "")


class TheGateAndTheJudges(unittest.TestCase):
    AGENTS = ("forge:qc-gate", "forge:qc-conf", "forge:staff-engineer")

    def refused(self, agent: str, command: str, project: str) -> str | None:
        event: dict[str, object] = {"agent_type": agent, "tool_name": "Bash", "tool_input": {"command": command}, "cwd": project}
        return readonly_refusal(event)

    def assert_each_refuses(self, commands: tuple[str, ...]) -> None:
        """Each agent is refused each command for the script, whatever prefix the project lets it run."""
        with tempfile.TemporaryDirectory() as project:
            os.makedirs(os.path.join(project, "docs", "agents"))
            with open(os.path.join(project, "docs", "agents", "usine.md"), "w", encoding="utf-8") as usine:
                usine.write("- `readonly-command` : `uv run`\n")
            with mock.patch.dict(os.environ, {"HOME": project, "USERPROFILE": project, "CLAUDE_PROJECT_DIR": project}):
                for agent in self.AGENTS:
                    for command in commands:
                        with self.subTest(agent=agent, command=command):
                            reason = self.refused(agent, command, project)
                            self.assertIn("`merge_grant.py` merges", reason or "")
                    for command in READS:
                        with self.subTest(agent=agent, command=command):
                            self.assertIsNone(self.refused(agent, command, project))

    def test_a18_the_gate_and_the_judges_never_run_the_merge_grant(self) -> None:
        """F-0003 A18: they never write to GitHub, through this script neither."""
        self.assert_each_refuses(RUNS)

    def test_a18_a_lint_named_as_an_option_value_does_not_clear_the_run(self) -> None:
        """F-0003 A18: `--with ruff` names a lint the launcher installs, not the program it starts."""
        self.assert_each_refuses((WITH_A_LINT_AS_VALUE,))

    def test_a18_a_module_glued_to_its_option_is_refused(self) -> None:
        """F-0003 A18: `-mmerge_grant` is `-m merge_grant` for Python."""
        self.assert_each_refuses((GLUED_MODULE,))

    def test_a18_a_script_a_shell_reads_from_a_heredoc_is_refused(self) -> None:
        """F-0003 A18: the body of the heredoc is the script `bash` runs."""
        self.assert_each_refuses((HEREDOC,))

    def test_a18_shell_forms_and_dispatchers_are_refused(self) -> None:
        for form, command in SHELL_FORMS.items():
            with self.subTest(form=form):
                self.assert_each_refuses((command,))

    def test_a18_powershell_cannot_run_a_named_grant(self) -> None:
        with tempfile.TemporaryDirectory() as project:
            with mock.patch.dict(os.environ, {"HOME": project, "USERPROFILE": project, "CLAUDE_PROJECT_DIR": project}):
                for agent in self.AGENTS:
                    for command in SHELL_FORMS.values():
                        with self.subTest(agent=agent, command=command):
                            event: dict[str, object] = {
                                "agent_type": agent, "tool_name": "PowerShell",
                                "tool_input": {"command": command}, "cwd": project,
                            }
                            self.assertIn("`merge_grant.py` merges", readonly_refusal(event) or "")


if __name__ == "__main__":
    unittest.main()
