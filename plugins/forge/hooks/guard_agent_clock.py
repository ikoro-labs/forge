"""PreToolUse and SubagentStart hook: the clock of a subagent, alerted then stopped.

The key `agent-clock` of `docs/agents/usine-gardes.md`, one line `<alert> | <stop>` in minutes, is
read as `origin/main` holds it. A subagent (an event that names its `agent_id`; the main session has
none) has its own clock, started again at each `SubagentStart` and else at its first tool call. At
`<alert>` minutes its next call passes with the alert as additional context, once; from `<stop>`
minutes every call is refused, commit and push included, and nothing touches its worktree. The two
tools that return a report are never held (`RETURN_TOOLS`, left out of the matcher too).

The state lives in `$CLAUDE_PLUGIN_DATA/agent-clock/`, one start per agent. Without the key the step
does not apply. A key line, a state or an event that cannot be read refuses the call.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path

from refusal_journal import record
from usine import (
    CONFIG_PATH,
    GUARD_PATH,
    MAIN_REF,
    ConfigUnreadable,
    load_at,
    parse,
    project_root,
    split_value,
)
from utf8_stdio import use_utf8

KEY = "agent-clock"
GUARD = "guard_agent_clock"
RETURN_TOOLS = frozenset({"SubagentHandback", "SendMessage"})  # how a stopped agent still hands its report back
ALERT = (
    "forge (guard_agent_clock): {alert} minutes elapsed. At {stop}, tools are refused, commit and push"
    " included. If coding, commit and push green work now. Finish or return, stating what remains."
)
STOP = (
    "{stop} minutes elapsed (key `agent-clock`). Tools are refused from now on, commit and push included, and"
    " your worktree stays as it is. Return now, saying what is pushed and what remains. A coder returns"
    " `RESULT: FAILED` with `TICKET:`, `COMMAND: agent-clock`, `OUTPUT:` and `STATE:`. A judge returns no verdict:"
    " its report opens with `agent-clock: stopped, no verdict`. If the format check refuses it, send it again unchanged"
)

# The refusals journal: the name of each rule, found by a fixed phrase of the reason.
RULES = (
    ("minutes elapsed", "agent-clock-stop"),
    ("is not `<alert> | <stop>`", "unreadable-key-line"),
    ("cannot be told", "unreadable-key"),
    ("could not keep the clock", "unreadable-state"),
    ("could not read the event", "unreadable-event"),
)


class Refused(Exception):
    """Why the call is refused."""


def _may_name_the_key(file: Path) -> bool:
    """Whether `file` of the working tree names the key; True when it is there and cannot be read."""
    try:
        return KEY in parse(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except (OSError, UnicodeDecodeError):
        return True


def limits(root: Path) -> tuple[int, int] | None:
    """The minutes of the alert and of the stop as `origin/main` holds the key, None without the key.

    When git cannot read the ref, the key cannot be told: the call is refused if a file on disk may
    name it, and the step does not apply to a project that never named it.
    """
    try:
        lines = load_at(root, MAIN_REF).config.get(KEY, [])
    except ConfigUnreadable as error:
        if not any(_may_name_the_key(root / name) for name in (GUARD_PATH, CONFIG_PATH)):
            return None
        raise Refused(f"{error}, so the key `{KEY}` cannot be told") from error
    if not lines:
        return None
    pieces = split_value(lines[0], 2) if len(lines) == 1 else None
    if pieces and all(piece.isascii() and piece.isdigit() for piece in pieces):
        alert, stop = int(pieces[0]), int(pieces[1])
        if 0 < alert < stop:
            return alert, stop
    raise Refused(
        f"the key `{KEY}` reads `{'` and `'.join(lines)}`, which is not `<alert> | <stop>`: one line, two whole"
        " numbers of minutes, the first above 0 and below the second"
    )


def _write(path: Path, now: float) -> None:
    """Replace the start in one step: a call that runs beside this one never reads half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="ascii", dir=path.parent, delete=False) as handle:
        handle.write(repr(now))
    os.replace(handle.name, path)


def _first(marker: Path) -> bool:
    """Create `marker`: True for the one call that does, so the alert is given once."""
    try:
        marker.open("x").close()
    except FileExistsError:
        return False
    return True


def check(event: object, now: float) -> str | None:
    """The alert to give the agent whose call this is, None when there is none; `Refused` refuses the call."""
    if not isinstance(event, Mapping):
        raise Refused("the hook could not read the event it was given")
    agent = event.get("agent_id")
    if agent is None or event.get("tool_name") in RETURN_TOOLS:  # no `agent_id`: the main session has no clock
        return None
    bounds = limits(project_root(dict(event)))
    if bounds is None:
        return None
    alert, stop = bounds
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    if not data:
        raise Refused("the hook could not keep the clock of this agent: CLAUDE_PLUGIN_DATA is not set")
    # A digest names the file: whatever the id holds, it stays inside the folder.
    path = Path(data) / KEY / hashlib.sha256(str(agent).encode("utf-8", "surrogatepass")).hexdigest()
    marker = path.with_suffix(".alerted")
    try:
        if event.get("hook_event_name") == "SubagentStart" or not path.exists():
            marker.unlink(missing_ok=True)  # a clock that starts arms the alert again
            _write(path, now)
        started = float(path.read_text(encoding="ascii"))
        if not math.isfinite(started):  # `nan` or `inf` would never expire
            raise ValueError(f"the start reads {started}")
        minutes = (now - started) / 60
        if minutes >= stop:
            raise Refused(STOP.format(stop=stop))
        due = minutes >= alert and _first(marker)
    except (OSError, ValueError) as error:
        raise Refused(f"the hook could not keep the clock of this agent: {error}") from error
    return ALERT.format(alert=alert, stop=stop) if due else None


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = None
    try:
        alert = check(event, time.time())
    except Refused as error:
        reason = f"Blocked by the forge plugin ({GUARD}): {error}"
        record(GUARD, reason, RULES, event if isinstance(event, dict) else None, lambda: "subagent tool call")
        sys.stderr.write(reason + ".\n")
        return 2
    if alert:
        json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": alert}}, sys.stdout)
    return 0


if __name__ == "__main__":
    use_utf8()
    raise SystemExit(main())
