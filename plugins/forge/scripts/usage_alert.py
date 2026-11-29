"""The weekly usage of the account against the key `weekly-usage-alert` (ikoro-labs/forge#424, F-0003 A8).

    python usage_alert.py <project> <tracking issue>

It reads the line `Current week (all models): <n>% used` that `claude -p /usage` prints (no model call), within 20 s.
At the threshold or above, the tracking issue gains `needs-your-attention` and one comment per week window, which a
hidden marker names. Only a marker of the repository's people or of `agent-login` counts: anyone may comment on a
public issue. Nothing is blocked or stopped.

Exit codes. 0: below the threshold, or the key is absent. 1: the threshold is reached, even when `gh` refused the
alert. 2: the call or the key cannot be read. 3: the usage was not read.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))

import agent_identity  # noqa: E402  the key of the agents' account
import factory_slo  # noqa: E402  its `gh` runner
import question_delay  # noqa: E402  the list of comments, and their dates
import usine  # noqa: E402  the reader of the keys

Runner = Callable[[list[str], Path], str]
Reader = Callable[[], str]

KEY = "weekly-usage-alert"
ATTENTION = "needs-your-attention"
TIMEOUT = 20
WEEK = timedelta(days=7)
ALL_MODELS = re.compile(r"(?m)^\s*Current week \(all models\):\s*([0-9]+)% used(?:.*?\bresets\s+([A-Z][a-z]{2} [0-9]{1,2})\b)?")
MARKER = "<!-- forge-usage-alert week: {} -->"
MARKED = re.compile(r"<!-- forge-usage-alert week: ([^>]*?) -->")
PEOPLE = ("OWNER", "MEMBER", "COLLABORATOR")
BELOW = 0
REACHED = 1
UNREADABLE = 2
UNREAD = 3


def read_usage() -> str:
    """What `claude -p /usage` prints within `TIMEOUT` seconds; "" when it is missing, fails or does not end.

    It runs from a temporary folder, so that it is no session of the project, and writes to a file: a process it leaves
    behind cannot hold the reading open, as it would on a pipe.
    """
    command = shutil.which("claude")
    if command is None:
        return ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, tempfile.TemporaryFile() as written:
        try:
            done = subprocess.run([command, "-p", "/usage"], cwd=folder, stdin=subprocess.DEVNULL, stdout=written, stderr=subprocess.DEVNULL, timeout=TIMEOUT, check=False)  # a fixed argv: no shell
        except (OSError, subprocess.TimeoutExpired):
            return ""
        written.seek(0)
        return written.read().decode("utf-8", "replace") if done.returncode == 0 else ""


def alerted(comments: list[dict], window: str, config: dict[str, list[str]], now: datetime) -> bool:
    """True when this week is already said: a marker of ours, under 7 days old, of this window or of one not printed."""
    agents = {line.strip().lower().removesuffix("[bot]") for line in config.get(agent_identity.LOGIN_KEY, [])}
    for comment in comments:
        found = MARKED.search(str(comment.get("body") or ""))
        when = question_delay.instant(comment.get("created_at"))
        if found is None or when is None or now - when >= WEEK or not (found.group(1) == window or "?" in (window, found.group(1))):
            continue
        user = comment.get("user")
        login = str(user.get("login", "") if isinstance(user, dict) else "").lower().removesuffix("[bot]")
        if comment.get("author_association") in PEOPLE or login in agents:
            return True
    return False


def announce(project: Path, issue: int, text: str, window: str, config: dict[str, list[str]], run: Runner, now: datetime) -> None:
    """The label, then the comment with its marker, on the tracking issue, unless this week is already said.

    The marker comes last: a step `gh` refuses leaves the week to say, and the next call does both again.
    """
    path = f"repos/{{owner}}/{{repo}}/issues/{issue}"
    if alerted(question_delay.gh_list(run, project, f"{path}/comments?per_page=100"), window, config, now):
        print(f"USAGE: déjà signalé cette semaine sur #{issue}")
        return
    run(["gh", "api", "-X", "POST", f"{path}/labels", "-f", f"labels[]={ATTENTION}"], project)
    run(["gh", "api", "-X", "POST", f"{path}/comments", "-f", f"body={text}\n{MARKER.format(window)}"], project)
    print(f"USAGE: signalé sur #{issue} par `{ATTENTION}`")


def main(argv: list[str] | None = None, run: Runner | None = None, read: Reader | None = None, now: datetime | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("projet", type=Path)
    parser.add_argument("suivi", type=int, help="the number of the tracking issue")
    args = parser.parse_args(argv)
    try:
        config = usine.read_config(None, args.projet)
    except (OSError, ValueError) as error:
        print(f"USAGE: clé illisible : {error}", file=sys.stderr)
        return UNREADABLE
    values = config.get(KEY, [])
    if not values:
        print(f"USAGE: sans objet (clé `{KEY}` absente)")
        return BELOW
    value = values[0].strip()
    if len(values) > 1 or not re.fullmatch(r"[0-9]{1,3}", value) or not 1 <= int(value) <= 100:
        print(f"USAGE: clé illisible : clé `{KEY}` : une seule ligne attendue, un entier de 1 à 100", file=sys.stderr)
        return UNREADABLE
    found = ALL_MODELS.search((read or read_usage)())
    if found is None:
        print("Weekly usage unread")
        return UNREAD
    percent, threshold = int(found.group(1)), int(value)
    if percent < threshold:
        print(f"USAGE: weekly usage {percent} %, threshold {threshold} %")
        return BELOW
    text = f"forge (usage_alert): weekly usage {percent} %, threshold {threshold} %. Nothing blocked."
    print(text)
    try:
        announce(args.projet, args.suivi, text, found.group(2) or "?", config, run or factory_slo.run_command, now or datetime.now(timezone.utc))
    except (RuntimeError, ValueError) as error:
        print(f"USAGE: gh en échec, l'alerte n'est pas posée sur #{args.suivi} : {error}", file=sys.stderr)
    return REACHED


if __name__ == "__main__":
    sys.exit(main())
