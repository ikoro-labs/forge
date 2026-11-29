"""F-0003 A78 (ikoro-labs/forge#409, part b): no script that CI or `forge:qc-gate` runs reads a `zone:` label.

The `zone:` labels steer the dispatcher and the human's view of a pull request; they are free labels any agent
can post. A check that read one could be opened or shut by whoever posts it, so the checks stay blind to them.

The scripts are found, not listed: those the workflows of `.github/workflows/`, the agent
`plugins/forge/agents/qc-gate.md` and the configuration of `docs/agents/` name (`scripts/<name>.py`), then every
module of `plugins/forge/scripts/` and `plugins/forge/hooks/` they import, since an import runs its code too.
`zone_labels.py`, the script that posts the labels, is not one of them: no workflow, no gate probe and no key
names it, and none of those scripts imports it; the test says so.

The seam is the text of the scripts, as the neighbouring content tests read it. The guard is proved by mutation:
the same check run on a copy of the texts where one script (a direct one, a transitive one) reads `zone:` names it.
"""

import re
import unittest
from pathlib import Path

import support

REPO = support.REPO_ROOT
PLUGIN = support.PLUGIN
FOLDERS = (PLUGIN / "scripts", PLUGIN / "hooks")
# Where a script is named: the workflows, the gate, the keys of the project.
NAMING = (
    *sorted((REPO / ".github" / "workflows").glob("*.yml")),
    PLUGIN / "agents" / "qc-gate.md",
    *sorted((REPO / "docs" / "agents").glob("*.md")),
)
NAMED = re.compile(r"scripts/([A-Za-z0-9_]+)\.py")
IMPORTED = re.compile(r"^[ \t]*(?:import|from)[ \t]+([A-Za-z0-9_]+(?:[ \t]*,[ \t]*[A-Za-z0-9_]+)*)", re.MULTILINE)
# A `zone:` label read or built: the literal, or the word quoted on its own (`"zone" + ":"`, `f"zone{sep}"`).
ZONE_LABEL = re.compile(r"(?<![A-Za-z_])zone[ \t]*:|[\"']zone[\"']|zone%3A", re.IGNORECASE)


def module_path(name: str) -> Path | None:
    for folder in FOLDERS:
        candidate = folder / f"{name}.py"
        if candidate.is_file():
            return candidate
    return None


def scripts_run() -> dict[str, str]:
    """The text of each script CI or the gate run, by file name, with the modules they import."""
    pending = [
        PLUGIN / "scripts" / f"{name}.py"
        for path in NAMING
        for name in NAMED.findall(path.read_text(encoding="utf-8"))
        if (PLUGIN / "scripts" / f"{name}.py").is_file()
    ]
    texts: dict[str, str] = {}
    while pending:
        path = pending.pop()
        if path.name in texts:
            continue
        texts[path.name] = path.read_text(encoding="utf-8")
        for group in IMPORTED.findall(texts[path.name]):
            for name in (part.strip() for part in group.split(",")):
                found = module_path(name)
                if found is not None:
                    pending.append(found)
    return texts


def reading_a_zone_label(texts: dict[str, str]) -> list[str]:
    """The names of the scripts of `texts` that read or build a `zone:` label."""
    return sorted(name for name, text in texts.items() if ZONE_LABEL.search(text))


class NoCheckReadsAZoneLabel(unittest.TestCase):
    def test_a78_no_script_that_ci_or_the_gate_run_reads_a_zone_label(self) -> None:
        """F-0003 A78: none of the scripts CI and `forge:qc-gate` run, nor of the modules they import, reads `zone:`."""
        self.assertEqual(reading_a_zone_label(scripts_run()), [])

    def test_a78_the_set_is_the_gate_probes_and_what_they_import_and_not_the_poster_of_the_labels(self) -> None:
        """F-0003 A78: the search finds the probes of the gate and their imports, so that an empty answer is not a blind one."""
        names = set(scripts_run())
        for expected in ("bounded_run.py", "never_weaken.py", "base_replay.py", "commit_replay.py", "usine.py"):
            with self.subTest(script=expected):
                self.assertIn(expected, names)
        self.assertNotIn("zone_labels.py", names)

    def test_a78_a_direct_script_that_reads_zone_is_named(self) -> None:
        """F-0003 A78: `never_weaken.py`, which the gate runs, mutated to read `zone:hooks`, is the one the test names."""
        texts = scripts_run()
        texts["never_weaken.py"] += '\nBLOCKING = "zone:hooks"\n'
        self.assertEqual(reading_a_zone_label(texts), ["never_weaken.py"])

    def test_a78_a_module_that_a_script_imports_and_that_reads_zone_is_named(self) -> None:
        """F-0003 A78: `usine.py`, imported by the probes, mutated to build the label from two strings, is named."""
        texts = scripts_run()
        texts["usine.py"] += '\nLABEL = "zone" + ":" + "hooks"\n'
        self.assertEqual(reading_a_zone_label(texts), ["usine.py"])

    def test_a78_the_poster_of_the_labels_is_what_the_check_would_name_were_it_in_the_set(self) -> None:
        """F-0003 A78: `zone_labels.py` does read `zone:`: it is outside the set by construction, and the check can tell."""
        poster = (PLUGIN / "scripts" / "zone_labels.py").read_text(encoding="utf-8")
        self.assertEqual(reading_a_zone_label({"zone_labels.py": poster}), ["zone_labels.py"])
