"""An isolated Git repository and linked worktree for trial contract tests."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401
from trial.policy import Request, prepare


class TrialFixture(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        environment = mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        for key in list(os.environ):
            if key.startswith(("CLAUDE_", "GIT_")):
                del os.environ[key]
        os.environ.update(HOME=str(self.home), USERPROFILE=str(self.home))
        self.root = self.home / "repo"
        self.root.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "trial-test")
        self.git("config", "user.email", "")
        folder = self.root / "docs" / "agents"
        folder.mkdir(parents=True)
        (folder / "usine.md").write_text("- `zones` : `scripts | plugins/forge/scripts/`\n", encoding="utf-8")
        (folder / "usine-gardes.md").write_text("- `agent-slots` : `2`\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "Initial test policy")
        self.base = self.git("rev-parse", "HEAD")
        self.worktree = self.home / "ticket"
        self.git("worktree", "add", "--detach", str(self.worktree), self.base)
        self.request = Request(self.worktree, "471", "codex", self.base)
        self.ticket = {"number": 471, "state": "OPEN", "labels": [{"name": "zone:scripts"}], "body": ""}

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=self.root, capture_output=True, text=True, check=True,
        ).stdout.strip()

    def prepare(self):
        return prepare(self.request, lambda number: self.ticket, lambda tool: "test-version")

