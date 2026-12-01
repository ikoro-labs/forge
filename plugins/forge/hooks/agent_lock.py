"""The dispatcher's local lock on a ticket: claim, takeover, attach, read and release (F-0003, tickets 4 and 8).

One JSON file per ticket, `~/.claude/hooks/state/dispatch/locks/<project>/<ticket>.json`, the project
path flattened as the relay's counters flatten it. Fields: `ticket`, `pid`, `start` (the value of
`handoff_header.process_start` for `pid`), `name`, `worktree`, `zones`, `since`. The dispatcher claims the
lock of a ticket (`claim`, with the pid of the tick, by `O_CREAT | O_EXCL`) and, once the agent runs, writes the
agent's pid over it (`attach`); this module reads it, so that `handoff_header.other_sessions` can tell a
dispatcher's agent from a session of the human, and a pinned agent (`forge:feature-build --ticket`) checks (`own`)
and frees (`release`) its own lock, from the command line. Fields `kind` and `attempt` identify a persistent trial
lock (`kind: trial`, with its attempt identifier); an ordinary dispatch lock defaults to `kind: dispatch`.
The dispatcher treats a trial lock as occupied even after its owner dies. The launcher may call `recover_trial` only
after proving no process from the attempt survives and reconciling all publication effects.

A review of `forge:qc` takes the lock `review.json` of the same folder (`take_review`, held by the session's pid): one
review at a time per project, whose turn a dead session frees like a dead agent's ticket. It names no ticket, so it
takes none of the places of `occupied`.

A lock is dead when its process is gone, or when the pid now runs another process (its start time
differs from `start`). A lock that cannot be read names no pid: it is skipped here, which can only
leave a session listed, the prudent side.

Taking over a dead lock is the one delicate gesture: two ticks that both read the same dead lock must not both
remove it, or the second would remove the live lock the first has just created. `claim` therefore removes a
dead lock only while it holds a takeover mutex named by what it read (`<ticket>.json.takeover-<id>-<n>`, itself
created by `O_EXCL`), and only if the file is still, byte for byte, the dead lock it read. A taker that dies
holding its mutex leaves it behind; the next taker sees its owner dead and moves on to mutex `n + 1`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

import handoff_header
import handoff_trigger

REVIEW = "review"  # the lock of the one `forge:qc` review a project runs at a time (F-0003 A65): no ticket number, no place
REVIEW_POLL = 5.0  # seconds a review that waits sleeps between two tries
MUTEXES = 8  # the stale takeover mutexes `claim` steps over before it gives up


class LockHeld(Exception):
    """The ticket is locked by a live process, by a lock that cannot be read, or by a tick that is taking one over."""


class Lock(NamedTuple):
    ticket: str
    pid: int
    start: str
    name: str
    zones: tuple[str, ...] = ()
    worktree: str = ""
    kind: str = "dispatch"
    attempt: str = ""

    @property
    def alive(self) -> bool:
        """The locked process still runs. Without a recorded start, the pid alone says."""
        if not handoff_header.process_alive(self.pid):
            return False
        return not self.start or handoff_header.process_start(self.pid) == self.start


def locks_dir(project: Path) -> Path:
    name = re.sub(r"[\\/:]", "-", str(project))
    return handoff_trigger.state_dir() / "dispatch" / "locks" / name


def _invalid_trial_metadata(fields: dict) -> bool:
    if "attempt" in fields and fields.get("kind") != "trial":
        return True
    kind = fields.get("kind", "dispatch")
    if kind not in ("dispatch", "trial"):
        return True
    zones = fields.get("zones")
    return kind == "trial" and (not isinstance(zones, list) or any(not isinstance(zone, str) for zone in zones))


def parse(raw: bytes) -> Lock | None:
    """The lock that `raw` holds, None when it cannot be read."""
    try:
        fields = json.loads(raw.decode("utf-8"))
        if not isinstance(fields, dict):
            return None  # valid JSON that is no object (`[]`, `1`, `"x"`, `null`) is no lock
        if _invalid_trial_metadata(fields):
            return None
        zones = fields.get("zones")
        return Lock(
            str(fields["ticket"]), int(fields["pid"]), str(fields.get("start") or ""), str(fields.get("name") or ""),
            tuple(str(zone) for zone in zones) if isinstance(zones, list) else (), str(fields.get("worktree") or ""),
            str(fields.get("kind") or "dispatch"), str(fields.get("attempt") or ""),
        )  # fmt: skip
    except (ValueError, KeyError, TypeError):
        return None


def read(path: Path) -> Lock | None:
    """The lock a file holds, None when it cannot be read."""
    try:
        return parse(path.read_bytes())
    except OSError:
        return None


def held(project: Path) -> list[Lock]:
    """The readable locks of `project` whose process is alive, the review turn left out.

    The turn of `forge:qc` (`review.json`) is held by a session of the human as well as by an agent: it says nothing of
    a dispatcher's agent, which is what the callers of this function ask (`handoff_header.other_sessions`, the stop hook).
    """
    found = []
    for path in sorted(locks_dir(project).glob("*.json")):
        if path.stem == REVIEW:
            continue
        lock = read(path)
        if lock is not None and lock.alive:
            found.append(lock)
    return found


def zones_held(project: Path) -> set[str]:
    """The zones held by live dispatch locks or any persistent trial lock.

    A legacy lock that cannot be read names no zone; it holds a place (`occupied`), not a zone.
    Invalid trial metadata blocks all zone launches because its held zones cannot be trusted.
    """
    zones: set[str] = set()
    for path in locks_dir(project).glob("*.json"):
        if path.stem == REVIEW:
            continue
        try:
            raw = _peek(path)
        except OSError:
            continue
        lock = parse(raw)
        if lock is None:
            try:
                fields = json.loads(raw.decode("utf-8"))
            except (UnicodeError, ValueError):
                continue
            if isinstance(fields, dict) and (_invalid_trial_metadata(fields) or fields.get("kind") == "trial"):
                raise LockHeld(f"the lock of ticket #{path.stem} has unreadable trial metadata")
        if lock is not None and (lock.alive or lock.kind == "trial"):
            zones.update(lock.zones)
    return zones


def occupied(project: Path) -> int:
    """The places the agents of `project` take (F-0003 A41, C07): one per ticket lock that is held.

    A ticket lock is held when its process is alive, or when its file cannot be read: where `held`
    leaves an unreadable lock out (it can only leave a session listed), a place counted wrong means a
    launch too many, so the dispatcher counts it taken. The lock of a decider (`q-<n>.json`) takes no
    place; a file named otherwise than by a ticket number is not a ticket lock.
    """
    count = 0
    for path in locks_dir(project).glob("*.json"):
        if not path.stem.isdigit():
            continue
        lock = read(path)
        if lock is None or lock.alive or lock.kind == "trial":
            count += 1
    return count


def lock_path(project: Path, ticket: str) -> Path:
    return locks_dir(project) / f"{ticket}.json"


def status(project: Path, ticket: str) -> str:
    """`absent`, `alive`, `dead` or `unreadable`; a trial lock is always `alive` to the dispatcher."""
    path = lock_path(project, ticket)
    if not path.exists():
        return "absent"
    lock = read(path)
    if lock is None:
        return "unreadable"
    return "alive" if lock.alive or lock.kind == "trial" else "dead"


def _create(path: Path, text: str) -> bool:
    """Create `path` holding `text` by `O_CREAT | O_EXCL`; False when it exists. A failed write leaves no file."""
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    try:
        os.write(descriptor, text.encode("utf-8"))
    except BaseException:
        os.close(descriptor)
        path.unlink(missing_ok=True)
        raise
    os.close(descriptor)
    return True


def _peek(path: Path) -> bytes:
    """The bytes of a lock file, read once: what `claim` judges and what it later compares."""
    return path.read_bytes()


def _free(path: Path, dead: bytes, taker: int, missing_ok: bool = True, skip_unreadable: bool = False) -> bool:
    """Remove the verified lock `dead` under its content mutex; refuse a changed lock.

    The right to remove is a mutex named by the lock's content, so that only one remover holds it: it
    then checks that the file still has the bytes it read, and only then removes it. A remover killed while
    it holds the mutex leaves a stale one. A dead owner is stepped over; a release also steps over an unreadable
    mutex, while a claim refuses it until its owner can be identified.
    """
    key = hashlib.blake2b(dead, digest_size=8).hexdigest()
    for number in range(MUTEXES):
        mutex = path.with_name(f"{path.name}.takeover-{key}-{number}")
        mine = json.dumps({"ticket": "takeover", "pid": taker, "start": handoff_header.process_start(taker)})
        if not _create(mutex, mine):
            owner = read(mutex)
            if (owner is None and not skip_unreadable) or (owner is not None and owner.alive):
                return False
            continue
        try:
            if _peek(path) != dead:
                return False
            path.unlink()
        except FileNotFoundError:
            return missing_ok
        finally:
            mutex.unlink(missing_ok=True)
        return True
    return False


def claim(
    project: Path, ticket: str, pid: int, name: str, zones: tuple[str, ...] = (), worktree: str = "",
    attempt: str = "",
) -> Path:
    """Create the lock of `ticket` for the process `pid` (the tick's own), or raise `LockHeld`.

    A live lock, an unreadable one, a trial lock and a takeover in progress raise; a dead dispatch lock (its
    process gone, or its pid now another process) is taken over by `_free`. `attempt` marks a persistent trial lock.
    """
    path = lock_path(project, ticket)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({
        "ticket": ticket, "pid": pid, "start": handoff_header.process_start(pid), "name": name,
        "worktree": worktree, "zones": list(zones), "since": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **({"kind": "trial", "attempt": attempt} if attempt else {}),
    })  # fmt: skip
    for _ in range(3):
        if _create(path, text):
            return path
        try:
            raw = _peek(path)
        except FileNotFoundError:
            continue  # released between the failed creation and the read: create again
        found = parse(raw)
        if found is None or found.alive or found.kind == "trial":
            raise LockHeld(f"le ticket #{ticket} est verrouillé")
        if not _free(path, raw, pid):
            raise LockHeld(f"le verrou du ticket #{ticket} est repris par un autre tick")
    raise LockHeld(f"le ticket #{ticket} change de verrou sans cesse")


def claim_trial(
    project: Path, ticket: str, attempt: str, pid: int, name: str, zones: tuple[str, ...] = (), worktree: str = "",
) -> Path:
    """Claim the shared ticket lock for an attempt that requires explicit recovery after its owner dies."""
    if not attempt:
        raise ValueError("attempt identifier is empty")
    return claim(project, ticket, pid, name, zones, worktree, attempt)


def attach(project: Path, ticket: str, pid: int, start: str, name: str) -> None:
    """Write the pid, the start and the name of the launched agent over the lock of `ticket`.

    By a temporary file and `os.replace`, so that a reader never sees half a lock. A lock that is gone or
    unreadable raises (`OSError` or `ValueError`): the agent's pid is never written where the tick holds none.
    """
    path = lock_path(project, ticket)
    fields = json.loads(path.read_text(encoding="utf-8"))
    fields.update(pid=pid, start=start, name=name)
    temporary = path.with_name(f"{path.name}.attach-{os.getpid()}")
    try:
        temporary.write_text(json.dumps(fields), encoding="utf-8")
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def own(project: Path, ticket: str, session: set[int]) -> tuple[bool, str]:
    """Whether the lock of `ticket` is held by a process of `session`, and the reason in words.

    A pinned agent (`forge:feature-build --ticket`) goes on only when it is the process the dispatcher
    locked the ticket for: no file, an unreadable one, a dead pid, or the pid of another agent says no.
    """
    path = lock_path(project, ticket)
    if not path.exists():
        return False, f"aucun verrou pour le ticket #{ticket}"
    lock = read(path)
    if lock is None:
        return False, f"le verrou du ticket #{ticket} est illisible"
    if not lock.alive:
        return False, f"le verrou du ticket #{ticket} tient un pid mort ({lock.pid})"
    if lock.pid not in session:
        return False, f"le verrou du ticket #{ticket} est tenu par un autre processus (pid {lock.pid})"
    return True, f"verrou du ticket #{ticket} tenu par cette session (pid {lock.pid})"


def release(project: Path, ticket: str) -> bool:
    """Remove a dispatch lock. Trial locks require their attempt identity or explicit recovery."""
    path = lock_path(project, ticket)
    try:
        raw = _peek(path)
    except OSError:
        return False
    lock = parse(raw)
    if lock is None or lock.kind == "trial":
        return False
    return _free(path, raw, os.getpid(), missing_ok=False, skip_unreadable=True)


def release_trial(project: Path, ticket: str, attempt: str, pid: int | None = None) -> bool:
    """Release a trial lock only from its owning attempt process."""
    path = lock_path(project, ticket)
    try:
        raw = _peek(path)
    except OSError:
        return False
    lock = parse(raw)
    if lock is None or lock.kind != "trial" or lock.attempt != attempt or lock.pid != (pid or os.getpid()) or not lock.alive:
        return False
    return _free(path, raw, os.getpid(), missing_ok=False, skip_unreadable=True)


def recover_trial(project: Path, ticket: str, attempt: str, pid: int | None = None) -> bool:
    """Remove a matching dead trial lock.

    The caller must first prove that no process from the attempt survives and reconcile every publication effect.
    Owner death alone is insufficient; the command line intentionally does not expose this operation.
    """
    path = lock_path(project, ticket)
    try:
        raw = _peek(path)
    except OSError:
        return False
    lock = parse(raw)
    if lock is None or lock.kind != "trial" or lock.attempt != attempt or lock.alive:
        return False
    return _free(path, raw, pid or os.getpid(), skip_unreadable=True)


def session_pid() -> int | None:
    """The process of the Claude Code session that runs this command, None when none can be named.

    `CLAUDE_PID` when it is alive; else the nearest ancestor that has an entry in `~/.claude/sessions`. Every command of
    one session names the same pid, which a command's own process (gone when it ends) never does.
    """
    owner = os.environ.get("CLAUDE_PID", "")
    if owner.isdigit() and handoff_header.process_alive(int(owner)):
        return int(owner)
    seen: set[int] = set()
    pid = handoff_header.parent_pid(os.getpid())
    while pid is not None and pid > 1 and pid not in seen:
        if (Path.home() / ".claude" / "sessions" / f"{pid}.json").is_file():
            return pid
        seen.add(pid)
        pid = handoff_header.parent_pid(pid)
    return None


def take_review(
    project: Path, pid: int, wait: float, sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic,
) -> tuple[int, str]:  # fmt: skip
    """Take the review turn of `project` for the session `pid`, waiting up to `wait` seconds; the exit code and the reason.

    The session that already holds it keeps it (0). A turn held by a dead session is taken over by `claim`, as a dead
    agent's ticket is: no release is needed when a session dies. After the wait, a turn that a session holds is 1 (the
    skill relaunches the command); a file that still cannot be read is 2, because no relaunch will ever make it
    readable (a session killed between the creation and the write): the output names it. A file unreadable for an
    instant that a holder then writes is waited for like any held turn.
    """
    if own(project, REVIEW, {pid})[0]:
        return 0, "tour de relecture déjà tenu par cette session"
    deadline = clock() + wait
    path = lock_path(project, REVIEW)
    while True:
        try:
            claim(project, REVIEW, pid, "forge-qc")
            return 0, "tour de relecture pris"
        except LockHeld:
            holder = read(path)
            left = deadline - clock()
            if left <= 0:
                if holder is None and path.exists():
                    return 2, f"le verrou de relecture {path} est illisible après {wait:g} s d'attente : aucune relance ne le réparera, le supprimer à la main"
                who = f"pid {holder.pid}" if holder else "un verrou qui vient de changer"
                return 1, f"la relecture d'une autre session tient le tour ({who}), après {wait:g} s d'attente"
            sleep(min(REVIEW_POLL, left))


def review_main(argv: list[str], sleep: Callable[[float], None], clock: Callable[[], float]) -> int:
    """`take-review <project> [--wait SECONDS]` and `release-review <project>`: the turn of one `forge:qc` review.

    Code 0: the turn is this session's (taken, or released). Code 1: another session holds it after the wait, or
    there is none of this session's to release. Code 2: a wrong call, no session to name as the holder, or a turn
    whose file stays unreadable after the wait.
    """
    wait = 0.0
    if len(argv) == 4 and argv[0] == "take-review" and argv[2] == "--wait" and re.fullmatch(r"[0-9]+", argv[3]):
        wait = float(argv[3])
    elif len(argv) != 2 or argv[0] not in ("take-review", "release-review"):
        print("usage: agent_lock.py take-review <project> [--wait SECONDS] | release-review <project>")
        return 2
    pid = session_pid()
    if pid is None:
        print("RELECTURE: aucune session identifiée (CLAUDE_PID absent, aucun ancêtre n'est une session) : le tour n'est pas touché")
        return 2
    project = Path(handoff_header.main_checkout_path(Path(argv[1])))
    if argv[0] == "release-review":
        ok, reason = own(project, REVIEW, {pid})
        if ok:
            ok = release(project, REVIEW)
            message = "tour de relecture libéré" if ok else "review turn was not released"
        else:
            message = "rien à libérer : " + reason
        print(f"RELECTURE: {message}")
        return 0 if ok else 1
    code, reason = take_review(project, pid, wait, sleep, clock)
    print(f"RELECTURE: {reason}")
    return code


def main(argv: list[str], sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic) -> int:
    """`check <project> <ticket>` and `release <project> <ticket>`, for the pinned agent's own lock.

    The project may be a worktree: the locks are keyed by its main checkout. Code 0: the lock is this
    session's (and, for `release`, is removed). Code 1: it is not, and nothing is removed. Code 2: a wrong call.
    `take-review` and `release-review` are `review_main`'s.
    """
    if argv and argv[0] in ("take-review", "release-review"):
        return review_main(argv, sleep, clock)
    if len(argv) != 3 or argv[0] not in ("check", "release") or not argv[2].isdigit():
        print("usage: agent_lock.py check|release <project> <ticket number>")
        return 2
    project, ticket = Path(handoff_header.main_checkout(Path(argv[1]))), argv[2]
    ok, reason = own(project, ticket, handoff_header.calling_session())
    if ok and argv[0] == "release":
        ok = release(project, ticket)
        reason = f"verrou du ticket #{ticket} libéré" if ok else f"ticket #{ticket} lock was not released"
    print(f"VERROU: {reason}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
