"""F-0003 A76 to A79 (ikoro-labs/forge#409, part b): the zones a ticket and a pull request touch.

- A76: the cut posts one `zone:<zone>` label per zone a ticket touches, taken from the key `zones`; a zone
  outside the list is refused and never created;
- A77: for an open pull request, `zone-command` classifies each changed file, and the pull request gets the
  `zone:` labels of its real files, even when they differ from the ticket's;
- A78: no script that CI or `forge:qc-gate` runs reads a `zone:` label;
- A79: with the key `zones` or `zone-command` absent no label is posted and the output says « sans objet
  (clé `<nom>` absente) »; a repeated `zone-command` line fails the command that reads it.

The seams: the script `zone_labels.py` is run in this process with a `gh` that records its argv and answers from
a canned table (the `gh` edge of the design); `zone-command` is a real command, `python -c ...`, written in the
key and run by the script (the `subprocess.run` edge). The rules of the skills and the documents are read as the
neighbouring content tests (`test_ticket_size_max.py`) read them.
"""

import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support
import zone_labels
from usine import parse

SCRIPT = support.PLUGIN / "scripts" / "zone_labels.py"
SKILL = support.PLUGIN / "skills" / "feature-design" / "SKILL.md"
TEMPLATE = support.PLUGIN / "templates" / "usine.md"
ZONES = "zones"
COMMAND = "zone-command"


def flat(text: str) -> str:
    return " ".join(text.split())


class FakeGh:
    """A `gh` that records each argv and answers the four calls the script makes."""

    def __init__(self, labels: tuple[str, ...] = (), files: tuple[str, ...] = (), held: tuple[str, ...] = ()) -> None:
        self.labels = labels
        self.files = files
        self.held = held
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], cwd: Path) -> str:
        self.calls.append(argv)
        if argv[:3] == ["gh", "label", "list"]:
            return json.dumps([{"name": name} for name in self.labels])
        if argv[:2] == ["gh", "api"] and argv[-1].endswith("/files"):
            return json.dumps([{"filename": name} for name in self.files])
        if argv[:2] == ["gh", "api"] and "/issues/" in argv[-1] and "labels" not in argv[-1]:
            return json.dumps({"labels": [{"name": name} for name in self.held]})
        return ""

    def created(self) -> list[str]:
        return [call[3] for call in self.calls if call[:3] == ["gh", "label", "create"]]

    def posted(self) -> list[str]:
        """The label names of every call that adds labels to a ticket or a pull request."""
        names: list[str] = []
        for call in self.calls:
            if call[:2] == ["gh", "api"] and call[2].endswith("/labels"):
                names += [part.removeprefix("labels[]=") for part in call if part.startswith("labels[]=")]
        return names


def project(root: Path, *lines: str) -> Path:
    """A `usine.md` holding `lines`, as the file `--usine` reads."""
    file = root / "usine.md"
    file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return file


def key(name: str, value: str) -> str:
    return f"- `{name}` : `{value}`"


def run_main(argv: list[str], gh: FakeGh) -> tuple[int, str]:
    """The exit code and the standard output of `zone_labels.main(argv)`, with `gh` replaced by `gh`."""
    import contextlib
    import io

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = zone_labels.main(argv, run=gh)
    return code, out.getvalue()


class TheCutPostsTheZonesOfATicket(unittest.TestCase):
    def test_a76_a_ticket_gets_one_label_per_zone_it_touches_taken_from_the_key(self) -> None:
        """F-0003 A76: `ticket 7 --zone hooks --zone docs` creates and posts `zone:hooks` and `zone:docs`, and no other."""
        with tempfile.TemporaryDirectory() as tmp:
            usine = project(Path(tmp), key(ZONES, "hooks"), key(ZONES, "docs"), key(ZONES, "tests"), key(COMMAND, "echo {path}"))
            gh = FakeGh()
            code, out = run_main(["ticket", "7", "--zone", "hooks", "--zone", "docs", "--usine", str(usine), "--apply"], gh)
        self.assertEqual(code, 0, out)
        self.assertEqual(gh.created(), ["zone:hooks", "zone:docs"])
        self.assertEqual(gh.posted(), ["zone:hooks", "zone:docs"])
        self.assertNotIn("zone:tests", gh.posted())

    def test_a76_an_existing_label_is_posted_and_not_created_again(self) -> None:
        """F-0003 A76: a `zone:` label the repository already has is not created a second time."""
        with tempfile.TemporaryDirectory() as tmp:
            usine = project(Path(tmp), key(ZONES, "hooks"), key(COMMAND, "echo {path}"))
            gh = FakeGh(labels=("zone:hooks", "bug"))
            code, out = run_main(["ticket", "7", "--zone", "hooks", "--usine", str(usine), "--apply"], gh)
        self.assertEqual(code, 0, out)
        self.assertEqual(gh.created(), [])
        self.assertEqual(gh.posted(), ["zone:hooks"])

    def test_a76_a_zone_outside_the_list_is_refused_and_nothing_is_created_or_posted(self) -> None:
        """F-0003 A76: `--zone elsewhere`, absent from `zones`, exits 2, names the zone, and the valid one is not posted either."""
        with tempfile.TemporaryDirectory() as tmp:
            usine = project(Path(tmp), key(ZONES, "hooks"), key(COMMAND, "echo {path}"))
            gh = FakeGh()
            code, out = run_main(["ticket", "7", "--zone", "hooks", "--zone", "elsewhere", "--usine", str(usine), "--apply"], gh)
        self.assertEqual(code, 2)
        self.assertIn("REFUSEE: elsewhere", out)
        self.assertEqual(gh.calls, [])

    def test_a76_without_apply_the_plan_is_printed_and_gh_is_not_called(self) -> None:
        """F-0003 A76: no `--apply`, no write: the labels to post are listed."""
        with tempfile.TemporaryDirectory() as tmp:
            usine = project(Path(tmp), key(ZONES, "hooks"), key(COMMAND, "echo {path}"))
            gh = FakeGh()
            code, out = run_main(["ticket", "7", "--zone", "hooks", "--usine", str(usine)], gh)
        self.assertEqual(code, 0, out)
        self.assertIn("A POSER: #7 zone:hooks", out)
        self.assertEqual(gh.created() + gh.posted(), [])

    def test_a76_the_process_refuses_a_zone_outside_the_list_with_the_exit_code_2(self) -> None:
        """F-0003 A76: the script as a process: the refusal is on stdout, the code is 2, `gh` is never reached."""
        with tempfile.TemporaryDirectory() as tmp:
            usine = project(Path(tmp), key(ZONES, "hooks"), key(COMMAND, "echo {path}"))
            done = subprocess.run(
                [sys.executable, str(SCRIPT), "ticket", "7", "--zone", "elsewhere", "--usine", str(usine), "--apply"],
                capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
            )
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("REFUSEE: elsewhere", done.stdout)


class TheSkillAndTheTemplateSayIt(unittest.TestCase):
    def test_a76_the_cut_posts_a_zone_label_per_zone_and_refuses_a_zone_outside_the_list(self) -> None:
        """F-0003 A76: the rule « Les zones. » of the cut names the key, the label, the script, and the refusal."""
        cut = flat(SKILL.read_text(encoding="utf-8").split("6. **Découper**", 1)[1].split("**The budget.**", 1)[0])
        self.assertIn("**Les zones.**", cut)
        rule = cut.split("**Les zones.**", 1)[1].split("- **", 1)[0]
        for phrase in (
            f"`{ZONES}`",
            "`zone:<zone>`",
            "`zone_labels.py ticket`",
            "zone hors de la liste est refusée",
            "jamais créée",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, rule)

    def test_a76_the_template_holds_the_zones_key_and_it_may_repeat(self) -> None:
        """F-0003 A76: `templates/usine.md` has the line `zones`, and its paragraph says one zone per line."""
        template = TEMPLATE.read_text(encoding="utf-8")
        self.assertEqual(len(parse(template)[ZONES]), 1)
        paragraph = flat(template.split(f"- `{ZONES}` :", 1)[0].rstrip().rsplit("\n\n", 1)[-1])
        for phrase in (f"`{ZONES}`", "une zone par ligne", "jamais créée"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, paragraph)


def quoted_python(code: str) -> str:
    """A `zone-command` that runs `code` with the path as the one argument that follows."""
    return f"{shlex.quote(sys.executable)} -c {shlex.quote(code)} {{path}}"
