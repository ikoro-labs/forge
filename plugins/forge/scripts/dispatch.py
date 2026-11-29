"""The dispatcher's tick, read side (F-0003 A40 to A46, part 8a of the dispatcher).

    python dispatch.py tick <project>

`tick` reads, without any model: the keys of the dispatcher as `origin/main` holds them (never the working
tree, which an agent can edit: a key that bounds what the factory launches counts once the human merged
it), `.claude/PAUSED`, the ready tickets of GitHub and the places the local locks leave free. It says what a
launch would take and writes one trace line (`dispatch_trace.py`). It launches nothing, claims nothing and
writes nothing to GitHub: its `gh` calls are reads.

The keys. `dispatch-tick` (a delay, in the units of `question-default-delay`; the host's timer reads its
value, the tick reads that it is there), `dispatch-command` and `agent-slots` (an integer above zero). A key
absent is "sans objet (clé `<nom>` absente)" and the tick exits 0: the project keeps its long session. A key
repeated, empty or unreadable exits 2 and names it, without quoting a command. `agent-autonomy` is read on
`origin/main` too: absent, repeated or other than `on`, no agent is launched and the line says why.

Exit codes. 0: the tick is done, or has nothing to do (a key absent, autonomy closed, the factory paused).
1: a `gh` call failed. 2: a key cannot be read, or the guard file git cannot read on `origin/main`.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))

import agent_lock  # noqa: E402  the places the local locks hold
import dispatch_trace  # noqa: E402  the trace line of an event
import factory_slo  # noqa: E402  its `gh` runner
import guard_pause  # noqa: E402  the path of the pause switch
import handoff_header  # noqa: E402  the main checkout the locks are keyed by
import question_delay  # noqa: E402  its reader of a delay, and of the list of issues
import sla  # noqa: E402  the order of the queue
import usine  # noqa: E402  the reader of the keys

Runner = Callable[[list[str], Path], str]

TICK_KEY = "dispatch-tick"
COMMAND_KEY = "dispatch-command"
SLOTS_KEY = "agent-slots"
AUTONOMY_KEY = "agent-autonomy"
READY = "ready-for-agent"
CLAIMED = "agent-claimed"
ISSUES = "repos/{owner}/{repo}/issues"
KEYS = (TICK_KEY, COMMAND_KEY, SLOTS_KEY)
DONE = 0
GH_FAILED = 1
UNREADABLE = 2


class Keys(NamedTuple):
    """What the three keys of the dispatcher hold: the places, the keys absent, the faults of those present."""

    slots: int | None
    absent: list[str]
    faults: list[str]


def read_keys(config: dict[str, list[str]]) -> Keys:
    """The places `agent-slots` gives, the keys that are absent and the lines that cannot be read.

    A fault never quotes `dispatch-command`: a complete command does not enter an output (T10).
    """
    slots: int | None = None
    absent: list[str] = []
    faults: list[str] = []
    for key in KEYS:
        values = config.get(key, [])
        if not values:
            absent.append(key)
        elif len(values) > 1:
            faults.append(f"clé `{key}` : une seule ligne attendue, {len(values)} lignes déclarées")
        elif key == SLOTS_KEY:
            value = values[0].strip()
            if re.fullmatch(r"[0-9]+", value) and int(value) > 0:
                slots = int(value)
            else:
                faults.append(f"clé `{key}` : `{value}` n'est pas un entier supérieur à 0")
        elif key == TICK_KEY:
            value = values[0].strip()
            if question_delay.parse_delay(value) is None:
                faults.append(f"clé `{key}` : délai illisible `{value}` (attendu un nombre au-dessus de 0 suivi de `min`, `h` ou `j`)")
        elif not values[0].strip():
            faults.append(f"clé `{key}` : valeur vide")
    return Keys(slots, absent, faults)


def autonomy_closed(config: dict[str, list[str]]) -> str | None:
    """Why `agent-autonomy` does not open the launch, None when it is the one line `on`."""
    values = config.get(AUTONOMY_KEY, [])
    if not values:
        return f"clé `{AUTONOMY_KEY}` absente sur origin/main"
    if values != ["on"]:
        lines = " ; ".join(f"`{value}`" for value in values)
        return f"clé `{AUTONOMY_KEY}` : {lines}, la seule valeur qui l'ouvre est `on`"
    return None


def ready(item: dict) -> sla.Ticket | None:
    """The ticket an issue of the list is when it is ready (C06), None when it is not or cannot be read.

    Ready: open, `ready-for-agent`, no assignee, no `agent-claimed`, no open blocker in the graph (the
    `blocked_by` of its dependencies summary), and not a pull request. A ticket whose summary or creation
    date is missing is not read, so never ready: a launch never rests on a graph that was not seen.
    """
    number = item.get("number")
    labels = set(question_delay.label_names(item))
    summary = item.get("issue_dependencies_summary")
    blockers = summary.get("blocked_by") if isinstance(summary, dict) else None
    opened = question_delay.instant(item.get("created_at"))
    if not isinstance(number, int) or opened is None or isinstance(blockers, bool) or blockers != 0:
        return None
    if question_delay.kind_of(item) != "issue" or item.get("assignees") or item.get("assignee"):
        return None
    if READY not in labels or CLAIMED in labels or str(item.get("state", "open")).lower() != "open":
        return None
    return sla.Ticket(number, labels, opened)


def pause_reason(project: Path) -> str | None:
    """The text of `.claude/PAUSED` (the reason the file gives), None when the project is not paused.

    A switch that exists and cannot be read pauses all the same, the prudent side the pause guard keeps.
    """
    switch = project.joinpath(*guard_pause.SWITCH)
    try:
        text = switch.read_text(encoding="utf-8", errors="replace").strip()
    except FileNotFoundError:
        return None
    except OSError:
        return "le fichier existe mais est illisible"
    return text or "aucune raison écrite"


def finish(project: Path, reason: str) -> int:
    """The trace line of a tick that stops before any selection, and its code."""
    dispatch_trace.write("tick", project, launched=0, reason=reason)
    return DONE


def tick(project: Path, run: Runner) -> int:
    """One tick on `project`, the code it exits with."""
    try:
        config = usine.read_config_at(project, usine.MAIN_REF)
    except usine.ConfigUnreadable as error:
        print(f"TICK: clé illisible : {error}", file=sys.stderr)
        return UNREADABLE
    keys = read_keys(config)
    if keys.faults:
        for fault in keys.faults:
            print(f"TICK: clé illisible : {fault}", file=sys.stderr)
        return UNREADABLE
    if keys.absent:
        for name in keys.absent:
            print(f"TICK: sans objet (clé `{name}` absente)")
        return finish(project, "sans objet")
    closed = autonomy_closed(config)
    if closed is not None:
        print(f"TICK: aucun agent lancé : {closed}")
        return finish(project, "autonomy")
    paused = pause_reason(project)
    if paused is not None:
        print(f"TICK: aucun agent lancé : l'usine est en pause (.claude/PAUSED : {paused})")
        return finish(project, "paused")
    try:
        rules = factory_slo.load_sla(project)
        speed = factory_slo.load_speed_label(project)
    except factory_slo.SloError as error:
        print(f"TICK: clé illisible : {error}", file=sys.stderr)
        return UNREADABLE
    try:
        items = question_delay.gh_list(run, project, f"{ISSUES}?state=open&labels={READY}&per_page=100")
    except (RuntimeError, ValueError) as error:  # ValueError: an answer that is not JSON is a `gh` that failed
        print(f"TICK: gh en échec : {error}", file=sys.stderr)
        dispatch_trace.write("tick", project, launched=0, reason="gh")
        return GH_FAILED
    candidates = sorted((found for found in map(ready, items) if found is not None), key=lambda found: found.number)
    ordered = sla.order(candidates, rules or {}, speed)
    slots = keys.slots or 0  # a tick that reached here has read `agent-slots`
    held = agent_lock.occupied(Path(handoff_header.main_checkout_path(project)))
    free = max(slots - held, 0)
    chosen = ordered[:free]
    print(f"TICK: tickets prêts : {len(ordered)}, places libres : {free}, agents lancés : 0")
    if chosen:
        listed = ", ".join(f"#{found.number}" for found in chosen)
        print(f"SELECTION: {listed} (retenus seulement : ce tick ne revendique ni ne lance aucun agent)")
    else:
        print("SELECTION: aucune")
    dispatch_trace.write("tick", project, ready=len(ordered), free=free, launched=0)
    return DONE


def main(argv: list[str] | None = None, run: Runner | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("tick", help="select what a launch would take, and write the trace line").add_argument("projet", type=Path)
    args = parser.parse_args(argv)
    return tick(args.projet, run or factory_slo.run_command)


if __name__ == "__main__":
    sys.exit(main())
