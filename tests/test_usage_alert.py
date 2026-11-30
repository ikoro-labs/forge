"""ikoro-labs/forge#424 A8: the weekly usage alerts at the threshold of the key `weekly-usage-alert`, and blocks nothing.

The seam of the behaviour is `usage_alert.main` on a temporary repository that declares the key, with a fixed
clock, a stand-in `gh` and a stand-in reading; the reading itself runs against a fake `claude` on the PATH. The
seam of the rules is the text the model reads: the skill, the template and the page of the factory. What these
miss: the output of a later `claude`, a real `gh`, and that a session runs the script. Every figure is made up.
"""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import support
import usage_alert
from test_usine_guard_file import USINE, entry, project

KEY = "weekly-usage-alert"
NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
SAID = "forge (usage_alert): weekly usage {} %, threshold 80 %. Nothing blocked."


def printed(percent: int, resets: str = " · resets Dec 4, 10am (Europe/Paris)") -> str:
    return f"Current session: 3% used\nCurrent week (all models): {percent}% used{resets}\nCurrent week (Other): 99% used\n"


def comment(window: str = "Dec 4", age: float = 1, association: str = "OWNER", login: str = "someone") -> dict:
    return {
        "body": f"{SAID.format(81)}\n<!-- forge-usage-alert week: {window} -->",
        "created_at": (NOW - timedelta(days=age)).isoformat(),
        "author_association": association,
        "user": {"login": login},
    }


class Gh:
    """The calls of the script: it answers the comments of the issue and keeps what is written."""

    def __init__(self, comments: tuple[dict, ...] = (), fail: bool = False) -> None:
        self.comments, self.fail = list(comments), fail
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], cwd: Path) -> str:
        self.calls.append(argv)
        if self.fail:
            raise RuntimeError("`gh api` a échoué : refus")
        return "{}" if "POST" in argv else json.dumps(self.comments)

    def writes(self) -> list[tuple[str, str]]:
        return [(argv[4].rsplit("/", 1)[1], argv[6]) for argv in self.calls if "POST" in argv]


class UsageCase(unittest.TestCase):
    def alert(self, gh: Gh, output: str, lines: str = entry(KEY, "80")) -> tuple[int, str, str, mock.Mock]:
        read = mock.Mock(return_value=output)
        out, err = io.StringIO(), io.StringIO()
        with project({USINE: lines}) as where, redirect_stdout(out), redirect_stderr(err):
            code = usage_alert.main([str(where), "7"], gh, read, NOW)
        return code, out.getvalue(), err.getvalue(), read


class TheThreshold(UsageCase):
    def test_424_a8_below_the_threshold_exits_0_and_writes_nothing(self) -> None:
        """#424 A8: 79 % under a threshold of 80: code 0, no `gh` call, whatever one model alone has used."""
        gh = Gh()
        code, out, err, _ = self.alert(gh, printed(79))
        self.assertEqual((code, gh.calls), (0, []), err)
        self.assertIn("79 %", out)

    def test_424_a8_at_the_threshold_the_tracking_issue_gets_the_label_and_the_comment(self) -> None:
        """#424 A8: 80 % of 80: code 1, the label, then the exact message with the marker of the week, on issue 7."""
        gh = Gh()
        code, out, err, _ = self.alert(gh, printed(80))
        self.assertEqual(code, 1, err)
        self.assertEqual(
            gh.writes(),
            [("labels", "labels[]=needs-your-attention"), ("comments", f"body={SAID.format(80)}\n<!-- forge-usage-alert week: Dec 4 -->")],
        )
        self.assertTrue(all("issues/7/" in argv[-3] for argv in gh.calls if "POST" in argv))
        self.assertIn(SAID.format(80), out, "the pass report takes the line from the output")

    def test_424_a8_a_week_already_alerted_is_not_alerted_again(self) -> None:
        """#424 A8: weekly: a comment of the same week, from the repository or the agents' account, keeps the next call quiet."""
        agent = entry(KEY, "80") + entry("agent-login", "forge-bot[bot]")
        cases = {
            "same week": (comment(), printed(85)),
            "week not printed now": (comment(), printed(85, "")),
            "week not printed then": (comment("?"), printed(85)),
            "the App of the agents": (comment(association="NONE", login="forge-bot[bot]"), printed(85)),
        }
        for name, (found, output) in cases.items():
            with self.subTest(name):
                gh = Gh((found,))
                code, out, _, _ = self.alert(gh, output, agent)
                self.assertEqual((code, gh.writes()), (1, []))
                self.assertIn(SAID.format(85), out)

    def test_424_a8_another_week_an_old_comment_or_a_stranger_does_not_silence_it(self) -> None:
        """#424 A8: the next window, a comment of 7 days, and the marker a stranger copies on a public issue: alerted."""
        cases = {"next week": comment("Nov 27"), "7 days old": comment(age=7), "a stranger": comment(association="NONE")}
        for name, found in cases.items():
            with self.subTest(name):
                gh = Gh((found,))
                code, _, err, _ = self.alert(gh, printed(85))
                self.assertEqual((code, [what for what, _ in gh.writes()]), (1, ["labels", "comments"]), err)

    def test_424_a8_a_gh_that_fails_still_answers_reached(self) -> None:
        """#424 A8: nothing blocked: the code stays 1, the failure is said, no traceback."""
        code, out, err, _ = self.alert(Gh(fail=True), printed(90))
        self.assertEqual(code, 1)
        self.assertIn(SAID.format(90), out)
        self.assertIn("gh en échec", err)


class UnreadAndTheKey(UsageCase):
    def test_424_a8_a_usage_that_is_not_read_says_so_and_exits_3(self) -> None:
        """#424 A8: nothing printed, or one model's line only: `Weekly usage unread`, code 3, no write."""
        for output in ("", "Current week (Other): 99% used\n", "Please run /login\n"):
            with self.subTest(output=output):
                gh = Gh()
                code, out, _, _ = self.alert(gh, output)
                self.assertEqual((code, gh.calls), (3, []))
                self.assertIn("Weekly usage unread", out)

    def test_424_a8_without_the_key_nothing_is_read(self) -> None:
        """#424 A8: no default threshold: « sans objet », code 0, `claude` is not called."""
        code, out, _, read = self.alert(Gh(), printed(99), "")
        self.assertEqual((code, read.call_count), (0, 0))
        self.assertIn(f"sans objet (clé `{KEY}` absente)", out)

    def test_424_a8_a_key_that_cannot_be_read_exits_2(self) -> None:
        """#424 A8: 0, above 100, not an integer, repeated: code 2, the key named, nothing read."""
        for lines in (*(entry(KEY, value) for value in ("0", "101", "80 %", "high")), entry(KEY, "80") * 2):
            with self.subTest(lines=lines):
                code, _, err, read = self.alert(Gh(), printed(99), lines)
                self.assertEqual((code, read.call_count), (2, 0))
                self.assertIn(KEY, err)

    def test_424_a8_a_wrong_call_exits_2(self) -> None:
        """#424 A8: no tracking issue: code 2."""
        done = subprocess.run(  # noqa: S603 - fixed argv
            [sys.executable, str(support.PLUGIN / "scripts" / "usage_alert.py"), "."],
            capture_output=True, text=True, check=False, timeout=60,
        )  # fmt: skip
        self.assertEqual(done.returncode, 2, done.stderr)


@unittest.skipUnless(os.name == "posix", "the fake `claude` is a script the PATH of a POSIX system runs")
class TheReading(unittest.TestCase):
    def reading(self, body: str) -> str:
        """What `read_usage` answers when the `claude` of the PATH runs `body`."""
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder) / "claude"
            fake.write_text(f"#!{sys.executable}\nimport os, sys, time\n{body}\n", encoding="utf-8")
            fake.chmod(0o755)
            with mock.patch.dict(os.environ, {"PATH": folder}):
                return usage_alert.read_usage()

    def test_424_a8_claude_is_asked_usage_apart_from_the_project(self) -> None:
        """#424 A8: `claude -p /usage`, from a temporary folder removed afterwards, with no input."""
        answered = self.reading("print(sys.argv[1:]); print(os.getcwd()); print(repr(sys.stdin.read()))").splitlines()
        self.assertEqual((answered[0], answered[2]), ("['-p', '/usage']", "''"))
        self.assertNotEqual(Path(answered[1]).resolve(), Path.cwd().resolve())
        self.assertFalse(Path(answered[1]).exists())

    def test_424_a8_a_claude_that_fails_or_does_not_end_reads_nothing(self) -> None:
        """#424 A8: 20 s at most; a failure or a delay passed is a usage unread, never a figure."""
        self.assertEqual(usage_alert.TIMEOUT, 20)
        self.assertEqual(self.reading(f"print({printed(90)!r}); sys.exit(1)"), "")
        with mock.patch.object(usage_alert, "TIMEOUT", 1):
            self.assertEqual(self.reading(f"print({printed(90)!r}, flush=True); time.sleep(30)"), "")

    def test_424_a8_no_claude_on_the_path_reads_nothing(self) -> None:
        """#424 A8: a host without `claude`: unread."""
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"PATH": folder}):
            self.assertEqual(usage_alert.read_usage(), "")


def flat(*parts: str) -> str:
    return " ".join(support.REPO_ROOT.joinpath(*parts).read_text(encoding="utf-8").split())


class TheTextsSayIt(unittest.TestCase):
    def test_424_a8_the_template_gives_the_key_its_form(self) -> None:
        """#424 A8: the key has its line and its absence in the template."""
        text = (support.PLUGIN / "templates" / "usine.md").read_text(encoding="utf-8")
        self.assertIn(f"- `{KEY}` : `<80>`", text)
        self.assertIn(f"sans objet (clé `{KEY}`", " ".join(text.split()))

    def test_424_a8_the_session_reads_the_usage_at_the_start_and_after_each_merge_and_reports_it(self) -> None:
        """#424 A8: step 0 runs the script and blocks nothing; the report carries the line, unread included."""
        skill = flat("plugins", "forge", "skills", "feature-build", "SKILL.md")
        step = skill.split("**L'usage de la semaine.**", 1)[1].split("## 1. L'état des tickets", 1)[0]
        for phrase in ("usage_alert.py\" <projet> <suivi>", "après chaque fusion", "n'arrête rien", f"sans objet (clé `{KEY}` absente)"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, step)
        self.assertIn("`Weekly usage unread`", skill.split("## 6.", 1)[1])
        self.assertIn("`forge (usage_alert):`", skill.split("**Les questions restées sans réponse.**", 1)[1].split("## 1.", 1)[0])

    def test_424_a8_the_page_lists_the_key_the_codes_and_what_was_not_tried(self) -> None:
        """#424 A8: a row for the key; the four codes and the source of the figure."""
        page = (support.REPO_ROOT / "docs" / "usine-autonome.md").read_text(encoding="utf-8")
        self.assertEqual(len([line for line in page.splitlines() if line.startswith(f"| `{KEY}` |")]), 1)
        section = " ".join(page.split()).split("## Les alertes d'inactivité et d'usage", 1)[1].split(" ## ", 1)[0]
        for phrase in ("`claude -p /usage`", "`Weekly usage unread`", "0 sous le seuil", "3 usage non lu"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, section)


if __name__ == "__main__":
    unittest.main()
