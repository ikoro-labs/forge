"""`merge_grant.py <projet> <pr>` : un clic vérifié devient le statut de la clé `merge-grant`, puis la fusion.

Dans l'ordre : les clés (`guard_git.grant_keys`, lues sur `origin/main`) ; le jeton d'installation de
`agent-token-command`, que portent la commande du clic et chaque appel à GitHub, jamais celui de
l'humain ; la PR ouverte, sous un chemin de `protected-path` ; le dernier verdict de `forge:qc` posté
par `agent-login`, un ACCEPT de la tête ; la commande du clic pour cette PR et cette tête (code 0 : le
clic est là ; 1 : il n'y est pas ; autre code ou pas de réponse : rien n'est prouvé) ; le statut
`success` sur la tête ; la fusion de cette tête par `merge-method`, si `guard_git` la laisse à un agent.

Une ligne en sortie : `GRANTED`, `WAITING : ...`, `NOT RUN : ...` (code 1) ou `sans objet ...`. Ni un
jeton, ni la commande du clic, ni ce qu'elle écrit n'y figure, ni dans la trace (`dispatch_trace`,
événement `merge-grant`). Sans la clé `merge-grant`, la fusion d'une PR protégée reste à l'humain.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))

import dispatch_trace  # noqa: E402  the trace of the dispatcher, on the path set above
import guard_git  # noqa: E402  the keys of the grant, and the rules a merge of this run passes
from agent_identity import OTHER_TOKEN_VARIABLES, TOKEN_VARIABLES, IdentityError, fresh_token  # noqa: E402  the App's token, a hook too
from output_check import extra_keys  # noqa: E402  the keys a project adds to a verdict
from parse_output import OutputError, parse_verdict  # noqa: E402  the reader of a verdict, after the hooks on the path
from usine import load_checked  # noqa: E402  the keys of the project, a hook too
from utf8_stdio import use_utf8  # noqa: E402  UTF-8 output, a hook too

SANS_OBJET = "sans objet"
GRANTED = "GRANTED"
WAITING = "WAITING"
NOT_RUN = "NOT RUN"
USAGE = "usage: merge_grant.py <projet> <pr>\n"
CLICK_TIMEOUT_SECONDS = 60
GH_TIMEOUT_SECONDS = 60
VERDICT_LINE = re.compile(r"^VERDICT: (?:ACCEPT|REJECT)\b", re.MULTILINE)

# Runs `gh <argv>` in the project and returns its standard output, or raises `NotRun`.
Run = Callable[[Sequence[str], Path], str]


class Outcome(NamedTuple):
    """`word` : `GRANTED`, `WAITING`, `NOT RUN` ou `sans objet` ; `detail` : ce qui suit sur la ligne."""

    word: str
    detail: str

    def line(self) -> str:
        return f"{self.word} {self.detail}"


class NotRun(Exception):
    """The run cannot conclude. The message follows `NOT RUN : `."""


def run_gh(argv: Sequence[str], project: Path) -> str:
    """The output of `gh <argv>` run in the project. Nothing that `gh` writes goes into the error."""
    gh = shutil.which("gh")
    if gh is None:
        raise NotRun("`gh` est introuvable")
    try:
        done = subprocess.run(  # noqa: S603 - `gh` resolved by shutil.which, arguments built here
            [gh, *argv], cwd=project, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8",
            errors="replace", timeout=GH_TIMEOUT_SECONDS, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        raise NotRun(f"`gh {' '.join(argv[:2])}` a échoué") from None
    return done.stdout


@contextmanager
def _agent_token(token: str) -> Iterator[None]:
    """While the block runs, `gh`, the readers of `guard_git` and the click command hold `token` alone."""
    names = (*TOKEN_VARIABLES, *OTHER_TOKEN_VARIABLES)
    before = {name: os.environ.pop(name) for name in names if name in os.environ}
    os.environ["GH_TOKEN"] = token
    try:
        yield
    finally:
        del os.environ["GH_TOKEN"]
        os.environ.update(before)


def _open_head(project: Path, pr: str, run: Run) -> str:
    """The head of the PR, which must be open."""
    answer = run(["pr", "view", pr, "--json", "state,headRefOid"], project)
    try:
        document = json.loads(answer)
        state, head = document["state"], str(document["headRefOid"])
    except (ValueError, KeyError, TypeError):
        raise NotRun(f"la PR #{pr} est illisible") from None
    if state != "OPEN":
        raise NotRun(f"la PR #{pr} n'est pas ouverte")
    if not guard_git.SHA.fullmatch(head):
        raise NotRun(f"la tête de la PR #{pr} est illisible")
    return head


def _touches_protected(project: Path, pr: str, prefixes: list[str]) -> bool:
    target = (pr, None, None)
    paths = guard_git.changed_files_via_gh(str(project))(*target)
    if paths is None:
        raise NotRun(f"la liste des fichiers de la PR #{pr} est illisible")
    return guard_git.protected_refusal(prefixes, lambda *_: paths, target) is not None


def _comments(project: Path, pr: str, run: Run) -> list[tuple[str, str]]:
    """The login and body of each comment of the PR, oldest first, every page."""
    try:
        text = run(["api", "--paginate", f"repos/{{owner}}/{{repo}}/issues/{pr}/comments"], project).strip()
        found: list[Any] = []
        # `--paginate` writes one JSON list per page, end to end in some versions of `gh`.
        while text:
            page, end = json.JSONDecoder().raw_decode(text)
            found += page
            text = text[end:].lstrip()
        return [(str((entry["user"] or {}).get("login")), str(entry["body"])) for entry in found]
    except (NotRun, ValueError, KeyError, TypeError, AttributeError):
        raise NotRun(f"les commentaires de la PR #{pr} sont illisibles") from None


def _require_accept(comments: list[tuple[str, str]], pr: str, head: str, login: str, extra: tuple[str, ...]) -> None:
    """The last verdict that `login` posted on the PR must be an ACCEPT of `forge:qc` for `head`."""
    verdicts = [body for author, body in comments if author == login and VERDICT_LINE.search(body)]
    if not verdicts:
        raise NotRun(f"aucun verdict de forge:qc posté par `{login}` sur la PR #{pr}")
    try:
        verdict = parse_verdict(verdicts[-1], extra)
    except OutputError:
        raise NotRun(f"le dernier verdict de forge:qc sur la PR #{pr} est illisible") from None
    if verdict["VERDICT"] != "ACCEPT" or not head.startswith(str(verdict["HEAD"]).lower()):
        raise NotRun(f"le dernier verdict de forge:qc sur la PR #{pr} n'est pas un ACCEPT de la tête {head}")


def _click_exit(command: str, project: Path) -> int:
    """The exit code of the click command. Nothing it writes is read."""
    try:
        process = subprocess.Popen(  # noqa: S602 - the project's own command, a protected key
            command, shell=True, cwd=project, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True,
        )
    except OSError:
        raise NotRun(f"la commande de `{guard_git.GRANT_KEY}` n'a pas pu être lancée") from None
    try:
        return process.wait(CLICK_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        # The shell and what it started, where the system has process groups; the shell alone elsewhere.
        if sys.platform == "win32":
            process.kill()
        else:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        raise NotRun(
            f"la commande de `{guard_git.GRANT_KEY}` n'a pas répondu en {CLICK_TIMEOUT_SECONDS} s"
        ) from None


def _post_status(project: Path, head: str, keys: guard_git.GrantKeys, run: Run) -> None:
    """`success` of the key's context on `head`, under `agent-login`, unless the head already bears it."""
    if guard_git.status_granted(run(["api", guard_git.statuses_path(head)], project), keys):
        return
    fields = ("state=success", f"context={keys.context}", "description=Clic vérifié (forge, clé merge-grant)")
    argv = ["api", "-X", "POST", f"repos/{{owner}}/{{repo}}/statuses/{head}"]
    answer = run([*argv, *(word for field in fields for word in ("-f", field))], project)
    # `guard_git` counts the status of `agent-login` only: another poster would leave the merge refused.
    if not guard_git.status_granted(f"[{answer}]", keys):
        raise NotRun(
            f"le statut posé ne porte pas le compte `{keys.login}` de la clé `agent-login`,"
            " la fusion n'est pas faite"
        )


def _merge(project: Path, pr: str, head: str, config: dict[str, list[str]], run: Run) -> None:
    """Merge `head` and no other by `merge-method`, if `guard_git` lets an agent run that command.

    The head branch stays: deleting it would close a PR stacked on it.
    """
    methods = config.get(guard_git.METHOD_KEY, [])
    if len(methods) != 1 or methods[0] not in guard_git.MERGE_METHODS:
        raise NotRun(f"la clé `{guard_git.METHOD_KEY}` ne nomme pas une méthode")
    argv = ["pr", "merge", pr, f"--{methods[0]}", "--match-head-commit", head]
    if methods[0] != "rebase":
        argv += ["--body", f"Fusion sur un clic vérifié (clé merge-grant) de la tête {head}."]
    refused = guard_git.command_refusal(shlex.join(["gh", *argv]), project, str(project), config)
    if refused is not None:
        raise NotRun(refused)
    run(argv, project)


def grant(project: Path, pr: str, run: Run = run_gh) -> Outcome:
    """What a pass over PR number `pr` of the project gives; it changes nothing without a proven click."""
    keys = guard_git.grant_keys(project)
    if keys is None:
        return Outcome(SANS_OBJET, f"(clé `{guard_git.GRANT_KEY}` absente)")
    if not (pr.isascii() and pr.isdigit()):
        return Outcome(NOT_RUN, ": le numéro de la PR est un entier")
    config = load_checked(project).config
    head: str | None = None
    try:
        if isinstance(keys, str):
            raise NotRun(keys)
        prefixes = config.get(guard_git.PROTECTED_KEY, [])
        if not prefixes:
            return Outcome(SANS_OBJET, f"(clé `{guard_git.PROTECTED_KEY}` absente)")
        with _agent_token(fresh_token(keys.token_command)):
            head = _open_head(project, pr, run)
            if not _touches_protected(project, pr, prefixes):
                return Outcome(
                    SANS_OBJET, f": aucun fichier de la PR #{pr} sous un chemin de la clé `{guard_git.PROTECTED_KEY}`"
                )
            comments = _comments(project, pr, run)
            _require_accept(comments, pr, head, keys.login, extra_keys("verdict", config))
            command = keys.command.replace("{pr}", pr).replace("{sha}", head)
            code = _click_exit(command, project)
            if code == 1:
                outcome = Outcome(WAITING, f": aucun clic pour la tête {head} de la PR #{pr}")
            elif code != 0:
                raise NotRun(f"la commande de `{guard_git.GRANT_KEY}` a fini en code {code}")
            else:
                _post_status(project, head, keys, run)
                try:
                    _merge(project, pr, head, config, run)
                except NotRun as error:
                    raise NotRun(f"statut posé, fusion non faite : {error}") from None
                outcome = Outcome(GRANTED, f": statut `{keys.context}` posé sur {head}, PR #{pr} fusionnée")
    except IdentityError as error:
        outcome = Outcome(NOT_RUN, f": pas de jeton d'installation, {error}")
    except NotRun as error:
        outcome = Outcome(NOT_RUN, f": {error}")
    dispatch_trace.write("merge-grant", project, pr=int(pr), sha=head, outcome=outcome.word)
    return outcome


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write(USAGE)
        return 2
    outcome = grant(Path(argv[0]).resolve(), argv[1])
    print(outcome.line())
    return 1 if outcome.word == NOT_RUN else 0


if __name__ == "__main__":
    use_utf8()
    raise SystemExit(main(sys.argv[1:]))
