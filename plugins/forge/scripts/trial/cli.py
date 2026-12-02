"""An explicit human invocation; never a dispatcher or automatic ticket selector."""

from __future__ import annotations

import argparse
import json
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any

from trial.codex_confinement import CodexAdapter
from trial.launcher import Adapter, launch
from trial.policy import Refusal, Request


def read_ticket(repository: str, number: str) -> dict[str, Any]:
    """Read only the designated ticket or its declared dependencies."""
    try:
        response = subprocess.run(
            ["gh", "issue", "view", number, "--repo", repository, "--json", "number,state,labels,body"],
            check=True, capture_output=True, text=True, timeout=30,
        )
        ticket = json.loads(response.stdout)
        if not isinstance(ticket, dict):
            raise ValueError("ticket is not an object")
        return ticket
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise Refusal("TICKET_INVALIDE") from error


def access(tool: str) -> str:
    """Check installed Codex authentication without retaining any credential output.

    Kimi access has no proven reader yet, so it remains refused. Version and login status
    are prerequisites, not proof that a model or the execution protections are available.
    """
    if tool != "codex":
        return ""
    subprocess.run(["codex", "login", "status"], check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=10)
    result = subprocess.run(["codex", "--version"], check=True, capture_output=True, text=True, timeout=10)
    return result.stdout.strip()


def interrupted(signum: int, frame: Any) -> None:
    """A catchable termination goes through the same cleanup as an interruption."""
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explicitly prepare one protected agent trial.")
    parser.add_argument("--worktree", required=True, type=Path)
    parser.add_argument("--ticket", required=True)
    parser.add_argument("--tool", required=True, choices=("codex", "kimi"))
    parser.add_argument("--base", required=True)
    parser.add_argument("--repo", required=True)
    args = parser.parse_args(argv)
    request = Request(args.worktree, args.ticket, args.tool, args.base)
    previous = signal.signal(signal.SIGTERM, interrupted)
    try:
        adapter = CodexAdapter() if args.tool == "codex" else Adapter()
        result = launch(request, lambda number: read_ticket(args.repo, number), access, adapter)
        # A returned code without its readable record is never a success.
        record = json.loads(result.path.read_text(encoding="utf-8"))
        if record != result.record:
            raise ValueError("trial record changed")
        print(json.dumps(record, ensure_ascii=True, sort_keys=True))
        return result.code
    except (OSError, ValueError):
        print("Trial record unavailable; no success can be established.", file=sys.stderr)
        return 3
    finally:
        signal.signal(signal.SIGTERM, previous)
