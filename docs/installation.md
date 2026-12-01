---
type: runbook
description: "Le guide détaille les prérequis, l’installation, la configuration et les mises à niveau de forge, ainsi que les gestes réservés et les limites connues."
tags: [installation, configuration, mise-a-jour, prerequis]
---

# Installer, configurer, monter de version

Le détail de ce que résume le [`README.md`](../README.md#installer-dans-un-projet) : les prérequis,
l'installation pas à pas, la configuration, les montées de version, les gestes qu'aucun agent ne
fait, et les limites connues.

## Prérequis sur le poste

- Claude Code.
- [uv](https://docs.astral.sh/uv/) : chaque hook se lance par `uv run --no-project --quiet python`.
  Sans uv, `guard_git`, `guard_coder` et `guard_readonly` refusent chaque appel qu'ils filtrent
  (leur échec vaut refus), et les autres gardes ne s'appliquent pas. Le champ `onFailure` de
  `guard_git` (refus aussi au dépassement du délai) demande Claude Code 2.1.295 ou plus ; pas encore
  essayé sur une version plus ancienne.
- [gh](https://cli.github.com/), authentifié : la revue, la chaîne des features et `guard_git`
  lisent et écrivent sur GitHub par lui.

## Installer dans un projet

1. **Épingler** la marketplace et activer le plugin dans le `.claude/settings.json` du projet, par
   une PR :

   ```json
   {
     "enabledPlugins": {
       "forge@ikoro-labs": true
     },
     "extraKnownMarketplaces": {
       "ikoro-labs": {
         "source": {
           "source": "github",
           "repo": "ikoro-labs/forge",
           "ref": "forge--v1.28.0"
         }
       }
     }
   }
   ```

   Le `ref` est un tag de ce dépôt. Changer de version est une PR du projet qui bouge ce `ref`,
   relue comme une montée de dépendance.

2. **Approuver le dossier** à la première session dans le projet : `extraKnownMarketplaces` n'est
   honoré qu'une fois la confiance du dossier accordée. Une session cloud l'ignore.

3. **Installer**, une fois par poste et par projet : `enabledPlugins` active le plugin sans
   l'installer. Depuis la racine du projet, redéclarer d'abord son épingle, puis installer :

   ```sh
   claude plugin marketplace add ikoro-labs/forge@forge--v1.28.0 --scope project
   claude plugin install forge@ikoro-labs --scope project
   ```

   La première ligne remet la marketplace du poste sur le `ref` du projet : un poste ne connaît
   qu'une source par marketplace, celle du dernier projet qui l'a déclarée (voir **Limites
   connues**). Elle réécrit aussi le `.claude/settings.json` du projet dans sa propre forme
   (indentation de deux espaces, `extraKnownMarketplaces` en dernière clé), sans toucher aux autres
   clés : sous la forme de l'étape 1, `git diff` reste vide. S'il montre autre chose que de la mise
   en forme, l'épingle tapée n'est pas celle du projet.

4. **Configurer** : copier `plugins/forge/templates/usine.md` vers `docs/agents/usine.md` dans le
   projet, puis, pour chaque clé, mettre la vraie valeur ou supprimer la ligne (voir **Configurer** plus bas).

5. **Vérifier** : `claude plugin list --json` donne, pour l'entrée de `forge@ikoro-labs` dont le
   `projectPath` est ce projet, la version du `ref` ; `/forge:` dans une session liste les skills.
   Sans `--json`, la liste n'affiche qu'une entrée par plugin, celle du dernier projet installé,
   même quand on la lance depuis un autre.

## Monter de version

1. Une PR du projet bouge le `ref` vers le nouveau tag, après lecture de son entrée au
   `CHANGELOG.md`.
2. Une fois fusionnée, sur chaque poste, depuis la racine du projet :

   ```sh
   claude plugin marketplace add ikoro-labs/forge@<nouveau tag> --scope project
   claude plugin update forge@ikoro-labs --scope project
   ```

   `update` prend la source que le poste connaît, pas le `ref` du projet. Sans la première ligne,
   un projet épinglé sur une version passe à celle qu'un autre projet du poste a déclarée en
   dernier.

**Jamais entre un coder et le verdict de la revue.** Une session garde les versions qu'elle a
chargées, mais la suivante charge la nouvelle : un passage repris dans une nouvelle session
changerait d'usine entre la PR qu'un coder écrit et le verdict qui la juge. L'installation est permise
entre deux tickets d'un `/forge:feature-build`, et c'est le geste de la session (décision de l'humain du
2026-11-24, ticket #333). La mise à jour automatique de la marketplace reste coupée.

Un poste qui n'a pas lancé `claude plugin update` garde l'ancienne version. `plugins/forge/scripts/pin_sync.py`
le dit (`check`, qui n'ouvre aucun accès réseau) et le corrige (`apply`) :

- `pin_sync.py check --all` (ou `check <projet>`) compare, pour chaque projet où `claude plugin list --json`
  liste le plugin, le `ref` épinglé sur `origin/main` (tel que le dernier `git fetch` l'a ramené, pas l'arbre
  de travail) à la version installée, et écrit une ligne par projet : `OK`, `BEHIND` (la version installée
  diffère de l'épingle : la ligne dit les deux versions et le sens) ou `NOT RUN` (le `claude` ne répond pas,
  l'épingle ne se lit pas, ou `claude plugin marketplace add` serait refusé, voir plus bas). Sortie 0 si toutes
  les lignes sont `OK`, 1 pour un `BEHIND`, 2 pour un `NOT RUN`.
- `pin_sync.py apply <projet> [--passation <fichier>]` refuse (`REFUSED`, sortie 3, rien de lancé, pas même un
  `git fetch`) tant qu'un agent du dépôt tourne (un worktree d'agent verrouillé par une session vivante,
  comme le relais le lit) ou, avec `--passation`, tant que `en_vol` ou `file_revue` de l'en-tête de la
  passation n'est pas vide : un tour de revue qui n'a pas de worktree n'est vu que par la passation. Sinon il
  lance `git fetch origin main`, puis, depuis la racine du projet, `claude plugin marketplace add
  <dépôt>@<ref> --scope project` et `claude plugin update forge@<marketplace> --scope project` (`install` quand
  le poste ne liste rien pour ce projet), chacune dite sur la sortie d'erreur avant d'être lancée, et finit par
  `check`, dont la ligne et la sortie sont les siennes : une installation qui laisse l'ancienne version finit
  sur `BEHIND`, jamais sur `OK`. Un projet déjà `OK` ne lance rien.
- Quand les réglages utilisateur (`~/.claude/settings.json`, ou `CLAUDE_CONFIG_DIR`) épinglent la
  marketplace à un autre `ref` que le projet, `claude plugin marketplace add` sort en 1 (« its source
  doesn't match its extraKnownMarketplaces entry in user or managed settings », mesuré à la main le
  2026-11-24). `check` et `apply` rendent alors `NOT RUN` avec la raison « l'entrée de marketplace de
  niveau utilisateur diffère de l'épingle », avant toute commande quand les réglages utilisateur le
  montrent, et après le refus de la commande quand ils ne le montrent pas (réglages gérés). Ils ne
  modifient aucun fichier de réglages utilisateur : l'aligner est le geste de l'humain. Non vérifié : si
  changer le `ref` de ce niveau déplace les autres projets du poste.

Éprouvé par les tests (`tests/test_pin_sync_check.py`, `tests/test_pin_sync_apply.py`), sous Linux seulement,
avec un `claude` simulé et git réel sur des dépôts jetables : `pin_sync.py` n'a pas été lancé contre le vrai
`claude plugin marketplace add` ni `update`, seul le format de `claude plugin list --json` a été lu sur un vrai
poste. Le côté Windows n'a pas été essayé.

### Laisser la session ouvrir la PR de montée : la clé `pin-bump`

Par défaut, personne n'est averti qu'un tag plus récent existe. Un projet qui le veut déclare la clé
`pin-bump` (`auto`, sa seule valeur) dans `docs/agents/usine.md` : c'est son accord, donné une fois,
pour que la session ouvre la PR de l'étape 1. Aucun billet d'une autre session n'en tient lieu.

Le hook `pin_notice.py` (`SessionStart`) lit le `ref` de `forge@<marketplace>` dans
`.claude/settings.json`, liste par `gh api` les tags de la marketplace qui portent le même préfixe
(`forge--v`), garde le plus haut `X.Y.Z` (comparé en nombres : une préversion est ignorée) et, s'il est
plus récent que le `ref`, ajoute à la session un avis qui le nomme, avec l'épinglé. Il se tait :

- sans la clé, et alors il ne demande rien au réseau ;
- pour un sous-agent, et quand le `ref` est déjà le tag le plus récent ;
- tant qu'une PR ouverte change `.claude/settings.json` (la PR de montée est déjà là) ;
- dès qu'il ne sait pas : `gh` absent ou en échec, réseau coupé, fichier ou événement illisible, ou
  délai dépassé (8 secondes par appel `gh`, 4 secondes par commande `claude` ou `git` de l'avis suivant,
  30 secondes au total par le `timeout` de `hooks.json`). Il sort toujours en 0 : il observe, il ne
  bloque jamais la session.

Le même hook porte un second avis, sans clé et sans réseau (ticket #333). Il lance le contrôle de
`pin_sync.py check` pour le dépôt principal de la session (un sous-dossier ou un worktree compte pour lui) :
sur `BEHIND`, il ajoute à la session les deux versions et la commande `pin_sync.py apply <projet>`, qu'il ne
lance jamais lui-même. `OK` ne dit rien, `NOT RUN` non plus (un `claude` qui ne répond pas, une épingle
illisible, des réglages utilisateur qui épinglent la marketplace ailleurs) : seul un retard prouvé s'annonce.
Chaque avis échoue seul, et sans bruit. Éprouvé par `tests/test_pin_notice_behind.py` (un `claude` simulé
sur le `PATH`, git réel), sous Linux ; pas dans une vraie session.

La clé ne change pas qui fusionne. `forge:qc` juge la PR de montée comme n'importe quelle autre et
la fusionne sur ACCEPT, à condition que la clé `agent-autonomy` soit `on` ; un fichier du diff sous un
`protected-path` (un projet qui déclare `.claude/settings.json` y laisse la fusion à l'humain) ou une
action `human-merge` active l'arrête, par `forge:qc` et par `guard_git`. L'épingle est déléguée à
l'agent, projets consommateurs compris (décision de l'humain du 2026-11-21) : ce n'est plus un geste
de l'humain. Les deux commandes de l'étape 2 se lancent sur chaque poste une fois la PR fusionnée, par
`pin_sync.py apply`, entre deux tickets et jamais entre un coder et le verdict de la revue. Ce dépôt ne déclare pas la clé : son épingle se monte
par une PR à part de la PR de version (voir `docs/contribuer.md`), que l'agent fusionne sur ACCEPT.
Essayé par les tests seulement (`gh` simulé), sous Linux ; pas encore dans une vraie session, ni sous
Windows.

## Configurer : `docs/agents/usine.md`

Le fichier où un projet décrit son usine au plugin (ses clés protégées peuvent vivre dans
`docs/agents/usine-gardes.md`, voir plus bas) : qui accepte, la matrice de décision,
l'arbitre du métier, les commandes d'installation et de rejeu de la CI, les checks obligatoires, la
grille de revue, les chemins protégés, les changements que nul agent ne fusionne (`never-weaken` :
une ligne retirée, un nombre relevé, un rang abaissé, mesurés sur le diff par
`plugins/forge/scripts/never_weaken.py`), les tolérances des hooks, les commandes dont la sortie se
raccourcit. Le gabarit, `plugins/forge/templates/usine.md`, documente chaque clé.

Depuis la 1.7.0, `/forge:qc` ne fusionne que si la clé `merge-method` dit comment : `merge`
(commit de fusion), `squash` ou `rebase`, selon ce que le dépôt GitHub autorise. Un projet qui monte de version
sans la poser voit ses PR rester ouvertes sur leur ACCEPT, avec la raison dans le compte rendu.

Le hook `guard_git` tient la même clé pour tout agent, quel que soit son nom : un `gh pr merge` dont
la méthode (`--merge`, `--squash` ou `--rebase`, ou leurs formes courtes) diffère de la clé, ou qui
n'en donne aucune, est refusé, comme une fusion par `gh api` dont le champ `merge_method` diffère ou
manque (GitHub fusionnerait sinon par commit de fusion). Une clé absente, sur deux lignes ou d'une
valeur autre que `merge`, `squash` ou `rebase` refuse toute fusion, et le refus cite la ligne fautive.
Seul `--disable-auto`, qui annule une fusion automatique, ne lit pas la clé. Un projet qui laisse un
agent fusionner doit donc poser la clé, sans quoi la fusion lui revient. Éprouvé par les tests de
`tests/test_guard_git_merge_method.py` ; la lecture de la méthode d'une fusion par `gh api` n'a pas
été jouée sur un vrai dépôt GitHub.

La clé `agent-autonomy` (valeur `on`, tickets #266 et #355) ouvre l'autonomie des agents sur le projet : les
douze skills qui interdisaient le modèle (`feature-new` jusqu'à `feature-design`, `feature-guide`,
`feature-brainstorm`, `feature-status`, `slo`, `audit-jetons`, `improve-codebase-architecture`, et depuis le
ticket #355 `feature-accept` et `release`) peuvent être lancés par lui. Le drapeau `disable-model-invocation` est statique pour tout le plugin : il ne
peut pas varier d'un projet à l'autre, alors c'est la règle `plugins/forge/autonomie.md` qui lit la
clé. Lancé par le modèle sans la clé, un skill n'écrit rien et dit la commande à taper ; lancé par
l'humain, il s'exécute toujours. Avec la clé, ses questions vont d'abord à `forge:product-owner` ou à
`forge:staff-engineer`, la décision s'écrit dans le document avec sa case de la matrice, et ce que la
matrice réserve à l'humain lui reste, la case nommée. `feature-accept` et `release` ne portent plus le
drapeau. Lancé par le modèle sans la clé, `release` n'écrit rien, pas même la PR de version (tapé par
l'humain, il l'ouvre seule), et reste commandé par `release-trigger`, qui dit quand une version est due.
Lancé par le modèle avec la clé, `feature-accept` accepte à la place de l'humain : l'en-tête garde
`accepte_par` et gagne `accepte_via: agent-autonomy`, que le commit et la PR répètent ; une acceptation
tapée n'écrit pas ce champ. Il ne compare pas `git config user.name` (la clé `accepting-human` doit
exister) et n'accepte jamais un document qui garde des points ouverts : chacun va à `forge:product-owner`
ou à `forge:staff-engineer`, un `RESERVED` laisse le document `en-revue` avec `needs-your-attention`, et
quand tous sont `DECIDED`, le skill du document les écrit puis `feature-accept` se relance. Ces deux
lancements n'ont été éprouvés que par les tests qui lisent le texte des skills ; aucun n'a été joué dans
une vraie session de Claude Code.

Depuis le ticket #280, la même clé est l'interrupteur de la fusion et de la publication, et l'humain
reprend la main sur un projet en la retirant. À `on`, `forge:qc` fusionne un ACCEPT hors `protected-path`
(une entrée `never-weaken` et une action `human-merge` active l'arrêtent encore), et `release` publie, tag
compris, quand l'essai de bout en bout passe et qu'aucun `sev1` n'est ouvert ; l'état des SLO est cité dans
la PR de version, il ne bloque pas. Sans la clé, `forge:qc` poste son verdict, pose `needs-your-attention` et
ne fusionne jamais (même lancé par l'humain : il fusionne lui-même), et `release` ouvre la PR de version
seule. Un projet qui montait de version en laissant `forge:qc` fusionner doit donc écrire la clé, sans quoi
chaque ACCEPT attend l'humain. Éprouvé par les tests de `tests/test_agent_autonomy.py`,
`tests/test_agent_autonomy_switch.py` et `tests/test_release.py`, qui lisent le texte des skills et de la
règle et rejouent `release.py check` sur des dépôts jetables ; la distinction entre une commande tapée (un
bloc `<command-name>` dans le tour) et un lancement par l'outil Skill, et la fusion par `forge:qc` selon la
clé, n'ont pas été jouées dans une vraie session de Claude Code. Le hook `guard_git` tient la même clé pour la
fusion et le tag, sans compter sur le skill (voir **La clé `agent-autonomy` tenue par `guard_git`**).

Deux clés, `test-path` (un préfixe de chemin des fichiers de test, une ligne par préfixe) et
`red-replay` (la commande qui lance un fichier de test, avec `{file}` ou `{name}`), ouvrent la sonde
de rejeu de `forge:qc-gate` : `plugins/forge/scripts/base_replay.py` pose les tests que la PR ajoute
ou change dans une copie de la base et les y lance, et `forge:qc-conf` lit ceux qui y passent déjà,
parce qu'un test qui ne peut pas échouer sur l'ancien code ne prouve rien du changement. Le script
borne la mémoire (2000 Mo) et le délai (300 s) de chaque commande, puisqu'il exécute du code de test
contre un code qui ne l'attend pas : éprouvé sous Linux seulement : le côté Windows (un objet de
tâche, la commande démarrée suspendue) n'a tourné que dans la CI, où sa première version a échoué (borne
non tenue) ; la version corrigée n'est pas encore vue verte. Il juge au grain du fichier, qu'il rejoue en entier, tant que la commande ne porte pas `{report}`
(facultatif, sans clé de plus) : le chemin d'un rapport JUnit XML qu'elle écrit (`pytest {file}
--junitxml={report}`). Le script lit alors ce rapport (`plugins/forge/scripts/junit_report.py`, qui
refuse un DOCTYPE ou une entité, un rapport étant écrit par du code que la PR contrôle), repère les
tests que la PR ajoute ou change par les lignes du diff et la place de chaque nom de test dans le
fichier de la tête, et rend chaque test passant sur la base. Ce repérage lit le texte, pas le langage :
un test dont le nom n'est pas écrit dans le fichier, ou un assistant changé à côté, n'est pas bien
placé, et un test qu'il ne place pas compte comme changé. Le rejeu complet n'a été essayé que sur un lanceur Python
`unittest` écrit pour le test ; le rapport d'un vrai `pytest` a été lu et repéré sur un fichier d'essai, mais
n'a pas été rejoué de bout en bout, et aucun lanceur d'un autre langage n'a été essayé.
Ce dépôt lance sa suite par `pytest` épinglé (`--with pytest==9.2.0`), pour lancer les tests seulement : ses tests restent des classes `unittest`, et sa clé `red-replay` porte `{report}`, donc au grain du test. Ce rejeu de bout en bout sur ce dépôt n'a été essayé que sous Linux.

Deux clés, `run-limits` (`<mémoire en Mo> | <délai en secondes>`) et `run-budget` (`<Mo disponibles au
moins> | <charge à 1 min au plus> | <workers au plus> | <attente au plus en secondes>`), bornent toute
suite et toute sonde de tests qu'un agent lance : `plugins/forge/scripts/bounded_run.py` lance la
commande sous la borne de mémoire et de délai que `base_replay.py` utilise déjà (une seule fonction,
`run_bounded`), et lit avant le budget du poste entier, parce qu'une borne par commande n'arrête pas
des workers assez nombreux pour vider la mémoire d'un poste : `MemAvailable` et la charge à 1 min,
puis, hors seuil, une attente jusqu'au délai de la clé et une sortie en 120 avec la raison sur stderr.
Il ramène le `-n` de pytest-xdist, `-n auto` compris, au plafond de workers quand la commande nomme
pytest (un `-n` posé par un fichier de configuration, par `PYTEST_ADDOPTS` ou caché dans une chaîne
de shell n'est pas vu). Ses codes propres, 120 à 124 et 127, sont dits dans l'en-tête du script ; la
mémoire dépassée n'est vue que par un échec d'allocation dans la sortie d'erreur de la commande, donc
« probablement ». `--check` lit le budget sans rien lancer : c'est ce que `forge:feature-build` joue
avant un coder ou une revue. Aucune clé n'a de valeur par défaut : sans `run-limits`, le lanceur exige
`--memory-mb` et `--timeout` et `forge:qc-gate` rend « sans objet (clé `run-limits` absente) » ; sans
`run-budget`, l'étape est « sans objet (clé `run-budget` absente) ». Éprouvé sous Linux seulement : le
côté Windows (la mémoire disponible par `GlobalMemoryStatusEx`, sans charge à 1 min, et la borne par
objet de tâche) n'a tourné que dans la CI. macOS n'est pas couvert.

Le lanceur n'est tenu que par une consigne tant que rien ne le refuse : `guard_coder` refuse donc au
`forge:coder` toute commande qui lance une suite sans `bounded_run.py --` (`pytest`, `python -m
unittest`, une ligne de `ci-replay` ou de `red-replay`), et le refus donne la forme bornée. Le garde lit
le nom de la suite avant ses arguments : `uv run pytest -k sync` est refusé, `uv add pytest` ne l'est
pas. Il n'a été éprouvé que par les tests du dépôt (`tests/test_guard_coder_bound.py`,
`tests/test_guard_coder_option_value.py`), qui lui donnent des commandes écrites ; ce garde n'a jamais
été essayé dans une vraie session de coder, et le refus tel que l'agent le reçoit n'a pas été vu.

Avec la clé `required-contexts`, la CI s'attend sans modèle (ticket #424). `forge:coder` ne lance que les tests
qu'il ajoute ou modifie et ceux des fichiers qu'il touche, puis `ci-replay-light` : la CI joue la suite complète.
Il rend la main dès sa PR ouverte, et `forge:qc`, avant de prendre le tour de relecture et à chaque tête, lance en fond
`plugins/forge/scripts/ci_wait.py <projet> <pr>`, qui lit `gh pr checks` toutes les 15 s, 3600 s au plus. Un check
rouge (code 1) repart vers un coder en mode correction, sans verdict ni tour de revue ; au troisième rouge d'un même
check, sur un appel faux, un `gh` illisible ou le délai, la PR reçoit `needs-your-attention`. Le délai d'outil de
la commande de fond (3 700 000 ms) tient dans Claude Code 2.1.332 selon la lecture de son binaire : une session sans
interface arrête une commande de fond à ce délai, deux heures au plus, et une session interactive ne l'arrête pas.
Les tests simulent `gh` et l'horloge, sous Linux seulement ; sur une PR réelle, le script n'a été lancé qu'une fois,
sur une PR déjà verte, et l'attente d'une heure n'a pas été jouée.

Une sonde de plus rejoue la suite sur chaque commit de la PR, avec une clé facultative, `ci-replay-light` :
à partir des clés `ci-replay`, `install`, `run-limits` et `run-budget`, `plugins/forge/scripts/commit_replay.py` extrait
chaque commit propre à la PR par `git archive` (comme `base_replay.py`, sans rien écrire dans le dépôt,
sa configuration comprise), y lance les commandes sous la même borne (`run_bounded`) après avoir lu le
budget du poste, et rend une ligne `PASS`, `FAIL` ou `NOT RUN` par commit. La règle d'un commit vert
par critère n'était vérifiée par personne : un commit intermédiaire rouge fait tomber un `git bisect`
sur la base, et `forge:qc-conf` en fait un `BLOCKER` (règle `F-24` du socle). La sonde coûte la suite
multipliée par le nombre de commits, sauf avec `ci-replay-light` : cette clé liste les commandes (les lints
et les types, par exemple) rejouées sur chaque commit sauf le dernier, et la tête, ou l'unique commit d'une
PR, rejoue chaque commande de `ci-replay`. Sans la clé, chaque commit rejoue tout, comme avant ; sur ce
dépôt, la sonde passait 21 min pour 6 commits et 46 min pour 13 (le jour de la demande, 2026-11-24). Elle ne ramène pas le `-n` de pytest-xdist : les commandes passent
par un shell. Éprouvé sous Linux seulement : le côté Windows repose sur `run_bounded`, qui n'a tourné que dans la
CI de ce dépôt, et cette sonde n'y a pas encore tourné ; macOS n'est pas couvert.

Une sonde de plus, avec deux clés nouvelles, `lockfile` et `dependency-min-age`, mesure l'âge des dépendances
qu'une PR ajoute. Pour chaque lockfile déclaré (`uv.lock | pypi`, `package-lock.json | npm`),
`plugins/forge/scripts/lockfile_age.py` lit le fichier à la base et à la tête par `git show`, puis rend une
ligne par paquet ajouté ou dont la version change, avec la date de première publication du paquet et celle de
la version. Ces dates viennent des registres publics, `pypi.org` et `registry.npmjs.org`, que le script
interroge par le réseau, sans identifiant : c'est la seule sonde de `forge:qc-gate` qui le fait. L'âge de la
version décide, pas celui du paquet : un paquet vieux dont la version date de quelques heures est `YOUNG`,
c'est le cas d'un compte détourné. Les statuts sont `OLD`, `YOUNG` (la version a moins de jours que
`dependency-min-age`), `NOT FOUND` (le registre ne connaît pas le paquet ou la version, peut-être un nom qu'un
agent a inventé), `NOT CHECKED` (le paquet ne vient pas du registre public), `NOT RUN` (un registre n'a pas
répondu : la ligne porte la requête qui a échoué, et ce n'est jamais un `PASS`) et `INVALID`. `forge:qc-conf`
fait de `YOUNG` et de `NOT FOUND` un `BLOCKER` (règle `F-27` du socle). Chaque clé absente rend la sonde
« sans objet », aucune n'a de valeur par défaut, et la popularité d'un paquet n'entre pas dans la règle. Hors
périmètre : les vulnérabilités connues (CVE). Éprouvé par les tests seulement, sur un dépôt jetable et un
registre simulé par un serveur local, sous Linux ; la forme des réponses de PyPI (`releases`) et de npm
(`time`) a été lue une fois sur le réseau, le 2026-11-22. Pas encore dans une vraie passe de `forge:qc-gate`, ni
sous Windows. La version du lockfile est comparée mot à mot à celle du registre (`1.0` contre `1.0.0` est
`NOT FOUND`), et un lockfile créé en entier fait une requête par paquet, l'une après l'autre : ce temps n'a
pas été mesuré, et une sonde qui n'a pas fini est `NOT RUN`.

La gravité d'un constat de `forge:qc-conf` n'est plus tout à fait au choix du juge, et un `BLOCKER`
qui repose sur une exécution est confirmé par elle. Trois classes ont une gravité fixée dans le prompt
du juge, parce que les faux `ACCEPT` connus venaient d'une gravité trop basse : une évasion d'un garde,
de `never-weaken` ou d'un chemin protégé, même partielle (règle `F-25` du socle) ; un test qui ne peut
pas échouer sur l'ancien code (`F-9` ou `F-10`) ; une phrase de la PR prouvée fausse (`F-26`, la seule
règle de prose qui rejette). Un `BLOCKER` dont le constat se prouve en lançant un test porte sa sonde en
dernier champ (`probe: `<fichier de test>` => `<sortie attendue>``). La sonde est fermée : c'est le nom
d'un fichier de test de la tête, sous un préfixe de `test-path`, jamais une commande. Après le jugement,
`forge:qc` fait rejouer chaque sonde par `forge:qc-gate` : `plugins/forge/scripts/probe_replay.py`
lance ce fichier de test par la commande de la clé `red-replay` lue sur la base, comme au rejeu des tests sur la
base, dans une copie de la tête faite par `git archive`, sans `.git` (une copie qui en porte un est
refusée, `NOT RUN`), sous la borne de `run-limits` après le budget de `run-budget`, et cherche la sortie
dite dans ce que le test imprime, sortie d'erreur comprise (le code de sortie n'est pas lu). Rien de ce
que le juge écrit n'est exécuté comme commande, puisque la sonde n'est que le nom d'un fichier de test de
la tête : un nom absent de la tête ou hors de `test-path` est
refusé (`REFUSED`), un chemin absolu, une partie `..` ou un caractère de shell (tout ce qui n'est pas une
lettre ASCII, un chiffre ou `._/-`) l'est dès la lecture du verdict ; rien ne tourne, et le verdict revient
au juge. Une sortie absente, ou un test tué au délai, fait du `BLOCKER` une `NOTE` « non reproduit » qui
ne rejette plus ; une sonde qui n'a pas pu tourner (budget du poste, borne, clé `run-limits`, `test-path`
ou `red-replay` absente) laisse le `BLOCKER` en suspens et arrête la revue (`needs-your-attention`). Un
`BLOCKER` sans exécution possible, ou dont aucun test de la tête ne montre le défaut, compte et le
rapport le marque « déduit ». Aucune clé de plus. Ce qui tourne est un test de la PR, avec les droits de
la session, comme au rejeu sur la base et dans la CI : la sonde n'isole pas ce test du poste (réseau,
fichiers, trousseau de clés). Ce choix, une sonde fermée plutôt qu'une commande dans un bac à sable,
vient de la revue de la PR #219 : vider l'environnement n'empêchait pas une commande du même
utilisateur de retrouver le jeton de `gh` dans le trousseau. La borne, elle, ne protège que la mémoire
et le délai. Elle ne ramène pas le `-n` de pytest-xdist (la commande passe par un shell). Éprouvé sous
Linux seulement : le côté Windows repose sur `run_bounded`, qui n'a tourné que dans la CI de ce dépôt,
et cette sonde n'y a pas encore tourné ; macOS n'est pas couvert. Le jeu de référence du juge
(`docs/jeu-de-reference.md`) est celui qui mesurera l'effet de cette grille ; il n'a pas été lancé sur
elle.

Deux clés, `ui-labels` (les fichiers de libellés de l'interface, une ligne par fichier ou dossier) et
`ui-forbidden-word` (un mot ou un motif refusé à l'écran, une ligne par mot), ouvrent la sonde des
libellés de `forge:qc-gate` : `plugins/forge/scripts/ui_labels.py` lit les lignes que la PR ajoute
sous ces fichiers, rend `FORBIDDEN` pour un mot refusé (un `BLOCKER` pour `forge:qc-conf`) et, avec la
clé `glossary`, `UNKNOWN` pour un mot capitalisé absent du glossaire (un `MINOR`). Cette lecture des
mots capitalisés est une approximation du « terme métier » : elle peut relever un mot qui n'en est pas
un. Éprouvé sous Linux seulement, sur des diffs écrits à la main ; pas encore sur un vrai projet.

Quatre clés, chacune activant une capacité de vérification du front, ouvrent les preuves d'écran :
`screenshot-command` (une commande qui prend des captures du navigateur sans écran), `recording-command`
(la même pour une vidéo ou un GIF d'un parcours), `browser-drive` (un navigateur piloté par un agent,
`<outil> | <poste>`) et `computer-use-host` (le poste dédié où l'ordinateur se commande). Une commande
déclare `{out}`, le dossier où elle écrit ses fichiers, que l'appelant choisit. Le navigateur piloté ne
tourne que sur un poste avec une session ouverte, jamais en CI, et la commande de l'ordinateur ne vise
jamais le poste personnel d'un membre : la clé nomme un poste dédié, et rien ne le devine. Seules `screenshot-command` et
`recording-command` ouvrent l'attente d'une capture sur une PR, car elles prennent la preuve là où la PR
est faite ; le navigateur piloté et le poste dédié servent la recette sur leur poste. Chaque clé
est indépendante, et une clé absente rend sa capacité « sans objet (clé `<nom>` absente) », jamais
`PASS`. `forge:coder` prend les captures que les clés permettent et les joint à la section Preuves de sa
PR ; `plugins/forge/scripts/preuves_ecran.py` dit, sans avis, ce que chaque clé déclare et si les
critères d'écran de la matrice (colonne `Capture`) et le corps de la PR portent leur capture, que
`forge:qc-gate` rend (sonde 13) ; `forge:qc-conf` fait d'une preuve manquante un constat, et
`forge:feature-verify` relie le critère à sa capture. La commande d'exemple s'écrit
`pnpm --filter <app> e2e e2e/<spec>`, sans `--` : avec lui, Playwright ignore le filtre et lance toute la
suite. Cette partie est la ligne de commande seulement : le cockpit vient après ; la revue de bout en
bout sur captures réelles (`/forge:feature-review`) lit déjà ces clés.
Éprouvé sous Linux seulement, sur des fichiers écrits à la main ; aucun navigateur ni poste réel n'a
encore servi.

**La revue en boucle.** `forge:feature-build` lance la revue de bout en bout après chaque fusion dont le
diff touche un chemin de `journey-paths` (étape 3 bis), sans minuterie ni geste humain, sur les écrans
que la matrice relie au ticket fusionné. A review opens no ticket: each gap is a comment on the open
ticket of the feature that covers the identifier, or on the feature's tracking issue when none covers it;
a commented ticket goes back through the passage (`forge:coder`, then `forge:qc`), without the human's
agreement, and the review replays the journey. Avant la
recette, une revue en entier doit laisser zéro `bloquant` et zéro `majeur`
(`scripts/revue_boucle.py porte`). Les plafonds de la boucle sont ceux du passage (`--max`, durée,
jetons, `.claude/PAUSED`) et elle n'en ajoute aucun. Un identifiant de la source de nouveau non `tenu`, après une correction fusionnée qui le couvrait,
deux fois, arrête la boucle et pose `needs-your-attention` sur l'issue de suivi :
l'humain tranche. Éprouvé sous Linux seulement, sur des fichiers écrits à la main ; aucune vraie
application ni aucun vrai navigateur n'a servi à la boucle.

The loop needs no label of its own: the severity of a gap is written in its comment, and the review
indicators (`docs/indicateurs-de-service.md`) read the matrices and the journals, not tickets. The only
ticket the loop may open is a defect that prevents a merge, whose body carries `Motif : fusion-bloquee
#<pr>` and `Feature: F-NNNN` (see [the ticket budget of a feature](#the-ticket-budget-of-a-feature)).
A gap left on a comment comes back into the feature at the next `to-tickets` publication or when the
product-owner re-splits it.

Deux clés de plus rendent le parcours voulu obligatoire. `journey-replay` s'écrit
`<contexte de CI> | <commande>` : la commande joue le parcours de bout en bout, depuis un dépôt propre
jusqu'au poste de travail de l'utilisateur, écrit ses captures dans `{out}`, et le contexte, le nom du job
de CI, se déclare aussi dans `required-contexts` pour qu'un parcours cassé bloque la PR (sinon la sonde rend
`CONTEXTE-NON-REQUIS`, qu'elle mesure sur l'usine de la base et sur l'usine de la tête, pour qu'une PR qui introduit la clé sans requérir son contexte soit relevée alors que la base ne l'a pas encore). `journey-paths` liste les préfixes du front et des API qu'il consomme : toute PR
qui y touche joint les captures du parcours, `forge:qc-gate` le dit par `PARCOURS-TOUCHE` et `MANQUE`
(le script reçoit les fichiers de la PR par `--files`), et `forge:qc-conf` en fait un `BLOCKER` quand
elles manquent. Elle s'articule avec les clés précédentes : `journey-replay` ouvre l'attente d'une capture
comme `screenshot-command` et `recording-command`, par la même sonde 13 ; `browser-drive` et
`computer-use-host` restent la recette sur leur poste, jamais la CI. Sans `journey-replay`, la capacité
est « sans objet (clé `journey-replay` absente) », jamais `PASS`.

Les captures du parcours sont réelles et non retouchées. Les captures pleine page de Playwright ne
déclenchent pas `loading="lazy"` : le contenu paresseux ne se charge pas, donc pour les captures de
contrôle il faut retirer l'attribut `loading="lazy"` de la page testée (ou le forcer à `eager`), sans
quoi la capture montre des images absentes. Les captures s'envoient comme artefacts du job, conservés 90
jours par défaut. Les garder plus longtemps demande de relever la rétention au niveau du dépôt
(`actions/permissions/artifact-and-log-retention`, au plus 400 jours pour un dépôt privé) : `retention-days`
de l'action d'envoi est borné par ce réglage, et le changer est un geste du propriétaire, à faire avant le
premier run. Il faut aussi épingler `retention-days` sur les autres artefacts, pour qu'ils ne passent pas
à la nouvelle durée sans qu'on l'ait voulu. La commande d'exemple s'écrit
`pnpm --filter <app> e2e e2e/<spec>`, sans `--`. Éprouvé sous Linux seulement, sur des fichiers écrits à la
main : aucun vrai navigateur, aucun vrai job de CI n'a rejoué un parcours avec ces clés.

Deux clés, `product-source` (les sources produit, en Markdown : un PDF, un `.docx` ou une image bloque
l'étape, qui demande un export Markdown) et `source-author` (qui peut écarter un élément d'une
source, un rôle ou un compte GitHub), ouvrent le comptage de `forge:feature-spec` :
`plugins/forge/scripts/source_ids.py` relève les éléments identifiés de la source (une ligne qui
commence par `EX-12`, `RG-3.1`...) et liste ceux que la spec ne reprend pas par leur identifiant ;
la spec ne passe en `ready-for-human` qu'à liste vide. Une exclusion ne vaut que sur un accord écrit
de l'auteur de la source que la spec cite ; sans `source-author`, aucun élément ne s'écarte. Éprouvé
sous Linux seulement, sur des sources écrites à la main ; pas encore sur un vrai projet.

`plugins/forge/scripts/parcours.py` lit le parcours voulu d'une feature (`parcours.md`, écran par
écran) : le format, puis que chaque écran cite un identifiant d'élément de la source, vérifié contre
les fichiers de `product-source` seulement. La spec ne sert jamais de référence de repli (un jeton
comme `F-0000`, `A1` ou `L1` y a la forme d'un identifiant sans être un élément de la source) : sans la
clé, la correspondance est « sans objet (clé `product-source` absente) » et rien n'est dit vérifié. Il ne lit aucune autre clé. Éprouvé
sous Linux seulement, sur des parcours écrits à la main ; pas encore sur un vrai projet.

`plugins/forge/scripts/matrice.py` lit la matrice de traçabilité d'une feature (`matrice.md`, une ligne
par identifiant de la source avec ticket, test, écran, capture, état et date) et applique l'état unique
(`tenu`, `partiel`, `absent`, `contraire`, `écarté`) : un `tenu` sans test ni capture est refusé, un
`écarté` exige l'accord que `source_ids.py` accepte (clé `source-author`). Elle lit `product-source`
comme `parcours.py` : sans la clé, « sans objet (clé `product-source` absente) ». `--reste` dit ce qui
reste par lot et par état, `--sans-ticket` les identifiants que nul ticket ne couvre (ceux de la source sans ligne comptent, aux deux modes, comme `absent`), `--cloture`
refuse sous 100 % (`feature-close` l'appelle). Chaque coder met à jour, avec son ticket, les lignes des identifiants que le
ticket couvre (ligne `Couvre :`), et le juge de la revue le vérifie. Les tickets voisins qui écrivent la
matrice initiale (à la conception) et la relisent de bout en bout (à la revue de la feature) passent par
ce script et ce gabarit ; ils ne sont pas livrés avec lui. Éprouvé sous Linux seulement, sur des matrices écrites à la
main ; pas encore sur un vrai projet.

`/forge:feature-guide` mène une conception avec un expert métier qui n'est pas développeur : une question à
la fois, dans ses mots, chacune avec une rédaction à valider ou corriger. Le document vivant est par
défaut un fichier Markdown du dossier de la feature (clé `feature-dir`, `conception.md`), dont chaque
rédaction reste `proposé` tant que l'expert ne l'a pas validée (son nom, clé `source-author`, et la
date) ; validé en entier, il devient une source du projet (clé `product-source`), et le skill en tire la spec, le
parcours voulu et la matrice initiale, chacun passé par son script. La clé vaut pour toutes les
features : les scripts lisent tous ses fichiers et fondent deux identifiants égaux en un élément. Les
éléments neufs d'une conception portent donc le numéro de leur feature (`EXI0042-01`), ceux d'une
source déjà déclarée gardent leur identifiant d'origine, et la conception se retire de la clé quand sa
feature est close, faute de quoi les autres features rendent `MISSING` pour ses identifiants. La clé `shared-doc` nomme en plus un
support partagé où l'expert relit et commente, quand le projet en a un ; le fichier du dépôt reste la
référence, et forge ne câble aucun service. Sans elle, « sans objet (clé `shared-doc` absente) » et seul
le fichier sert. Éprouvé sur des textes écrits à la main seulement : aucun expert réel ne l'a encore
essayé, et son usage en ligne de commande précède le cockpit.

Le skill de découpage en tickets du projet se déclare avec `ticket-skill` : `/forge:feature-design`
l'utilise à son étape de découpage. Sans la clé, il découpe à la main, dans l'ordre du §7 du
design, et le dit.

Une clé absente ne prend jamais de valeur par défaut : l'étape qui la lit se rend « sans objet (clé
`<nom>` absente) », jamais `PASS`. La revue d'un projet vaut donc ce que sa configuration déclare :
sans ses commandes de porte ni sa grille, `/forge:qc` rend des sondes « sans objet », plus faibles
qu'une revue configurée, et une clé qui pointe un chemin disparu donne un `NOT RUN` à chaque PR
jusqu'à sa correction.

## Les appels `gh api` admis

`guard_git` ne laisse passer un `gh api` que s'il figure sur une liste d'acceptation : sa méthode et
son chemin doivent correspondre à une ligne de la liste du plugin ou à une ligne de la clé
`gh-api-allow` de `docs/agents/usine.md`, une `<méthode> | <motif de chemin> | <raison>` par appel
(le gabarit `templates/usine.md` la documente ; sans la clé, seule la liste du plugin s'applique, et
une ligne à qui il manque une partie n'autorise rien et est citée dans le refus). Un motif est celui
des clés de chemin du plugin : `*` pour une partie d'un segment, `**/` pour des dossiers. La liste du
plugin tient les appels que ses skills et ses agents citent (lectures d'une PR, de ses fichiers, de ses
commentaires, de ses checks, de la CI, des sous-tickets), l'écriture d'un commentaire, d'un
sous-ticket et d'une étiquette, la requête GraphQL (dont le contenu reste jugé) et la fusion d'une
PR (que les règles de fusion jugent) ; un test lit chaque `gh api` que les skills et les agents
citent et vérifie qu'il est accepté.

- La méthode se lit comme `gh` la lit : le dernier `-X` ou `--method` compte (`-X GET -X DELETE` est
  un `DELETE`), sinon `POST` dès qu'un champ (`-f`, `-F`, `--field`, `--raw-field`) ou `--input` est
  donné, sinon `GET`. `HEAD` se juge comme `GET`.
- Un appel que le garde ne sait pas lire est refusé, l'appel et la raison nommés : un chemin, une
  méthode ou une option qui contiennent une variable ou une substitution (`gh api "$URL"`), un
  chemin avec un glob, une expansion d'accolades, un `#`, un `%`, un segment vide, `.` ou `..`, une
  URL absolue, pas de chemin du tout. La valeur d'un champ peut contenir une variable
  (`-f body="$BODY"`) : elle ne change ni la méthode ni le chemin. Une requête GraphQL est lue comme
  avant (arguments, heredoc, fichiers) et refusée quand elle ne se lit pas.
- Une redirection d'un autre descripteur que 0 (`3< fichier`) n'est pas l'entrée standard de la
  commande : elle ne nourrit ni `--input -` ni `-F query=@-`.
- La clé n'ouvre pas un geste du propriétaire : les écritures listées ci-dessous restent refusées,
  quelle que soit la ligne.

Limite : une variable non quotée dans la valeur d'un champ peut, développée, ajouter des mots à
l'appel (`-f body=$X` avec `X="a -X DELETE"`) ; le garde ne voit pas les guillemets d'origine. Écrire
la valeur dans un fichier et la passer par `-F body=@fichier` évite le cas.

## La clé `agent-autonomy` tenue par `guard_git`

Seuls les skills lisaient la clé `agent-autonomy` (ikoro-labs/forge#280) : un agent qui n'en tenait pas
compte fusionnait quand même. `guard_git` la tient aussi, pour tout agent quel que soit son nom : sans une
seule ligne `agent-autonomy` : `on`, il refuse

- **la fusion** : `gh pr merge` (sauf `--disable-auto` seul, qui ne fusionne rien et ne lit aucune clé), la
  fusion par `gh api` et l'outil MCP de fusion d'un serveur GitHub (`merge_pull_request`, la fusion
  automatique, un outil d'écriture dont le champ `method` vaut `merge` ; ni une lecture, ni l'annulation
  d'une fusion automatique). Pour ces outils, `hooks.json` lance désormais `guard_git` aussi sur les outils
  MCP d'un serveur dont le nom contient `github`, comme `guard_cases` ;
- **le tag** : `git tag` qui écrit (créer, déplacer, supprimer, signer, annoter ; une option que le garde ne
  connaît pas compte comme écrire) et le push d'un tag (`git push --tags`, `--follow-tags`, un refspec
  `refs/tags/...`, `git push <remote> tag <nom>`, et `git push <remote> <nom>` quand `<nom>` est un tag du
  dépôt où la commande agit : le garde le lit par `git show-ref`, échoue fermé quand il ne peut pas
  trancher (pas de dépôt, dossier inconnu après un `cd "$VAR"`, délai dépassé), et ne tient jamais un push
  de branche). Tout tag est tenu, quel que soit son nom : le plugin ne connaît pas le préfixe de ceux d'un
  projet. Lister, filtrer par commit ou vérifier (`git tag -l`, `--contains`, `-v`) restent des lectures ;
- **la release** : `gh release create`, qui crée un tag. `gh release list`, `view`, `download`, `edit` et
  `upload` n'en créent pas, et passent.

La clé est lue dans `origin/main`, jamais dans l'arbre de travail : le hook lit
`docs/agents/usine-gardes.md` sur `refs/remotes/origin/main` depuis la racine du projet (voir **Le fichier
des clés protégées**), ou `docs/agents/usine.md` sur la même référence tant que le premier y est absent.
L'agent peut modifier son arbre de travail, pas ce que l'humain a fusionné ; une ligne `on` posée
seulement dans l'arbre n'ouvre rien, et une ligne retirée seulement dans l'arbre ne ferme rien. Absente,
répétée, d'une valeur autre que `on`, ou illisible (pas de `origin/main`, pas de fichier, pas de git, délai
dépassé), la clé refuse. Le refus dit que le garde refuse parce que la clé n'est pas `on`, et que le geste
reste à l'humain ; le journal des refus le nomme `agent-autonomy`. Un autre nom de branche de base que
`main` n'est pas lu : un projet dont la base s'appelle autrement voit ses fusions refusées.

`docs/agents/usine-gardes.md` est un `protected-path` de ce dépôt, avec sa ligne dans `.github/CODEOWNERS` : une PR
est la seule façon de changer ce que `origin/main` en dit, et aucun agent ne fusionne celle-là. Un projet qui
adopte la clé déclare la même ligne (celle de `docs/agents/usine.md` tant que ses clés n'ont pas bougé) ; sans
elle, clé `on`, un agent peut fusionner une PR qui change le fichier. Aucune protection d'écriture n'a été ajoutée à `guard_coder` ni à `guard_readonly` : ils ne
protègent aucun fichier par son nom, et refuser l'écriture empêcherait aussi l'agent de proposer un
changement par PR, que la revue juge.

Ce que le garde ne tient pas :

- l'essai de bout en bout et l'absence de `sev1` ne sont pas tenus par le garde : un hook ne peut pas les
  vérifier, ils restent à `release` (`release.py check`) ;
- `origin/main` est la référence telle que ce clone l'a récupérée : une ligne que l'humain retire ne ferme
  le geste ici qu'au prochain `git fetch`. Un agent qui réécrit cette référence locale (`git update-ref`,
  `git fetch` avec un refspec vers `refs/remotes/origin/main`, `git remote set-url`) la fausse, et le garde
  ne le voit pas : le recours est la protection de `main` côté serveur, que ce hook ne remplace pas ;
- pour l'outil MCP de fusion, seule la clé retient : les checks verts, le `protected-path`, la méthode et
  le budget ne s'y appliquent pas (le garde ne lit pas la PR qu'un outil MCP nomme) ;
- `git push origin :<tag>` (la suppression d'un tag sans `refs/tags/`, qui n'a pas de source), un tag
  créé par un appel `gh api` que la clé `gh-api-allow` du projet ouvrirait (la liste du plugin n'en ouvre
  aucun) et une fusion par le site de GitHub ou par un script échappent à ce garde, comme à ses autres
  règles. `git push --mirror` est refusé comme un push vers `main`, clé ou non.

Éprouvé par les tests de `tests/test_guard_git_autonomy.py` (dépôts jetables, `HOME` jeté ; le hook joué
comme un processus pour le tag, la fusion et l'outil MCP), sous Linux seulement. Pas encore dans une
vraie session de Claude Code : le hook MCP n'a pas été joué sur un vrai serveur GitHub, et le nom exact
des outils de fusion des serveurs MCP est supposé (`merge_pull_request`, `pull_request_write`). Sous
Windows, le chemin du dépôt lu par `git show` n'a pas été essayé.

## Le fichier des clés protégées : `docs/agents/usine-gardes.md`

Trente-trois clés de `usine.md` bornent les pouvoirs de l'agent (ikoro-labs/forge#345 ; `e2e-run-limits`,
`ticket-pr-cap-exempt`, `ticket-pr-cap-small` et `human-collections` s'y sont ajoutées, avec ikoro-labs/forge#359, ikoro-labs/forge#314,
ikoro-labs/forge#381 et ikoro-labs/forge#400, puis `agent-token-command` et `agent-login` avec ikoro-labs/forge#401, puis `dispatch-command`, `dispatch-relaunch-cap` et `agent-slots` avec ikoro-labs/forge#407, puis `pr-token-budget` et `agent-clock` avec ikoro-labs/forge#424, puis `merge-grant` avec ikoro-labs/forge#402) : `agent-autonomy`,
`agent-clock`, `agent-token-command`, `agent-login`,
`protected-path`, `gh-api-allow`, `owner-gesture`, `never-weaken`, `infra-hosts`, `infra-verify`,
`pr-cap-raiser`, `ticket-pr-cap`, `ticket-pr-cap-since`, `ticket-pr-cap-exempt`, `ticket-pr-cap-small`, `ticket-budget`, `pr-token-budget`,
`run-limits`,
`e2e-run-limits`, `run-budget`,
`budget-action`, `slo`, `accepting-human`, `validation-owner`, `validation-reviewer`, `pin-bump`,
`readonly-agent`, `readonly-command`, `human-collections`, `merge-grant`, `dispatch-command`,
`dispatch-relaunch-cap` et `agent-slots`. Les lire dans l'arbre de travail ne tenait que parce que `usine.md`
était un `protected-path` : chaque réglage libre (`merge-method`, `release-trigger`, `output-words-*`...)
attendait donc l'humain avec elles. Le plugin lit désormais ces trente-trois clés dans un second fichier,
`docs/agents/usine-gardes.md`, tel que `origin/main` le tient (`git ls-tree` puis `git cat-file` sur
`refs/remotes/origin/main`), et `usine.load` fusionne les deux fichiers. Les autres clés restent dans
`usine.md`. Le chemin du fichier est une constante de `plugins/forge/hooks/usine.py`, jamais une clé, et
l'ensemble des clés protégées est `SENSITIVE_KEYS`, au même endroit.

- **Une clé protégée écrite dans `usine.md`** alors que le fichier est sur `origin/main` est ignorée, et
  `guard_git` le dit sur sa sortie d'erreur. Une clé libre écrite dans `usine-gardes.md` l'est aussi.
- **Le fichier absent de `origin/main`** : toutes les clés se lisent dans `usine.md`, avec un avis, comme
  avant ce fichier. Un projet qui monte de version sans rien déplacer garde ses gardes.
- **Le fichier présent et illisible** (une erreur de git, un délai dépassé, un objet manquant) : toute
  fusion, tout tag et toute release sont refusés par `guard_git`, et le refus nomme le fichier. Pas de
  `origin/main` du tout, ou pas de dépôt, vaut illisible ; les clés se lisent alors dans `usine.md`, pour
  que les autres hooks continuent de tourner.
- **Chaque clé du gabarit a sa classe** : `tests/test_usine_keys_classified.py` échoue sur une clé ajoutée
  au gabarit qui n'est ni dans `SENSITIVE_KEYS` ni dans sa liste des clés libres.

- **Les scripts du plugin lisent les deux fichiers** (ikoro-labs/forge#345, partie 2 du plan : les lecteurs).
  `bounded_run.py` (`run-limits`, `run-budget`), `commit_replay.py`, `base_replay.py`, `probe_replay.py`,
  `e2e_trial.py` (`e2e-run-limits`), `never_weaken.py` (`never-weaken`), `lockfile_age.py`, `stack_check.py`,
  `matrice.py`, `parcours.py`, `source_ids.py`, `ui_labels.py`, `preuves_ecran.py` et `revue_boucle.py` passent par
  `usine.read_config`, qui fusionne `usine-gardes.md` comme le chargeur. Sans `--usine`, un fichier de gardes que
  git ne sait pas lire (un objet illisible, pas d'`origin/main`, pas de dépôt) fait refuser le script, code 2, avec
  le nom du fichier : il ne lit pas `usine.md` seul à la place. Un script sans `usine.md` ni fichier de gardes
  dans un dépôt dont `origin/main` existe reste « sans objet », comme avant. Un checkout de CI qui ne ramène pas
  `origin/main` (`actions/checkout` à profondeur 1) le ramène avant de lancer un script
  (`git fetch origin main:refs/remotes/origin/main`) ou passe `--usine <fichier>` ; sans l'un des deux, le script
  refuse. Avec `--usine <fichier>`, le
  fichier est lu tel quel, sans second fichier. `e2e_trial.py` confie au lanceur borné un fichier où les deux
  fichiers sont réunis, parce que le lancement se fait dans le clone d'essai.
- **`forge:qc-gate` fabrique `usine-base.md` de la base** par `scripts/usine_base.py --base origin/<base>
  usine-base.md`, qui réunit `usine.md` et `usine-gardes.md` tels que `origin/<base>` les tient, par la règle du
  chargeur. Un fichier de gardes que git ne sait pas lire sur la base : code 2, aucun fichier écrit, la sonde
  est un `FAIL`. Une PR ne lève donc aucune borne en changeant l'un ou l'autre fichier.
- **`never_weaken.py` surveille les deux fichiers** : une entrée `never-weaken` retirée ou modifiée dans
  `usine.md` comme dans `usine-gardes.md`, ou l'un des deux supprimé, déplacé ou remplacé, s'applique ; le
  script imprime une ligne par fichier (`docs/agents/usine.md : never-weaken`, `docs/agents/usine-gardes.md :
  never-weaken`).

Éprouvé par `tests/test_usine_guard_file.py`, `tests/test_usine_keys_classified.py`,
`tests/test_usine_read_config.py`, `tests/test_usine_readers_guard_file.py`, `tests/test_usine_base.py` et
`tests/test_never_weaken.py` (dépôts jetables, `HOME` jeté, les scripts joués comme des processus), sous Linux
seulement. Ce dépôt a déplacé ses clés (partie 3 du plan, une fois la version qui porte ces lecteurs épinglée) :
les seize qu'il déclare (`accepting-human`, `agent-autonomy`, `agent-clock`, `dispatch-command`, `dispatch-relaunch-cap`,
`agent-slots`, `run-limits`, `run-budget`, `ticket-pr-cap`,
`ticket-pr-cap-since`, `ticket-pr-cap-exempt`, `ticket-pr-cap-small`, `slo`, `budget-action`, `e2e-run-limits` et `protected-path`) sont
dans son `docs/agents/usine-gardes.md`, qui est son `protected-path` et sa ligne de `.github/CODEOWNERS`, et
`usine.md` ne porte plus que des clés libres (une PR ordinaire le change). Non tenu ici : `--usine-tete` de
`preuves_ecran.py` (le `usine.md` de la tête, pour un `journey-replay` que la PR introduit) reste lu tel quel,
sans gardes, parce qu'il ne porte aucune clé protégée ; sous Windows, la lecture par `git ls-tree` n'a pas été
essayée.

## Supprimer une branche locale : `git branch -D` et le bundle

`guard_git` refuse `git branch -D` à un agent, sauf quand la perte est déjà couverte (ikoro-labs/forge#280,
critère A5). Le garde ne sait pas si l'humain est là : la condition est le bundle, pas l'absence.

La suppression passe quand, pour chaque branche nommée, les trois points tiennent :

- c'est une branche locale, et la commande est un `-D` simple (`-D`, `-df`, `--delete --force`, sans
  `-r`, `-a`, `-m`, `--list` ni `--`) qui tourne seule, après au plus des `cd`, dans un dossier que le
  garde sait lire ; une commande avant elle pourrait changer la branche après la lecture du bundle ;
- le dossier de la clé `rescue-bundle-dir` (le même que celui du ménage ci-dessous, un chemin absolu,
  `~` développé) tient un `*.bundle` que `git bundle verify` accepte ;
- le pack de ce bundle se lit et contient chaque commit de la branche qu'aucune branche distante ne
  tient (`git rev-list <branche> --not --remotes`). `git bundle verify` ne lit que l'en-tête et les
  prérequis : il accepte un pack tronqué et un en-tête qui nomme un commit que le pack n'a pas, donc le
  garde défait le pack dans un dépôt jetable et en liste les objets. Le dépôt lui-même n'est pas écrit.

Pour couvrir une branche, avant, dans une commande à part : `git bundle create <dossier>/<nom>.bundle
<branche> --not --remotes` (ou sans `--not --remotes`, un bundle complet). Un bundle plus ancien que la
branche, un commit manquant, un fichier illisible, un dossier absent ou relatif, une clé absente (étape
« sans objet (clé `rescue-bundle-dir` absente) », aucune valeur par défaut) : le refus reste, et son
message donne la commande à l'humain, prête à lancer. Au plus les 20 bundles les plus récents des
dossiers sont lus, et chacun coûte jusqu'à trois processus git (`bundle verify`, `init`,
`bundle unbundle`), plus un `verify-pack` par index quand `unbundle` réussit : quatre ou plus pour un
bundle dont le pack se lit, trois quand `unbundle` échoue (un pack coupé que `verify` accepte). Chacun
est borné à 20 secondes : le plafond borne le nombre de bundles, pas le temps. Au-delà du `timeout` de 60 secondes de `guard_git`
dans `hooks.json`, `onFailure: block` refuse la commande : un dossier lent refuse, il n'autorise jamais.

Le ménage supprime un bundle dont toutes les têtes sont dans `main` ou une branche distante : un
bundle qui a servi à supprimer une branche non poussée reste donc tant qu'elle n'est pas poussée.
Une branche sans commit hors des branches distantes demande quand même un bundle vérifié du dossier.

Éprouvé par les tests, sous Linux, avec git 2.53 sur des dépôts jetables ; pas dans une vraie session
Claude Code, ni sous Windows.

## Les gestes du propriétaire du dépôt

`guard_git` refuse à tout agent les gestes qui reviennent au propriétaire du dépôt, et le refus
dit que l'humain les fait et que l'agent les liste en fin de compte rendu. La liste intégrée :

- les écritures de `gh api` (toute méthode sauf `GET` et `HEAD`, comme `guard_readonly` les lit) sur
  les collaborateurs, les invitations, la protection d'une branche, les rulesets, les runners, les
  secrets et variables d'Actions, ses permissions, les clés de déploiement, les webhooks, les
  environnements, le transfert, et sur le dépôt lui-même (`PATCH`, `DELETE`) ;
- les mutations GraphQL de protection de branche, de ruleset, de collaborateur et de dépôt, mais
  pas les autres : le plugin s'en sert pour les sous-issues. La requête est lue dans les arguments,
  dans le heredoc ou la redirection `<` de cette commande quand elle lit son entrée standard
  (`--input -`, `-F query=@-`), dans un heredoc `query="$(cat <<EOF ...)"`, et dans le fichier que
  nomment `--input` ou `-F query=@fichier`. Seul le descripteur 0 vaut `-`, une fois le
  chemin écrit en entier (`/dev/stdin`, `/dev/./stdin`, `//dev/stdin`, `/dev/fd/0`,
  `/proc/self/fd/0`, `stdin` après `cd /dev`, un lien symbolique vers l'un d'eux). Tout autre
  chemin sous `/dev/` ou `/proc/` (`/dev/fd/3`, `/proc/self/fd/3`, `/dev/tty`, `/dev/zero`) n'est
  pas l'entrée standard : le garde ne l'ouvre jamais et, s'il vise `graphql`, le refuse par
  précaution. Il ne lit qu'un
  fichier ordinaire de 1 Mo au plus. Une forme qui vise `graphql` et ne se lit pas est refusée par
  précaution, même si ce n'était pas une mutation : fichier absent, trop gros, qui n'est pas
  ordinaire (périphérique, FIFO, dossier), entrée standard d'un tube ou d'une chaîne
  (`<<<`), heredoc d'une autre commande, substitution `$(...)` ou variable du shell pour la
  requête. Un mot fait de `<`, `>` ou `&`, ou un nombre, après une option qui prend une valeur
  (`-t '>'`, `-q 1 > out`) peut être cette valeur ou une redirection : le garde juge les deux
  lectures et refuse si l'une refuse (au-delà de cinq mots de ce genre, il refuse sans juger) ;
- `gh secret` et `gh variable` (`set`, `delete`), `gh repo` (`delete`, `rename`, `archive`,
  `edit --visibility`, `deploy-key add` et `delete`, les options de `gh` avant l'action étant
  retirées) ;
- `config.sh`, `config.cmd` et `svc.sh` d'un runner, aussi derrière `sudo` (options collées
  comprises), `env`, `nohup`, `bash`, `sh` ou `cmd /c`, et dans un heredoc envoyé à un shell
  (`svc.sh status` reste une lecture). Un script de ce nom n'est celui d'un runner que dans un
  dossier qui porte `run.sh` ou `run.cmd` et `bin/Runner.Listener` (`bin/Runner.Listener.exe`
  sous Windows), ou appelé avec `--url`, `--token`, `--pat`, `--unattended`, `install`,
  `uninstall`, `start`, `stop` ou `remove` : un `scripts/config.sh` de projet passe. Toute
  affectation `ACTIONS_RUNNER_INPUT_*` est refusée, où qu'elle soit (devant la commande, après
  `env` ou `export`, seule, dans `bash -c` ou un heredoc), car le runner y lit son enregistrement.

Une lecture n'est pas un geste du propriétaire : un `GET` ou `HEAD` explicite (le dernier
`-X`/`--method` compte, comme pour gh, et la valeur d'une option comme `--jq` ou `-q` n'est pas une
méthode), avec `-f`/`-F` ou non, ou l'absence de méthode, de champ et de `--input` (avec un champ ou
`--input`, gh envoie un `POST`), ne fait pas partie de ces refus ; elle passe seulement si la liste
d'acceptation ci-dessus l'admet. Un projet ajoute ses gestes avec la clé `owner-gesture` de `docs/agents/usine.md`, une
ligne `<préfixe de commande> | <raison>` chacune ; sans la clé, la liste intégrée s'applique
seule. Ce comportement resserre celui des projets qui gardaient ces gestes dans leurs propres
hooks : ceux-ci peuvent rester, ils tournent à côté.

Cette garde protège d'un accident, pas d'une intention. Les formes qu'elle ne lit pas :

- un wrapper devant `gh` (`env gh`, `command gh`, `/usr/bin/gh`), et pour les scripts de runner un
  wrapper autre que `sudo`, `env`, `nohup`, `bash`, `sh`, `zsh`, `dash`, `cmd /c` et PowerShell
  (`exec ./svc.sh`, `xargs`, `ssh runner ./svc.sh start`) ;
- une mutation GraphQL hors de `gh api graphql` (`curl` vers l'API, un script), et celle d'un
  fichier que le garde ne peut pas lire depuis la machine où il tourne ;
- un script de runner appelé sans argument de runner depuis un dossier qui n'en porte pas les
  fichiers, ou dont le dossier n'est pas connu du garde (`cd "$DIR"`, `cd -`) ;
- le contenu d'un heredoc envoyé à autre chose qu'un shell ou qu'un `gh api graphql`.

Éprouvé sous Linux seulement. Sous Windows, les chemins `C:\...`, `config.cmd` et le dossier d'un
runner Windows sont lus par des tests qui ne dépendent pas du système. La commande de `guard_git`
dans `hooks.json` est écrite pour un shell POSIX (`$(...)`, `case`, `printf`) : c'est celui de
Linux et de macOS, et ce doit être Git Bash sous Windows, ce qui n'a pas été essayé. Elle ne
s'analyse pas sous PowerShell sans Git Bash, et ce que Claude Code y fait d'une commande qui ne
s'analyse pas n'a pas été essayé non plus. `guard_coder` et `guard_readonly`, qui s'écrivent
`... || exit 2`, n'ont pas ce prérequis.

## Les PR qui touchent un chemin protégé

`guard_git` refuse à tout agent `gh pr merge <n>` quand un fichier du diff de la PR commence par une
ligne de la clé `protected-path` de `usine.md`. Le diff se lit par `gh pr view <n> --json files`, sous
le délai des autres appels du garde, là où la fusion s'exécute, comme les checks et la description
(voir la section suivante). Le refus nomme le fichier et le préfixe, et dit que la fusion
revient à l'humain, à lister en fin de compte rendu. La clé déclarée, une liste illisible, ou un `gh`
qui échoue ou dépasse son délai, vaut refus. Sans la clé, le garde ne refuse rien à ce titre. La
consigne de `forge:qc` reste (s'arrêter avant la fusion) : le garde est le filet, la consigne évite
le refus. Essayé sur Linux seulement, par les tests ; pas encore sur un vrai poste Windows.

## Les questions restées sans réponse

Une question qui attend un humain trop longtemps bloque l'usine. La clé `question-default-delay` de
`usine.md` (une ligne, un nombre suivi de `min`, de `h` ou de `j`) en fixe le délai ; `scripts/question_delay.py due`
liste les tickets et les PR ouverts qui portent `ready-for-human`, `needs-info` ou `needs-your-attention`
depuis plus que ce délai (depuis la dernière pose de l'étiquette, ou depuis la dernière décision par défaut
ou le dernier rappel). `forge:feature-build` la lance au début du passage, avant chaque lancement d'un coder et
après chaque fusion, et passe les questions échues à `forge:staff-engineer` ou à
`forge:product-owner`. `question_delay.py route ... --apply` lit leur verdict, pas l'agent qui orchestre :

- `DECIDED`, avec une case de la matrice, une source et un `REVERSIBLE: yes` (exigé du `staff-engineer` ; `product-owner` n'écrit pas la ligne) : la
  décision est postée comme `Décision (<agent>, <case>) par défaut`, que l'humain défait d'un commentaire ;
  `ready-for-human` et `needs-info` sont retirés, `needs-your-attention` posé si la case laisse un veto.
- Tout le reste (`RESERVED`, `DOMAIN`, `TECHNICAL`, une décision sans source, irréversible ou, pour le `staff-engineer`, sans ligne `REVERSIBLE:`) : la décision
  reste à l'humain, qui reçoit un rappel et `needs-your-attention`. Une case réservée à l'humain par la
  matrice n'est donc jamais tranchée par défaut.

Chaque décision par défaut et chaque rappel relancent le délai. Sans la clé, rien n'est listé, tranché ni
écrit (« sans objet »), et aucun délai n'est deviné ; une valeur illisible fait échouer la commande. Le
script ne vérifie pas que l'agent a bien lu la matrice : il lit son verdict. Essayé sur Linux seulement, par
les tests, `gh` simulé ; pas encore contre un vrai dépôt ni sous Windows.

Une session longue qui pose elle-même `ready-for-human` ou `needs-info` puis finit son tour ne lit jamais cette
commande : le hook `question_stop` (Stop) la lui fait suivre. Il lit le transcript, relève les étiquettes que
la session a posées depuis le dernier message de l'humain, garde la session ouverte jusqu'à l'échéance, puis
bloque l'arrêt avec la consigne (décideur, puis `question_delay.py route --apply`). Il passe sur une question
qui porte déjà un rappel, pour un sous-agent, pour un agent du répartiteur (clé `ignored-session`), au
neuvième blocage de suite et à la moindre erreur. Voir [`docs/usine-autonome.md`](usine-autonome.md).

## The infrastructure guard

`guard_infra` runs before every `Bash` and `PowerShell` call. A command it holds is refused to a
subagent (exit 2: Claude Code sets `agent_id` only within a subagent) and gets
`permissionDecision: ask` in the main session, where the human answers the prompt. A failure of the
guard refuses the command (`|| exit 2` and `"onFailure": "block"` in `hooks.json`).

**Held wherever it runs** (a deny list):

- Docker: `rm`, `rmi`, `kill`, `system prune`, `container`, `volume`, `builder`, `buildx`, `image` and
  `network` `prune`, `volume rm`, `network rm`, and their long forms (`container rm` and `kill`,
  `image rm`, the `remove` alias), Docker's global options (`-H`, `--context`) skipped;
  `docker compose down -v` and `--volumes` (also `docker-compose`), while `up` and `down` pass;
- `systemctl` `restart` (and `try-restart`, `reload-or-restart`...), `stop`, `disable`, `mask`,
  `kill`, the power verbs (`reboot`, `poweroff`, `halt`, `kexec`, `isolate`...), and the commands
  `reboot`, `shutdown`, `poweroff` and `halt`;
- `lxc` `config set`, `config unset`, `config edit`, `config device remove`, `delete` (alias `rm`),
  `stop`, `restart`, `restore`, `pause`;
- `service <unit>` and `invoke-rc.d <unit>` with `stop`, `restart` or another verb held for
  `systemctl`;
- `networkctl`, every verb but `status`, `list` and `lldp`; `svc.sh stop` and `svc.sh uninstall`.

**On a host of the `infra-hosts` key**, reached by `ssh`, `scp`, `sftp`, `rsync`, `lxc exec <host>
--`, `lxc shell`, `lxc console` or `lxc file push|edit|delete`, every command off the read list is
held: it is a list of admission, not a detection of writes. The
read list: `docker ps`, `logs`, `inspect`, `images`, `stats --no-stream`; `df`; `free`; `uptime`;
`systemctl status`, `show`, `is-active`; `journalctl` (but `--vacuum-*`, `--rotate`, `--flush`...);
`pgrep`; `ps`; `true`; `cat` of `/proc` files; `lxc list`, `info`, `config show`; and the
project's own check commands, one per line of its `infra-verify` key, matched word for word
(`bash <command>` and `sh <command>` count as `<command>`; another argument is held). The plugin
names no command of a project: without the key, none is admitted.
`sh -c '<read> || true'` is a read. An output redirection to anything but `/dev/null`, an
interactive `ssh`, and any `scp` or `rsync` to or from such a host are not. A destination is matched
through `ssh -G` (aliases, `-o HostName=`, `-J`, `ProxyJump`) and the addresses it resolves to; an
instance by its name. A destination the guard cannot read is held: a variable, a `-F` config, an
`ssh -G` that fails, a resolver that does not answer in time, a jump chain too deep. An IPv4-mapped
IPv6 address (`::ffff:203.0.113.7`) is its IPv4. Without the key no remote host is held, and the
deny list still applies to the command `ssh` runs elsewhere.

**Docker's endpoint** reaches a host too: a `docker` or `docker-compose` call off the read list is
held when its endpoint is on a declared host. Every endpoint given is judged: `-H`, `--host`,
`--context`, `-c`, `DOCKER_HOST` and `DOCKER_CONTEXT`, set before the command, by `env` or by an
earlier `export`. Without any, the current context counts (the one `docker context use` chose). A
context is resolved by `docker context inspect --format '{{.Endpoints.docker.Host}}'`, which reads
the client's configuration and connects to nothing; a context that does not resolve, or a Docker
that cannot be run, is held. Without the key, no context is read.

**Parsed, every command**: a guarded program is found in the words the shell would run, so quotes
and escapes hide none (`dock''er rm`, `d\ocker rm`, `"dock"er rm`). **Looked through**: the prefixes
`sudo`, `env VAR=...`, `heavy-slot [opts] --`, `systemd-run [opts] --`, `timeout N`, `nice`,
`nohup`, `exec`, `command`, `time`, `xargs` and `sshpass`; `sh -c`, `bash -c`, `eval` and a heredoc
fed to a shell; `;`, `&&`, `||`, `|` and a newline; `$(...)`, backticks (not under PowerShell,
where a backtick escapes) and `<(...)`, also in the body of a heredoc whose delimiter is unquoted.
**Behind a `--`**: another tool's hook may rewrite a command into `<program> <path> <verb> -- <command>`,
which would make the guards judge the wrapper. The words after each `--` are judged as a command too,
by `guard_git` (its refusals, a merge being refused as not run alone), `guard_infra`, `guard_coder` and
`guard_readonly` (the gate; a reader whose `readonly-command` prefix opens the wrapper still has the whole
command behind the `--` judged against the read list), as behind `env` or `sudo`. An ordinary `--` (`git checkout -- f`) stays
judged whole. What this does not read: after the `--`, a program named by a variable (`rm -- "$f"` is
no command, so `guard_infra` drops it; `guard_git` reads it as a merge only when a word of the call is a
merge sign), and the words after the `--` of `ssh` and `lxc`, which those programs read themselves.
A part the guard cannot read is held: a program or a verb named by a variable (`docker $VERB`,
`D=dock; ${D}er rm x`, `$CMD rm web`), a shell reading a pipe (`... | bash`), `env -S`, an option
`heavy-slot` does not take. A text the lexer cannot split (unbalanced quotes, an unclosed
substitution) is held when, its quotes and backslashes taken off, it holds a `$` or the name of a
guarded program, and then refused in the main session as in a subagent (bash could not run it
either: the reason asks for a heredoc or a file, not for the human's answer); otherwise it passes,
since the shell cannot run it either. Under PowerShell,
`$name = <command>` judges the command.

**Out of reach, on purpose**: the hook sees the typed command only. A script that cleans its own
resources (`bash infra/e2e-stack.sh`) and testcontainers run what they run. Neither are
`find -exec`, `watch` nor a PowerShell `-Command` string followed. This guards against an accident,
not against intent.

**The human's gesture**: answer the permission prompt, or type the command in the prompt with
`! <command>`. It is not documented that `!` escapes the hooks: the page
[Interactive mode](https://code.claude.com/docs/en/interactive-mode), section "Shell mode with `!`
prefix", only says the command runs "without going through Claude".

**Final by construction**: `guard_git` refuses to every agent the merge of a PR whose diff touches
`plugins/forge/hooks/guard_infra.py` (which holds the read list), `tests/test_guard_infra.py`,
`plugins/forge/hooks/guard_git.py` (which holds this refusal) or `plugins/forge/hooks/hooks.json`
(which runs the guard): "this PR changes the infra guard: only the owner merges it, by hand". It reads the files by
`gh pr view <n> -R <repo> --json files`, and a reading that fails refuses too. A REST merge by
`gh api` is judged on the same files, its endpoint written `repos/...` or
`https://api.github.com/repos/...`; a GraphQL merge mutation is refused, since it names the PR by
a node id the guard does not look up.

A merge runs alone. `guard_git` judges a `gh pr merge` or a `gh api` merge only in one form:
`[cd <path> &&] [GH_REPO=owner/repo] gh pr merge <n> [options] [| tee <file> | cat]`. The PR
number, `-R`, `GH_REPO` and the `cd` path are literal; the options are those of `gh pr merge`,
written one by one (no cluster such as `-sR`), and gh keeps the last `-R`. Only `--body-file`,
`--body`, `--subject` and `--match-head-commit`, and the file of `tee`, may hold a variable, in
double quotes (`--body-file "$T/m.md"`, `| tee "$T/merge.log"`): unquoted, word splitting may slip in a `-R`, and the refusal says
"quote the variable or use a literal path". Anything else in the command refuses the merge with
"run the merge alone": another command (`gh pr edit --add-label` goes in a command of its own),
another assignment (`GIT_DIR`, `GH_HOST`), `export`, `declare`, `typeset`, `pushd`, `builtin`,
`command`, `eval`, `source`, a subshell, `sh -c`, `xargs`, a wrapper, a redirection, a second
`cd`. `cd <path>; gh pr merge` is refused too: if the `cd` fails, the merge runs in the first
directory while the guard read the PR of the other. A merge the guard sees anywhere in the
command counts: behind a wrapper, in `sh -c`, in `eval`, behind a gh alias, or among another
program's arguments (`find -exec gh pr merge`), and a gh call whose group or verb is a variable.
So does a program the shell names (a variable, a `$(...)` or a backtick, quoted or not, behind
assignments and wrappers, at any depth of substitution) whenever a word of the command,
substitutions included and quoted values split on their blanks, is `merge`, `api`, `graphql` or a
path ending in `/merge`: `$(echo gh) pr merge 5`, `` `which gh` pr merge 5 `` and
`G='gh pr merge'; $G 5` are refused as not run alone. In that one form, every reading of the
merged PR (its checks, its description, its files for the protected paths and for the infra
guard) reads the same PR: in the directory of the `cd`, in the repository of `-R`, of the PR's
URL or of `GH_REPO`.

A gh call that names no gh command is read through `gh alias list`, and judged as what its alias
expands to: `gh mm 5` with `mm: pr merge` is a merge; an alias set with `!` is judged as the
script it runs. An alias list that cannot be read refuses the call. That list holds only for a gh
call run alone (a literal `cd` aside): beside anything else (`gh alias set`, a write to gh's
config, a `GH_CONFIG_DIR=` or `HOME=`), the call counts as a merge, refused as not alone.
`gh alias set`, `import` and `delete` are refused to a subagent.

The tests of this refusal live in `tests/test_guard_infra.py` and `tests/test_guard_git.py`:
removing it from `guard_git` turns them red, and changing them is itself such a PR. The owner
merges it in GitHub's web interface (a `! gh pr merge` may still meet `guard_git`, see above).

Known limits of `guard_git`:

- a `gh api` write with a variable in its endpoint escapes the owner gestures
  (`gh api --method PUT repos/$R/collaborators/x`);
- `OWNER_ENDPOINT` does not cover the full URL `https://api.github.com/repos/...`;
- extended globs (`extglob`) are not handled;
- a merge run by a file escapes the guard: a script (`source`, `bash x.sh`, a `!` alias that
  calls one), a program that calls gh or the API itself (Python, `curl`), a gh extension;
- so does a program that runs gh from one argument string (`script -c "gh pr merge 5"`);
- so does a program the shell names in a command where no word names a merge
  (`$(printf 'gh pr mer%s' ge) 5`, a `$G` set by an earlier call); `guard_infra` holds every program
  the shell names, refused to a subagent and asked in the main session.

Tried under Linux only: by the tests, and by hand against the real `ssh -G` and resolver of one
workstation (an alias, an address, a `-J` jump). Not yet in a real Claude Code session, nor under
Windows or PowerShell.

## The ticket budget of a feature

The design of a feature declares `feature-tickets: N` in its header; the ceiling is 12, a constant of
the plugin and not a key of `usine.md`. `guard_ticket_budget` holds it at four moments:

- **At each write of a design.** An Edit, Write or MultiEdit of a `design.md` is refused when it
  leaves `feature-tickets` above 12, below 1 once accepted, below the tickets the feature already
  has, or above a budget the design was once accepted with: taking `statut: accepte` off and back
  on raises nothing, since the hook reads that budget in the file, in its git history (any ref, the
  last 30 commits of the file) and in its state file. A design is accepted only with the key, and an
  accepted design may not remove it. A shell command that writes `statut: accepte` or
  `feature-tickets` into a `design.md` (`sed -i`...) is refused: these go through Edit or Write.
- **At each ticket.** `gh issue create`, a POST by `gh api` on `repos/<owner>/<repo>/issues`, a
  `createIssue` mutation and the issue tools of a GitHub MCP server (`create_issue`, `issue_write`)
  are read for the body's `Motif : <reason>` line, also inside `sh -c`, `bash -c`, `eval`, a shell fed
  by a heredoc, a quoted `$(...)` and behind a wrapper (`env`, `timeout`, `xargs`...). Every ticket
  carries an admitted reason, or it is refused; a misspelled one (`to-ticket`) is no admitted reason.
  `to-tickets F-NNNN` counts for that feature, and so does `fusion-bloquee` with its required
  `Feature: F-NNNN` line. `main-rouge`, `securite` and `demande-<who>` are out of budget, and so is
  `feature-new F-NNNN`, the tracking ticket that `/forge:feature-new` opens: one per feature, a
  second one is refused. A ticket opened earlier with a `Feature: F-NNNN` line and no admitted reason
  still counts. A feature ticket is refused when its design (`<feature-dir>/NNNN-*/design.md`) is
  missing, not accepted, has no budget or one above 12, or when the feature's tickets fill the
  budget: those GitHub's search finds, open or closed (`gh issue list --state all --search`), a
  ticket closed as not planned (`stateReason: NOT_PLANNED`, merged into another) left out, plus
  those the hook let through in the last 10 minutes, which the search index may not show yet. An
  open ticket, a completed one and a reason missing or unknown count. The refusal says to add a
  part to an existing ticket (`Refs #n`).
- **At each edit of a ticket.** `gh issue edit`, a PATCH by `gh api` on `repos/<owner>/<repo>/issues/<n>`
  and the update tools of a GitHub MCP server may not add, remove or change a `Motif :` or `Feature:`
  line of the body (the hook reads the current body with `gh issue view`). A body set by an
  `updateIssue` mutation is refused.
- **At each removal of a ticket.** `gh issue delete`, `gh issue transfer` and the delete or transfer
  tools of a GitHub MCP server are refused on a ticket that holds a place in a budget (a feature
  ticket, or the tracking ticket of a feature) and on one whose body gh cannot give: close it
  instead. `deleteIssue` and `transferIssue` mutations are refused.
- **At each reopening of a ticket.** `gh issue reopen`, a `gh api` call on
  `repos/<owner>/<repo>/issues/<n>` with `state=open` and the update tools of a GitHub MCP server
  with `state: open` bring a ticket closed as not planned back in its feature's count: the hook
  counts as for a new ticket and refuses past the budget. A number or a state it cannot read, or a
  ticket gh cannot give, is refused; `reopenIssue` and an `updateIssue` that sets `state` are refused.
- **At each lever.** With the key `lever-peers` declared in `usine.md` (one session per line), a
  ticket whose body has a `Lever:` line is refused unless it also has a `Peers:` line that names every
  session of the key as a whole word and a `Searched:` line with something after it; the refusal names
  the line, or the peer left out, and comes before the reason check and the reservation, so a refused
  lever reserves nothing. The check reads presence, never truth: it cannot tell that a peer answered or
  that the search was done. Without the key it is not applicable (`Searched:` included): a `Lever:` line
  asks for nothing.

The budget counts tickets, not PRs. A ticket is sized for at most three PRs (`feature-design` step 6
and `forge:product-owner` apply it when they cut), so a feature's PR budget is `feature-tickets` times
3, shown in the completion table. This hook does not hold it: `guard_pr_cap` does, once the key
`ticket-pr-cap` is declared ([The PRs of a ticket](#the-prs-of-a-ticket)).

The hook refuses what it cannot read: a body passed by a variable (`--body "$BODY"`), a command
substitution other than `$(cat <<'EOF' ... EOF)`, a heredoc with an unquoted delimiter whose body
holds `$`, a backtick or a backslash, an editor or a pipe; a count gh cannot make (absent, network,
error, timeout); an alias of gh, gh called through a variable, and any command that names
`api.github.com` with issues or GraphQL (`curl`, `wget`, a script), refused as a precaution. Text in
single quotes, an escaped `\$` or `` \` `` and a quoted heredoc (`<<'EOF'`) are read as written, a
backtick included. Without the key `feature-dir`, the hook takes the value of the plugin's
`templates/usine.md` (`docs/features`): an exception to the rule that an absent key takes no default,
so that a project without the key is not refused every ticket.

The state file is `ticket-budget.json` under `CLAUDE_PLUGIN_DATA`, the plugin's data directory, which
Claude Code gives to hooks; an older Claude Code without it leaves the hook without memory, and the
index lag below is then open. The file is locked on Linux and macOS, not on Windows.

Limits, tried on Linux only, by the tests with a simulated gh, not yet in a real session:
- the memory is per machine: two machines that publish the same feature at the same second can both
  pass at the last slot, as can a ticket created outside the hook (the GitHub web page, another tool);
- a ticket the hook let through but that gh failed to create still counts for 10 minutes;
- closing a ticket as not planned frees a place in the budget: a gesture GitHub shows, that no hook
  checks;
- a shell fed by a pipe (`... | bash`), a script file run by a shell or an interpreter, and a design
  renamed into place by `mv` are not read;
- a GraphQL body variable fed by a JSON `--input` is refused as a precaution, and so is a backtick in
  a double-quoted body under PowerShell, where it is an escape.

## The PRs of a ticket

A ticket holds at most `N` PRs, `N` the key `ticket-pr-cap` of `docs/agents/usine.md` (a whole number
above 0 on one line; `3` in this repository). `guard_pr_cap` refuses a PR whose body cites `Closes #n`
or `Refs #n` when the ticket `#n` already has `N` PRs, open or merged; a PR closed without a merge
leaves its place. It reads these gestures, with the body they carry: `gh pr create`, `gh pr edit`,
`gh api` POST on `repos/<owner>/<repo>/pulls` and PATCH on `.../pulls/<n>`, `gh api` on
`.../issues/<n>` when that issue is a PR (the guard asks `gh api` whether it carries `pull_request`; a
real ticket is not held), the same edit by its other doors (`gh issue edit <n>`, the issue tools of a
GitHub MCP server `update_issue` and `issue_write`, and a `curl` to `issues/<n>`, refused when #n is a
PR because its body cannot be read), and the pull request tools
of a GitHub MCP server (`create_pull_request`, `update_pull_request`), also inside `bash -c`, `eval`,
a nested shell and behind a wrapper (the reader is `hooks/gh_bodies.py`, shared with `guard_cases`).

- **The count** is `gh pr list --state all --search "<n> in:body"`, the PRs kept being those whose body
  cites `#n` by `Closes` or `Refs` (a regex, case free), plus those the hook let through in the last 10
  minutes that GitHub's search may not show yet (the state file `ticket-budget.json` of
  `guard_ticket_budget`, reservations of kind `pr`). The same body sent twice is one PR: a retry after
  another guard or gh refused it costs no place. A refused call reserves nothing.
- **An edit** counts only the tickets its new body cites that the PR's current body did not (read by
  `gh pr view`): a PR already counted for a ticket is not a new one, so the report `forge:qc` writes into
  a PR is never refused, and the PR being edited is left out of its own count.
- **The refusal is the `BLOCKED` of the fourth PR.** `forge:coder` plans at most `N` PRs from its first
  reading of the ticket and returns `RESULT: BLOCKED` instead of a fourth; `forge:feature-build` comments
  the ticket, sets `needs-your-attention`, and passes the decision to `forge:staff-engineer`. No ticket is
  opened because of the cap, and the briefs of `forge:coder` and of `forge:feature-build` say the cap.
- **Raising it.** Only the label `pr-cap-raised` on the ticket raises the cap to 6, and only when the
  last event on that label is its being set (`labeled`) by a login of the key `pr-cap-raiser` (the short
  identifier after ` | ` in a line, else the whole value; the case is free). `accepting-human` is not
  read for this: its accounts may include the agent's, and the key `pr-cap-raiser` must name accounts
  whose token the agent does not hold. The key has an effect only when the human has a GitHub account the
  agent holds no token for; otherwise leave it out, and raise the cap by changing `ticket-pr-cap` in a PR. The guard reads the events by
  `gh api repos/<owner>/<repo>/issues/<n>/events --paginate`, and only when the count has reached the cap.
  Unset by the human, or set again by anyone else after, it raises nothing. Without the key
  `pr-cap-raiser` the step is « sans objet (clé `pr-cap-raiser` absente) »: nobody can raise it, the
  value of `ticket-pr-cap` holds, and the refusal says so. No default is guessed.
- **Without the key** `ticket-pr-cap` the step is « sans objet (clé `ticket-pr-cap` absente) »: the hook
  reads nothing, and no default cap is guessed. A value that is not one whole number above 0, or a key
  repeated, refuses every PR that cites a ticket until it is fixed.
- **From a day.** The key `ticket-pr-cap-since` (one day, `AAAA-MM-JJ`, UTC) keeps out of the count the PRs
  created before it: the guard asks `gh pr list` for `createdAt`, and a PR created that day or after it is
  counted. It lets a project start the cap at a date when tickets already hold more PRs than the cap. Without
  the key the date step is « sans objet (clé `ticket-pr-cap-since` absente) »: no date is guessed, and every
  PR of the ticket counts, whatever its date. Without the key `ticket-pr-cap` the date is not read either. A
  value that is not a valid day, a repeated key, and a PR whose `createdAt` cannot be read, fail closed like
  the rest of the count: the PR that cites a ticket is refused until it is fixed.
- **Maintenance PRs.** The key `ticket-pr-cap-exempt` (protected, one `type(scope)` per line, as
  `chore(factory)`) leaves out of the count every PR whose title starts with `type(scope):`, exactly, open or
  merged alike: a forge pin or a cap date has nothing to do with the ticket it happens to cite. The title is one
  more field (`title`) of the same `gh pr list --json` call; a PR being created (`gh pr create`) is exempt only
  through its `--title` or `-t` argument, and reserves no place, while one with no title, or one the shell
  fills in or escapes, counts. A maintenance PR cites no ticket: `forge:coder` and the git rules of the project
  say so, and a listed PR that cites one is left out of the count all the same. The guard does not read the
  diff, so the dodge it leaves open (a listed title on a PR that is not maintenance) is closed by the judge:
  `forge:qc-conf` refuses, as a `BLOCKER` of rule `F-25`, a title of the key on a diff that is not factory
  maintenance. Without the key the step is « sans objet (clé `ticket-pr-cap-exempt` absente) »: every PR
  counts, whatever its title, and no value is guessed. A line that is not one `type(scope)`, or a listed PR
  whose `title` cannot be read, fails closed like the rest of the count. `gh pr edit`, `gh api` and the MCP
  tools are not exempted by a title: an edit adds tickets to a PR already open, and the other doors are read as
  before. This repository lists `chore(pin)` and `chore(release)`.
- **Small PRs.** The key `ticket-pr-cap-small` (protected, one whole number of lines above 0) leaves out of
  the count every PR whose diff changes fewer lines than that number, open or merged alike: the guard asks the
  same `gh pr list --json` call for `additions` and `deletions` and adds them, so a PR of exactly that many
  lines counts. A PR left out starts no ticket, whatever its date. A PR being created has no diff to read
  before gh runs, so it counts until it is listed. Without the key the step is
  « sans objet (clé `ticket-pr-cap-small` absente) »: every PR counts, whatever its size, no value is
  guessed, and the two fields are not asked. A value that is not one whole number above 0, a repeated key, and
  a counted PR whose `additions` or `deletions` cannot be read, fail closed like the rest of the count. A cap of
  `6` suits a project whose tickets are not sized at the cut, `3` once they are (`forge:feature-design`
  estimates each ticket's size). This repository sets `ticket-pr-cap` to 6 and `ticket-pr-cap-small` to 50.
- **A ticket started before that day.** A ticket with at least one open or merged PR that cites it, created
  before the day of the key, is a started ticket: it finishes the PR in flight (a PR from before the day is
  never counted, so editing it, the `forge:qc` report included, is not refused), then admits one last PR, as a
  last resort. For such a ticket the limit on the PRs created since the day is 1 instead of `ticket-pr-cap`:
  that is a constant of the guard, not a key, and the refusal says the ticket was started before the day. A PR
  closed without a merge does not start a ticket. The label `pr-cap-raised` set by a login of the key
  `pr-cap-raiser` still raises the limit to 6. Without the key `ticket-pr-cap-since` no ticket is a started
  one, since there is no day to start before. No ticket is opened for this last PR: the part of the ticket that
  does not fit stays on that ticket.

The guard fails closed: a body it cannot read (a variable, a command substitution other than
`$(cat <<'EOF' ... EOF)`, an unquoted heredoc whose body holds `$`, a pipe, an editor, a missing file,
and a `gh pr create` without `--body` or `--body-file`, `--fill` included), a count or a PR gh cannot
give (absent, network, error, timeout), a `gh pr edit` whose PR cannot be read, a `gh api graphql`
`createPullRequest` or `updatePullRequest` that cites a ticket, and a `curl` or `wget` to the pulls or
GraphQL of `api.github.com` are refused. `hooks.json` turns a crash into a refusal.

Limits, tried on Linux only, by the tests with a simulated gh, not yet in a real session nor under
Windows:
- the citation forms are those `guard_git` reads (`Closes #n`, `Closes: #n`, `Closes owner/repo#n`,
  `Fixes`, `Resolves`, `Refs #n, #m`), while `forge:coder` counts `Closes #n` and `Refs #n` only; a PR
  that cites no ticket is not held;
- the memory is per machine and needs `CLAUDE_PLUGIN_DATA`: two machines that open the PR at the last
  place in the same minute can both pass, as can a PR opened outside the hook (the web page, another
  tool); an older Claude Code without the data directory leaves the index lag open;
- the label's author is checked by login: a login of `pr-cap-raiser` that the agent also holds a token
  for lets the agent raise its own cap, so the key must name accounts the agent cannot act as;
- a PR opened without a body option (`--fill`, an editor) is refused whatever it cites, because its
  body is the commits' and is not readable before gh runs.

## Les liens du graphe entre tickets

`/forge:feature-build` (étape 1) et la ligne `In parallel:` de `report_mail.py` lisent le graphe de
GitHub (`issue_dependencies_summary.blocked_by`) : un `Blocked by #n` écrit seulement dans le corps
d'un ticket ne bloque rien pour eux. Après la publication des tickets, `/forge:feature-design` lance
`scripts/ticket_graph.py link <suivi> <tickets>` : chaque ticket devient sous-issue de l'issue de
suivi (`POST .../issues/<suivi>/sub_issues`), et chaque ligne `Blocked by #n` (ou `#n, #m`, `#n and #m`)
de son corps un lien `blocked_by` (`POST .../issues/<ticket>/dependencies/blocked_by`). Un lien que le
graphe a déjà n'est pas ajouté une seconde fois. Puis `ticket_graph.py check <suivi> <tickets>` liste
chaque ticket hors de l'issue de suivi et chaque dépendance écrite que le graphe n'a pas, imprime
`GRAPH ok` (code 0) ou `GRAPH missing` (code 1), et sort en code 2 quand un appel de `gh` échoue : un
graphe illisible n'est jamais `ok`. La publication n'est pas terminée tant que la liste n'est pas
vide. Les appels partent du script, pas de la commande d'un agent : `guard_git` n'a pas de ligne à
ajouter à sa liste de `gh api`. Les tickets publiés avant ce changement ne sont pas repris. Éprouvé
par des tests où `gh` est simulé, sous Linux ; pas encore sur un vrai dépôt.

## Le tableau de complétion

`scripts/completion.py` imprime un tableau Markdown, une ligne par feature ouverte (ou par `F-NNNN`
nommé) :

    uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/completion.py" [F-NNNN ...]

| Colonne | Ce qu'elle porte |
| --- | --- |
| Feature | `F-NNNN` et le `titre` de son `idee.md` |
| Suivi | l'`issue:` de son `idee.md` |
| Fermés (completed) / budget | les tickets fermés que compte le budget, sur le `feature-tickets` du design (`?` sans lui) |
| % | les fermés sur les tickets publiés (fermés et ouverts, hors compte exclus), arrondi à l'entier, le dénominateur dans la cellule (`67 % (2 / 3)`) ; `sans objet (aucun ticket publié)` sans ticket. Jamais sur le budget, qu'une feature peut ne pas remplir |
| Ouverts | les tickets ouverts que compte le budget |
| Hors compte (not_planned) | les tickets fermés comme non prévus, hors du budget |
| Reste (numéros ouverts) | les numéros des tickets ouverts |
| PR fusionnées / budget PR | les PR fusionnées de la feature, sur le budget en PR : `feature-tickets` fois 3, un ticket étant taillé pour trois PR au plus (`?` sans `feature-tickets`). Les PR de chaque ticket suivent entre parenthèses (`4 / 45 (#41: 3, #42: 1)`) |
| Relevé (date UTC) | l'heure de la lecture et sa source |

Les tickets d'une feature sont les sous-issues de son issue de suivi (l'`issue:` de son `idee.md`),
lues par `gh api .../sub_issues --paginate`. Sans `issue:`, ce sont ceux que place la recherche du
[budget d'une feature](#the-ticket-budget-of-a-feature) (`to-tickets F-NNNN` et `Feature: F-NNNN`,
chaque corps placé par sa ligne `Motif :`) ; la cellule `Relevé` dit la source. Un ticket fermé
comme non prévu ne gonfle pas les fermés. Les PR fusionnées sont lues par un
`gh pr list --state merged --search "Feature: F-NNNN"` : une PR compte pour chaque ticket que son
corps cite par `Closes #n` ou `Refs #n`, et la cellule `Relevé` en nomme la source. Il n'y a pas
de ligne de total : les dénominateurs des features ne s'additionnent pas. Une feature est ouverte
tant que son dossier n'a pas de `README.md` et que son `etat` n'est pas `hors-perimetre` ou
`abandonnee` (clé `feature-state`). La clé `completion-column` ajoute la colonne propre au projet.
Un compte que gh ne peut pas faire arrête le script (code 2) : aucune ligne n'est devinée.

Le hook `guard_completion` (Stop) lit le dernier message de l'humain dans le transcript. S'il pose
une question (`?`) sur l'avancement (complétion, completion, avancement, progress, pourcentage, ou un
`%` à côté de feature, projet ou `F-NNNN`), ou s'il porte l'un de ces mots à côté d'un `%` ou d'un
`F-NNNN`, la réponse de la session depuis ce message doit contenir ce tableau, avec toutes ses
colonnes ; sinon l'arrêt est bloqué une fois, avec la commande à lancer. La réponse suivante passe
quoi qu'elle porte (`stop_hook_active`). Le hook laisse passer en cas d'erreur : un transcript
absent ou illisible, un événement illisible ou sa propre panne ne bloquent jamais l'arrêt.
Les messages de session (résultats d'outils, notifications, messages d'une autre session) ne sont
pas l'humain. Essayé par les tests seulement, sous Linux et sous Windows ; pas encore dans une vraie
session.

## L'horloge d'un sous-agent : la clé `agent-clock`

La clé protégée `agent-clock` de `docs/agents/usine-gardes.md`, `<alerte> | <arrêt>` en minutes (ce dépôt :
`20 | 45`, ikoro-labs/forge#424, A5), borne la durée d'un sous-agent. Le hook `guard_agent_clock.py` la lit
telle qu'`origin/main` la tient, au `SubagentStart` et au `PreToolUse` de tout outil sauf `SubagentHandback`
et `SendMessage`.

| Moment | Ce que fait le hook |
| --- | --- |
| `SubagentStart` | l'horloge de cet agent (`agent_id`) part, ou repart quand l'agent est repris, et l'alerte se réarme |
| premier appel d'outil sans départ connu | l'horloge part |
| dès `<alerte>` | l'appel suivant passe avec le message d'alerte dans son contexte, une seule fois, au seul agent concerné ; ni étiquette ni commentaire |
| dès `<arrêt>` | chaque appel est refusé, commit et push compris ; le worktree modifié reste ; l'agent rend son rapport |

- **La session principale** n'a pas d'`agent_id` : pas d'horloge.
- **Après un arrêt**, un coder rend `RESULT: FAILED` avec `COMMAND: agent-clock` ; `forge:feature-build`
  lance un coder neuf sur la même partie, depuis la branche poussée, et au second arrêt pose
  `needs-your-attention`. Un juge arrêté ne rend aucun verdict : `forge:qc` le relance une fois, sans
  consommer de tour, et pose la même étiquette au second arrêt.
- **L'état** est dans `$CLAUDE_PLUGIN_DATA/agent-clock/` : par agent, un fichier de départ nommé par
  l'empreinte SHA-256 de son `agent_id` et, à l'alerte, un second fichier à côté, `<empreinte>.alerted`,
  retiré quand l'horloge repart. Rien ne purge ce dossier.
- **Échec fermé** : une valeur illisible, un état illisible ou impossible à écrire, un événement illisible ou
  une panne du script refusent l'appel. La panne du script refuse aussi les appels de la session principale :
  la commande de `hooks.json` finit par `|| exit 2`. Quand git ne sait pas lire `origin/main`, le
  sous-agent n'est refusé que si un fichier de l'arbre nomme la clé.
- **Sans la clé**, « sans objet (clé `agent-clock` absente) ». Le script tourne quand même à chaque outil.

Éprouvé par `tests/test_guard_agent_clock.py` (dépôts jetables, horloge du poste remplacée, les commandes de
`hooks.json` jouées par un shell), sous Linux seulement. Pas encore dans une vraie session de Claude Code :
ni la remise de l'alerte au sous-agent, ni un `SubagentStart` à la reprise d'un agent par `SendMessage`, ni
un agent à schéma (`StructuredOutput` n'est pas exempté) n'ont été joués.

## Le ménage après un agent

Ce qu'un agent laisse derrière lui (son worktree, sa branche, ses caches, ses bundles de sauvetage)
se nettoyait à la main à chaque relais, par de la prose. Le hook `agent_cleanup.py` le fait, au
`SubagentStop` et au `SessionStart` (ikoro-labs/forge#199, point c). Ce n'est pas un garde : il
observe, échoue ouvert, sort toujours en 0 (`; exit 0` dans sa commande de `hooks.json`, jamais de
code 2, qui retiendrait l'agent au `SubagentStop`) et a un `timeout` de 30 secondes. Il agit sur la
copie principale du dépôt, même quand l'événement vient d'un worktree, sans réseau (aucun `git
fetch`), et ne fait rien hors d'un dépôt git. Une erreur de lecture ne supprime rien : le doute garde.

| Étape | Ce qu'il fait | Clé |
| --- | --- | --- |
| Worktrees `.claude/worktrees/agent-*` | retire celui d'un agent fini : verrouillé par un détenteur mort, ou non verrouillé et que Claude Code note rendu depuis plus de 30 minutes (voir plus bas). Propre (`git status --porcelain` vide, non suivis compris), il est déverrouillé s'il l'est, puis retiré sans `--force` ; sa branche garde son travail. Sale, ou à tête détachée dont le commit n'est dans `main`, `origin/main` ni aucune branche distante, il est laissé et signalé | aucune |
| Branches `worktree-agent-*` | `git branch -D` de celles qu'aucun worktree ne tient et dont la tête est dans `main` ou une branche de suivi distante | aucune |
| Caches d'agents | au `SubagentStop` seulement, supprime les sous-dossiers directs du dossier que nomme la transcription de l'agent qui s'arrête (`agent_transcript_path`) ; un voisin, un lien symbolique, un fichier restent | `agent-cache-dir` |
| Bundles de sauvetage | supprime chaque `*.bundle` dont toutes les têtes (`git bundle list-heads`) existent dans le dépôt et sont dans `main` ou une branche distante ; un bundle illisible ou à tête absente reste et est signalé | `rescue-bundle-dir` |

Ce qu'est un agent fini dépend du verrou de son worktree. Verrouillé : le verrou de Claude Code
(`claude agent agent-<id> (pid <N> start <S>)`) nomme le pid de la session, pas celui de l'agent ; il
vit tant que la session vit, et l'agent est fini quand son détenteur est mort. Un pid qui vit mais n'a
plus la date de départ du verrou a été réattribué et compte comme mort ; c'est la règle de
`live_agents`, partagée par `handoff_header.lock_holder_alive`. Sous Windows le verrou s'arrête au pid,
et un pid vivant vaut détenteur vivant.

Non verrouillé : un agent réveillé par `SendMessage` travaille dans son worktree sans le verrouiller
(`forge:feature-build` réveille ainsi ses coders), donc l'absence de verrou ne dit rien. Le hook lit ce
que Claude Code écrit de chaque sous-agent sous son dossier de config (`CLAUDE_CONFIG_DIR` s'il est posé,
sinon `~/.claude`) : `projects/<projet>/<session>/subagents/agent-<id>.meta.json`, qui porte
`"finished": true` une fois l'agent rendu, et `agent-<id>.jsonl`, sa transcription ; `<id>` est celui de
`.claude/worktrees/agent-<id>`. Le worktree n'est retiré que si la méta dit `finished: true` et que la
transcription n'a pas été écrite depuis 30 minutes (la constante `TRANSCRIPT_GRACE`, au-delà du plus
long appel d'outil). Une méta ou une transcription introuvable ou illisible, ou un `finished` qui n'est
pas `true`, garde le worktree, sans rapport. Au `SubagentStop`, le worktree de l'agent qui s'arrête
reste donc (sa transcription vient d'être écrite, ou la session le verrouille encore) et un passage
suivant le retire.

Le coût de ce délai : un coder rendu, propre et poussé, puis réveillé par `SendMessage` plus de 30
minutes plus tard, ne retrouve plus son worktree. Son travail reste sur sa branche poussée, et
`forge:feature-build` relance alors un coder en mode correction, qui part de cette branche. Ce que
devient `finished` quand un agent est réveillé n'a pas été observé : c'est pourquoi la règle demande
aussi le silence de la transcription.

`guard_git` refuse `git branch -D` à un agent, sauf si un bundle vérifié couvre la branche (voir
« Supprimer une branche locale ») ; le hook lance lui-même cette commande, par `subprocess`, sur le
seul motif `worktree-agent-*` et ces conditions.
Les deux clés sont des dossiers, `~` développé ; une clé absente rend son étape « sans objet (clé
`<nom>` absente) », sans valeur par défaut, et un dossier qui contient le home ou le dépôt est ignoré.
Les caches ne se purgent jamais au `SessionStart` : d'autres sessions du poste peuvent avoir des
agents vivants dans le même dossier. Chaque élément retiré, supprimé ou laissé fait une ligne, dans
`systemMessage` (et `additionalContext` au `SessionStart`) ; rien n'est dit quand il n'y a rien.

Limites connues :

- « Contenu dans une branche distante » se lit dans les branches de suivi telles qu'elles sont au
  dernier `git fetch` : une branche poussée par un autre poste y est absente tant qu'on n'a pas
  récupéré.
- Un fichier ignoré par git (`node_modules`, un cache de build) disparaît avec le worktree propre
  qui le portait : `git status --porcelain` ne le liste pas.
- Un cache nommé par la transcription d'un agent qui s'arrête, mais dont `guard_output` refuse la
  sortie au même `SubagentStop`, est supprimé alors que l'agent continue (les deux hooks tournent en
  parallèle) : l'agent le recrée.
- Un agent que Claude Code crée à l'instant est exposé pendant quelques millisecondes entre la
  création de sa branche et celle de son worktree : une branche `worktree-agent-*` sans worktree, à
  la tête de `main`, est supprimée. Cette fenêtre n'a été observée ni essayée contre un vrai
  lancement d'agent. Entre la création du worktree et son verrou, le worktree reste : sa méta ne dit
  pas encore `finished`.
- La règle de l'agent fini lit des fichiers que Claude Code écrit sans les documenter (la méta et la
  transcription d'un sous-agent) : elle a été relevée sur un poste Linux le 2026-11-15, pas dans une
  doc de Claude Code. Un format qui changerait garde les worktrees, sans les retirer.- Essayé par les tests seulement, sur des dépôts jetables (un dépôt nu en `origin`) sous Linux
  (la date de départ du verrou n'y est comparée que sous Linux) ; rien n'a été essayé sous Windows
  hors de la CI, qui ne prouve pas le hook sur un vrai poste. Que `agent_transcript_path` soit dans l'événement
  `SubagentStop` est lu dans le schéma du binaire de Claude Code 2.1.325 et utilisé déjà par
  `guard_output`, pas relevé sur un événement réel. Pas encore dans une vraie session.

## Compléter ou remplacer, sans éditer le plugin

- **Un complément** est un fichier du projet : ses skills de domaine, son arbitre du métier, ses
  propres hooks restent dans son `.claude/` et coexistent avec le plugin, dont les noms préfixés ne
  les heurtent pas. Ses hooks de `.claude/settings.json` tournent à côté de ceux du plugin.
- **Un remplacement** est un skill ou un agent du projet sous un autre nom, que la configuration
  désigne.
- **Le cache du plugin ne s'édite jamais** : il est réécrit à chaque version. Un écart qui vaut
  pour tous les projets se propose en PR à ce dépôt.

Ce qui reste forcément dans chaque projet, parce que ce n'est pas Claude Code qui le lit : les
gardes de CI, le modèle de PR, les hooks git. La CI ne charge aucun plugin.

## Gestes humains

Ce qu'aucun agent ne fait à la place d'un humain :

1. Créer le dépôt `ikoro-labs/forge` (fait), et choisir ses contributeurs, seuls comptes à
   y avoir le droit d'écriture.
2. Sur chaque poste (bureau, PC personnel), dans chaque projet : approuver le dossier et lancer
   les deux commandes de l'étape 3 d'**Installer dans un projet**. Un utilisateur sans droit
   d'écriture installe le plugin et monte de version de la même façon.
3. Une fois `forge` 1.1.0 installé dans chaque projet du poste qui fait des passations : retirer de
   `~/.claude/settings.json` les entrées `UserPromptSubmit` et `PostToolUse` qui lancent la copie
   `~/.claude/hooks/handoff_trigger.py`, puis cette copie et ses deux voisins
   (`handoff_header.py`, `handoff_relay.sh`) ; garder `~/.claude/hooks/state/`, qui porte les
   passations et les compteurs. Remplacer la règle de permission qui autorise
   `bash ~/.claude/hooks/handoff_relay.sh` par la même règle sur le relais du plugin
   (`~/.claude/plugins/cache/ikoro-labs/forge/<version>/hooks/handoff_relay.sh`). Jusque-là, le
   hook du plugin se tait et la copie reste celle qui tourne.
4. À la montée vers `forge` 1.2.0 : remplacer la règle de permission qui autorise
   `bash ~/.claude/plugins/cache/ikoro-labs/forge/<version>/hooks/handoff_relay.sh` par
   `uv run --no-project --quiet python ~/.claude/plugins/cache/ikoro-labs/forge/<version>/hooks/handoff_relay.py`.
   Le relais bash n'existe plus.
5. Dans ce dépôt, une fois par poste qui y développe : les deux commandes de l'étape 3
   d'**Installer dans un projet**, depuis sa racine.
   `main` est protégée par un ruleset qui exige les checks de la clé `required-contexts` de
   `docs/agents/usine.md` (Settings, Rules, Rulesets, ciblant la branche par défaut). Sans
   protection, seul `guard_git` retient une fusion dont un check n'est pas vert. `forge:qc-gate`
   lit la protection dans les rulesets comme dans l'ancienne protection de branche.

La montée d'épingle n'en est plus un, depuis le 2026-11-21 : la PR qui la porte, dans ce dépôt comme
dans un projet consommateur, est ouverte et fusionnée sur ACCEPT par l'agent (voir **Laisser la session
ouvrir la PR de montée**). Les deux commandes de **Monter de version** restent à lancer sur chaque
poste une fois la PR fusionnée, par `pin_sync.py apply` entre deux tickets ; aucun garde de forge ne les
réserve à l'humain, mais aucun agent ne les a encore lancées sur un vrai poste.

## Output structure

`guard_output` (hooks `SubagentStop`, `Stop`, and `PreToolUse` on `Bash`, `PowerShell`,
`SubagentHandback`, `SendMessage` and the GitHub tools of an MCP server) checks each output with `plugins/forge/scripts/output_check.py`, which a skill
can also run on a body before it posts it:

| Output | Checked against | Refused |
| --- | --- | --- |
| final text of `forge:coder`, `forge:qc-conf`, `forge:qc-gate`, `forge:staff-engineer`, `forge:product-owner`, or the same name without `forge:` | the block its `agents/<name>.md` declares, keys closed | once; a second non-conforming output passes and is logged |
| final text of any other agent | `templates/subagent-return.md` | once, then logged |
| body of `gh issue create\|edit\|comment\|close -c`, `gh pr create\|edit\|comment\|review\|merge\|close -c`, `gh api ... -f\|-F body=` or `--input`, `gh api graphql` mutations `addComment`, `createIssue`..., read by `hooks/gh_bodies.py` (the reader `guard_cases` shares: gh behind a wrapper, in `bash -c`, `eval` or a substitution, a file after a `cd`); the text of a GitHub MCP tool, by the words of its name | `ticket.md`, `pr.md`, `comment.md`, or `verdict.md` when it opens with `VERDICT:` | every time |
| the session's reply to the human | `templates/session-reply.md` | once per stop (`stop_hook_active`), then logged |
| a `SendMessage` to another session (an address `uds:`, `bridge:` or `did:`, or the name or id of a session of `~/.claude/sessions/`) | `templates/billet.md`, the billet | every time: the message does not leave |

The reply carries five fields: `Done`, `Measured`, `Awaiting your decision`, `CI and runners` and
`Features` (or `Fait`, `Mesure`, `Attend ta décision`, `CI et runners`, `Features`, the last being the
same word in both languages). The first three are the rows of one table headed `| Field | State |` (or
`| Champ | État |`), with its separator row; the guard refuses one of them written as a prose line or a
heading, or a row with no state. `CI and runners` is one line, which `scripts/report_mail.py --line`
prints from the `report-*` keys of `usine.md` (see [Le mail de relevé](#le-mail-de-relevé)); without
those keys the line reads `not applicable`.

`Features` is the output of `scripts/report_mail.py --features`, copied as printed, from the same
calculation as the Features part of the mail: a table with one row per open feature (`Feature`,
`Closed / total`, `Merged PRs`, `Open PRs`, `Blocked`, `Ready`; `Merged PRs` is the cell of the
completion table, the merged PRs that cite the feature's tickets over three times its budget, `-` when `gh` cannot say),
then a line `In parallel:` that names the ready
tickets and the features that fit in the free slots, or says `no proposal` and why. Without
`report-repo`, without `feature-dir` or without an open feature, the script prints one line instead
(`Features: not applicable (key ... absent).`, `Features: no open feature.`). The `Stop` guard
refuses a reply without the field, and a field that is neither the table (its header row, its
separator, a row per feature, the `In parallel:` line) nor one of those lines. The block comes from
the script, so it counts neither in the 15 lines of the template nor in the words of the reply.
The handoff of a session carries the same block (see [La passation](sessions.md#la-passation)).

The billet is the message between two sessions of a host: the lines `from`, `type` (`claim`, `release`,
`info`, `question`, `reply`), `resource`, `ticket`, `measure` (`load=1.25 memory=5200MB
time=2026-11-16T14:13+01:00`, the time in ISO 8601 with its offset) and `awaits` (`nothing`, `reply`),
a `---` line, then 60 words of prose at most, all in English. The guard names every deviation: a
missing, empty, repeated or unknown field, a missing `---`, a value outside its list, a time without
its offset. `resource` takes its values from the key `shared-resource` of `usine.md` (and `none`); without
the key that check is sans objet and any non-empty value passes. A message to an agent of the session
(`main`, a teammate) and a structured message are not judged.

The hook holds the billet to the host's clock: a `time` more than 5 minutes from it is refused, with
both instants named. The session handoff (see [Céder la main](sessions.md#céder-la-main-à-la-session-interactive))
has two more types of billet, each with one field that belongs to it alone: `handoff-request` adds
`session: <id>`, and the hook checks that the id is the one of a session of `~/.claude/sessions/`
(its first eight characters will do, as `claude --bg` prints them); `handoff` adds `handoff: <path>`,
and the hook checks that the file exists and that its header names the receiver, the session `to`
addresses, as its successor, by the rule of `handoff_header.py successor-ok` (a header with no
successor recorded is refused here, where `successor-ok` lets an older handoff pass, because
`set-successor` runs before the path is sent). The receiver must be addressed by its registered name
or id: an address the registry does not resolve leaves nothing to hold the header to. The template
header's `max-lines` is 24, room for the seventh field. Not yet tried in a real session: the
`SendMessage` input (`to`, `message`) was read in the strings of Claude Code 2.1.325, not captured from a
real hook event, and the suite alone has run the guard.

The word caps (ticket 150, comment 150, PR 200, session reply 150, subagent return 200), the
`max-lines` of each template header (ticket 25, PR 40, comment 12, session reply 15, subagent
return 20, in written lines; a verdict has none; `max-lines: 0` in a project's template lifts it, as `0` lifts a word cap) and the 60-word paragraph cap hold when the project sets no key; code blocks and table cells count in the
total, HTML comments do not, and the paragraph cap skips tables and code blocks. The keys
`output-words-<kind>`, `output-template`, `output-agent-format` and `output-extra-keys` of
`plugins/forge/templates/usine.md` adjust them. The journal of outputs let through is
`~/.claude/hooks/state/structured-output/journal.jsonl`. A body the guard cannot read (a variable,
a file it cannot open, a pipe into standard input) is refused, and so is `curl` or `wget` to
`api.github.com`; `Stop` lets through a reply it cannot read, and a crash passes: only exit 3 blocks. Tried by
the suite of `tests/` only, not yet in a real session.

## Les documents que l'agent écrit

Le hook `after_write` tient trois règles de documentation que les projets portaient en prose,
chacune par une clé de `docs/agents/usine.md` (gabarit : `plugins/forge/templates/usine.md`,
section Hooks). Une clé absente rend son contrôle sans objet, sans valeur par défaut.

- `doc-frontmatter` : un `.md` écrit dont le chemin suit un motif s'ouvre sur un frontmatter
  portant un `type` non vide.
- `doc-index` : à chaque écriture d'un tel fichier, l'index des documents est reconstruit depuis
  `git ls-files`, et réécrit seulement si son contenu change.
- `doc-cap` : un plafond de mots ou de lignes sur le corps d'un fichier, frontmatter exclu ; un
  fichier déjà au-dessus à `HEAD` ne peut plus grandir, les autres tiennent sous le plafond. Un
  amendement se fait en écrivant un nouveau document qui remplace l'ancien.

Un refus sort en code 2 : la ligne que l'agent voit dit le fichier, la règle et ce qu'il faut
faire, et l'écriture reste. Seul le fichier écrit est jugé, donc l'existant que personne ne touche
ne bloque rien : le cliquet est naturel. Un fichier écrit par une commande de shell (un heredoc,
`sed`) ne passe pas par ce hook, comme pour le tiret cadratin ; le hook de commit du projet reste
le filet de ceux-là. Éprouvé par la suite de `tests/` sous Linux seulement (dépôts git jetables) ;
pas encore dans une vraie session.

## Le mail de relevé

`scripts/report_mail.py` construit le mail de relevé de l'usine (HTML) à partir des clés `report-*` de
`docs/agents/usine.md` (section « Rapport » de `plugins/forge/templates/usine.md`) : il imprime le
mail et sort en code 10, sans rien imprimer, quand rien n'a changé depuis le dernier envoi ; une fois
le mail envoyé, `report_mail.py --sent` enregistre l'envoi. L'état (`state.json`, le mail en attente
`mail.html`) vit dans `--state-dir`, sinon dans `~/.claude/hooks/state/report-mail/<dépôt>`.

`report_mail.py --line`, `--slots` et `--features` impriment, sans état ni envoi, la partie « CI and
runners » en une ligne, les places libres en une ligne et la partie « Features » en tableau Markdown
(la même donnée que celle du mail, `features_state`, plus les tickets bloqués et les features qui
tiennent dans les places libres) ; ils sortent en code 1 quand `gh` échoue. La réponse de session
reprend les deux premières lignes et ce tableau (voir [Output structure](#output-structure)).

Le hook `guard_report_mail` (`PreToolUse` sur `Bash` et `PowerShell`) lit `mail.html` quand une
commande lance `report_mail.py --sent`, et le compare à `templates/report-mail.md` par
`output_check.py` : un mail sans « What changed », « Awaiting you » (ou `Ce qui a changé`, `Ce qui
t'attend`), sans « CI and runners » ou sans tableau, ou de plus de 500 mots (clé
`output-words-report-mail`), est refusé et l'envoi n'est pas enregistré. Essayé par la suite de
`tests/` seulement, pas encore sur un vrai poste.

## Limites connues

- **Une source par marketplace et par poste** : la marketplace `ikoro-labs` n'est connue qu'une
  fois par poste, à la source du dernier projet qui l'a déclarée (`claude plugin marketplace add`).
  L'ouverture d'une session ne la remet pas sur le `ref` du projet. Deux projets d'un même poste
  peuvent tourner sur deux versions, car chaque installation garde son propre dossier de cache ;
  mais `install` et `update` prennent la source du poste. D'où la redéclaration de l'épingle avant
  chacun d'eux.
- **Dépendance à GitHub** : un poste neuf ou une nouvelle version ne s'installent pas si GitHub
  est injoignable.
- **Noms préfixés** : `forge:coder`, `/forge:qc`. Les commandes tapées, les tests et les mesures
  d'un projet qui lisent un nom d'agent doivent suivre à la migration.
- **Frontmatter des agents** : un agent de plugin ignore `hooks`, `permissionMode`, `mcpServers` et
  `initialPrompt`. Les gardes des agents sont donc des hooks globaux du plugin, filtrés sur
  `agent_type` (`forge:coder`, `forge:qc-gate`...) ; un filtre faux ne s'appliquerait à personne,
  en silence, d'où les tests de `tests/`.
- **Aucun `CLAUDE.md`** n'est chargé depuis un plugin : la constitution reste celle du projet.
- **`gh api` et les gestes du propriétaire** : une écriture `gh api` dont le point d'accès contient
  une variable leur échappe (`gh api --method PUT repos/$R/collaborators/x`).
- **`OWNER_ENDPOINT`** ne couvre pas l'URL complète `https://api.github.com/repos/...`.
- **Globs étendus** : `guard_git` ne traite pas les globs étendus (`extglob`).
- **Une fusion seule** : `guard_git` ne juge une fusion que sous la forme
  `[cd <chemin> &&] [GH_REPO=owner/repo] gh pr merge <n> [options] [| tee <fichier> | cat]`, et
  refuse toute autre (« run the merge alone ») : une autre commande, `export`, `pushd`, `eval`,
  `sh -c`, un sous-shell, une redirection. `cd x; gh pr merge` est refusé : si le `cd` échoue, la
  fusion part du premier dossier, et le garde aurait lu la PR de l'autre. Seules les valeurs de
  `--body-file`, `--body`, `--subject` et `--match-head-commit`, et le fichier de `tee`, acceptent
  une variable, entre guillemets doubles. Un programme que le shell nomme (variable, `$(...)`,
  accent grave) compte comme une fusion dès qu'un mot de la commande, substitutions comprises, est
  `merge`, `api`, `graphql` ou un chemin qui finit par `/merge` : `$(echo gh) pr merge 5` est
  refusé. Sans un tel mot (`$(printf 'gh pr mer%s' ge) 5`), `guard_git` ne le voit pas ;
  `guard_infra` retient tout programme que le shell nomme, refusé à un sous-agent et demandé en
  session principale. L'étiquette `agent-merged` se pose dans une commande à part.
- **Alias gh** : un appel gh qui ne nomme aucune commande de gh est lu par `gh alias list` ; seul
  ou derrière un `cd`, il est jugé selon son expansion, à côté d'autre chose il compte comme une
  fusion. `gh alias set`, `import` et `delete` sont refusés à un sous-agent.
- **Fusion lancée par un fichier** : un script (`source`, `bash x.sh`), un programme qui appelle
  gh ou l'API lui-même (Python, `curl`), une extension gh, ou un programme qui lance gh depuis une
  seule chaîne (`script -c "gh pr merge 5"`) échappent au garde.

### Éprouvé sur un poste (Claude Code 2.1.303, 2026-10-19)

Les quatre points restés à confirmer, essayés dans des projets jetables :

- **Deux projets, deux `ref`** : possible, avec la limite ci-dessus. Un projet épinglé sur 1.0.0,
  un autre sur 1.0.1 : chacun a gardé sa version, jusqu'à un `update` lancé dans le premier, qui
  l'a fait passer en 1.0.1 ; redéclarer son épingle puis relancer `update` l'a ramené en 1.0.0.
- **`qc` du projet et `forge:qc`** : `/qc` lance le skill du projet ; `forge:qc` reste joignable
  sous son nom préfixé, et les deux figurent dans la liste des skills. Pendant la transition, les
  commandes qui doivent viser le plugin écrivent `/forge:qc`.
- **`guard_coder` dans un worktree** : un `forge:coder` lancé avec `isolation: worktree` porte bien
  `agent_type: "forge:coder"` dans l'événement du hook. Rejoué sur `guard_coder`, cet événement
  est refusé pour `gh pr merge` comme pour le skill `forge:qc`, et le même événement avec un autre
  `agent_type` passe.

  Avec le ticket #65, `guard_coder` lit aussi le champ `cwd` de l'événement : il refuse au
  coder une écriture (`Edit`, `Write`, `MultiEdit`, `NotebookEdit`) ou une commande git hors de son
  worktree, tout `cwd` qui n'est pas un worktree lié (coder lancé sans isolation), `git push` avec
  `-u`, `--set-upstream`, `-f` ou `--force`, et `git config` en écriture. Ce comportement n'a été
  essayé que par les tests, sur un dépôt temporaire et un worktree lié réels, pas encore dans une
  vraie session ; le champ `cwd` d'un coder isolé reste à confirmer sur un poste.
- **Marketplace injoignable au démarrage** : avec git coupé vers GitHub, la session charge la
  version en cache, skills et agents compris.
