"""Hold the tokens spent for each ticket and each PR against their keys, and the estimated duration of a part against its own.

    python ticket_budget.py ajouter <registre> --ticket '#n' --role <rôle> --notification <fichier>
    python ticket_budget.py controle <registre> <projet> --ticket '#n' [--depuis DATE] [--verdict TEXTE]
    python ticket_budget.py pr-ajouter <registre> --pr '#m' --role <rôle> --agent <id>
    python ticket_budget.py pr-controle <registre> <projet> --pr '#m'
    python ticket_budget.py passation <registre>
    python ticket_budget.py reprendre <registre> <passation>
    python ticket_budget.py duree <projet> <fichier> [--partie k]

The keys are `ticket-budget` (tokens of a ticket), `pr-token-budget` (tokens of a PR) and
`part-duration-max` (minutes of a part).

`duree` runs before a coder is launched. It reads the key `part-duration-max` (a whole number of
minutes) and, in `<fichier>` (the body of the ticket), the line `Durée estimée : n min`, or with
`--partie k` the line `Durée estimée (partie k) : n min`, a list item or not. It exits 0 when the
estimate is at most the key, or when the key is absent ("sans objet"), 1 when it is over (the part is
cut before it is launched), 3 when the line is missing, 2 when the call, the key, the file or the
line cannot be read.

The ledger is a text file, one `<ticket>TAB<rôle>TAB<jetons>` line per agent that ended, and one
`PR #m TAB<rôle>TAB<id>` line per agent of a PR. `ajouter` reads the tokens in the
`subagent_tokens` of the end notification of an agent (the `<usage>` block, in its XML form or as
`subagent_tokens: n`); a notification without it is refused, never counted as zero. `controle`
adds the main session's share since `--depuis` (read by `token_audit.py`, the replies without an
agent), compares the sum to the key and prints `BUDGET ok`, `BUDGET depasse` (exit 1, with the sum,
the tokens of each role and the last verdict) or `BUDGET sans objet` when the key is absent: no
ceiling, no default. A value that is not a whole number of tokens, or a key repeated, exits 2. A sum
equal to the budget still launches.

`pr-ajouter` registers one agent of a PR, once, by its id. `pr-controle` reads the key
`pr-token-budget` and, in the log of each registered agent (found by its id under the configuration
folder of this host), sums input, cache write and output, each reply once; the tokens read from the
cache do not count. It exits 0 when the sum is at most the key, when the key is absent ("sans objet",
no log read) or when no agent is registered (said), 1 when the sum is over (`BUDGET-PR depasse`, with
the tokens of each role), 3 when a registered agent has no readable log and the others are not over,
2 when the call, the key or the ledger cannot be read. Partial replies and unreadable lines are said:
the real sum can be higher.

`passation` prints the items of the `jetons_agents` key of a handoff (`- #n rôle jetons` and
`- PR #m rôle id`), and `reprendre` loads them back into a ledger, replacing its content, so a relay
resumes the sums instead of starting from zero; a bare number there (a handoff from before the
budget) carries nothing. The standard library only.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))

import handoff_header  # noqa: E402  the reader of the handoff's front matter
import token_audit  # noqa: E402  the main session's share
import usine  # noqa: E402

KEY = "ticket-budget"
ABSENT = f"sans objet (clé `{KEY}` absente)"
PR_KEY = "pr-token-budget"
DURATION_KEY = "part-duration-max"
# `<subagent_tokens>n</subagent_tokens>` in a notification, `subagent_tokens: n` elsewhere.
USAGE = re.compile(r"subagent_tokens(?:>|[\"']?\s*[:=])\s*(\d+)")
ITEM = re.compile(r"^(#\d+)\s+(.+?)\s+(\d+)$")
PR_ITEM = re.compile(r"^PR (#\d+)\s+(.+?)\s+([A-Za-z0-9_-]+)$")
# The first field of a ledger line that registers an agent of a PR: `PR #m`.
PR_MARK = "PR "
AGENT = re.compile(r"[A-Za-z0-9_-]+")
TICKET = re.compile(r"^#\d+$")
ESTIMATE = re.compile(r"^[^\S\n]*(?:[-*][^\S\n]+)?Durée estimée(?:[^\S\n]*\(partie[^\S\n]+(\d+)\))?[^\S\n]*:(.*)$", re.MULTILINE)
MINUTES = re.compile(r"\s*([1-9][0-9]*)\s*min\s*")


class BudgetError(ValueError):
    """A key, a notification or a ledger the budget cannot trust."""


def tokens_of(notification: str) -> int:
    found = USAGE.findall(notification)
    if not found:
        raise BudgetError("la notification ne porte pas de `subagent_tokens` : rien n'est compté")
    return int(found[-1])


def ledger_lines(path: Path) -> list[list[str]]:
    """The three fields of each line of the ledger; a line with more or fewer is refused."""
    if not path.exists():
        return []
    rows = [text.split("\t") for text in path.read_text(encoding="utf-8").splitlines() if text.strip()]
    for row in rows:
        if len(row) != 3:
            raise BudgetError(f"registre : la ligne `{' '.join(row)}` n'a pas ses trois champs")
    return rows


def read_ledger(path: Path) -> list[tuple[str, str, int]]:
    """The tokens of the tickets: (ticket, role, tokens)."""
    return [(first, role, int(last)) for first, role, last in ledger_lines(path) if not first.startswith(PR_MARK)]


def read_pr_agents(path: Path) -> list[tuple[str, str, str]]:
    """The agents of the PRs: (PR, role, id)."""
    return [(first[len(PR_MARK):], role, last) for first, role, last in ledger_lines(path) if first.startswith(PR_MARK)]


def append_line(path: Path, *fields: object) -> None:
    """Add one line; the others, of either kind, stay as they are."""
    with path.open("a", encoding="utf-8") as ledger:
        ledger.write("\t".join(str(field) for field in fields) + "\n")


def budget_of(project: Path) -> int | None:
    values = usine.load(project).get(KEY)
    if not values:
        return None
    if len(values) != 1 or not values[0].isdigit():
        raise BudgetError(f"la clé `{KEY}` est un nombre entier de jetons, sur une seule ligne")
    return int(values[0])


def limit_of(project: Path, key: str, unit: str) -> int | None:
    """The whole number above zero the key holds, None when it is absent; read as the scripts read the configuration."""
    values = usine.read_config(None, project).get(key)
    if not values:
        return None
    if len(values) != 1 or not re.fullmatch(r"[1-9][0-9]*", values[0]):
        raise BudgetError(f"la clé `{key}` est un nombre entier de {unit} au-dessus de 0, sur une seule ligne")
    return int(values[0])


def per_role(entries: list[tuple[str, str, int]], ticket: str) -> dict[str, int]:
    roles: dict[str, int] = {}
    for mine, role, amount in entries:
        if mine == ticket:
            roles[role] = roles.get(role, 0) + amount
    return roles


def main_share(project: Path, since: datetime) -> int:
    calls, _ = token_audit.read_calls(token_audit.config_dir(), project, since=since)
    return sum(sum(call.tokens) for call in calls if call.role == token_audit.MAIN_SESSION)


def cmd_ajouter(args: argparse.Namespace) -> int:
    if not TICKET.match(args.ticket):
        raise BudgetError(f"`{args.ticket}` n'est pas un ticket (`#n`)")
    amount = tokens_of(args.notification.read_text(encoding="utf-8"))
    read_ledger(args.registre)  # a ledger that cannot be read takes no line
    append_line(args.registre, args.ticket, args.role.replace("\t", " "), amount)
    print(f"{args.ticket} {args.role} {amount}")
    return 0


def cmd_controle(args: argparse.Namespace) -> int:
    budget = budget_of(args.projet)
    roles = per_role(read_ledger(args.registre), args.ticket)
    if args.depuis is not None:
        roles[token_audit.MAIN_SESSION] = main_share(args.projet, args.depuis)
    total = sum(roles.values())
    if budget is None:
        print(f"BUDGET {ABSENT} : aucun plafond, somme={total}")
        return 0
    state = "depasse" if total > budget else "ok"
    print(f"BUDGET {state} {args.ticket} somme={total} budget={budget}")
    for role, amount in sorted(roles.items()):
        print(f"DETAIL {role} {amount}")
    if args.depuis is None:
        print("DETAIL session principale non comptée (--depuis absent)")
    if state == "depasse":
        print(f"VERDICT {args.verdict or 'aucun'}")
    return 1 if state == "depasse" else 0


def _pr(text: str) -> str:
    if not TICKET.match(text):
        raise BudgetError(f"`{text}` n'est pas une PR (`#m`)")
    return text


def cmd_pr_ajouter(args: argparse.Namespace) -> int:
    pr = _pr(args.pr)
    role = " ".join(args.role.split())
    if not role:
        raise BudgetError("le rôle de l'agent est vide")
    if not AGENT.fullmatch(args.agent):
        raise BudgetError(f"`{args.agent}` n'est pas un identifiant d'agent (lettres, chiffres, `-` et `_`)")
    for known, held, agent in read_pr_agents(args.registre):
        if (known, agent) == (pr, args.agent):
            print(f"PR {pr} {held} {agent} (déjà inscrit)")
            return 0
    append_line(args.registre, PR_MARK + pr, role, args.agent)
    print(f"PR {pr} {role} {args.agent}")
    return 0


def cmd_pr_controle(args: argparse.Namespace) -> int:
    pr = _pr(args.pr)
    budget = limit_of(args.projet, PR_KEY, "jetons")
    if budget is None:
        print(f"BUDGET-PR sans objet (clé `{PR_KEY}` absente) : aucun plafond")
        return 0
    agents = {agent: role for known, role, agent in read_pr_agents(args.registre) if known == pr}
    if not agents:
        print(f"BUDGET-PR aucun agent inscrit {pr} budget={budget} : rien n'est mesuré")
        return 0
    config = token_audit.config_dir()
    roles: dict[str, int] = {}
    unreadable: list[str] = []
    partial = bad = 0
    for agent, role in agents.items():
        try:
            calls, lines = token_audit.read_agent(config, agent)
        except OSError as error:
            unreadable.append(f"ILLISIBLE {role} {agent} : {error}")
            continue
        if not calls:
            unreadable.append(f"ILLISIBLE {role} {agent} : aucune réponse lisible sous {config / 'projects'}")
            continue
        # Input, cache write and output: the tokens read from the cache (the third) do not count.
        roles[role] = roles.get(role, 0) + sum(call.tokens[0] + call.tokens[1] + call.tokens[3] for call in calls)
        partial += sum(not call.final for call in calls)
        bad += lines
    total = sum(roles.values())
    code = 1 if total > budget else 3 if unreadable else 0
    state = {0: "ok", 1: "depasse", 3: "illisible"}[code]
    print(f"BUDGET-PR {state} {pr} somme={total} budget={budget}")
    for role, amount in sorted(roles.items()):
        print(f"DETAIL {role} {amount}")
    for line in unreadable:
        print(line)
    if partial:
        print(f"NOTE {partial} réponse(s) partielle(s) : leur sortie est sous-comptée")
    if bad:
        print(f"NOTE {bad} ligne(s) illisible(s) dans les journaux lus, non comptée(s)")
    return code


def cmd_passation(args: argparse.Namespace) -> int:
    totals: dict[tuple[str, str], int] = {}
    for ticket, role, amount in read_ledger(args.registre):
        totals[(ticket, role)] = totals.get((ticket, role), 0) + amount
    for (ticket, role), amount in sorted(totals.items(), key=lambda item: (int(item[0][0][1:]), item[0][1])):
        print(f"  - {ticket} {role} {amount}")
    agents = sorted(read_pr_agents(args.registre), key=lambda item: (int(item[0][1:]), item[1], item[2]))
    for pr, role, agent in agents:
        print(f"  - {PR_MARK}{pr} {role} {agent}")
    if not totals and not agents:
        print("  - 0")
    return 0


def cmd_reprendre(args: argparse.Namespace) -> int:
    values = handoff_header.check(args.passation)
    entries: list[tuple[object, ...]] = []
    for item in values["jetons_agents"]:
        if match := PR_ITEM.match(item):
            entries.append((PR_MARK + match.group(1), match.group(2), match.group(3)))
        elif match := ITEM.match(item):
            entries.append((match.group(1), match.group(2), int(match.group(3))))
        elif not item.isdigit():
            raise BudgetError(f"`jetons_agents` : `{item}` n'est ni `#n rôle jetons`, ni `PR #m rôle id`, ni un nombre")
    args.registre.write_text("", encoding="utf-8")
    for entry in entries:
        append_line(args.registre, *entry)
    print(f"{len(entries)} ligne(s) reprise(s)")
    return 0


def cmd_duree(args: argparse.Namespace) -> int:
    maximum = limit_of(args.projet, DURATION_KEY, "minutes")
    if maximum is None:
        print(f"DUREE sans objet (clé `{DURATION_KEY}` absente) : aucun seuil")
        return 0
    wanted = None if args.partie is None else str(args.partie)
    name = "" if wanted is None else f"partie {wanted} "
    line = "Durée estimée" + ("" if wanted is None else f" (partie {wanted})")
    values = [found.group(2) for found in ESTIMATE.finditer(args.fichier.read_text(encoding="utf-8")) if found.group(1) == wanted]
    if not values:
        print(f"DUREE absente : écris la ligne `{line} : <n> min`")
        return 3
    if len(values) > 1:
        raise BudgetError(f"`{line}` : une seule ligne attendue, {len(values)} lignes")
    minutes = MINUTES.fullmatch(values[0])
    if minutes is None:
        raise BudgetError(f"`{line} :{values[0]}` ne se lit pas : un nombre de minutes au-dessus de 0, suivi de `min`")
    estimate = int(minutes.group(1))
    if estimate > maximum:
        print(f"DUREE depassee {name}estimee={estimate} max={maximum} : à couper avant de lancer")
        return 1
    print(f"DUREE ok {name}estimee={estimate} max={maximum}")
    return 0


def _part(text: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]*", text):
        raise argparse.ArgumentTypeError(f"`{text}` n'est pas un numéro de partie (1, 2, ...)")
    return int(text)


def _date(text: str) -> datetime:
    try:
        return token_audit.parse_time(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"`{text}` n'est pas une date ISO") from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ticket_budget.py", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="commande", required=True)
    add = sub.add_parser("ajouter")
    add.add_argument("registre", type=Path)
    add.add_argument("--ticket", required=True)
    add.add_argument("--role", required=True)
    add.add_argument("--notification", type=Path, required=True)
    add.set_defaults(run=cmd_ajouter)
    check = sub.add_parser("controle")
    check.add_argument("registre", type=Path)
    check.add_argument("projet", type=Path)
    check.add_argument("--ticket", required=True)
    check.add_argument("--depuis", type=_date)
    check.add_argument("--verdict")
    check.set_defaults(run=cmd_controle)
    register = sub.add_parser("pr-ajouter")
    register.add_argument("registre", type=Path)
    register.add_argument("--pr", required=True)
    register.add_argument("--role", required=True)
    register.add_argument("--agent", required=True)
    register.set_defaults(run=cmd_pr_ajouter)
    ceiling = sub.add_parser("pr-controle")
    ceiling.add_argument("registre", type=Path)
    ceiling.add_argument("projet", type=Path)
    ceiling.add_argument("--pr", required=True)
    ceiling.set_defaults(run=cmd_pr_controle)
    out = sub.add_parser("passation")
    out.add_argument("registre", type=Path)
    out.set_defaults(run=cmd_passation)
    back = sub.add_parser("reprendre")
    back.add_argument("registre", type=Path)
    back.add_argument("passation", type=Path)
    back.set_defaults(run=cmd_reprendre)
    length = sub.add_parser("duree")
    length.add_argument("projet", type=Path)
    length.add_argument("fichier", type=Path)
    length.add_argument("--partie", type=_part)
    length.set_defaults(run=cmd_duree)
    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (BudgetError, handoff_header.HeaderError, OSError, ValueError) as error:
        print(f"ticket_budget.py : {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
