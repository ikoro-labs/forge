"""The `zone:<zone>` labels of a ticket and of a pull request.

    python zone_labels.py ticket <n> --zone <zone> [--zone <zone> ...] [--root DIR] [--usine FILE] [--apply]

`ticket` is what the cut of `forge:feature-design` runs once a ticket is published: the zones the ticket
touches, each one a value of the key `zones` of `docs/agents/usine.md` (one zone per line). Each zone becomes
the label `zone:<zone>` on the ticket `<n>`, created first when the repository lacks it.

A zone outside the key is refused: the line `REFUSEE: <zone> ...` is printed, the exit code is 2, and nothing
is created or posted, the valid zones of the same call included. A label is created only for a value of `zones`.
No script removes a `zone:` label. Nothing is written without `--apply`; the labels to post are printed
(`A POSER: #<n> zone:<zone>`), and `POSEE: ...` once posted. Every call to `gh` is an argument list, never a
shell string: a zone is one argument and cannot change the command. The exit code is 1 when `gh` fails. The
standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))

import factory_slo  # noqa: E402  its `gh` runner
import usine  # noqa: E402  the reader of `usine.md`

Runner = Callable[[list[str], Path], str]

ZONES_KEY = "zones"
PREFIX = "zone:"
DESCRIPTION = "Zone du code touchée (clé zones)"
ISSUES = "repos/{owner}/{repo}/issues"
WRONG_CALL = 2
GH_FAILED = 1


class ZoneError(ValueError):
    """A key the script cannot read: the command fails and guesses nothing."""


def load_config(usine_file: str | None, root: Path) -> dict[str, list[str]]:
    try:
        return usine.read_config(usine_file, root)
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError) as error:
        raise ZoneError(str(error)) from error


def zones_of(config: dict[str, list[str]]) -> list[str]:
    return [zone for zone in config.get(ZONES_KEY, []) if zone]


def label_of(zone: str) -> str:
    return f"{PREFIX}{zone}"


def post_labels(zones: list[str], number: int, apply: bool, run: Runner, root: Path) -> None:
    """Print the labels to post on `number`, and with `apply` create the missing ones and post them."""
    labels = [label_of(zone) for zone in dict.fromkeys(zones)]
    if not apply:
        for label in labels:
            print(f"A POSER: #{number} {label}")
        return
    listed = json.loads(run(["gh", "label", "list", "--limit", "1000", "--json", "name"], root) or "[]")
    existing = {str(item.get("name")) for item in listed if isinstance(item, dict)}
    for label in labels:
        if label not in existing:
            run(["gh", "label", "create", label, "--description", DESCRIPTION], root)
    argv = ["gh", "api", f"{ISSUES}/{number}/labels"]
    for label in labels:
        argv += ["-f", f"labels[]={label}"]
    run(argv, root)
    for label in labels:
        print(f"POSEE: #{number} {label}")


def run_ticket(args: argparse.Namespace, run: Runner) -> int:
    root = Path(args.root)
    allowed = zones_of(load_config(args.usine, root))
    refused = [zone for zone in dict.fromkeys(args.zone) if zone not in allowed]
    for zone in refused:
        print(f"REFUSEE: {zone} : hors de la clé `{ZONES_KEY}`, l'étiquette n'est pas créée")
    if refused:
        return WRONG_CALL
    post_labels(args.zone, args.number, args.apply, run, root)
    return 0


def main(argv: list[str] | None = None, run: Runner | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    ticket = commands.add_parser("ticket", help="the zone labels of a published ticket")
    ticket.add_argument("number", type=int)
    ticket.add_argument("--zone", action="append", required=True, help="a zone the ticket touches")
    for sub in (ticket,):
        sub.add_argument("--root", default=".", help="the project (default: the current directory)")
        sub.add_argument("--usine", help="the usine.md to read, as it is")
        sub.add_argument("--apply", action="store_true", help="create the missing labels and post them")
    args = parser.parse_args(argv)
    runner = run or factory_slo.run_command
    try:
        return run_ticket(args, runner)
    except ZoneError as error:
        print(f"zone_labels: {error}", file=sys.stderr)
        return WRONG_CALL
    except RuntimeError as error:
        print(f"zone_labels: {error}", file=sys.stderr)
        return GH_FAILED


if __name__ == "__main__":
    sys.exit(main())
