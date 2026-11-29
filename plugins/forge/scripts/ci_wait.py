"""Wait for the CI of a pull request, without a model.

    ci_wait.py <projet> <pr>

Reads `gh pr checks` every 15 s, for 3600 s at most, against the `required-contexts` of the project.
Exit codes:

    0  every required context is there and no check is pending or red; or the key is absent: `sans
       objet`, nothing was read, and this is not a green
    1  a check is neither `pass`, `skipping` nor `pending`: its name is printed, at once
    2  a wrong call, or the configuration or `gh` cannot be read
    3  the delay is over: the missing contexts and the checks still pending are printed

A check or a required context that is not there yet is awaited. Standard library only.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))

import usine  # noqa: E402  (the hooks folder is put on the path just above)

GREEN = ("pass", "skipping")  # the buckets of `gh pr checks` that are green; `pending` is awaited, any other is red
POLL_SECONDS = 15
WAIT_SECONDS = 3600
GH_TIMEOUT_SECONDS = 60  # one `gh` call: a hung one cannot outlast the delay by more
USAGE = "usage : ci_wait.py <projet> <pr>"


class Unreadable(Exception):
    """`gh pr checks` gave no readable answer."""


def read_checks(pr: str, *, repo: str | None = None, cwd: str | None = None, timeout: float | None = None) -> list[dict]:
    """The checks of a pull request, `name` and `bucket` each, as `gh` rates them."""
    argv = ["gh", "pr", "checks", pr, "--json", "name,bucket", *(["--repo", repo] if repo else [])]
    done = subprocess.run(argv, cwd=cwd, timeout=timeout, capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return json.loads(done.stdout)
    except ValueError:
        if "no checks reported" in done.stderr:
            return []  # gh exits non-zero while a pull request has no check; the JSON alone judges
        raise Unreadable(f"`gh pr checks` n'a pas rendu du JSON : {done.stderr.strip()[:200]}") from None


def wait(contexts: list[str], read: Callable[[], list[dict]], clock: Callable[[], float], sleep: Callable[[float], None]) -> int:
    """Reads the checks until one is red (1), all are green with every context there (0), or the delay ends (3)."""
    deadline = clock() + WAIT_SECONDS
    while True:
        found = read()
        red = sorted({item["name"] for item in found if item["bucket"] not in (*GREEN, "pending")})
        if red:
            print("\n".join(f"ROUGE: {name}" for name in red))
            return 1
        reported = {item["name"] for item in found}
        missing = [name for name in contexts if name not in reported]
        pending = sorted({item["name"] for item in found if item["bucket"] == "pending"})
        if not missing and not pending:
            print(f"VERT: {len(found)} checks, aucun en cours ni rouge, contextes requis présents : {', '.join(contexts)}")
            return 0
        left = deadline - clock()
        if left <= 0:
            for line in [*(f"ABSENT: {name}" for name in missing), *(f"EN COURS: {name}" for name in pending)]:
                print(line)
            print(f"DELAI: {WAIT_SECONDS} s écoulées sans vert")
            return 3
        sleep(min(POLL_SECONDS, left))


def main(argv: list[str], clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> int:
    if len(argv) != 2 or not argv[1].isdigit():
        print(USAGE, file=sys.stderr)
        return 2
    project, pr = argv
    try:
        contexts = usine.read_config(None, Path(project)).get("required-contexts", [])
        if not contexts:
            print("sans objet (clé `required-contexts` absente) : aucun check lu ni attendu, ce n'est pas un vert")
            return 0
        return wait(contexts, lambda: read_checks(pr, cwd=project, timeout=GH_TIMEOUT_SECONDS), clock, sleep)
    except (OSError, UnicodeDecodeError, subprocess.TimeoutExpired, Unreadable, KeyError, TypeError) as error:
        print(f"ILLISIBLE: {type(error).__name__} : {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
