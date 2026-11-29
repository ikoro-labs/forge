"""The trace of the dispatcher: one JSON line per event, `~/.claude/hooks/state/dispatch/<YYYY-MM-DD>.jsonl`.

A line holds `date` (UTC, ISO 8601), `project`, `event`, then the fields its event may carry, from a
whitelist per event (`FIELDS`), and nothing else: never a token, a command, the output of a run or the body of
a comment. A field outside its event's list is dropped, so is a value that is neither a whole number nor a
text (`cost_usd` alone takes a finite amount, zero or above, and no text), and so is the value of a field that
has a closed set of words (`CHOICES`) when it is not one of them. An event that has no whitelist writes nothing.

`end` is the end of a run of `dispatch-command` (`dispatch.py run`): `ticket`, `attempt`, `code` (its exit
code, negative when a signal ended it) and `seconds`, then `cost_usd` and `result` when it printed a JSON result.

Writing the trace never changes a decision: `write` swallows every failure, as the journal of the
guards' refusals does. The trace lives on the host.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))

import handoff_trigger  # noqa: E402  the folder of the host's state

FIELDS: dict[str, tuple[str, ...]] = {
    "tick": ("ready", "free", "launched", "reason"),
    "claim": ("ticket", "attempt"),
    "relaunch": ("ticket", "attempt"),
    "end": ("ticket", "attempt", "code", "seconds", "cost_usd", "result"),
    "cap": ("ticket", "attempt"),
    "question": ("item", "case", "recommendation", "action"),
    "merge-grant": ("pr", "sha", "outcome"),
}
CHOICES: dict[tuple[str, str], frozenset[str]] = {
    ("tick", "reason"): frozenset({"paused", "autonomy", "sans objet", "gh"}),
    ("question", "action"): frozenset({"post-default", "remind-human"}),
    ("merge-grant", "outcome"): frozenset({"GRANTED", "WAITING", "NOT RUN"}),
    # the subtypes of the result `claude -p --output-format json` prints; one of a later version is left out of the line
    ("end", "result"): frozenset({"success", "error_max_turns", "error_during_execution", "error_max_budget_usd", "error_max_structured_output_retries"}),
}
RECOMMENDATION_MAX = 200


def trace_dir() -> Path:
    return handoff_trigger.state_dir() / "dispatch"


def _value(event: str, name: str, value: object) -> object | None:
    """What a field may carry, None when it may carry nothing."""
    if name == "cost_usd":  # an amount, the one field that may hold a decimal number
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < math.inf else None
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None
    allowed = CHOICES.get((event, name))
    if allowed is not None and value not in allowed:
        return None
    if name == "recommendation" and isinstance(value, str):
        return (value.splitlines() or [""])[0][:RECOMMENDATION_MAX]
    return value


def write(event: str, project: Path, **fields: object) -> None:
    """Add the line of `event` for `project`; nothing when the event is unknown or the file cannot be written."""
    allowed = FIELDS.get(event)
    if allowed is None:
        return
    try:
        now = datetime.now(timezone.utc)
        line: dict[str, object] = {"date": now.isoformat(timespec="seconds"), "project": str(project), "event": event}
        for name in allowed:
            value = _value(event, name, fields.get(name))
            if value is not None:
                line[name] = value
        folder = trace_dir()
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / f"{now:%Y-%m-%d}.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(line, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001 - the trace must never change the decision it follows
        return
