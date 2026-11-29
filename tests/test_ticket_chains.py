"""F-0003 A80 and A81 (ikoro-labs/forge#409, part c): `ticket_graph.py check` lists the long chains of the graph.

- A80: four tickets chained by `blocked_by` (a chain of more than 3): `check` prints a `CHAIN` line that lists the
  chain, and exits 1 until the design carries the line `Chaîne justifiée : #a > #b > #c > #d | <raison>` that
  names it, one line per chain listed;
- A81: a chain of 3 tickets: no `CHAIN` line.

The seam is the `gh` call, the one the script already injects (`Gh`), answered by the small in-memory GitHub of
`test_ticket_graph.py`; the design is a real file named by the option `--design`. The chain is the longest path of
the graph between the tickets of the feature (C09), counted in tickets, the blocker first.
"""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import support  # noqa: F401  puts the scripts on the import path
from test_ticket_graph import TRACKING, FakeGitHub
from ticket_graph import main


def github(edges: list[tuple[int, int]], extra: tuple[int, ...] = ()) -> FakeGitHub:
    """A GitHub whose graph holds each `(blocker, blocked)` of `edges`, and whose texts say the same.

    The tickets are those of the edges, except those of `extra`, which exist in the graph without being
    sub-issues of the tracking issue (a blocker that is not a ticket of the feature).
    """
    numbers = sorted({n for edge in edges for n in edge})
    bodies: dict[int, str] = {}
    for number in numbers:
        blockers = sorted(blocker for blocker, blocked in edges if blocked == number)
        declared = f"Blocked by {', '.join(f'#{b}' for b in blockers)}\n\n" if blockers else ""
        bodies[number] = f"{declared}Ticket {number}."
    fake = FakeGitHub(bodies)
    fake.subs[TRACKING] = {n for n in numbers if n not in extra}
    for blocker, blocked in edges:
        fake.blocked.setdefault(blocked, set()).add(blocker)
    return fake


def check(fake: FakeGitHub, tickets: list[int], design: str | None = None) -> tuple[int, str]:
    """Run `ticket_graph.py check` on `tickets`; `design` is written to a file and named by `--design`."""
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp, redirect_stdout(out), redirect_stderr(out):
        argv = ["check", str(TRACKING), *map(str, tickets)]
        if design is not None:
            file = Path(tmp) / "design.md"
            file.write_text(design, encoding="utf-8")
            argv += ["--design", str(file)]
        code = main(argv, gh=fake)
    return code, out.getvalue()


def chain_lines(out: str) -> list[str]:
    return [line for line in out.splitlines() if line.startswith("CHAIN ")]


def everyone(edges: list[tuple[int, int]]) -> list[int]:
    return sorted({n for edge in edges for n in edge})


FOUR = [(11, 12), (12, 13), (13, 14)]
NAMED = "Chaîne justifiée : #11 > #12 > #13 > #14 | the four steps share one schema\n"


class AChainOfMoreThanThreeIsListed(unittest.TestCase):
    def test_a80_four_chained_tickets_print_a_chain_line_and_exit_1_without_a_justification(self) -> None:
        """F-0003 A80: 11 > 12 > 13 > 14 and a design with no `Chaîne justifiée` line: one `CHAIN` line listing it, the blocker first, exit 1."""
        code, out = check(github(FOUR), [11, 12, 13, 14], design="# Design\n\nNothing here.\n")
        self.assertEqual(code, 1, out)
        self.assertEqual(len(chain_lines(out)), 1, out)
        self.assertTrue(chain_lines(out)[0].startswith("CHAIN #11 > #12 > #13 > #14"), out)
        self.assertNotIn("GRAPH ok", out)

    def test_a80_without_a_design_the_chain_is_listed_and_unjustified(self) -> None:
        """F-0003 A80: no `--design` named: nothing can justify the chain, so the line is printed and the exit is 1; no default design is guessed."""
        code, out = check(github(FOUR), [11, 12, 13, 14])
        self.assertEqual(code, 1, out)
        self.assertEqual(len(chain_lines(out)), 1, out)
        self.assertIn("no --design", out)

    def test_a80_the_line_of_the_design_that_names_the_chain_lets_the_check_pass(self) -> None:
        """F-0003 A80: `Chaîne justifiée : #11 > #12 > #13 > #14 | <raison>` in the design: the chain is still listed, the exit is 0 and the last line `GRAPH ok`."""
        code, out = check(github(FOUR), [11, 12, 13, 14], design=f"# Design\n\n{NAMED}")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(chain_lines(out)), 1, out)
        self.assertEqual(out.strip().splitlines()[-1], "GRAPH ok")

    def test_a80_a_justification_with_an_empty_reason_is_refused(self) -> None:
        """F-0003 A80: the line names the chain but the reason is empty, blank or missing: it does not count and the exit is 1."""
        for line in (
            "Chaîne justifiée : #11 > #12 > #13 > #14 |",
            "Chaîne justifiée : #11 > #12 > #13 > #14 |    ",
            "Chaîne justifiée : #11 > #12 > #13 > #14",
        ):
            with self.subTest(line=line):
                code, out = check(github(FOUR), [11, 12, 13, 14], design=f"{line}\n")
                self.assertEqual(code, 1, out)

    def test_a80_the_output_says_the_reason_is_empty(self) -> None:
        """F-0003 A80: a line that names the chain with an empty reason is named as such, so that the author knows why it does not count."""
        code, out = check(github(FOUR), [11, 12, 13, 14], design="Chaîne justifiée : #11 > #12 > #13 > #14 |  \n")
        self.assertEqual(code, 1, out)
        self.assertIn("empty reason", out)

    def test_a80_a_justification_that_names_another_chain_does_not_count(self) -> None:
        """F-0003 A80: another chain, a sub-chain, a longer one, the same tickets in another order, or `#1` or `#140` for another number: none justifies 11 > 12 > 13 > 14."""
        others = (
            "#21 > #22 > #23 > #24",
            "#11 > #12 > #13",
            "#12 > #13 > #14",
            "#11 > #12 > #13 > #14 > #15",
            "#14 > #13 > #12 > #11",
            "#1 > #12 > #13 > #14",
            "#11 > #12 > #13 > #140",
        )
        for named in others:
            with self.subTest(named=named):
                code, out = check(github(FOUR), [11, 12, 13, 14], design=f"Chaîne justifiée : {named} | a reason\n")
                self.assertEqual(code, 1, out)

    def test_a80_the_justification_is_read_in_a_list_item_with_bold_or_an_escaped_bar(self) -> None:
        """F-0003 A80: a list item, bold, the bar escaped as in a table, spaces around the arrows, a bar inside the reason: each names the chain."""
        for line in (
            "- Chaîne justifiée : #11 > #12 > #13 > #14 | reason",
            "- **Chaîne justifiée** : #11 > #12 > #13 > #14 | reason",
            "Chaîne justifiée : #11>#12>#13>#14 \\| reason",
            "  Chaîne justifiée :   #11  >  #12 > #13 > #14   |   reason | with a bar",
        ):
            with self.subTest(line=line):
                code, out = check(github(FOUR), [11, 12, 13, 14], design=f"{line}\n")
                self.assertEqual(code, 0, out)

    def test_a80_the_tickets_may_be_given_in_any_order(self) -> None:
        """F-0003 A80: 14 13 12 11, or 12 14 11 13: the same `CHAIN` line, blocker first."""
        for order in ([14, 13, 12, 11], [12, 14, 11, 13]):
            with self.subTest(order=order):
                code, out = check(github(FOUR), order)
                self.assertEqual(code, 1, out)
                self.assertTrue(chain_lines(out)[0].startswith("CHAIN #11 > #12 > #13 > #14"), out)

    def test_a80_a_chain_of_five_is_listed_whole_and_once(self) -> None:
        """F-0003 A80: 11 > ... > 15 is one chain of 5, not the sub-chains of 4 inside it."""
        edges = [*FOUR, (14, 15)]
        code, out = check(github(edges), everyone(edges))
        self.assertEqual(code, 1, out)
        self.assertEqual(len(chain_lines(out)), 1, out)
        self.assertTrue(chain_lines(out)[0].startswith("CHAIN #11 > #12 > #13 > #14 > #15"), out)

    def test_a80_two_chains_that_share_tickets_are_two_lines_each_needing_its_own_justification(self) -> None:
        """F-0003 A80: 11 > 12 > 13 > 14 and 11 > 12 > 13 > 15: two `CHAIN` lines; naming one leaves the exit at 1, naming both gives 0."""
        edges = [*FOUR, (13, 15)]
        tickets = everyone(edges)
        code, out = check(github(edges), tickets)
        self.assertEqual((code, len(chain_lines(out))), (1, 2), out)
        self.assertEqual(check(github(edges), tickets, design=NAMED)[0], 1)
        both = NAMED + "Chaîne justifiée : #11 > #12 > #13 > #15 | other reason\n"
        self.assertEqual(check(github(edges), tickets, design=both)[0], 0)

    def test_a80_a_branching_graph_lists_each_maximal_path_of_more_than_three(self) -> None:
        """F-0003 A80: 11 blocks 12 and 13, both block 14, 14 blocks 15: the two paths of 4 tickets are listed; the path of 3 (11 > 16 > 17) is not."""
        edges = [(11, 12), (11, 13), (12, 14), (13, 14), (14, 15), (11, 16), (16, 17)]
        code, out = check(github(edges), everyone(edges))
        self.assertEqual(code, 1, out)
        listed = sorted(line.split(" (")[0] for line in chain_lines(out))
        self.assertEqual(listed, ["CHAIN #11 > #12 > #14 > #15", "CHAIN #11 > #13 > #14 > #15"], out)

    def test_a80_two_separate_chains_are_both_listed(self) -> None:
        """F-0003 A80: two chains of 4 and 5 with no ticket in common: both listed."""
        edges = [*FOUR, (31, 32), (32, 33), (33, 34), (34, 35)]
        code, out = check(github(edges), everyone(edges))
        self.assertEqual((code, len(chain_lines(out))), (1, 2), out)

    def test_a80_a_cycle_is_reported_and_the_check_ends(self) -> None:
        """F-0003 A80: 11 > 12 > 13 > 11, a pair, and a ticket that blocks itself: a `CYCLE` line each, exit 1, no endless walk."""
        cases = (
            ([(11, 12), (12, 13), (13, 11)], "CYCLE #11 > #12 > #13 > #11"),
            ([(11, 12), (12, 11), (12, 13), (13, 14), (14, 15)], "CYCLE #11 > #12 > #11"),
            ([(11, 11)], "CYCLE #11 > #11"),
        )
        for edges, expected in cases:
            with self.subTest(edges=edges):
                code, out = check(github(edges), everyone(edges))
                self.assertEqual(code, 1, out)
                self.assertIn(expected, out)
                self.assertNotIn("GRAPH ok", out)

    def test_a80_a_blocker_that_is_not_a_ticket_of_the_feature_is_not_in_the_chain(self) -> None:
        """F-0003 A80: 99 > 11 > 12 > 13 where 99 is outside the tickets given: the chain of the feature is 3, no line."""
        code, out = check(github([(99, 11), (11, 12), (12, 13)], extra=(99,)), [11, 12, 13])
        self.assertEqual(code, 0, out)
        self.assertEqual(chain_lines(out), [])

    def test_a80_an_outside_blocker_does_not_lengthen_the_chain_or_hide_it(self) -> None:
        """F-0003 A80: 99 > 11 > 12 > 13 > 14 with 99 outside the tickets given: the chain is 11 > 12 > 13 > 14, of 4 tickets, listed."""
        code, out = check(github([(99, 11), *FOUR], extra=(99,)), [11, 12, 13, 14])
        self.assertEqual(code, 1, out)
        self.assertEqual([line.split(" (")[0] for line in chain_lines(out)], ["CHAIN #11 > #12 > #13 > #14"], out)

    def test_a80_a_chain_the_graph_holds_without_the_text_is_listed(self) -> None:
        """F-0003 A80: the bodies declare no `Blocked by`, the graph holds 11 > 12 > 13 > 14: the graph is what the chain is read from."""
        fake = github(FOUR)
        fake.bodies = {number: f"Ticket {number}." for number in fake.bodies}
        code, out = check(fake, [11, 12, 13, 14])
        self.assertEqual(code, 1, out)
        self.assertEqual(len(chain_lines(out)), 1, out)

    def test_a80_only_the_graph_makes_a_chain_a_text_dependency_the_graph_lacks_is_not_one(self) -> None:
        """F-0003 A80: 11 > ... > 14 held by the graph is listed; 21 > ... > 24 declared by the text only is not (the old `missing` lines instead)."""
        text_only = [(21, 22), (22, 23), (23, 24)]
        fake = github([*FOUR, *text_only])
        for _, blocked in text_only:
            del fake.blocked[blocked]
        code, out = check(fake, everyone([*FOUR, *text_only]))
        self.assertEqual(code, 1, out)
        self.assertEqual([line.split(" (")[0] for line in chain_lines(out)], ["CHAIN #11 > #12 > #13 > #14"], out)
        self.assertIn("the graph has no blocked_by link", out)

    def test_a80_a_design_that_cannot_be_read_is_an_error_not_a_justification(self) -> None:
        """F-0003 A80: `--design` names a file that does not exist: exit 2 and the reason, never `GRAPH ok`."""
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = main(["check", str(TRACKING), "11", "12", "13", "14", "--design", "/no/such/design.md"], gh=github(FOUR))
        self.assertEqual(code, 2)
        self.assertNotIn("GRAPH ok", out.getvalue())
        self.assertIn("design", out.getvalue())

    def test_a80_link_does_not_take_a_design(self) -> None:
        """F-0003 A80: `link` writes the graph and has nothing to justify: `--design` there is a wrong call (exit 2) and nothing is written."""
        fake = github(FOUR)
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(out), redirect_stderr(out):
            design = Path(tmp) / "design.md"
            design.write_text(NAMED, encoding="utf-8")
            code = main(["link", str(TRACKING), "11", "--design", str(design)], gh=fake)
        self.assertEqual(code, 2)
        self.assertEqual(fake.calls, [])


class AChainOfThreeIsNotListed(unittest.TestCase):
    def test_a81_a_chain_of_three_prints_no_chain_line(self) -> None:
        """F-0003 A81: 11 > 12 > 13: no `CHAIN` line, exit 0, `GRAPH ok`, as before."""
        code, out = check(github([(11, 12), (12, 13)]), [11, 12, 13], design="")
        self.assertEqual((code, out.strip()), (0, "GRAPH ok"))

    def test_a81_the_longest_path_of_a_branching_graph_may_be_three(self) -> None:
        """F-0003 A81: the shape of the design of F-0003 (several blockers of one ticket, which blocks one): the longest is 3, no line."""
        edges = [(6, 8), (2, 8), (4, 8), (7, 8), (8, 9), (1, 3), (2, 3), (6, 11), (6, 12)]
        code, out = check(github(edges), everyone(edges))
        self.assertEqual(chain_lines(out), [], out)
        self.assertEqual((code, out.strip().splitlines()[-1]), (0, "GRAPH ok"))

    def test_a81_without_the_option_the_exit_is_what_it_was(self) -> None:
        """F-0003 A81: a graph with no chain behaves as before the option existed: `check <suivi> <tickets>` alone still gives `GRAPH ok`."""
        code, out = check(github([(11, 12)]), [11, 12])
        self.assertEqual((code, out.strip()), (0, "GRAPH ok"))


if __name__ == "__main__":
    unittest.main()
