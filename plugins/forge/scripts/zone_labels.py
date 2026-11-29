"""The `zone:<zone>` labels of a ticket and of a pull request.

    python zone_labels.py ticket <n> --zone <zone> [--zone <zone> ...] [--root DIR] [--usine FILE] [--apply]
    python zone_labels.py pr <n> [--root DIR] [--usine FILE] [--apply]

`ticket` is what the cut of `forge:feature-design` runs once a ticket is published: the zones the ticket
touches, each one a value of the key `zones` of `docs/agents/usine.md` (one zone per line). Each zone becomes
the label `zone:<zone>` on the ticket `<n>`, created first when the repository lacks it.

`pr` is what `forge:feature-build` runs once a coder returns a pull request: it lists the files the pull
request `<n>` changes (`gh api .../pulls/<n>/files`), runs the key `zone-command` on each one, and posts the
`zone:` labels of the zones the command prints, the files' real zones, whatever the ticket's were. The key
is one line, a command with the placeholder `{path}`; it is split as a POSIX shell would split it and then run
without a shell, `{path}` replaced inside its argument by the file's path, which stays one argument whatever
it holds (a path that starts with `-` is handed over as `./-...`, so that it is never an option). The command
prints one zone per line, or nothing for a file that belongs to none; it runs from `--root` and has
`COMMAND_TIMEOUT_SECONDS` to finish.

Both keys are needed for either command. With `zones` or `zone-command` absent, no label is posted, `gh` is
not called, the exit code is 0 and a line `ZONES: sans objet (clé `<nom>` absente)` names each absent key; no key
has a default. A `zone-command` line repeated fails the command (code 2, nothing is called).

A zone outside the key `zones` given to `ticket` is refused as a whole: the line `REFUSEE: <zone> ...` is
printed, the exit code is 2, and nothing is created or posted, the valid zones of the same call included.
`pr` works file by file. A file is skipped, and left without a label, when `zone-command` prints a zone outside
`zones` for it (the file keeps none of its zones, even a valid one it printed), exits non-zero, cannot run, or
does not finish in `COMMAND_TIMEOUT_SECONDS` (a timeout is a failure of that file). Each skipped file is named by
a line `IGNOREE: <path> : <reason>`; the labels of the other files are still posted. The exit code is then
`SKIPPED_FILES` (3), whether some labels were posted or none, so that the caller can say it: 0 means every
file was read, 3 that at least one was not. A label is created only for a value of `zones`, so a zone outside the
list is never created. No script removes a `zone:` label. Nothing is written without `--apply`; the labels to post
are printed (`A POSER: #<n> zone:<zone>`), and `POSEE: ...` once posted. Every call to `gh` is an argument list,
never a shell string: a zone is one argument and cannot change the command. The exit code is 1 when `gh` fails
(nothing more is posted), 2 for a key or a call the script cannot read (a `zone-command` without `{path}`, a
line repeated, a zone refused by `ticket`). The standard library only.
"""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))

import factory_slo  # noqa: E402  its `gh` runner, its reader of paginated JSON and of an item's labels
import usine  # noqa: E402  the reader of `usine.md`

Runner = Callable[[list[str], Path], str]

ZONES_KEY = "zones"
COMMAND_KEY = "zone-command"
PLACEHOLDER = "{path}"
PREFIX = "zone:"
DESCRIPTION = "Zone du code touchée (clé zones)"
ISSUES = "repos/{owner}/{repo}/issues"
PULLS = "repos/{owner}/{repo}/pulls"
# The bound of one run of `zone-command` on one file, a limit of this script and not a value of a key.
COMMAND_TIMEOUT_SECONDS = 30
WRONG_CALL = 2
FAILED = 1
# `pr` read every file it could and left at least one without its label, named in an `IGNOREE:` line.
SKIPPED_FILES = 3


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


def keys_declared(config: dict[str, list[str]]) -> bool:
    """Whether both keys are there; else one line per absent key, « sans objet », and no label is posted.

    A `zone-command` line repeated where one is expected fails the command: `ZoneError`. No key has a default.
    """
    commands = config.get(COMMAND_KEY, [])
    if len(commands) > 1:
        raise ZoneError(f"`{COMMAND_KEY}` : une seule ligne attendue, {len(commands)} lignes déclarées")
    absent = [
        name
        for name, present in ((ZONES_KEY, bool(zones_of(config))), (COMMAND_KEY, any(commands)))
        if not present
    ]
    for name in absent:
        print(f"ZONES: sans objet (clé `{name}` absente)")
    return not absent


def label_of(zone: str) -> str:
    return f"{PREFIX}{zone}"


def post_labels(zones: list[str], number: int, apply: bool, run: Runner, root: Path) -> None:
    """Print the labels to post on `number`, and with `apply` create the missing ones and post them."""
    labels = [label_of(zone) for zone in dict.fromkeys(zones)]
    if not apply:
        for label in labels:
            print(f"A POSER: #{number} {label}")
        return
    if not labels:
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


def command_argv(template: str, path: str) -> list[str]:
    """The argument list of `zone-command` for `path`: the template split, `{path}` replaced in each argument.

    No shell reads the result. The replacement happens once, in the arguments of the template, so a path that
    holds `{path}` is not expanded again; a path that starts with `-` becomes `./-...`.
    """
    try:
        tokens = shlex.split(template)
    except ValueError as error:
        raise ZoneError(f"`{COMMAND_KEY}` : la ligne ne se découpe pas ({error})") from error
    if not any(PLACEHOLDER in token for token in tokens):
        raise ZoneError(f"`{COMMAND_KEY}` : `{PLACEHOLDER}` manque dans la commande `{template}`")
    given = f"./{path}" if path.startswith("-") else path
    return [token.replace(PLACEHOLDER, given) for token in tokens]


def zones_printed(argv: list[str], path: str, root: Path) -> list[str]:
    """The zones `zone-command` prints for `path`, one per line; RuntimeError when it fails or is too slow."""
    try:
        done = subprocess.run(  # no shell: an argument list built by `command_argv`
            argv, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=COMMAND_TIMEOUT_SECONDS, check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"`{COMMAND_KEY}` n'a pas fini en {COMMAND_TIMEOUT_SECONDS} s sur {path}") from error
    except (OSError, ValueError) as error:
        raise RuntimeError(f"`{COMMAND_KEY}` n'a pas pu tourner sur {path} : {error}") from error
    if done.returncode != 0:
        raise RuntimeError(
            f"`{COMMAND_KEY}` a échoué sur {path} (code {done.returncode}) : {done.stderr.strip()[:300]}"
        )
    return [line.strip() for line in done.stdout.splitlines() if line.strip()]


def run_ticket(args: argparse.Namespace, run: Runner) -> int:
    root = Path(args.root)
    config = load_config(args.usine, root)
    if not keys_declared(config):
        return 0
    allowed = zones_of(config)
    refused = [zone for zone in dict.fromkeys(args.zone) if zone not in allowed]
    for zone in refused:
        print(f"REFUSEE: {zone} : hors de la clé `{ZONES_KEY}`, l'étiquette n'est pas créée")
    if refused:
        return WRONG_CALL
    post_labels(args.zone, args.number, args.apply, run, root)
    return 0


def run_pr(args: argparse.Namespace, run: Runner) -> int:
    root = Path(args.root)
    config = load_config(args.usine, root)
    if not keys_declared(config):
        return 0
    allowed = zones_of(config)
    template = config[COMMAND_KEY][0]
    command_argv(template, "")  # the template is checked before any file is read
    listed = factory_slo.parse_stream(run(["gh", "api", "--paginate", f"{PULLS}/{args.number}/files"], root))
    paths = list(dict.fromkeys(str(item["filename"]) for item in listed if isinstance(item, dict) and "filename" in item))
    found: list[str] = []
    skipped = 0
    for path in paths:
        try:
            printed = zones_printed(command_argv(template, path), path, root)
        except RuntimeError as error:
            print(f"IGNOREE: {path} : {error}")
            skipped += 1
            continue
        refused = [zone for zone in dict.fromkeys(printed) if zone not in allowed]
        if refused:
            print(
                f"IGNOREE: {path} : `{COMMAND_KEY}` a imprimé {', '.join(refused)}, "
                f"hors de la clé `{ZONES_KEY}`, l'étiquette n'est pas créée"
            )
            skipped += 1
            continue
        found.extend(printed)
    zones = list(dict.fromkeys(found))
    if zones:
        item = factory_slo.parse_stream(run(["gh", "api", f"{ISSUES}/{args.number}"], root))
        held = factory_slo.label_names(item[0]) if item and isinstance(item[0], dict) else set()
        post_labels([zone for zone in zones if label_of(zone) not in held], args.number, args.apply, run, root)
    elif not skipped:
        print(f"AUCUNE: #{args.number} : aucun fichier changé ne tombe dans une zone")
    return SKIPPED_FILES if skipped else 0


def main(argv: list[str] | None = None, run: Runner | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    ticket = commands.add_parser("ticket", help="the zone labels of a published ticket")
    ticket.add_argument("number", type=int)
    ticket.add_argument("--zone", action="append", required=True, help="a zone the ticket touches")
    pull = commands.add_parser("pr", help="the zone labels of the files a pull request changes")
    pull.add_argument("number", type=int)
    for sub in (ticket, pull):
        sub.add_argument("--root", default=".", help="the project (default: the current directory)")
        sub.add_argument("--usine", help="the usine.md to read, as it is")
        sub.add_argument("--apply", action="store_true", help="create the missing labels and post them")
    args = parser.parse_args(argv)
    runner = run or factory_slo.run_command
    try:
        return (run_ticket if args.command == "ticket" else run_pr)(args, runner)
    except ZoneError as error:
        print(f"zone_labels: {error}", file=sys.stderr)
        return WRONG_CALL
    except (RuntimeError, ValueError) as error:  # `gh` failed, or printed what is not JSON
        print(f"zone_labels: {error}", file=sys.stderr)
        return FAILED


if __name__ == "__main__":
    sys.exit(main())
