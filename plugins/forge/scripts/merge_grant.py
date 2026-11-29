"""`merge_grant.py <projet> <pr>` : un clic vérifié devient le statut de la clé `merge-grant`, puis la fusion.

Sans la clé `merge-grant`, « sans objet » : la fusion d'une PR protégée reste à l'humain.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))

import guard_git  # noqa: E402  les hooks viennent d'être mis sur le chemin d'import
from utf8_stdio import use_utf8  # noqa: E402

SANS_OBJET = "sans objet"
NOT_RUN = "NOT RUN"
USAGE = "usage: merge_grant.py <projet> <pr>\n"


class Outcome(NamedTuple):
    """`word` : `GRANTED`, `WAITING`, `NOT RUN` ou `sans objet` ; `detail` : ce qui suit sur la ligne."""

    word: str
    detail: str

    def line(self) -> str:
        return f"{self.word} {self.detail}"


def grant(project: Path, pr: str) -> Outcome:
    keys = guard_git.grant_keys(project)
    if keys is None:
        return Outcome(SANS_OBJET, f"(clé `{guard_git.GRANT_KEY}` absente)")
    if isinstance(keys, str):
        return Outcome(NOT_RUN, f": {keys}")
    return Outcome(NOT_RUN, ": la preuve du clic n'est pas encore lue")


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
