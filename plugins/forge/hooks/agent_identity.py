"""The GitHub identity of the agents: an installation token of the project's GitHub App.

Two keys of `docs/agents/usine-gardes.md` (`usine.SENSITIVE_KEYS`, read as `origin/main` holds it)
turn it on: `agent-token-command`, a command that prints an installation token on one line, and
`agent-login`, the login the App's gestures carry. With both, a gesture that writes on GitHub is made
with a token that starts with `ghs_`; `guard_git` refuses it otherwise, and never takes the human's
token in its place. With one of them absent, nothing here refuses anything.

The module depends on nothing but the standard library: `guard_git` and the dispatcher import it.
No token is ever written, in a message, a journal or a file: a message names the command by its key.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import urllib.parse
from collections.abc import Callable, Mapping
from pathlib import Path

TOKEN_KEY = "agent-token-command"
LOGIN_KEY = "agent-login"
PREFIX = "ghs_"
# The variables `gh` reads for a token, in the order it reads them: the first one set decides.
TOKEN_VARIABLES = ("GH_TOKEN", "GITHUB_TOKEN")
# The command of `agent-token-command` signs and calls GitHub: it may take a while, never forever.
TIMEOUT_SECONDS = 30.0
# The other variables a GitHub client reads a token from: the agent has one token, the App's.
OTHER_TOKEN_VARIABLES = (
    "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GITHUB_PERSONAL_ACCESS_TOKEN",
)
# What a login may be: GitHub's own alphabet, and the `[bot]` suffix of an App. Nothing that could
# end the line of a git identity or open an address (a space, a newline, `<`, `>`).
LOGIN_FORM = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\[bot\])?")
ID_FORM = re.compile(r"[0-9]+")
# Asks `gh` for something: argv, the environment of the call, the standard output. Injected in tests.
Gh = Callable[[list[str], Mapping[str, str]], str]


class IdentityError(Exception):
    """The installation token cannot be had. The message names the key, never the command or a token."""


def is_agent_token(env: Mapping[str, str]) -> bool:
    """Whether the token `gh` would send starts with `ghs_`: `GH_TOKEN`, else `GITHUB_TOKEN`.

    Only the prefix is read, never the length or the form of the rest. A `GH_TOKEN` of the human's
    beside an installation `GITHUB_TOKEN` is what `gh` sends: it is not an agent's token.
    """
    for name in TOKEN_VARIABLES:
        if token := env.get(name, ""):
            return token.startswith(PREFIX)
    return False


def _key_problem(config: Mapping[str, list[str]]) -> str | None:
    """Why a key of the identity cannot be read (one line each, not empty), or None."""
    for key in (TOKEN_KEY, LOGIN_KEY):
        lines = config.get(key, [])
        if len(lines) != 1:
            listed = ", ".join(f"- `{key}` : `{value}`" for value in lines)
            return f"the `{key}` key takes one line, and has {len(lines)}: {listed}"
        if not lines[0].strip():
            return f"the `{key}` key has an empty value"
    return None


def asked(config: Mapping[str, list[str]]) -> bool:
    """Whether the project asks for the identity of the agents: both keys are there."""
    return bool(config.get(TOKEN_KEY)) and bool(config.get(LOGIN_KEY))


def write_refusal(config: Mapping[str, list[str]], env: Mapping[str, str], gesture: str) -> str | None:
    """Why `gesture`, a write on GitHub, is refused for the identity of the agents, or None.

    None when the project does not ask for it (a key absent) and when the environment holds an
    installation token. A key that cannot be read refuses: closed by default.
    """
    if not asked(config):
        return None
    if problem := _key_problem(config):
        return f"{problem}: `{gesture}` writes on GitHub, and the identity of the agents cannot be judged"
    if is_agent_token(env):
        return None
    login = config[LOGIN_KEY][0]
    return (
        f"`{gesture}` writes on GitHub, and a write is made under the identity of the agents"
        f" (`{LOGIN_KEY}` : `{login}`, a GitHub App): the environment of this session holds no"
        f" installation token (`GH_TOKEN` or `GITHUB_TOKEN` starting with `{PREFIX}`). Launch the agent"
        f" with the token that the command of the `{TOKEN_KEY}` key prints; the human's own token is"
        f" never taken in its place"
    )


def mcp_refusal(config: Mapping[str, list[str]], tool: str) -> str | None:
    """Why a write by the MCP GitHub tool `tool` is refused for the identity of the agents, or None.

    The MCP server holds its own token, which no check of the environment covers: with both keys
    there, such a write is refused whatever the token, and the agents write by `gh`.
    """
    if not asked(config):
        return None
    if problem := _key_problem(config):
        return f"{problem}: `{tool}` writes on GitHub, and the identity of the agents cannot be judged"
    return (
        f"`{tool}` writes on GitHub through the token of its MCP server, which cannot be the identity of"
        f" the agents (`{LOGIN_KEY}` : `{config[LOGIN_KEY][0]}`): write by `gh`, under the installation"
        f" token that the `{TOKEN_KEY}` key gives"
    )


def token_command(config: Mapping[str, list[str]]) -> str:
    """The command of the `agent-token-command` key: one line, not empty, or `IdentityError`."""
    lines = config.get(TOKEN_KEY, [])
    if len(lines) != 1 or not lines[0].strip():
        raise IdentityError(f"the `{TOKEN_KEY}` key takes one non-empty line, and has {len(lines)}")
    return lines[0]


def fresh_token(command: str, timeout: float = TIMEOUT_SECONDS) -> str:
    """The installation token that `command` prints, or `IdentityError`: no agent is launched without it.

    The command runs in the shell (it is the project's, read on `origin/main`), with no input; it exits 0
    and prints one line that starts with `ghs_`. Its output and its text are never put in an error: a
    failure names the key and what went wrong, and the human's token is never taken in its place.
    """
    try:
        done = subprocess.run(  # noqa: S602 - the project's own command, a protected key
            command,
            shell=True,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise IdentityError(f"the command of the `{TOKEN_KEY}` key timed out after {timeout:g} s") from None
    except OSError:
        raise IdentityError(f"the command of the `{TOKEN_KEY}` key could not be started") from None
    if done.returncode != 0:
        raise IdentityError(f"the command of the `{TOKEN_KEY}` key failed (exit {done.returncode})")
    lines = [line.strip() for line in done.stdout.splitlines() if line.strip()]
    if not lines:
        raise IdentityError(f"the command of the `{TOKEN_KEY}` key printed no token")
    if len(lines) > 1:
        raise IdentityError(f"the command of the `{TOKEN_KEY}` key printed more than one line")
    if not lines[0].startswith(PREFIX):
        raise IdentityError(f"the command of the `{TOKEN_KEY}` key printed a token that does not start with `{PREFIX}`")
    return lines[0]


def git_identity(login: str, user_id: str) -> dict[str, str]:
    """The git identity of the App, as the environment of an agent carries it, or `IdentityError`.

    The name is the login, the address is `<id>+<login>@users.noreply.github.com`: the form GitHub
    accepts on a push when an account hides its email, and the one that attributes a commit to the
    App. It is in the environment (`GIT_AUTHOR_*`, `GIT_COMMITTER_*`) and never in a `git config`,
    which every worktree shares. The login and the id are checked: neither may break the address.
    """
    if not LOGIN_FORM.fullmatch(login):
        raise IdentityError(f"the `{LOGIN_KEY}` key does not hold a login that an address can carry")
    if not ID_FORM.fullmatch(user_id):
        raise IdentityError(f"the numeric id of the `{LOGIN_KEY}` account is not a number")
    email = f"{user_id}+{login}@users.noreply.github.com"
    return {
        "GIT_AUTHOR_NAME": login, "GIT_AUTHOR_EMAIL": email,
        "GIT_COMMITTER_NAME": login, "GIT_COMMITTER_EMAIL": email,
    }


def _run_gh(argv: list[str], env: Mapping[str, str]) -> str:
    done = subprocess.run(  # noqa: S603 - a fixed `gh` call, the login is encoded
        argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TIMEOUT_SECONDS,
        env=dict(env), check=True,
    )
    return done.stdout


def lookup_user_id(login: str, token: str, run: Gh = _run_gh) -> str:
    """The numeric id of the App's account, which the `noreply` address needs, or `IdentityError`.

    One read of `users/<login>` under the installation token. The token is passed to the call by its
    environment, and the call is not given the rest of the agent's: the error names the key, never the
    token nor what `gh` printed.
    """
    argv = ["gh", "api", f"users/{urllib.parse.quote(login, safe='')}", "--jq", ".id"]
    try:
        answer = run(argv, {"GH_TOKEN": token, "PATH": os.environ.get("PATH", "")})
    except (OSError, subprocess.SubprocessError):
        raise IdentityError(f"the id of the `{LOGIN_KEY}` account could not be read from GitHub") from None
    if not ID_FORM.fullmatch(answer.strip()):
        raise IdentityError(f"GitHub did not answer a numeric id for the `{LOGIN_KEY}` account")
    return answer.strip()


def env_file(config: Mapping[str, list[str]], project: Path, timeout: float = TIMEOUT_SECONDS) -> str:
    """The text of the `CLAUDE_ENV_FILE` of an agent: a fresh `GH_TOKEN` before each `Bash` command.

    An installation token lives 60 minutes, and Claude Code runs this file ahead of each `Bash` command.
    The file asks the command of `agent-token-command` for a token (in `project`, bounded by `timeout`
    where `timeout(1)` exists) and exports it only when the command exits 0 and prints one line that
    starts with `ghs_`. Otherwise `GH_TOKEN` stays what it was, the token of the launch: the gesture
    fails on an expired token, and the human's token is never reached for. The other GitHub token
    variables are unset. The text holds the command, never a token, and the file says nothing.
    """
    command = token_command(config)
    inner = shlex.quote(f"cd {shlex.quote(str(project))} && {command}")
    limit = shlex.quote(f"{timeout:g}")
    others = " ".join(OTHER_TOKEN_VARIABLES)
    return (
        f"# forge, agent_identity.env_file: a fresh GH_TOKEN from the `{TOKEN_KEY}` key before each command.\n"
        f"# The file holds the command and never a token.\n"
        f"__forge_limit=\n"
        f"if command -v timeout >/dev/null 2>&1; then __forge_limit='timeout '{limit}; fi\n"
        f'if __forge_token="$($__forge_limit sh -c {inner} </dev/null 2>/dev/null)"; then\n'
        f'  case "$__forge_token" in\n'
        f"    *[[:space:]]*) ;;\n"
        f'    {PREFIX}?*) export GH_TOKEN="$__forge_token" ;;\n'
        f"  esac\n"
        f"fi\n"
        f"unset __forge_token __forge_limit {others}\n"
    )


def agent_env(
    config: Mapping[str, list[str]],
    base: Mapping[str, str],
    *,
    env_path: Path,
    project: Path,
    token: Callable[[str], str] = fresh_token,
    user_id: Callable[[str, str], str] = lookup_user_id,
) -> dict[str, str]:
    """The environment of an agent launched under the identity of the App, or `IdentityError`.

    The dispatcher calls it with the environment it would give the agent (`base`, left unchanged) and
    launches the agent with what it returns. `GH_TOKEN` is the installation token that the command of
    `agent-token-command` printed, and every other GitHub token variable of `base` is gone: the human's
    token never reaches an agent. `GIT_AUTHOR_*` and `GIT_COMMITTER_*` are the identity of the App
    (`git_identity`, its numeric id read under the new token). `CLAUDE_ENV_FILE` names the file written
    at `env_path` (mode 0600), which renews the token before each `Bash` command (`env_file`).

    A key that cannot be read, a command that fails, an id that cannot be read: `IdentityError`, and no
    file is written. The caller launches no agent, and does not fall back to the human's token.
    """
    if problem := _key_problem(config):
        raise IdentityError(problem)
    login = config[LOGIN_KEY][0]
    fresh = token(token_command(config))
    identity = git_identity(login, user_id(login, fresh))
    text = env_file(config, project)
    kept = {name: value for name, value in base.items() if name not in (*TOKEN_VARIABLES, *OTHER_TOKEN_VARIABLES)}
    descriptor = os.open(env_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(env_path, 0o600)
    return {**kept, "GH_TOKEN": fresh, **identity, "CLAUDE_ENV_FILE": str(env_path)}
