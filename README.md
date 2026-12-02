# forge

![forge : l'usine logicielle agentique, de l'idée à la PR fusionnée](docs/banniere.png)

Un plugin Claude Code qui fait travailler une équipe d'agents sur un projet, de l'idée d'une
feature jusqu'à la PR fusionnée. Les humains n'interviennent qu'aux points de validation :
accepter un document, trancher une question qu'aucun agent n'a le droit de trancher.

Chaque projet installe forge à une version épinglée et garde chez lui ce qui lui est propre : sa
configuration, ses règles, ses skills de domaine.

![Architecture de forge : le projet et son épingle, la chaîne des features, la boucle d'un ticket jusqu'à la fusion, les hooks](docs/architecture.svg)

## Comment ça marche

1. **On écrit la feature.** Une idée (`/forge:feature-new`) devient un cadrage, une spec puis un
   design, chacun écrit par un skill et accepté avec `/forge:feature-accept`, tapé par un humain ou, sous la
   clé `agent-autonomy`, lancé par le modèle. Le
   design accepté est découpé en tickets, par le skill de découpage du projet ou à la main.
2. **Un agent code chaque ticket.** `/forge:feature-build` confie chaque ticket prêt à
   `forge:coder`, qui le code en test-first dans son worktree jusqu'à une PR, en parallèle quand
   les tickets ne dépendent pas les uns des autres.
3. **Deux agents relisent la PR.** `/forge:qc` lance `forge:qc-gate`, qui rejoue la CI et mesure
   sans donner d'avis (dont l'âge des dépendances qu'une PR ajoute à un lockfile, clés `lockfile` et
   `dependency-min-age`), puis `forge:qc-conf`, qui juge le diff contre le ticket et rend ACCEPT ou
   REJECT. Une PR acceptée est fusionnée, sauf si elle touche un chemin protégé (clé
   `protected-path`) ou retire un droit que le projet déclare (clé `never-weaken` : une ligne
   retirée, un nombre relevé, un rang abaissé) : un humain la fusionne alors, ou, sur un chemin protégé
   et avec la clé `merge-grant`, son clic vérifié la fait fusionner. Une PR refusée
   retourne au coder pour un second tour.
4. **On vérifie et on clôt.** `/forge:feature-verify` relie chaque critère d'acceptation au test
   qui le prouve, `/forge:feature-review` joue le parcours sur l'application réelle et juge chaque
   écran contre la source (un juge en lecture seule, une seconde lecture des `tenu`, la matrice mise à
   jour, un ticket par lot d'écarts, en boucle sous `/forge:feature-build` : déclenchée par la fusion,
   ses écarts repartent en construction, et la recette attend zéro bloquant et zéro majeur), `/forge:feature-close` écrit ce qui a été livré.

Une question technique ou produit en chemin va d'abord à `forge:staff-engineer` ou à
`forge:product-owner`, qui la tranchent selon la matrice des droits de décision du projet, ou
disent qu'elle revient à un humain ; passé le délai de la clé `question-default-delay`, une décision que la matrice leur donne se poste par défaut, réversible, et ce qu'elle réserve à l'humain lui est rappelé. Un projet dont l'utilisateur écrit la clé `agent-autonomy` laisse
le modèle lancer lui-même ces commandes, `/forge:feature-accept` et `/forge:release` compris. Des hooks gardent le tout : aucun agent ne pousse sur `main`,
ne fusionne une PR rouge, ou ne sort de son rôle.

## Ce que le plugin apporte

| Agent | Rôle |
| --- | --- |
| `forge:coder` | code un ticket jusqu'à une PR ouverte, sans la relire ni la fusionner |
| `forge:qc-gate` | rejoue les portes d'une PR (CI, tests, checks) et rend un tableau de mesures |
| `forge:qc-conf` | juge une PR : ACCEPT ou REJECT |
| `forge:staff-engineer` | tranche une question technique ou de gouvernance |
| `forge:product-owner` | tranche une question produit |
| `forge:review-judge` | juge l'écran réel d'une feature contre sa source, en lecture seule |
| `forge:review-recheck` | relit chaque verdict tenu de cette revue avant publication |

| Skills | Pour |
| --- | --- |
| `/forge:feature-new`, `-brainstorm`, `-frame`, `-spec`, `-design` | écrire une feature, de l'idée aux tickets |
| `/forge:feature-guide` | conduire la conception avec un expert métier, question par question |
| `/forge:feature-accept` | accepter un document : tapé par un humain, ou lancé par le modèle sous `agent-autonomy` |
| `/forge:feature-build`, `/forge:qc` | coder les tickets, relire et fusionner les PR |
| `/forge:feature-verify`, `-close`, `-status` | la recette, la clôture, et où en est chaque feature |
| `/forge:feature-review` | la revue de bout en bout : le parcours joué sur l'application réelle, jugé contre la source sur des captures |
| `/forge:audit-jetons` | compter les jetons dépensés par chaque rôle |
| `/forge:slo` | le rapport des objectifs de service : valeur, budget d'erreur restant, état, tendance |
| `/forge:incident` | la revue sans blâme d'un incident `sev1`, `sev2` ou de l'usine : faits datés, cause, ce qui l'a laissé passer, correctif (un contrôle et son test, ou un cas du jeu de référence) |
| `/forge:release` | la publication continue : quand une version est due, l'agent la publie seul si la clé `agent-autonomy` est `on`, que l'essai de bout en bout passe et qu'aucun `sev1` n'est ouvert (l'état des SLO est cité, il ne bloque pas), sinon il n'ouvre que la PR de version et la rend à l'humain |
| `/forge:tdd` | ce qu'est un bon test, les coutures, les anti-patterns, la boucle et les mocks |
| `/forge:codebase-design`, `/forge:domain-modeling`, `/forge:improve-codebase-architecture` | le vocabulaire de conception que partagent les rôles |

<a id="ce-que-les-hooks-gardent"></a>

| Hook | Ce qu'il garde |
| --- | --- |
| `guard_git` | pas de commit ni de push sur `main`, pas de `--force`, pas de fusion ni de tag sans la clé `agent-autonomy` à `on` dans `origin/main`, pas de fusion d'une PR dont un check n'est pas vert ou dont un fichier touche la clé `protected-path` (levé pour la seule tête qui porte le statut d'un clic vérifié, clé `merge-grant`, [détail](docs/usine-autonome.md#le-clic-vérifié--la-clé-merge-grant-ticket-3)), pas de fusion dont le message, la description ou un commit de la branche ferme un ticket que la PR cite en `Refs` (une liste de commits que `gh` ne rend pas vaut refus), pas de geste du propriétaire du dépôt (runners, protection, collaborateurs, secrets, visibilité), pas de variable de localisation de git (`GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`, `GIT_COMMON_DIR`, `GIT_OBJECT_DIRECTORY`) ni d'option `--git-dir` ou `--work-tree`, nus ou derrière `if`, `then`, `time`, `!`, `env` ou `bash -c` |
| `guard_infra` | the infrastructure gestures (`docker rm`, `systemctl restart`, `lxc delete`..., and anything off the read list on a host of the `infra-hosts` key): refused to a subagent, asked in the main session; see [The infrastructure guard](#the-infrastructure-guard) |
| `guard_coder` | le coder ne fusionne pas, ne relit pas, ne lance ni `forge:qc` ni la revue de bout en bout, ne ferme pas de ticket, n'écrit que dans son worktree, ne pousse ni avec `-u`, ni avec `-f`, ni avec `--force-with-lease`, ne rebase pas (`git rebase`, `git pull --rebase`), n'indexe pas l'arbre entier (`git add -A`, `.`, `:/`, `git commit -a`), refuse toute commande qui nomme littéralement `merge_grant.py` ou le module `merge_grant` sauf lecture simple reconnue ([règle](docs/usine-autonome.md#le-clic-vérifié--la-clé-merge-grant-ticket-3)), ne lance pas de suite (`python -m unittest`, `pytest`, une ligne de `ci-replay` ou de `red-replay`) sans `bounded_run.py --`, y compris derrière `if`, `then`, `time`, `!` ou `bash -c` |
| `guard_readonly` | les juges et les décideurs lisent, n'écrivent jamais ; avec `forge:qc-gate`, ils refusent toute commande qui nomme littéralement `merge_grant.py` ou le module `merge_grant` sauf lecture simple reconnue ([règle](docs/usine-autonome.md#le-clic-vérifié--la-clé-merge-grant-ticket-3)) |
| `guard_ticket_budget` | a design holds `feature-tickets: N`, N at most 12, never raised once accepted nor below the tickets published; every ticket names an admitted reason (`Motif :`) that no edit changes, and a feature never opens more tickets than its budget nor a second tracking ticket, by gh, a nested shell or a GitHub MCP tool; with the key `lever-peers`, a ticket with a `Lever:` line names each peer on a `Peers:` line and says what it `Searched:` ([details](docs/installation.md#the-ticket-budget-of-a-feature)) |
| `guard_pr_cap` | avec la clé `ticket-pr-cap`, une PR dont le corps cite `Closes #n` ou `Refs #n` est refusée quand le ticket a déjà ce nombre de PR, ouvertes ou fusionnées (créées à partir du jour de la clé `ticket-pr-cap-since`, quand elle est déclarée ; un ticket déjà commencé avant ce jour termine sa PR en vol puis admet une seule dernière PR, en dernier recours) : c'est le `BLOCKED` de la quatrième ; seule l'étiquette `pr-cap-raised`, posée par un compte de la clé `pr-cap-raiser`, relève le plafond à 6 ; la clé `ticket-pr-cap-exempt` (un `type(scope)` par ligne) sort du compte les PR d'entretien dont le titre commence par `type(scope):` ; sans la clé `ticket-pr-cap`, « sans objet » ([détail](docs/installation.md#the-prs-of-a-ticket)) |
| `guard_cases` | une PR de feature s'ouvre sur des cas de validation acceptés (`AGREED:`) ; un verdict ne bloque que sur ces cas gelés, une règle du socle ou une régression |
| `guard_coder_model` | un `forge:coder` (ou `coder`) lancé par `Agent`, `Task` ou un `Workflow` tourne sur `sonnet`, sur `opus` avec la ligne `ESCALATION: #<PR> round 3`, sur `haiku` avec la ligne `MODE: sync`, jamais sur un autre modèle ; un `effort` donné vaut `high` ; des options qu'il ne lit pas sont refusées |
| `guard_pause` | tant que `.claude/PAUSED` existe, aucun agent n'est lancé |
| `guard_agent_clock` | avec la clé `agent-clock` (`<alerte> \| <arrêt>` en minutes, lue sur `origin/main`), chaque sous-agent est alerté une fois, puis tous ses outils sont refusés, commit et push compris, sauf `SubagentHandback` et `SendMessage` ; la session principale n'a pas d'horloge ; sans la clé, « sans objet » ([détail](docs/installation.md#lhorloge-dun-sous-agent--la-clé-agent-clock)) |
| `guard_human_data` | avec la clé `human-collections` (une ligne `<adresse de l'artefact> \| <collection>`, lue sur `origin/main`), aucun agent n'écrit (`set`, `update`, `str_replace`, `delete`, `batch`) dans une collection, ni sous elle, que l'humain seul remplit, depuis sa page ; sans la clé, « sans objet » ([détail](docs/usine-autonome.md)) |
| `guard_completion` | une question de l'humain sur l'avancement d'une feature ou du projet reçoit le tableau de `scripts/completion.py` : fermés sur le budget, % des tickets publiés avec son dénominateur, ouverts, hors compte, reste, PR fusionnées sur le budget en PR (`feature-tickets` fois 3), date et source par ligne, sans total ; il laisse passer en cas d'erreur (transcript absent ou illisible) ([détail](docs/installation.md#le-tableau-de-complétion)) |
| `question_stop` | une session qui pose `ready-for-human` ou `needs-info` sur un ticket ou une PR puis finit son tour est retenue jusqu'au délai de la clé `question-default-delay`, puis l'arrêt est bloqué avec la consigne : le décideur (`forge:staff-engineer` ou `forge:product-owner`), puis `question_delay.py route --apply` ; un geste réservé reçoit un rappel et l'arrêt suivant passe ; il laisse passer une question déjà rappelée, un sous-agent, un agent du répartiteur (clé `ignored-session`), une session dont une tâche de fond tourne, le neuvième arrêt d'un passage (plafond absolu de 8 blocages du hook, sans remise à zéro par un appel d'outil) et toute erreur : il n'est pas un garde et échoue ouvert ([détail](docs/usine-autonome.md#la-question-dune-session-longue-ticket-5)) |
| `guard_output` | every output follows its template and its word caps: a subagent's final text, the body of a gh ticket, PR or comment, the session's reply to the human, a message to another session (the billet) ([details](docs/installation.md#output-structure)) |
| `guard_report_mail` | le mail de relevé de l'usine (`scripts/report_mail.py`) suit `templates/report-mail.md` : `report_mail.py --sent` n'enregistre l'envoi que pour un mail qui porte « What changed », « Awaiting you », « CI and runners » et un tableau ([détail](docs/installation.md#le-mail-de-relevé)) |
| `after_write` | formate chaque fichier écrit avec les formateurs que le projet déclare (clé `format-on-write`), le contrôle avec ses linters (clé `lint-on-write`, qui refuse une mauvaise écriture et relaie la fin de la sortie de l'outil, 20 lignes et 2000 octets au plus), puis refuse le tiret cadratin au-delà de ce que le projet admet ; tient aussi le frontmatter `type` des documents, leur index généré et leurs plafonds de mots ou de lignes (clés `doc-frontmatter`, `doc-index`, `doc-cap`, [détail](docs/installation.md#les-documents-que-lagent-écrit)) |
| `trim_output` | la longue sortie d'une commande de tests qui réussit est raccourcie, la sortie complète gardée dans un journal |
| `agent_cleanup` | le ménage après un agent fini, sans geste à la main : son worktree propre est retiré (sale, il est laissé et signalé), sa branche `worktree-agent-*` orpheline et contenue dans `main` ou une branche distante est supprimée, et, si le projet déclare les clés `agent-cache-dir` et `rescue-bundle-dir`, ses caches et les bundles de sauvetage contenus ; il n'est pas un garde : il échoue ouvert et ne bloque jamais ([détail](docs/installation.md#le-ménage-après-un-agent)) |
| `pin_notice` | avec la clé `pin-bump` (`auto`), la session apprend qu'un tag de forge plus récent que le `ref` épinglé existe et ouvre la PR de montée ; il se tait sans la clé, tant qu'une PR de montée est ouverte et à la moindre erreur, ne bloque jamais, et ne change pas qui fusionne (`protected-path` et `human-merge` arrêtent toujours la fusion) ; sans clé, il dit aussi quand la version installée diffère de l'épingle de `origin/main` (`BEHIND`) et donne la commande `pin_sync.py apply`, jamais lancée par lui ([détail](docs/installation.md#laisser-la-session-ouvrir-la-pr-de-montée--la-clé-pin-bump)) |
| `sessions_notice`, `handoff_*` | une seule session par dépôt, et la passation à une nouvelle session quand le contexte atteint 150 000 jetons, 200 relais par jour et par projet au plus |

## The infrastructure guard

`guard_infra` holds the commands that change the infrastructure: Docker deletions and prunes,
`docker compose down -v`, `systemctl` (or `service`) `restart`, `stop`, `disable`, `mask` and
`kill`, `lxc config set`, `delete`, `stop`, `restart`, `restore` and `pause`, `networkctl` (but
`status`, `list`, `lldp`), a runner's `svc.sh stop` and `uninstall`. On a host of the project's
`infra-hosts` key, reached by `ssh`, `scp`, `sftp`, `rsync`, `lxc exec`, `lxc shell` or `lxc file`,
or by Docker's endpoint (`-H`, `--context`, `DOCKER_HOST`), everything off a short read list is held
(`docker ps`, `df`, `systemctl status`, `journalctl`...), but the project's own check commands of
its `infra-verify` key. Every command is parsed, so quotes hide no program; wrappers (`sudo`, `env`,
`timeout`, `sshpass`...), the command after a `--` (another tool's rewrite) and `sh -c`, `$(...)`, `;`,
`&&`, `|` are looked through; what the guard
cannot read is held. A subagent is refused; the main session asks
the human, who answers the prompt or types the command himself with `! <command>`. A PR of forge
that changes the guard, its tests, `guard_git.py` or `hooks.json` is merged by the owner only, in GitHub's web interface. What
passes, what is out of reach and what was tried:
[`docs/installation.md`](docs/installation.md#the-infrastructure-guard).

## Prérequis

L'[essai explicite Codex ou Kimi](docs/essai-explicite.md) prépare un seul ticket désigné et
consigne son état terminal. Il refuse encore tout agent réel faute de preuves de protection ;
le tick et `agent-autonomy` ne le lancent pas.
Le même guide décrit la politique Codex et les sondes sans modèle que le coordinateur
exécute sur l'hôte, hors sandbox : 26 résultats conformes sont rapportés pour les commandes,
les autres preuves restent requises.

Les [hooks Codex et leurs sondes hôte](docs/essai-explicite.md#hooks-codex-et-sondes-hôte-474)
utilisent un fournisseur local déterministe sans modèle. Le lanceur conserve
`PREUVE_ABSENTE` avant les preuves réelles.

- Claude Code.
- [uv](https://docs.astral.sh/uv/) : chaque hook se lance par `uv run`. Sans lui, les gardes ne
  s'appliquent pas, sauf ceux des agents, qui refusent alors chaque appel qu'ils filtrent.
- [gh](https://cli.github.com/), authentifié : la revue et la chaîne des features passent par lui.

## Installer dans un projet

1. Épingler forge dans le `.claude/settings.json` du projet, par une PR :

   ```json
   {
     "enabledPlugins": { "forge@ikoro-labs": true },
     "extraKnownMarketplaces": {
       "ikoro-labs": {
         "source": { "source": "github", "repo": "ikoro-labs/forge", "ref": "forge--v1.28.0" }
       }
     }
   }
   ```

2. Ouvrir une session dans le projet et approuver le dossier.
3. Installer, une fois par poste, depuis la racine du projet :

   ```sh
   claude plugin marketplace add ikoro-labs/forge@forge--v1.28.0 --scope project
   claude plugin install forge@ikoro-labs --scope project
   ```

4. Copier `plugins/forge/templates/usine.md` vers `docs/agents/usine.md` et le remplir (voir
   [Configurer](#configurer)).

Pour **monter de version** : une PR du projet change le `ref`, puis chaque poste lance, depuis la
racine du projet, entre deux tickets et jamais entre un coder et le verdict de la revue (le script
`plugins/forge/scripts/pin_sync.py` compare l'installé à l'épingle, `check --all`, et lance ces deux
commandes, `apply <projet>`) :

```sh
claude plugin marketplace add ikoro-labs/forge@<nouveau tag> --scope project
claude plugin update forge@ikoro-labs --scope project
```

Le pourquoi de chaque étape, la vérification et les pièges (une seule source de marketplace par
poste) : [`docs/installation.md`](docs/installation.md).

## Configurer

Un projet décrit son usine dans `docs/agents/usine.md` : la matrice de décision, les commandes de la CI,
les checks obligatoires, la grille de revue. Les clés qui bornent l'agent (qui accepte, les chemins
protégés, les bornes et les plafonds) peuvent vivre dans un second fichier protégé,
`docs/agents/usine-gardes.md`, que le plugin lit tel que `origin/main` le tient : un changement de
`usine.md` n'attend alors plus l'humain. Le gabarit,
[`plugins/forge/templates/usine.md`](plugins/forge/templates/usine.md), documente chaque clé.

Une clé absente ne prend jamais de valeur par défaut : l'étape qui la lit se dit « sans objet »,
jamais `PASS`. Une revue vaut donc ce que la configuration déclare.

Pour les essais Codex et Kimi, la clé libre `adapter-model` remplace un couple outil/niveau
de la table G3. La résolution exige une offre vérifiée pour le compte installé, sans repli ;
les en-têtes Claude restent inchangés. Le contrat et les preuves encore manquantes sont dans
[`docs/modeles-et-jetons.md`](docs/modeles-et-jetons.md#modèles-des-essais-codex-et-kimi).

Quatre clés activent, une par une, les preuves d'écran d'un projet qui a une interface : captures sans
écran, navigateur piloté (jamais en CI), commande de l'ordinateur (sur un poste dédié), vidéo ou GIF
d'un parcours. Deux clés de plus rejouent le parcours voulu en CI : `journey-replay` (le contexte de CI,
nommé parmi les contextes requis, et la commande qui joue le parcours) et `journey-paths` (les chemins
du front et des API qu'il consomme, dont toute PR doit joindre les captures). The review loop opens no
ticket: it comments its gaps on the existing tickets of the feature. Le détail est dans
[`docs/installation.md`](docs/installation.md).

Pour adapter forge sans toucher au plugin, le projet ajoute ses propres skills, agents et hooks
dans son `.claude/` : ils coexistent avec ceux de forge, dont les noms sont préfixés (`forge:`).
Le cache du plugin ne s'édite jamais.

## Limites connues

Une seule source de marketplace par poste, la dépendance à GitHub, les noms préfixés, les champs
du front matter qu'un agent de plugin ignore : le détail est dans
[`docs/installation.md`](docs/installation.md#limites-connues).

## Aller plus loin

| Page | Contenu |
| --- | --- |
| [`docs/installation.md`](docs/installation.md) | l'installation pas à pas, les montées de version, les gestes humains, les limites connues |
| [`docs/sessions.md`](docs/sessions.md) | une session par dépôt, la passation drainée, les variables et les codes du relais |
| [`docs/usine-autonome.md`](docs/usine-autonome.md) | la feature F-0003 telle qu'elle entre ticket par ticket : les clés nouvelles de `usine.md` (`ignored-session`, `human-collections`), les gestes de l'humain, le garde des collections de l'humain |
| [`docs/modeles-et-jetons.md`](docs/modeles-et-jetons.md) | le modèle et l'effort de chaque rôle, un autre fournisseur, l'audit des jetons, les budgets de jetons par ticket et par PR, les sorties raccourcies |
| [`docs/indicateurs-de-service.md`](docs/indicateurs-de-service.md) | les indicateurs de service de l'usine (SLI), calculés sans modèle (revue de bout en bout comprise : écarts, délai, couverture de la matrice, retours), et leurs objectifs (SLO) avec leur budget d'erreur et les actions quand il est épuisé |
| [`docs/jeu-de-reference.md`](docs/jeu-de-reference.md) | le jeu de référence du juge `forge:qc-conf` (`plugins/forge/evals/`) : les onze revues rejouées, les neuf cas piégés, les trois mesures `judge-recall`, `false-accept` et `false-reject`, le lancement à la main sous un plafond de coût |
| [`docs/gravite-et-sla.md`](docs/gravite-et-sla.md) | les classes de gravité (`sev1` à `sev3`), les engagements de délai de la clé `sla`, l'étiquette de vitesse de la clé `speed-label` et la file de `forge:feature-build` |
| [`docs/incidents.md`](docs/incidents.md) | la revue sans blâme d'un incident (clé `incident-dir`), la classe de son correctif (`mécanique` ou `jugement`), son refus sans correctif et le décompte par classe |
| [`docs/correspondance-memoire.md`](docs/correspondance-memoire.md) | les 21 entrées de la mémoire du poste, chacune rangée en ligne du plugin et son test, en documentation du projet ou sans règle |
| [`docs/regles-de-code.md`](docs/regles-de-code.md) | les règles de code que l'usine tient, clé par clé : `stack` (une dépendance que personne n'a décidée est refusée, et le refus dit la ligne à écrire ; le geste de l'humain qui accepte une dépendance), `lockfile`, `never-weaken` (`raised-entry`), `lint-on-write` et `format-on-write` (la fin de la sortie de l'outil relayée), `architecture-check`, `recurring-finding` avec `slo-issue`, et la base de règles du gabarit (ruff : complexité 10, paramètres 5, imbrication 5, sans plafond de lignes) |
| [`docs/usine-autonome.md`](docs/usine-autonome.md) | la feature F-0003, ticket par ticket : l'identité GitHub des agents (clés `agent-token-command` et `agent-login`, le refus de `guard_git` sans jeton `ghs_`) |
| [`docs/contribuer.md`](docs/contribuer.md) | modifier le plugin, publier une version, l'organisation du dépôt |
| [`CHANGELOG.md`](CHANGELOG.md) | ce qui est entré dans chaque version, et ce qui en est resté dehors |

Chaque page dit ce qui a été éprouvé sur un vrai poste, et ce qui n'a tourné que dans les tests.

## Licence

MIT ([`LICENSE`](LICENSE)). Trois skills adaptent mattpocock/skills sous licence MIT :
[`plugins/forge/THIRD_PARTY_NOTICES.md`](plugins/forge/THIRD_PARTY_NOTICES.md).
