"""F-0003 A63 to A66, C07, Q9 (ikoro-labs/forge#408, ticket 9): agents in parallel, one worktree and one zone each.

`dispatch.main(["tick", project], run=gh, launch=launch, stop=stop)` gives each agent it launches its own linked
worktree (`git worktree add --detach` from `origin/main`, named `forge-dispatch-<n>`, outside the `agent-*` prefix
that the cleanup of finished agents owns), writes it in the lock and starts the agent there. The repository is a real
temporary one, `gh` and `launch` stand-ins, HOME isolated, no CLAUDE_ or GIT_ variable of the session.
"""

import json
import os
import shutil
import subprocess
import unittest
from collections.abc import Callable, Mapping
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (puts the plugin's hooks and scripts on the import path)
from test_dispatch_claim import ClaimCase, claimed
from test_dispatch_questions import qworld
from test_dispatch_tick import Gh, Launch, selected, ticket, world
from test_usine_guard_file import git, project


def zoned(number: int, *zones: str) -> dict:
    return ticket(number, labels=("ready-for-agent", *(f"zone:{zone}" for zone in zones)))


class Probing(Launch):
    """A launch that notes whether its folder exists when called, may write a file in it, then answers or fails."""

    def __init__(self, pid: int | None = None, fail: Exception | None = None, write: str | None = None) -> None:
        super().__init__(pid, fail)
        self.write = write
        self.existed: list[bool] = []

    def __call__(self, argv: list[str], cwd: Path, env: Mapping[str, str], run: object = None) -> int:
        self.existed.append(cwd.is_dir())
        if self.write:
            (cwd / self.write).write_text("work", encoding="utf-8")
        return super().__call__(argv, cwd, env)


class Base(ClaimCase):
    def home(self, where: Path) -> Path:
        return where.parent / "home"

    def lock_fields(self, where: Path, number: int | str) -> dict:
        return json.loads(self.lock_file(where, number).read_text(encoding="utf-8"))

    def trees(self, where: Path) -> list[str]:
        """The worktrees git lists for the project, the main checkout first."""
        listing = git(where, self.home(where), "worktree", "list", "--porcelain")
        return [line.removeprefix("worktree ") for line in listing.splitlines() if line.startswith("worktree ")]

    def leave_tree(self, where: Path, number: int | str = 12) -> Path:
        """The tree an earlier launch left for ticket `number`, detached at `origin/main`."""
        folder = Path(os.path.realpath(where)) / ".claude" / "worktrees" / f"forge-dispatch-{number}"
        git(where, self.home(where), "worktree", "add", "-q", "--detach", str(folder), "origin/main")
        return folder


class Worktrees(Base):
    def test_a63_three_places_and_five_tickets_of_distinct_zones_launch_three_agents_in_three_worktrees(self) -> None:
        """F-0003 A63: each agent starts in its own linked worktree at `origin/main`, and its lock records the path."""
        with project(world(slots="3")) as where:
            git(where, self.home(where), "commit", "-q", "--allow-empty", "-m", "ahead of origin/main")  # a tree is cut from origin/main, not from HEAD
            code, out, err, _ = self.tick(where, Gh([zoned(number, f"z{number}") for number in range(1, 6)]))
            root, base = Path(os.path.realpath(where)), git(where, self.home(where), "rev-parse", "origin/main").strip()
            folders = [call[1] for call in self.launch.calls]
            self.assertEqual(code, 0, err)
            self.assertEqual(selected(out), [1, 2, 3])
            self.assertEqual(len(set(folders)), 3, "three distinct paths")
            for number, folder in zip((1, 2, 3), folders):
                self.assertNotEqual(folder, root)
                self.assertTrue((folder / ".git").is_file(), "a linked worktree, not a copy")
                self.assertEqual(git(folder, self.home(where), "rev-parse", "HEAD").strip(), base)
                self.assertEqual(git(folder, self.home(where), "branch", "--show-current").strip(), "", "detached: no branch is taken")
                self.assertEqual(self.lock_fields(where, number)["worktree"], str(folder))
                self.assertEqual(folder.name, f"forge-dispatch-{number}", "outside the `agent-*` prefix")
                self.assertEqual(folder.parent, root / ".claude" / "worktrees")

    def test_a63_a_claim_that_fails_removes_its_worktree_as_it_removes_its_claim(self) -> None:
        """F-0003 A63, A46 (Q9): the tree exists when the agent starts, and is gone once the claim is undone, code 1."""
        dead = self.dead_pid()
        cases = {  # name: (gh, launch, the failure the tick names)
            "label write fails": (Gh([ticket(12)], fail_on=("labels[]=",)), Probing(), "#12"),
            "launch fails": (Gh([ticket(12)]), Probing(fail=OSError("no such program")), "no such program"),
            "no start time": (Gh([ticket(12)]), Probing(pid=dead), "#12"),
        }
        for name, (gh, launch, text) in cases.items():
            with self.subTest(name), project(world()) as where:
                self.launch, self.stop = launch, mock.Mock()
                code, out, err, _ = self.tick(where, gh)
                self.assertEqual(code, 1, out)
                self.assertIn(text, err)
                self.assertEqual(self.trees(where), [os.path.realpath(where)], "only the main checkout is left")
                self.assertFalse(self.lock_file(where, 12).exists())
                ran = [] if name == "label write fails" else [("forge-dispatch-12", True)]  # the tree it ran in was there (on the base: the main checkout)
                self.assertEqual([(call[1].name, there) for call, there in zip(launch.calls, launch.existed)], ran)

    def test_a63_a_tree_the_claim_did_not_make_is_reused_and_never_removed_by_its_undo(self) -> None:
        """F-0003 A63 (Q9): an earlier launch's tree holds work; a new claim starts in it and a failed one leaves it."""
        for fail in (None, OSError("no such program")):
            with self.subTest(fail=fail), project(world()) as where:
                folder = self.leave_tree(where)
                self.launch = Probing(pid=self.agent_pid(), fail=fail)
                code, out, err, _ = self.tick(where, Gh([ticket(12)]))
                self.assertEqual(code, 0 if fail is None else 1, out + err)
                self.assertEqual([call[1] for call in self.launch.calls], [folder])
                self.assertEqual(self.trees(where), [os.path.realpath(where), str(folder)], "a clean tree it did not make stays")
                self.assertNotIn("à retirer", err)

    def test_a63_a_tree_registered_but_whose_folder_is_gone_does_not_stop_a_new_one(self) -> None:
        """F-0003 A63 (Q9): an agent's folder deleted by hand leaves git a stale entry; the tick prunes it and makes the tree."""
        with project(world()) as where:
            folder = self.leave_tree(where)
            shutil.rmtree(folder)
            code, out, err, _ = self.tick(where, Gh([ticket(12)]))
            self.assertEqual((code, selected(out)), (0, [12]), err)
            self.assertEqual(len(self.trees(where)), 2)
            self.assertTrue((folder / ".git").is_file(), "the tick made the tree again")

    def test_a63_a_git_that_does_not_finish_is_a_failed_claim_not_a_traceback(self) -> None:
        """F-0003 A63, A46: `git worktree add` over its delay: the claim is undone, code 1, a line that names git."""
        real = subprocess.run

        def slow(argv: list[str], *args: object, **kwargs: object) -> subprocess.CompletedProcess:
            if argv[1:3] == ["worktree", "add"]:
                raise subprocess.TimeoutExpired(argv, 60)
            return real(argv, *args, **kwargs)  # type: ignore[call-overload]  # a pass-through of the caller's own arguments

        with project(world()) as where, mock.patch("dispatch.subprocess.run", side_effect=slow):
            code, out, err, gh = self.tick(where, Gh([ticket(12)]))
            self.assertEqual((code, gh.writes(), self.launch.calls), (1, [], []), out)
            self.assertIn("git worktree n'a pas fini en 60 s", err)
            self.assertNotIn("Traceback", err)
            self.assertFalse(self.lock_file(where, 12).exists())

    def test_a63_a_tree_that_cannot_be_removed_is_named_and_the_rest_of_the_undo_still_runs(self) -> None:
        """F-0003 A63, A46: the agent wrote a file before the launch failed; `git worktree remove` refuses, so the tree stays and is named."""
        with project(world()) as where:
            self.launch = Probing(fail=OSError("no such program"), write="partial.txt")
            code, out, err, gh = self.tick(where, Gh([ticket(12)]))
            folder = Path(os.path.realpath(where)) / ".claude" / "worktrees" / "forge-dispatch-12"
            self.assertEqual(code, 1, out)
            self.assertIn("l'arbre de travail", err)
            self.assertIn("à retirer à la main", err)
            self.assertTrue((folder / "partial.txt").exists(), "work an agent wrote is never destroyed")
            self.assertEqual((gh.assignees(12), gh.labels(12)), ([], ["ready-for-agent"]), "the gh steps were undone")
            self.assertFalse(self.lock_file(where, 12).exists())

    def test_a63_a_git_that_dies_after_it_made_the_tree_leaves_neither_folder_nor_registration(self) -> None:
        """F-0003 A63, A46 (Q9): `git worktree add` killed at its delay leaves a folder, a `.git` file and a `locked` entry (one that git never gave its `gitdir`, in the second case): all go, another agent's tree stays registered and usable, an entry of another name without `gitdir` stays."""
        real = subprocess.run

        def dying(entries: Path, gitdir: bool) -> Callable[..., subprocess.CompletedProcess]:
            def killed(argv: list[str], *args: object, **kwargs: object) -> subprocess.CompletedProcess:
                done = real(argv, *args, **kwargs)  # type: ignore[call-overload]  # a pass-through of the caller's own arguments
                if argv[1:3] == ["worktree", "add"]:
                    real(["git", "worktree", "lock", "--reason", "initializing", argv[-2]], cwd=kwargs["cwd"], check=True, capture_output=True)  # type: ignore[call-overload]
                    if not gitdir:
                        (entries / "forge-dispatch-12" / "gitdir").unlink()
                        (entries / "stranger").mkdir()
                    raise subprocess.TimeoutExpired(argv, 60)
                return done

            return killed

        for gitdir in (True, False):
            with self.subTest(gitdir=gitdir), project(world()) as where:
                root, other = Path(os.path.realpath(where)), self.leave_tree(where, 5)
                entries = root / ".git" / "worktrees"
                with mock.patch("dispatch.subprocess.run", side_effect=dying(entries, gitdir)):
                    code, out, err, _ = self.tick(where, Gh([ticket(12), ticket(5, labels=())]))
                self.assertEqual(code, 1, out)
                self.assertFalse((root / ".claude" / "worktrees" / "forge-dispatch-12").exists())
                self.assertEqual(sorted(path.name for path in entries.glob("*")), ["forge-dispatch-5"] + ([] if gitdir else ["stranger"]))
                self.assertEqual(self.trees(where)[:2], [str(root), str(other)])
                self.assertIn("working tree clean", git(other, self.home(where), "status"), "the other agent's tree is still a working tree")
                if gitdir:
                    self.launch = Probing(pid=self.agent_pid())
                    code, out, err, _ = self.tick(where, Gh([ticket(12), ticket(5, labels=())]))
                    self.assertEqual((code, selected(out)), (0, [12]), err)

    def test_a63_a_folder_that_was_there_before_is_never_removed_by_the_undo_of_a_failed_add(self) -> None:
        """F-0003 A63 (Q9): an empty folder in the way keeps standing, emptied of what the failed call wrote; one with a file in it is untouched."""
        real, tried = subprocess.run, []

        def killed(argv: list[str], *args: object, **kwargs: object) -> subprocess.CompletedProcess:
            done = real(argv, *args, **kwargs)  # type: ignore[call-overload]  # a pass-through of the caller's own arguments
            if argv[1:3] == ["worktree", "add"]:
                tried.append(argv)
                raise subprocess.TimeoutExpired(argv, 60)
            return done

        with project(world()) as where:
            root = Path(os.path.realpath(where))
            folder = root / ".claude" / "worktrees" / "forge-dispatch-12"
            folder.mkdir(parents=True)
            with mock.patch("dispatch.subprocess.run", side_effect=killed):
                self.tick(where, Gh([ticket(12)]))
            self.assertEqual(len(tried), 1, "the add ran and was killed (on the base: no add)")
            self.assertTrue(folder.is_dir())
            self.assertEqual(list(folder.iterdir()), [], "what the failed call wrote in it is gone")
            self.assertEqual(self.trees(where), [str(root)])
            (folder / "mine.txt").write_text("x", encoding="utf-8")
            self.tick(where, Gh([ticket(12)]))
            self.assertEqual([path.name for path in folder.iterdir()], ["mine.txt"])

    def test_a63_a_worktree_that_git_cannot_make_is_a_failed_claim_before_any_gh_write(self) -> None:
        """F-0003 A63, A46: a folder in the way, no tree, no assignee, no label, no launch, the lock released, code 1."""
        with project(world()) as where:
            folder = Path(os.path.realpath(where)) / ".claude" / "worktrees" / "forge-dispatch-12"
            folder.mkdir(parents=True)
            (folder / "in-the-way.txt").write_text("x", encoding="utf-8")
            code, out, err, gh = self.tick(where, Gh([ticket(12)]))
            self.assertEqual(code, 1, out)
            self.assertIn("git worktree a échoué", err)
            self.assertEqual((gh.writes(), self.launch.calls), ([], []))
            self.assertFalse(self.lock_file(where, 12).exists())


class Sweeping(Base):
    """A tree goes only when its ticket is closed, no agent holds it, nothing in it is uncommitted, and its commit is pushed."""

    def closed(self, *numbers: int) -> Gh:
        gh = Gh([ticket(number, labels=()) for number in numbers])
        for number in numbers:
            gh.issues[number]["state"] = "closed"
        return gh

    def test_q9_the_tree_of_a_closed_ticket_that_is_clean_and_pushed_is_removed(self) -> None:
        """F-0003 A63 (Q9): clean, and its commit is on a remote branch: the tick removes it; a pushed branch counts."""
        with project(world()) as where:
            at_main, pushed = self.leave_tree(where, 5), self.leave_tree(where, 6)
            (pushed / "f.txt").write_text("done", encoding="utf-8")
            git(pushed, self.home(where), "add", "f.txt")
            git(pushed, self.home(where), "commit", "-q", "-m", "work")
            git(where, self.home(where), "update-ref", "refs/remotes/origin/feat/six", git(pushed, self.home(where), "rev-parse", "HEAD").strip())
            code, out, err, _ = self.tick(where, self.closed(5, 6))
            self.assertEqual(code, 0, err)
            self.assertEqual(self.trees(where), [os.path.realpath(where)])
            self.assertFalse(at_main.exists())
        self.assertIn("#5 : arbre de travail retiré", out)

    def test_q9_a_tree_that_is_not_clean_pushed_and_closed_is_left_and_the_reason_said(self) -> None:
        """F-0003 A63 (Q9): the ticket open, an agent alive or a lock unreadable, an untracked file, a change to a tracked file, an unpushed commit."""
        with project(world()) as where:
            home = self.home(where)
            trees = {number: self.leave_tree(where, number) for number in (1, 2, 3, 4, 5, 6)}
            (trees[3] / "new.txt").write_text("x", encoding="utf-8")
            (trees[4] / "README.md").write_text("changed", encoding="utf-8")
            (trees[5] / "f.txt").write_text("x", encoding="utf-8")
            git(trees[5], home, "add", "f.txt")
            git(trees[5], home, "commit", "-q", "-m", "unpushed")
            self.put_lock(where, 2, live=True)
            self.put_lock(where, 6, text="{broken")
            gh = self.closed(2, 3, 4, 5, 6)
            gh.issues[1] = ticket(1, labels=())
            code, out, err, _ = self.tick(where, gh)
            self.assertEqual(code, 0, err)
            self.assertEqual(len(self.trees(where)), 7, "all six stay")
        for number, why in ((3, "changements non validés"), (4, "changements non validés"), (5, "commits non poussés")):
            self.assertIn(f"#{number} laissé : {why}", out)

    def test_q9_a_folder_that_is_not_a_dispatcher_tree_is_never_read_or_removed(self) -> None:
        """F-0003 A63 (Q9): the `agent-*` trees are the cleanup hook's, and a name that is no ticket number is nobody's."""
        with project(world()) as where:
            base = Path(os.path.realpath(where)) / ".claude" / "worktrees"
            for name in ("agent-abc", "forge-dispatch-x"):  # linked worktrees both, clean at `origin/main`
                git(where, self.home(where), "worktree", "add", "-q", "--detach", str(base / name), "origin/main")
            (base / "forge-dispatch-9").mkdir()  # no `.git` file: not a linked worktree
            self.leave_tree(where, 5)  # the control: the closed tree of a ticket goes, so the sweep ran (on the base it stays)
            code, _, err, gh = self.tick(where, self.closed(5))
            self.assertEqual(code, 0, err)
            self.assertEqual(len(list(base.iterdir())), 3, "only #5's tree went")
            self.assertEqual(len(self.trees(where)), 3)
            self.assertEqual([call[-1].rsplit("/", 1)[-1] for call in gh.calls if "issues/" in call[-1] and "?" not in call[-1]], ["5"])

    def test_q9_a_tree_git_cannot_remove_stays_and_a_gh_read_that_fails_exits_1(self) -> None:
        """F-0003 A63, A46: a locked tree is named, not an error; a ticket `gh` cannot read stops the tick with code 1."""
        with project(world()) as where:
            folder = self.leave_tree(where)
            git(where, self.home(where), "worktree", "lock", str(folder))
            code, out, err, _ = self.tick(where, self.closed(12))
            self.assertEqual(code, 0, err)
            self.assertIn("#12 laissé : git worktree a échoué", out)
            self.assertTrue(folder.exists())
            code, out, err, _ = self.tick(where, Gh(fail_on=("issues/12",)))
            self.assertEqual(code, 1, out)
            self.assertIn("gh en échec", err)

    def test_q9_a_gh_read_that_fails_in_the_sweep_does_not_hide_the_code_2_of_the_questions(self) -> None:
        """F-0003 A62, A46: an unreadable `question-default-delay` is code 2; the sweep failing after it keeps the first code that is not 0."""
        with project(qworld(delay="soon")) as where:
            self.leave_tree(where)
            code, out, err, _ = self.tick(where, Gh(fail_on=("issues/12",)))
            self.assertEqual(code, 2, out + err)
            self.assertIn("gh en échec", err)
            self.assertIn("question-default-delay", err)


class Zones(Base):
    """C07: a candidate whose `zone:` label is held by a live agent waits; a ticket with no zone is never held back."""

    def hold(self, where: Path, number: int, *zones: str, live: bool = True) -> None:
        """The lock of another agent on ticket `number` that holds `zones`."""
        self.put_lock(where, number, live=live)
        fields = self.lock_fields(where, number) | {"zones": list(zones)}
        self.lock_file(where, number).write_text(json.dumps(fields), encoding="utf-8")

    def test_a64_two_tickets_of_one_zone_launch_one_and_the_other_waits_until_the_zone_is_free(self) -> None:
        """F-0003 A64: the first in the order goes and its lock holds the zone; once that lock is gone the other goes."""
        self.launch = Probing(pid=self.agent_pid())
        with project(world(slots="3")) as where:
            gh = Gh([zoned(10, "hooks"), zoned(20, "hooks")])
            code, out, err, _ = self.tick(where, gh)
            self.assertEqual((code, selected(out)), (0, [10]), err)
            self.assertIn("#20 laissé : la zone `hooks` est tenue par un agent", out)
            self.assertEqual(self.lock_fields(where, 10)["zones"], ["hooks"])
            self.assertEqual(self.trees(where)[1:], [str(self.launch.calls[0][1])], "no lock and no tree for the one that waits")
            self.assertFalse(self.lock_file(where, 20).exists())
            _, out, _, _ = self.tick(where, gh)
            self.assertEqual(selected(out), [], "the agent of #10 still runs: the zone stays held")
            self.lock_file(where, 10).unlink()  # the agent of #10 finished and released its lock
            gh.issues[10]["state"] = "closed"
            _, out, _, _ = self.tick(where, gh)
            self.assertEqual(selected(out), [20])

    def test_c07_a_skipped_candidate_takes_no_place_and_a_ticket_without_a_zone_is_never_held_back(self) -> None:
        """F-0003 C07, A64: one place, a zone held elsewhere: the next candidate (no zone, or another zone) takes the place."""
        for rest in (ticket(30), zoned(30, "docs")):
            with self.subTest(rest=rest["labels"]), project(world(slots="2")) as where:
                self.hold(where, 7, "hooks")
                _, out, err, _ = self.tick(where, Gh([zoned(10, "hooks"), rest]))
                self.assertEqual(selected(out), [30], err)
                self.assertIn("places libres : 1,", out)

    def test_c07_two_tickets_without_a_zone_launch_together_and_a_zone_list_is_held_by_each_of_its_zones(self) -> None:
        """F-0003 C07, design decision 13: no label, no constraint; two labels, two zones held, either one clashes."""
        with project(world(slots="3")) as where:
            _, out, _, _ = self.tick(where, Gh([ticket(1), ticket(2)]))
            self.assertEqual(selected(out), [1, 2])
        with project(world(slots="3")) as where:
            _, out, _, _ = self.tick(where, Gh([zoned(1, "ui", "api", "web", "cli", "kit", "db"), zoned(2, "ui", "doc"), zoned(3, "doc"), zoned(4, "")]))
            self.assertEqual(selected(out), [1, 3, 4], "#2 clashes with #1 on `ui`; a bare `zone:` label names no zone")
            self.assertEqual(self.lock_fields(where, 1)["zones"], ["api", "cli", "db", "kit", "ui", "web"], "sorted")
            self.assertEqual(self.lock_fields(where, 4)["zones"], [])
        with project(world(slots="3")) as where:
            self.hold(where, 7, "ui", "api")
            _, out, _, _ = self.tick(where, Gh([zoned(1, "ui", "api")]))
            self.assertIn("la zone `api` est tenue", out, "the first clashing zone in alphabetical order is named")

    def test_c07_a_dead_lock_and_an_unreadable_one_hold_no_zone(self) -> None:
        """F-0003 C07: only an agent alive holds a zone; a lock whose zones cannot be read names none."""
        with project(world(slots="6")) as where:
            self.hold(where, 7, "hooks", live=False)
            self.hold(where, 6, "ui")  # the control: a live lock does hold its zone, so #12 waits (on the base no zone is held)
            self.put_lock(where, 8, text="{broken")
            self.put_lock(where, 9, live=True, text=json.dumps({"ticket": "9", "pid": os.getpid(), "start": "", "zones": "hooks"}))
            _, out, err, _ = self.tick(where, Gh([zoned(10, "hooks"), zoned(11, "h"), zoned(12, "ui")]))  # a string is no list of zones, never its letters
            self.assertEqual(selected(out), [10, 11], err)

    def test_c07_a_lock_file_that_holds_no_object_is_an_unreadable_lock_and_the_tick_goes_on(self) -> None:
        """F-0003 C07: `[]` on a ticket's lock leaves that ticket alone (an unreadable lock is a tick on it) and holds no zone, no traceback."""
        for text in ("[]", "1", '"x"', "null"):
            with self.subTest(text=text), project(world(slots="6")) as where:
                self.put_lock(where, 12, text=text)
                self.hold(where, 7, "api")  # the control: a live lock holds its zone, so #14 waits (on the base no zone is held)
                code, out, err, _ = self.tick(where, Gh([zoned(12, "ui"), zoned(13, "ui"), zoned(14, "api")]))
                self.assertEqual((code, selected(out)), (0, [13]), err)
                self.assertIn("#12 laissé", out)
                self.assertNotIn("Traceback", err)

    def test_c07_a_relaunch_waits_while_its_zone_is_held_and_posts_no_marker(self) -> None:
        """F-0003 C07, A52: a dead agent whose zone another live agent holds is not relaunched yet, so no comment is posted."""
        with project(world(cap="3")) as where:
            self.put_lock(where, 12)
            self.hold(where, 7, "hooks")
            gh = Gh([claimed(12, labels=("agent-claimed", "zone:hooks"))])
            code, out, err, _ = self.tick(where, gh)
            self.assertEqual((code, self.launch.calls, gh.comments), (0, [], {}), err)
            self.assertIn("#12 laissé : la zone `hooks` est tenue par un agent", out)


class Slots(Base):
    def test_a66_an_agent_slots_that_is_not_an_integer_above_zero_launches_nothing_and_cites_the_line(self) -> None:
        """F-0003 A66: five tickets ready and a bad line: no agent, no lock, no worktree, no `gh` write, the line cited, code 2."""
        for value in ("0", "-1", "2.5", "three", "", "3 places"):
            with self.subTest(value=value), project(world(slots=value)) as where:
                code, out, err, gh = self.tick(where, Gh([ticket(number) for number in range(1, 6)]))
                self.assertEqual(code, 2, out)
                self.assertIn(f"clé `agent-slots` : `{value}` n'est pas un entier supérieur à 0", err)
                self.assertEqual((self.launch.calls, gh.calls), ([], []))
                self.assertEqual(self.trees(where), [os.path.realpath(where)])
                self.assertFalse(self.lock_file(where, 1).parent.exists(), "no lock folder was made")


if __name__ == "__main__":
    unittest.main()
