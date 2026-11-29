"""F-0003, ikoro-labs/forge#455: what a run of `dispatch-command` is given, and the line its end leaves in the trace.

The criteria cited here (`#455 A<n>`) are those of the ticket, not those of the spec of the feature. Every tick runs
on a temporary repository under a temporary HOME, with a stand-in `gh`; no agent and no `claude` is ever started.
"""

import os
import unittest

import support  # noqa: F401  (puts the plugin's hooks and scripts on the import path)
from test_dispatch_claim import IDENTITY, ClaimCase, claimed
from test_dispatch_tick import Gh, Launch, ticket, world
from test_usine_guard_file import project

CEILING = "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS"


class BackgroundCeiling(ClaimCase):
    def test_455_a1_a_claim_and_a_relaunch_wait_two_hours_for_background_work(self) -> None:
        """F-0003, #455 A1: the environment of the run holds the ceiling, over an inherited one, with the App's too."""
        self.with_fake_gh()
        for name, issue, identity, inherited in (
            ("claim", ticket(12), None, None),
            ("claim, inherited", ticket(12), None, "600000"),
            ("relaunch", claimed(), None, "0"),
            ("claim, identity of the App", ticket(12), IDENTITY, None),
        ):
            self.launch = Launch(pid=self.agent_pid())
            with self.subTest(name), project(world(cap="3", identity=identity)) as where:
                if name == "relaunch":
                    self.put_lock(where)
                os.environ.pop(CEILING, None)
                if inherited is not None:
                    os.environ[CEILING] = inherited
                code, _, err, _ = self.tick(where, Gh([issue]))
                self.assertEqual([call[2].get(CEILING) for call in self.launch.calls], ["7200000"], f"{code} {err}")


if __name__ == "__main__":
    unittest.main()
