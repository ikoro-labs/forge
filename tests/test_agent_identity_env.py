"""F-0003 A9 and A10 (ticket #401, part b): the environment the dispatcher gives an agent.

`agent_env` is what ticket 8 calls when it launches an agent. It holds the installation token of the
App and no other GitHub token, the git identity of the App, and the `CLAUDE_ENV_FILE` of A13. A real
command gives the token, a fake `gh` on the `PATH` notes what a gesture is sent with; no real token,
no network, no App.

What this cannot prove: that GitHub names `agent-login` as the author of a gesture made with such a
token. That is GitHub's rule, and it is tried on a real installation (see the page of the feature).
"""

import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401  met les hooks sur le chemin d'import
from agent_identity import (
    LOGIN_KEY,
    TOKEN_KEY,
    IdentityError,
    agent_env,
    is_agent_token,
    mcp_refusal,
    write_refusal,
)

INSTALLATION = "ghs_" + "i" * 12
HUMANS = "ghp_" + "h" * 12
LOGIN = "mon-app[bot]"
HUMAN_VARIABLES = (
    "GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GITHUB_PERSONAL_ACCESS_TOKEN",
)


class Ids:
    """The numeric id of the App, as `lookup_user_id` would read it; the tokens it was asked under are noted."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def __call__(self, login: str, token: str) -> str:
        self.seen.append(token)
        return "4242"


class TheEnvironmentOfAnAgent(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        script = self.root / "app_token.py"
        script.write_text(f"print({INSTALLATION!r})", encoding="utf-8")
        self.config = {TOKEN_KEY: [f"'{sys.executable}' '{script}'"], LOGIN_KEY: [LOGIN]}
        self.human_env = {
            "PATH": os.environ["PATH"], "HOME": str(self.root), "OTHER": "kept",
            **{name: HUMANS for name in HUMAN_VARIABLES},
        }
        self.ids = Ids()

    def build(self, config: dict[str, list[str]] | None = None, base: dict[str, str] | None = None) -> dict[str, str]:
        return agent_env(
            self.config if config is None else config, base if base is not None else self.human_env,
            env_path=self.root / "agent-env.sh", project=self.root, user_id=self.ids,
        )

    def test_a9_the_environment_holds_the_installation_token_and_no_other_github_token(self) -> None:
        """F-0003 A9: the token is the one the command printed; `GH_TOKEN` is it, the four other variables are gone."""
        env = self.build()
        self.assertEqual(env["GH_TOKEN"], INSTALLATION)
        for name in HUMAN_VARIABLES[1:]:
            self.assertNotIn(name, env)
        self.assertTrue(is_agent_token(env))
        self.assertNotIn(HUMANS, "\n".join(env.values()))

    def test_a9_the_rest_of_the_environment_is_kept_and_the_given_one_is_not_changed(self) -> None:
        """F-0003 A9: `PATH` and the others pass; the mapping given in is left as it was."""
        before = dict(self.human_env)
        env = self.build()
        self.assertEqual(env["OTHER"], "kept")
        self.assertEqual(env["PATH"], self.human_env["PATH"])
        self.assertEqual(self.human_env, before)

    def test_a9_a_command_that_fails_gives_no_environment_and_never_the_humans_token(self) -> None:
        """F-0003 A9, A12: no token, no environment: `IdentityError` names the key; the human's token is not taken."""
        script = self.root / "app_token.py"
        script.write_text(f"import sys; sys.stderr.write({INSTALLATION!r}); sys.exit(3)", encoding="utf-8")
        with self.assertRaises(IdentityError) as caught:
            self.build()
        self.assertIn(f"`{TOKEN_KEY}`", str(caught.exception))
        self.assertNotIn(INSTALLATION, str(caught.exception))
        self.assertFalse((self.root / "agent-env.sh").exists())

    def test_a9_a_missing_or_unreadable_key_gives_no_environment(self) -> None:
        """F-0003 A9: without both keys there is no identity to give: `IdentityError`, never the human's environment."""
        for config in ({TOKEN_KEY: self.config[TOKEN_KEY]}, {LOGIN_KEY: [LOGIN]}, {}, {**self.config, LOGIN_KEY: [LOGIN, "x"]}):
            with self.subTest(keys=sorted(config)), self.assertRaises(IdentityError):
                self.build(config)

    def test_a14_the_environment_carries_the_git_identity_read_under_the_fresh_token(self) -> None:
        """F-0003 A14: the id is asked of GitHub with the installation token; author and committer are the App."""
        env = self.build()
        self.assertEqual(self.ids.seen, [INSTALLATION])
        email = f"4242+{LOGIN}@users.noreply.github.com"
        self.assertEqual(
            [env[name] for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")],
            [LOGIN, email, LOGIN, email],
        )

    def test_a13_the_environment_names_a_file_that_renews_the_token_and_holds_none(self) -> None:
        """F-0003 A13, T10: `CLAUDE_ENV_FILE` is the file; it holds the command of the key and not the token."""
        env = self.build()
        path = Path(env["CLAUDE_ENV_FILE"])
        self.assertEqual(path, self.root / "agent-env.sh")
        text = path.read_text(encoding="utf-8")
        self.assertIn("app_token.py", text)
        self.assertNotIn(INSTALLATION, text)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_a13_a_file_the_human_session_named_is_replaced_by_the_one_of_the_agent(self) -> None:
        """F-0003 A13: a `CLAUDE_ENV_FILE` already in the environment is not the agent's."""
        env = self.build(base={**self.human_env, "CLAUDE_ENV_FILE": "/somewhere/else.sh"})
        self.assertEqual(env["CLAUDE_ENV_FILE"], str(self.root / "agent-env.sh"))


class TheGestureIsSentUnderTheApp(unittest.TestCase):
    """A fake `gh` on the `PATH` notes the token and the identity a gesture is made with."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        self.notes = self.root / "notes"
        gh = bin_dir / "gh"
        gh.write_text(
            "#!/bin/sh\n"
            f'printf "%s|%s|%s|%s\\n" "$*" "${{GH_TOKEN-unset}}" "${{GITHUB_TOKEN-unset}}" "${{GIT_AUTHOR_EMAIL-unset}}" >> {self.notes}\n',
            encoding="utf-8",
        )
        gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
        script = self.root / "app_token.py"
        script.write_text(f"print({INSTALLATION!r})", encoding="utf-8")
        self.config = {TOKEN_KEY: [f"'{sys.executable}' '{script}'"], LOGIN_KEY: [LOGIN]}
        self.human_env = {
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "HOME": str(self.root),
            **{name: HUMANS for name in HUMAN_VARIABLES},
        }

    @unittest.skipUnless(os.name == "posix", "the fake `gh` is a POSIX shell script")
    def test_a10_a_pr_gesture_reaches_gh_with_the_app_token_alone_and_the_guard_lets_it_pass(self) -> None:
        """F-0003 A10: `gh pr create` and `gh pr merge` under the built environment see the App's token and no other.

        The identity GitHub then writes as the author is its own rule; this test shows only that nothing but
        the App's token can reach the call, and that `guard_git`'s check of the identity accepts it.
        """
        env = agent_env(
            self.config, self.human_env, env_path=self.root / "agent-env.sh", project=self.root, user_id=lambda login, token: "4242"
        )
        for verb in ("pr create --title t", "pr comment 1 --body b", "pr merge 1 --merge"):
            subprocess.run(["gh", *verb.split()], env=env, check=True, timeout=30, capture_output=True)
        lines = self.notes.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 3)
        for line in lines:
            _, token, other, email = line.split("|")
            self.assertEqual((token, other), (INSTALLATION, "unset"))
            self.assertEqual(email, f"4242+{LOGIN}@users.noreply.github.com")
        for gesture in ("gh pr create", "gh pr merge", "git push"):
            self.assertIsNone(write_refusal(self.config, env, gesture))
            self.assertIsNotNone(write_refusal(self.config, self.human_env, gesture))
        self.assertIsNotNone(mcp_refusal(self.config, "create_pull_request"), "an MCP tool stays closed under the identity")


if __name__ == "__main__":
    unittest.main()
