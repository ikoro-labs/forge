"""Own the shared lock and one durable terminal record for an explicit attempt."""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import agent_lock
import handoff_trigger

from trial.policy import Policy, Refusal, Request, paused, prepare

CODES = {"PUBLIE": 0, "REFUSE": 2, "ECHEC": 3, "PUBLICATION_PARTIELLE": 4, "ANNULE": 5}
STEPS = ("preparation", "sondes", "execution", "gel", "controles", "commit", "push", "pr", "nettoyage")
ERRORS = frozenset((
    "TICKET_INVALIDE", "PAUSE", "VERROU_OCCUPE", "VERROU_ILLISIBLE", "ACCES_ABSENT", "RACINE_INVALIDE",
    "CONFIG_INVALIDE", "MODELE_ABSENT", "OFFRE_ILLISIBLE", "PREUVE_ABSENTE", "SONDE_ECHOUEE",
    "GARDE_ILLISIBLE", "AGENT_ECHOUE", "LIMITE", "DESCENDANT_VIVANT", "CONFIANCE_ALTEREE",
    "CHEMIN_INTERDIT", "DIFF_VIDE", "ARBRE_MODIFIE", "CONTROLE_ECHOUE", "COMMIT_ECHOUE", "PUSH_ECHOUE",
    "PR_ECHOUEE", "INTERRUPTION", "NETTOYAGE_ECHOUE", "ERREUR_INTERNE",
))


@dataclass
class Context:
    attempt: str
    path: Path
    record: dict[str, Any]
    policy: Policy | None = None
    agent_started: bool = False
    cleanup_ok: bool = True
    survivors: bool = False

    def save(self) -> None:
        """Replace one record atomically; neither prompts nor exception messages enter it."""
        temporary = self.path.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(self.record, stream, ensure_ascii=True, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(self.path)

    def step(self, name: str) -> None:
        if name not in STEPS:
            raise ValueError("unknown trial step")
        self.record["etape"] = name
        self.save()

    def fail(self, error: str) -> None:
        if error not in ERRORS:
            error = "ERREUR_INTERNE"
        if not self.record["erreur"]:
            self.record["erreur"] = error


class Adapter:
    """Trusted execution seam. No real agent is supported until its proofs are implemented."""

    def probe(self, context: Context) -> None:
        raise Refusal("PREUVE_ABSENTE")

    def execute(self, context: Context) -> None:
        raise Refusal("PREUVE_ABSENTE")

    def cleanup(self, context: Context) -> bool:
        return not context.agent_started


@dataclass(frozen=True)
class Result:
    code: int
    path: Path
    record: dict[str, Any]


def terminal(context: Context) -> str:
    """Apply section 16's ordered rules, including partial and unknown effects."""
    effects = context.record["effets"]
    if effects["pr"] and effects["pr"] != "inconnu":
        return "PUBLIE" if context.cleanup_ok else "ECHEC"
    if any(effects.values()):
        return "PUBLICATION_PARTIELLE"
    if not context.cleanup_ok:
        return "ECHEC"
    if not context.agent_started:
        return "REFUSE"
    if context.record["erreur"] in ("INTERRUPTION", "PAUSE"):
        return "ANNULE"
    return "ECHEC"


def claim(context: Context, policy: Policy) -> None:
    """Keep the launcher's identity on the common dispatch lock, even after agent exit."""
    state = agent_lock.status(policy.root, policy.ticket)
    if state != "absent":
        raise Refusal("VERROU_ILLISIBLE" if state == "unreadable" else "VERROU_OCCUPE")
    try:
        agent_lock.claim_trial(policy.root, policy.ticket, context.attempt, os.getpid(),
                               "forge-" + policy.tool + "-trial", policy.zones, str(policy.worktree))
    except agent_lock.LockHeld as error:
        state = agent_lock.status(policy.root, policy.ticket)
        raise Refusal("VERROU_ILLISIBLE" if state == "unreadable" else "VERROU_OCCUPE") from error


def check_held(context: Context, policy: Policy) -> None:
    if paused(policy.root):
        raise Refusal("PAUSE")
    lock = agent_lock.read(agent_lock.lock_path(policy.root, policy.ticket))
    if lock is None:
        raise Refusal("VERROU_ILLISIBLE")
    if lock.attempt != context.attempt or lock.pid != os.getpid() or not lock.alive:
        raise Refusal("VERROU_OCCUPE")
    if policy.slots is not None and agent_lock.occupied(policy.root) > policy.slots:
        raise Refusal("VERROU_OCCUPE")
    try:
        for path in agent_lock.locks_dir(policy.root).glob("*.json"):
            if path.stem in (policy.ticket, agent_lock.REVIEW):
                continue
            other = agent_lock.read(path)
            if policy.zones and other is None:
                raise Refusal("VERROU_ILLISIBLE")
            if other and (other.alive or other.kind == "trial") and set(other.zones).intersection(policy.zones):
                raise Refusal("VERROU_OCCUPE")
    except agent_lock.LockHeld as error:
        raise Refusal("VERROU_ILLISIBLE") from error


def launch(request: Request, read_ticket: Callable[[str], dict[str, Any]], access: Callable[[str], str],
           adapter: Adapter) -> Result:
    """One invocation, one attempt, one record; a lost record can never return success."""
    attempt = uuid.uuid4().hex
    folder = handoff_trigger.state_dir() / "trials" / attempt
    if folder.resolve().is_relative_to(request.worktree.resolve()):
        raise OSError("trial records must be outside the agent worktree")
    folder.mkdir(parents=True, mode=0o700)
    context = Context(attempt, folder / "result.json", {
        "tentative": attempt, "etape": "preparation", "erreur": "", "outil": request.tool,
        "niveau": "", "modele": "", "effort": "", "version": "", "ticket": request.ticket,
        "base": "", "arbre": "", "chemins": [], "controles": [],
        "effets": {"commit": "", "branche": "", "pr": ""}, "verrou_conserve": False,
    })
    owned = False
    probed = False
    context.save()
    try:
        policy = prepare(request, read_ticket, access)
        context.policy = policy
        context.record.update(base=policy.base, version=policy.version)
        claim(context, policy)
        owned = True
        check_held(context, policy)
        context.step("sondes")
        probed = True
        adapter.probe(context)
        check_held(context, policy)
        context.step("execution")
        adapter.execute(context)
        if not any(context.record["effets"].values()) and not context.record["erreur"]:
            context.fail("PREUVE_ABSENTE")
    except Refusal as error:
        context.fail(str(error))
    except (KeyboardInterrupt, SystemExit):
        context.fail("INTERRUPTION")
    except Exception:
        context.fail("ERREUR_INTERNE")
    finally:
        failed_step = context.record["etape"]
        try:
            context.step("nettoyage")
        except BaseException:
            context.cleanup_ok = False
        try:
            if probed:
                # Cleanup must run even when recording its step failed.
                context.cleanup_ok = adapter.cleanup(context) and context.cleanup_ok
        except BaseException:
            context.cleanup_ok = False
        if context.survivors:
            context.cleanup_ok = False
            context.fail("DESCENDANT_VIVANT")
        if not context.cleanup_ok:
            context.fail("NETTOYAGE_ECHOUE")
        elif not context.record["erreur"]:
            failed_step = "nettoyage"
        context.record["etape"] = failed_step
        # Persist the terminal state before releasing the lock (C07). A failed write leaves it held.
        context.record["verrou_conserve"] = owned
        context.record["etat"] = terminal(context)
        context.save()
        unknown = "inconnu" in context.record["effets"].values()
        if owned and context.cleanup_ok and not unknown and context.policy is not None:
            if agent_lock.release_trial(context.policy.root, request.ticket, attempt):
                context.record["verrou_conserve"] = False
            else:
                context.cleanup_ok = False
                context.fail("NETTOYAGE_ECHOUE")
                context.record["etat"] = terminal(context)
            context.save()
    return Result(CODES[context.record["etat"]], context.path, context.record)
