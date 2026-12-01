"""A throwaway project and a fake GitHub for the tests of the merge grant (ticket #402).

`gh` is the boundary: `shutil.which("gh")` answers the interpreter running this suite, which then runs
the script `pr` or `api` of the project's folder. Both read and write one JSON file, the state of the
PR on GitHub, and log each call with the token it was given. The command of the key `agent-token-command`
and the click command of `merge-grant` are real processes too. The `main` of GitHub is `state["main"]`,
served as a tarball: at first the files of the project's `origin/main`. Nothing here reaches GitHub, and `HOME`
is a temporary folder (`test_usine_guard_file.project`).
"""

import json
import os
import shutil
import sys
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest import mock

import support  # noqa: F401  met les hooks et les scripts sur le chemin d'import
from test_usine_guard_file import GUARD_PATH, USINE, entry, project

HEAD = "a1" * 20
NEW_HEAD = "b2" * 20
AGENT = "forge-agents[bot]"
APP_TOKEN = "ghs_" + "t" * 20
HUMAN_TOKEN = "ghp_" + "h" * 20
CONTEXT = "human-click"
OUTPUT_MARKER = "CLICK-OUTPUT-MARKER"
PROTECTED_FILE = "plugins/app/hooks/guard_pay.py"

COMMON = """
import io, json, os, sys, tarfile
from pathlib import Path
folder = Path({folder!r})
state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
def log(program, args):
    others = [name for name in ("GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_PERSONAL_ACCESS_TOKEN") if name in os.environ]
    line = {{"program": program, "args": args, "token": os.environ.get("GH_TOKEN"), "others": others}}
    with (folder / "calls.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(line) + "\\n")
def save():
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
"""

PR = """
args = sys.argv[1:]
log("pr", args)
if "pr" in state["down"]:
    sys.exit(1)
if args[0] == "view":
    document = {
        "state": state["state"], "headRefOid": state["head"], "body": state["body"],
        "url": "https://github.com/acme/shop/pull/12",
        "files": [{"path": path} for path in state["files"]], "commits": [],
    }
    if "--jq" in args:
        print(document["body"])
    else:
        print(json.dumps({name: document[name] for name in args[args.index("--json") + 1].split(",")}))
elif args[0] == "checks":
    sys.exit(state["checks_exit"])
elif args[0] == "merge":
    if args[args.index("--match-head-commit") + 1] != state["head"] or state["merge_exit"]:
        sys.exit(state["merge_exit"] or 1)
    state["merged"] = args
    state["state"] = "MERGED"
    save()
"""

API = """
args = sys.argv[1:]
log("api", args)
endpoint = next(word for word in args if word.startswith("repos/"))
path = endpoint.split("?")[0]
fields = dict(args[i + 1].split("=", 1) for i, word in enumerate(args) if word == "-f")
if any(part in path for part in state["down"]):
    sys.exit(1)
if "/tarball/" in path:
    # The branch `main` as GitHub holds it: a gzipped tar under one top folder.
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w:gz") as archive:
        for name, text in state["main"].items():
            data = text.encode("utf-8")
            member = tarfile.TarInfo("acme-shop-0000000/" + name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
elif "/commits/" in path and path.endswith("/statuses"):
    sha = path.split("/")[-2]
    print(json.dumps([status for status in reversed(state["statuses"]) if status["sha"] == sha]))
elif "/statuses/" in path:
    status = {
        "sha": path.split("/")[-1], "state": fields["state"], "context": fields["context"],
        "creator": {"login": state["poster"]},
    }
    state["statuses"].append(status)
    save()
    print(json.dumps(status))
elif path.endswith("/comments"):
    # `--paginate` as some versions of `gh` write it: one list per page, end to end. Here a page is one
    # comment, and without the option only the first page comes.
    pages = [[each] for each in state["comments"]] or [[]]
    print("".join(json.dumps(page) for page in (pages if "--paginate" in args else pages[:1])))
else:
    sys.exit(1)
"""

TOKEN = """
print({token!r})
"""

# The click command: it exits 0 for the couples of PR and head the human clicked, 1 otherwise, or as
# `click_exit` says. It is noisy, to show that nothing it writes is copied.
CLICK = """
import time
log("click", sys.argv[1:])
print({marker!r}, flush=True)
sys.stderr.write({marker!r})
if state["click_exit"] == "sleep":
    time.sleep(20)
elif state["click_exit"] is not None:
    sys.exit(state["click_exit"])
sys.exit(0 if sys.argv[1:] in state["clicks"] else 1)
"""


def verdict(head: str = HEAD, word: str = "ACCEPT", gates: str = "all probes pass") -> str:
    findings = "- [BLOCKER] a.py:1 | broken" if word == "REJECT" else "- none"
    return f"VERDICT: {word}\nROUND: 1\nHEAD: {head}\nSPEC:\n  - #5: held\nFINDINGS:\n{findings}\nGATES: {gates}\n"


def comment(body: str, login: str = AGENT) -> dict[str, Any]:
    return {"body": body, "user": {"login": login}}


def status(sha: str = HEAD, state: str = "success", context: str = CONTEXT, login: str = AGENT) -> dict[str, Any]:
    return {"sha": sha, "state": state, "context": context, "creator": {"login": login}}


class World:
    """The project on disk, the PR on the fake GitHub, and the calls that reached it."""

    def __init__(self, where: Path, folder: Path) -> None:
        self.project, self.folder = where, folder

    def state(self) -> dict[str, Any]:
        return json.loads((self.folder / "state.json").read_text(encoding="utf-8"))

    def change(self, **changes: object) -> None:
        document = {**self.state(), **changes}
        (self.folder / "state.json").write_text(json.dumps(document), encoding="utf-8")

    def calls(self, program: str | None = None) -> list[dict[str, Any]]:
        try:
            text = (self.folder / "calls.jsonl").read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        found = [json.loads(line) for line in text.splitlines()]
        return [call for call in found if program in (None, call["program"])]

    def on_github_main(self, files: Mapping[str, str]) -> None:
        """Add or replace files of the branch `main` as GitHub holds it."""
        self.change(main={**self.state()["main"], **files})

    def posts(self) -> list[list[str]]:
        """The `gh api` calls that post a status."""
        return [call["args"] for call in self.calls("api") if "POST" in call["args"]]


def keys(folder: Path) -> dict[str, list[str]]:
    """The protected keys of a project where every condition of a grant holds."""
    python = f'"{sys.executable}"'
    return {
        "agent-autonomy": ["on"],
        "protected-path": ["plugins/app/hooks/guard_"],
        "human-collections": ["https://claude.ai/code/artifact/abc123 | decisions"],
        "agent-token-command": [f'{python} "{folder / "token.py"}"'],
        "agent-login": [AGENT],
        "merge-grant": [f'{CONTEXT} | {python} "{folder / "click.py"}" {{pr}} {{sha}}'],
    }


@contextmanager
def world(
    replaced: Mapping[str, list[str]] | None = None,
    guard_on_main: bool = True,
    in_usine: Mapping[str, str] | None = None,
) -> Iterator[World]:
    """A project whose keys are the full set, `replaced` ones changed (an empty list drops a key).

    `in_usine` adds lines to `usine.md`, the file an agent may edit. The PR is #12, open on `HEAD`,
    touches a protected file, carries an ACCEPT of `forge:qc` and one click of the human on that head.
    """
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        declared = {**keys(folder), **(replaced or {})}
        guard = "".join(entry(key, value) for key, values in declared.items() for value in values)
        free = entry("merge-method", "merge") + "".join(entry(key, value) for key, value in (in_usine or {}).items())
        # Without a guard file on `origin/main`, every key is read in the working tree's `usine.md`.
        files = {USINE: free, GUARD_PATH: guard} if guard_on_main else {USINE: free + guard}
        main = {Path(path).as_posix(): text for path, text in files.items()}
        with project(files) as where, _github(where, folder, main) as github:
            yield github


@contextmanager
def _github(where: Path, folder: Path, main: dict[str, str]) -> Iterator[World]:
    state = {
        "state": "OPEN", "head": HEAD, "body": "Closes #5", "files": [PROTECTED_FILE, "README.md"],
        "comments": [comment(verdict())], "statuses": [], "merged": None, "poster": AGENT,
        "clicks": [["12", HEAD]], "click_exit": None, "checks_exit": 0, "merge_exit": 0, "down": [], "main": main,
    }
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    common = COMMON.format(folder=str(folder))
    (where / "pr").write_text(common + PR, encoding="utf-8")
    (where / "api").write_text(common + API, encoding="utf-8")
    (folder / "token.py").write_text(TOKEN.format(token=APP_TOKEN), encoding="utf-8")
    (folder / "click.py").write_text(common + CLICK.format(marker=OUTPUT_MARKER), encoding="utf-8")
    real = shutil.which

    def which(name: str, *args: Any, **kwargs: Any) -> str | None:
        return sys.executable if name == "gh" else real(name, *args, **kwargs)

    kept = {
        name: value for name, value in os.environ.items()
        if not name.startswith(("CLAUDE_", "GH_", "GITHUB_", "GIT_"))
    }
    with mock.patch.dict(os.environ, {**kept, "GH_TOKEN": HUMAN_TOKEN}, clear=True), mock.patch("shutil.which", which):
        yield World(where, folder)
