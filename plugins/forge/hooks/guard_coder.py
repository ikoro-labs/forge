"""PreToolUse hook of the `forge:coder` agent: the acts that belong to the orchestrator.

Plugin hooks run for every agent, so this one first reads `agent_type` and lets any other
agent through. For the coder, it refuses, with the reason on stderr and exit code 2:

- `gh pr merge` and `gh pr review`: qc judges and merges, through two agents the coder cannot
  launch; `scripts/merge_grant.py`, which merges too, is refused the same way: a command that names
  it is refused unless its raw text is a recognized simple read (`may_run_merge_grant`);
- `gh issue close` and `gh issue edit`: the ticket's state, labels and assignees are
  `/forge:feature-build`'s, which is how it tells its claim from a human's (`agent-claimed`);
- the qc skill, under its plugin name `forge:qc` as under a bare `qc`, which the coder would
  otherwise run as the last step of opening a PR; and the end-to-end review skill
  (`forge:feature-review`, bare or prefixed), which reviews a feature the coder wrote;
- a test suite run without the bounded launcher: `python -m unittest`, `pytest`, a line of the
  project's `ci-replay` or `red-replay` keys (a `{name}` in a line matches any word) unless it
  is a lint or a validation (`ruff`, `mypy`, `claude plugin validate`...). `scripts/bounded_run.py --`
  in front of the command is what clears it, and the refusal gives that form. A command is read
  from where it starts (`uv run pytest`, `timeout 900 pytest`, `python -m pytest`), so `pip
  install pytest` or `grep pytest` run no suite;
- `git push` with `-u`, `--set-upstream`, `-f`, `--force` or `--force-with-lease`, and `git config`
  in write mode: the first writes, and the others rewrite, the configuration or the history shared
  by every worktree of the repository;
- `git rebase`, `git pull --rebase` (also set by `git -c pull.rebase=true`): the coder merges the
  base, a rebase rewrites a branch that a review and another worktree share;
- `git add` of the whole tree (`-A`, `--all`, `.`, `:/`) and `git commit -a`: the worktree can hold
  what the coder did not write;
- a write (Edit, Write, MultiEdit, NotebookEdit) or a git command whose directory is not under the
  coder's own worktree, read from the event's `cwd`. A `cwd` that is not a linked worktree
  (`git rev-parse --git-dir` equal to `--git-common-dir`) is a coder launched without isolation,
  and is refused from its first write.

The command is parsed with `guard_git`'s splitter, which reads a backslash as an escape, as Bash
does; from a `PowerShell` call, where it escapes nothing, the backslashes become slashes first so
that a Windows path stays whole. A commit message that says
`gh pr merge` is data, and the reserved words of the shell (`if`, `then`, `time`, `!`...) and the
script of a `bash -c` do not hide the command they run, nor do the words after a `--` (an outside tool's
rewrite of the command, `node /x/tool shrink -- gh pr merge 5`), judged as a command too; a suite stays
free after `bounded_run.py --`. As there, this guards against an accident, not against intent: a wrapper
(`env gh`, `gh.exe`) or `gh api` on the same endpoint is intent and is left alone.
An event the hook cannot read is refused, and `hooks.json` turns any crash into a refusal.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import sys
from collections.abc import Callable, Mapping
from itertools import pairwise
from pathlib import Path

from guard_git import (
    UNKNOWN,
    _commands,
    _directory_of,
    _forces,
    _moved,
    _run,
    _subcommand_and_args,
    after_keywords,
    gh_act,
    looked_through,
    native_directory,
    segments,
    verb_of,
    with_behind_dashes,
)
from guard_infra import behind_dashes
from refusal_journal import record
from usine import load, project_root
from utf8_stdio import use_utf8

CODER = "forge:coder"
REFUSED_GH = {
    ("pr", "merge"): "`gh pr merge`: qc merges, once its two agents have judged the PR",
    ("pr", "review"): "`gh pr review`: qc judges, never the agent that coded the PR",
    ("issue", "close"): "`gh issue close`: the ticket's state is the orchestrator's",
    ("issue", "edit"): "`gh issue edit`: the ticket's labels and assignees are the orchestrator's",
}
QC_SKILLS = frozenset({"qc", "forge:qc"})
REFUSED_SKILL = (
    "the qc skill: the coder cannot launch qc-gate and qc-conf, so it would judge and merge its"
    " own PR alone; the orchestrator runs qc"
)
REVIEW_SKILLS = frozenset({"feature-review", "forge:feature-review"})
REFUSED_REVIEW = (
    "the end-to-end review skill: the agent that coded a feature does not review it; the"
    " orchestrator runs the review with a judge that did not write the code"
)

BOUNDED_RUN = "bounded_run.py"
# The script that merges a protected PR on a verified click: `forge:qc` runs it, no guarded agent.
# A word names it as a file (`merge_grant.py`, `x/merge_grant.pyc`) or as a module (`merge_grant`,
# `-mmerge_grant`, `scripts.merge_grant`); `test_merge_grant.py` is another file.
GRANT_NAME = re.compile(r"(?:^|[/\\=.:]|^-[a-z]*m)merge_grant(?![a-z0-9_])")
GRANT_WORD_SPLIT = re.compile(r"[\s;&|()<>'\"`${},]+")
REFUSED_GRANT = (
    "`merge_grant.py` merges: forge:qc runs it, never the coder, whose own PR it could merge, nor a"
    " judge, which never writes to GitHub; a command that names it must be a recognized simple read"
)
# The programs that start a suite on their own, the modules `-m` starts, and the programs that only
# launch another one (`uv run pytest`, `timeout 900 pytest`, `python -m unittest`).
SUITE_PROGRAMS = frozenset({"pytest", "py.test"})
SUITE_MODULES = frozenset({"unittest", "pytest"})
LAUNCHERS = frozenset(
    {"uv", "uvx", "poetry", "pipenv", "pdm", "hatch", "pipx", "npx", "env", "timeout", "nice", "ionice"}
    | {"nohup", "py"}
)
PYTHON = re.compile(r"python[\d.]*")
# What puts a program's name after it without running it: `uv add pytest`, `uv run --with pytest`.
NOT_A_RUN = frozenset({"install", "add", "remove", "uninstall", "sync", "lock", "pip", "show", "freeze"})
VALUE_OPTIONS = frozenset({"--with", "--from", "-w", "--with-requirements", "--package", "--python", "-p"})
# A line of `ci-replay` that runs one of these is a lint or a validation, not a suite.
CHECKS = frozenset(
    {"ruff", "mypy", "pyright", "flake8", "pylint", "black", "isort", "eslint", "prettier", "tsc"}
    | {"biome", "claude"}
)
# Only these literal, simple command forms are treated as reads of a named grant script.
# A shell operator or expansion makes the whole command unproven, even if its first word is a reader.
GRANT_SHELL_SYNTAX = re.compile(r"[$`<>&;(){}\[\]*?!#\\\n\r]")
GRANT_FILE_READERS = frozenset({"cat", "head", "tail", "wc", "grep", "egrep", "fgrep", "ls", "diff", "cmp", "nl"})
GRANT_GIT_READS = frozenset({"diff", "show", "log", "grep", "status", "ls-files", "ls-tree", "cat-file"})
GRANT_GH_READS = frozenset({("pr", "diff"), ("pr", "view"), ("pr", "checks"), ("issue", "view")})
PLACEHOLDER = re.compile(r"\{[^}]*\}")
SUITE_KEYS = ("ci-replay", "red-replay")
BOUNDED_FORM = (
    "`{shown}` runs a test suite without the bound: run it as"
    ' `uv run --no-project --quiet python "{script}" -- <the command>`, which reads `run-limits`'
    " and `run-budget` of `docs/agents/usine.md` (a bare suite can empty the memory of the post)"
)

WRITE_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
CONFIG_READS = frozenset(
    {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "--get-color", "--get-colorbool"}
    | {"-l", "--list", "--show-origin", "--show-scope", "--name-only"}
)
CONFIG_WRITES = frozenset(
    {"--add", "--unset", "--unset-all", "--replace-all", "--rename-section", "--remove-section"}
    | {"-e", "--edit", "--set"}
)
# What `git add` and `git commit -a` take as the whole tree: a pathspec for the root (`.`, `./`,
# `:/`), whatever the directory.
ROOT_PATHSPEC = re.compile(r"(?:\./*)+|:/(?:\./*)*")
WHOLE_TREE = (
    "stage by path: `git add -A`, `--all`, `.`, `:/` and `git commit -a` take the whole tree,"
    " which can hold what the coder did not write"
)
REBASE = "`git {}`: merge the base instead, a rebase rewrites the PR's branch"
# `git commit`'s options and short letters that take a value, which an `a` inside is not `-a`.
COMMIT_VALUE_OPTIONS = frozenset({"--message", "--file", "--author", "--template", "--reuse-message"})
COMMIT_VALUE_LETTERS = "mFCct"
COMMIT_GLUED_LETTERS = "Su"
# `git pull`'s short options that take the rest of the word as their value, and the values git
# reads as false for `--rebase=<value>`.
PULL_VALUE_LETTERS = "sXojS"
PULL_FALSE = frozenset({"", "false", "no", "off", "0"})
NO_ISOLATION = (
    "the coder was launched without isolation: its directory is not a linked worktree, so it"
    " would write in the main copy; the orchestrator launches it with `isolation: worktree`"
)

# The coder's worktree from the event's directory: (root, None), or (None, why it has none).
Worktree = Callable[[str | None], tuple[str | None, str | None]]


def linked_worktree(cwd: str | None) -> tuple[str | None, str | None]:
    """The top of the linked worktree `cwd` is in, or why it is not in one."""
    program = shutil.which("git")
    if cwd is None or program is None:
        return None, "the hook could not read the coder's directory or find git"
    done = _run(
        [
            program,
            "rev-parse",
            "--path-format=absolute",
            "--git-dir",
            "--git-common-dir",
            "--show-toplevel",
        ],
        native_directory(cwd),
    )
    lines = done.stdout.splitlines() if done is not None and done.returncode == 0 else []
    if len(lines) != 3:
        return None, f"the coder's directory ({cwd}) is not in a git working tree"
    own_dir, common_dir, top = lines
    if _real(own_dir) == _real(common_dir):
        return None, NO_ISOLATION
    return top, None


def _real(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def _under(path: str, root: str) -> bool:
    here, top = _real(path), _real(root)
    return here == top or here.startswith(top.rstrip(os.sep) + os.sep)


def _outside(path: str, root: str, what: str) -> str | None:
    if _under(path, root):
        return None
    return f"{what} ({path}) is outside the coder's worktree ({root}): it works in its own"


def _config_writes(args: list[str]) -> bool:
    if any(arg in CONFIG_WRITES for arg in args):
        return True
    if any(arg in CONFIG_READS for arg in args):
        return False
    # `config <key>` reads; `config <key> <value>` writes.
    return len([arg for arg in args if not arg.startswith("-")]) >= 2


def _rebase_configured(options: list[str]) -> bool:
    """Whether the options before the subcommand set `pull.rebase` to true with `-c`."""
    for flag, setting in pairwise(options):
        name, equals, value = setting.partition("=")
        if flag == "-c" and name.lower() == "pull.rebase":
            return not equals or value.lower() not in PULL_FALSE
    return False


def _pulls_rebasing(args: list[str], configured: bool = False) -> bool:
    """Whether `git pull` rebases: `-r`, `--rebase` (or a prefix git reads as it) or `configured`.

    The last of `--rebase` and `--no-rebase` on the line wins over the configuration.
    """
    rebasing = configured
    for word in args:
        if word.startswith("--"):
            name, equals, value = word.partition("=")
            off = equals and value.lower() in PULL_FALSE
            if len(name) >= len("--reb") and "--rebase".startswith(name):
                rebasing = not off
            elif len(name) >= len("--no-reb") and "--no-rebase".startswith(name):
                rebasing = False
        elif word.startswith("-"):
            for letter in word[1:]:
                if letter == "r":
                    rebasing = True
                if letter == "r" or letter in PULL_VALUE_LETTERS:
                    break
    return rebasing


def _adds_all(word: str) -> bool:
    """`-A` alone or in a cluster, `--all` or a prefix git reads as it, a pathspec for the root."""
    if word.startswith("--"):
        name = word.partition("=")[0]
        return len(name) > 2 and "--all".startswith(name)
    return ("A" in word[1:] and word.startswith("-")) or bool(ROOT_PATHSPEC.fullmatch(word))


def _commits_all(args: list[str]) -> bool:
    """Whether `git commit` gets `-a` or `--all`, outside the values of its other options.

    A short cluster ends at its first letter that takes a value, whose value is the rest of the
    word, or the next word when the letter ends it.
    """
    skip = False
    for word in args:
        if skip:
            skip = False
            continue
        if word.startswith("--"):
            name, equals, _ = word.partition("=")
            if name == "--all":
                return True
            skip = name in COMMIT_VALUE_OPTIONS and not equals
        elif word.startswith("-"):
            for position, letter in enumerate(word[1:], start=1):
                if letter == "a":
                    return True
                if letter in COMMIT_VALUE_LETTERS + COMMIT_GLUED_LETTERS:
                    skip = letter in COMMIT_VALUE_LETTERS and position == len(word) - 1
                    break
    return False


def _act_refusal(args: list[str]) -> str | None:
    """The git acts that touch the configuration shared by every worktree, or leave the worktree."""
    sub_args = _subcommand_and_args(args)
    leading = args[: len(args) - len(sub_args)]
    if any(word.split("=")[0] in ("--git-dir", "--work-tree") for word in leading):
        return "`--git-dir` and `--work-tree` aim git away from the coder's worktree"
    if not sub_args:
        return None
    sub, rest = sub_args[0], sub_args[1:]
    if sub == "rebase":
        return REBASE.format("rebase")
    if sub == "pull" and _pulls_rebasing(rest, _rebase_configured(leading)):
        return REBASE.format("pull --rebase")
    if sub == "add" and any(_adds_all(word) for word in rest):
        return WHOLE_TREE
    if sub == "commit" and _commits_all(rest):
        return WHOLE_TREE
    if sub == "push":
        if "--set-upstream" in rest or any(
            arg.startswith("-") and not arg.startswith("--") and "u" in arg[1:] for arg in rest
        ):
            return (
                "`push -u` writes the configuration shared by every worktree:"
                " use `push origin HEAD:<branch>`"
            )
        if _forces(rest) or any(arg.split("=")[0] == "--force-with-lease" for arg in rest):
            return "force push: the coder never rewrites a pushed branch, `--force-with-lease` included"
    if sub == "config" and _config_writes(rest):
        return "`config` in write mode changes the configuration shared by every worktree"
    return None


def _program(word: str) -> str:
    """The name of a program from its word: no directory, no `.exe`."""
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name.removesuffix(".exe")


def _bounded(words: list[str]) -> bool:
    """Whether the command goes through `bounded_run.py --`."""
    names = [_program(word) for word in words]
    return BOUNDED_RUN in names and "--" in words[names.index(BOUNDED_RUN) :]


def _names_suite(words: list[str]) -> bool:
    """Whether the command starts `pytest` or `python -m unittest` (or `-m pytest`).

    A name later in the line (`pip install pytest`, `grep pytest`, `uv run --with pytest ...`) is
    data: the command is read from its start, through the launchers.
    """
    names = [_program(word) for word in words]
    if not names:
        return False
    if names[0] in SUITE_PROGRAMS:
        return True
    if names[0] not in LAUNCHERS and not PYTHON.fullmatch(names[0]):
        return False
    for index, name in enumerate(names[1:], start=1):
        named = (name in SUITE_MODULES and words[index - 1] == "-m") or (
            name in SUITE_PROGRAMS and words[index - 1] not in VALUE_OPTIONS
        )
        if named:
            # `uv add pytest` installs the suite: a subcommand before its name. After the name, a
            # word of `NOT_A_RUN` is an argument of the suite (`-k sync`) and exempts nothing.
            return not any(before in NOT_A_RUN for before in names[:index])
    return False


def _suite_lines(config: Mapping[str, list[str]] | None) -> list[list[str]]:
    """The words of each line of `ci-replay` and `red-replay` that is not a lint or a validation."""
    lines: list[list[str]] = []
    for key in SUITE_KEYS:
        for value in (config or {}).get(key, []):
            for words in segments(value):
                if words and not any(_program(word) in CHECKS for word in words):
                    lines.append(words)
    return lines


def _runs_line(words: list[str], line: list[str]) -> bool:
    """Whether `line` is in `words`, in a row; a `{name}` in the line matches any one word."""
    for start in range(len(words) - len(line) + 1):
        window = words[start : start + len(line)]
        if all(PLACEHOLDER.fullmatch(wanted) or wanted == got for wanted, got in zip(line, window)):
            return True
    return False


def _suite_refusal(command: str, config: Mapping[str, list[str]] | None) -> str | None:
    """Why a command is refused for running a suite without `bounded_run.py --`, or None."""
    lines = _suite_lines(config)
    for item in _commands(command):
        if not isinstance(item, list):
            continue
        # What follows a `--` of a command run bare is judged too; after `bounded_run.py --` it is
        # the bounded suite itself, which the form permits.
        for part in [item] if _bounded(item) else [item, *behind_dashes(item)]:
            seen = looked_through(after_keywords(part), "")
            if seen.script is not None:  # the script of a `bash -c` runs the same way
                if reason := _suite_refusal(seen.script, config):
                    return reason
                continue
            words = seen.words
            if not words or _bounded(words):
                continue
            if _names_suite(words) or any(_runs_line(words, line) for line in lines):
                script = Path(__file__).resolve().parent.parent / "scripts" / BOUNDED_RUN
                return BOUNDED_FORM.format(shown=" ".join(words)[:80], script=script.as_posix())
    return None


def may_run_merge_grant(command: str) -> bool:
    """Refuse a literal grant name unless the raw command is a recognized simple read.

    Shell syntax, assignments, launchers and unknown forms fail closed. A name assembled by the
    shell, a different file that imports the script and a renamed copy contain no literal name.
    """
    if not any(GRANT_NAME.search(word) for word in GRANT_WORD_SPLIT.split(command.lower())):
        return False
    if GRANT_SHELL_SYNTAX.search(command):
        return True
    try:
        parts = [shlex.split(part) for part in command.split("|")]
    except ValueError:
        return True
    for words in parts:
        if not words:
            return True
        program, args = words[0], words[1:]
        if any(arg.startswith(("--output", "-o", "--exec", "--pre", "--in-place")) for arg in args):
            return True
        if program in GRANT_FILE_READERS:
            continue
        if program == "git" and args and args[0] in GRANT_GIT_READS:
            if any(arg.startswith("-") and arg != "--" for arg in args[1:]):
                return True
            continue
        if program == "gh" and tuple(args[:2]) in GRANT_GH_READS:
            if any(arg.startswith("-") for arg in args[2:]):
                return True
            continue
        return True
    return False


def _git_commands(command: str, cwd: str | None, root: str | None) -> str | None:
    """Why a git command is refused: its act, or a directory outside `root` when `root` is known."""
    here = cwd
    saved: list[str | None] = []
    for item in with_behind_dashes(_commands(command)):
        if isinstance(item, str):
            if item == "(":
                saved.append(here)  # a subshell's `cd` ends with it
            else:
                here = saved.pop() if saved else cwd
            continue
        seen = looked_through(after_keywords(item), "")
        if seen.script is not None:  # the script of a `bash -c` runs from the same directory
            if reason := _git_commands(seen.script, here, root):
                return reason
            continue
        words = seen.words
        if not words:
            continue
        if words[0] == "cd":
            here = _moved(here, words[1] if len(words) > 1 else "~")
            continue
        if words[0] != "git":
            continue
        args = words[1:]
        if reason := _act_refusal(args):
            return reason
        if root is not None:
            directory = _directory_of(args, here)
            if directory is None or directory == UNKNOWN:
                return "a git command in a directory the hook cannot read: it may leave the worktree"
            where = native_directory(directory) or ""
            if reason := _outside(where, root, "the git command's directory"):
                return reason
    return None


def _runs_git(command: str) -> bool:
    for item in with_behind_dashes(_commands(command)):
        words = [w for w in item if "=" not in w or w.startswith("-")] if isinstance(item, list) else []
        if words and words[0] == "git":
            return True
    return False


def refusal(
    tool_name: str,
    tool_input: Mapping[str, object],
    cwd: str | None = None,
    worktree: Worktree | None = None,
    config: Mapping[str, list[str]] | None = None,
) -> str | None:
    """Why the coder may not make this call, or None when it may.

    `worktree` finds the coder's worktree from the event's `cwd`; without it, only the acts that
    need no directory are judged.
    """
    if tool_name == "Skill":
        skill = str(tool_input.get("skill", "")).strip().lstrip("/")
        if skill in REVIEW_SKILLS:
            return REFUSED_REVIEW
        return REFUSED_SKILL if skill in QC_SKILLS else None
    if tool_name in WRITE_TOOLS:
        if worktree is None:
            return None
        root, why = worktree(cwd)
        if root is None:
            return why
        path = tool_input.get("file_path") or tool_input.get("notebook_path")
        if not isinstance(path, str) or not path:
            return "a write without a path the hook can read"
        return _outside(path if os.path.isabs(path) else os.path.join(cwd or "", path), root, "the file")
    command = str(tool_input.get("command", ""))
    if tool_name == "PowerShell":
        # A backslash escapes nothing in PowerShell, but the POSIX splitter eats it: `C:\work\tree`
        # would reach the guard as `C:worktree`, a relative path. Slashes are read by Windows too.
        command = command.replace("\\", "/")
    for item in with_behind_dashes(_commands(command)):
        if isinstance(item, list) and (act := gh_act(item)) is not None:
            if reason := REFUSED_GH.get(act[:2]):
                return reason
    if may_run_merge_grant(command):
        return REFUSED_GRANT
    if reason := _suite_refusal(command, config):
        return reason
    root = None
    if worktree is not None and _runs_git(command):
        root, why = worktree(cwd)
        if root is None:
            return why
    return _git_commands(command, cwd, root)


# The refusals journal (`refusal_journal.py`): the name of each rule, found by a fixed phrase of the
# text this guard refuses with, never by the command. The first marker found wins.
RULES = (
    ("`gh pr merge`: qc merges", "gh-pr-merge"),
    ("`merge_grant.py` merges", "merge-grant-run"),
    ("`gh pr review`: qc judges", "gh-pr-review"),
    ("`gh issue close`", "gh-issue-close"),
    ("`gh issue edit`", "gh-issue-edit"),
    ("the qc skill", "skill-qc"),
    ("the end-to-end review skill", "skill-feature-review"),
    ("runs a test suite without the bound", "suite-unbounded"),
    ("`push -u` writes the configuration", "push-upstream"),
    ("force push: the coder never rewrites", "force-push"),
    ("`config` in write mode", "config-write"),
    ("aim git away from the coder's worktree", "git-dir"),
    ("merge the base instead", "rebase"),
    (WHOLE_TREE, "add-whole-tree"),
    (NO_ISOLATION, "no-isolation"),
    ("is outside the coder's worktree", "outside-worktree"),
    ("a write without a path", "write-without-path"),
    ("a git command in a directory the hook cannot read", "directory-unreadable"),
    ("is not in a git working tree", "not-a-worktree"),
    ("the hook could not read", "unreadable-event"),
)


def _verb(event: object, tool_input: object) -> str:
    """The shell command's verb (`git push`), or the tool's name (`Write`, `Skill`)."""
    tool = str(event.get("tool_name", "")) if isinstance(event, dict) else ""
    if tool in ("Bash", "PowerShell") and isinstance(tool_input, dict):
        return verb_of(str(tool_input.get("command", "")))
    return tool or "other"


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        event = None
    tool_input = event.get("tool_input") if isinstance(event, dict) else None
    if not isinstance(event, dict) or not isinstance(tool_input, dict):
        # Fail closed: an event this hook cannot read is a call it cannot clear.
        reason: str | None = "the hook could not read the tool call it was given"
    elif event.get("agent_type") != CODER:
        return 0
    else:
        cwd = event.get("cwd")
        reason = refusal(
            str(event.get("tool_name", "")),
            tool_input,
            cwd if isinstance(cwd, str) else None,
            linked_worktree,
            load(project_root(event)),
        )
    if reason is None:
        return 0
    record("guard_coder", reason, RULES, event, lambda: _verb(event, tool_input))
    sys.stderr.write(f"Blocked by the coder's guard (forge plugin): {reason}.\n")
    return 2


if __name__ == "__main__":
    use_utf8()
    raise SystemExit(main())
