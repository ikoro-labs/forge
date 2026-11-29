"""Hold the tickets of a feature in the GitHub graph, not only in their text.

    python ticket_graph.py link <suivi> <ticket>...
    python ticket_graph.py check <suivi> <ticket>... [--design <fichier>]

`link` runs at publication: each ticket becomes a sub-issue of the tracking issue `<suivi>`, and
each dependency its text declares (a line that starts with `Blocked by`, then `#n`, `#n, #m` or
`#n and #m`) becomes a `blocked_by` link of the graph. A link the graph already holds is not added
twice. `check` runs after it and lists each ticket that is not a sub-issue of the tracking issue,
each declared dependency the graph lacks, and each ticket whose body mentions a dependency
(`Blocked by`, `Depends on`, `Dépend de`, `Bloqué par` and `#n`) outside such a line, because the
script does not read it: `GRAPH ok` and exit 0 when nothing is listed, `GRAPH missing` and exit 1
otherwise (the list is not empty: a missing link, an unread mention, a cycle, an unjustified chain). A
dependency is thus either a line the script reads, or a line `check` names. A call to `gh` that fails exits 2
with its error: an unread graph is never an `ok`. `feature-build` and `report_mail.py` read the graph
(`issue_dependencies_summary`), not the text, so a dependency written only in a ticket's body blocks nothing
for them. The calls run in the repository of the working directory (`gh api` fills `{owner}/{repo}`). The
standard library only.

`check` also measures the chains (C09): the longest paths of the `blocked_by` graph between the tickets given,
in tickets, the blocker first. A chain is a maximal path (it starts at a ticket that none of the tickets given
blocks and ends at one that blocks none of them); a path of more than `CHAIN_MAX` (3, written here, no key)
tickets is listed by a line `CHAIN #a > #b > #c > #d (<n> tickets, <state>)`, one per chain, the sub-chains
inside a longer one not repeated. A blocker that is not one of the tickets given is not in a chain, and a closed
ticket counts like any other: `check` reads no state, the caller decides which tickets it gives. The graph is
what is read, not the text. A chain is justified by a line of the design,
`Chaîne justifiée : #a > #b > #c > #d | <raison>` (a list item, bold and `\\|` are read), that names exactly the
same tickets in the same order with a reason that is not empty; a line that names another chain does not count,
and each chain listed needs its own line. The design is the file the option `--design` names: without it nothing
can justify a chain, and no design is looked for. Each unjustified chain makes the exit 1, a justified one only
prints its line. A cycle makes the chains unmeasurable: each cycle found is a line `CYCLE #a > #b > #a`, the exit
is 1 and no `CHAIN` line is printed until the cycle is cut. A design that cannot be read exits 2, as a graph `gh`
cannot read does.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple

Gh = Callable[[list[str]], str]

ISSUES = "repos/{owner}/{repo}/issues"
BLOCKED_BY = "dependencies/blocked_by"
SUB_ISSUES = "sub_issues"
DEPENDENCY_LINE = re.compile(
    r"(?im)^[ \t]*(?:[-*][ \t]+)?(?:\*\*)?Blocked by(?:\*\*)?[ \t]*:?[ \t]*"
    r"(#\d+(?:[ \t]*(?:,|and)[ \t]*#\d+)*)"
)
# The longest chain that needs no justification, in tickets: a value of forge, not of a key (C09).
CHAIN_MAX = 3
# G9: `Chaîne justifiée : #a > #b > #c > #d | <raison>`, alone on its line, in a list item or in bold.
JUSTIFIED = re.compile(
    r"(?im)^[ \t]*(?:[-*][ \t]+)?(?:\*\*)?Chaîne justifiée(?:\*\*)?[ \t]*:[ \t]*"
    r"(?P<chain>#\d+(?:[ \t]*>[ \t]*#\d+)+)[ \t]*(?:\\?\|(?P<reason>.*))?$"
)
MENTION = re.compile(
    r"(?i)\b(?:blocked[ \t]+by|depends?[ \t]+on|dépend(?:ent)?[ \t]+de|bloqué[e]?[ \t]+par)"
    r"(?:\*\*)?[ \t]*:?[ \t]*#\d+"
)
USAGE = "usage: ticket_graph.py link <suivi> <ticket>... | check <suivi> <ticket>... [--design <fichier>]"


class GraphError(RuntimeError):
    """A `gh` call that failed, so that the graph is not known."""


def declared(body: str) -> list[int]:
    """The tickets a body declares itself blocked by, in order, without repeats."""
    numbers: list[int] = []
    for line in DEPENDENCY_LINE.findall(body):
        for number in re.findall(r"#(\d+)", line):
            if int(number) not in numbers:
                numbers.append(int(number))
    return numbers


def unread(body: str) -> list[str]:
    """The mentions of a dependency that no line `Blocked by #n` carries, so that nothing reads them."""
    read = [found.span() for found in DEPENDENCY_LINE.finditer(body)]
    return [
        found.group(0)
        for found in MENTION.finditer(body)
        if not any(start <= found.start() < end for start, end in read)
    ]


def _run_gh(argv: list[str]) -> str:
    try:
        done = subprocess.run(["gh", *argv], capture_output=True, encoding="utf-8", check=False)
    except OSError as error:
        raise GraphError(f"gh cannot run: {error}") from error
    if done.returncode != 0:
        raise GraphError(f"`gh {' '.join(argv)}` failed: {done.stderr.strip()}")
    return done.stdout


def _numbers(gh: Gh, issue: int, edge: str) -> set[int]:
    out = gh(["api", f"{ISSUES}/{issue}/{edge}", "--paginate", "--jq", ".[].number"])
    return {int(line) for line in out.split() if line.isdigit()}


def _body(gh: Gh, issue: int) -> str:
    return gh(["api", f"{ISSUES}/{issue}", "--jq", ".body"])


def _id(gh: Gh, issue: int) -> str:
    return gh(["api", f"{ISSUES}/{issue}", "--jq", ".id"]).strip()


def link(gh: Gh, tracking: int, tickets: Sequence[int]) -> list[str]:
    """Add what the graph lacks; the lines say each link added."""
    done: list[str] = []
    attached = _numbers(gh, tracking, SUB_ISSUES)
    for ticket in tickets:
        if ticket not in attached:
            gh(["api", "-X", "POST", f"{ISSUES}/{tracking}/{SUB_ISSUES}", "-F", f"sub_issue_id={_id(gh, ticket)}"])
            done.append(f"#{ticket} sub-issue of #{tracking}")
        held = _numbers(gh, ticket, BLOCKED_BY)
        for blocker in declared(_body(gh, ticket)):
            if blocker not in held:
                gh(["api", "-X", "POST", f"{ISSUES}/{ticket}/{BLOCKED_BY}", "-F", f"issue_id={_id(gh, blocker)}"])
                done.append(f"#{ticket} blocked by #{blocker}")
    return done


class Checked(NamedTuple):
    """The lines `check` prints before its last line, and whether the list holds nothing to fix."""

    lines: list[str]
    clean: bool


def justifications(design: str) -> dict[tuple[int, ...], bool]:
    """The chains the design names with a line G9, each with whether one of its lines carries a reason."""
    named: dict[tuple[int, ...], bool] = {}
    for found in JUSTIFIED.finditer(design.replace("\r\n", "\n")):
        chain = tuple(int(number) for number in re.findall(r"#(\d+)", found.group("chain")))
        named[chain] = named.get(chain, False) or bool((found.group("reason") or "").strip())
    return named


def cycles(blocks: dict[int, list[int]]) -> list[list[int]]:
    """Each cycle met walking the graph from its lowest ticket, once, written from its lowest ticket and closed."""
    state: dict[int, int] = {}  # 1: on the path being walked, 2: done
    rings: dict[tuple[int, ...], list[int]] = {}
    for first in sorted(blocks):
        if first in state:
            continue
        state[first] = 1
        path = [first]
        walk = [iter(blocks.get(first, []))]
        while walk:
            following = next(walk[-1], None)
            if following is None:
                state[path.pop()] = 2
                walk.pop()
            elif state.get(following) == 1:
                ring = path[path.index(following):]
                low = ring.index(min(ring))
                ring = ring[low:] + ring[:low]
                rings.setdefault(tuple(ring), [*ring, ring[0]])
            elif following not in state:
                state[following] = 1
                path.append(following)
                walk.append(iter(blocks.get(following, [])))
    return [rings[key] for key in sorted(rings)]


def long_chains(blocks: dict[int, list[int]], tickets: set[int]) -> list[tuple[int, ...]]:
    """The maximal paths of an acyclic graph that hold more than `CHAIN_MAX` tickets, blocker first."""
    blocked = {ticket for following in blocks.values() for ticket in following}
    found: list[tuple[int, ...]] = []
    pending: list[tuple[int, ...]] = [(ticket,) for ticket in sorted(tickets - blocked, reverse=True)]
    while pending:
        path = pending.pop()
        after = blocks.get(path[-1], [])
        if not after and len(path) > CHAIN_MAX:
            found.append(path)
        pending.extend((*path, ticket) for ticket in sorted(after, reverse=True))
    return sorted(found)


def render(chain: Sequence[int]) -> str:
    return " > ".join(f"#{number}" for number in chain)


def check(gh: Gh, tracking: int, tickets: Sequence[int], design: str | None = None) -> Checked:
    """What the graph lacks, the cycles and the chains, one line each; `clean` when nothing is to fix.

    `design` is the text of the design that justifies the chains, or None when none is given.
    """
    missing: list[str] = []
    held_by: dict[int, set[int]] = {}
    attached = _numbers(gh, tracking, SUB_ISSUES)
    for ticket in tickets:
        if ticket not in attached:
            missing.append(f"#{ticket} is not a sub-issue of #{tracking}")
        held = _numbers(gh, ticket, BLOCKED_BY)
        held_by[ticket] = held
        missing.extend(
            f"#{ticket} declares `Blocked by #{blocker}` and the graph has no blocked_by link"
            for blocker in declared(_body(gh, ticket))
            if blocker not in held
        )
        missing.extend(
            f"#{ticket} mentions a dependency the script does not read (`{mention}`): "
            "write it as a line `Blocked by #n`"
            for mention in unread(_body(gh, ticket))
        )
    members = set(tickets)
    blocks: dict[int, list[int]] = {}
    for ticket in sorted(members):
        for blocker in sorted(held_by[ticket] & members):
            blocks.setdefault(blocker, []).append(ticket)
    rings = cycles(blocks)
    lines = [*missing, *(f"CYCLE {render(ring)}" for ring in rings)]
    if rings:
        return Checked(lines, False)
    clean = not missing
    named = justifications(design) if design is not None else {}
    for chain in long_chains(blocks, members):
        if named.get(chain):
            state = "justified"
        elif design is None:
            state = "no --design given, so nothing justifies it"
        elif chain in named:
            state = "the line `Chaîne justifiée` that names it has an empty reason"
        else:
            state = "no line `Chaîne justifiée` of the design names it"
        lines.append(f"CHAIN {render(chain)} ({len(chain)} tickets, {state})")
        clean = clean and state == "justified"
    return Checked(lines, clean)


def parse(args: list[str]) -> tuple[str, int, list[int], str | None] | None:
    """The command, the tracking issue, the tickets and the design file; None for a call that is wrong."""
    design: str | None = None
    rest: list[str] = []
    position = 0
    while position < len(args):
        if args[position] == "--design":
            if design is not None or position + 1 >= len(args):
                return None
            design = args[position + 1]
            position += 2
        else:
            rest.append(args[position])
            position += 1
    if len(rest) < 3 or rest[0] not in ("link", "check") or not all(a.isdigit() for a in rest[1:]):
        return None
    if design is not None and rest[0] != "check":
        return None
    return rest[0], int(rest[1]), [int(a) for a in rest[2:]], design


def main(argv: Sequence[str] | None = None, gh: Gh = _run_gh) -> int:
    parsed = parse(list(sys.argv[1:] if argv is None else argv))
    if parsed is None:
        print(USAGE, file=sys.stderr)
        return 2
    command, tracking, tickets, design_file = parsed
    design: str | None = None
    if design_file is not None:
        try:
            design = Path(design_file).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            print(f"cannot read the design {design_file}: {error}", file=sys.stderr)
            return 2
    try:
        if command == "link":
            for line in link(gh, tracking, tickets):
                print(line)
            return 0
        checked = check(gh, tracking, tickets, design)
    except GraphError as error:
        print(error, file=sys.stderr)
        return 2
    for line in checked.lines:
        print(line)
    print("GRAPH ok" if checked.clean else "GRAPH missing")
    return 0 if checked.clean else 1


if __name__ == "__main__":
    sys.exit(main())
