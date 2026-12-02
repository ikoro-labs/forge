"""Resolve trial policy from Git metadata and an immutable base, never agent edits."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

import usine
from bounded_run import key_budget


class Refusal(Exception):
    """A named failure that is safe to put in the attempt record."""


@dataclass(frozen=True)
class Request:
    worktree: Path
    ticket: str
    tool: str
    base: str


@dataclass(frozen=True)
class Policy:
    root: Path
    worktree: Path
    ticket: str
    tool: str
    base: str
    version: str
    config: Mapping[str, tuple[str, ...]]
    zones: tuple[str, ...]
    slots: int | None


def git(directory: Path, *args: str) -> str:
    """Read trusted metadata with a bounded, fixed Git invocation."""
    return subprocess.run(
        ["git", *args], cwd=directory, check=True, capture_output=True, text=True, timeout=10,
    ).stdout.strip()


def control_root(worktree: Path) -> Path:
    """Require a registered linked worktree of a non-bare main checkout."""
    try:
        worktree = worktree.resolve(strict=True)
        common = Path(git(worktree, "rev-parse", "--path-format=absolute", "--git-common-dir")).resolve(strict=True)
        root = common.parent
        if common.name != ".git" or not common.is_dir() or not (worktree / ".git").is_file():
            raise Refusal("RACINE_INVALIDE")
        if root == worktree or git(root, "rev-parse", "--is-bare-repository") != "false":
            raise Refusal("RACINE_INVALIDE")
        root_common = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()
        entries = git(root, "worktree", "list", "--porcelain", "-z").split("\0")
        registered = [Path(entry.removeprefix("worktree ")).resolve() for entry in entries if entry.startswith("worktree ")]
        if root_common != common or not registered or registered[0] != root or worktree not in registered:
            raise Refusal("RACINE_INVALIDE")
        return root
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise Refusal("RACINE_INVALIDE") from error


def paused(root: Path) -> bool:
    """Only a missing pause is safe; broken symlinks and unreadable state stop launches."""
    path = root / ".claude" / "PAUSED"
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    except OSError as error:
        raise Refusal("PAUSE") from error
    return True


def validate_config(config: Mapping[str, list[str]]) -> int | None:
    """Validate the existing bounds without giving an absent key a default."""
    for key, count in (("run-limits", 2), ("run-budget", 4), ("agent-clock", 2), ("agent-slots", 1)):
        if key not in config:
            continue
        values = config[key]
        if len(values) != 1:
            raise Refusal("CONFIG_INVALIDE")
        if key == "run-budget":
            try:
                key_budget(dict(config))
            except ValueError as error:
                raise Refusal("CONFIG_INVALIDE") from error
            continue
        fields = [field.strip() for field in values[0].split("|")]
        if len(fields) != count or any(not re.fullmatch(r"[0-9]+", field) for field in fields):
            raise Refusal("CONFIG_INVALIDE")
        if any(int(field) <= 0 for field in fields):
            raise Refusal("CONFIG_INVALIDE")
    return int(config["agent-slots"][0]) if "agent-slots" in config else None


def prepare(request: Request, read_ticket: Callable[[str], dict[str, Any]], access: Callable[[str], str]) -> Policy:
    """Resolve one human-designated open ticket before any agent can run."""
    if not re.fullmatch(r"[1-9][0-9]*", request.ticket) or request.tool not in ("codex", "kimi"):
        raise Refusal("TICKET_INVALIDE")
    root = control_root(request.worktree)
    if paused(root):
        raise Refusal("PAUSE")
    try:
        base = git(root, "rev-parse", "--verify", "--end-of-options", request.base + "^{commit}")
        if git(request.worktree, "rev-parse", "HEAD") != base:
            raise Refusal("CONFIG_INVALIDE")
        config = usine.read_config_at(root, base)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise Refusal("CONFIG_INVALIDE") from error
    slots = validate_config(config)
    try:
        ticket = read_ticket(request.ticket)
        if ticket.get("number") != int(request.ticket) or ticket.get("state", "").upper() != "OPEN":
            raise Refusal("TICKET_INVALIDE")
        labels = {label["name"] for label in ticket.get("labels", [])}
        if labels & {"needs-info", "needs-your-attention", "agent-claimed"}:
            raise Refusal("TICKET_INVALIDE")
        for line in ticket.get("body", "").splitlines():
            if line.startswith("Blocked by:"):
                for dependency in re.findall(r"#([0-9]+)", line):
                    if read_ticket(dependency).get("state", "").upper() != "CLOSED":
                        raise Refusal("TICKET_INVALIDE")
        zones = tuple(sorted(label.removeprefix("zone:") for label in labels if label.startswith("zone:"))) if "zones" in config else ()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise Refusal("TICKET_INVALIDE") from error
    try:
        version = access(request.tool)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise Refusal("ACCES_ABSENT") from error
    if not version:
        raise Refusal("ACCES_ABSENT")
    return Policy(root, request.worktree.resolve(), request.ticket, request.tool, base, version,
                  MappingProxyType({key: tuple(value) for key, value in config.items()}), zones, slots)
