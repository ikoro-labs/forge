"""F-0003 (ticket #402): `guard_git` lets a protected PR be merged on the status of a verified click.

The hook's `main` runs on a `Bash` event, as Claude Code hands it over, against the fake GitHub of
`grant_world`, under the installation token of the agents.
"""

import io
import json
import os
import unittest
from contextlib import redirect_stderr
from unittest import mock

import grant_world
import guard_git
from grant_world import APP_TOKEN, HEAD, NEW_HEAD, World, status

MERGE = f"gh pr merge 12 --merge --match-head-commit {HEAD}"
PROTECTED = "clé `protected-path`"


def hook(github: World, command: str = MERGE) -> tuple[int, str]:
    """The exit code of `guard_git` on `command`, and what it wrote to the agent."""
    event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(github.project)}
    err = io.StringIO()
    with (
        mock.patch.dict(os.environ, {"GH_TOKEN": APP_TOKEN}),
        mock.patch("sys.stdin", io.StringIO(json.dumps(event))),
        redirect_stderr(err),
    ):
        code = guard_git.main()
    return code, err.getvalue()


class TheStatusOnTheHead(unittest.TestCase):
    """Each refusal ends on its control: the same world, or the same world built anew when the refused
    condition is a key, with that one condition restored (the key, the command, the state of the PR),
    and the merge passes. The refusal is then due to that condition, not to a guard that refuses every
    merge."""

    def assert_lifted(self, github: World, command: str = MERGE) -> None:
        github.change(statuses=[*github.state()["statuses"], status(github.state()["head"])])
        self.assertEqual(hook(github, command), (0, ""))

    def assert_protected(self, github: World, command: str = MERGE) -> None:
        code, err = hook(github, command)
        self.assertEqual(code, 2, err)
        self.assertIn(PROTECTED, err)

    def test_a22_with_the_status_on_the_head_the_merge_of_a_protected_pr_passes(self) -> None:
        """F-0003 A22: `success` of the context on the head, posted by `agent-login`: the merge passes."""
        for command in (MERGE, f"gh pr merge --squash --match-head-commit={HEAD}"):
            with self.subTest(command=command), grant_world.world({}) as github:
                github.change(statuses=[status()])
                method = "squash" if "--squash" in command else "merge"
                (github.project / "docs" / "agents" / "usine.md").write_text(
                    f"- `merge-method` : `{method}`\n", encoding="utf-8"
                )
                self.assertEqual(hook(github, command), (0, ""))

    def test_a22_without_the_status_on_the_head_the_merge_is_refused_as_today(self) -> None:
        """F-0003 A22: no status, another context, another state, another poster: the human's merge."""
        cases = {
            "none": [],
            "another context": [status(context="ci")],
            "pending": [status(state="pending")],
            "another account": [status(login="someone")],
            "a newer failure": [status(), status(state="failure")],
            "a newer success of another account": [status(), status(login="someone")],
        }
        for name, statuses in cases.items():
            with self.subTest(name), grant_world.world() as github:
                github.change(statuses=statuses)
                self.assert_protected(github)
                self.assert_lifted(github)

    def test_a19_the_status_of_an_old_head_does_not_lift_the_refusal_of_the_new_one(self) -> None:
        """F-0003 A19 and A22: a new push after the click: the new head bears no status."""
        with grant_world.world() as github:
            github.change(statuses=[status()], head=NEW_HEAD)
            self.assert_protected(github)
            self.assert_protected(github, f"gh pr merge 12 --merge --match-head-commit {NEW_HEAD}")
            self.assert_lifted(github, f"gh pr merge 12 --merge --match-head-commit {NEW_HEAD}")

    def test_a19_the_merge_is_pinned_to_the_head_that_bears_the_status(self) -> None:
        """F-0003 A19 and A22: without the pin, a push between the check and the merge would slip in."""
        unpinned = (
            "gh pr merge 12 --merge",
            f"gh pr merge 12 --merge --match-head-commit {NEW_HEAD}",
            f"gh pr merge 12 --merge --body '--match-head-commit={HEAD}'",
            'gh pr merge 12 --merge --match-head-commit "$SHA"',
        )
        for command in unpinned:
            with self.subTest(command=command), grant_world.world() as github:
                github.change(statuses=[status()])
                code, err = hook(github, command)
                self.assertEqual(code, 2, err)
                self.assertIn(f"--match-head-commit {HEAD}", err)
                self.assertEqual(hook(github, MERGE), (0, ""))  # the pin restored

    def test_a22_the_status_lifts_nothing_for_another_form_of_merge(self) -> None:
        """F-0003 A22: `--admin`, `--auto`, a named repository and `gh api` stay the human's."""
        commands = (
            f"{MERGE} --admin",
            f"{MERGE} --auto",
            f"{MERGE} -R acme/other",
            f"GH_REPO=acme/other {MERGE}",
            f"gh pr merge https://github.com/acme/other/pull/12 --merge --match-head-commit {HEAD}",
            f"gh api -X PUT repos/acme/shop/pulls/12/merge -f merge_method=merge -f sha={HEAD}",
        )
        for command in commands:
            with self.subTest(command=command), grant_world.world() as github:
                github.change(statuses=[status()])
                code, err = hook(github, command)
                self.assertEqual(code, 2, err)
                self.assert_lifted(github)

    def test_a18_an_agent_cannot_write_the_status_by_gh_api(self) -> None:
        """F-0003 A18: no proven click, no `success`: the agent's own `gh api` post of it is refused."""
        endpoint = f"repos/acme/shop/statuses/{HEAD}"
        fields = "-f state=success -f context=human-click"
        for command in (f"gh api -X POST {endpoint} {fields}", f"gh api {endpoint} {fields}"):
            with self.subTest(command=command), grant_world.world() as github:
                code, err = hook(github, command)
                self.assertEqual(code, 2, err)
                self.assertIn("gh api", err)
                self.assert_protected(github)
                self.assert_lifted(github)

    def test_a21_a89_a23_without_the_keys_a_status_lifts_nothing(self) -> None:
        """F-0003 A21, A23 and A89: a status proves a click only while all four keys are declared."""
        for absent in ("merge-grant", "human-collections", "agent-token-command", "agent-login"):
            with self.subTest(absent=absent):
                with grant_world.world({absent: []}) as github:
                    github.change(statuses=[status()])
                    self.assert_protected(github)
                with grant_world.world() as github:
                    self.assert_lifted(github)

    def test_a23_keys_an_agent_can_edit_lift_nothing(self) -> None:
        """F-0003 A23: no guard file on `origin/main`: the grant keys of `usine.md` count for nothing."""
        with grant_world.world(guard_on_main=False) as github:
            github.change(statuses=[status()])
            self.assert_protected(github)
        with grant_world.world() as github:
            self.assert_lifted(github)

    def test_a22_unreadable_statuses_lift_nothing(self) -> None:
        """F-0003 A22 and A20: GitHub does not answer for the statuses: refused as today."""
        with grant_world.world() as github:
            github.change(statuses=[status()], down=["/commits/"])
            self.assert_protected(github)
            github.change(down=[])
            self.assert_lifted(github)

    def test_a22_the_status_lifts_only_the_protected_path_refusal(self) -> None:
        """F-0003 A22: red checks and a PR that changes the infra guard are refused all the same."""
        with grant_world.world() as github:
            github.change(statuses=[status()], checks_exit=1)
            code, err = hook(github)
            self.assertEqual(code, 2)
            self.assertIn("merge with checks not green", err)
            github.change(checks_exit=0)
            self.assertEqual(hook(github), (0, ""))
        with grant_world.world() as github:
            files = github.state()["files"]
            github.change(statuses=[status()], files=[*files, "plugins/forge/hooks/guard_git.py"])
            code, err = hook(github)
            self.assertEqual(code, 2)
            self.assertIn("this PR changes the infra guard", err)
            github.change(files=files)
            self.assertEqual(hook(github), (0, ""))


if __name__ == "__main__":
    unittest.main()
