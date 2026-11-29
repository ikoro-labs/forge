"""F-0003 (ticket #402): a verified click becomes a `merge-grant` status, then the merge.

`merge_grant.py` runs as it is, against the fake GitHub of `grant_world`.
"""

import io
import unittest
from contextlib import redirect_stdout

import grant_world
import merge_grant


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


if __name__ == "__main__":
    unittest.main()
