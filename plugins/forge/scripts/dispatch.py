"""The dispatcher's tick (F-0003 A40 to A46, A51 to A56, parts 8a and 8b of the dispatcher).

    python dispatch.py tick <project>

`tick` reads, without any model: the keys of the dispatcher as `origin/main` holds them (never the working
tree, which an agent can edit: a key that bounds what the factory launches counts once the human merged
it), `.claude/PAUSED`, the ready tickets and the claimed ones of GitHub, and the places the local locks leave
free. For each ticket it launches, in the order of `factory_slo.py queue`, it claims the ticket and starts one
agent by `dispatch-command`, without waiting for it; then it writes one trace line (`dispatch_trace.py`).

The claim has three holds, taken in this order: the local lock (`agent_lock.claim`, with the pid of the tick), the
assignee (`agent-login`, else the account of the token) and the `agent-claimed` label. Once the agent runs, its pid
and start time are written over the lock (`agent_lock.attach`) and one trace line says `claim`. A step that fails
undoes the earlier ones in reverse order (the label, the assignee, then the lock), stops the tick with code 1 and
launches nothing more; a step of the undo that fails is named on the error output, and the others still run. A
lock held by a live process, or unreadable, is a ticket another tick is on: it is left alone.

A claimed ticket whose agent is dead (a dead lock, or none while the assignee is `agent-login`) is relaunched from its
branch and its PR, unless a PR that closes it is merged or its open PR waits for a human (`needs-your-attention`).
A comment with the marker `<!-- forge-dispatch relaunch <n> -->` is posted before each relaunch; the tick counts those
comments, it keeps no state. At `dispatch-relaunch-cap` the ticket loses `agent-claimed` and its assignee and gains
`needs-your-attention`; without the key it gains the label alone, and nothing is relaunched.

The keys. `dispatch-tick` (a delay, in the units of `question-default-delay`; the host's timer reads its
value, the tick reads that it is there), `dispatch-command` and `agent-slots` (an integer above zero). A key
absent is "sans objet (clé `<nom>` absente)" and the tick exits 0: the project keeps its long session. A key
repeated, empty or unreadable exits 2 and names it, without quoting a command. `agent-autonomy` is read on
`origin/main` too: absent, repeated or other than `on`, no agent is launched and the line says why.
`dispatch-relaunch-cap` (an integer, absent allowed) is read as the others. `agent-login` and
`agent-token-command`, when either is there, give each agent the environment of the App (`agent_identity`).

Exit codes. 0: the tick is done, or has nothing to do (a key absent, autonomy closed, the factory paused).
1: a `gh` call failed, or a claim was undone. 2: a key or the identity cannot be read, or the guard file git
cannot read on `origin/main`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import signal
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))

import agent_identity  # noqa: E402  the environment of an agent under the App's identity
import agent_lock  # noqa: E402  the places the local locks hold, and the claim
import dispatch_trace  # noqa: E402  the trace line of an event
import factory_slo  # noqa: E402  its `gh` runner
import guard_pause  # noqa: E402  the path of the pause switch
import guard_pr_cap  # noqa: E402  the tickets a PR cites
import handoff_header  # noqa: E402  the main checkout the locks are keyed by
import handoff_relay  # noqa: E402  the options of a process that outlives its starter
import handoff_trigger  # noqa: E402  the folder of the host's state
import question_delay  # noqa: E402  its reader of a delay, and of the list of issues
import sla  # noqa: E402  the order of the queue
import usine  # noqa: E402  the reader of the keys

Runner = Callable[[list[str], Path], str]
Launcher = Callable[[list[str], Path, Mapping[str, str]], int]
Stopper = Callable[[int], None]

TICK_KEY = "dispatch-tick"
COMMAND_KEY = "dispatch-command"
SLOTS_KEY = "agent-slots"
CAP_KEY = "dispatch-relaunch-cap"
AUTONOMY_KEY = "agent-autonomy"
READY = "ready-for-agent"
CLAIMED = "agent-claimed"
ATTENTION = "needs-your-attention"
ISSUES = "repos/{owner}/{repo}/issues"
PULLS = "repos/{owner}/{repo}/pulls"
KEYS = (TICK_KEY, COMMAND_KEY, SLOTS_KEY)
MARKER = "<!-- forge-dispatch relaunch {} -->"
MARKED = re.compile(r"<!-- forge-dispatch relaunch \d+ -->")
FEATURE = re.compile(r"(?m)^\s*Feature:\s*(F-[0-9]{4})\b")
DONE = 0
GH_FAILED = 1
UNREADABLE = 2


class Keys(NamedTuple):
    """What the keys of the dispatcher hold: the places, the cap, the keys absent, the faults of those present."""

    slots: int | None
    absent: list[str]
    faults: list[str]
    cap: int | None = None


def read_keys(config: dict[str, list[str]]) -> Keys:
    """The places `agent-slots` gives, the relaunch cap, the keys that are absent and the lines that cannot be read.

    A fault never quotes `dispatch-command`: a complete command does not enter an output (T10). The cap is
    allowed to be absent (A56): it only matters when an agent dies.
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
        else:
            try:
                shlex.split(values[0], posix=os.name != "nt")
            except ValueError:
                faults.append(f"clé `{key}` : guillemet non fermé")
    cap: int | None = None
    cap_lines = config.get(CAP_KEY, [])
    if len(cap_lines) > 1:
        faults.append(f"clé `{CAP_KEY}` : une seule ligne attendue, {len(cap_lines)} lignes déclarées")
    elif cap_lines:
        value = cap_lines[0].strip()
        if re.fullmatch(r"[0-9]+", value):
            cap = int(value)
        else:
            faults.append(f"clé `{CAP_KEY}` : `{value}` n'est pas un entier")
    return Keys(slots, absent, faults, cap)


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

    Ready: open, `ready-for-agent`, no assignee, no `agent-claimed`, no `needs-your-attention` (a capped ticket keeps
    `ready-for-agent`: the human has it, C06 does not list this), no open blocker in the graph (the `blocked_by` of
    its dependencies summary), and not a pull request. A ticket whose summary or creation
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
    if READY not in labels or labels & {CLAIMED, ATTENTION} or str(item.get("state", "open")).lower() != "open":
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


def spawn(argv: list[str], cwd: Path, env: Mapping[str, str]) -> int:
    """Start the agent apart from the tick, with no input and no output of its own, and answer its pid at once."""
    try:
        process = subprocess.Popen(argv, cwd=cwd, env=dict(env), **handoff_relay.detached())  # noqa: S603 - a protected key
    except OSError:
        if not handoff_relay.WINDOWS:
            raise
        process = subprocess.Popen(argv, cwd=cwd, env=dict(env), **handoff_relay.detached(breakaway=False))  # noqa: S603
    return process.pid


def terminate(pid: int) -> None:
    """Ask the agent just launched to stop; a process already gone is a process stopped."""
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return


class Failure(Exception):
    """The tick stops here with code 1. `reason` is the word of the trace line, None when it is not `gh`."""

    def __init__(self, message: str, reason: str | None = "gh") -> None:
        super().__init__(message)
        self.reason = reason


class Dispatcher:
    """What one tick does to the tickets it takes: claim, launch, undo, relaunch, cap.

    `run` is the `gh` seam, `launch` starts the agent and answers its pid, `stop` ends one that was started in vain.
    `started` lists the tickets launched so far, so that a tick that stops on a failure still says how many.
    """

    def __init__(self, project: Path, config: dict[str, list[str]], keys: Keys, run: Runner, launch: Launcher, stop: Stopper) -> None:
        self.project = project
        self.root = Path(handoff_header.main_checkout_path(project))
        self.config, self.keys, self.run_gh, self.launch, self.stop = config, keys, run, launch, stop
        self.started: list[int] = []
        self._login: str | None = None
        self._pulls: list[dict] | None = None

    def write(self, method: str, path: str, field: str | None = None) -> str:
        """One write to the ticket's endpoint `path`; RuntimeError when `gh` fails."""
        argv = ["gh", "api", "-X", method, f"{ISSUES}/{path}"]
        return self.run_gh(argv + ["-f", field] if field else argv, self.project)

    def login(self) -> str:
        """`agent-login`, else the account of the token the tick runs under."""
        if self._login is None:
            lines = self.config.get(agent_identity.LOGIN_KEY)
            self._login = lines[0].strip() if lines else self.run_gh(["gh", "api", "user", "--jq", ".login"], self.project).strip()
            if not self._login:
                raise RuntimeError("GitHub n'a donné aucun compte pour le jeton du tick")
        return self._login

    def command(self, number: int, item: dict, name: str) -> list[str] | None:
        """The launch command of `dispatch-command` for this ticket, None when a field cannot be filled."""
        template = self.config[COMMAND_KEY][0]
        feature = FEATURE.search(str(item.get("body") or ""))
        if feature is None and "{feature}" in template:
            print(f"CLAIM: #{number} laissé : aucune ligne `Feature: F-NNNN` dans le ticket, que la commande demande")
            return None
        filled = template.replace("{feature}", feature.group(1) if feature else "")
        return shlex.split(filled.replace("{ticket}", str(number)).replace("{name}", name), posix=os.name != "nt")

    def environment(self, number: int) -> Mapping[str, str]:
        """The environment of the agent: the tick's own, or the App's when `agent-login` or `agent-token-command` is there."""
        if not (self.config.get(agent_identity.LOGIN_KEY) or self.config.get(agent_identity.TOKEN_KEY)):
            return dict(os.environ)
        folder = handoff_trigger.state_dir() / "dispatch" / "env"
        folder.mkdir(parents=True, exist_ok=True)
        return agent_identity.agent_env(self.config, os.environ, env_path=folder / f"{number}.sh", project=self.root)

    def start(self, number: int, item: dict, relaunch: int | None) -> bool:
        """Claim ticket `number`, or relaunch it (`relaunch` is the number of this relaunch), and start its agent.

        False when the ticket is left alone (a command that cannot be filled, a lock another tick holds). A step
        that fails undoes the earlier ones and raises `Failure`.
        """
        ticket, name = str(number), f"forge-dispatch-{number}"
        argv = self.command(number, item, name)
        if argv is None:
            return False
        try:
            env = self.environment(number)
            agent_lock.claim(self.root, ticket, os.getpid(), name)
        except agent_lock.LockHeld as held:
            print(f"CLAIM: #{number} laissé : {held}")
            return False
        except OSError as error:  # nothing was claimed: the lock file and the env file are the tick's own
            raise Failure(f"revendication de #{number} impossible : {error}", None) from error
        done: list[tuple[str, Callable[[], str]]] = []
        pid: int | None = None
        try:
            if relaunch is None:
                login = self.login()
                answer = self.write("POST", f"{number}/assignees", f"assignees[]={login}")
                done.append((f"l'assigné `{login}`", lambda: self.write("DELETE", f"{number}/assignees", f"assignees[]={login}")))
                if login.lower() not in [str(who.get("login", "")).lower() for who in json.loads(answer).get("assignees") or []]:
                    raise RuntimeError(f"GitHub n'a pas posé l'assigné `{login}`")
                self.write("POST", f"{number}/labels", f"labels[]={CLAIMED}")
                done.append((f"l'étiquette `{CLAIMED}`", lambda: self.write("DELETE", f"{number}/labels/{CLAIMED}")))
            else:
                text = f"{MARKER.format(relaunch)}\nforge-dispatch: the agent of this ticket died; relaunch {relaunch}, from its branch and its PR."
                self.write("POST", f"{number}/comments", f"body={text}")
            pid = self.launch(argv, self.root, env)
            started = handoff_header.process_start(pid)
            if not started:
                raise OSError(f"le pid {pid} a déjà disparu, sans heure de départ")
            agent_lock.attach(self.root, ticket, pid, started, name)
        except Exception as error:  # noqa: BLE001 - whatever stops the claim undoes it, then the tick stops
            if pid is not None:
                self.stop(pid)
            self.undo(number, done, keep_lock=relaunch is not None)
            reason = "gh" if isinstance(error, (RuntimeError, ValueError)) else None
            raise Failure(f"revendication de #{number} défaite : {error}", reason) from error
        dispatch_trace.write("relaunch" if relaunch else "claim", self.project, ticket=number, attempt=(relaunch or 0) + 1)
        print(f"LANCÉ: #{number} ({'relance ' + str(relaunch) if relaunch else 'revendication'}, pid {pid})")
        self.started.append(number)
        return True

    def undo(self, number: int, done: list[tuple[str, Callable[[], str]]], keep_lock: bool = False) -> None:
        """Undo what the tick set, last first, the lock after the rest; a step that fails is named, the others still run.

        A relaunch keeps the lock: it names the tick, dead once the tick ends, so the next tick sees a dead agent and
        counts again; without it the ticket would stay claimed, with no lock, and no tick would take it up.
        """
        left: list[str] = []
        for what, step in reversed(done):
            try:
                step()
            except (RuntimeError, ValueError):
                left.append(what)
        if not keep_lock:
            try:
                agent_lock.release(self.root, str(number))
            except OSError:
                left.append("le verrou local")
        if left:
            print(f"CLAIM: #{number} défait en partie : {' et '.join(left)} à retirer à la main", file=sys.stderr)

    def pulls_of(self, number: int) -> list[dict]:
        """The pull requests whose body cites ticket `number`; the list of the repository is read once per tick."""
        if self._pulls is None:
            self._pulls = question_delay.gh_list(self.run_gh, self.project, f"{PULLS}?state=all&per_page=100")
        return [pull for pull in self._pulls if str(number) in guard_pr_cap.cited(str(pull.get("body") or ""))]

    def relaunches_of(self, number: int) -> int:
        """The relaunches already made for ticket `number`: its comments that carry the marker (C08, G6)."""
        comments = question_delay.gh_list(self.run_gh, self.project, f"{ISSUES}/{number}/comments?per_page=100")
        return sum(1 for comment in comments if MARKED.search(str(comment.get("body") or "")))

    def review(self, item: dict) -> int | None:
        """What a claimed ticket needs: the number of its next relaunch, or None (alive, left alone, capped, waiting).

        A ticket is dead when its lock is, or when it has none and its assignee is `agent-login` (the account of a token
        is no proof: a long session may run under it). A lock that is alive or unreadable, and a ticket the human holds,
        are left alone. A PR that closes the ticket and is merged ends it;
        an open PR with `needs-your-attention` waits for a human, and so does a ticket that carries the label itself.
        """
        number = item.get("number")
        if not isinstance(number, int) or question_delay.kind_of(item) != "issue" or ATTENTION in question_delay.label_names(item):
            return None
        state = agent_lock.status(self.root, str(number))
        assignees = [str(who.get("login", "")).lower() for who in item.get("assignees") or [] if isinstance(who, dict)]
        agent = [line.strip().lower() for line in self.config.get(agent_identity.LOGIN_KEY, [])]
        if state in ("alive", "unreadable") or (state == "absent" and not set(agent) & set(assignees)):
            return None
        for pull in self.pulls_of(number):
            labels = question_delay.label_names(pull)
            if pull.get("merged_at") and str(number) in guard_pr_cap.CLOSING.findall(str(pull.get("body") or "")):
                print(f"RELANCE: #{number} laissé : la PR #{pull.get('number')} qui le ferme est fusionnée")
                return None
            if pull.get("state") == "open" and ATTENTION in labels:
                print(f"RELANCE: #{number} laissé : la PR #{pull.get('number')} attend un humain (`{ATTENTION}`)")
                return None
        made = self.relaunches_of(number)
        cap = self.keys.cap
        if cap is None:
            print(f"TICK: sans objet (clé `{CAP_KEY}` absente) : #{number} n'est pas relancé, il reçoit `{ATTENTION}`")
            self.write("POST", f"{number}/labels", f"labels[]={ATTENTION}")
            dispatch_trace.write("cap", self.project, ticket=number, attempt=made + 1)
        elif made >= cap:
            print(f"PLAFOND: #{number} a été relancé {made} fois, plafond {cap} : il reçoit `{ATTENTION}`")
            self.write("POST", f"{number}/labels", f"labels[]={ATTENTION}")
            self.write("POST", f"{number}/comments", f"body=forge-dispatch: the agent of this ticket died after {made} relaunches, the cap `{CAP_KEY}` is {cap}. A human is needed.")
            self.write("DELETE", f"{number}/labels/{CLAIMED}")
            if self.login().lower() in assignees:
                self.write("DELETE", f"{number}/assignees", f"assignees[]={self.login()}")
            dispatch_trace.write("cap", self.project, ticket=number, attempt=made + 1)
        else:
            return made + 1
        return None

    def run(self, ordered: list[sla.Ticket], items: list[dict], claimed: list[dict], free: int) -> None:
        """Relaunch the dead agents, then claim and launch the tickets of `ordered`, in order, while a place is free.

        The cap and the missing cap are settled for every dead agent, a place or not: they launch nothing.
        """
        by_number = {item["number"]: item for item in items if isinstance(item.get("number"), int)}
        try:
            for item in sorted((found for found in claimed if isinstance(found.get("number"), int)), key=lambda found: int(found["number"])):
                relaunch = self.review(item)
                if relaunch is not None and len(self.started) < free:
                    self.start(item["number"], item, relaunch)
            for found in ordered:
                if len(self.started) >= free:
                    break
                self.start(found.number, by_number[found.number], None)
        except (RuntimeError, ValueError) as error:  # a `gh` read that failed outside a claim
            raise Failure(f"gh en échec : {error}") from error


def tick(project: Path, run: Runner, launch: Launcher, stop: Stopper) -> int:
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
        claimed = question_delay.gh_list(run, project, f"{ISSUES}?state=open&labels={CLAIMED}&per_page=100")
    except (RuntimeError, ValueError) as error:  # ValueError: an answer that is not JSON is a `gh` that failed
        print(f"TICK: gh en échec : {error}", file=sys.stderr)
        dispatch_trace.write("tick", project, launched=0, reason="gh")
        return GH_FAILED
    candidates = sorted((found for found in map(ready, items) if found is not None), key=lambda found: found.number)
    ordered = sla.order(candidates, rules or {}, speed)
    slots = keys.slots or 0  # a tick that reached here has read `agent-slots`
    boss = Dispatcher(project, config, keys, run, launch, stop)
    free = max(slots - agent_lock.occupied(boss.root), 0)
    code, reason = DONE, None
    try:
        boss.run(ordered, items, claimed, free)
    except Failure as failure:
        print(f"TICK: {failure}", file=sys.stderr)
        code, reason = GH_FAILED, failure.reason
    except agent_identity.IdentityError as error:
        print(f"TICK: identité illisible : {error}", file=sys.stderr)
        code = UNREADABLE
    print(f"TICK: tickets prêts : {len(ordered)}, places libres : {free}, agents lancés : {len(boss.started)}")
    print("SELECTION: " + (", ".join(f"#{number}" for number in boss.started) or "aucune"))
    dispatch_trace.write("tick", project, ready=len(ordered), free=free, launched=len(boss.started), reason=reason)
    return code


def main(argv: list[str] | None = None, run: Runner | None = None, launch: Launcher | None = None, stop: Stopper | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("tick", help="claim and launch what the free places take, and write the trace line").add_argument("projet", type=Path)
    args = parser.parse_args(argv)
    return tick(args.projet, run or factory_slo.run_command, launch or spawn, stop or terminate)


if __name__ == "__main__":
    sys.exit(main())
