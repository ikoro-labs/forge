"""G3 model policy. Offer readers are trusted, live account queries, never catalogs."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))

import usine  # noqa: E402

MODELS = {
    "codex": {"fort": "gpt-6-astra", "courant": "gpt-6.1-sol", "leger": "gpt-6-luna"},
    "kimi": {"fort": "k3.1-pro", "courant": "k3-256k", "leger": "kimi-for-coding"},
}
EFFORTS = {
    "coder": "high", "qc-conf": "medium", "review-judge": "high", "review-recheck": "medium",
    "product-owner": "medium", "staff-engineer": "high", "qc-gate": "low",
}


class ModelError(ValueError):
    """A named refusal carrying the requested tool and model, without raw provider output."""

    def __init__(self, error: str, tool: str, model: str = "") -> None:
        super().__init__(error)
        self.error, self.tool, self.model = error, tool, model


def replacements(config: Mapping[str, list[str]], tool: str) -> dict[tuple[str, str], str]:
    """Validate every row, including rows for another adapter, before any account query."""
    result: dict[tuple[str, str], str] = {}
    if "adapter-model" in config and not config["adapter-model"]:
        raise ModelError("CONFIG_INVALIDE", tool)
    for row in config.get("adapter-model", []):
        fields = [field.strip() for field in row.split("|")]
        if len(fields) != 3:
            raise ModelError("CONFIG_INVALIDE", tool)
        adapter, level, model = fields
        pair = (adapter, level)
        if (adapter not in MODELS or level not in MODELS[adapter] or not model
                or any(char.isspace() for char in model) or pair in result):
            raise ModelError("CONFIG_INVALIDE", tool)
        result[pair] = model
    return result


@dataclass(frozen=True)
class Offer:
    """Result of a fresh installed-tool/account query supplied by a trusted reader.

    `verified` describes account availability, not parsing success. A reader that
    cannot establish that availability must return False or raise an exception.
    """

    tool: str
    version: str
    models: Mapping[str, frozenset[str]]
    verified: bool


@dataclass(frozen=True)
class Resolved:
    tool: str
    role: str
    level: str
    model: str
    effort: str
    version: str
    replacement: bool | None
    base: str = ""


def resolve(tool: str, role: str, config: Mapping[str, list[str]],
            read_offer: Callable[[str], Offer] | None, *, mode: str = "normal", round: int = 1) -> Resolved:
    """Resolve trusted configuration, then verify the exact model/effort with a fresh offer.

    `replacement` is None when the key is absent (not applicable), False when the key
    exists but does not replace this pair, and True when a project replacement is used.
    A reader must query the installed tool and current account each time; it may mark
    an offer verified only when it can exclude bundled/configured/cached-only results.
    There is deliberately no built-in reader or fallback to an offline catalog.
    """
    if (tool not in MODELS or role not in EFFORTS or mode not in ("normal", "sync")
            or type(round) is not int or round not in (1, 2, 3)
            or (role != "coder" and (mode != "normal" or round != 1))
            or (mode == "sync" and round != 1)):
        raise ModelError("CONFIG_INVALIDE", tool)
    overrides = replacements(config, tool)
    level = "leger" if role == "qc-gate" or (role == "coder" and mode == "sync") else "courant"
    if role == "coder" and mode == "normal" and round == 3:
        level = "fort"
    effort = EFFORTS[role]
    if tool == "kimi" and effort == "medium":
        effort = "high"
    model = overrides.get((tool, level), MODELS[tool][level])
    try:
        offer = read_offer(tool) if read_offer else None
        if (not isinstance(offer, Offer) or offer.tool != tool or offer.verified is not True
                or not isinstance(offer.version, str) or not offer.version.strip()
                or not isinstance(offer.models, Mapping)):
            raise ValueError("unverified account offer")
        for identifier, efforts in offer.models.items():
            if (not isinstance(identifier, str) or not identifier
                    or not isinstance(efforts, frozenset) or any(not isinstance(value, str) for value in efforts)):
                raise ValueError("unreadable account offer")
    except Exception:
        raise ModelError("OFFRE_ILLISIBLE", tool, model) from None
    if model not in offer.models or effort not in offer.models[model]:
        raise ModelError("MODELE_ABSENT", tool, model)
    replacement = (tool, level) in overrides if "adapter-model" in config else None
    return Resolved(tool, role, level, model, effort, offer.version, replacement)


def resolve_at(root: Path, base: str, tool: str, role: str, read_offer: Callable[[str], Offer] | None,
               *, mode: str = "normal", round: int = 1) -> Resolved:
    """Pin the base once, then read both configuration files at that exact commit."""
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "--verify", "--end-of-options", base + "^{commit}"],
            cwd=root, capture_output=True, check=True, text=True, timeout=usine.GIT_TIMEOUT_SECONDS,
        ).stdout.strip()
        config = usine.read_config_at(root, commit)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise ModelError("CONFIG_INVALIDE", tool) from None
    return replace(resolve(tool, role, config, read_offer, mode=mode, round=round), base=commit)
