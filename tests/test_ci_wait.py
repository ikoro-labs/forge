"""`scripts/ci_wait.py`: the CI of a pull request awaited without a model (ticket #424, A2), and the
coders left with targeted tests (A3).

`gh` and the clock are simulated; `git`, which the configuration reader calls, runs for real in a
throwaway repository.
"""

import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (puts the plugin's scripts on the import path)
from ci_wait import GH_TIMEOUT_SECONDS, WAIT_SECONDS, main
from guard_git import checks_green_via_gh

USINE = "- `required-contexts` : `tests (ubuntu-latest)`\n- `required-contexts` : `lint`\n"
RUN = subprocess.run


def checks(tests: str = "pass", lint: str = "pass") -> list[dict]:
    return [{"name": "tests (ubuntu-latest)", "bucket": tests}, {"name": "lint", "bucket": lint}]


class Waiting(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        env = {key: value for key, value in os.environ.items() if not key.startswith("CLAUDE_")}
        env.update(HOME=str(root), USERPROFILE=str(root), GIT_CONFIG_NOSYSTEM="1")
        patch = mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.project = root / "project"
        (self.project / "docs" / "agents").mkdir(parents=True)
        self.usine(USINE)
        author = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        for argv in (["init", "-q"], [*author, "commit", "-q", "--allow-empty", "-m", "base"], ["update-ref", "refs/remotes/origin/main", "HEAD"]):
            RUN(["git", "-C", str(self.project), *argv], check=True)
        self.now = 0.0
        self.slept: list[float] = []
        self.calls: list[tuple[list[str], dict]] = []

    def usine(self, text: str) -> None:
        (self.project / "docs" / "agents" / "usine.md").write_text(text, encoding="utf-8")

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds

    def wait(self, *answers: object, argv: list[str] | None = None) -> tuple[int, str, str]:
        """Runs `main`. Each `gh` call takes the next answer, the last one again and again.

        A list is the JSON `gh` prints, a string what it writes to stderr without any JSON, and an
        exception is raised in its place.
        """
        queue = list(answers)

        def run(command, *args, **kwargs):
            if command[0] != "gh":
                return RUN(command, *args, **kwargs)
            self.calls.append((command, kwargs))
            answer = queue.pop(0) if len(queue) > 1 else queue[0]
            if isinstance(answer, BaseException):
                raise answer
            if isinstance(answer, str):
                return subprocess.CompletedProcess(command, 1, "", answer)
            return subprocess.CompletedProcess(command, 8, json.dumps(answer), "")

        out, err = io.StringIO(), io.StringIO()
        with mock.patch("subprocess.run", side_effect=run), redirect_stdout(out), redirect_stderr(err):
            code = main([str(self.project), "12"] if argv is None else argv, clock=lambda: self.now, sleep=self.sleep)
        return code, out.getvalue(), err.getvalue()

    def test_pending_checks_are_awaited_every_15_s_until_green(self) -> None:
        """No F-NNNN: ticket #424, A2: un check en cours s'attend, 15 s par pas, puis le vert sort en 0."""
        code, out, _ = self.wait(checks(tests="pending"), checks(tests="pending"), checks(tests="skipping"))
        self.assertEqual((code, self.slept), (0, [15, 15]), out)
        self.assertTrue(out.startswith("VERT"), out)
        command, kwargs = self.calls[0]
        self.assertEqual(command, ["gh", "pr", "checks", "12", "--json", "name,bucket"])
        self.assertEqual(kwargs["cwd"], str(self.project))
        self.assertLessEqual(kwargs["timeout"], 60, "a hung gh cannot outlast the delay")

    def test_a_red_check_ends_at_once_with_code_1_and_its_name(self) -> None:
        """No F-NNNN: ticket #424, A2: un check hors pass, skipping et pending sort en 1 sans attendre, nommé."""
        found = [*checks(tests="pending", lint="fail"), {"name": "validate", "bucket": "cancel"}]
        code, out, _ = self.wait(found)
        self.assertEqual((code, self.slept, len(self.calls)), (1, [], 1), out)
        self.assertEqual(out.splitlines(), ["ROUGE: lint", "ROUGE: validate"])

    def test_a_required_context_not_reported_yet_is_awaited(self) -> None:
        """No F-NNNN: ticket #424, A2: tout ce qui est rendu passe, mais un contexte requis manque : attente."""
        code, out, _ = self.wait(checks()[:1], checks())
        self.assertEqual((code, self.slept), (0, [15]), out)

    def test_a_pull_request_with_no_check_yet_is_awaited(self) -> None:
        """No F-NNNN: ticket #424, A2: « no checks reported » est une attente, pas une erreur."""
        code, out, err = self.wait("no checks reported on the 'x' branch", checks())
        self.assertEqual((code, self.slept), (0, [15]), out + err)

    def test_the_delay_ends_with_code_3_naming_what_is_missing(self) -> None:
        """No F-NNNN: ticket #424, A2: après 3600 s, code 3, le contexte absent et le check en cours imprimés."""
        code, out, _ = self.wait([{"name": "lint", "bucket": "pending"}])
        self.assertEqual((code, sum(self.slept), len(self.calls)), (3, 3600, 241), out)
        for line in ("ABSENT: tests (ubuntu-latest)", "EN COURS: lint", "DELAI: 3600 s"):
            self.assertIn(line, out)
        self.assertNotIn("VERT", out)

    def test_without_the_key_nothing_is_read_and_nothing_is_called_green(self) -> None:
        """No F-NNNN: ticket #424, A2: clé absente : « sans objet », code 0, aucun appel à gh, jamais vert."""
        self.usine("- `merge-method` : `merge`\n")
        code, out, _ = self.wait(checks(lint="fail"))
        self.assertEqual((code, self.calls, self.slept), (0, [], []), out)
        self.assertIn("sans objet (clé `required-contexts` absente)", out)
        self.assertIn("ce n'est pas un vert", out)
        self.assertNotIn("VERT", out)

    def test_a_wrong_call_is_code_2(self) -> None:
        """No F-NNNN: ticket #424, A2: appel faux : argument en moins ou en trop, PR sans numéro, projet illisible."""
        project = str(self.project)
        for argv in ([], [project], [project, "12", "13"], [project, "--help"], [str(self.project / "absent"), "12"]):
            with self.subTest(argv=argv):
                code, out, err = self.wait(checks(), argv=argv)
                self.assertEqual((code, out, self.calls), (2, "", []), err)
                self.assertTrue(err.strip())

    def test_an_unreadable_gh_is_code_2(self) -> None:
        """No F-NNNN: ticket #424, A2: gh en erreur, absent, bloqué ou rendant une autre forme : code 2, jamais vert."""
        for answer in (
            "HTTP 401: Bad credentials",
            FileNotFoundError("gh"),
            subprocess.TimeoutExpired("gh", 60),
            [{"name": "lint"}],
        ):
            with self.subTest(answer=answer):
                code, out, err = self.wait(answer)
                self.assertEqual((code, out), (2, ""), err)
                self.assertIn("ILLISIBLE", err)


def flat(*parts: str) -> str:
    return " ".join(support.PLUGIN.joinpath(*parts).read_text(encoding="utf-8").split())


class MergeGuardReadsToo(unittest.TestCase):
    def test_no_text_calls_ci_wait_the_only_reader_and_both_point_to_the_merge_guard(self) -> None:
        """No F-NNNN: ticket #424, A2: le garde de fusion lance son propre `gh pr checks` ; l'arbre des fichiers et `e2e_trial.py` ne disent pas `ci_wait.py` seul lecteur et renvoient au garde."""
        green = subprocess.CompletedProcess([], 0, "", "")
        with mock.patch("shutil.which", return_value="gh"), mock.patch("subprocess.run", return_value=green) as run:
            self.assertTrue(checks_green_via_gh(None)("12", None, None))
        self.assertEqual(run.call_args.args[0], ["gh", "pr", "checks", "12"])
        for path in ("docs/contribuer.md", "plugins/forge/scripts/e2e_trial.py"):
            with self.subTest(path=path):
                text = (support.REPO_ROOT / path).read_text(encoding="utf-8")
                (line,) = [line for line in text.splitlines() if "ci_wait" in line and "gh pr checks" in line]
                self.assertNotRegex(line, r"seul lecteur|one reader")
                self.assertIn("hooks/guard_git.py", line)


class QcWaits(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = flat("skills", "qc", "SKILL.md")

    def test_the_wait_runs_in_the_background_at_each_head_before_the_turn_is_taken(self) -> None:
        """No F-NNNN: ticket #424, A2: `forge:qc` lance `ci_wait.py` en fond avant `take-review`, au-delà de son délai."""
        launch = self.skill.index('ci_wait.py" <projet> <pr>')
        self.assertLess(launch, self.skill.index('agent_lock.py" take-review'))
        before = self.skill[:launch]
        for text in ("à chaque tête de la PR", "`run_in_background: true`", "Avant de prendre le tour"):
            self.assertIn(text, before)
        timeout = re.search(r"`timeout` d'outil de ([\d ]+) ms", before)
        self.assertIsNotNone(timeout)
        assert timeout
        self.assertGreater(int(timeout.group(1).replace(" ", "")), (WAIT_SECONDS + GH_TIMEOUT_SECONDS) * 1000)
        self.assertIn("Sa fin te réveille", self.skill)

    def test_the_exit_0_of_an_absent_key_is_not_a_green(self) -> None:
        """No F-NNNN: ticket #424, A2: le code 0 « sans objet » n'est pas un vert, et le skill le dit."""
        self.assertIn("« sans objet (clé `required-contexts` absente) »", self.skill)
        self.assertIn("ce code 0 n'est pas un vert", self.skill)

    def test_a_red_check_is_corrected_without_a_verdict_and_stops_on_the_third(self) -> None:
        """No F-NNNN: ticket #424, A2: code 1 : correction sans verdict ni tour ; troisième rouge, 2 ou 3 : attention."""
        red = self.skill[self.skill.index("**Code 1**"):self.skill.index("**Code 2 ou 3**")]
        for text in ("pas de verdict, aucun tour de revue consommé", "`forge:coder` en mode correction", "troisième rouge d'un même check", "`needs-your-attention`", "`CI-ROUGE: <sha de la tête> <noms>`"):
            self.assertIn(text, red)
        stop = self.skill[self.skill.index("**Code 2 ou 3**"):self.skill.index('agent_lock.py" take-review')]
        for text in ("`needs-your-attention`", "la PR sort de la file"):
            self.assertIn(text, stop)

    def test_a_late_branch_is_awaited_by_the_script_without_the_turn(self) -> None:
        """No F-NNNN: ticket #424, A2: après `update-branch`, le tour est libéré et la CI attendue par le script."""
        late = self.skill[self.skill.index("Si la protection de la base refuse"):self.skill.index("## Autonomie")]
        for text in ("libère le tour", "`ci_wait.py`", "reprends le tour"):
            self.assertIn(text, late)
        self.assertNotIn("attends les checks", late)


class BuildAndCoder(unittest.TestCase):
    def test_feature_build_sends_a_red_check_to_the_coder_and_drops_the_pr_on_the_third(self) -> None:
        """No F-NNNN: ticket #424, A2: rouge : coder en mode correction avec les noms ; troisième, 2 ou 3 : hors file."""
        skill = flat("skills", "feature-build", "SKILL.md")
        red = skill[skill.index("**CI rouge**"):skill.index("Après `/forge:qc` :")]
        for text in ("ni verdict ni tour de revue consommé", "mode correction", "les noms des checks rouges", "troisième rouge d'un même check", "code 2 ou 3", "`needs-your-attention`", "la PR sort de la file", "pas un arrêt sur incident"):
            self.assertIn(text, red)
        self.assertIn("hors l'arrêt de la CI de l'étape 3", skill[skill.index("Après `/forge:qc` :"):])
        pinned = skill[skill.index("**L'arrêt.**"):]
        self.assertIn("l'arrêt de la CI de l'étape 3", pinned)

    def test_the_coder_returns_once_its_pr_is_open_and_never_waits_for_the_ci(self) -> None:
        """No F-NNNN: ticket #424, A2: le coder rend sa sortie dès la PR ouverte, il n'attend jamais la CI."""
        coder = flat("agents", "coder.md")
        delivery = coder[coder.index("## 5. Livrer"):coder.index("## Mode sync")]
        for text in ("`required-contexts`", "dès la PR ouverte", "n'attends jamais la CI"):
            self.assertIn(text, delivery)

    def test_correction_mode_takes_red_checks_without_a_verdict(self) -> None:
        """No F-NNNN: ticket #424, A2: le mode correction corrige les checks nommés, sans verdict."""
        coder = flat("agents", "coder.md")
        mode = coder[coder.index("## Mode correction"):coder.index("## Ce que tu ne fais jamais")]
        for text in ("**Checks rouges de la CI.**", "les noms des checks rouges", "au lieu d'un verdict", "`gh run view <id> --log-failed`"):
            self.assertIn(text, mode)
        self.assertIn("ou les noms des checks rouges", coder[:coder.index("## 1. Lire")])

    def test_the_template_and_the_docs_say_who_waits(self) -> None:
        """No F-NNNN: ticket #424, A2: le gabarit et la page d'installation disent l'attente par `ci_wait.py`."""
        template = flat("templates", "usine.md")
        key = template[template.index("Les noms des checks obligatoires"):template.index("- `required-contexts`")]
        self.assertIn("`scripts/ci_wait.py <projet> <pr>`", key)
        page = " ".join((support.REPO_ROOT / "docs" / "installation.md").read_text(encoding="utf-8").split())
        self.assertIn("plugins/forge/scripts/ci_wait.py", page)
        tree = (support.REPO_ROOT / "docs" / "contribuer.md").read_text(encoding="utf-8")
        self.assertIn("scripts/ci_wait.py", tree)


class TargetedTests(unittest.TestCase):
    def setUp(self) -> None:
        self.coder = flat("agents", "coder.md")
        self.check = self.coder[self.coder.index("## 4. Vérifier"):self.coder.index("**Toute suite et toute sonde")]

    def test_with_the_key_the_coder_runs_targeted_tests_and_never_the_full_suite(self) -> None:
        """No F-NNNN: ticket #424, A3: clé déclarée : tests ajoutés, modifiés ou des fichiers touchés, bornés."""
        with_key = self.check[self.check.index("Avec la clé `required-contexts`"):self.check.index("Sans la clé `required-contexts`")]
        for text in ("tu ajoutes ou modifies", "des fichiers que tu touches", "par le lanceur borné", "jamais la suite complète", "`ci-replay-light`", "« sans objet (clé `ci-replay-light` absente) »", "Tu n'attends jamais la CI"):
            self.assertIn(text, with_key)

    def test_without_the_key_the_coder_replays_ci_replay_as_before(self) -> None:
        """No F-NNNN: ticket #424, A3: sans `required-contexts`, chaque commande de `ci-replay`, comme avant."""
        without = self.check[self.check.index("Sans la clé `required-contexts`"):]
        self.assertIn("lance chaque commande de la clé `ci-replay`, puis les suites des contextes touchés", without)

    def test_sync_and_correction_replay_the_same_step(self) -> None:
        """No F-NNNN: ticket #424, A3: les modes sync et correction ne redemandent pas la suite complète."""
        for start, end in (("## Mode sync", "## Mode correction"), ("## Mode correction", "## Ce que tu ne fais jamais")):
            with self.subTest(mode=start):
                mode = self.coder[self.coder.index(start):self.coder.index(end)]
                self.assertIn("avec `required-contexts`", mode)
                self.assertNotIn("Rejoue l'étape 4 entière", mode)

    def test_the_template_the_docs_and_the_pr_template_say_the_ci_runs_the_full_suite(self) -> None:
        """No F-NNNN: ticket #424, A3: le gabarit, la page d'installation et le gabarit de PR disent la même règle."""
        template = flat("templates", "usine.md")
        replay = template[template.index("Les commandes qui rejouent la CI en local"):template.index("La borne de toute suite")]
        self.assertIn("la CI joue la suite complète et `forge:coder` ne la rejoue pas", replay)
        page = " ".join((support.REPO_ROOT / "docs" / "installation.md").read_text(encoding="utf-8").split())
        self.assertIn("la CI joue la suite complète", page)
        body = " ".join((support.REPO_ROOT / ".github" / "pull_request_template.md").read_text(encoding="utf-8").split())
        self.assertIn("CI runs the full suite", body)
        self.assertIn("tests/test_<name>.py", body)


if __name__ == "__main__":
    unittest.main()
