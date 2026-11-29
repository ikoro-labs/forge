"""ikoro-labs/forge#424 A4: a part estimated over the key `part-duration-max` is cut before launch, within
its ticket.

The seam of the behaviour is the command `ticket_budget.py duree`, run on a temporary repository whose
`origin/main` is set: it reads the key as the scripts read it and the estimate lines of a file. The seam
of the rules is the text the model reads: the two skills, the template and the configuration of this
repository, as the neighbouring content tests read them. What these miss: that a session runs the
command before it claims a ticket, and that an estimate is close to the duration measured afterwards.
"""

import io
import re
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import support
import ticket_budget
from test_usine_guard_file import USINE, entry, project
from usine import GUARD_PATH, parse

KEY = "part-duration-max"
BUILD = support.PLUGIN / "skills" / "feature-build" / "SKILL.md"
DESIGN = support.PLUGIN / "skills" / "feature-design" / "SKILL.md"
TEMPLATE = support.PLUGIN / "templates" / "usine.md"
CLAIM = "gh issue edit <n> --add-assignee @me --add-label agent-claimed"


def flat(text: str) -> str:
    return " ".join(text.split())


def run(body: str | None, *extra: str, keys: str = entry(KEY, "20")) -> tuple[int, str]:
    """`duree` on a repository whose `usine.md` holds `keys`, with `body` as the file (None: no file)."""
    with project({USINE: "# Usine\n", GUARD_PATH: "# Gardes\n"}, in_tree={USINE: keys}) as where:
        file = where / "corps.md"
        if body is not None:
            file.write_text(body, encoding="utf-8")
        return call("duree", str(where), str(file), *extra)


def call(*args: str) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = ticket_budget.main(list(args))
        except SystemExit as stop:  # argparse refuses a call
            code = int(stop.code or 0)
    return code, out.getvalue() + err.getvalue()


CUT = (
    "## Criteria\n\n- A1: x\n\n"
    "Durée estimée : 45 min\n"
    "Durée estimée (partie 1) : 18 min\n"
    "- Durée estimée (partie 2) : 27 min\n"
)


class TheEstimateAgainstTheKey(unittest.TestCase):
    def test_a4_a_part_under_the_threshold_is_launched(self) -> None:
        """#424 A4: an estimate under the key exits 0."""
        code, out = run("Un ticket.\n\nDurée estimée : 15 min\n")
        self.assertEqual(code, 0, out)
        self.assertIn("DUREE ok estimee=15 max=20", out)

    def test_a4_the_threshold_itself_is_launched_and_one_minute_over_is_cut(self) -> None:
        """#424 A4: « over 20 min » : 20 passes, 21 is cut."""
        self.assertEqual(run("Durée estimée : 20 min\n")[0], 0)
        code, out = run("Durée estimée : 21 min\n")
        self.assertEqual(code, 1, out)
        self.assertIn("DUREE depassee estimee=21 max=20", out)
        self.assertIn("couper", out)

    def test_a4_each_part_of_a_cut_ticket_is_read_on_its_own_line(self) -> None:
        """#424 A4: `--partie k` reads the line of that part, a list item included, never the line of the whole."""
        self.assertEqual(run(CUT, "--partie", "1")[0], 0)
        code, out = run(CUT, "--partie", "2")
        self.assertEqual(code, 1, out)
        self.assertIn("partie 2 estimee=27 max=20", out)
        code, out = run(CUT)
        self.assertEqual(code, 1, out)
        self.assertIn("estimee=45", out)


class AMissingLine(unittest.TestCase):
    def test_a4_a_ticket_without_the_line_exits_3(self) -> None:
        """#424 A4: no estimate line: exit 3, and the line to write is named."""
        code, out = run("Un ticket sans estimation.\n")
        self.assertEqual(code, 3, out)
        self.assertIn("`Durée estimée : <n> min`", out)

    def test_a4_a_part_without_its_line_exits_3_whatever_the_line_of_the_whole_says(self) -> None:
        """#424 A4: the estimate of the whole ticket never stands for a part."""
        code, out = run("Durée estimée : 10 min\n", "--partie", "2")
        self.assertEqual(code, 3, out)
        self.assertIn("`Durée estimée (partie 2) : <n> min`", out)

    def test_a4_the_line_of_a_part_never_stands_for_the_whole_ticket(self) -> None:
        """#424 A4: without `--partie`, only the line without a part is read."""
        self.assertEqual(run("Durée estimée (partie 1) : 10 min\n")[0], 3)


class WhatCannotBeRead(unittest.TestCase):
    def test_a4_an_unreadable_estimate_exits_2(self) -> None:
        """#424 A4: a value that is not a number of minutes above zero is refused, never guessed."""
        for value in ("une heure", "0 min", "15", "15 h", "15 à 25 min", ""):
            with self.subTest(value=value):
                code, out = run(f"Durée estimée : {value}\n")
                self.assertEqual(code, 2, out)
                self.assertIn("Durée estimée", out)

    def test_a4_two_lines_for_the_same_part_exit_2(self) -> None:
        """#424 A4: two estimates for one part leave nothing to read."""
        code, out = run("Durée estimée : 10 min\nDurée estimée : 30 min\n")
        self.assertEqual(code, 2, out)
        self.assertIn("2 lignes", out)

    def test_a4_a_file_that_is_not_there_exits_2(self) -> None:
        """#424 A4: a body that cannot be read is not an absent line."""
        code, out = run(None)
        self.assertEqual(code, 2, out)
        self.assertIn("corps.md", out)

    def test_a4_a_key_that_is_not_a_number_of_minutes_above_zero_exits_2(self) -> None:
        """#424 A4: an unreadable key fails the command instead of letting the part start."""
        for keys in (entry(KEY, "vingt"), entry(KEY, "0"), entry(KEY, "20 min"), entry(KEY, "20") + entry(KEY, "30")):
            with self.subTest(keys=keys):
                code, out = run("Durée estimée : 10 min\n", keys=keys)
                self.assertEqual(code, 2, out)
                self.assertIn(f"`{KEY}`", out)

    def test_a4_a_configuration_git_cannot_read_exits_2(self) -> None:
        """#424 A4: outside a repository the loader of the scripts refuses, and so does the command."""
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "corps.md"
            file.write_text("Durée estimée : 10 min\n", encoding="utf-8")
            code, out = call("duree", folder, str(file))
        self.assertEqual(code, 2, out)
        self.assertIn("usine-gardes.md", out)

    def test_a4_a_part_number_starts_at_1(self) -> None:
        """#424 A4: `--partie 0` is a wrong call."""
        code, out = run(CUT, "--partie", "0")
        self.assertEqual(code, 2, out)
        self.assertIn("--partie", out)


class WithoutTheKey(unittest.TestCase):
    def test_a4_an_absent_key_is_without_object_and_cuts_nothing(self) -> None:
        """#424 A4: no key, no threshold, whatever the body holds."""
        for body in ("Durée estimée : 600 min\n", "Aucune ligne.\n"):
            with self.subTest(body=body):
                code, out = run(body, keys="# Usine\n")
                self.assertEqual(code, 0, out)
                self.assertIn(f"sans objet (clé `{KEY}` absente)", out)


def duration_rule() -> str:
    """The bullet « La durée. » of the cut, on one line."""
    cut = flat(DESIGN.read_text(encoding="utf-8").split("6. **Découper**", 1)[1].split("**The budget.**", 1)[0])
    assert "**La durée.**" in cut, "the skill has no rule « La durée. »"
    return cut.split("**La durée.**", 1)[1].split("- **", 1)[0]


class TheCutEstimatesTheDuration(unittest.TestCase):
    def test_a4_each_ticket_and_part_carries_its_line_and_a_long_one_is_cut_within_the_ticket(self) -> None:
        """#424 A4: the design writes the estimate and cuts into parts of the same ticket."""
        rule = duration_rule()
        for phrase in (
            f"`{KEY}`",
            "`Durée estimée : <n> min`",
            "`Durée estimée (partie k) : <n> min`",
            "parties du même ticket",
            "`Refs #n`",
            "jamais un ticket nouveau",
            f"sans objet (clé `{KEY}` absente)",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, rule)

    def test_a4_no_threshold_is_written_in_the_skills(self) -> None:
        """#424 A4: the only figure is the key's, in the project."""
        self.assertNotRegex(duration_rule(), r"\d+\s*min")
        self.assertNotRegex(BUILD.read_text(encoding="utf-8"), r"\b20\s*min")


class TheOrchestratorChecksBeforeLaunch(unittest.TestCase):
    def section(self) -> str:
        return flat(BUILD.read_text(encoding="utf-8").split("## 2. Lancer les coders", 1)[1].split("## 3.", 1)[0])

    def test_a4_the_command_runs_before_the_ticket_is_claimed(self) -> None:
        """#424 A4: « cut before launch » : the check stands before the claim in the step that launches."""
        section = self.section()
        self.assertIn('ticket_budget.py" duree <projet> <corps> [--partie k]', section)
        self.assertLess(section.index('ticket_budget.py" duree'), section.index(CLAIM))
        self.assertIn("avant la prise", section)

    def test_a4_each_exit_code_has_its_gesture_and_the_cut_stays_in_the_ticket(self) -> None:
        """#424 A4: 0 launches, 1 cuts the ticket into parts, 3 writes the line, 2 is read before anything."""
        section = self.section()
        for phrase in (
            "Code 0",
            "Code 1",
            "Code 3",
            "Code 2",
            f"sans objet (clé `{KEY}` absente)",
            "parties du même ticket",
            "aucun ticket nouveau",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)


class TheKeyIsDocumentedAndDeclared(unittest.TestCase):
    def test_a4_the_template_holds_the_key_line_once_and_words_its_absence(self) -> None:
        """#424 A4: `templates/usine.md` documents the free key, without a default."""
        template = TEMPLATE.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(rf"^- `{KEY}` : `<", template, re.MULTILINE)), 1)
        paragraph = flat(template.split(f"- `{KEY}` :", 1)[0].rstrip().rsplit("\n\n", 1)[-1])
        for phrase in (f"`{KEY}`", f"sans objet (clé `{KEY}` absente)", "aucune valeur"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, paragraph)

    def test_a4_this_repository_cuts_over_20_minutes(self) -> None:
        """#424 A4: the free key of this repository is 20, in `usine.md`."""
        text = (support.REPO_ROOT / USINE).read_text(encoding="utf-8")
        self.assertEqual(parse(text).get(KEY), ["20"])


if __name__ == "__main__":
    unittest.main()
