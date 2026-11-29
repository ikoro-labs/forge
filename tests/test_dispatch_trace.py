"""F-0003 A41, G3, T10 (ikoro-labs/forge#407, part 8a): the dispatcher's trace line.

`dispatch_trace.write` adds one JSON line to `~/.claude/hooks/state/dispatch/<day>.jsonl`: `date`, `project`,
`event`, then the fields of the event that its whitelist names, and nothing else, so that no token, command or
comment reaches the file. A failure to write is silent. Every test runs under an isolated HOME and USERPROFILE,
without the CLAUDE_ or GIT_ variables of the session, and writes nothing in the real `~/.claude`.
"""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (puts the plugin's hooks and scripts on the import path)
from dispatch_trace import write

PROJECT = Path("/work/demo")


class TraceLine(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.home, True)
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in [key for key in os.environ if key.startswith(("CLAUDE_", "GIT_"))]:
            del os.environ[name]
        os.environ.update(HOME=str(self.home), USERPROFILE=str(self.home))
        self.folder = self.home / ".claude" / "hooks" / "state" / "dispatch"

    def lines(self) -> list[dict]:
        found: list[dict] = []
        for path in sorted(self.folder.glob("*.jsonl")):
            found.extend(json.loads(raw) for raw in path.read_text(encoding="utf-8").splitlines())
        return found

    def test_a41_a_tick_line_says_ready_free_and_launched(self) -> None:
        """F-0003 A41, G3: the line holds the date, the project, the event, then the three counts."""
        write("tick", PROJECT, ready=3, free=2, launched=0)
        [line] = self.lines()
        self.assertEqual(line["event"], "tick")
        self.assertEqual(line["project"], str(PROJECT))
        self.assertEqual((line["ready"], line["free"], line["launched"]), (3, 2, 0))
        self.assertRegex(line["date"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")

    def test_a41_the_file_is_the_day_of_the_line_and_each_write_adds_a_line(self) -> None:
        """F-0003 G3: `<AAAA-MM-JJ>.jsonl`, one line per event."""
        write("tick", PROJECT, ready=0, free=1, launched=0)
        write("tick", PROJECT, launched=0, reason="paused")
        files = list(self.folder.glob("*.jsonl"))
        self.assertEqual(len(files), 1)
        self.assertRegex(files[0].name, r"^\d{4}-\d{2}-\d{2}\.jsonl$")
        self.assertEqual(len(self.lines()), 2)

    def test_t10_a_field_outside_the_whitelist_is_never_written(self) -> None:
        """F-0003 T10: a token, a command or a comment passed as a field of its own does not reach the file."""
        write("tick", PROJECT, ready=1, free=1, launched=0, token="ghs_SECRET", command="claude -p secret", body="text")
        text = "".join(path.read_text(encoding="utf-8") for path in self.folder.glob("*.jsonl"))
        self.assertNotIn("ghs_SECRET", text)
        self.assertNotIn("claude -p", text)
        self.assertNotIn("body", text)
        self.assertEqual(sorted(self.lines()[0]), ["date", "event", "free", "launched", "project", "ready"])

    def test_t10_a_reason_outside_the_known_ones_is_never_written(self) -> None:
        """F-0003 T10: the `reason` of a tick is one of four words, so a text cannot ride on it."""
        write("tick", PROJECT, launched=0, reason="ghs_SECRET and the whole command")
        [line] = self.lines()
        self.assertNotIn("reason", line)
        self.assertNotIn("ghs_SECRET", json.dumps(line))

    def test_g3_the_four_reasons_of_a_tick_are_written(self) -> None:
        """F-0003 G3: `paused`, `autonomy`, `sans objet` and `gh`."""
        for reason in ("paused", "autonomy", "sans objet", "gh"):
            write("tick", PROJECT, launched=0, reason=reason)
        self.assertEqual([line["reason"] for line in self.lines()], ["paused", "autonomy", "sans objet", "gh"])

    def test_t10_a_value_that_is_not_a_number_or_a_text_is_never_written(self) -> None:
        """F-0003 T10: a list or a mapping under a whitelisted name is dropped."""
        write("tick", PROJECT, ready=[1, 2], free={"a": "ghs_SECRET"}, launched=0)
        [line] = self.lines()
        self.assertEqual(sorted(line), ["date", "event", "launched", "project"])

    def test_g3_an_event_the_whitelist_does_not_know_writes_nothing(self) -> None:
        """F-0003 G3: only the events the whitelist names have a line (the six of the spec, and `end` of #455)."""
        write("launch", PROJECT, ticket=12)
        self.assertEqual(self.lines(), [])

    def test_g3_the_other_events_keep_their_own_fields(self) -> None:
        """F-0003 G3: `claim` takes `ticket` and `attempt`, and `ready` is not one of them."""
        write("claim", PROJECT, ticket=12, attempt=1, ready=4)
        [line] = self.lines()
        self.assertEqual((line["ticket"], line["attempt"]), (12, 1))
        self.assertNotIn("ready", line)

    def test_g3_a_recommendation_is_its_first_line_cut_at_200_characters(self) -> None:
        """F-0003 G3: the question line holds the first line of the recommendation, not the comment."""
        write("question", PROJECT, item=12, case="P1", recommendation="x" * 300 + "\nsecond line", action="post-default")
        [line] = self.lines()
        self.assertEqual(line["recommendation"], "x" * 200)

    def test_g3_a_failure_to_write_is_silent(self) -> None:
        """F-0003 G3: a trace that cannot be written changes no decision: no exception reaches the tick."""
        (self.home / ".claude" / "hooks" / "state").mkdir(parents=True)
        (self.home / ".claude" / "hooks" / "state" / "dispatch").write_text("a file, not a folder", encoding="utf-8")
        write("tick", PROJECT, ready=1, free=1, launched=0)  # must not raise


if __name__ == "__main__":
    unittest.main()
