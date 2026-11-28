"""F-0003 A13 (ticket #401, part b): the token of an agent is renewed before each `Bash` command.

An installation token lives 60 minutes. Claude Code reads the file that `CLAUDE_ENV_FILE` names and runs it
ahead of each `Bash` command, so a file that asks `agent-token-command` for a token and exports it as
`GH_TOKEN` gives every gesture a fresh one, with no `gh` and no credential helper that keeps a token.

The file is played by a real POSIX shell, with a real command that gives a different token at each call. What
this does not play: Claude Code itself running the file in a live session (see the page of the feature).
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401  met les hooks sur le chemin d'import
from agent_identity import TOKEN_KEY, env_file

LAUNCH = "ghs_launch0000"
HUMANS = "ghp_" + "h" * 12
SHELLS = [name for name in ("sh", "bash") if shutil.which(name)]


def command_of(script: Path, source: str) -> str:
    script.write_text(source, encoding="utf-8")
    return f"'{sys.executable}' '{script}'"


def run_in_shell(shell: str, text: str, folder: Path, env: dict[str, str], line: str) -> subprocess.CompletedProcess[str]:
    """Source the file `text` then run `line`, as Claude Code does before a command."""
    path = folder / "agent-env.sh"
    path.write_text(text, encoding="utf-8")
    full = {"PATH": os.environ["PATH"], "HOME": str(folder), **env}
    return subprocess.run(
        [shell, "-c", f". '{path}'\n{line}"], cwd=folder, env=full, capture_output=True, text=True, timeout=60, check=False
    )


@unittest.skipUnless(os.name == "posix" and SHELLS, "the file is written for a POSIX shell, as `docs/installation.md` says")
class TheTokenIsRenewedBeforeEachCommand(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.project = self.root / "un projet"
        self.project.mkdir()
        self.counter = self.root / "count"
        self.counter.write_text("0", encoding="utf-8")

    def config(self, source: str) -> dict[str, list[str]]:
        return {TOKEN_KEY: [command_of(self.root / "app_token.py", source)]}

    def counting(self) -> dict[str, list[str]]:
        """A command that gives `ghs_n1`, `ghs_n2`...: a token that differs at each call."""
        return self.config(
            f"from pathlib import Path\np = Path({str(self.counter)!r})\nn = int(p.read_text()) + 1\n"
            "p.write_text(str(n))\nprint(f'ghs_n{n}')\n"
        )

    def token_after(self, shell: str, config: dict[str, list[str]], env: dict[str, str] | None = None) -> str:
        done = run_in_shell(shell, env_file(config, self.project, timeout=2), self.root, {"GH_TOKEN": LAUNCH, **(env or {})}, 'printf %s "$GH_TOKEN"')
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, "", "the file says nothing on the error output")
        return done.stdout

    def test_a13_each_command_gets_a_new_token_not_the_one_of_the_launch(self) -> None:
        """F-0003 A13: an agent launched an hour ago, with `GH_TOKEN` of its launch: the next command holds a fresh one."""
        for shell in SHELLS:
            with self.subTest(shell=shell):
                first = self.token_after(shell, self.counting())
                second = self.token_after(shell, self.counting())
                self.assertNotEqual(first, LAUNCH)
                self.assertTrue(first.startswith("ghs_n"))
                self.assertNotEqual(first, second)

    def test_a13_a_command_that_fails_never_leaves_the_humans_token_or_an_empty_one(self) -> None:
        """F-0003 A13, A12: a failing command, a silent one, a token of another prefix, two lines: `GH_TOKEN` stays the launch token.

        The `late` command prints a valid `ghs_` token after 4 s, past the 2 s bound of `token_after`: only the
        `timeout(1)` bound keeps the launch token, so the case fails when the bound is gone.
        """
        failures = {
            "exit": "import sys; print('ghs_leaked'); sys.exit(3)",
            "silent": "pass",
            "humans": f"print({HUMANS!r})",
            "two lines": "print('ghs_a'); print('ghs_b')",
            "late": "import time; time.sleep(4); print('ghs_late')",
        }
        for shell in SHELLS:
            for name, source in failures.items():
                if name == "late" and not shutil.which("timeout"):
                    continue
                with self.subTest(shell=shell, failure=name):
                    self.assertEqual(self.token_after(shell, self.config(source)), LAUNCH)

    def test_a13_the_other_github_tokens_are_gone_before_the_command(self) -> None:
        """F-0003 A9, A13: `GITHUB_TOKEN` and the others are unset, so `gh` has one token to read."""
        others = ["GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GITHUB_PERSONAL_ACCESS_TOKEN"]
        env = {name: HUMANS for name in others}
        text = env_file(self.counting(), self.project)
        line = "; ".join(f'printf "%s," "${{{name}-unset}}"' for name in others)
        for shell in SHELLS:
            with self.subTest(shell=shell):
                done = run_in_shell(shell, text, self.root, {"GH_TOKEN": LAUNCH, **env}, line)
                self.assertEqual(done.stdout, "unset," * len(others))

    def test_a13_the_command_runs_in_the_project_and_the_path_may_hold_a_space_or_a_quote(self) -> None:
        """F-0003 A13: the command of the key does not depend on the folder of the `Bash` command."""
        tricky = self.root / "l'autre projet"
        tricky.mkdir()
        config = self.config("import os; print('ghs_in_' + os.path.basename(os.getcwd()).replace(' ', '_').replace(chr(39), '_'))")
        for folder, expected in ((self.project, "ghs_in_un_projet"), (tricky, "ghs_in_l_autre_projet")):
            with self.subTest(project=folder.name):
                done = run_in_shell(
                    "sh", env_file(config, folder, timeout=10), self.root, {"GH_TOKEN": LAUNCH}, 'printf %s "$GH_TOKEN"'
                )
                self.assertEqual(done.stdout, expected)

    def test_a13_the_file_holds_the_command_and_no_token(self) -> None:
        """F-0003 A13, T10: the text names the key and runs its command; it never carries a token."""
        text = env_file(self.counting(), self.project)
        self.assertIn("GH_TOKEN", text)
        self.assertIn("app_token.py", text)
        self.assertNotIn("ghs_n1", text)
        self.assertNotIn(LAUNCH, text)


if __name__ == "__main__":
    unittest.main()
