"""F-0003 (ticket #402): a verified click becomes a `merge-grant` status, then the merge.

`merge_grant.py` runs as it is, against the fake GitHub of `grant_world`.
"""

import io
import os
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

import grant_world
import merge_grant
from grant_world import APP_TOKEN, HEAD, NEW_HEAD, comment, verdict


def run(github: grant_world.World, pr: str = "12") -> tuple[int, str]:
    """`merge_grant.py <project> <pr>`: its exit code and what it printed."""
    out = io.StringIO()
    with redirect_stdout(out):
        code = merge_grant.main([str(github.project), pr])
    return code, out.getvalue().strip()


class WithoutTheKey(unittest.TestCase):
    def test_a23_without_the_key_the_run_is_not_applicable_and_asks_github_nothing(self) -> None:
        """F-0003 A23: no `merge-grant` line: « sans objet », nothing read, nothing posted, no merge."""
        with grant_world.world({"merge-grant": []}) as github:
            code, out = run(github)
            self.assertEqual(github.calls(), [])
            self.assertIsNone(github.state()["merged"])
        self.assertEqual((code, out), (0, "sans objet (clé `merge-grant` absente)"))


class ProvableClick(unittest.TestCase):
    """The keys without which no click can be proven: the run never posts `success`."""

    def assert_nothing_granted(self, github: grant_world.World) -> None:
        self.assertEqual(github.calls("click"), [])
        self.assertEqual(github.posts(), [])
        self.assertIsNone(github.state()["merged"])

    def test_a21_without_human_collections_no_click_can_be_proven(self) -> None:
        """F-0003 A21: `merge-grant` without `human-collections`: never `success`, and the run says why."""
        with grant_world.world({"human-collections": []}) as github:
            code, out = run(github)
            self.assert_nothing_granted(github)
        self.assertEqual(code, 1)
        self.assertEqual(
            out, "NOT RUN : le clic ne peut pas être prouvé sans la clé `human-collections`"
        )

    def test_a89_while_the_agents_hold_the_humans_token_no_click_can_be_proven(self) -> None:
        """F-0003 A89: without `agent-token-command` or `agent-login`: never `success`."""
        for absent in ("agent-token-command", "agent-login"):
            with self.subTest(absent=absent), grant_world.world({absent: []}) as github:
                code, out = run(github)
                self.assert_nothing_granted(github)
                self.assertEqual(code, 1)
                self.assertEqual(
                    out,
                    "NOT RUN : le clic ne peut pas être prouvé tant que les agents tiennent le jeton de"
                    f" l'humain (clé `{absent}` absente)",
                )

    def test_a21_the_keys_count_only_in_the_guard_file_of_origin_main(self) -> None:
        """F-0003 A21: without `usine-gardes.md` on `origin/main`, every key sits in a file an agent edits."""
        with grant_world.world(guard_on_main=False) as github:
            code, out = run(github)
            self.assert_nothing_granted(github)
        self.assertEqual(code, 1)
        self.assertIn("NOT RUN", out)
        self.assertIn("usine-gardes.md", out)

    def test_a23_a_merge_grant_line_of_usine_md_does_not_count(self) -> None:
        """F-0003 A23: the guard file has no `merge-grant` line; one in `usine.md` changes nothing."""
        line = "human-click | python -c pass {pr} {sha}"
        with grant_world.world({"merge-grant": []}, in_usine={"merge-grant": line}) as github:
            code, out = run(github)
            self.assertEqual(github.calls(), [])
        self.assertEqual((code, out), (0, "sans objet (clé `merge-grant` absente)"))

    def test_a20_a_merge_grant_line_that_cannot_bind_a_click_to_a_head_is_not_run(self) -> None:
        """F-0003 A20 and A19: two lines, no context, or no `{sha}` or `{pr}` in the command."""
        faulty = (
            ["a | x {pr} {sha}", "b | x {pr} {sha}"],
            ["x {pr} {sha}"],
            ["human-click | x {pr}"],
            ["human-click | x {sha}"],
        )
        for lines in faulty:
            with self.subTest(lines=lines), grant_world.world({"merge-grant": lines}) as github:
                code, out = run(github)
                self.assert_nothing_granted(github)
                self.assertEqual(code, 1)
                self.assertTrue(out.startswith("NOT RUN : "), out)
                self.assertIn("`merge-grant`", out)
                self.assertNotIn("x {", out)


class WithoutAProvenClick(unittest.TestCase):
    """No proven click for the head: no `success`, no merge."""

    def assert_no_success(self, github: grant_world.World) -> None:
        self.assertEqual(github.posts(), [])
        self.assertEqual(github.state()["statuses"], [])
        self.assertIsNone(github.state()["merged"])

    def test_a18_without_a_click_the_run_waits(self) -> None:
        """F-0003 A18: the command exits 1: no `success`, no merge, nothing else touched on the PR."""
        with grant_world.world() as github:
            github.change(clicks=[])
            code, out = run(github)
            self.assert_no_success(github)
            self.assertEqual([call["args"] for call in github.calls("click")], [["12", HEAD]])
            self.assertEqual([call for call in github.calls("pr") if call["args"][0] != "view"], [])
        self.assertEqual((code, out), (0, f"WAITING : aucun clic pour la tête {HEAD} de la PR #12"))

    def test_a19_a_click_does_not_carry_to_a_new_head(self) -> None:
        """F-0003 A19: a click on the old head, a new push reviewed ACCEPT: the new head waits."""
        with grant_world.world() as github:
            github.change(head=NEW_HEAD, comments=[comment(verdict(HEAD)), comment(verdict(NEW_HEAD))])
            code, out = run(github)
            self.assert_no_success(github)
            self.assertEqual([call["args"] for call in github.calls("click")], [["12", NEW_HEAD]])
        self.assertEqual((code, out), (0, f"WAITING : aucun clic pour la tête {NEW_HEAD} de la PR #12"))

    def test_a20_any_other_exit_of_the_command_is_not_run(self) -> None:
        """F-0003 A20: exit 2 or 127: no `success`, `NOT RUN` and the reason, nothing of the output."""
        for exit_code in (2, 127):
            with self.subTest(exit_code=exit_code), grant_world.world() as github:
                github.change(click_exit=exit_code)
                code, out = run(github)
                self.assert_no_success(github)
                self.assertEqual(code, 1)
                self.assertEqual(out, f"NOT RUN : la commande de `merge-grant` a fini en code {exit_code}")

    def test_a20_a_command_that_does_not_answer_in_time_is_not_run(self) -> None:
        """F-0003 A20: a timeout: no `success`, `NOT RUN` and the reason."""
        with grant_world.world() as github, mock.patch.object(merge_grant, "CLICK_TIMEOUT_SECONDS", 1, create=True):
            github.change(click_exit="sleep")
            started = time.monotonic()
            code, out = run(github)
            self.assertLess(time.monotonic() - started, 15)
            self.assert_no_success(github)
        self.assertEqual((code, out), (1, "NOT RUN : la commande de `merge-grant` n'a pas répondu en 1 s"))

    def test_a17_without_an_accept_of_forge_qc_for_the_head_nothing_is_granted(self) -> None:
        """F-0003 A17: the click counts only on a head `forge:qc` accepted, in a verdict of the agents."""
        cases = {
            "no verdict": [],
            "reject": [comment(verdict(word="REJECT"))],
            "a later reject": [comment(verdict()), comment(verdict(word="REJECT"))],
            "another head": [comment(verdict(NEW_HEAD))],
            "another account": [comment(verdict(), login="someone")],
            "unreadable": [comment("VERDICT: ACCEPT\n")],
        }
        for name, comments in cases.items():
            with self.subTest(name), grant_world.world() as github:
                github.change(comments=comments)
                code, out = run(github)
                self.assert_no_success(github)
                self.assertEqual(github.calls("click"), [])
                self.assertEqual(code, 1)
                self.assertIn("NOT RUN : ", out)
                self.assertIn("forge:qc", out)

    def test_a17_only_an_open_pr_that_touches_a_protected_path_is_granted(self) -> None:
        """F-0003 A17: no `protected-path`, an unprotected diff or a closed PR: nothing to grant."""
        unprotected = "sans objet : aucun fichier de la PR #12 sous un chemin de la clé `protected-path`"
        cases = (
            ({"protected-path": []}, {}, 0, "sans objet (clé `protected-path` absente)"),
            ({}, {"files": ["README.md"]}, 0, unprotected),
            ({}, {"state": "MERGED"}, 1, "NOT RUN : la PR #12 n'est pas ouverte"),
            ({}, {"down": ["pr"]}, 1, "NOT RUN : `gh pr view` n'a pas répondu"),
            ({}, {"down": ["/comments"]}, 1, "NOT RUN : les commentaires de la PR #12 sont illisibles"),
        )
        for keys, changes, expected, line in cases:
            with self.subTest(line), grant_world.world(keys) as github:
                github.change(**changes)
                self.assertEqual(run(github), (expected, line))
                self.assert_no_success(github)
                self.assertEqual(github.calls("click"), [])

    def test_a89_github_is_asked_under_the_installation_token_only(self) -> None:
        """F-0003 A89: every call to `gh` carries the token of `agent-token-command`, never the human's."""
        with grant_world.world() as github:
            os.environ["GITHUB_TOKEN"] = grant_world.HUMAN_TOKEN
            github.change(clicks=[])
            run(github)
            calls = [call for call in github.calls() if call["program"] != "click"]
            self.assertTrue(calls)
            self.assertEqual({(call["token"], tuple(call["others"])) for call in calls}, {(APP_TOKEN, ())})
            self.assertEqual(os.environ["GH_TOKEN"], grant_world.HUMAN_TOKEN)
            self.assertEqual(os.environ["GITHUB_TOKEN"], grant_world.HUMAN_TOKEN)

    def test_a89_a_token_command_that_fails_never_falls_back_on_the_humans_token(self) -> None:
        """F-0003 A89: no installation token: nothing is asked of GitHub, whatever token the session holds."""
        with grant_world.world({"agent-token-command": ["exit 3"]}) as github:
            code, out = run(github)
            self.assertEqual(github.calls(), [])
        self.assertEqual(code, 1)
        self.assertIn("NOT RUN : ", out)
        self.assertIn("agent-token-command", out)


if __name__ == "__main__":
    unittest.main()
