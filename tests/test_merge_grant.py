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


if __name__ == "__main__":
    unittest.main()
