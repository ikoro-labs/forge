"""F-0003 (ticket #402): a verified click becomes a `merge-grant` status, then the merge.

`merge_grant.py` runs as it is, against the fake GitHub of `grant_world`.
"""

import io
import json
import os
import sys
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

import grant_world
import merge_grant
import support
from grant_world import APP_TOKEN, HEAD, NEW_HEAD, comment, verdict


def run(github: grant_world.World, pr: str = "12") -> tuple[int, str]:
    """`merge_grant.py <project> <pr>`: its exit code and what it printed."""
    out = io.StringIO()
    with redirect_stdout(out):
        code = merge_grant.main([str(github.project), pr])
    return code, out.getvalue().strip()


class WithoutTheKey(unittest.TestCase):
    def test_a23_without_the_key_the_run_is_not_applicable_and_asks_github_nothing(self) -> None:
        """F-0003 A23: no `merge-grant` line: « sans objet », nothing read, nothing posted, no merge."""
        with grant_world.world({"merge-grant": []}) as github:
            code, out = run(github)
            self.assertEqual(github.calls(), [])
            self.assertIsNone(github.state()["merged"])
        self.assertEqual((code, out), (0, "sans objet (clé `merge-grant` absente)"))


class ProvableClick(unittest.TestCase):
    """The keys without which no click can be proven: the run never posts `success`."""

    def assert_nothing_granted(self, github: grant_world.World) -> None:
        self.assertEqual(github.calls("click"), [])
        self.assertEqual(github.posts(), [])
        self.assertIsNone(github.state()["merged"])

    def test_a21_without_human_collections_no_click_can_be_proven(self) -> None:
        """F-0003 A21: `merge-grant` without `human-collections`: never `success`, and the run says why."""
        with grant_world.world({"human-collections": []}) as github:
            code, out = run(github)
            self.assert_nothing_granted(github)
        self.assertEqual(code, 1)
        self.assertEqual(
            out, "NOT RUN : le clic ne peut pas être prouvé sans la clé `human-collections`"
        )

    def test_a89_while_the_agents_hold_the_humans_token_no_click_can_be_proven(self) -> None:
        """F-0003 A89: without `agent-token-command` or `agent-login`: never `success`."""
        for absent in ("agent-token-command", "agent-login"):
            with self.subTest(absent=absent), grant_world.world({absent: []}) as github:
                code, out = run(github)
                self.assert_nothing_granted(github)
                self.assertEqual(code, 1)
                self.assertEqual(
                    out,
                    "NOT RUN : le clic ne peut pas être prouvé tant que les agents tiennent le jeton de"
                    f" l'humain (clé `{absent}` absente)",
                )

    def test_a21_the_keys_count_only_in_the_guard_file_of_origin_main(self) -> None:
        """F-0003 A21: without `usine-gardes.md` on `origin/main`, every key sits in a file an agent edits."""
        with grant_world.world(guard_on_main=False) as github:
            code, out = run(github)
            self.assert_nothing_granted(github)
        self.assertEqual(code, 1)
        self.assertIn("NOT RUN", out)
        self.assertIn("usine-gardes.md", out)

    def test_a23_a_merge_grant_line_of_usine_md_does_not_count(self) -> None:
        """F-0003 A23: the guard file has no `merge-grant` line; one in `usine.md` changes nothing."""
        line = "human-click | python -c pass {pr} {sha}"
        with grant_world.world({"merge-grant": []}, in_usine={"merge-grant": line}) as github:
            code, out = run(github)
            self.assertEqual(github.calls(), [])
        self.assertEqual((code, out), (0, "sans objet (clé `merge-grant` absente)"))

    def test_a20_a_merge_grant_line_that_cannot_bind_a_click_to_a_head_is_not_run(self) -> None:
        """F-0003 A20 and A19: two lines, no context, or no `{sha}` or `{pr}` in the command."""
        faulty = (
            ["a | x {pr} {sha}", "b | x {pr} {sha}"],
            ["x {pr} {sha}"],
            ["human-click | x {pr}"],
            ["human-click | x {sha}"],
        )
        for lines in faulty:
            with self.subTest(lines=lines), grant_world.world({"merge-grant": lines}) as github:
                code, out = run(github)
                self.assert_nothing_granted(github)
                self.assertEqual(code, 1)
                self.assertTrue(out.startswith("NOT RUN : "), out)
                self.assertIn("`merge-grant`", out)
                self.assertNotIn("x {", out)


def merges(github: grant_world.World) -> list[list[str]]:
    return [call["args"] for call in github.calls("pr") if call["args"][0] == "merge"]


def traces() -> list[dict[str, object]]:
    """The `merge-grant` lines the run left on the host (`HOME` is the throwaway one of the world)."""
    found = sorted(merge_grant.dispatch_trace.trace_dir().glob("*.jsonl"))
    lines = [line for path in found for line in path.read_text(encoding="utf-8").splitlines()]
    return [{name: value for name, value in json.loads(line).items() if name not in ("date", "project")}
            for line in lines]


class AVerifiedClick(unittest.TestCase):
    def test_a17_a_click_on_an_accepted_head_posts_the_status_then_merges_that_head(self) -> None:
        """F-0003 A17: ACCEPT, command 0 for the PR and head: `success` under `agent-login`, then the merge."""
        with grant_world.world() as github:
            code, out = run(github)
            self.assertEqual((code, out), (0, f"GRANTED : statut `human-click` posé sur {HEAD}, PR #12 fusionnée"))
            self.assertEqual([call["args"] for call in github.calls("click")], [["12", HEAD]])
            [post] = github.posts()
            self.assertEqual(post[:4], ["-X", "POST", "repos/acme/shop/statuses/" + HEAD, "-f"])
            self.assertEqual(github.state()["statuses"], [grant_world.status()])
            [merge] = merges(github)
            self.assertEqual(merge[:5], ["merge", "12", "--merge", "--match-head-commit", HEAD])
            self.assertEqual(merge[5], "--body")
            self.assertNotIn("--delete-branch", merge)
            self.assertEqual(github.state()["merged"], merge)
            self.assertEqual(traces(), [{"event": "merge-grant", "pr": 12, "sha": HEAD, "outcome": "GRANTED"}])

    def test_a17_the_merge_follows_merge_method(self) -> None:
        """F-0003 A17: the declared method; a rebase takes no body; no method, no merge."""
        for method, expected in (("squash", ["--squash", True]), ("rebase", ["--rebase", False])):
            with self.subTest(method=method), grant_world.world() as github:
                github.on_github_main({"docs/agents/usine.md": f"- `merge-method` : `{method}`\n"})
                code, out = run(github)
                self.assertEqual(code, 0, out)
                [merge] = merges(github)
                self.assertEqual([merge[2], "--body" in merge], expected)
        with grant_world.world() as github:
            github.on_github_main({"docs/agents/usine.md": ""})
            code, out = run(github)
            self.assertEqual(
                (code, out), (1, "NOT RUN : statut posé, fusion non faite : la clé `merge-method` ne nomme pas une méthode")
            )
            self.assertEqual(merges(github), [])

    def test_a17_a_second_pass_after_a_failed_merge_merges_without_a_second_status(self) -> None:
        """F-0003 A17: `gh pr merge` fails: NOT RUN; the next pass asks the click again and merges."""
        with grant_world.world() as github:
            github.change(merge_exit=1)
            code, out = run(github)
            self.assertEqual((code, out), (1, "NOT RUN : statut posé, fusion non faite : `gh pr merge` a échoué"))
            github.change(merge_exit=0)
            self.assertEqual(run(github)[0], 0)
            self.assertEqual(len(github.posts()), 1)
            self.assertEqual(len(github.calls("click")), 2)

    def test_a17_a_status_posted_under_another_account_merges_nothing(self) -> None:
        """F-0003 A17 and A89: the status must carry `agent-login`."""
        with grant_world.world() as github:
            github.change(poster="someone")
            code, out = run(github)
            self.assertEqual(code, 1)
            self.assertIn("NOT RUN : le statut posé ne porte pas le compte", out)
            self.assertEqual(merges(github), [])

    def test_a22_the_merge_of_the_grant_passes_the_rules_of_guard_git(self) -> None:
        """F-0003 A22: the status lifts `protected-path` alone: red checks, the infra guard and a closed
        autonomy stop the merge of the run as they stop an agent's."""
        cases: tuple[tuple[dict[str, list[str]], dict[str, object], str], ...] = (
            ({}, {"checks_exit": 1}, "merge with checks not green"),
            ({}, {"files": ["plugins/app/hooks/guard_pay.py", "plugins/forge/hooks/guard_git.py"]},
             "this PR changes the infra guard"),
            ({"agent-autonomy": []}, {}, "agent-autonomy"),
        )
        for keys, changes, reason in cases:
            with self.subTest(reason), grant_world.world(keys) as github:
                github.change(**changes)
                code, out = run(github)
                self.assertEqual(code, 1, out)
                self.assertIn("NOT RUN : statut posé, fusion non faite : ", out)
                self.assertIn(reason, out)
                self.assertEqual(merges(github), [])

    def test_a89_no_token_no_command_and_none_of_its_output_is_written(self) -> None:
        """F-0003 A89 (and A20): neither the line printed nor the trace carries a secret."""
        for changes, word in (({}, "GRANTED"), ({"clicks": []}, "WAITING"), ({"click_exit": 3}, "NOT RUN")):
            with self.subTest(word=word), grant_world.world() as github:
                github.change(**changes)
                out = run(github)[1]
                written = out + json.dumps(traces())
                for secret in (APP_TOKEN, grant_world.HUMAN_TOKEN, grant_world.OUTPUT_MARKER, "click.py"):
                    self.assertNotIn(secret, written)
                self.assertEqual(traces(), [{"event": "merge-grant", "pr": 12, "sha": HEAD, "outcome": word}])


class FromTheMainOfGitHub(unittest.TestCase):
    """The directory the script is given proves nothing: its refs and its files are the caller's."""

    GUARD = "docs/agents/usine-gardes.md"

    def assert_no_success(self, github: grant_world.World) -> None:
        self.assertEqual(github.posts(), [])
        self.assertEqual(merges(github), [])

    def test_a23_keys_that_only_the_callers_directory_declares_grant_nothing(self) -> None:
        """F-0003 A23: a clone whose `origin/main` declares the key, a project whose `main` does not."""
        with grant_world.world() as github:
            lines = github.state()["main"][self.GUARD].splitlines(keepends=True)
            github.on_github_main({self.GUARD: "".join(line for line in lines if "`merge-grant`" not in line)})
            code, out = run(github)
            self.assert_no_success(github)
            self.assertEqual(github.calls("click"), [])
            self.assertEqual(traces(), [])
        self.assertEqual((code, out), (0, "sans objet (clé `merge-grant` absente de `main` sur acme/shop)"))

    def test_a18_a_click_command_that_main_does_not_declare_is_never_run(self) -> None:
        """F-0003 A18: the caller's key names a command that says yes, the key of `main` another one."""
        with grant_world.world() as github:
            guard = github.state()["main"][self.GUARD]
            github.on_github_main({self.GUARD: guard.replace("{pr} {sha}", "{sha} {pr}")})
            code, out = run(github)
            self.assert_no_success(github)
            self.assertEqual(github.calls("click"), [])
        self.assertEqual(code, 1)
        self.assertIn("NOT RUN : les clés de ce dossier ne sont pas celles de `main` sur acme/shop :", out)

    def test_a18_the_click_command_runs_the_files_of_main_never_those_of_the_working_tree(self) -> None:
        """F-0003 A18: a relative command: a branch or an agent that makes its file exit 0 gets nothing."""
        key = {"merge-grant": [f'human-click | "{sys.executable}" scripts/click.py {{pr}} {{sha}}']}
        for on_main, in_tree, word in ((1, 0, "WAITING"), (0, 1, "GRANTED")):
            with self.subTest(word), grant_world.world(key) as github:
                github.on_github_main({"scripts/click.py": f"raise SystemExit({on_main})\n"})
                script = github.project / "scripts" / "click.py"
                script.parent.mkdir(exist_ok=True)
                script.write_text(f"raise SystemExit({in_tree})\n", encoding="utf-8")
                code, out = run(github)
                self.assertEqual((code, out.split()[0]), (0, word), out)
                self.assertEqual(len(github.posts()), int(word == "GRANTED"))

    def test_a22_autonomy_turned_off_on_github_main_merges_nothing(self) -> None:
        """F-0003 A22: the caller's `origin/main` still says `agent-autonomy` `on`, so `guard_git` would let
        the merge by; the `main` of GitHub no longer does: the status is posted, the PR is not merged."""
        with grant_world.world() as github:
            guard = github.state()["main"][self.GUARD]
            github.on_github_main({self.GUARD: guard.replace("- `agent-autonomy` : `on`", "- `agent-autonomy` : `off`")})
            self.assertNotEqual(github.state()["main"][self.GUARD], guard)
            code, out = run(github)
            self.assertEqual(merges(github), [])
            self.assertEqual(len(github.posts()), 1)
        self.assertEqual(
            (code, out), (1, "NOT RUN : statut posé, fusion non faite : la clé `agent-autonomy` n'est pas `on` sur `main`")
        )

    def test_a20_a_main_that_cannot_be_read_on_github_is_not_run(self) -> None:
        """F-0003 A20: no copy of `main`, no command run and no `success`."""
        with grant_world.world() as github:
            github.change(down=["/tarball/"])
            code, out = run(github)
            self.assert_no_success(github)
            self.assertEqual(github.calls("click"), [])
        self.assertEqual((code, out), (1, "NOT RUN : la branche `main` de acme/shop est illisible sur GitHub"))


class TheSkillAndThePage(unittest.TestCase):
    def test_a17_forge_qc_runs_the_grant_only_when_the_protected_path_is_the_one_stop(self) -> None:
        """F-0003 A17, A18 and A20: `forge:qc` calls the script after an ACCEPT, and says what each line asks."""
        skill = (support.PLUGIN / "skills" / "qc" / "SKILL.md").read_text(encoding="utf-8")
        section = " ".join(skill.split("## Chemins protégés", 1)[1].split("## Porte one-way", 1)[0].split())
        for expected in (
            '"${CLAUDE_PLUGIN_ROOT}/scripts/merge_grant.py" <projet> <n>',
            "le chemin protégé est le seul arrêt",
            "`GRANTED`", "`WAITING`", "`NOT RUN`", "`sans objet`",
        ):
            self.assertIn(expected, section)

    def test_a23_the_page_gives_the_key_its_row_the_human_gestures_and_the_limits(self) -> None:
        """F-0003 A23, A21 and A89: `docs/usine-autonome.md` words the key, its absence and what it does not cover."""
        page = (support.REPO_ROOT / "docs" / "usine-autonome.md").read_text(encoding="utf-8")
        self.assertIn("| `merge-grant` | `docs/agents/usine-gardes.md` |", page)
        section = " ".join(page.split("## Le clic vérifié : la clé `merge-grant`", 1)[-1].split())
        for expected in (
            "sans objet (clé `merge-grant` absente)",
            "`human-collections`", "`agent-token-command`", "`agent-login`", "`--match-head-commit",
            "Les gestes de l'humain", "Ce qui n'est pas couvert", "Pas essayé",
        ):
            self.assertIn(expected, section)


class WithoutAProvenClick(unittest.TestCase):
    """No proven click for the head: no `success`, no merge."""

    def assert_no_success(self, github: grant_world.World) -> None:
        self.assertEqual(github.posts(), [])
        self.assertEqual(github.state()["statuses"], [])
        self.assertIsNone(github.state()["merged"])

    def test_a18_without_a_click_the_run_waits(self) -> None:
        """F-0003 A18: the command exits 1: no `success`, no merge, nothing else touched on the PR."""
        with grant_world.world() as github:
            github.change(clicks=[])
            code, out = run(github)
            self.assert_no_success(github)
            self.assertEqual([call["args"] for call in github.calls("click")], [["12", HEAD]])
            self.assertEqual([call for call in github.calls("pr") if call["args"][0] != "view"], [])
        self.assertEqual((code, out), (0, f"WAITING : aucun clic pour la tête {HEAD} de la PR #12"))

    def test_a19_a_click_does_not_carry_to_a_new_head(self) -> None:
        """F-0003 A19: a click on the old head, a new push reviewed ACCEPT: the new head waits."""
        with grant_world.world() as github:
            github.change(head=NEW_HEAD, comments=[comment(verdict(HEAD)), comment(verdict(NEW_HEAD))])
            code, out = run(github)
            self.assert_no_success(github)
            self.assertEqual([call["args"] for call in github.calls("click")], [["12", NEW_HEAD]])
        self.assertEqual((code, out), (0, f"WAITING : aucun clic pour la tête {NEW_HEAD} de la PR #12"))

    def test_a20_any_other_exit_of_the_command_is_not_run(self) -> None:
        """F-0003 A20: exit 2 or 127: no `success`, `NOT RUN` and the reason, nothing of the output."""
        for exit_code in (2, 127):
            with self.subTest(exit_code=exit_code), grant_world.world() as github:
                github.change(click_exit=exit_code)
                code, out = run(github)
                self.assert_no_success(github)
                self.assertEqual(code, 1)
                self.assertEqual(out, f"NOT RUN : la commande de `merge-grant` a fini en code {exit_code}")

    def test_a20_a_command_that_does_not_answer_in_time_is_not_run(self) -> None:
        """F-0003 A20: a timeout: no `success`, `NOT RUN` and the reason."""
        with grant_world.world() as github, mock.patch.object(merge_grant, "CLICK_TIMEOUT_SECONDS", 1, create=True):
            github.change(click_exit="sleep")
            started = time.monotonic()
            code, out = run(github)
            self.assertLess(time.monotonic() - started, 15)
            self.assert_no_success(github)
        self.assertEqual((code, out), (1, "NOT RUN : la commande de `merge-grant` n'a pas répondu en 1 s"))

    def test_a17_without_an_accept_of_forge_qc_for_the_head_nothing_is_granted(self) -> None:
        """F-0003 A17: the click counts only on a head `forge:qc` accepted, in a verdict of the agents."""
        cases = {
            "no verdict": [],
            "reject": [comment(verdict(word="REJECT"))],
            "a later reject": [comment(verdict()), comment(verdict(word="REJECT"))],
            "another head": [comment(verdict(NEW_HEAD))],
            "another account": [comment(verdict(), login="someone")],
            "unreadable": [comment("VERDICT: ACCEPT\n")],
        }
        for name, comments in cases.items():
            with self.subTest(name), grant_world.world() as github:
                github.change(comments=comments)
                code, out = run(github)
                self.assert_no_success(github)
                self.assertEqual(github.calls("click"), [])
                self.assertEqual(code, 1)
                self.assertIn("NOT RUN : ", out)
                self.assertIn("forge:qc", out)

    def test_a17_only_an_open_pr_that_touches_a_protected_path_is_granted(self) -> None:
        """F-0003 A17: no `protected-path`, an unprotected diff or a closed PR: nothing to grant."""
        unprotected = "sans objet : aucun fichier de la PR #12 sous un chemin de la clé `protected-path`"
        cases: tuple[tuple[dict[str, list[str]], dict[str, object], int, str], ...] = (
            ({"protected-path": []}, {}, 0, "sans objet (clé `protected-path` absente)"),
            ({}, {"files": ["README.md"]}, 0, unprotected),
            ({}, {"state": "MERGED"}, 1, "NOT RUN : la PR #12 n'est pas ouverte"),
            ({}, {"down": ["pr"]}, 1, "NOT RUN : `gh pr view` a échoué"),
            ({}, {"down": ["/comments"]}, 1, "NOT RUN : les commentaires de la PR #12 sont illisibles"),
        )
        for keys, changes, expected, line in cases:
            with self.subTest(line), grant_world.world(keys) as github:
                github.change(**changes)
                self.assertEqual(run(github), (expected, line))
                self.assert_no_success(github)
                self.assertEqual(github.calls("click"), [])

    def test_a89_github_is_asked_under_the_installation_token_only(self) -> None:
        """F-0003 A89: every call to `gh` carries the token of `agent-token-command`, never the human's."""
        with grant_world.world() as github:
            os.environ["GITHUB_TOKEN"] = grant_world.HUMAN_TOKEN
            github.change(clicks=[])
            run(github)
            calls = [call for call in github.calls() if call["program"] != "click"]
            self.assertTrue(calls)
            self.assertEqual({(call["token"], tuple(call["others"])) for call in calls}, {(APP_TOKEN, ())})
            self.assertEqual(os.environ["GH_TOKEN"], grant_world.HUMAN_TOKEN)
            self.assertEqual(os.environ["GITHUB_TOKEN"], grant_world.HUMAN_TOKEN)

    def test_a89_a_token_command_that_fails_never_falls_back_on_the_humans_token(self) -> None:
        """F-0003 A89: no installation token: nothing is asked of GitHub, whatever token the session holds."""
        with grant_world.world({"agent-token-command": ["exit 3"]}) as github:
            code, out = run(github)
            self.assertEqual(github.calls(), [])
        self.assertEqual(code, 1)
        self.assertIn("NOT RUN : ", out)
        self.assertIn("agent-token-command", out)


if __name__ == "__main__":
    unittest.main()
