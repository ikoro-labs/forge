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

import contextlib
import io
import json
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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
    """The exit code and the output (standard, then error) of `zone_labels.main(argv)`, with `gh` replaced by `gh`."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = zone_labels.main(argv, run=gh)
        except SystemExit as error:  # argparse: an unknown subcommand or option
            code = int(error.code) if isinstance(error.code, int) else 1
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


CLASSIFY = (
    "import sys; path = sys.argv[1]; "
    "print('docs' if path.startswith('docs/') else 'hooks' if path.startswith('plugins/forge/hooks/') else '')"
)
# Writes the arguments it received to `seen.json` in its directory (the project's root) and prints `ok`.
RECORD = "import sys, json; open('seen.json', 'w').write(json.dumps(sys.argv[1:])); print('ok')"
FEATURE_BUILD = support.PLUGIN / "skills" / "feature-build" / "SKILL.md"


def run_pr(root: Path, gh: FakeGh, command: str, *zones: str) -> tuple[int, str]:
    """`zone_labels.py pr 9 --apply` on a project that declares `zones` and the `zone-command` `command`."""
    usine = project(root, *(key(ZONES, zone) for zone in zones), key(COMMAND, command))
    return run_main(["pr", "9", "--root", str(root), "--usine", str(usine), "--apply"], gh)


class ThePullRequestGetsTheZonesOfItsRealFiles(unittest.TestCase):
    def test_a77_the_labels_are_those_of_the_changed_files_even_when_the_ticket_had_others(self) -> None:
        """F-0003 A77: `docs/` and a hook change give `zone:docs` and `zone:hooks`; the ticket's `zone:tests` is neither added nor removed."""
        gh = FakeGh(files=("docs/a.md", "plugins/forge/hooks/x.py", "README.md"), held=("zone:tests",))
        with tempfile.TemporaryDirectory() as tmp:
            code, out = run_pr(Path(tmp), gh, quoted_python(CLASSIFY), "docs", "hooks", "tests")
        self.assertEqual(code, 0, out)
        self.assertEqual(gh.created(), ["zone:docs", "zone:hooks"])
        self.assertEqual(gh.posted(), ["zone:docs", "zone:hooks"])
        self.assertFalse([call for call in gh.calls if "DELETE" in call], "no script removes a zone label")

    def test_a77_a_label_the_pull_request_already_holds_is_not_posted_again(self) -> None:
        """F-0003 A77: the pull request holds `zone:docs` already, so only the new zone is posted."""
        gh = FakeGh(files=("docs/a.md", "plugins/forge/hooks/x.py"), held=("zone:docs",), labels=("zone:docs",))
        with tempfile.TemporaryDirectory() as tmp:
            code, out = run_pr(Path(tmp), gh, quoted_python(CLASSIFY), "docs", "hooks")
        self.assertEqual(code, 0, out)
        self.assertEqual(gh.posted(), ["zone:hooks"])

    def test_a77_a_zone_outside_the_list_leaves_only_that_file_without_a_label_and_says_so(self) -> None:
        """F-0003 A77: the command prints `hooks`, absent from `zones`, for one file: the other file keeps `zone:docs`, the file is named with its zone, `hooks` is never created, the code is 3."""
        gh = FakeGh(files=("docs/a.md", "plugins/forge/hooks/x.py"))
        with tempfile.TemporaryDirectory() as tmp:
            code, out = run_pr(Path(tmp), gh, quoted_python(CLASSIFY), "docs")
        self.assertEqual(code, 3, out)
        self.assertIn("IGNOREE: plugins/forge/hooks/x.py", out)
        self.assertIn("hooks", out.split("IGNOREE: plugins/forge/hooks/x.py", 1)[1].splitlines()[0])
        self.assertNotIn("docs/a.md :", out)
        self.assertEqual(gh.created(), ["zone:docs"])
        self.assertEqual(gh.posted(), ["zone:docs"])

    def test_a77_a_file_whose_command_prints_a_valid_and_an_invalid_zone_gets_neither(self) -> None:
        """F-0003 A77: one file printed `docs` and `hooks`, `hooks` outside the list: the label of THAT file is left out whole, so nothing is posted and the code is 3."""
        both = quoted_python("print('docs'); print('hooks')")
        gh = FakeGh(files=("a.py",))
        with tempfile.TemporaryDirectory() as tmp:
            code, out = run_pr(Path(tmp), gh, both, "docs")
        self.assertEqual(code, 3, out)
        self.assertIn("IGNOREE: a.py", out)
        self.assertEqual(gh.created() + gh.posted(), [])

    def test_a77_a_command_that_fails_on_one_file_leaves_only_that_file_without_a_label(self) -> None:
        """F-0003 A77: the command exits 1 on `bad.md` only: `docs/a.md` still gets `zone:docs`, `bad.md` is named with the exit code, the code is 3."""
        failing_on_bad = quoted_python("import sys; sys.exit(1) if 'bad' in sys.argv[1] else print('docs')")
        gh = FakeGh(files=("bad.md", "docs/a.md"))
        with tempfile.TemporaryDirectory() as tmp:
            code, out = run_pr(Path(tmp), gh, failing_on_bad, "docs")
        self.assertEqual(code, 3, out)
        self.assertIn("IGNOREE: bad.md", out)
        self.assertIn("code 1", out.split("IGNOREE: bad.md", 1)[1].splitlines()[0])
        self.assertEqual(gh.posted(), ["zone:docs"])

    def test_a77_a_command_that_does_not_finish_in_time_leaves_only_that_file_without_a_label(self) -> None:
        """F-0003 A77: the command sleeps past the timeout on `slow.md` only: that file is named as out of time, the other keeps its label, the code is 3."""
        slow_on_slow = quoted_python("import sys, time; time.sleep(30) if 'slow' in sys.argv[1] else print('docs')")
        gh = FakeGh(files=("slow.md", "docs/a.md"))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(zone_labels, "COMMAND_TIMEOUT_SECONDS", 1):
            code, out = run_pr(Path(tmp), gh, slow_on_slow, "docs")
        self.assertEqual(code, 3, out)
        self.assertIn("IGNOREE: slow.md", out)
        self.assertIn("pas fini", out.split("IGNOREE: slow.md", 1)[1].splitlines()[0])
        self.assertEqual(gh.posted(), ["zone:docs"])

    def test_a77_when_every_file_is_skipped_nothing_is_posted_and_each_file_is_named(self) -> None:
        """F-0003 A77: a command that fails on every file: no `gh` write, one `IGNOREE` line per file, the code is 3."""
        failing = quoted_python("import sys; sys.exit(1)")
        gh = FakeGh(files=("a.md", "b.md"))
        with tempfile.TemporaryDirectory() as tmp:
            code, out = run_pr(Path(tmp), gh, failing, "docs")
        self.assertEqual(code, 3, out)
        self.assertEqual(out.count("IGNOREE: "), 2)
        self.assertNotIn("AUCUNE", out, "files that were not read are not « in no zone »")
        self.assertEqual(gh.created() + gh.posted(), [])

    def test_a77_the_code_is_3_only_when_a_file_was_skipped_and_0_on_a_clean_run(self) -> None:
        """F-0003 A77: the same command on a clean file list gives 0 and no `IGNOREE`; with one more file it fails on, it gives 3 and names it."""
        failing_on_bad = quoted_python("import sys; sys.exit(1) if 'bad' in sys.argv[1] else print('docs')")
        clean = FakeGh(files=("docs/a.md",))
        with tempfile.TemporaryDirectory() as tmp:
            clean_code, clean_out = run_pr(Path(tmp), clean, failing_on_bad, "docs")
        one_bad = FakeGh(files=("docs/a.md", "bad.md"))
        with tempfile.TemporaryDirectory() as tmp:
            bad_code, bad_out = run_pr(Path(tmp), one_bad, failing_on_bad, "docs")
        self.assertEqual(clean_code, 0, clean_out)
        self.assertNotIn("IGNOREE", clean_out)
        self.assertEqual(bad_code, 3, bad_out)
        self.assertIn("IGNOREE: bad.md", bad_out)

    def test_a77_a_command_without_the_path_placeholder_fails(self) -> None:
        """F-0003 A77: a `zone-command` without `{path}` cannot classify a file: exit 2, no `gh` call."""
        gh = FakeGh(files=("docs/a.md",))
        with tempfile.TemporaryDirectory() as tmp:
            code, out = run_pr(Path(tmp), gh, "echo docs", "docs")
        self.assertEqual(code, 2, out)
        self.assertIn("{path}", out)
        self.assertEqual(gh.calls, [])


class AFileNameNeverChangesTheCommand(unittest.TestCase):
    NAMES = (
        "a b.py", "q\"uote'.py", "semi;colon.py", "$(touch pwned).py", "`touch pwned`.py", "x && touch pwned.py",
        "star*.py", "{path}.py",
    )

    def test_a77_the_path_is_one_argument_and_no_shell_reads_it(self) -> None:
        """F-0003 A77: a name with spaces, quotes, `;`, `$()`, backticks or `&&` reaches the command as the one argument it is, and runs nothing."""
        for name in self.NAMES:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                gh = FakeGh(files=(name,))
                code, out = run_pr(root, gh, quoted_python(RECORD), "ok")
                self.assertEqual(code, 0, out)
                self.assertEqual(json.loads((root / "seen.json").read_text(encoding="utf-8")), [name])
                self.assertEqual(gh.posted(), ["zone:ok"])
                self.assertFalse((root / "pwned").exists())

    def test_a77_a_name_with_a_leading_dash_reaches_the_command_as_a_path_not_as_an_option(self) -> None:
        """F-0003 A77: `-rf` is handed over as `./-rf`, still one argument."""
        gh = FakeGh(files=("-rf",))
        with tempfile.TemporaryDirectory() as tmp:
            code, out = run_pr(Path(tmp), gh, quoted_python(RECORD), "ok")
            seen = json.loads((Path(tmp) / "seen.json").read_text(encoding="utf-8"))
        self.assertEqual(code, 0, out)
        self.assertEqual(seen, ["./-rf"])
        self.assertEqual(gh.posted(), ["zone:ok"])


class TheFactoryRunsItAfterThePullRequestOpens(unittest.TestCase):
    def test_a77_feature_build_labels_the_pull_request_after_the_coder_returns_it(self) -> None:
        """F-0003 A77: the `RESULT: PR` step of `feature-build` runs `zone_labels.py pr`, names `zone-command`, and never creates a zone outside the list."""
        step = flat(FEATURE_BUILD.read_text(encoding="utf-8").split("- `RESULT: PR` :", 1)[1].split("- `RESULT: BLOCKED` :", 1)[0])
        for phrase in ("`zone_labels.py pr`", f"`{COMMAND}`", "fichiers réels", "jamais créée"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, step)

    def test_a77_feature_build_says_a_skipped_file_and_the_exit_3_in_the_ticket_comment(self) -> None:
        """F-0003 A77: the step says that a file left out is named `IGNOREE`, that the code is 3, and that the other labels stay; it no longer says the whole call posts nothing."""
        step = flat(FEATURE_BUILD.read_text(encoding="utf-8").split("- `RESULT: PR` :", 1)[1].split("- `RESULT: BLOCKED` :", 1)[0])
        for phrase in ("`IGNOREE`", "sortie 3", "les étiquettes des autres fichiers", "se dit dans le commentaire du ticket"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, step)
        self.assertNotIn("rien n'est posé", step)

    def test_a77_the_template_holds_the_zone_command_key_with_its_placeholder(self) -> None:
        """F-0003 A77: `templates/usine.md` has one `zone-command` line with `{path}`, and its paragraph says the path is one argument."""
        template = TEMPLATE.read_text(encoding="utf-8")
        values = parse(template)[COMMAND]
        self.assertEqual(len(values), 1)
        self.assertIn("{path}", values[0])
        paragraph = flat(template.split(f"- `{COMMAND}` :", 1)[0].rstrip().rsplit("\n\n", 1)[-1])
        for phrase in (f"`{COMMAND}`", "un seul argument", "jamais par un shell"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, paragraph)

    def test_a77_the_template_says_a_refused_zone_or_a_failure_leaves_only_that_file_unlabelled(self) -> None:
        """F-0003 A77: the `zone-command` paragraph says the file keeps no label and is named, and that the other files' labels are posted."""
        template = TEMPLATE.read_text(encoding="utf-8")
        paragraph = flat(template.split(f"- `{COMMAND}` :", 1)[0].rstrip().rsplit("\n\n", 1)[-1])
        for phrase in ("sans l'étiquette de ce fichier", "`IGNOREE`", "les autres fichiers gardent les leurs"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, paragraph)


class WithoutAKeyNoLabelIsPosted(unittest.TestCase):
    def absent(self, name: str) -> str:
        return f"sans objet (clé `{name}` absente)"

    def test_a79_a_ticket_without_the_zones_key_gets_no_label_and_the_output_says_so(self) -> None:
        """F-0003 A79: no `zones`: « sans objet (clé `zones` absente) », exit 0, and `gh` is never called."""
        with tempfile.TemporaryDirectory() as tmp:
            usine = project(Path(tmp), key(COMMAND, "echo {path}"))
            gh = FakeGh()
            code, out = run_main(["ticket", "7", "--zone", "hooks", "--usine", str(usine), "--apply"], gh)
        self.assertEqual(code, 0, out)
        self.assertIn(self.absent(ZONES), out)
        self.assertEqual(gh.calls, [])

    def test_a79_a_ticket_without_the_command_key_gets_no_label_either(self) -> None:
        """F-0003 A79: no `zone-command`: a ticket whose zones are all valid still gets no label, and the output names the key."""
        with tempfile.TemporaryDirectory() as tmp:
            usine = project(Path(tmp), key(ZONES, "hooks"))
            gh = FakeGh()
            code, out = run_main(["ticket", "7", "--zone", "hooks", "--usine", str(usine), "--apply"], gh)
        self.assertEqual(code, 0, out)
        self.assertIn(self.absent(COMMAND), out)
        self.assertEqual(gh.calls, [])

    def test_a79_a_pull_request_without_one_key_gets_no_label_and_each_missing_key_is_named(self) -> None:
        """F-0003 A79: a pull request, with `zones` absent, `zone-command` absent, or both: no `gh` call, one line per absent key."""
        cases = {
            "zones": ([key(COMMAND, "echo {path}")], [ZONES]),
            "command": ([key(ZONES, "docs")], [COMMAND]),
            "both": ([], [ZONES, COMMAND]),
        }
        for label, (lines, names) in cases.items():
            with self.subTest(absent=label), tempfile.TemporaryDirectory() as tmp:
                usine = project(Path(tmp), *lines)
                gh = FakeGh(files=("docs/a.md",))
                code, out = run_main(["pr", "9", "--root", tmp, "--usine", str(usine), "--apply"], gh)
                self.assertEqual(code, 0, out)
                for name in names:
                    self.assertIn(self.absent(name), out)
                self.assertEqual(gh.calls, [])

    def test_a79_no_default_value_stands_in_for_a_missing_key(self) -> None:
        """F-0003 A79: a configuration without the keys is read as two absent keys and not as a default zone or command."""
        with tempfile.TemporaryDirectory() as tmp:
            usine = project(Path(tmp), "Prose only.")
            gh = FakeGh(files=("docs/a.md",))
            code, out = run_main(["pr", "9", "--root", tmp, "--usine", str(usine), "--apply"], gh)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("sans objet"), 2)
        self.assertEqual(gh.calls, [])

    def test_a79_the_process_says_sans_objet_without_the_keys(self) -> None:
        """F-0003 A79: the script as a process, on a project with neither key: exit 0 and the lines on stdout."""
        with tempfile.TemporaryDirectory() as tmp:
            usine = project(Path(tmp), "Prose only.")
            done = subprocess.run(
                [sys.executable, str(SCRIPT), "pr", "9", "--root", tmp, "--usine", str(usine), "--apply"],
                capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(self.absent(ZONES), done.stdout)
        self.assertIn(self.absent(COMMAND), done.stdout)

    def test_a79_a_repeated_zone_command_line_makes_the_command_that_reads_it_fail(self) -> None:
        """F-0003 A79: two `zone-command` lines: exit 2, the message names the key and the count, nothing is called, for `pr` and for `ticket`."""
        for argv in (["pr", "9"], ["ticket", "7", "--zone", "docs"]):
            with self.subTest(command=argv[0]), tempfile.TemporaryDirectory() as tmp:
                usine = project(Path(tmp), key(ZONES, "docs"), key(COMMAND, "echo {path}"), key(COMMAND, "cat {path}"))
                gh = FakeGh(files=("docs/a.md",))
                code, out = run_main([*argv, "--root", tmp, "--usine", str(usine), "--apply"], gh)
                self.assertEqual(code, 2, out)
                self.assertIn(f"`{COMMAND}` : une seule ligne attendue, 2 lignes déclarées", out)
                self.assertEqual(gh.calls, [])


class TheCutSaysTheAbsentKeys(unittest.TestCase):
    def test_a79_the_cut_says_the_step_is_without_object_when_a_key_is_absent(self) -> None:
        """F-0003 A79: the rule « Les zones. » of the cut names both keys and the « sans objet » line, with no label posted."""
        cut = flat(SKILL.read_text(encoding="utf-8").split("6. **Découper**", 1)[1].split("**The budget.**", 1)[0])
        rule = cut.split("**Les zones.**", 1)[1].split("- **", 1)[0]
        for phrase in (f"`{COMMAND}`", "sans objet (clé `<nom>` absente)", "aucune étiquette", "aucune valeur"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, rule)


PAGE = support.REPO_ROOT / "docs" / "usine-autonome.md"
CHANGELOG = support.REPO_ROOT / "CHANGELOG.md"


class ThePageAndTheChangelogSayIt(unittest.TestCase):
    def test_a79_the_page_lists_both_keys_and_words_the_absent_keys_and_the_repeated_line(self) -> None:
        """F-0003 A79: `docs/usine-autonome.md` has a row per key and a section with the scripts, the refusals and the absences."""
        text = PAGE.read_text(encoding="utf-8")
        for name in (ZONES, COMMAND):
            with self.subTest(row=name):
                self.assertEqual(len([line for line in text.splitlines() if line.startswith(f"| `{name}` |")]), 1)
        section = flat(text).split("## Les zones d'un ticket et d'une PR", 1)[1].split(" ## ", 1)[0]
        for phrase in (
            "`zone_labels.py ticket <n>",
            "`zone_labels.py pr <n>`",
            "jamais créée",
            "sans objet (clé `zones` absente)",
            "sans objet (clé `zone-command` absente)",
            "ligne répétée de `zone-command` fait échouer",
            "un seul argument",
            "script ne retire",
            "Windows",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)

    def test_a77_the_page_says_the_pull_request_is_labelled_file_by_file_and_the_exit_code_3(self) -> None:
        """F-0003 A77: the section says that a refused zone, a failure or a timeout leaves only that file unlabelled, names the `IGNOREE` line and the code 3."""
        section = flat(PAGE.read_text(encoding="utf-8")).split("## Les zones d'un ticket et d'une PR", 1)[1].split(" ## ", 1)[0]
        for phrase in (
            "fichier par fichier",
            "`IGNOREE: <chemin> : <raison>`",
            "sort alors en 3",
            "les étiquettes des autres fichiers sont posées",
            "qui compte comme un échec de ce fichier",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)
        self.assertNotIn("sans rien poser", section)
        self.assertNotIn("rien n'est posé, et l'étiquette", section)

    def test_a79_the_changelog_entry_names_the_keys_the_script_and_what_was_not_tried(self) -> None:
        """F-0003 A79: the unreleased entry of the CHANGELOG says what the two keys do, and that Windows was not run."""
        entries = re.split(r"^(?=## \[)", CHANGELOG.read_text(encoding="utf-8"), flags=re.MULTILINE)
        brought = [flat(entry) for entry in entries if f"`{ZONES}`" in entry and entry.startswith("## [")]
        self.assertTrue(brought, f"no entry of the CHANGELOG names the key `{ZONES}`")
        for phrase in (f"`{COMMAND}`", "`zone_labels.py`", "sans objet (clé `<nom>` absente)", "jamais créée", "Windows"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, brought[0])

    def test_a77_the_changelog_says_the_pull_request_is_labelled_file_by_file(self) -> None:
        """F-0003 A77: the unreleased entry says `zone_labels.py pr` skips a file, names it `IGNOREE`, exits 3, and that it corrects the first version of the script."""
        entries = re.split(r"^(?=## \[)", CHANGELOG.read_text(encoding="utf-8"), flags=re.MULTILINE)
        brought = [flat(entry) for entry in entries if f"`{ZONES}`" in entry and entry.startswith("## [")]
        self.assertTrue(brought)
        for phrase in ("fichier par fichier", "`IGNOREE: <chemin> : <raison>`", "code 3", "La première version du script refusait l'appel entier"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, brought[0])
