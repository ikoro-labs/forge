"""F-0003 A54, A42 (ikoro-labs/forge#407, part 8b): the claim of the local lock on a ticket.

`agent_lock.claim` creates the lock file of a ticket by `O_CREAT | O_EXCL`, with the pid of the tick; a lock held
by a live process, or one that cannot be read, raises `LockHeld`; a dead lock is taken over, and never in a way that
displaces a live lock another tick has just created. `attach` then writes the pid of the launched agent. Every test
runs under an isolated HOME and USERPROFILE, without the CLAUDE_ or GIT_ variables of the session.
"""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from hashlib import blake2b
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (puts the plugin's hooks and scripts on the import path)
from agent_lock import LockHeld, _peek, attach, claim, held, lock_path, read, status
from handoff_header import process_start

HOOKS = Path(__file__).resolve().parents[1] / "plugins" / "forge" / "hooks"


class LockCase(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.home, True)
        self.repo = self.home / "demo"
        (self.repo / ".git").mkdir(parents=True)
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in [key for key in os.environ if key.startswith(("CLAUDE_", "GIT_"))]:
            del os.environ[name]
        os.environ.update(HOME=str(self.home), USERPROFILE=str(self.home))
        self.sleepers: list[subprocess.Popen[bytes]] = []
        self.addCleanup(self.stop_sleepers)

    def stop_sleepers(self) -> None:
        for process in self.sleepers:
            process.kill()
            process.wait()

    def live_pid(self) -> int:
        """A second live process, so that two ticks of one test have two pids."""
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.sleepers.append(process)
        return process.pid

    def dead_pid(self) -> int:
        process = subprocess.Popen([sys.executable, "-c", "pass"])
        process.wait()
        return process.pid

    def write_lock(self, ticket: str, pid: int, text: str | None = None) -> None:
        """A lock as an earlier tick wrote it; `text` replaces the whole file."""
        path = lock_path(self.repo, ticket)
        path.parent.mkdir(parents=True, exist_ok=True)
        fields = {"ticket": ticket, "pid": pid, "start": process_start(pid), "name": "forge-dispatch-old", "worktree": "", "zones": [], "since": "2026-11-01T00:00:00+00:00"}
        path.write_text(json.dumps(fields) if text is None else text, encoding="utf-8")

    def lock_fields(self, ticket: str) -> dict:
        return json.loads(lock_path(self.repo, ticket).read_text(encoding="utf-8"))


class Claim(LockCase):
    def test_a54_a_free_ticket_gets_a_lock_with_the_pid_and_the_start_of_the_tick(self) -> None:
        """F-0003 A51, design section 3: one JSON file per ticket, the fields of the data model."""
        path = claim(self.repo, "12", os.getpid(), "forge-dispatch-12")
        self.assertEqual(path, lock_path(self.repo, "12"))
        fields = self.lock_fields("12")
        self.assertEqual((fields["ticket"], fields["pid"], fields["start"]), ("12", os.getpid(), process_start(os.getpid())))
        self.assertEqual((fields["name"], fields["worktree"], fields["zones"]), ("forge-dispatch-12", "", []))
        self.assertRegex(fields["since"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
        self.assertEqual([lock.ticket for lock in held(self.repo)], ["12"])

    def test_a54_a_lock_held_by_a_live_pid_raises_and_stays_untouched(self) -> None:
        """F-0003 A54: no second agent for a ticket whose lock names a live pid."""
        self.write_lock("12", os.getpid())
        before = lock_path(self.repo, "12").read_bytes()
        with self.assertRaises(LockHeld):
            claim(self.repo, "12", self.live_pid(), "forge-dispatch-12")
        self.assertEqual(lock_path(self.repo, "12").read_bytes(), before)

    def test_a54_a_lock_that_cannot_be_read_raises(self) -> None:
        """F-0003 A54 and design section 3: an unreadable lock counts as held, the prudent side."""
        self.write_lock("12", os.getpid(), text="{broken")
        with self.assertRaises(LockHeld):
            claim(self.repo, "12", os.getpid(), "forge-dispatch-12")
        self.assertEqual(lock_path(self.repo, "12").read_text(encoding="utf-8"), "{broken")

    def test_a54_a_pid_reused_by_another_process_is_a_dead_lock(self) -> None:
        """F-0003 A52: the pid lives but its start time is not the recorded one: the lock is dead and taken over."""
        self.write_lock("12", os.getpid())
        fields = self.lock_fields("12") | {"start": "1"}
        lock_path(self.repo, "12").write_text(json.dumps(fields), encoding="utf-8")
        claim(self.repo, "12", self.live_pid(), "forge-dispatch-12")
        self.assertEqual(self.lock_fields("12")["name"], "forge-dispatch-12")

    def test_a52_a_dead_lock_is_taken_over_by_the_new_tick(self) -> None:
        """F-0003 A52: the lock of a dead agent gives way, and the new lock names the new pid."""
        self.write_lock("12", self.dead_pid())
        tick = self.live_pid()
        claim(self.repo, "12", tick, "forge-dispatch-12")
        self.assertEqual(self.lock_fields("12")["pid"], tick)
        self.assertEqual(sorted(path.name for path in lock_path(self.repo, "12").parent.iterdir()), ["12.json"])

    def test_a42_two_ticks_that_both_read_the_dead_lock_leave_the_live_lock_of_the_first(self) -> None:
        """F-0003 A42, A54: tick B takes over and claims between the read of tick A and its takeover; A raises.

        Without a takeover that checks what it removes, A would unlink the live lock B has just created and
        write its own: two agents for one ticket.
        """
        self.write_lock("12", self.dead_pid())
        tick_a, tick_b = os.getpid(), self.live_pid()
        real = _peek
        intruded: list[Path] = []

        def peek(path: Path) -> bytes:
            raw = real(path)
            if not intruded:  # tick A has read the dead lock: tick B runs whole, then A goes on
                intruded.append(path)
                claim(self.repo, "12", tick_b, "forge-dispatch-b")
            return raw

        with mock.patch("agent_lock._peek", side_effect=peek), self.assertRaises(LockHeld):
            claim(self.repo, "12", tick_a, "forge-dispatch-a")
        self.assertEqual(intruded, [lock_path(self.repo, "12")])
        self.assertEqual((self.lock_fields("12")["pid"], self.lock_fields("12")["name"]), (tick_b, "forge-dispatch-b"))

    def test_a42_a_tick_that_holds_the_takeover_keeps_it_from_a_second_one_up_to_the_removal(self) -> None:
        """F-0003 A42: tick B comes after A's compare and before its removal; the mutex makes B raise, A wins.

        Kills: no mutex at all (`if False:` for the creation), and a live mutex owner stepped over. Either lets B
        remove the dead lock and create its own, which A then removes: two ticks that both believe they hold it.
        """
        self.write_lock("12", self.dead_pid())
        tick_a, tick_b = os.getpid(), self.live_pid()
        real = _peek
        reads: list[Path] = []

        def peek(path: Path) -> bytes:
            raw = real(path)
            reads.append(path)
            if len(reads) == 2:  # A's compare in `_free` is done, its `unlink` is next: B runs whole here
                with self.assertRaises(LockHeld):
                    claim(self.repo, "12", tick_b, "forge-dispatch-b")
            return raw

        with mock.patch("agent_lock._peek", side_effect=peek):
            claim(self.repo, "12", tick_a, "forge-dispatch-a")
        self.assertGreaterEqual(len(reads), 3, "B read the dead lock too, then gave up on the mutex")
        self.assertEqual((self.lock_fields("12")["pid"], self.lock_fields("12")["name"]), (tick_a, "forge-dispatch-a"))
        self.assertEqual(sorted(path.name for path in lock_path(self.repo, "12").parent.iterdir()), ["12.json"])

    def test_a42_a_takeover_mutex_that_cannot_be_read_holds_the_ticket(self) -> None:
        """F-0003 A42: a mutex file cut short (empty) names no owner; the taker must not step over it.

        Kills: an unreadable mutex stepped over (`owner is not None and owner.alive`), which lets two takers in.
        """
        self.write_lock("12", self.dead_pid())
        dead = lock_path(self.repo, "12").read_bytes()
        mutex = lock_path(self.repo, "12").with_name(f"12.json.takeover-{blake2b(dead, digest_size=8).hexdigest()}-0")
        mutex.write_bytes(b"")
        with self.assertRaises(LockHeld):
            claim(self.repo, "12", self.live_pid(), "forge-dispatch-12")
        self.assertEqual(lock_path(self.repo, "12").read_bytes(), dead)

    def test_a54_a_lock_released_between_the_failed_creation_and_the_read_is_claimed(self) -> None:
        """F-0003 A54: the holder released the lock after the claim found it and before the claim read it.

        Kills: the `continue` on `FileNotFoundError` turned into a raise, which fails a free ticket.
        """
        self.write_lock("12", os.getpid())
        real = _peek

        def peek(path: Path) -> bytes:
            path.unlink()  # the holder releases it now
            return real(path)

        tick = self.live_pid()
        with mock.patch("agent_lock._peek", side_effect=peek):
            claim(self.repo, "12", tick, "forge-dispatch-12")
        self.assertEqual(self.lock_fields("12")["pid"], tick)

    def test_a42_two_ticks_that_read_the_dead_lock_leave_exactly_one_winner(self) -> None:
        """F-0003 A42: both start from the same dead lock in processes of their own; one claims, the other raises."""
        self.write_lock("12", self.dead_pid())
        script = textwrap.dedent(
            f"""
            import os, sys
            sys.path.insert(0, {str(HOOKS)!r})
            import agent_lock
            print("ready", flush=True)
            sys.stdin.readline()  # every racer waits for the start, so that they run the claim together
            try:
                agent_lock.claim(agent_lock.Path({str(self.repo)!r}), "12", os.getpid(), "forge-dispatch-" + sys.argv[1])
                print("won", flush=True)
            except agent_lock.LockHeld:
                print("held", flush=True)
            sys.stdin.read()  # stay alive until the parent has every answer: a winner that exits leaves a dead lock
            """
        )
        env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home)}
        racers = [
            subprocess.Popen(
                [sys.executable, "-c", script, tag],
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
            )
            for tag in ("a", "b", "c", "d")
        ]
        outputs = [racer.stdout or io.StringIO() for racer in racers]
        for output in outputs:
            self.assertEqual(output.readline().strip(), "ready")
        for racer in racers:
            (racer.stdin or io.StringIO()).write("go\n")
            (racer.stdin or io.StringIO()).flush()
        outcomes = [output.readline().strip() for output in outputs]
        for racer in racers:
            racer.communicate(timeout=60)
        self.assertEqual(sorted(outcomes), ["held", "held", "held", "won"])

    def test_a52_a_tick_killed_in_the_middle_of_a_takeover_does_not_block_the_ticket(self) -> None:
        """F-0003 A52: the taker dies after it won the right to remove the dead lock; the next tick still takes over."""
        self.write_lock("12", self.dead_pid())
        script = textwrap.dedent(
            f"""
            import os, sys, pathlib
            sys.path.insert(0, {str(HOOKS)!r})
            import agent_lock
            pathlib.Path.unlink = lambda self, *args, **kwargs: os._exit(0)  # killed before the dead lock is removed
            agent_lock.claim(pathlib.Path({str(self.repo)!r}), "12", os.getpid(), "forge-dispatch-killed")
            """
        )
        env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home)}
        subprocess.run([sys.executable, "-c", script], env=env, check=True, timeout=60)
        self.assertEqual(self.lock_fields("12")["name"], "forge-dispatch-old", "the dead lock is still there")
        tick = self.live_pid()
        claim(self.repo, "12", tick, "forge-dispatch-12")
        self.assertEqual(self.lock_fields("12")["pid"], tick)

    def test_a54_a_claim_that_cannot_write_leaves_no_lock_behind(self) -> None:
        """F-0003 A51: a lock file half created would hold the ticket for good; it is removed when the write fails."""
        with mock.patch("agent_lock.os.write", side_effect=OSError("disk full")), self.assertRaises(OSError):
            claim(self.repo, "12", os.getpid(), "forge-dispatch-12")
        self.assertFalse(lock_path(self.repo, "12").exists())


class Attach(LockCase):
    def test_a51_attach_records_the_pid_the_start_and_the_name_of_the_agent(self) -> None:
        """F-0003 A51 (design section 3): the lock a pinned agent checks names the agent, not the tick."""
        claim(self.repo, "12", os.getpid(), "forge-dispatch-12")
        agent = self.live_pid()
        attach(self.repo, "12", agent, process_start(agent), "forge-dispatch-12-agent")
        lock = read(lock_path(self.repo, "12"))
        self.assertEqual((lock.pid, lock.start, lock.name), (agent, process_start(agent), "forge-dispatch-12-agent"))  # type: ignore[union-attr]
        fields = self.lock_fields("12")
        self.assertEqual((fields["ticket"], fields["worktree"], fields["zones"]), ("12", "", []))
        self.assertEqual(sorted(path.name for path in lock_path(self.repo, "12").parent.iterdir()), ["12.json"])

    def test_a51_attach_never_writes_a_lock_that_is_gone(self) -> None:
        """F-0003 A51: a lock released in the meantime is not brought back by the agent's pid."""
        with self.assertRaises(OSError):
            attach(self.repo, "12", os.getpid(), process_start(os.getpid()), "x")
        self.assertFalse(lock_path(self.repo, "12").exists())

    def test_a51_attach_cuts_no_half_written_file(self) -> None:
        """F-0003 A51: a failure while replacing leaves the old lock whole and no temporary file."""
        claim(self.repo, "12", os.getpid(), "forge-dispatch-12")
        before = lock_path(self.repo, "12").read_bytes()
        with mock.patch("agent_lock.os.replace", side_effect=OSError("denied")), self.assertRaises(OSError):
            attach(self.repo, "12", os.getpid(), "1", "x")
        self.assertEqual(lock_path(self.repo, "12").read_bytes(), before)
        self.assertEqual(sorted(path.name for path in lock_path(self.repo, "12").parent.iterdir()), ["12.json"])


class Status(LockCase):
    def test_a52_the_status_of_a_ticket_lock(self) -> None:
        """F-0003 A52, A54: absent, alive, dead or unreadable, as the relaunch and the claim read them."""
        self.assertEqual(status(self.repo, "1"), "absent")
        self.write_lock("2", os.getpid())
        self.write_lock("3", self.dead_pid())
        self.write_lock("4", os.getpid(), text="{broken")
        self.assertEqual([status(self.repo, name) for name in "234"], ["alive", "dead", "unreadable"])


if __name__ == "__main__":
    unittest.main()
