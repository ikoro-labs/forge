---
type: state
description: "L’état de F-0003 détaille les tickets réalisés, les clés et comportements ajoutés, les preuves disponibles, ainsi que les limites et gestes humains restant."
tags: [autonomie, livraisons, configuration, gestes-humains]
---

# L'usine autonome (F-0003)

Cette page suit la feature F-0003 (`docs/features/0003-usine-autonome/`) : ce que chaque ticket livre, les
clés de `usine.md` qu'il ajoute, ce que l'humain doit faire. Elle se complète à chaque ticket ; elle ne
décrit que ce qui est entré.

## Les clés

Une clé absente rend son étape « sans objet (clé `<nom>` absente) » : aucune n'a de valeur par défaut. Le
gabarit `plugins/forge/templates/usine.md` donne la forme de chacune.

| Clé | Fichier | Rôle |
| --- | --- | --- |
| `agent-token-command` | `docs/agents/usine-gardes.md` | une commande qui imprime un jeton d'installation de l'application GitHub des agents |
| `agent-login` | `docs/agents/usine-gardes.md` | le login que portent les gestes de l'application |
| `ignored-session` | `docs/agents/usine.md` | les noms de session (exact, ou préfixe fini par `*`) des agents d'un répartiteur, que `handoff_header.py sessions` ne compte pas comme sessions au travail |
| `human-collections` | `docs/agents/usine-gardes.md` | les collections de pages (`<adresse de l'artefact> \| <collection>`) que le garde `guard_human_data` ferme aux écritures d'un agent |
| `merge-grant` | `docs/agents/usine-gardes.md` | `<contexte> \| <commande>` : la commande qui dit si l'humain a cliqué pour une PR et une tête, dont `merge_grant.py` fait un statut de commit que `guard_git` accepte |
| `ticket-size-max` | `docs/agents/usine.md` | le seuil de taille d'un ticket, en lignes lisibles, que `forge:feature-design` compare à l'estimation au découpage |
| `part-duration-max` | `docs/agents/usine.md` | la durée estimée, en minutes, au-delà de laquelle `forge:feature-build` coupe la part d'un ticket avant de lancer son coder |
| `zones` | `docs/agents/usine.md` | les zones du projet, une par ligne, dont `forge:feature-design` et `forge:feature-build` tirent les étiquettes `zone:<zone>` d'un ticket et d'une PR |
| `zone-command` | `docs/agents/usine.md` | la commande, avec `{path}`, qui range un fichier changé d'une PR dans une zone, que `forge:feature-build` lance par `zone_labels.py pr` |
| `dispatch-tick` | `docs/agents/usine.md` | le délai entre deux passes du répartiteur (`<n> min`, `h` ou `j`), que la minuterie du poste lit ; `dispatch.py tick` lit qu'il est là |
| `dispatch-command` | `docs/agents/usine-gardes.md` | la commande qui lance un agent, avec `{feature}`, `{ticket}` et `{name}` ; `dispatch.py tick` la lance pour chaque ticket qu'il revendique ou relance |
| `dispatch-relaunch-cap` | `docs/agents/usine-gardes.md` | le nombre de relances d'un même ticket, un entier (0 compris), que `dispatch.py tick` compte par les commentaires de relance du ticket |
| `agent-slots` | `docs/agents/usine-gardes.md` | le nombre de places, un entier au-dessus de 0, que `dispatch.py tick` retranche des verrous tenus |
| `project-idle-max` | `docs/agents/usine.md` | la durée sans activité (`<n> min`, `h` ou `j`) au bout de laquelle `dispatch.py tick` signale un ticket revendiqué qu'il ne reprend pas |
| `weekly-usage-alert` | `docs/agents/usine.md` | le seuil d'usage hebdomadaire, en pourcentage, auquel `usage_alert.py` alerte sur l'issue de suivi |

## L'identité GitHub des agents

Sans elle, les agents agissent sur GitHub avec le jeton de l'humain : rien ne distingue un geste d'agent
d'un geste de l'humain, et une ligne écrite sous son compte ne prouve pas qu'il l'a voulue. Avec elle, les
agents ont leur propre compte, une application GitHub, et `guard_git` refuse tout geste d'écriture qui ne
passe pas par elle.

### Les deux clés

Écrites par l'humain du projet dans `docs/agents/usine-gardes.md`, lues telles que `origin/main` le tient
(ce sont deux clés protégées de `usine.SENSITIVE_KEYS`) :

- `agent-token-command` : une commande qui imprime un jeton d'installation de l'application sur une ligne
  et sort en 0. Forge ne signe rien : signer un jeton d'application demande RS256, hors de la bibliothèque
  standard, donc la commande est celle du projet.
- `agent-login` : le login que portent les gestes de l'application.

### Ce que `guard_git` refuse

Avec les deux clés, un geste qui écrit sur GitHub est refusé tant que `GH_TOKEN` (sinon `GITHUB_TOKEN`) de
la session ne commence pas par `ghs_`, le préfixe d'un jeton d'installation. `GH_TOKEN` passe avant
`GITHUB_TOKEN` parce que `gh` le lit le premier : un `GH_TOKEN` de l'humain à côté d'un `GITHUB_TOKEN`
d'application est le jeton que `gh` enverrait, donc refusé.

Un geste d'écriture est :

- `git push`, hors `--dry-run` et `-n` ;
- un verbe de `gh pr`, `gh issue` ou `gh project` qui n'est pas une lecture, et les verbes qui écrivent de
  `gh release`, `gh label`, `gh run`, `gh workflow`, `gh repo`, `gh gist` et `gh cache` ;
- un verbe d'un autre groupe de `gh` que ces listes ne nomment pas, sauf une lecture (`gh secret list`,
  `gh variable get`, `gh ssh-key list`, `gh codespace view`, `gh discussion view`...) : `gh secret set`,
  `gh ssh-key add` ou `gh codespace create` écrivent sous le jeton de l'humain comme un `gh pr create`. Un groupe
  que le garde ne connaît pas (la commande d'une extension, un groupe que `gh` ajoute) est fermé de la même
  façon. Ne sont jamais des écritures sur GitHub, chacun pour sa raison écrite dans `GH_NEVER_WRITE` : `help`,
  `version`, `completion`, `config`, `alias`, `auth`, `browse`, `extension`, `preview`, `search`, `status`,
  `licenses`, `attestation`, `org` et `ruleset` ;
- un appel `gh api` d'une autre méthode que GET ou HEAD ;
- un appel GraphQL dont la requête porte `mutation`, ou que le garde ne peut pas lire (une variable, un tube) ;
- n'importe quelle écriture par un outil MCP d'un serveur GitHub, avec ou sans jeton : ce serveur tient son
  propre jeton, qu'aucune variable d'environnement ne remplace, donc les agents écrivent par `gh`. Une
  lecture (`get_`, `list_`, `search_`, un nom qui finit par `_read`) passe.

Le refus nomme le geste, dit que l'écriture se fait sous l'identité des agents, cite `agent-login` et la clé
de la commande, et ne propose jamais le jeton de l'humain à la place. Il entre au journal des refus sous la
règle `agent-identity`.

Une ligne répétée ou une valeur vide dans l'une des deux clés ferme toute écriture, et le refus cite la
ligne : le garde échoue fermé, comme les autres clés protégées.

### Le jeton, tiré de la commande

`agent_identity.fresh_token` lance la commande de `agent-token-command` et rend la ligne qu'elle imprime. Une
commande qui échoue, qui n'imprime rien, qui imprime deux lignes ou un jeton d'un autre préfixe que `ghs_`,
qui dépasse son délai (30 secondes) ou qui ne peut pas démarrer lève une erreur qui nomme la clé, jamais la
commande, sa sortie ni un jeton. Rien ne prend alors le jeton de l'humain à la place : le répartiteur d'un
ticket suivant ne lance aucun agent sur cette erreur. Aucun jeton n'est écrit dans un fichier ni dans un
journal.

### L'environnement d'un agent

`agent_identity.agent_env(config, base, env_path=..., project=...)` est ce que le répartiteur du ticket 8
appelle avant de lancer un agent (`dispatch.py tick`, avant chaque revendication). Elle rend l'environnement de l'agent,
sans changer `base` :

- `GH_TOKEN` est le jeton que la commande vient d'imprimer ; `GITHUB_TOKEN`, `GH_ENTERPRISE_TOKEN`,
  `GITHUB_ENTERPRISE_TOKEN` et `GITHUB_PERSONAL_ACCESS_TOKEN` de `base` sont retirés : l'agent n'a aucun autre
  jeton GitHub que celui de l'application ;
- `GIT_AUTHOR_*` et `GIT_COMMITTER_*` portent l'identité de l'application : le nom est le login, l'adresse est
  `<id>+<login>@users.noreply.github.com`. L'identifiant numérique se lit par `gh api users/<login>` sous le
  nouveau jeton (`lookup_user_id`). L'identité passe par l'environnement et jamais par `git config`, que tous
  les arbres de travail partagent ;
- `CLAUDE_ENV_FILE` nomme le fichier écrit à `env_path` (mode 0600), qui renouvelle le jeton (ci-dessous).

Une clé illisible, une commande qui échoue ou un identifiant illisible lève `IdentityError` et n'écrit aucun
fichier : aucun agent n'est lancé, et le jeton de l'humain ne le remplace pas.

### Le jeton au-delà de 60 minutes

Un jeton d'installation expire après une heure. Ni `gh` ni une aide de crédit ne gardent un jeton : le fichier
de `CLAUDE_ENV_FILE`, que `agent_identity.env_file` écrit, est lancé avant chaque commande `Bash` ; il demande
un jeton à la commande de `agent-token-command` (dans le dossier du projet, bornée à 30 secondes là où
`timeout(1)` existe) et l'exporte en `GH_TOKEN` seulement si elle sort en 0 et imprime une ligne qui commence
par `ghs_`. Sinon `GH_TOKEN` reste celui du lancement : le geste échoue sur un jeton expiré, jamais sous le
jeton de l'humain. Le fichier ne tient que la commande, aucun jeton. Le coût : un lancement de la commande à
chaque commande `Bash`, sans cache, puisque forge n'écrit aucun jeton.

Le fichier est écrit pour un shell POSIX. Il n'a été joué que par `sh` et `bash` avec une vraie commande. Pas
encore par Claude Code. Dans le binaire de la version 2.1.332 (lu, pas lancé), le chargeur de l'environnement de
session lit le fichier que `CLAUDE_ENV_FILE` nomme dans l'environnement de son propre processus. Qu'une passe
`claude -p` lancée avec cette variable exécute le fichier avant chaque commande `Bash`, et que la commande `gh`
y voie le nouveau `GH_TOKEN` après plus d'une heure, reste à éprouver sur une vraie passe. Si cela ne tient pas, le
repli est de relancer l'agent toutes les 55 minutes.

### La ligne `agent-identity`

`factory_slo.py report` rend, sur 30 jours, une section « Identité des agents » (`identite` dans le JSON) :
le nombre de PR créées dans la fenêtre qui portent la section `Rapport d'agent` et dont l'auteur n'est pas
`agent-login`, sur le nombre de PR qui la portent ; cible 0. Le gabarit de PR du dépôt porte la section : une PR
d'agent se reconnaît à elle. `app/<slug>` (que `gh` écrit) et `<slug>[bot]` sont un seul compte, et une PR sans
auteur lisible (un compte supprimé) n'est pas celle de l'application. Sans la clé, la ligne dit « sans objet (clé
`agent-login` absente) » et ne liste aucune PR ; sans PR avec la section dans la fenêtre, elle dit « sans objet »
et pourquoi. La ligne n'ajoute aucun objectif à la clé `slo`.

### Sans les clés

Avec l'une des deux clés absente, rien ne change : `guard_git` ne refuse aucun geste au titre de l'identité,
et l'étape est « sans objet (clé `agent-login` absente) », sans valeur par défaut. Ce dépôt ne les déclare
pas encore.

### Ce qui n'est pas couvert

- Le garde ne lit que le préfixe : il ne prouve pas de quelle application vient le jeton, ni qu'aucun autre
  chemin n'emploie le jeton de l'humain. Un `export GH_TOKEN=...` ou une affectation en tête de commande
  change l'environnement de la commande, pas celui du hook, qui hérite de celui du processus `claude`.
- Que GitHub nomme `agent-login` auteur d'une PR, d'un commentaire ou d'une fusion faits avec un jeton
  d'installation (A10) est sa règle, pas celle de forge : les tests montrent que seul ce jeton atteint `gh`.
  La ligne `agent-identity` le mesure après coup. Que GitHub accepte un `git push` sous l'adresse `noreply` de
  l'application (A14) n'est pas joué non plus : le test pousse vers un dépôt nu local.
- Rien n'appelle encore `agent_env` : le répartiteur du ticket 8 le fera.
- Installer l'application, écrire les deux clés et fusionner leur PR est un geste de l'humain.

### Ce qui a été éprouvé

Par les tests de `tests/test_guard_git_identity.py` (la détection d'un geste), de `tests/test_agent_identity.py`
(le jeton et les messages), de `tests/test_agent_identity_token.py` (la commande, lancée pour de vrai) et de
`tests/test_guard_git_identity_keys.py` (le hook joué comme un processus, dépôts jetables, `HOME` jeté), puis,
pour l'environnement d'un agent, par `tests/test_agent_identity_env.py` (A9, A10, un faux `gh` en tête du `PATH`),
`tests/test_agent_identity_git.py` (A14, le vrai `git`), `tests/test_agent_identity_env_file.py` (A13, un vrai
shell POSIX) et `tests/test_factory_slo_identity.py` (A15, A16), sous
Linux seulement. Pas encore avec une vraie application GitHub ni dans une
vraie session de Claude Code : les noms des outils MCP des serveurs GitHub sont supposés d'après ceux qu'on
voit dans les tests de fusion, et le comportement d'un vrai serveur n'a pas été joué.

## Les passes ignorées (ticket 4, partie a)

`ignored-session` ne cache une session que si deux faits tiennent : son `name` du registre correspond à une
ligne de la clé, et son pid tient un verrou vivant du répartiteur
(`~/.claude/hooks/state/dispatch/locks/<projet>/<ticket>.json`). Le relais ne la compte plus en code 6, et
`sessions_notice.py` ne la signale plus. Voir [`docs/sessions.md`](sessions.md) pour la détection.

Ce que la partie a ne fait pas : écrire le verrou. Le répartiteur le pose avec le ticket 8 ; tant que
personne ne l'écrit, aucune session n'est ignorée, ce qui est le côté prudent. Le nouvel essai d'un relais
refusé (`CLAUDE_HANDOFF_RETRY_MINUTES`) est la partie b du même ticket, décrite plus bas.

Le nom d'une session ne prouve rien, une session de l'humain peut porter n'importe quel nom : c'est le
verrou, qu'une session de l'humain ne tient jamais, qui la distingue. La spec disait « une session
`interactive` n'est jamais ignorée », mais une passe `claude -p` s'inscrit `interactive` (relevé du
2026-11-28, Claude Code 2.1.332) : le design (décision Q1, veto de l'humain) a remplacé ce test par le verrou.

## Le nouvel essai d'un relais refusé (ticket 4, partie b)

Un relais refusé en code 6 (une autre session vit sur le dépôt) ne réessayait jamais : la passation restait
sans successeur tant que personne ne relançait. Avec la variable `CLAUDE_HANDOFF_RETRY_MINUTES`, il réessaie
tout seul. C'est une variable de passation, pas une clé de `usine.md` : elle se pose dans l'environnement de
la session, et le gabarit de `usine.md` n'a rien à dire d'elle. Sa ligne est dans le tableau de
[`docs/sessions.md`](sessions.md#les-variables), qui décrit aussi le déroulé en entier.

Ce qu'il faut retenir :

- la variable vaut un entier de 1 à 1440 (minutes). Absente ou vide, rien ne change ; une autre valeur est
  signalée telle quelle et ignorée ;
- un refus en code 6 lance une copie détachée du relais et rend 6 aussitôt. La copie attend 30 s, puis le
  double, jusqu'à 300 s, avec une gigue de plus ou moins 20 %, et rejoue le relais en relisant la passation ;
- chaque attente reste sous 300 s : le successeur démarre au plus 300 s après la fin de l'autre session, et le
  compteur du jour ne monte qu'une fois ;
- quand les attentes ont atteint la borne, la copie s'arrête en code 6 et dit le nombre d'essais et le temps
  attendu ;
- une seule copie attend par projet ; un refus en code 2, 3, 4 ou 5 ne réessaie jamais ;
- la trace est `~/.claude/hooks/state/relay-retry-<projet>-<jour>.jsonl`, une ligne par essai (`date`,
  `project`, `attempt`, `wait_s`, `code`).

Un point où le code s'écarte de la lettre de la spec : le contrôle C05 multiplie l'attente plafonnée à 300 s
par un tirage de 0,8 à 1,2, ce qui peut donner 360 s, alors que le critère A29 veut au plus 300 s. Le code
plafonne de nouveau après la gigue, et c'est le critère qui l'emporte. La borne est comptée en secondes
attendues, pas en temps écoulé : la durée des essais eux-mêmes n'y entre pas.

Le geste de l'humain : poser la variable dans l'environnement des sessions qui doivent réessayer (le bloc `env`
de `~/.claude/settings.json`, par exemple). Rien d'autre.

## Les collections de l'humain : la clé `human-collections`

**Le problème.** Un agent peut écrire dans la base d'une page publiée. Un clic de l'humain dans sa page ne
prouve donc rien tant que rien n'empêche l'agent d'écrire la même ligne : un projet consommateur a refusé
le clic comme autorisation pour cette raison (ticket #340). Le hook `guard_human_data` ferme ces écritures.

**Le geste de l'humain.** Il écrit, dans `docs/agents/usine-gardes.md` (un chemin protégé : la PR qui
change ce fichier se fusionne par lui), une ligne par collection :

```
- `human-collections` : `<adresse de l'artefact> | <collection>`
```

- La page est l'adresse de l'artefact telle que l'outil `ArtifactData` la nomme dans son champ `url`
  (`claude.ai/artifact/<id>`, ou `claude.ai/code/artifact/<uuid>`) : l'outil n'a pas de titre de page. Deux
  adresses valent la même page quand elles portent le même identifiant, sans égard au schéma, à la casse,
  à la barre finale ni à la requête ; les deux formes de l'adresse, `artifact/` et `code/artifact/`, valent
  la même page quand l'identifiant est le même (le côté prudent : on ne sait pas si un même identifiant peut
  désigner deux artefacts selon la forme).
- La collection est un chemin à barres, dont les segments alternent collection et document
  (`boards/b1/columns`). Une collection listée ferme aussi tout ce qui est dessous (`decisions/d1/notes` pour
  `decisions`), segment entier par segment entier : `decisions2` n'est pas sous `decisions`.
- Une ligne sans ` | `, dont une partie est vide, dont la page n'est pas une adresse d'artefact (un titre
  comme `Tableau`) ou dont la collection n'a aucun segment est illisible.
- La clé se lit comme `origin/main` tient le fichier, jamais dans l'arbre de travail : une PR qui retire une
  ligne n'ouvre rien avant sa fusion. Tant que `usine-gardes.md` est absent de `origin/main`, la clé se lit
  dans `usine.md`, comme `origin/main` le tient.

**Ce que le garde refuse.** À tout agent, session principale ou sous-agent, sur l'outil `ArtifactData` :

- une écriture simple (`set`, `update`, `str_replace`, `delete`) sur l'artefact et la collection listés, ou
  sous elle ;
- un appel `batch` dont une seule entrée de `writes` (chacune porte son `op`, sa `collection` et son
  `doc_id`) vise une collection listée : l'appel entier est refusé, aucune entrée ne passe. Une entrée que le
  garde ne sait pas lire compte comme visant la collection ;
- toute écriture, quel que soit l'artefact, quand une ligne de la clé est illisible : le refus cite la ligne.

Le message commence par `Blocked by the forge plugin (guard_human_data): <page> | <collection>` et dit que
la collection ne s'écrit que depuis la page de l'humain. Il ne contient jamais ce qui était écrit.

**Ce qui passe.** Une lecture (`get`, `list`, `query`, `profiles`), l'écriture d'une autre collection du
même artefact, celle d'une collection au nom qui commence pareil, et celle d'une collection du même nom sur
un autre artefact.

**Sans la clé.** L'étape est « sans objet (clé `human-collections` absente) » : aucune écriture n'est refusée. Il n'y a pas
de valeur par défaut.

**Le garde échoue fermé.** Son entrée de `hooks.json` porte `|| exit 2`, `"onFailure": "block"` et un
`timeout` de 60 secondes : une erreur, un script absent ou un dépassement refuse l'écriture. Avec la clé, un
appel que le garde ne sait pas lire (événement illisible, action absente) est refusé, de même qu'une écriture
quand git ne peut pas dire ce que `origin/main` tient de la clé alors que le projet a un fichier de clés.
Un projet sans fichier de clés, ou hors d'un dépôt git, n'a pas la clé : rien n'est refusé.

**La trace.** Chaque refus ajoute une ligne à `~/.claude/hooks/state/refusals/<AAAA-MM-JJ>.jsonl`, avec les
champs des autres gardes : `guard` à `guard_human_data`, `rule` à `human-collection` (ou `unreadable-key-line`,
`unreadable-event`, `unreadable-key`), l'agent, le dépôt, la branche et le verbe `ArtifactData write`. Jamais le
contenu de l'écriture. Le journal vit sur le poste : deux postes, deux journaux.

**Ce qui n'est pas couvert.** Un agent qui écrit la base d'une page par un autre canal que l'outil
`ArtifactData` (un appel réseau lancé depuis `Bash`, par exemple) échappe au garde. Un tel canal, une fois
prouvé, se traite comme un risque de sécurité.

**Ce qui n'a pas été éprouvé.** Les champs (`url`, `collection`, `doc_id`, `writes[].op`,
`writes[].collection`) et les actions sont ceux que le schéma de l'outil donne, rapportés à l'agent qui a
écrit le garde ; les tests rejouent le hook comme un processus sur des événements écrits à la main à cette
forme. Le hook n'a pas été joué dans une vraie session de Claude Code : le nom exact de l'outil dans
l'événement (`ArtifactData`, filtre de `hooks.json`) et la forme réelle de `tool_input` restent à vérifier
dans la première vraie session qui déclare la clé. Un chemin de collection avec des segments `.` ou `..`,
ou un `doc_id` qui porte des barres, n'est pas traité à part : on ne sait pas si l'outil les résout.

## La question d'une session longue (ticket 5)

Une session qui pose `ready-for-human` ou `needs-info` sur un ticket ou une PR puis finit son tour s'arrête
et attend : rien ne la réveille, car `question_delay.py` n'est lu que par `forge:feature-build`. Le hook
`Stop` `plugins/forge/hooks/question_stop.py` lui fait suivre sa question. Il ne lit que la clé
`question-default-delay`, déjà documentée ; aucune clé nouvelle.

Ce qu'il fait, dans l'ordre :

1. Il relève dans le transcript les étiquettes que la session a posées depuis le dernier message de
   l'humain (une commande `Bash` : `gh issue edit` ou `gh pr edit` avec `--add-label`, `gh api .../issues/<n>/labels`
   avec un champ `labels[]=`), seule ou derrière un saut de ligne, un `&&` ou une affectation de variable, pour un
   ou plusieurs numéros. Une étiquette posée par un autre outil, un outil MCP par exemple, n'est pas vue ; une
   commande qui vise un autre dépôt (`-R`, `--repo`, `GH_REPO=`) non plus, car son numéro est un autre objet du
   dépôt du projet. Un chemin `gh api` ou une URL qui nomme un dépôt se lit comme celui du projet.
2. Il relit chaque question par les fonctions de `question_delay.py` (`questions`, `Question.due_at`), jamais par
   une copie de leur logique : ouverte, toujours étiquetée, datée.
3. Il garde la session ouverte et relit la question toutes les 30 secondes, jusqu'à l'échéance. Une échéance
   plus lointaine que le `timeout` de son entrée (780 secondes) moins une minute laisse passer l'arrêt : le
   tick du répartiteur la reprend (ticket 8, partie c). Aucun appel à `gh` ne part après cette limite : une
   lecture est plusieurs appels, et un `gh` lent ne peut plus porter l'attente au-delà du `timeout`.
4. À l'échéance, il bloque l'arrêt (`decision: block`) : le décideur (`forge:staff-engineer` pour une question
   technique, `forge:product-owner` pour une question produit), puis `question_delay.py route ... --apply`.
   Une décision réversible est postée par défaut et retire l'étiquette ; un geste réservé reçoit un rappel, et
   l'arrêt suivant passe.

Ce qu'il laisse passer, toujours : une question qui porte déjà un `Rappel (question-default-delay)` (A36, c'est
ce qui rend l'arrêt qui suit un rappel libre, A35), un événement d'un sous-agent (`agent_id`), un agent du
répartiteur (son `name` du registre correspond à `ignored-session` et son pid tient un verrou vivant, comme
`handoff_header.other_sessions` : c'est le tick qui le sert, A38), une session dont une tâche de fond tourne
(`background_tasks` de l'événement `Stop`, non vide : elle est en pause, pas finie), le neuvième arrêt d'un
passage (A37) avec un message sur sa sortie qui dit que le plafond de 8 est atteint, et tout échec : clé
absente, délai ou transcript illisible, `gh` en échec, forme de `background_tasks` inconnue, erreur du hook
(A39).

Le plafond est absolu pour un passage : le hook compte ses propres blocages dans le transcript depuis le dernier
message de l'humain, et un appel d'outil entre deux ne remet rien à zéro (RSQ-10). Les blocages d'un autre hook
de `Stop` (`guard_output`, `guard_completion`, `guard_files`) ne sont pas les siens : le transcript les écrit
tous pareil (`Stop hook feedback:`, le numéro du hook, sa raison), et la raison dit à qui ils sont. Le plafond de
Claude Code (8 de suite, remis à zéro à chaque appel d'outil) reste une seconde borne, plus lâche.
`stop_hook_active` n'est pas lu : il est vrai dès la première reprise, il ne dit pas si c'est la huitième.

`hooks.json` n'a aucun `|| exit 2` pour cette entrée : un hook `Stop` qui sort en 2 retient la session, et
`"onFailure"` est sans effet sur `Stop`. La commande finit par `; exit 0`. `hooks.json` est un chemin protégé :
la PR de ce ticket est fusionnée par l'humain.

Éprouvé : par les tests, hook lancé en processus avec un faux `gh` et une horloge que le test avance ; le
transcript est un fichier que le test écrit, d'après le format relevé dans un transcript réel de la version
2.1.330 (entrée `user` marquée `isMeta` dont le texte commence par `Stop hook feedback:`). Pas éprouvé sur une
vraie session : une attente de plusieurs minutes dans un hook `Stop`, la prise en compte de `timeout` à 780
secondes et le blocage qui relance la session n'ont pas été vus de bout en bout. La forme de `background_tasks`
est celle de la documentation des hooks (code.claude.com/docs/en/hooks, entrée du `Stop`), pas relevée sur une
vraie session ; le champ `status` n'est pas lu, ses valeurs n'y sont pas listées, et toute entrée compte comme une
tâche en cours. La reconnaissance de ses propres blocages tient à la raison du hook dans le transcript, relevée sur
des blocages réels d'autres hooks ; un transcript où plusieurs hooks bloquent d'un coup dans une seule entrée n'a
pas été vu. La question de la décision Q6
du design reste donc à éprouver sur un vrai poste, avant que le tick (ticket 8) n'en dépende. Linux seulement.

## L'agent épinglé : `forge:feature-build F-NNNN --ticket <n>` (ticket 7)

Un agent court mène un seul ticket, au lieu de la feature entière : le répartiteur (ticket 8) le lance sans
interface une fois le ticket revendiqué. Ce ticket livre l'entrée, pas le répartiteur : tant que personne ne
pose le verrou (ticket 8, partie b), l'agent épinglé s'arrête toujours à son premier contrôle, ce qui est le
côté prudent. Aucune clé nouvelle.

**Sans `--ticket`, rien ne change.** Le skill `feature-build` ne nomme l'option qu'à trois endroits avant sa
section dédiée (l'en-tête, le paragraphe des arguments, un renvoi à l'étape 0.5), et un test les compte.

**Le contrôle, à la place de l'étape 0.5.** L'étape 0.5 (une seule session par projet) vaut pour une session
qui mène un dépôt ; un agent épinglé est l'une des sessions du répartiteur, pas la session du projet. Il lit le
ticket, puis le verrou :

```sh
uv run --no-project --quiet python plugins/forge/hooks/agent_lock.py check . <n>
```

Le verrou est le fichier du ticket sous `~/.claude/hooks/state/dispatch/locks/<projet>/<n>.json`. La commande
sort en 0 quand ce fichier nomme un pid vivant qui est le processus de la session, l'un de ses ancêtres ou
`CLAUDE_PID`, en 1 sinon (aucun fichier, fichier illisible, pid mort, pid d'un autre agent), en 2 pour un appel
faux (un ticket qui n'est pas un nombre). Lancée depuis un arbre de travail, elle lit les verrous de son dépôt
principal, où le répartiteur les range.

L'agent s'arrête sans rien écrire (ni commentaire, ni étiquette, ni verrou, ni branche), et dit pourquoi, quand le
ticket est fermé, a un bloqueur ouvert, ne porte ni `ready-for-agent` ni `agent-claimed`, n'a pas son verrou, ou
quand `.claude/PAUSED`, la porte ou le budget d'erreur l'arrêtent comme ils arrêtent une session de feature.
Les questions échues (étape 0.9) ne sont pas les siennes : le répartiteur les fait trancher.

**Ce qu'il mène.** Le ticket seul : `forge:coder` (tour 0 compris), puis `forge:qc` sur sa PR, sans frontière, sans
revendication (elle est faite) et sans autre ticket. Il s'arrête quand la PR est fusionnée, ou quand son verdict
est posté (un `ACCEPT` qui attend l'humain sur un chemin protégé, l'arrêt du tour 3), ou sur un incident. La revue
de bout en bout et la clôture (étapes 3 bis et 5) restent à la session qui mène la feature sans `--ticket`.

**La reprise.** Une PR ouverte qui cite le ticket entre directement dans la relecture : aucun coder, aucune
nouvelle PR. Une branche sans PR, que le ticket nomme dans un commentaire et que `git ls-remote` trouve, est
confiée au coder par son brief, qui lui dit de partir d'elle et d'y pousser. La définition du coder n'est pas
changée : la reprise d'une branche sans PR tient au brief, et n'a pas été jouée avec un vrai coder.

**Une question.** L'agent commente le ticket en trois lignes (G5), un commentaire par question :

```text
Question : <la question>
Recommandation : <la recommandation>
Décideur : staff-engineer
```

`Décideur : product-owner` pour une question produit ou UX ; une ligne absente vaut `staff-engineer`. Puis il pose
`needs-info`, retire `ready-for-agent`, `agent-claimed` et l'assignation, libère son verrou
(`agent_lock.py release . <n>`, qui ne retire que le verrou de sa propre session) et s'arrête. Il ne lance aucun
décideur : le tick le lance au délai (section « Les questions échues »).

**Le ticket redevient prêt.** `question_delay.py route --apply` rend `ready-for-agent` à un ticket (une issue,
jamais une PR) qui portait `needs-info` ou `ready-for-human` quand le verdict est `post-default`, sauf s'il
l'a déjà. Un rappel (`remind-human`) ne le rend pas. C'est un changement pour tout appelant de `route`, la
session de feature comprise : le skill y relançait déjà un coder. Une cellule qui laisse un veto à l'humain
pose en plus `needs-your-attention`, et le ticket redevient prêt quand même : la décision par défaut est
réversible d'un commentaire.

**Éprouvé et pas éprouvé.** Éprouvé par des tests : `route` sur des `gh` simulés, `agent_lock.py` en
processus sous un `HOME` isolé (verrou propre, absent, mort, d'un autre pid, illisible, chemin d'un arbre de
travail), et le contenu du skill (ses phrases, leur ordre, ses mentions de l'option). Pas éprouvé : une
session `claude -p ... --ticket` réelle. Le contrôle suppose que `CLAUDE_PID` ou les ancêtres du processus
atteignent le pid que le répartiteur écrira dans le verrou ; la forme de ce pid est le choix du ticket 8,
partie b.

**Poser le verrou (ticket 8, partie b1).** `agent_lock.claim` crée le fichier du ticket par `O_CREAT | O_EXCL`,
avec le pid du processus qui le pose. Un verrou tenu par un processus vivant, ou illisible, fait lever `LockHeld`.
Le verrou d'un processus mort est repris sans jamais écarter un verrou vivant qu'un autre tick vient de poser : la
reprise passe par un verrou de reprise, nommé par ce qui a été lu (`<n>.json.takeover-<empreinte>-<k>`, créé lui
aussi par `O_EXCL`), et n'enlève le fichier que s'il est encore, octet pour octet, le verrou mort lu. Un tick tué
pendant une reprise laisse son verrou de reprise ; le suivant voit son propriétaire mort et passe au numéro
suivant (8 au plus) ; un verrou de reprise illisible tient le ticket. **Un tick tué entre la création du fichier
et son écriture le laisse vide, donc illisible, donc tenu** (choix du design : illisible vaut tenu) : le ticket
reste verrouillé jusqu'à ce qu'un humain retire le fichier, et aucun tick ne le nettoie. `agent_lock.attach` écrit ensuite le pid, l'heure de départ et le nom de l'agent lancé sur
le verrou, par un fichier temporaire et `os.replace`, et ne recrée jamais un verrou absent ; `agent_lock.status`
dit `absent`, `alive`, `dead` ou `unreadable`. Le tick les appelle depuis la partie b2 (section suivante). Essayé : sous
Linux, des tests en processus (quatre coureurs qui partent ensemble, un seul gagne) et avec un second tick injecté entre
la lecture et la reprise. Pas essayé : Windows, que la CI ne lance pas.

## Le relevé de base (ticket 6, story 18)

`factory_slo.py baseline` donne les chiffres qui fondent le point de décision du 2026-12-16, avant le
répartiteur puis pendant l'essai. Il ne mesure rien de nouveau pour le délai et les jetons : il reprend
`lead-time` et `tokens-per-merge`. Il ne lit que GitHub, git, les journaux de jetons et la trace du répartiteur.

```sh
uv run --no-project --quiet python plugins/forge/scripts/factory_slo.py baseline .
uv run --no-project --quiet python plugins/forge/scripts/factory_slo.py baseline . --essai 2026-12-05
```

Le premier appel relève la base : les 30 jours avant `--jusqua` (maintenant par défaut), ou depuis `--depuis`.
Le texte rendu est celui du commentaire à poster sur #340 : pour chaque mesure, sa fenêtre et son dénominateur.

| Mesure | Ce qui est compté |
| --- | --- |
| délai p90 | de la pose de `ready-for-agent` à la fusion de la PR qui ferme le ticket ; les tickets sans pose sont comptés à part |
| interventions de l'humain par ticket fusionné | les étiquettes `needs-your-attention` posées sur un ticket fusionné ou sur une PR qui l'a fermé, plus les PR fusionnées par un compte de la clé `accepting-human` (son identifiant court) sans l'étiquette `agent-merged` |
| jetons par PR | les jetons des journaux de ce poste sur la fenêtre, divisés par les PR fusionnées |

L'agent fusionne sous le compte de l'humain et étiquette ce qu'il fusionne `agent-merged` : sans cette étiquette, une
fusion est lue comme celle de l'humain. Sans la clé `accepting-human`, les fusions de l'humain sont « sans objet »
et seules les étiquettes sont comptées. Un commentaire de l'humain n'est jamais compté.

Le second appel, avec `--essai <premier jour de l'essai>` (et `--le <fin>`, maintenant par défaut), relève aussi
l'essai et applique la règle du point de décision : « oui » si et seulement si le délai p90 de l'essai est
strictement plus bas que celui de la base, si les interventions par ticket de l'essai ne dépassent pas celles de la
base, et si la trace du répartiteur de ce poste (`~/.claude/hooks/state/dispatch/<jour>.jsonl`, événement
`question`) ne porte aucun `post-default` d'une case `H<n>` dans l'essai. Sinon « non », avec chaque raison. Une
mesure qu'une fenêtre ne peut pas donner est une raison de « non » : elle ne prouve rien. La trace est lue telle que
la spec la décrit (G3) : `dispatch_trace.py` l'écrit depuis le ticket 8 (partie a), et le champ `project` est accepté
comme le nom du dépôt ou comme le dossier du projet.

Le relevé compte enfin les tickets publiés après la clé `ticket-size-max` qui ont atteint `ticket-pr-cap`
(cible 0, sur tout l'historique, hors des fenêtres). La date de départ est celle du premier commit de la base qui
porte la ligne de la clé dans `docs/agents/usine.md`. Les PR d'un ticket sont comptées comme `guard_pr_cap.py` les
compte. Sans l'une des deux clés, ou sans commit de la base qui porte `ticket-size-max`, la mesure est « sans objet ».

## La taille d'un ticket : la clé `ticket-size-max` (ticket 10, partie a)

Le découpage de `forge:feature-design` estime la taille du diff que demande chaque ticket, en lignes lisibles
(le code, les tests et les documents écrits à la main, sans fichier généré ni verrou), et l'écrit dans le
corps du ticket sur une ligne `Taille estimée : <n> lignes lisibles`, qu'une coupe soit demandée ou non. Le
même format sert à chaque partie d'un ticket coupé.

La clé libre `ticket-size-max`, une ligne de `docs/agents/usine.md` (`<lignes>`, un nombre entier), donne le
seuil. Un ticket estimé au-dessus est coupé en parties du même ticket : chacune livre des points entiers en
`Refs #n`, est estimée au plus à ce seuil et tient dans les PR que `ticket-pr-cap` admet. La coupe n'ouvre
jamais un ticket nouveau. Quand le découpage repasse, les tickets publiés avant la clé et pas commencés (sans PR
ouverte ni fusionnée) sont redécoupés au seuil ; ceux en cours gardent leurs règles, celles avec lesquelles ils
ont commencé. Le seuil de 1 000 lignes, écrit en dur dans le skill par la 1.25.0, a quitté le
skill : la valeur est celle du projet.

Sans la clé, « sans objet (clé `ticket-size-max` absente) » : la taille est estimée et écrite, la coupe ne
tourne pas et aucune valeur n'est devinée. Un projet qui n'écrit pas la clé perd la coupe à 1 000 lignes de la
1.25.0 (le `CHANGELOG.md` de la version qui apporte la clé le dit). Pour la garder, l'humain du projet écrit
`- \`ticket-size-max\` : \`1000\`` dans le `usine.md` de son projet. La clé ne borne aucun pouvoir de l'agent :
elle est libre, une PR ordinaire la change. Ce dépôt ne la déclare pas encore.

## La durée d'une part : la clé `part-duration-max` (ticket #424, A4)

La clé libre `part-duration-max`, une ligne de `docs/agents/usine.md` (un nombre entier de minutes au-dessus de
0), borne la durée estimée d'une part. `forge:feature-design` écrit sur chaque ticket une ligne
`Durée estimée : <n> min`, et `Durée estimée (partie k) : <n> min` pour chaque partie d'un ticket coupé.
Avant la prise d'un ticket, et avant chaque coder qui livre une partie, `forge:feature-build` lance
`ticket_budget.py duree <projet> <corps> [--partie k]` : 0, la part part ; 1, elle est estimée au-dessus de la
clé et se coupe en parties du même ticket ; 3, la ligne manque (un ticket publié avant la clé, par exemple),
la session l'estime et l'écrit ; 2, la clé, le corps ou la ligne ne se lit pas. C'est une règle des deux
skills et la lecture d'une ligne : aucun hook n'empêche de lancer un coder sans l'avoir passée, et rien ne
compare ici l'estimation à la durée réelle. Sans la clé, « sans objet (clé `part-duration-max` absente) ». Ce
dépôt la déclare à 20.

## Les zones d'un ticket et d'une PR : les clés `zones` et `zone-command` (ticket 10, partie b)

Deux clés libres de `docs/agents/usine.md` rangent le travail par zone du code. `zones` liste les zones du
projet, une par ligne ; `zone-command` est une ligne, une commande avec l'emplacement `{path}`, qui imprime la
zone d'un fichier (une par ligne, rien pour un fichier hors de toute zone). Le script
`plugins/forge/scripts/zone_labels.py` pose les étiquettes `zone:<zone>`, par `gh`, créées au premier besoin :

- **Le ticket.** Une fois un ticket publié, le découpage de `forge:feature-design` lance
  `zone_labels.py ticket <n> --zone <zone>` pour chaque zone que le ticket touche, d'après les fichiers que le
  design lui annonce.
- **La PR.** Quand un coder rend une PR, `forge:feature-build` lance `zone_labels.py pr <n>` : le script liste les
  fichiers changés de la PR, lance `zone-command` sur chacun et pose les étiquettes des zones imprimées, ses
  fichiers réels, même quand elles diffèrent de celles du ticket. Sans `--apply`, il imprime ce qu'il poserait.

Pour le ticket, une zone hors de `zones` refuse tout l'appel : la sortie dit `REFUSEE: <zone>`, le code est 2 et
rien n'est posé, pas même les zones valides du même appel. Pour la PR, le script va fichier par fichier : une zone
imprimée hors de `zones`, une commande qui sort avec un code non nul ou qui ne peut pas tourner, ou un délai
dépassé, qui compte comme un échec de ce fichier, laissent la PR sans l'étiquette de ce fichier, et la sortie le
dit par une ligne `IGNOREE: <chemin> : <raison>`. Un fichier ignoré ne garde aucune de ses zones, même une valide
qu'il a imprimée avec l'autre ; les étiquettes des autres fichiers sont posées, et l'étiquette d'une zone hors de
la liste n'est jamais créée. Le script sort alors en 3, que des étiquettes aient été posées ou aucune, pour que
`forge:feature-build` le dise dans le commentaire du ticket ; 0 veut dire que chaque fichier a été lu, 1 qu'un
appel de `gh` a échoué. Aucun script ne retire une étiquette `zone:`. Le nom d'un fichier ne change jamais la commande : `zone-command` est découpée une fois, puis
lancée sans shell, et le chemin entre en un seul argument, qu'il porte des espaces, des guillemets, un `;` ou
`$()` (un chemin qui commence par un tiret est remis sous la forme `./-nom`, pour n'être jamais une option).
La commande a 30 secondes par fichier.

Sans `zones` ou sans `zone-command`, aucune étiquette n'est posée, `gh` n'est pas appelé, et la sortie dit
« sans objet (clé `zones` absente) » ou « sans objet (clé `zone-command` absente) » : aucune valeur par défaut. Une
ligne répétée de `zone-command` fait échouer le script (code 2), parce qu'une commande ne se choisit pas entre deux.

Aucun script que la CI ou `forge:qc-gate` lance ne lit une étiquette `zone:` (`tests/test_zone_label_unread.py`) :
une étiquette libre, que tout agent peut poser, n'ouvre ni ne ferme aucune porte. Ce dépôt déclare les deux
clés dans `docs/agents/usine.md`.

Ce qui a été essayé : le script et la commande réelle (`python -c ...`, écrite dans la clé) tournent sous Linux,
avec un `gh` simulé ; aucune étiquette n'a été posée sur un vrai dépôt, et le répartiteur qui lirait `zones` n'existe
pas encore. Windows n'est pas lancé par la CI : le découpage de la ligne de la clé suit les règles d'un shell
POSIX, un chemin Windows à barres obliques inverses n'y est pas éprouvé.

## Les chaînes de blocage : `ticket_graph.py check` (ticket 10, partie c)

Un ticket qui attend un ticket qui attend un ticket allonge le délai de la feature : le découpage relève les
longues chaînes et demande de les justifier dans le design. `forge:feature-design` lance, après la publication :

    uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/ticket_graph.py" check <suivi> <tickets> --design <design>

La chaîne est le plus long chemin du graphe `blocked_by` entre les tickets donnés, compté en tickets, le bloqueur
d'abord. Un chemin de plus de 3 tickets est une ligne `CHAIN #a > #b > #c > #d (<n> tickets, <état>)`, une par
chaîne : un chemin qui part d'un ticket que nul autre ticket donné ne bloque et finit à un ticket qui n'en bloque
aucun, sans répéter les sous-chaînes d'une plus longue. Le seuil de 3 est écrit dans forge (`CHAIN_MAX` de
`ticket_graph.py`) : aucune clé de `usine.md` ne le porte, et aucune valeur n'est devinée. Le script lit le graphe de
GitHub, pas le texte des tickets : une chaîne que le graphe tient sans que le texte la dise est relevée, et une
dépendance écrite seulement dans le texte reste une ligne `missing`, pas une chaîne. Un blocage dont le bloqueur
n'est pas l'un des tickets donnés n'entre pas dans la chaîne, et un ticket fermé compte comme un autre : `check` ne
lit aucun état, c'est l'appelant qui choisit les tickets qu'il donne.

La sortie est 1 tant qu'une chaîne listée n'a pas sa ligne G9 dans le design :

    Chaîne justifiée : #a > #b > #c > #d | <raison>

Elle nomme les mêmes tickets dans le même ordre, avec une raison qui n'est pas vide, et il en faut une par chaîne
listée (deux chaînes qui partagent des tickets en demandent deux). Une ligne qui nomme une autre chaîne, une
sous-chaîne, une chaîne plus longue ou les mêmes tickets dans un autre ordre ne compte pas ; une raison vide non
plus, et la sortie le dit. Un point de liste, le gras et la barre échappée d'un tableau sont lus. Le fichier du
design est celui de l'option `--design` : sans elle, rien ne peut justifier une chaîne (la ligne `CHAIN` le dit, la
sortie est 1) et aucun design n'est cherché ; un fichier illisible sort en 2, comme un graphe illisible. Une chaîne
justifiée imprime sa ligne et ne change pas la sortie ; une chaîne de 3 tickets ou moins n'imprime rien.

Un cycle (`#a` bloque `#b` qui bloque `#a`, ou un ticket qui se bloque lui-même) n'a pas de plus long chemin : chaque
cycle trouvé est une ligne `CYCLE #a > #b > #a`, la sortie est 1, et aucune chaîne n'est mesurée tant qu'il reste. Le
gabarit du design (`plugins/forge/templates/features/design.md`, section 7) porte la ligne à écrire.

Ce qui a été essayé : `check` avec un `gh` simulé sous Linux, sur les graphes que la spec nomme (quatre tickets
enchaînés, trois, plusieurs chaînes, des tickets partagés, un cycle, un bloqueur hors de la feature, une raison vide,
une ligne qui nomme une autre chaîne). Aucun vrai dépôt n'a été lu, et Windows n'est pas lancé par la CI.

## Le tick du répartiteur, côté lecture (ticket 8, partie a)

`dispatch.py tick <projet>` lit ce qu'une passe du répartiteur prendrait. Cette partie ne faisait que lire ; la partie b
(section suivante) lui fait revendiquer et lancer, et ce qui suit, ce qu'il lit et où il s'arrête avant d'agir, reste vrai.

Ce que le tick lit, dans cet ordre, et où il s'arrête :

1. Les clés `dispatch-tick`, `dispatch-command` et `agent-slots`, telles que `origin/main` les porte : ni
   l'arbre de travail, qu'un agent peut éditer, ni une copie locale. Une clé absente donne
   `TICK: sans objet (clé `<nom>` absente)`, en code 0 et sans appel à `gh` : le projet garde sa session
   longue. Une clé répétée, vide ou illisible (un délai qui n'en est pas un, `agent-slots` qui n'est pas un entier
   au-dessus de 0) la nomme sur la sortie d'erreur, sans citer la commande, et sort en code 2.
2. `agent-autonomy`, lue elle aussi sur `origin/main` : absente, répétée ou autre que la seule ligne `on`
   (`ON` compris), aucun agent n'est lancé et la ligne dit laquelle.
3. `.claude/PAUSED` : s'il existe, aucun agent n'est lancé et la ligne cite le texte du fichier. Un fichier vide
   dit « aucune raison écrite », un fichier qu'on ne peut lire vaut pause.
4. Les tickets ouverts `ready-for-agent`, en une lecture de `gh`. Un ticket est prêt s'il n'a ni assigné, ni
   étiquette `agent-claimed`, ni bloqueur ouvert (le `blocked_by` du résumé de ses dépendances), et n'est pas une
   PR. Un ticket dont le résumé ou la date de création manque n'est pas lu, donc pas prêt.
5. L'ordre de `factory_slo.py queue` (gravité, étiquette de vitesse, échéance la plus proche, puis le numéro), avec
   les clés `sla` et `speed-label` du projet. Une de ces lignes illisible sort en code 2 avant l'appel à `gh`.
6. Les places libres : `agent-slots` moins les verrous locaux d'un processus vivant. Le verrou d'un processus mort
   ou réutilisé libère sa place, un verrou illisible en tient une, le verrou d'une question (`q-<n>`) n'en prend
   aucune.

La sortie est `TICK: tickets prêts : N, places libres : M, agents lancés : K`, puis `SELECTION: #a, #b` (les
tickets lancés, dans l'ordre, au plus `M`) ou `SELECTION: aucune`.

Codes de sortie : 0 (la passe est faite, ou « sans objet », autonomie fermée, usine en pause), 1 (un appel à `gh`
a échoué, ou répondu autre chose que du JSON : rien n'est sélectionné), 2 (une clé illisible, ou le fichier des
gardes que git ne peut lire sur `origin/main`).

**La trace.** Chaque passe écrit une ligne dans `~/.claude/hooks/state/dispatch/<jour>.jsonl`
(`dispatch_trace.py`) : l'événement `tick` avec `ready`, `free`, `launched` et, quand la passe s'arrête avant la
sélection, `reason` (`sans objet`, `autonomy`, `paused` ou `gh`). Seuls les champs d'une liste blanche
y entrent, sans texte libre : le texte de `.claude/PAUSED` et la commande n'y vont jamais. L'écriture échoue en
silence, une trace perdue ne fait pas échouer la passe. Une clé illisible (code 2) n'écrit pas de ligne : la
liste des raisons n'a pas de valeur pour elle.

**Ce qui n'est pas dans cette partie.** La revendication et le lancement (partie 8b, section suivante), les questions échues
(partie 8c, section « Les questions échues ») et, pour les agents en parallèle, les zones et l'arbre de travail (ticket 9,
section « Les agents en parallèle »).

**Ce qui a été essayé.** Le tick avec un `gh` simulé injecté, puis comme processus avec un faux `gh` en tête du
`PATH`, sous Linux, sur un vrai dépôt temporaire dont `origin/main` est posé à la main. Le champ
`issue_dependencies_summary` d'une liste de tickets de l'API REST n'a pas été relevé sur un vrai dépôt : le tick
suppose qu'il y est, et un ticket qui ne le porte pas n'est jamais prêt. Windows n'est pas lancé par la CI.

## La revendication, le lancement et la relance (ticket 8, partie b2)

Le tick revendique ce qu'il a sélectionné et lance un agent par ticket, sans l'attendre. Il lit `dispatch-relaunch-cap`
en plus des clés de la partie a (un entier, `0` compris, absent permis). Une clé répétée ou illisible, ou une
`dispatch-command` qu'on ne peut pas découper (un guillemet non fermé), fait sortir le tick en code 2, sans rien
revendiquer ni citer la commande. **Écart à C06 :** un ticket qui porte `needs-your-attention` n'est pas prêt, même avec
`ready-for-agent` ; sans cet écart, un ticket au plafond, qui garde l'étiquette, serait repris.

**Trois prises, dans cet ordre.** Le verrou local (`agent_lock.claim`), l'assigné (`agent-login`, sinon le compte du
jeton du tick), l'étiquette `agent-claimed`. Un verrou vivant ou illisible est un ticket sur lequel un autre tick est :
il est laissé, et le tick prend le suivant.

**Le lancement.** `dispatch-command`, avec `{feature}` (la ligne `Feature: F-NNNN` du ticket), `{ticket}` et `{name}`
(`forge-dispatch-<n>`), est lancée dans l'arbre de travail de l'agent (section « Les agents en parallèle »), détachée du tick. Avec `agent-login` ou
`agent-token-command`, l'agent reçoit l'environnement de l'App, bâti avant la revendication : une identité qui ne se
bâtit pas ne revendique rien (code 2). Le pid de l'agent est écrit sur le verrou (`agent_lock.attach`).

**L'attente du travail de fond.** Chaque passage de `dispatch-command`, revendication ou relance, reçoit
`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=7200000` (2 h), par-dessus la valeur que le tick aurait héritée. La
documentation de Claude Code (page des variables d'environnement, lue le 2026-11-29) la décrit comme le plafond
d'attente inactive du travail de fond (sous-agents, workflows) après le dernier tour de `claude -p` : 600000 (10 min)
par défaut, le compte repart à chaque tour pris sur un résultat de fond, une commande de fond lancée par la
conversation principale tient le passage ouvert au-delà, et Claude Code la lit depuis la version 2.1.182. Ce n'est pas
la durée maximale d'un passage. Le décideur d'une question ne la reçoit pas : son délai est celui de `run-limits`.

**La fin d'un passage.** Seul le parent d'un processus lit son code de sortie. Le tick lance donc, détaché,
`dispatch.py run <projet> <n> <essai> <commande en JSON>`, un processus intermédiaire qui lance la commande, rend son
pid au tick, l'attend, puis ajoute à la trace une ligne `end` : `ticket`, `attempt`, `code` (le code de sortie,
négatif quand un signal l'a terminée) et `seconds`. Le pid écrit sur le verrou reste celui de la commande : le verrou
se lit vivant pendant le passage et mort après, défaire une revendication arrête la commande, et une commande qui ne
peut pas être lancée la défait comme avant. Le processus intermédiaire ne relève la fin de la commande (`wait`)
qu'une fois ce pid sur le verrou, ou après 5 s : sous Linux, le tick lit ainsi l'heure de départ d'une commande finie
aussitôt. Sous Windows, un processus terminé ne donne plus son heure de départ : la revendication d'une commande finie
avant cette lecture est défaite, comme pour tout pid sans heure de départ (lu dans le code, non essayé sous Windows).

La sortie de la commande va dans un fichier temporaire, effacé à sa fermeture, et non dans un tube : un processus que
la commande laisse derrière elle ne retarde pas la ligne. Quand cette sortie est le résultat JSON de `claude -p`
(`--output-format json`, ou avec `--verbose` la liste des messages), la ligne ajoute `cost_usd` (`total_cost_usd`,
une estimation du client et non la facture) et `result` (`subtype`, gardé s'il vaut `success`, `error_max_turns`,
`error_during_execution`, `error_max_budget_usd` ou `error_max_structured_output_retries`). Toute autre sortie, le
texte et `stream-json` compris, laisse la ligne sans ces deux champs : le coût n'est donc tracé que si
`dispatch-command` porte `--output-format json`. La ligne ne porte ni commande, ni jeton, ni texte de la sortie. Un
processus intermédiaire tué avant la fin n'écrit pas de ligne `end` ; le verrou, qui nomme la commande, n'en dépend
pas.

**Défaire.** Une prise qui échoue défait les précédentes en ordre inverse (étiquette, assigné, arbre de travail, verrou), arrête l'agent
déjà parti et le tick en code 1 ; un assigné que GitHub ignore en silence compte pour un échec. Le défaire ne retire que
ce que le tick a posé : celui d'une relance laisse le verrou, que le tick suivant lit mort et compte. S'il échoue par
`gh`, les autres étapes continuent, le verrou est libéré, la sortie d'erreur nomme ce qui reste à retirer à la main, et
le code est 1.

**La relance.** Un ticket `agent-claimed` dont le verrou est mort, ou absent alors que l'assigné est `agent-login` (sans
cette clé, un verrou absent est laissé), reçoit un commentaire `<!-- forge-dispatch relaunch <n> -->` puis un nouvel
agent ; le tick compte ces marqueurs et ne garde aucun état. Le commentaire reste si le lancement échoue, et compte pour
le plafond. Ne sont pas relancés : un verrou vivant ou illisible, un ticket sans verrou dont l'assigné n'est pas `agent-login`, un ticket ou une PR
ouverte porteurs de `needs-your-attention`, un ticket qu'une PR fusionnée ferme. Les relances passent avant les
nouvelles revendications.

**Le plafond.** Au nombre de relances de `dispatch-relaunch-cap`, le ticket perd `agent-claimed` et l'assigné et gagne
`needs-your-attention` et un commentaire, même sans place libre. Sans la clé, la sortie dit « sans objet (clé
`dispatch-relaunch-cap` absente) » et le ticket gagne seulement `needs-your-attention`. La trace (`claim`, `relaunch`,
`cap`, `end`) porte le ticket et l'essai (1 à la revendication, `n + 1` à la relance `n`), sans jeton ni texte de
commentaire.

**Essayé, pas essayé.** Essayé sous Linux : un `gh` simulé qui garde les tickets, un lancement simulé, puis le tick
comme processus avec un faux `gh` et un faux agent, et le lancement réel du processus intermédiaire sur de faux agents
écrits en Python (sortie texte ou JSON, fin immédiate, enfant laissé en route, revendication défaite). Pas essayé : un
vrai agent, donc ni l'effet de la variable d'attente ni la forme que `claude` imprime (lue dans sa documentation et,
pour la liste avec `--verbose`, dans le binaire 2.1.332), un vrai `gh` (les appels `-X POST` et
`-X DELETE` avec `-f`, l'assignation d'un compte `[bot]`) et Windows. Si le tick est tué entre le lancement et `attach`,
le suivant lance un second agent : la fenêtre n'est pas fermée.

## Les questions échues (ticket 8, partie c)

**Quelle question.** Après la partie ticket, le tick fait décider au plus la plus ancienne question échue : une issue ouverte avec `needs-info` et sans `needs-your-attention`, dont l'attente a passé
`question-default-delay`, et un commentaire G5 postérieur au dernier rappel ou à la dernière décision par défaut. Seul compte un
commentaire de `agent-login` (sans cette clé, du compte du jeton), quelles que soient la casse et la présence de `[bot]` : un
inconnu peut écrire sur un dépôt public. **Lecture d'A58 :** l'agent pose un commentaire par question, et `route` rendrait le
ticket prêt avec les autres sans réponse ; si plusieurs commentaires G5 de l'agent attendent, aucun décideur n'est lancé, le
tick pose une fois un rappel et `needs-your-attention`.

**Le lancement.** Le tick prend le verrou `q-<n>` avec son pid (aucune place), lance détaché `dispatch.py question <projet> <n>
<décideur>`, puis écrit le pid du coureur sur le verrou ; un échec défait l'un et l'autre (code 1), comme pour un agent. Le
coureur attend que le verrou porte son pid, lance `claude -p --agent forge:<décideur>` sous `bounded_run.py` et `run-limits`, ne
lui donne que les trois lignes G5 entre `<<<DONNEES` et `DONNEES>>>` (chaque `<<<` et `>>>` est ôté, jusqu'à n'en plus
rester), puis applique le verdict avec le délai qu'il lit lui-même sur `origin/main`.

**La borne de dépense.** La commande du décideur porte `--max-budget-usd 5` (ticket ikoro-labs/forge#460) : le montant est
écrit dans `dispatch.py`, aucune clé ne le change, et il vaut pour chaque lancement de décideur. La dépense de l'agent d'un
ticket, elle, reste celle que le projet écrit dans `dispatch-command`. Un décideur qui sort avec un code non nul suit la règle
ci-dessous : un rappel et `needs-your-attention`.

**Écart à A58.** A58 fait lancer le décideur par le tick. Le tick lance un coureur détaché, qui lance le décideur puis applique
son verdict : comme pour un agent, il n'attend pas un décideur qui peut durer jusqu'au délai de `run-limits`.

**Pendant le décideur.** Le coureur relit le ticket avant le lancement et avant toute écriture : sans `needs-info`, avec
`needs-your-attention` ou fermé, il n'écrit rien. Délai dépassé, code non nul ou verdict illisible : un rappel et
`needs-your-attention` ; code 120 de `bounded_run` : rien n'est posté. Si le décideur a tourné et que rien n'a pu s'écrire, le
coureur **garde** son verrou, que le tick suivant trouve mort et règle par un rappel : jamais un second décideur (écart au
« libéré dans un `finally` » de la décision). Un verrou `q-<n>` mort est réglé de même.
**Clés et trace.** `question-default-delay` (A62) ou `run-limits` absente : « sans objet (clé `<nom>` absente) », rien n'est
lancé, le code reste 0. `question_delay.apply` écrit la ligne `question` (A61) une fois GitHub d'accord, sans corps de commentaire.

**Essayé, pas essayé.** Sous Linux, avec un `gh`, un lanceur et un décideur injectés, puis un faux `gh` et un faux `claude` sur le
`PATH`. Pas essayé : un vrai `claude` (donc ce qu'il fait en atteignant la borne de dépense), `forge:product-owner`, un vrai `gh`,
Windows. Lacunes : un tick tué entre le lancement et l'écriture du pid laisse le coureur attendre en vain ; question, décision
par défaut, agent, nouvelle question n'est pas borné.

## Les agents en parallèle (ticket 9)

Le tick lance jusqu'à `agent-slots` agents à la fois, chacun dans son arbre de travail, une zone à la fois, et une seule
relecture `forge:qc` tourne par projet. `agent-slots` qui n'est pas un entier au-dessus de 0 (A66) était déjà lu par la
partie a : le tick sort en code 2, cite la valeur fautive (`` clé `agent-slots` : `<valeur>` n'est pas un entier supérieur à 0 ``)
et ne lance, ne verrouille ni ne crée rien ; ce ticket n'y change rien et en garde la preuve.

**L'arbre de travail (A63, Q9).** Une fois le verrou pris et avant toute écriture de `gh`, le tick lance
`git worktree add --detach <copie principale>/.claude/worktrees/forge-dispatch-<n> refs/remotes/origin/main`, écrit ce chemin
dans le champ `worktree` du verrou et lance l'agent dedans. Le nom n'a pas le préfixe `agent-*` : ces arbres sont ceux que le
hook de nettoyage retire. Le tick ne lance pas `git fetch` : la base est l'`origin/main` local, et le coder fait son propre
`git fetch origin` en partant. Un arbre qu'un lancement précédent a laissé (un fichier `.git` y existe) est repris tel quel, avec
ce qu'il contient, changements non validés compris : une relance, ou un ticket redevenu prêt, y retrouve le travail. Le
décideur d'une question (`dispatch.py question`) n'a pas d'arbre : il reste dans la copie principale.

**Défaire.** Un arbre que la revendication vient de créer est retiré si elle est défaite, par `git worktree remove` sans
`--force` : si l'agent y avait déjà écrit, l'arbre reste, `à retirer à la main` le nomme, et le reste du défaire s'exécute. Un
arbre repris n'est jamais retiré par le défaire. Un `git worktree add` qui échoue (un dossier déjà là qui n'est pas un arbre)
défait la revendication avant toute écriture de `gh`, code 1, sans lancement. Un `git worktree add` qui échoue à mi-chemin ou que
le délai de 60 s tue peut laisser un dossier avec son fichier `.git` et une entrée `.git/worktrees/<nom>`, parfois verrouillée
(`initializing`) : le tick retire alors ce que cet appel a fait, dossier et entrée, jamais un dossier qui existait avant (il garde
ce qu'il contenait). Sans cela, le lancement suivant aurait repris ce reste comme l'arbre d'un agent.

**Le retrait (Q9).** À la fin de chaque tick, après les questions, le tick relit chaque `forge-dispatch-<n>` de ce dossier et
le retire quand tout est vrai : le ticket est fermé (une lecture de `gh` par arbre), aucun verrou vivant ou illisible n'est à
son nom, `git status --porcelain` est vide et le commit de la tête est sur une branche distante (`git branch -r --contains HEAD`).
Sinon il reste, et la ligne `ARBRE: #<n> laissé : <raison>` dit `changements non validés`, `commits non poussés` ou l'erreur de
`git`. Un ticket ouvert est lu et laissé sans ligne. Une lecture de `gh` qui échoue sort en code 1. Les dossiers `agent-*` et
ceux dont le nom n'est pas un numéro de ticket ne sont pas lus.

**Une zone par agent (A64, C07).** Les étiquettes `zone:<zone>` du ticket, lues telles quelles, sont écrites (triées) dans le
champ `zones` du verrou. Avant de revendiquer ou de relancer un ticket, le tick lit les zones des verrous dont le processus est
vivant ; si l'une est une zone du ticket, il le laisse (`ZONE: #<n> laissé : la zone `<zone>` est tenue par un agent`, la
première zone en conflit par ordre alphabétique), sans arbre, sans verrou, sans commentaire de relance. Un ticket laissé ne
prend aucune place : le candidat suivant la prend. Il est repris au tick où la zone est libre, c'est-à-dire où le verrou qui la
tenait est retiré ou mort. Un ticket sans étiquette `zone:` n'est tenu par aucune zone et n'en tient aucune (décision 13 du
design). Un verrou illisible tient une place mais aucune zone, un verrou mort ni l'un ni l'autre. Le tick ne compare pas l'étiquette à la clé
`zones` : `zone_labels.py` (ticket 10) ne crée que des étiquettes de cette liste.

**Une relecture à la fois (A65, RSQ-9).** `forge:qc` prend, avant toute autre chose, le tour de relecture du projet :
`hooks/agent_lock.py take-review <projet> --wait 540`, un verrou `review.json` du dossier des verrous, tenu par le pid de la
session (`CLAUDE_PID` s'il est vivant, sinon l'ancêtre le plus proche qui a une entrée dans `~/.claude/sessions`). Il ne
nomme aucun ticket et ne prend aucune place d'`agent-slots`. Code 0 : le tour est pris, ou déjà tenu par cette session. Code 1 :
une autre session le tient après l'attente (la commande teste toutes les 5 s) ; le skill relance la commande. Code 2 : appel
illisible, aucune session à nommer, ou fichier `review.json` resté illisible après l'attente (une session tuée entre la création du
fichier et son écriture) : la sortie nomme le fichier, le skill pose `needs-your-attention` et s'arrête, car aucune relance ne le
répare et un code 1 la ferait boucler pour toutes les sessions du projet ; un fichier illisible un instant et qu'un détenteur écrit
pendant l'attente est attendu comme tout tour tenu. `release-review <projet>` libère le tour, et seulement pour la session qui le tient (code 1
sinon). Une session morte libère le tour d'elle-même : `claim` reprend un verrou mort. Comme `forge:qc` attend avant ses
relevés de `HEAD`, de `git status` et de la configuration locale, l'attente ne peut pas faire échouer le contrôle d'état.

**Écarts et limites.** Deux ticks qui se chevauchent peuvent chacun lire une zone libre avant que l'un des deux ait pris son
verrou : le contrôle de zone précède `claim`, et le verrou est par ticket (`O_CREAT | O_EXCL` n'arbitre que deux ticks sur le même
ticket), donc deux tickets d'une même zone peuvent partir ensemble. Rien ne l'empêche dans le code ; le minuteur de l'hôte ne doit
pas lancer un tick avant la fin du précédent. Quand le retrait d'un arbre échoue sur une lecture de `gh` après une question dont
la clé était illisible (code 2), le code reste 2, le premier qui n'est pas 0 ; la trace dit alors `gh` comme raison. Aucune borne n'est écrite pour la durée d'un tour : une session qui oublie de libérer, et qui vit, bloque
les relectures des autres jusqu'à sa fin. La spec (A64) fait attendre le ticket « que la zone se libère » : le tick ne
trace rien pour un ticket laissé, seule la sortie le dit. Un arbre dont le ticket est fermé après une fusion en `squash`, sa
branche distante supprimée et son suivi local retiré, n'a plus son commit sur aucune branche distante : il reste (lu dans le code, non essayé). Un arbre
n'est donc jamais retiré à tort, et peut ne jamais l'être.

**Essayé, pas essayé.** Essayé sous Linux sur un vrai dépôt temporaire (`git worktree add`, `remove`, `lock`), un `gh` et un
lancement simulés, et des processus qui dorment pour les sessions. Pas essayé : un vrai `claude` qui lit la consigne de
`forge:qc` et boucle sur le code 1, un vrai `gh`, Windows (`git worktree` et la reprise d'un pid), un arbre repris qui porte des
changements, une base `origin/main` périmée.

## Le clic vérifié : la clé `merge-grant` (ticket 3)

**Le problème.** `guard_git` refuse à tout agent la fusion d'une PR qui touche un chemin de `protected-path`, et
l'accord que l'humain donne dans sa page ne laissait rien que le garde puisse lire (ticket #340). La clé fait de ce
clic un statut de commit posé sur la tête cliquée.

**La clé.** Une ligne, dans `docs/agents/usine-gardes.md` :

```
- `merge-grant` : `<contexte> | <commande>`
```

- `<contexte>` est le contexte du statut de commit, `human-click` par exemple.
- `<commande>` porte `{pr}` et `{sha}`. Elle sort 0 quand le clic de l'humain pour cette PR et cette tête est là, 1
  quand il n'y est pas ; tout autre code, ou pas de réponse en 60 secondes, ne prouve rien. Seul son code compte : sa
  sortie n'est ni lue ni recopiée. Elle tourne sous le jeton d'installation des agents, dans une copie neuve de la
  branche `main` lue sur GitHub, effacée ensuite : un fichier changé dans l'arbre de travail ou sur la branche de la PR
  ne compte pas, et un fichier ignoré par git ou un environnement installé dans le dossier du projet n'y est pas. La
  commande ne doit lancer que des fichiers de cette copie, ou des fichiers qu'un agent ne peut pas écrire.
- La clé se lit dans `usine-gardes.md`, jamais dans l'arbre de travail ni dans `usine.md`. `guard_git` la lit sur
  `origin/main` du projet de la session. `merge_grant.py` reçoit un dossier de son appelant, dont il ne croit pas les
  clés : il relit `main` sur GitHub, dans le dépôt de la PR, et n'accorde rien si les clés du clic y sont absentes ou
  diffèrent de celles du dossier. `protected-path`, `agent-autonomy` et `merge-method` qu'il applique viennent de
  cette copie.
- Un clic ne se prouve que si `human-collections`, `agent-token-command` et `agent-login` sont là aussi. Sinon aucun
  `success` n'est posé, et la sortie nomme la clé qui manque.

**Sans la clé.** « sans objet (clé `merge-grant` absente) » : la fusion d'une PR protégée reste à l'humain.

**La commande.** `forge:qc` la lance après un ACCEPT dont le chemin protégé est le seul arrêt (`agent-autonomy` à
`on`, aucune action `human-merge`, aucune entrée `never-weaken`) :

```sh
uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/merge_grant.py" <projet> <pr>
```

Au coder (`guard_coder`), à `forge:qc-gate`, aux juges et aux décideurs (`guard_readonly`), le garde cherche
dans le texte brut un nom littéral de fichier (`merge_grant.py`, sous tout dossier) ou de module (`merge_grant`,
`-mmerge_grant`, `scripts.merge_grant`). `test_merge_grant.py` est un autre nom. Si ce nom est présent, la
commande est refusée, sauf si toute la ligne est une lecture simple reconnue. Une lecture reconnue est une
commande `cat`, `head`, `tail`, `wc`, `grep`, `egrep`, `fgrep`, `ls`, `diff`, `cmp` ou `nl`, une lecture `git`
(`diff`, `show`, `log`, `grep`, `status`, `ls-files`, `ls-tree`, `cat-file`), ou `gh pr diff`, `gh pr view`,
`gh pr checks`, `gh issue view`. Des `|` simples peuvent relier de telles lectures. Les options de sortie ou
d'exécution sont refusées ; `git` n'admet ici aucune option après sa sous-commande sauf `--`, et `gh`
n'admet aucune option après ses deux mots de commande. Le garde refuse aussi, dès que le nom est présent,
les substitutions `$(...)` et par accents graves, une affectation en position de commande, les heredocs,
les redirections, les constructions shell autres que ces `|` simples, les lanceurs, interpréteurs, lints (`ruff`, `mypy`), `git add`,
`git bisect run`, les alias et toute forme qu'il ne reconnaît pas comme lecture. Ainsi `git diff
origin/main -- scripts/merge_grant.py` passe, tandis que `echo "$(python scripts/merge_grant.py . 12)"`
est refusé. Un nom sans forme littérale, construit par le shell à partir de fragments, d'une variable ou
d'un motif, ne déclenche pas cette règle ; un autre fichier qui importe le script et une copie renommée non plus.

Dans l'ordre : le jeton d'installation ; la PR ouverte et son dépôt ; la copie de `main` ; un fichier de la PR sous un
chemin protégé ; le dernier verdict posté par `agent-login`, qui doit être un ACCEPT de la tête ; la commande de la
clé ; le statut `success` sur la tête
(il n'est pas reposé s'il y est déjà) ; la fusion `gh pr merge <pr> --<méthode> --match-head-commit <tête>`, avec un
corps écrit sauf en `rebase`, et seulement si `guard_git` laisserait un agent lancer cette commande. La branche de tête
reste sur `origin`. Un push change la tête : le clic ne vaut plus, il en faut un autre.

| Ligne | Code | Quand |
| --- | --- | --- |
| `GRANTED : ...` | 0 | le statut est sur la tête et la PR est fusionnée |
| `WAITING : ...` | 0 | la commande sort 1 : pas de clic pour cette tête ; rien n'est posté, aucune étiquette ne bouge |
| `NOT RUN : <raison>` | 1 | une clé manque ou est mal formée, pas de jeton, PR fermée ou illisible, `main` illisible sur GitHub, clés du dossier différentes de celles de `main`, pas d'ACCEPT de la tête, commande en échec ou muette, statut posé sous un autre compte, fusion refusée (`statut posé, fusion non faite : ...`) |
| `sans objet ...` | 0 | clé `merge-grant` absente du dossier ou de `main` sur GitHub, clé `protected-path` absente, ou aucun fichier de la PR sous un chemin protégé |

**Ce que `guard_git` accepte.** Le refus de `protected-path`, et lui seul, tombe quand tout est vrai : les quatre clés
sont là ; la commande est `gh pr merge` par numéro ou sur la branche courante, sans `-R`, `GH_REPO`, adresse, `--admin`
ni `--auto` ; elle porte `--match-head-commit <tête>` ; le statut le plus récent du contexte sur cette tête est
`success`, posé par `agent-login`. Sinon le refus est celui d'avant. Les checks, le garde d'infrastructure, le budget
d'erreur, `agent-autonomy` et la méthode de fusion tiennent toujours.

**La trace.** Un passage qui rend `GRANTED`, `WAITING` ou `NOT RUN` sur un numéro de PR entier ajoute une ligne
`merge-grant` à la trace du répartiteur : `pr`, `sha` quand la tête a été lue, `outcome`. Ni jeton, ni commande, ni
sortie. Un numéro qui n'est pas un entier rend `NOT RUN` sans ligne de trace, et « sans objet » n'en écrit aucune.

**Les gestes de l'humain**, dans `usine-gardes.md` sauf mention :

1. installer l'application des agents, lui donner l'écriture des statuts de commit et la lecture du contenu, poser
   `agent-token-command` et `agent-login` ;
2. poser `human-collections` sur la collection où sa page écrit le clic ;
3. écrire la commande qui lit ce clic, et poser `merge-grant` ;
4. ne jamais admettre dans `gh-api-allow` une écriture sous `repos/*/*/statuses/` ;
5. ajouter à `protected-path` le fichier de la commande du clic et, sur le dépôt de forge,
   `plugins/forge/scripts/merge_grant.py`, qu'un agent change sinon sans lui ;
6. faire l'essai sur une PR d'essai avant de s'y fier. La spec prévoit ensuite d'exiger le contexte dans la protection
   de la branche de base : `merge_grant.py` ne le pose que sur une PR qui touche un chemin protégé, et un contexte exigé
   tel quel bloquerait toute autre PR. À trancher avant ce geste.

**Ce qui n'est pas couvert.** Les gardes préviennent un accident, pas une intention.

- Les agents tiennent le jeton de l'application qui poste le statut et les verdicts. `guard_git` refuse un `gh api` qui
  écrit un statut, mais ni un appel à l'API par un autre programme (`curl`, un script), ni un verdict qu'un agent
  écrirait à la place de `forge:qc`.
- `merge_grant.py` et la commande du clic tournent dans l'environnement de l'agent qui les lance (`PATH`, `HOME`,
  variables), depuis les fichiers du plugin de son poste : un agent qui les change, ou qui lance sa propre copie,
  n'est pas arrêté.
- Le refus du script cherche un nom littéral dans le texte brut : un nom que le shell construit sans écrire
  `merge_grant`, un fichier qui lance ou importe le script, et une copie renommée passent. Un alias qui porte
  littéralement ce nom est refusé ; un alias ou une fonction shell défini ailleurs et appelé sans le nom
  reste possible. Un sous-agent autre que le coder,
  `forge:qc-gate`, les juges et les décideurs n'est pas refusé.
- `guard_git` lit les clés sur la référence `origin/main` locale, comme toute clé protégée : un agent qui réécrit cette
  référence change ce que le garde lit.
- La copie de `main` ne vaut que ce que vaut la protection de cette branche sur GitHub. Un fichier de la commande du
  clic qui n'est pas sous `protected-path` peut y entrer par une PR qu'un agent fusionne seul.

Une protection de branche qui exige la revue d'un propriétaire de code refuse toujours la fusion : le statut ne la lève
pas. Le tick du répartiteur ne lance pas `merge_grant.py` : seul `forge:qc` le fait.

**Essayé, pas essayé.** Essayé sous Linux avec un faux `gh`, de vraies commandes de jeton et de clic et un dépôt
temporaire. Pas essayé : un vrai GitHub (dont le compte que porte un statut posé par une application, la forme des
pages de `gh api --paginate` et l'archive de `main` rendue par `gh api`), une vraie application, une vraie page, un
clic de bout en bout, Windows, où une commande qui dépasse son délai n'est tuée qu'à sa racine.

## Les alertes d'inactivité et d'usage (ikoro-labs/forge#424, A7 et A8)

**Un ticket inactif (A7).** Après les lancements et les questions, le tick regarde chaque ticket `agent-claimed` qu'il ne
reprend pas : agent vivant (`agent running`), verrou illisible (`lock unreadable`), ou aucun verrou et un assigné qui n'est
pas `agent-login` (`no dispatcher lock`). Quand la dernière mise à jour (`updated_at`) du ticket et des PR qui le citent a au
moins `project-idle-max`, il poste `forge-dispatch: no activity for {n} min. Not resumed: {raison}. Nothing stopped. No
relaunch while needs-your-attention is set.` puis pose `needs-your-attention`. Il n'arrête aucun agent et ne retire ni
l'assigné, ni l'étiquette `agent-claimed`, ni le verrou. Un agent mort sous le plafond reçoit la relance existante, et rien de
plus.

**Une fois par arrêt.** L'étiquette est l'état : un ticket qui la porte est laissé, et un agent qui meurt ensuite n'est pas
relancé tant qu'elle est posée. La retirer compte comme une activité : un nouveau délai court. Sont aussi laissés un ticket
qu'une PR fusionnée ferme, un ticket dont la PR ouverte porte l'étiquette, une usine en pause ou sans `agent-autonomy`. La
session de `forge:feature-build` n'envoie ces alertes à aucun décideur.

**Pannes.** Sans la clé, « sans objet (clé `project-idle-max` absente) ». Une clé répétée ou illisible : code 2, après les
lancements. Le commentaire passe avant l'étiquette : si GitHub refuse l'étiquette, le ticket est signalé de nouveau après un
autre délai ; si `gh` refuse le commentaire, aucune étiquette n'est posée et le tick sort en code 1.

**Non couvert.** Un résultat d'agent non lu n'est pas vérifié. Une poussée sur une branche sans PR ne compte pas comme une
activité. Seul le minuteur du poste (`dispatch-tick`) fait venir l'alerte.

**L'usage de la semaine (A8).** `usage_alert.py <projet> <issue de suivi>` lit, en 20 s au plus et sans appel de modèle,
la ligne `Current week (all models): <n>% used` de `claude -p /usage`, lancé dans un dossier temporaire. `forge:feature-build`
le lance au début du passage et après chaque fusion. Au seuil de `weekly-usage-alert`, il pose `needs-your-attention` sur
l'issue de suivi puis le commentaire `forge (usage_alert): weekly usage {p} %, threshold {t} %. Nothing blocked.`, avec une
marque cachée qui nomme la semaine. Moins de 7 jours après, la même semaine n'est pas redite ; seule compte la marque d'un
propriétaire, d'un membre, d'un collaborateur ou d'`agent-login`, car un inconnu peut commenter un dépôt public.

**Codes.** 0 sous le seuil ou clé absente (« sans objet (clé `weekly-usage-alert` absente) »), 1 seuil atteint, même si `gh`
refuse l'alerte, 2 appel ou clé illisible, 3 usage non lu : `Weekly usage unread`, que le compte rendu reprend. Aucun
code n'arrête le passage. Le tick ne lit pas l'usage.

**Essayé, pas essayé.** Sous Linux, avec un `gh` et un lancement simulés, une horloge fixée et un faux `claude`. Sur Claude
Code 2.1.332, le 2026-11-29 et sur un seul poste : cinq lectures de `claude -p /usage`, de 4,7 à 16,1 s, dont la dernière
par la fonction de lecture du script, qui y a trouvé la ligne et la semaine. La marge sous 20 s est donc mince. Pas essayé :
le script entier contre un vrai `gh` (dont `updated_at` et `author_association`), un vrai minuteur, une session qui suit le
skill, Windows.
