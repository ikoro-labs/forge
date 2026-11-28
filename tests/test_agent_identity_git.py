"""F-0003 A14 (ticket #401, part b): a commit written by an agent has the App as its git author.

The git identity travels in the environment (`GIT_AUTHOR_*`, `GIT_COMMITTER_*`), never in a `git config`:
the configuration is shared by every worktree. The commit is a real one, made by the real `git` in a
throwaway repository, with a throwaway `HOME`.
"""

import os
import subprocess
import tempfile
import unittest
from collections.abc import Mapping
from pathlib import Path

import support  # noqa: F401  met les hooks sur le chemin d'import
from agent_identity import IdentityError, git_identity, lookup_user_id

INSTALLATION = "ghs_" + "x" * 12
LOGIN = "mon-app[bot]"
EMAIL = "4242+mon-app[bot]@users.noreply.github.com"


def git(folder: Path, env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=folder, env=env, capture_output=True, text=True, check=False, timeout=30
    )
    if done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {done.stderr}")
    return done.stdout.strip()


class TheGitIdentityOfTheApp(unittest.TestCase):
    def test_a14_the_identity_is_the_noreply_address_of_the_app(self) -> None:
        """F-0003 A14: `<id>+<login>@users.noreply.github.com`, the login as the name, author and committer."""
        self.assertEqual(
            git_identity(LOGIN, "4242"),
            {
                "GIT_AUTHOR_NAME": LOGIN, "GIT_AUTHOR_EMAIL": EMAIL,
                "GIT_COMMITTER_NAME": LOGIN, "GIT_COMMITTER_EMAIL": EMAIL,
            },
        )

    def test_a14_a_commit_made_under_that_environment_has_the_app_as_author_and_the_push_goes_through(self) -> None:
        """F-0003 A14: the real `git`, no `user.name` anywhere: author and committer are the App; a push to a remote works.

        The remote is a local bare repository: GitHub's own acceptance of the address (its rule on private
        emails) is not played here.
        """
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            env = {
                "PATH": os.environ["PATH"], "HOME": folder, "USERPROFILE": folder,
                "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
                **git_identity(LOGIN, "4242"),
            }
            remote, work = root / "remote.git", root / "work"
            remote.mkdir()
            work.mkdir()
            git(remote, env, "init", "-q", "--bare", "-b", "main")
            git(work, env, "init", "-q", "-b", "main")
            (work / "a.txt").write_text("a\n", encoding="utf-8")
            git(work, env, "add", "a.txt")
            git(work, env, "commit", "-q", "-m", "feat: a")
            shown = git(work, env, "log", "-1", "--format=%an|%ae|%cn|%ce")
            self.assertEqual(shown, f"{LOGIN}|{EMAIL}|{LOGIN}|{EMAIL}")
            git(work, env, "push", "-q", str(remote), "HEAD:refs/heads/feat/a")
            self.assertEqual(git(remote, env, "log", "-1", "--format=%ae", "feat/a"), EMAIL)

    def test_a14_a_login_or_an_id_that_could_break_the_address_is_refused(self) -> None:
        """F-0003 A14: the login and the id come from a key and from GitHub; neither may carry a newline, a space or a `<`."""
        for login, user_id in (
            ("app\nevil", "1"), ("a b", "1"), ("a<b>", "1"), ("", "1"), ("mon-app[bot]", "12a"),
            ("mon-app[bot]", ""), ("mon-app[bot]", "1\n2"),
        ):
            with self.subTest(login=login, user_id=user_id), self.assertRaises(IdentityError):
                git_identity(login, user_id)


class TheNumericIdOfTheApp(unittest.TestCase):
    def test_a14_the_id_is_asked_of_github_under_the_installation_token(self) -> None:
        """F-0003 A14: `gh api users/<login>` with the installation token; the login is URL-encoded; the id is returned."""
        calls: list[tuple[list[str], Mapping[str, str]]] = []

        def run(argv: list[str], env: Mapping[str, str]) -> str:
            calls.append((argv, env))
            return "4242\n"

        self.assertEqual(lookup_user_id(LOGIN, INSTALLATION, run), "4242")
        argv, env = calls[0]
        self.assertEqual(argv[:3], ["gh", "api", "users/mon-app%5Bbot%5D"])
        self.assertEqual(env["GH_TOKEN"], INSTALLATION)

    def test_a14_an_answer_that_is_not_a_number_or_a_failed_call_is_an_error_without_the_token(self) -> None:
        """F-0003 A14, T10: not digits, a failing `gh`: `IdentityError`, and the token is in no message."""

        def not_a_number(argv: list[str], env: Mapping[str, str]) -> str:
            return f"{INSTALLATION}\n"

        def failing(argv: list[str], env: Mapping[str, str]) -> str:
            raise OSError(f"gh failed with {INSTALLATION}")

        for name, run in (("not a number", not_a_number), ("failing", failing)):
            with self.subTest(case=name), self.assertRaises(IdentityError) as caught:
                lookup_user_id(LOGIN, INSTALLATION, run)
            self.assertNotIn(INSTALLATION, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
