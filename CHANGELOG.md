# Journal des versions

Une entrée par version publiée du plugin `forge`, la plus récente en haut. Chaque version porte le
tag `forge--v<X.Y.Z>` sur ce dépôt ; sa version est celle de `plugins/forge/.claude-plugin/plugin.json`,
et nulle part ailleurs. Les tags `forge-v<X.Y.Z>` (un seul tiret) appartiennent à l'historique
antérieur à ce dépôt et ne sont pas repris ici.

Ce dépôt a été recréé le 2026-10-23 ; l'ancien est `ikoro-labs/forge-archive`. Jusqu'à la 1.5.0, les
numéros de PR et de ticket nus (`#38`) renvoient à l'ancien dépôt ; un renvoi au nouveau dépôt
porte son nom (`ikoro-labs/forge#7`).

## Non publié

- Scripts : table G3 Codex/Kimi et résolution depuis une base figée par `adapter_models.py`
  (ticket #472). La clé libre `adapter-model` remplace un couple outil/niveau ; configuration
  invalide, modèle/effort absent ou offre non vérifiée refusent sans repli.
- Tests : rôles, niveaux, efforts, remplacements et refus éprouvés avec des lecteurs fictifs
  et des dépôts Git jetables sous Linux. Les sept en-têtes Claude restent inchangés.
- Resté dehors : lecteur d'offre réel et essais d'agents, à brancher et prouver par outil dans
  les lanceurs ; aucune disponibilité de compte ni preuve Windows ou Claude avant/après déduite.

## [1.28.0] - 2026-11-30

Des bornes sur les agents, les parts et les PR (ikoro-labs/forge#424), une CI attendue sans modèle, et un répartiteur
qui laisse deux heures au travail de fond de chaque lancement. Version mineure : des clés, des scripts et un hook
nouveaux, comme la 1.27.0. **Trois changements valent sans clé nouvelle :** avec `required-contexts`, le coder ne
rejoue plus la suite complète et `forge:qc` attend la CI avant de relire ; `guard_agent_clock` s'exécute avant chaque
outil hors `SubagentHandback` et `SendMessage`, et son échec refuse l'appel ; un lancement de `dispatch-command` reçoit la borne d'attente et laisse une ligne
`end`. Déclencheur de la clé `release-trigger` atteint (9 fusions en attente pour 1 demandée, mesuré le 2026-11-30 sur
`3538c0c`).

- Hooks :
  - `guard_agent_clock` (nouveau, au `SubagentStart` et au `PreToolUse`) : avec la clé protégée `agent-clock`
    (`<alerte> | <arrêt>`, en minutes), un sous-agent reçoit une fois une alerte, puis à la minute d'arrêt tous ses
    appels sont refusés, commit et push compris, sauf `SubagentHandback` et `SendMessage` ; son arbre de travail reste.
    La session principale n'a pas d'horloge. Sans la clé, aucune horloge (PR ikoro-labs/forge#452). La clé est lue sur
    `refs/remotes/origin/main` : en lisant le nom court `origin/main`, une branche ou une étiquette locale de ce nom
    levait toutes les horloges (PR ikoro-labs/forge#453).
  - `usine.py` range `agent-clock` et `pr-token-budget` parmi les clés protégées de `docs/agents/usine-gardes.md`
    (PR ikoro-labs/forge#451, PR ikoro-labs/forge#452).
- Scripts :
  - `ci_wait.py <projet> <pr>` lit `gh pr checks` toutes les 15 s, 3600 s au plus, et sort en 0 (vert), 1 (check
    rouge), 2 (appel faux ou `gh` illisible) ou 3 (délai passé). Sans `required-contexts`, il sort en 0 en disant
    « sans objet », ce qui n'est pas un vert (PR ikoro-labs/forge#449).
  - `ticket_budget.py duree` compare la ligne `Durée estimée` d'un ticket ou d'une part à la clé
    `part-duration-max`. `pr-ajouter` et `pr-controle` inscrivent les agents d'une PR et comparent leurs jetons
    (entrée, écriture de cache et sortie, sans la lecture de cache) à `pr-token-budget` ; un journal d'agent illisible
    arrête aussi les lancements (PR ikoro-labs/forge#451).
  - `dispatch.py tick` signale un ticket revendiqué, qu'il ne reprend pas et resté sans activité au-delà de
    `project-idle-max` : un commentaire et `needs-your-attention`, sans rien arrêter (PR ikoro-labs/forge#454).
  - `usage_alert.py` compare l'usage hebdomadaire lu par `claude -p /usage` à `weekly-usage-alert` et, au seuil,
    commente et étiquette l'issue de suivi, une fois par semaine, sans rien bloquer (PR ikoro-labs/forge#454).
  - Chaque passage de `dispatch-command` reçoit `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=7200000` et laisse à sa fin une
    ligne `end` dans la trace (ticket, essai, code de sortie, secondes) ; le coût en USD et le genre du résultat ne
    s'y ajoutent que si la commande porte `--output-format json` (PR ikoro-labs/forge#456).
- Agents :
  - `forge:coder` : avec `required-contexts`, il lance les tests qu'il ajoute ou modifie, ceux des fichiers qu'il
    touche et `ci-replay-light`, puis rend la main dès sa PR ouverte ; son mode correction prend aussi les noms des
    checks rouges (PR ikoro-labs/forge#449).
- Skills :
  - `forge:qc` attend la CI avant de prendre le tour de relecture : un check rouge ne consomme aucun tour, et le
    troisième rouge d'un même check pose `needs-your-attention` (PR ikoro-labs/forge#449). Il contrôle le budget de la
    PR avant chaque agent (PR ikoro-labs/forge#451) et relance une fois un juge arrêté par l'horloge
    (PR ikoro-labs/forge#452).
  - `forge:feature-build` coupe, avant de la lancer, une part estimée au-dessus de `part-duration-max`, et passe au
    ticket suivant sur un dépassement de `pr-token-budget` (PR ikoro-labs/forge#451) ; un coder arrêté par l'horloge
    repart une fois sur la même part (PR ikoro-labs/forge#452) ; il lance `usage_alert.py` au début du passage et
    après chaque fusion (PR ikoro-labs/forge#454).
  - `forge:feature-design` écrit une ligne `Durée estimée` par ticket et par part quand `part-duration-max` est
    déclarée (PR ikoro-labs/forge#451).
- Tests : la suite compte 3391 tests sous Linux, 3385 passés et 6 ignorés (mesuré le 2026-11-30 sur cette PR, tête
  `3538c0c` plus la version et le journal). Windows n'est pas lancé par la CI.
- Gestes humains :
  - Pour les bornes, l'humain écrit `agent-clock` et `pr-token-budget` dans `docs/agents/usine-gardes.md` (chemin
    protégé) ; le projet écrit `part-duration-max`, `project-idle-max` et `weekly-usage-alert` dans `usine.md`.
  - Ce dépôt déclare déjà `agent-clock` (`20 | 45`) et `part-duration-max` (`20`) : épinglé sur 1.28.0, chaque
    sous-agent y est arrêté à 45 minutes. Il ne déclare pas les trois autres.
- Resté dehors :
  - ikoro-labs/forge#424 n'est pas fini : son point A1 reste, et A7 est partiel (les résultats d'agent non lus ne sont
    pas contrôlés). ikoro-labs/forge#402, ikoro-labs/forge#410 et ikoro-labs/forge#411 ne sont pas livrés.
  - Pas essayés : Windows, de vrais checks rouges et l'heure d'attente de `ci_wait.py`, un vrai passage sous les
    bornes de durée et de jetons, l'horloge dans une vraie session, le minuteur et les écritures `gh` du répartiteur,
    l'attente de deux heures. La borne d'attente a été éprouvée sous Linux avec un vrai `claude -p` à 5 s et 120 s
    (ikoro-labs/forge#340).
  - Limites connues : un lancement coupé rend quand même `success`, que la ligne `end` ne distingue pas d'un bon
    passage ; un parent tué n'écrit aucune ligne ; une poussée sur une branche sans PR ne compte pas comme activité.
  - L'essai de bout en bout passe sur `3538c0c`, tête de `main`, le 2026-11-30.

### Objectifs de service

État de chaque objectif au 2026-11-29.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 99 % | 30 j | 67.2 % | 0 % sur 1 % | épuisé |
| `lead-time p90` | <= 1 h | 30 j | 542.2 h | 0 h sur 1 h | épuisé |
| `release-lag p90` | <= 1 h | 30 j | 28.4 h | 0 h sur 1 h | épuisé |
| `escaped-defects` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `change-failure` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `human-touch` | <= 1 % | 30 j | 31.14 % | 0 % sur 1 % | épuisé |
| `main-green` | >= 100 % | 30 j | 96.86 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 99 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-29.

## [1.27.0] - 2026-11-29

Le répartiteur de F-0003 : `dispatch.py tick` revendique les tickets prêts, lance un agent par ticket en parallèle et
fait décider les questions échues. Le découpage d'une feature lit sa taille dans une clé, range le travail par zone et
relève les longues chaînes. Version mineure : des clés et des scripts nouveaux, comme la 1.26.0. **Deux changements
valent sans aucune clé :** `forge:qc` prend un tour de relecture par projet, et la coupe à 1 000 lignes disparaît d'un
projet qui n'écrit pas `ticket-size-max` (voir « Gestes humains »). Sans ses clés, le répartiteur ne fait rien.
Déclencheur de la clé `release-trigger` atteint (11 fusions en attente pour 1 demandée, mesuré le 2026-11-29 sur
`a8f8cb7`).

- Hooks :
  - `usine.py` range `dispatch-command`, `dispatch-relaunch-cap` et `agent-slots` parmi les clés protégées de
    `docs/agents/usine-gardes.md` ; écrites dans `usine.md`, elles sont ignorées et un avis le dit
    (PR ikoro-labs/forge#434).
  - `agent_lock.py` pose, reprend et attache le verrou d'un ticket (`claim`, `attach`, `status`) : un verrou vivant ou
    illisible tient, celui d'un processus mort est repris sans écarter un autre tick (PR ikoro-labs/forge#441). Il tient
    aussi le tour de relecture d'un projet (`take-review`, `release-review`, PR ikoro-labs/forge#444).
- Scripts :
  - `dispatch.py tick <projet>` (ikoro-labs/forge#407) lit ses clés sur `origin/main`, la pause, les tickets prêts et
    les places libres (PR ikoro-labs/forge#439), revendique (verrou, assigné, `agent-claimed`), lance `dispatch-command`
    sans attendre l'agent, relance un agent mort jusqu'à `dispatch-relaunch-cap` puis pose `needs-your-attention`
    (PR ikoro-labs/forge#442). Un ticket qui porte déjà cette étiquette n'est pas prêt.
  - Le tick lance, sur la plus ancienne question échue d'un agent, un coureur détaché qui fait décider
    `forge:staff-engineer` ou `forge:product-owner` et applique le verdict ; sans verdict lisible, un rappel et
    `needs-your-attention` (PR ikoro-labs/forge#443).
  - Chaque agent part dans son arbre de travail lié, sur `origin/main`, retiré une fois le ticket fermé, l'arbre propre
    et poussé ; un ticket dont un agent vivant tient une étiquette `zone:` attend (ikoro-labs/forge#408,
    PR ikoro-labs/forge#444).
  - `dispatch_trace.py` écrit une ligne par passe, en champs d'une liste blanche, sans texte libre.
  - `zone_labels.py` (`ticket` et `pr`) pose les étiquettes `zone:<zone>` des clés libres `zones` et `zone-command` :
    l'étiquette d'une zone hors de `zones` n'est jamais créée ; sans l'une des deux, « sans objet (clé `<nom>`
    absente) » et aucune étiquette (PR ikoro-labs/forge#437). `pr` va fichier par fichier : un fichier en faute est
    nommé par une ligne `IGNOREE: <chemin> : <raison>`, les autres gardent leurs étiquettes et le script sort en code 3.
    La première version du script refusait l'appel entier, aucun projet ne déclarait encore les clés
    (PR ikoro-labs/forge#438).
  - `ticket_graph.py check` relève les chaînes de plus de 3 tickets (`CHAIN`) et les cycles (`CYCLE`), et sort en 1 tant
    que le design donné par `--design` ne justifie pas chaque chaîne (ikoro-labs/forge#409, PR ikoro-labs/forge#438).
- Skills :
  - `forge:feature-design` lit le seuil de coupe dans la clé libre `ticket-size-max`, écrit `Taille estimée : <n> lignes
    lisibles` sur chaque ticket et chaque partie (PR ikoro-labs/forge#435), pose les étiquettes de zone et passe le
    design à `check`, qui demande une ligne `Chaîne justifiée` dans sa section 7.
  - `forge:feature-build` pose sur chaque PR d'un coder les zones de ses fichiers réels.
  - `forge:qc` prend, avant tout relevé, le tour de relecture du projet : une autre session y attend son tour. Aucune
    borne n'est écrite : une session vivante qui oublie de le libérer bloque les relectures des autres jusqu'à sa fin.
- Tests : la suite compte 3254 tests sous Linux, 3248 passés et 6 ignorés (mesuré le 2026-11-29 sur cette PR, tête
  `a8f8cb7` plus la version et le journal). Windows n'est pas lancé par la CI.
- Gestes humains :
  - **Un projet sans la clé `ticket-size-max` perd la coupe à 1 000 lignes** que la 1.25.0 lui donnait sans clé
    (ikoro-labs/forge#384) : la coupe y est « sans objet (clé `ticket-size-max` absente) ». Ce relâchement est voulu :
    aucune clé ne prend de valeur par défaut. Pour la garder, le projet écrit `ticket-size-max` à `1000` dans son
    `docs/agents/usine.md`, clé libre qu'une PR ordinaire change. Ce dépôt ne la déclare pas.
  - Pour allumer le répartiteur, l'humain écrit `dispatch-command`, `dispatch-relaunch-cap` et `agent-slots` dans
    `docs/agents/usine-gardes.md` (chemin protégé), le projet écrit `dispatch-tick`, et un minuteur du poste lance
    `dispatch.py tick <projet>`, jamais avant la fin de la passe précédente (`docs/usine-autonome.md`).
- Resté dehors :
  - Pas essayés : un vrai `claude`, un vrai `gh`, Windows. Le répartiteur a tourné sous Linux avec un faux `gh` et un
    faux agent ; aucune étiquette `zone:` n'a été posée sur un vrai dépôt, et `check` n'a lu aucun vrai dépôt.
  - Limites connues : un tick tué entre le lancement et l'écriture du pid laisse partir un second agent ; deux ticks qui
    se chevauchent peuvent lire la même zone libre.
  - ikoro-labs/forge#402, ikoro-labs/forge#410 et ikoro-labs/forge#411, derniers tickets de F-0003, ne sont pas livrés.
  - Rien de cette version n'a été vu en marche sur un projet consommateur ; l'essai de bout en bout passe sur `a8f8cb7`,
    tête de `main`, le 2026-11-29.

### Objectifs de service

État de chaque objectif au 2026-11-29.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 99 % | 30 j | 69.14 % | 0 % sur 1 % | épuisé |
| `lead-time p90` | <= 1 h | 30 j | 542.2 h | 0 h sur 1 h | épuisé |
| `release-lag p90` | <= 1 h | 30 j | 30.8 h | 0 h sur 1 h | épuisé |
| `escaped-defects` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `change-failure` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `human-touch` | <= 1 % | 30 j | 31.02 % | 0 % sur 1 % | épuisé |
| `main-green` | >= 100 % | 30 j | 96.86 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 99 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-29.

## [1.26.0] - 2026-11-29

La première partie de F-0003 (l'usine autonome) : l'identité GitHub des agents, les collections de l'humain
protégées, la question d'une session longue reprise à la fin de son tour, le relais qui réessaie, et l'agent
épinglé à un ticket. Version mineure : des clés et des hooks nouveaux, comme la 1.25.0 pour sa clé protégée ; sans
les clés, rien ne change, sauf `question_stop`, que la clé `question-default-delay` déjà déclarée allume.
Déclencheur de la clé `release-trigger` atteint (22 fusions en attente pour 1 demandée, mesuré le 2026-11-28 sur
`53b8a50`).

- Hooks :
  - `guard_git` refuse une écriture GitHub sans jeton d'installation (`ghs_`) quand les clés protégées
    `agent-token-command` et `agent-login` sont déclarées ; un groupe `gh` inconnu de ses tables est fermé par
    défaut (ikoro-labs/forge#401, PR ikoro-labs/forge#418). `agent_identity.agent_env` construit l'environnement
    d'un agent : le jeton d'installation seul, l'identité git de l'application et un `CLAUDE_ENV_FILE` qui
    renouvelle le jeton avant chaque commande `Bash` (PR ikoro-labs/forge#430) ; personne ne l'appelle encore.
  - `guard_human_data` refuse à un agent d'écrire dans les collections de la clé protégée `human-collections`
    (ikoro-labs/forge#400, PR ikoro-labs/forge#423).
  - `question_stop` (Stop) retient une session qui a posé `ready-for-human` ou `needs-info`, puis bloque l'arrêt à
    l'échéance de `question-default-delay` avec la consigne (ikoro-labs/forge#404, PR ikoro-labs/forge#420). Il
    compte ses propres blocages depuis le dernier message de l'humain (8 au plus) et laisse passer l'arrêt quand une
    tâche de fond tourne (PR ikoro-labs/forge#429).
  - Le décompte des sessions vivantes laisse de côté une session de la clé libre `ignored-session` qui tient un
    verrou vivant (ikoro-labs/forge#403, PR ikoro-labs/forge#416) ; un relais refusé en code 6 réessaie jusqu'à la
    borne de `CLAUDE_HANDOFF_RETRY_MINUTES` (PR ikoro-labs/forge#425).
- Skills : `forge:feature-build F-NNNN --ticket <n>` mène un seul ticket jusqu'à la fusion ou au verdict de sa PR
  (ikoro-labs/forge#406, PR ikoro-labs/forge#426). `question_delay.py route --apply` rend `ready-for-agent` à un
  ticket qui attendait une réponse.
- Scripts : `factory_slo.py baseline` relève la ligne de base avant le répartiteur (ikoro-labs/forge#405, PR
  ikoro-labs/forge#421) ; `factory_slo.py report` gagne la ligne `agent-identity` (ikoro-labs/forge#430).
- Tests : la suite passe à 3003 tests sous Linux, 6 ignorés (mesuré le 2026-11-29 sur cette PR, tête
  `53b8a50` plus la version et le journal).
- Gestes humains : `agent-token-command`, `agent-login` et `human-collections` s'écrivent dans
  `docs/agents/usine-gardes.md`, chemin protégé, par l'humain. Les deux premières ensemble, et seulement une fois
  cette version installée : avec elles, une écriture GitHub sans jeton `ghs_` est refusée. Sur ce dépôt,
  `plugins/forge/hooks/usine.py` devient un chemin protégé (PR ikoro-labs/forge#412).
- Resté dehors : le répartiteur (ikoro-labs/forge#407, ikoro-labs/forge#408), qui écrira les verrous et appellera
  `agent_env` ; jusque-là aucune session n'est ignorée. L'attente de `question_stop` (12 minutes au plus, où les
  messages peuvent s'empiler) reste telle quelle, en attente d'un choix de l'humain (ikoro-labs/forge#404).
  `CLAUDE_ENV_FILE` a été essayé sur une session de trois commandes avec un faux jeton, sous bash ; une heure, un
  vrai jeton, un push et zsh ne l'ont pas été. Rien de cette version n'a été vu en marche sur un projet
  consommateur ; l'essai de bout en bout passe sur `53b8a50`, tête de `main`, le 2026-11-28.

### Objectifs de service

État de chaque objectif au 2026-11-28.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 99 % | 30 j | 68.1 % | 0 % sur 1 % | épuisé |
| `lead-time p90` | <= 1 h | 30 j | 542.2 h | 0 h sur 1 h | épuisé |
| `release-lag p90` | <= 1 h | 30 j | 32.2 h | 0 h sur 1 h | épuisé |
| `escaped-defects` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `change-failure` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `human-touch` | <= 1 % | 30 j | 32.02 % | 0 % sur 1 % | épuisé |
| `main-green` | >= 100 % | 30 j | 96.86 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 99 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-28.

## [1.25.0] - 2026-11-28

Le plafond de PR d'un ticket laisse dehors les petites PR, et le design d'une feature estime la taille de chaque
ticket à la coupe. Version mineure : une clé protégée nouvelle (`ticket-pr-cap-small`), comme la 1.24.0 pour ses
clés libres. Déclencheur de la clé `release-trigger` atteint (4 fusions en attente pour 1 demandée, mesuré le
2026-11-28 sur `ccf8cfb`).

- Hooks : la clé protégée `ticket-pr-cap-small` (un nombre entier de lignes, au-dessus de 0) laisse hors du compte
  de `guard_pr_cap` toute PR dont le diff change moins de lignes que ce nombre, ouverte ou fusionnée ; `usine.py`
  la range parmi les clés de `docs/agents/usine-gardes.md`. Sans la clé, « sans objet (clé `ticket-pr-cap-small`
  absente) » : chaque PR compte ; une valeur illisible, une clé répétée ou une PR dont la taille ne se lit pas
  ferment le compte (ikoro-labs/forge#381, PR ikoro-labs/forge#384).
- Skills : `forge:feature-design` estime la taille de chaque ticket en lignes lisibles et coupe en parties
  (`Refs #n`) un ticket de plus de 1 000 lignes ; un ticket déjà commencé garde ses règles (ikoro-labs/forge#384).
- Tests : la suite passe à 2772 tests sous Linux, 6 ignorés (mesuré le 2026-11-28 sur cette PR, tête `ccf8cfb`
  plus la version et le journal).
- Gestes humains : ce dépôt déclare `ticket-pr-cap` à 6 et `ticket-pr-cap-small` à 50 dans
  `docs/agents/usine-gardes.md`. Un projet qui veut la clé l'écrit dans le sien, chemin protégé : l'humain fusionne.
- Resté dehors : le cadrage de F-0003 (ikoro-labs/forge#387, ikoro-labs/forge#388) n'est qu'un document, rien du
  plugin. Rien de cette version n'a été vu en marche sur un projet consommateur ; l'essai de bout en bout passe sur
  `ccf8cfb`, tête de `main`, le 2026-11-28.

### Objectifs de service

État de chaque objectif au 2026-11-28.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 99 % | 30 j | 66.19 % | 0 % sur 1 % | épuisé |
| `lead-time p90` | <= 1 h | 30 j | 544.1 h | 0 h sur 1 h | épuisé |
| `release-lag p90` | <= 1 h | 30 j | 36.3 h | 0 h sur 1 h | épuisé |
| `escaped-defects` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `change-failure` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `human-touch` | <= 1 % | 30 j | 31.07 % | 0 % sur 1 % | épuisé |
| `main-green` | >= 100 % | 30 j | 96.86 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 99 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-28.

## [1.24.0] - 2026-11-28

Un ticket qui accélère l'usine passe devant la file, et le délai par défaut d'une question se dit aussi en
minutes. Version mineure : deux clés libres nouvelles ou élargies (`speed-label`, `question-default-delay` en
`<n> min`), comme la 1.23.0 pour un script et un refus nouveaux. Déclencheur de la clé `release-trigger` atteint
(5 fusions en attente pour 1 demandée, mesuré le 2026-11-28 sur `c2912c1`).

- Hooks : la clé libre `speed-label` nomme une étiquette ; `sla.order` range un ticket qui la porte après `sev1`
  et avant `sev2`, et `factory_slo.py queue` suit cet ordre. Sans la clé, « sans objet (clé `speed-label`
  absente) », l'ordre ne change pas ; une clé répétée fait échouer `queue` (ikoro-labs/forge#377, PR
  ikoro-labs/forge#379).
- Skills : `forge:feature-build`, `forge:qc` et `forge:incident` posent l'étiquette de `speed-label` quand le but
  d'un ticket est le délai de l'usine (ikoro-labs/forge#379). `question_delay.py` lit `question-default-delay` en
  `<n> min` à côté de `h` et `j`, et `forge:feature-build` lance `due` avant chaque coder et après chaque fusion ;
  `sla` et `release-trigger` gardent les heures et les jours (ikoro-labs/forge#380, PR ikoro-labs/forge#382).
- Tests : le job `tests (windows-latest)` est gelé : il reste un contexte obligatoire, mais ne tourne qu'à la
  main (`workflow_dispatch`), et un job sauté par son `if` passe le contrôle requis (ikoro-labs/forge#376, PR
  ikoro-labs/forge#378). La suite passe à 2758 tests sous Linux, 6 ignorés (mesuré le 2026-11-28 sur cette PR, tête `c2912c1` plus la
  version et le journal).
- Gestes humains : ce dépôt déclare `speed-label` à `factory-speed` et `question-default-delay` à `10 min`. Un
  projet qui veut l'un ou l'autre l'écrit dans son `docs/agents/usine.md`. Sur ce dépôt, les tests Windows ne
  tournent plus qu'à la main (`gh workflow run tests.yml --ref <branche>`) ; le code reste compatible Windows.
- Resté dehors : le plafond de PR qui laisse dehors les petites PR (ikoro-labs/forge#381, PR ikoro-labs/forge#384)
  attend la fusion de l'humain, chemins protégés. Rien de cette version n'a été vu en marche sur un projet
  consommateur ; l'essai de bout en bout passe sur `c2912c1`, tête de `main`, le 2026-11-28.

### Objectifs de service

État de chaque objectif au 2026-11-28.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 99 % | 30 j | 65.93 % | 0 % sur 1 % | épuisé |
| `lead-time p90` | <= 1 h | 30 j | 544.1 h | 0 h sur 1 h | épuisé |
| `release-lag p90` | <= 1 h | 30 j | 36.8 h | 0 h sur 1 h | épuisé |
| `escaped-defects` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `change-failure` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `human-touch` | <= 1 % | 30 j | 30.64 % | 0 % sur 1 % | épuisé |
| `main-green` | >= 100 % | 30 j | 96.86 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 99 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-28.

## [1.23.1] - 2026-11-28

Ce dépôt range ses clés protégées dans `docs/agents/usine-gardes.md`, et `docs/agents/usine.md` redevient un
fichier qu'une PR ordinaire change. Version corrective : côté plugin, seule une phrase du gabarit `usine.md`
change. Déclencheur de la clé `release-trigger` atteint (2 fusions en attente pour 1 demandée, mesuré le
2026-11-28 sur `6572e1a`).

- Skills : le gabarit `usine.md` dit que la clé `e2e-run-limits` borne l'agent comme `run-limits`, et qu'un
  projet l'écrit dans `docs/agents/usine-gardes.md` avec les autres clés protégées (ikoro-labs/forge#345, PR
  ikoro-labs/forge#372).
- Tests : les onze clés protégées que ce dépôt déclare sont lues dans le fichier de gardes, et `protected-path`
  comme `.github/CODEOWNERS` le nomment à la place de `usine.md` (`tests/test_usine_gardes_repo.py`,
  `tests/test_usine_gardes_docs.py`, ikoro-labs/forge#372). La suite passe à 2734 tests sous Linux, 6 ignorés (mesuré le 2026-11-28 sur
  cette PR, tête `6572e1a` plus la version et le journal).
- Gestes humains : sur ce dépôt, changer une clé protégée passe par `docs/agents/usine-gardes.md`, que l'humain
  approuve sous le compte propriétaire de `.github/CODEOWNERS` avant de fusionner ; `usine.md` ne l'exige plus.
  Rien ne change pour un projet consommateur.
- Resté dehors : rien de cette version n'a été vu en marche sur un projet consommateur ; l'essai de bout en bout
  passe sur `6572e1a`, tête de `main`, le 2026-11-28.

### Objectifs de service

État de chaque objectif au 2026-11-28.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 99 % | 30 j | 65.35 % | 0 % sur 1 % | épuisé |
| `lead-time p90` | <= 1 h | 30 j | 544.1 h | 0 h sur 1 h | épuisé |
| `release-lag p90` | <= 1 h | 30 j | 36.8 h | 0 h sur 1 h | épuisé |
| `escaped-defects` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `change-failure` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `human-touch` | <= 1 % | 30 j | 30.91 % | 0 % sur 1 % | épuisé |
| `main-green` | >= 100 % | 30 j | 96.79 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 99 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-27.

## [1.23.0] - 2026-11-27

Les scripts et la porte de revue lisent aussi les clés protégées de `docs/agents/usine-gardes.md`, par le chargeur
des hooks. Version mineure : un script nouveau (`usine_base.py`) et un refus nouveau quand git ne sait pas lire le
fichier de gardes ; les PR d'entretien de l'usine sortent du plafond de PR d'un ticket. Déclencheur de la clé
`release-trigger` atteint (3 fusions en attente pour 1 demandée, mesuré le 2026-11-27 sur `7653cd4`).

- Hooks : `usine.read_config` réunit les clés libres de `usine.md` et les clés protégées du fichier de gardes sur
  `origin/main` ; quatorze scripts (`bounded_run.py`, `never_weaken.py`, `e2e_trial.py`, `stack_check.py` et les
  autres) le prennent. Quand git ne sait pas lire le fichier (ni dépôt, ni `origin/main`, un objet illisible), un
  script sans `--usine` refuse en code 2, la raison nommant le fichier, au lieu de lire `usine.md` seul
  (ikoro-labs/forge#345, étape 1 de la partie 2, PR ikoro-labs/forge#365).
- Hooks : la clé protégée `ticket-pr-cap-exempt` liste un `type(scope)` par ligne ; `guard_pr_cap` laisse hors du
  compte d'un ticket toute PR dont le titre commence par l'un d'eux (une épingle, une version publiée), et
  `SENSITIVE_KEYS` passe à vingt-trois clés. Sans la clé, toutes les PR comptent (ikoro-labs/forge#314, PR
  ikoro-labs/forge#366).
- Agents : `forge:qc-gate` fabrique la configuration de la base par `usine_base.py`, qui réunit
  `docs/agents/usine.md` et `docs/agents/usine-gardes.md` de la base ; un fichier de gardes illisible rend la
  sonde 10 `FAIL` et la sonde qui lit les bornes `NOT RUN`, jamais `PASS`. `never_weaken.py` rend une ligne par
  fichier de configuration (ikoro-labs/forge#365).
- Agents : `forge:coder` ne compte pas une PR d'entretien et n'y cite aucun ticket ; `forge:qc-conf` refuse en
  `BLOCKER`, règle `F-25`, un titre de la clé `ticket-pr-cap-exempt` sur un diff qui n'est pas de l'entretien de
  l'usine (ikoro-labs/forge#366).
- Skills : le gabarit `usine.md` compte vingt-trois clés qui bornent l'agent, `e2e-run-limits` (désormais protégée,
  ikoro-labs/forge#365) et `ticket-pr-cap-exempt` (ikoro-labs/forge#366) comprises.
- Tests : la suite passe à 2720 tests sous Linux, 6 ignorés (mesuré le 2026-11-27 sur cette PR, tête `7653cd4` plus la version et le journal) ; les lecteurs du fichier de gardes ont leurs tests (`tests/test_usine_read_config.py`, `tests/test_usine_readers_guard_file.py`, `tests/test_usine_base.py`, ikoro-labs/forge#365), et la clé `ticket-pr-cap-exempt` les siens (`tests/test_guard_pr_cap.py`, ikoro-labs/forge#366).
- Gestes humains : un projet qui monte son épingle sur cette version et lance un script du plugin hors d'un
  dépôt, ou dans une copie sans `origin/main` (un checkout de CI peu profond), le voit refuser en code 2 : il
  récupère `origin/main` ou passe `--usine`. La clé `e2e-run-limits` se lit dans le fichier de gardes quand il
  existe.
- Resté dehors : déplacer les clés protégées de ce dépôt dans `docs/agents/usine-gardes.md` (suite de
  ikoro-labs/forge#345). Rien de cette version n'a été vu en marche sur
  un projet consommateur ; l'essai de bout en bout passe sur `b911894`, tête de `main`, le 2026-11-27.

### Objectifs de service

État de chaque objectif au 2026-11-27.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 99 % | 30 j | 65.04 % | 0 % sur 1 % | épuisé |
| `lead-time p90` | <= 1 h | 30 j | 544.1 h | 0 h sur 1 h | épuisé |
| `release-lag p90` | <= 1 h | 30 j | 32.2 h | 0 h sur 1 h | épuisé |
| `escaped-defects` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `change-failure` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `human-touch` | <= 1 % | 30 j | 28.57 % | 0 % sur 1 % | épuisé |
| `main-green` | >= 100 % | 30 j | 96.71 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 99 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-25.

## [1.22.0] - 2026-11-25

La base de règles de code de F-0002 entre dans l'usine : un refus d'écriture par la clé `lint-on-write`, la liste
des dépendances directes qu'une PR ajoute (clé `stack`), la sonde de la clé `architecture-check`, les constats
récurrents du juge et le type `raised-entry` de `never-weaken`. Les clés qui bornent l'agent se lisent aussi
dans `docs/agents/usine-gardes.md`. Version mineure : des clés et des sondes nouvelles. Déclencheur de la clé
`release-trigger` atteint (27 fusions en attente pour 1 demandée, mesuré le 2026-11-25 sur `4fa6a36`).

- Hooks : `after_write` n'a plus qu'un exécuteur par clé ; la clé `lint-on-write` refuse une écriture dont la
  commande de lint échoue et relaie la fin de la sortie de l'outil ; ces refus entrent dans le journal des
  refus, et `guard-refusals` ne compte plus que `guard_git`, `guard_coder` et `guard_readonly`
  (ikoro-labs/forge#305, #307, #310).
- Hooks : les clés qui bornent l'agent (`agent-autonomy`, `protected-path`, `never-weaken`, `ticket-pr-cap` et
  les autres de la liste du chargeur) se lisent dans `docs/agents/usine-gardes.md` sur `origin/main` ; une telle
  clé restée dans `usine.md` est écartée et signalée ; sans le fichier, `usine.md` reste lu, avec un avis
  (ikoro-labs/forge#345, partie 1).
- Hooks : une feature publie au plus 12 tickets, non plus 15 (ikoro-labs/forge#329).
- Hooks : `pin_sync.py` met l'installation d'un projet à la version de son épingle, et `pin_notice.py` avertit
  quand elle est en retard ; le hook de début de session lance `claude plugin list` et `git show`, délai porté à
  30 s (ikoro-labs/forge#333).
- Agents : la sonde 16 de `forge:qc-gate` lance `stack_check.py` (dépendances directes ajoutées à un verrou,
  comparées au fichier de la clé `stack`), avec un `BLOCKER` de `forge:qc-conf` pour une dépendance hors liste ;
  la sonde 17 rend `PASS`, `FAIL` ou `NOT RUN` pour la clé `architecture-check`, règle `BLOCKER` F-15 ; la sonde
  14 rejoue la clé optionnelle `ci-replay-light` sur les commits d'avant la tête (ikoro-labs/forge#306, #308,
  #311, #331).
- Agents : le type `raised-entry` de `never-weaken` refuse un fichier de référence qui gagne une clé ou en
  relève le compte (ikoro-labs/forge#309).
- Skills : `forge:qc` lance `recurring_findings.py` après un verdict : un constat cité par au moins N PR
  distinctes sur la fenêtre de la clé `recurring-finding` est listé dans un seul commentaire
  (ikoro-labs/forge#312). La réponse de session gagne la colonne `Merged PRs` dans son tableau `Features`
  (ikoro-labs/forge#335).
- Skills : le gabarit `usine.md` porte une ligne `lint-on-write` pour ruff (complexité 10, paramètres 5,
  imbrication 5), et la page `docs/regles-de-code.md` nomme chaque clé de la base de règles
  (ikoro-labs/forge#313).
- Skills : `forge:feature-accept` et `forge:release` peuvent être lancés par le modèle ; ils lisent d'abord
  `autonomie.md` : sans `agent-autonomy` à `on`, ils n'écrivent rien et rendent la commande à l'humain. Une
  acceptation par le modèle ajoute `accepte_via: agent-autonomy` (ikoro-labs/forge#355, #360).
- Skills : l'essai de bout en bout du skill `release` borne son lancement par la clé facultative
  `e2e-run-limits` (`<Mo> | <secondes>`) avant `run-limits` ; un `--projet`, `--usine` ou `--plugin` relatif
  est résolu avant le lancement (ikoro-labs/forge#359, #362).
- Tests : la suite passe à 2657 tests sous Linux, 7 ignorés (mesuré le 2026-11-25 sur `e155ccb`, qui ne
  change que `docs/agents/usine.md` sur `31a0cfa`, tête de `main`). `tests/test_usine_keys_classified.py` classe `architecture-check` et `recurring-finding` parmi les clés
  libres, ce qui a remis `main` au vert (ikoro-labs/forge#345).
- Gestes humains : un projet qui monte son épingle sur cette version voit la colonne `Merged PRs` exigée par le
  garde de la réponse de session ; un design de 13 tickets ou plus est refusé. Les clés `stack`, `lint-on-write`,
  `architecture-check`, `recurring-finding`, `ci-replay-light` et `e2e-run-limits` sont facultatives : sans
  elles, « sans objet ». Sous `agent-autonomy` à `on`, le modèle accepte une étape et publie une version.
  Sans `docs/agents/usine-gardes.md`, rien ne change hors l'avis ; déplacer les clés dans ce fichier est la
  partie 2 de ikoro-labs/forge#345, après la montée de l'épingle.
- Resté dehors : `bounded_run.py`, `never_weaken.py` et `e2e_trial.py` lisent encore les clés sensibles par
  `usine.parse`, sans le chargeur (avant la partie 2 de #345). La ligne ruff du gabarit refuserait 88 fonctions
  de forge : jamais essayée sur un projet consommateur. Rien de F-0002 n'a été vu en marche sur un projet.
  L'essai de bout en bout passe sur `4fa6a36`, tête de `main`, avec la clé `e2e-run-limits` à 1800 s (le
  2026-11-25 ; à 300 s, il échouait au lancement).

### Objectifs de service

État de chaque objectif au 2026-11-25.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 99 % | 30 j | 66.37 % | 0 % sur 1 % | épuisé |
| `lead-time p90` | <= 1 h | 30 j | 544.1 h | 0 h sur 1 h | épuisé |
| `release-lag p90` | <= 1 h | 30 j | 30.8 h | 0 h sur 1 h | épuisé |
| `escaped-defects` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `change-failure` | <= 1 % | 30 j | 0 % | 1 % sur 1 % | tenu |
| `human-touch` | <= 1 % | 30 j | 28.67 % | 0 % sur 1 % | épuisé |
| `main-green` | >= 100 % | 30 j | 96.53 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 99 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-23.

## [1.21.0] - 2026-11-23

Le garde `guard_git` tient la fusion et le tag tant que la clé `agent-autonomy` n'est pas `on` sur `origin/main`, et un
ticket commencé avant le jour de `ticket-pr-cap-since` admet une seule dernière PR. Version mineure, publiée à la
demande de l'humain du 2026-11-23 : le déclencheur de la clé `release-trigger` n'était pas atteint (3 fusions pour 5
demandées, la plus ancienne depuis 2 h pour 2 j), et il ne borne pas ce geste.

- Hooks : `guard_git` lit la clé `agent-autonomy` : sans une ligne `on` dans `origin/main` (jamais dans l'arbre de
  travail), il refuse la fusion et le tag. Sont tenus : `git tag` qui écrit, l'envoi d'un tag, `git push <remote> <nom>`
  quand `<nom>` est un tag du dépôt (il échoue fermé ; l'envoi d'une branche n'est pas tenu) et `gh release create`.
  `docs/agents/usine.md` devient un chemin protégé, par une ligne de `.github/CODEOWNERS`. Porte `one-way`
  (ikoro-labs/forge#280).
- Hooks : `guard_pr_cap.py` dit, en comptant les PR d'un ticket, si le ticket a au moins une PR (ouverte ou
  fusionnée) créée avant le jour de `ticket-pr-cap-since` ; pour un tel ticket la limite des PR créées depuis ce
  jour est de 1 (une constante du garde, aucune clé nouvelle) au lieu de `ticket-pr-cap`, et le refus dit que le
  ticket était déjà commencé. Les PR d'avant ce jour restent hors du compte, une PR fermée sans fusion ne
  commence pas un ticket, et l'étiquette `pr-cap-raised` relève toujours la limite à 6 (ikoro-labs/forge#314).
- Agents : `coder` prévoit, pour un ticket déjà commencé, cette dernière PR et non le plafond, dès sa première
  lecture (ikoro-labs/forge#314).
- Tests : la suite passe à 2416 tests sous Linux, 6 ignorés (mesuré le 2026-11-23 sur la branche de version). `tests/test_guard_pr_cap.py` couvre la dernière PR, sous Linux et sous Windows, avec `HOME` et
  `USERPROFILE` isolés ; deux tests de la clé de date attendaient le plafond pour un ticket commencé avant le jour
  et suivent la règle nouvelle (ikoro-labs/forge#314).
- Gestes humains : un projet consommateur qui monte son épingle sur cette version doit avoir une ligne
  `agent-autonomy : on` dans `docs/agents/usine.md` de son `origin/main`, sinon la fusion et le tag sont refusés à
  ses agents ; la clé est celle de l'humain, que l'agent ne pose pas (ikoro-labs/forge#280). Pour la clé
  `ticket-pr-cap-since` : aucun geste pour un projet qui ne l'a pas, où « sans objet (clé `ticket-pr-cap-since`
  absente) » et rien ne change ; un projet qui la déclare voit un ticket commencé avant ce jour limité à une
  dernière PR au lieu du plafond (ikoro-labs/forge#314).
- Resté dehors : une clé pour la limite de la dernière PR (une constante, décision de l'humain du 2026-11-23) et une
  phrase de `skills/feature-build/SKILL.md` (lignes 231 à 234) qui dit encore « au plus `ticket-pr-cap` » pour un
  ticket commencé. Rien n'a été essayé dans une vraie session, sous Windows ni avec un vrai serveur MCP.
  L'essai de bout en bout n'a pas été lancé : sans objet (clé `e2e-command` absente).

### Objectifs de service

État de chaque objectif au 2026-11-23.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 80 % | 30 j | 60.95 % | 0 % sur 20 % | épuisé |
| `lead-time p90` | <= 24 h | 30 j | 544.1 h | 0 h sur 24 h | épuisé |
| `release-lag p90` | <= 24 h | 30 j | 461.8 h | 0 h sur 24 h | épuisé |
| `escaped-defects` | <= 10 % | 30 j | 0.71 % | 9.29 % sur 10 % | tenu |
| `change-failure` | <= 10 % | 30 j | 0.71 % | 9.29 % sur 10 % | tenu |
| `human-touch` | <= 10 % | 30 j | 27.46 % | 0 % sur 10 % | épuisé |
| `main-green` | >= 100 % | 30 j | 97.5 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 95 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-23.

## [1.20.0] - 2026-11-23

Le juge sait si un paquet qu'une PR ajoute à un fichier de verrou existe et n'est pas tout neuf, un agent peut
supprimer une branche locale couverte par un paquet de sauvetage vérifié, et un ticket ne reçoit plus plus de
`ticket-pr-cap` PR. Version mineure : des clés nouvelles (`lockfile`, `dependency-min-age`, `ticket-pr-cap`,
`ticket-pr-cap-since`, `pr-cap-raiser`), une sonde nouvelle de `forge:qc-gate` et un hook nouveau.

- Agents : la sonde 15 de `forge:qc-gate` lance `scripts/lockfile_age.py` et liste chaque paquet qu'une PR ajoute
  à un fichier de verrou de la clé `lockfile`, avec ses dates sur PyPI ou npm. `forge:qc-conf` tient un paquet
  `YOUNG` (plus jeune que la clé `dependency-min-age`) ou `NOT FOUND` pour un `BLOCKER` (règle F-27 de `socle.md`) ;
  un registre muet rend `NOT RUN`, jamais `PASS` ; sans les clés, « sans objet » (ikoro-labs/forge#294).
- Hooks : `guard_git` autorise `git branch -D` sur une branche locale quand un paquet du dossier de la clé
  `rescue-bundle-dir` passe `git bundle verify`, se déballe et tient chaque commit qu'aucune référence distante ne
  tient ; le `-D` doit être seul dans sa commande, sinon le refus reste et donne la commande à lancer
  (ikoro-labs/forge#289). Deux phrases que ce changement rendait fausses sont corrigées (ikoro-labs/forge#290).
- Hooks : `guard_pr_cap.py` et `hooks.json` refusent une PR dont le corps cite `Closes #n` ou `Refs #n` quand le
  ticket a déjà `ticket-pr-cap` PR, ouvertes ou fusionnées ; l'étiquette `pr-cap-raised`, posée par un compte de
  la clé `pr-cap-raiser`, relève le plafond à 6 ; le garde lit les formes de citation de `guard_git`
  (`Closes: #n`, `owner/repo#n`, `Fixes`, `Resolves`, `Refs #n, #m`) et l'édition d'une PR par le point d'entrée `issues/<n>` (PATCH `gh api`, `gh issue edit`, outils d'édition de ticket
  d'un serveur MCP GitHub, `curl`) ;
  il échoue fermé (ikoro-labs/forge#314).
- Agents : `coder` prévoit au plus le plafond de PR dès sa première lecture et rend `BLOCKED` à la quatrième
  (ikoro-labs/forge#314).
- Skills : `feature-build` écrit le plafond dans le brief de chaque coder, commente le ticket et pose
  `needs-your-attention` sur un `BLOCKED` du plafond (ikoro-labs/forge#314).
- Tests : `tests/test_guard_pr_cap.py`, sous Linux et sous Windows, avec `HOME` et `USERPROFILE` isolés
  (ikoro-labs/forge#314). La suite passe à 2343 tests sous Linux, 6 ignorés (mesuré le 2026-11-23 sur `6520e60`).
- Dépôt, hors plugin : la feature F-0002 (règles de code figées au cadrage) a son idée, son brainstorm, son cadrage,
  sa spec et son design, que l'humain accepte dans des PR à part ; l'épingle de l'usine de ce dépôt est à 1.19.0
  (ikoro-labs/forge#287) et la doc de la version qui fusionne et publie est nommée (ikoro-labs/forge#288).
- Gestes humains : un projet qui veut le plafond déclare `ticket-pr-cap` (le gabarit `templates/usine.md` la
  documente) ; sans la clé, le garde ne lit rien. Un projet qui veut pouvoir le relever déclare aussi
  `pr-cap-raiser`, des comptes dont l'agent n'a aucun jeton (clé nouvelle, sans valeur par défaut) ; sans elle,
  « sans objet (clé `pr-cap-raiser` absente) » et personne ne relève le plafond. Un projet qui introduit le
  plafond alors que des tickets l'ont déjà dépassé déclare `ticket-pr-cap-since` (`AAAA-MM-JJ`, clé nouvelle, sans
  date par défaut) : seules les PR créées ce jour-là ou après comptent, d'après leur `createdAt` ; sans elle,
  « sans objet (clé `ticket-pr-cap-since` absente) » et toutes les PR comptent (ikoro-labs/forge#314).
  Un projet qui veut le contrôle de l'âge des dépendances déclare `lockfile` et `dependency-min-age` ; un projet qui
  veut que ses agents suppriment les branches sauvegardées déclare `rescue-bundle-dir`. Sans ces clés, rien ne change.
- Resté dehors : la taille d'une PR (une décision du projet) et les autres exigences de F-0002 (clé `stack`,
  `lint-on-write`, `architecture-check`, type `raised-entry`), qui attendent leurs tickets. Rien n'a été essayé dans
  une vraie session ni sous Windows ; le plafond n'agit sur un projet qu'une fois son épingle montée sur ce tag.
  L'essai de bout en bout n'a pas été lancé (clés `e2e-repo`, `e2e-command` et `e2e-budget-usd` absentes).

### Objectifs de service

État de chaque objectif au 2026-11-23.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 80 % | 30 j | 61.17 % | 0 % sur 20 % | épuisé |
| `lead-time p90` | <= 24 h | 30 j | 544.1 h | 0 h sur 24 h | épuisé |
| `release-lag p90` | <= 24 h | 30 j | 462.2 h | 0 h sur 24 h | épuisé |
| `escaped-defects` | <= 10 % | 30 j | 0.74 % | 9.26 % sur 10 % | tenu |
| `change-failure` | <= 10 % | 30 j | 0.74 % | 9.26 % sur 10 % | tenu |
| `human-touch` | <= 10 % | 30 j | 25.9 % | 0 % sur 10 % | épuisé |
| `main-green` | >= 100 % | 30 j | 97.41 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 95 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-22.

## [1.19.0] - 2026-11-22

Un projet consommateur apprend qu'une version plus récente existe, la clé `agent-autonomy` ouvre la fusion et la
publication par l'agent, et cinq agents de jugement passent à Sonnet. Version mineure : une clé nouvelle,
`pin-bump`, et un hook nouveau.

- Hooks : `pin_notice.py` et `hooks.json` ajoutent un hook SessionStart qui dit à un projet consommateur qu'un tag
  plus récent existe quand la clé `pin-bump` vaut `auto` (ikoro-labs/forge#283).
- Hooks : `guard_infra` refuse un texte que bash ne peut pas découper, au lieu de demander
  (ikoro-labs/forge#277).
- Agents : le coder lance `docker run --rm`, arrête ses conteneurs et ne lance jamais `docker rm`
  (ikoro-labs/forge#273).
- Agents : `qc-conf`, `staff-engineer`, `product-owner`, `review-judge` et `review-recheck` passent d'Opus à
  Sonnet (ikoro-labs/forge#284).
- Skills : `qc` et `release` lisent la clé `agent-autonomy` ; sans elle, `qc` ne fusionne pas et `release`
  n'ouvre que la PR de version. Les SLO et le budget d'erreur sont cités dans la PR de version, ils ne la bloquent
  plus. Le gabarit `templates/usine.md` et `autonomie.md` décrivent la clé (ikoro-labs/forge#285, partie de
  ikoro-labs/forge#280).
- Dépôt, hors plugin : l'épingle déléguée à l'agent (ikoro-labs/forge#282), `release-trigger` déclaré
  (ikoro-labs/forge#279), `agent-autonomy` à `on` (ikoro-labs/forge#274), l'épingle montée à 1.18.0
  (ikoro-labs/forge#275) et la doc de l'épingle d'un projet consommateur (ikoro-labs/forge#285).
- Gestes humains : un projet qui veut le rappel de version déclare `pin-bump` ; sans la clé, le hook reste muet.
- Resté dehors : le chemin à distance des gestes réservés (ikoro-labs/forge#280, question posée à l'humain) et la
  clé `agent-autonomy` dans les autres projets de l'usine. Rien n'a été essayé dans une vraie session ni sous
  Windows ; l'essai de bout en bout est sans objet ici (clé `e2e-repo` absente).

### Objectifs de service

État de chaque objectif au 2026-11-22.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 80 % | 30 j | 64.6 % | 0 % sur 20 % | épuisé |
| `lead-time p90` | <= 24 h | 30 j | 534.3 h | 0 h sur 24 h | épuisé |
| `release-lag p90` | <= 24 h | 30 j | 493.2 h | 0 h sur 24 h | épuisé |
| `escaped-defects` | <= 10 % | 30 j | 0.7 % | 9.3 % sur 10 % | tenu |
| `change-failure` | <= 10 % | 30 j | 0.7 % | 9.3 % sur 10 % | tenu |
| `human-touch` | <= 10 % | 30 j | 26.03 % | 0 % sur 10 % | épuisé |
| `main-green` | >= 100 % | 30 j | 96.97 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 95 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-20.

## [1.18.0] - 2026-11-20

Les skills de la chaîne d'une feature peuvent être lancés par l'agent, les gardes jugent ce qui suit un
`--`, et une question restée sans réponse se tranche par défaut. Version mineure : trois clés nouvelles,
`agent-autonomy`, `question-default-delay` et `lever-peers`.

- Skills : dix des douze skills qui interdisaient l'appel par le modèle s'ouvrent à lui quand la clé
  `agent-autonomy` vaut `on`, et les questions passent alors d'abord à `forge:product-owner` ou
  `forge:staff-engineer` ; sans la clé, l'étape revient à l'humain avec la commande à taper.
  `feature-accept` et `release` restent tapés par l'humain (ikoro-labs/forge#268, ikoro-labs/forge#266).
- Skills : `feature-design` relie les tickets publiés dans le graphe de GitHub (sous-issues de l'issue
  de suivi, liens `blocked_by`) et contrôle le graphe, par `ticket_graph.py link` et `check`
  (ikoro-labs/forge#270, ikoro-labs/forge#269).
- Skills : `feature-build` tranche par défaut une question restée sans réponse au-delà de la clé
  `question-default-delay` quand le décideur la dit réversible, sinon relance l'humain
  (`question_delay.py`) (ikoro-labs/forge#267, ikoro-labs/forge#260).
- Hooks : `guard_ticket_budget` refuse un corps `Lever:` sans ligne `Peers:` (sessions de la clé
  `lever-peers`) ni `Searched:` (ikoro-labs/forge#267).
- Hooks : les quatre gardes jugent aussi la commande écrite après un `--`, qu'un outil peut envelopper
  (ikoro-labs/forge#262, ikoro-labs/forge#259).
- Hooks : les hooks lisent et écrivent leurs flux en UTF-8 ; sous Windows, une réponse en français
  passait mal la garde de sortie (ikoro-labs/forge#258, ikoro-labs/forge#257).
- Évaluations : neuf cas piégés, plantés par `plant_defect.py` dans des cas `accept-` figés, et un score
  par classe (ikoro-labs/forge#256, partie 1 de ikoro-labs/forge#154).
- Dépôt, hors plugin : la matrice des droits de décision (`docs/agents/decisions.md`,
  ikoro-labs/forge#261), un code owner sur chaque `protected-path` (ikoro-labs/forge#265), la page
  d'idée de F-0001 (ikoro-labs/forge#264), l'épingle montée à 1.17.0 (ikoro-labs/forge#255).
- Gestes humains : un projet qui veut que l'agent lance les skills de la chaîne déclare
  `agent-autonomy` ; `question-default-delay` et `lever-peers` restent sans objet tant qu'elles sont
  absentes.
- Resté dehors : l'essai de bout en bout est sans objet ici (clé `e2e-repo` absente). Le lancement des
  skills par l'agent n'a pas encore été essayé dans une vraie session ; rien d'éprouvé sur un poste
  Windows ; la lecture en UTF-8 n'y passe que la suite de la CI (ikoro-labs/forge#258).

### Objectifs de service

État de chaque objectif au 2026-11-20.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 80 % | 30 j | 64.08 % | 0 % sur 20 % | épuisé |
| `lead-time p90` | <= 24 h | 30 j | 542.2 h | 0 h sur 24 h | épuisé |
| `release-lag p90` | <= 24 h | 30 j | 493.3 h | 0 h sur 24 h | épuisé |
| `escaped-defects` | <= 10 % | 30 j | 0.76 % | 9.24 % sur 10 % | tenu |
| `change-failure` | <= 10 % | 30 j | 0.76 % | 9.24 % sur 10 % | tenu |
| `human-touch` | <= 10 % | 30 j | 19.85 % | 0 % sur 10 % | épuisé |
| `main-green` | >= 100 % | 30 j | 96.63 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 95 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-17.

## [1.17.0] - 2026-11-17

`guard_git` n'admet plus un `gh api` hors d'une liste, les refus des gardes sont journalisés, et un
ticket se borne à trois PR. Version mineure : une clé nouvelle, `gh-api-allow`.

- Hooks : `guard_git` n'accepte un `gh api` que si sa méthode et son chemin figurent sur la liste du
  plugin ou sur une ligne de la clé `gh-api-allow` ; un appel illisible est refusé
  (ikoro-labs/forge#247, partie 1 de ikoro-labs/forge#73).
- Hooks : chaque refus de `guard_git`, `guard_coder` et `guard_readonly` ajoute une ligne, sans la
  commande, à `~/.claude/hooks/state/refusals/<date>.jsonl`, et `factory_slo.py` en tire le SLI
  `guard-refusals` (ikoro-labs/forge#240, ikoro-labs/forge#156).
- Hooks : `guard_coder` refuse au coder une suite de tests lancée sans le lanceur borné, y compris
  quand une valeur d'option nomme une sous-commande (ikoro-labs/forge#241, ikoro-labs/forge#246,
  ikoro-labs/forge#61).
- Hooks : le relais garde le `CLAUDE_SESSION_TOKEN_LIMIT` de l'utilisateur (50 000 à 965 000) et
  signale une valeur invalide sans bloquer (ikoro-labs/forge#244, ikoro-labs/forge#127).
- Hooks : le tableau de complétion exige la colonne `PR fusionnées / budget PR`
  (ikoro-labs/forge#251).
- Hooks : la garde de sortie exige les champs Fait, Mesure et Attend ta décision de la réponse de
  session dans un seul tableau `Champ / État`, et refuse un champ écrit hors du tableau
  (ikoro-labs/forge#253, ikoro-labs/forge#252).
- Agents et skills : un ticket se taille pour trois PR au plus ; `forge:coder` rend `BLOCKED` plutôt
  qu'une quatrième partie, et `feature-build` route ce blocage (ikoro-labs/forge#251,
  ikoro-labs/forge#249). `feature-build` lance `forge:incident` sur un arrêt sur incident
  (ikoro-labs/forge#246).
- Gabarits : six lignes venues de la mémoire d'un poste, dans `session-reply`, `comment`, `ticket`,
  `pr`, `billet` et le coder (ikoro-labs/forge#250) ; `usine.md` documente `gh-api-allow`.
- Évaluations : trois cas de référence en ACCEPT et la mesure `false-reject` ; les deux cas qui ne
  portent que des MINOR sortent de `false-accept` (ikoro-labs/forge#242, ikoro-labs/forge#245,
  ikoro-labs/forge#67).
- Tests : la CI lance la suite par un `pytest` épinglé, et `red-replay` lit un rapport JUnit
  (ikoro-labs/forge#248, ikoro-labs/forge#43). La correspondance de la mémoire a son test.
- Gestes humains : un projet dont les agents appellent `gh api` hors de la liste du plugin déclare
  chaque appel dans `gh-api-allow` (`docs/installation.md`, « Les appels `gh api` admis ») ; sans
  cela, l'appel est refusé, lectures comprises.
- Resté dehors : l'essai de bout en bout est sans objet ici (clé `e2e-repo` absente). Rien
  d'éprouvé sous Windows en local, ni dans une vraie session.

### Objectifs de service

État de chaque objectif au 2026-11-17.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 80 % | 30 j | 66.3 % | 0 % sur 20 % | épuisé |
| `lead-time p90` | <= 24 h | 30 j | 542.2 h | 0 h sur 24 h | épuisé |
| `release-lag p90` | <= 24 h | 30 j | 493.6 h | 0 h sur 24 h | épuisé |
| `escaped-defects` | <= 10 % | 30 j | 0.83 % | 9.17 % sur 10 % | tenu |
| `change-failure` | <= 10 % | 30 j | 0.83 % | 9.17 % sur 10 % | tenu |
| `human-touch` | <= 10 % | 30 j | 18.55 % | 0 % sur 10 % | épuisé |
| `main-green` | >= 100 % | 30 j | 96.1 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 95 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-17.

## [1.16.0] - 2026-11-17

La passation se fait à 150 000 jetons, avec ou sans feature, et par billet ; une fusion relit les
messages des commits de la PR. Version mineure : deux billets nouveaux, aucune clé nouvelle.

- Hooks : le seuil de passation passe à 150 000 jetons, avec ou sans feature ; le relais lit
  `DEFAULT_LIMIT` de `handoff_trigger.py` et le donne au successeur (ikoro-labs/forge#237, partie 1
  de ikoro-labs/forge#127).
- Hooks : `guard_git` lit les commits d'une PR avant sa fusion et la refuse quand l'un ferme un
  ticket que la description ou le message de fusion ne cite qu'en `Refs` ; une liste illisible vaut
  refus, quelle que soit la méthode (ikoro-labs/forge#228, ikoro-labs/forge#64).
- Hooks : `guard_output` refuse un billet dont l'heure s'écarte de plus de 5 minutes de l'horloge du
  poste (ikoro-labs/forge#236, point A5 de ikoro-labs/forge#227).
- Skills : les billets `handoff-request` et `handoff` remplacent la prose de la passation, dans
  l'étape 0 de `forge:feature-build` et dans ce qu'imprime `handoff_trigger.py yield` ; le hook
  vérifie la session demandeuse dans le registre et le successeur nommé par la passation
  (ikoro-labs/forge#236, point A6 de ikoro-labs/forge#227).
- Skills : `forge:qc` fusionne par `--merge`, `--squash` ou `--rebase` selon `merge-method` ; sans
  la clé, il ne fusionne pas et pose `needs-your-attention` ; la copie locale de la branche suit la
  méthode (ikoro-labs/forge#238, ikoro-labs/forge#63).
- Gabarits : `usine.md` nomme les trois valeurs de `merge-method` ; `billet.md` ajoute les types
  `handoff-request` et `handoff`, et son plafond passe de 16 à 24 lignes.
- Tests : le seuil avec et sans feature, les messages des commits pour chaque méthode, l'heure et
  les billets de passation, les trois méthodes de fusion du skill `qc`.
- Gestes humains : une session ouverte avec `CLAUDE_SESSION_TOKEN_LIMIT` garde son propre seuil ;
  sans la variable, elle passe la main à 150 000 jetons.
- Resté dehors : le seuil propre à un utilisateur, conservé par le relais, est la suite de
  ikoro-labs/forge#127 ; le journal des refus des gardes (ikoro-labs/forge#240) attend sa revue, puis
  la fusion de l'humain. L'essai de bout en bout est sans objet ici (clé `e2e-repo` absente). Rien d'éprouvé
  sous Windows en local, ni dans une vraie session.

### Objectifs de service

État de chaque objectif au 2026-11-17.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 80 % | 30 j | 62.03 % | 0 % sur 20 % | épuisé |
| `lead-time p90` | <= 24 h | 30 j | 534.3 h | 0 h sur 24 h | épuisé |
| `release-lag p90` | <= 24 h | 30 j | 493.6 h | 0 h sur 24 h | épuisé |
| `escaped-defects` | <= 10 % | 30 j | 0.93 % | 9.07 % sur 10 % | tenu |
| `change-failure` | <= 10 % | 30 j | 0.93 % | 9.07 % sur 10 % | tenu |
| `human-touch` | <= 10 % | 30 j | 15.32 % | 0 % sur 10 % | épuisé |
| `main-green` | >= 100 % | 30 j | 95.24 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 95 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-16.

## [1.15.0] - 2026-11-16

La revue rejoue chaque commit, sonde ses BLOCKER et se mesure sur un jeu de référence ; l'usine
publie seule sous conditions ; les messages entre sessions prennent la forme d'un billet. Version
mineure : sept clés nouvelles, sans valeur par défaut, et un garde de fusion plus strict.

- Hooks : `guard_git` refuse, pour tout agent, une fusion (`gh pr merge`, `gh api`) dont la méthode
  diffère de `merge-method` ou n'en donne aucune ; une clé absente, sur deux lignes ou inconnue
  refuse toute fusion (ikoro-labs/forge#224, ikoro-labs/forge#63).
- Hooks : `guard_output` impose le gabarit `billet` à tout `SendMessage` vers une autre session ;
  le champ `resource` prend ses valeurs dans la clé `shared-resource` (ikoro-labs/forge#233,
  points A1 à A4 de ikoro-labs/forge#227).
- Agents : `forge:qc-gate` rejoue `install` puis `ci-replay` sur chaque commit de la PR
  (`commit_replay.py`) ; un commit rouge est un `BLOCKER` (règle `F-24`) (ikoro-labs/forge#216,
  ikoro-labs/forge#69).
- Agents : `forge:qc-conf` classe la gravité par une grille fixe (`F-25`, `F-26`) ; un `BLOCKER`
  sondé ne compte qu'une fois rejoué par `probe_replay.py`, sinon il est « déduit »
  (ikoro-labs/forge#219, ikoro-labs/forge#68).
- Scripts : `red-replay` peut porter `{report}` ; `junit_report.py` rejoue la base au grain du test
  ajouté ou changé (ikoro-labs/forge#220, ikoro-labs/forge#43).
- Scripts : `eval_reference.py` et huit cas sous `plugins/forge/evals/` mesurent `judge-recall` et
  `false-accept` (ikoro-labs/forge#221, ikoro-labs/forge#67).
- Skills : `forge:incident`, son gabarit et `incident.py check` ; `factory_slo.py incidents`
  compte les incidents par classe (clé `incident-dir`) (ikoro-labs/forge#222, ikoro-labs/forge#61).
- Skills : `forge:release` et `release.py` : l'agent publie seul si tous les SLO sont `tenu`, aucune
  `budget-action` n'est active, l'essai de bout en bout passe et aucun `sev1` n'est ouvert (clé
  `release-trigger`) (ikoro-labs/forge#225, ikoro-labs/forge#71).
- Scripts : `e2e_trial.py` essaie l'usine sur un dépôt jetable (clés `e2e-repo`, `e2e-command`,
  `e2e-budget-usd`) (ikoro-labs/forge#223, ikoro-labs/forge#70).
- Scripts : `factory_slo.py status` signale la date de révision passée (clé `slo-review-date`)
  (ikoro-labs/forge#218).
- Gabarits : `billet.md`, `incident.md` ; `usine.md` documente les sept clés nouvelles.
- Tests : un fichier par script nouveau, plus les cas de `guard_git`, `guard_output` et du contenu.
- Gestes humains : un projet dont un agent fusionne déclare `merge-method`, sans quoi toute fusion
  par un agent est refusée. Les autres clés sont facultatives ; sans elles, l'étape est sans objet.
  Ce dépôt déclare `slo`, `budget-action`, `slo-review-date` et `incident-dir`.
- Resté dehors : le jeu de référence n'a jamais tourné (aucun appel de modèle permis), donc ni
  `judge-recall` ni `false-accept` ne sont mesurés ; l'essai de bout en bout est sans objet ici
  (clé `e2e-repo` absente) ; les points A5 et A6 de ikoro-labs/forge#227 viennent dans une PR à
  part ; le grain du test reste ouvert sur ikoro-labs/forge#43. Rien d'éprouvé sous Windows en
  local.

### Objectifs de service

État de chaque objectif au 2026-11-16.

| Objectif | Cible | Fenêtre | Valeur | Budget restant | État |
|---|---|---|---|---|---|
| `accept-round-1` | >= 80 % | 30 j | 60 % | 0 % sur 20 % | épuisé |
| `lead-time p90` | <= 24 h | 30 j | 534.3 h | 0 h sur 24 h | épuisé |
| `release-lag p90` | <= 24 h | 30 j | 506.4 h | 0 h sur 24 h | épuisé |
| `escaped-defects` | <= 10 % | 30 j | 0.98 % | 9.02 % sur 10 % | tenu |
| `change-failure` | <= 10 % | 30 j | 0.98 % | 9.02 % sur 10 % | tenu |
| `human-touch` | <= 10 % | 30 j | 14.02 % | 0 % sur 10 % | épuisé |
| `main-green` | >= 100 % | 30 j | 94.83 % | 0 % sur 0 % | épuisé |
| `judge-recall` | >= 95 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |
| `false-accept` | <= 0 % | 30 j | sans objet | aucun résultat du jeu de référence (option `--reference` absente) | sans objet |

Aucun `escaped-defect` ouvert depuis le 2026-11-16.

## [1.14.0] - 2026-11-16

Tout test lancé par un agent passe par un lanceur borné, qui tient aussi le budget du poste entier.
Version mineure : un script et deux clés nouvelles, sans valeur par défaut.

- Scripts : `bounded_run.py` lance une commande sous une borne de mémoire et un délai (`RLIMIT_AS`
  et groupe de processus sous Linux, objet de tâche sous Windows) ; une borne qu'il ne peut pas
  poser refuse de lancer. Avant le lancement, il lit la mémoire disponible et la charge à 1 min du
  poste, attend s'ils sont hors budget, puis sort en 120. Il ramène le `-n` de pytest-xdist au
  plafond, `-n auto` compris. Codes distincts : 120 budget, 121 appel faux, 122 borne refusée, 123
  mémoire probablement atteinte, 124 délai. `--check` lit le budget sans rien lancer
  (ikoro-labs/forge#214, ikoro-labs/forge#66).
- Scripts : `base_replay.py` pose sa borne par la fonction partagée `run_bounded`.
- Agents : `forge:coder` et `forge:qc-gate` lancent toute suite et toute sonde par le lanceur ;
  `forge:feature-build` lit le budget avant un sous-agent de tests.
- Gabarits : `usine.md` documente `run-limits` (`<Mo> | <secondes>`) et `run-budget` (`<Mo
  disponibles> | <charge> | <workers> | <attente>`). Ce dépôt déclare `2000 | 300` et
  `4096 | 12 | 2 | 300`.
- Tests : `tests/test_bounded_run.py`.
- Gestes humains : un projet qui veut la borne et le budget déclare les deux clés ; sans elles, le
  lanceur exige ses options et `forge:qc-gate` rend « sans objet ».
- Resté dehors : un `-n` posé par un fichier de configuration, par `PYTEST_ADDOPTS` ou caché dans
  une chaîne shell n'est pas vu ; macOS n'est pas couvert ; le côté Windows n'a tourné qu'en CI.
  Trois MINOR de la revue de #214 sont reportés sur ikoro-labs/forge#55.

## [1.13.0] - 2026-11-15

Trois règles de l'usine passent de la prose aux hooks : le frontmatter et l'index des documents,
les plafonds de la documentation, et le ménage après chaque agent. Version mineure : cinq clés
nouvelles, toutes facultatives ; sans elles, seul le ménage des worktrees et des branches d'agents
agit.

- Hooks : `after_write` tient trois clés. `doc-frontmatter` refuse un `.md` de ses motifs sans
  frontmatter lisible portant un `type` non vide ; `doc-index` régénère l'index de ces documents à
  chaque écriture ; `doc-cap` tient un plafond de mots ou de lignes par motif, avec un cliquet sur la
  version à `HEAD` (un fichier déjà au-dessus ne peut pas grandir). Seul le fichier écrit est jugé ;
  un fichier écrit par une commande shell ne passe pas par là (ikoro-labs/forge#210, points (a) et
  (b) de ikoro-labs/forge#199).
- Hooks : `agent_cleanup.py`, au `SubagentStop` et au `SessionStart`, échoue ouvert. Il retire le
  worktree propre d'un agent fini et signale un worktree sale ; il supprime les branches
  `worktree-agent-*` orphelines dont la tête est dans `main` ou sur une branche distante ; il purge
  les caches d'agents (clé `agent-cache-dir`, au `SubagentStop` seulement) et les bundles de
  sauvetage contenus (clé `rescue-bundle-dir`). Un agent est fini quand le détenteur de son verrou
  est mort ou réattribué, ou, sans verrou, quand sa méta porte `finished` et que sa transcription se
  tait depuis 30 minutes. `guard_git` refuse toujours `git branch -D` aux agents
  (ikoro-labs/forge#211, point (c) de ikoro-labs/forge#199).
- Hooks : `handoff_header.lock_holder_alive`, extrait de `live_agents`, juge le détenteur d'un
  verrou de worktree pour les deux.
- Gabarits : `usine.md` documente `doc-frontmatter`, `doc-index`, `doc-cap`, `agent-cache-dir` et
  `rescue-bundle-dir`.
- Tests : `tests/test_after_write_docs.py`, `tests/test_agent_cleanup.py`, cas nouveaux de
  `tests/test_handoff.py`.
- Gestes humains : aucun. Un projet qui monte à cette version voit disparaître, à sa prochaine
  session, les worktrees propres de ses agents finis et leurs branches déjà poussées. Un coder
  réveillé par `SendMessage` plus de 30 minutes après son rendu ne retrouve plus son worktree ; son
  travail reste sur sa branche.
- Resté dehors, au verdict des PR : la docstring de `doc_rules.py` cite le ticket de ce dépôt ; deux
  lignes `doc-index` ou une valeur vide passent sans mot ; un cache voisin cité par la transcription
  de l'agent qui s'arrête est purgé aussi (reporté sur ikoro-labs/forge#199) ; une branche distante
  périmée compte comme sûre ; deux défauts de prose dans `docs/installation.md`. Rien d'éprouvé en
  vraie session ni sous Windows en local.

## [1.12.0] - 2026-11-15

La réponse de session et la passation portent le tableau des features, et une session sans feature
passe la main plus tard. Version mineure : une nouvelle option, un champ exigé de plus dans la
réponse de session, des valeurs par défaut changées ; aucune clé nouvelle.

- Scripts : `report_mail.py --features` rend, du calcul de la partie Features du mail, un tableau
  (feature, fermés sur total, PR ouvertes, tickets bloqués, tickets prêts) puis la ligne
  `In parallel:`, tickets et features qui tiennent dans les places libres ; une seule ligne sans
  `report-repo`, sans `feature-dir` ou sans feature ouverte. Le module `features_block.py` porte la
  forme du bloc, partagée par le script et la garde (ikoro-labs/forge#204, critère A11 de #181).
- Hooks : `guard_output` (Stop) exige un cinquième champ `Features` dans la réponse de session, le
  bloc du script ou sa ligne, et refuse tout autre contenu ; le bloc sort des plafonds de lignes et
  de mots (ikoro-labs/forge#204, A11 de #181).
- Hooks : la consigne de passation fait lancer `report_mail.py --features` et recopier sa sortie
  sous `Features:` ; aucun hook ne relit ce corps (ikoro-labs/forge#204, A12 de #181).
- Hooks : sans variable, le seuil de passation d'une session sans feature passe de 150k à 300k
  jetons (400k avec une feature, inchangé), et le plafond quotidien de relais par projet
  (`CLAUDE_HANDOFF_RELAY_MAX`) de 5 à 200 (ikoro-labs/forge#206, #205).
- Gabarits : `session-reply.md` gagne le champ `Features`.
- Tests : cas nouveaux de `tests/test_report_mail.py`, `tests/test_output_check.py`,
  `tests/test_guard_output.py` et `tests/test_handoff.py`.
- Gestes humains : aucun. Une session qui monte à cette version voit sa réponse refusée une fois
  sans le champ `Features` ; sans `report-repo`, la ligne `not applicable` suffit.
- Resté dehors : A4 de #181 (retrait des copies hors dépôt, geste de chaque projet) ; #181 reste
  ouvert. Deux MINOR du verdict de #204 : la ligne « `feature-dir` absent » ne s'imprime jamais,
  la clé retombant sur le gabarit, et un tableau tapé à la main de la bonne forme passe la garde.

## [1.11.0] - 2026-11-15

Le mail de relevé dit où en est chaque feature ouverte et propose les tickets prêts qui tiennent
dans les places libres. Version mineure : une nouvelle partie du mail, aucune clé nouvelle.

- Scripts : `report_mail.py` gagne la partie « Features » : chaque feature ouverte avec son
  pourcentage (`completion.percent`), ses PR ouvertes et ses tickets prêts ; une feature que `gh`
  ne lit pas dit « tickets not read » et le reste du mail part. `completion.py` rend aussi
  étiquettes, assignés et bloqueurs ouverts des sous-issues, en un appel `gh` par feature
  (ikoro-labs/forge#200, critère A7 de #181).
- Scripts : avec N places libres (N > 0), la partie « Awaiting you » propose au plus N tickets
  prêts et demande lesquels lancer ; le mail ne lance rien. Avec 0 place ou un nombre inconnu, la
  partie Features dit pourquoi il n'y a pas de proposition (ikoro-labs/forge#200, critère A9 de
  #181).
- Gabarits : `report-mail.md` gagne la section « Features », facultative.
- Tests : cas nouveaux de `tests/test_report_mail.py` et `tests/test_completion.py`.
- Gestes humains : aucun. La partie Features n'est pas un événement : un mail qui ne changerait
  que par elle ne part pas (code 10 inchangé).
- Resté dehors : A4 (retrait des copies hors dépôt, geste de chaque projet), A11 et A12 de #181 ;
  #181 reste ouvert.

## [1.10.0] - 2026-11-15

Le mail de relevé part même quand les runners sont illisibles, et aucun coder ne part sans place
libre sur le poste. Version mineure : une nouvelle clé facultative (`report-host-floor`) et une
nouvelle option (`report_mail.py --slots`).

- Scripts : `report_mail.py` ne sort plus en échec quand `gh api .../actions/runners` refuse le
  jeton (droit d'administration absent) ; le mail et `--line` disent « runners not read »
  (ikoro-labs/forge#195). Refs #181.
- Scripts : `report_mail.py --slots` rend en une ligne les places libres des hôtes de
  `report-host` : les runners libres d'un hôte, aucun sous son plancher `report-host-floor`
  (mémoire et disque libres en Gio, lus par une sonde qui imprime `mem-free` et `disk-free`), et
  `unknown` quand des runners comptés sont illisibles (ikoro-labs/forge#196, critère A8 de #181).
- Skills : `forge:feature-build` lit `--slots` avant chaque coder quand `report-repo` est déclarée ;
  sur `Free slots: 0`, aucun coder ne part (ikoro-labs/forge#196, critère A10 de #181).
- Gabarits : `usine.md` documente `report-host-floor` et le format de sonde qu'il exige.
- Tests : cas nouveaux de `tests/test_report_mail.py` (jeton refusé, places, plancher, sonde).
- Gestes humains : aucun requis, mais un projet qui déclare `report-repo` change de comportement
  sans autre clé : chaque mail porte la ligne « Free slots », et `forge:feature-build` ne lance
  aucun coder quand tous ses runners sont occupés (`Free slots: 0`). Le plancher
  `report-host-floor` et une sonde au format `mem-free` et `disk-free` ajoutent la garde de la
  mémoire et du disque. Un jeton qui ne lit pas les runners donne `unknown`, et seuls `--parallel`
  et `--max` bornent alors le passage.
- Resté dehors : les critères A4 (Shipyard et MeridianRe passent à ce script et retirent leur copie
  hors dépôt, geste de chaque projet après le tag), et A7, A9, A11 et A12 de #181, à livrer ;
  #181 reste ouvert.

## [1.9.0] - 2026-11-14

Le mail de relevé de l'usine vient de forge, le relais de passation ouvre sa fenêtre sans réglage,
et les gardes git ferment les variables de localisation. Version mineure : de nouvelles clés
facultatives (`report-*`, `output-words-report-mail`) et un nouveau hook.

- Scripts : `report_mail.py` construit le mail de relevé depuis les seules clés `report-*` de
  `usine.md`, sort en code 10 sans mail quand rien n'a changé et enregistre l'envoi par `--sent`
  (#188) ; sa partie « CI et runners » groupe les runners par hôte (`report-host`), les runs en
  file et en cours, le dernier run de main, et la mémoire et le disque quand `report-host-probe`
  nomme une sonde (#189). Refs #181.
- Hooks : `guard_report_mail.py` refuse `report_mail.py --sent` quand le mail en attente s'écarte
  du gabarit `templates/report-mail.md` (#190) ; `output_check.py` gagne le genre `report-mail`
  (clé `output-words-report-mail`).
- Hooks : sans `CLAUDE_HANDOFF_TERMINAL`, le relais ouvre `claude attach <id>` dans le terminal par
  défaut du bureau par `xdg-terminal-exec` quand il est installé ; une valeur d'arrêt (`off`, `0`,
  `false`, `no`, vide) n'ouvre aucune fenêtre (#186, closes #185). Essayé seulement sous Linux.
- Hooks : `guard_git` refuse `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`, `GIT_COMMON_DIR`,
  `GIT_OBJECT_DIRECTORY`, `--git-dir` et `--work-tree` ; `guard_coder` refuse `git rebase`,
  `git pull --rebase`, `--force-with-lease`, `git add -A`, `.` ou `:/` et `git commit -a`, y compris
  dans un `bash -c` (#187, refs #105).
- Gabarits : le résumé de session (`session-reply.md`) exige un quatrième champ, « CI et runners »,
  qu'imprime `report_mail.py --line` ; sans `report-repo`, il dit `not applicable` (#191).
- Docs : le schéma d'architecture dit de nouveau l'état du plugin (#184).
- Tests : `test_report_mail.py`, `test_guard_report_mail.py`, et les cas nouveaux de
  `test_guard_git.py`, `test_guard_coder.py`, `test_handoff.py` et `test_output_check.py`.
- Gestes humains : un projet qui monte l'épingle voit son résumé de session renvoyé une fois à la
  réécriture par `guard_output` quand le champ « CI et runners » manque ; pour le mail de relevé, il déclare `report-repo` dans `usine.md` puis retire
  son script hors dépôt (critère A4 de #181, resté dehors : il se fait après le tag).

## [1.8.0] - 2026-11-14

Property-based tests enter the TDD loop and its review, and the format-on-write kill no longer
blocks a session. Minor version: a new optional key, `property-test-lib`.

- Skills: `forge:tdd` gains « Les tests par propriétés » (#167): when to write one and when not,
  the failing property first, the shrunk example kept as an example test, the seed and the minimal
  example copied into the PR's proofs. Without `property-test-lib` it asks for none and the PR says
  « sans objet (clé `property-test-lib` absente) ».
- Agents: `forge:qc-conf` never requires a property test; a reported failure without its seed or
  its minimal example, or without the kept example test, is a `MINOR` finding; without the key it
  writes the skipped step in `GATES` (#167).
- Hooks: `handoff_header` bounds the `wait` after a kill (`KILL_WAIT_SECONDS`), so a process that
  survives the kill no longer blocks the session; on Windows, when `TerminateJobObject` fails it
  falls back to `process.kill()` (#165, closes #26).
- Templates: `usine.md` documents `property-test-lib` (no default) and the three Windows limits of
  the format-on-write kill (#165, #167).
- Tests: `tests/test_property_tests_content.py` (9 tests); `ProcessGroupKill` covers the bounded
  wait on both systems and the Windows fallback.
- Human gestures: none required; a project that writes property tests adds `property-test-lib`.

## [1.7.0] - 2026-11-14

`/forge:qc` merges with the method the project declares, and the three-round rule stops naming a
consuming project. Minor version: a project that upgrades without the new key no longer gets its
PRs merged by the agent.

- Skills: `/forge:qc` step 8 merges with `--squash` or `--merge`, from the new required key
  `merge-method`; without it the PR stays open on its ACCEPT and the report says why. With `merge`,
  the agent reads the branch's commit messages before merging, since they reach the base.
- Agents: `forge:qc-gate` takes rounds 1 to 3, beyond only with `GRANTED:`, as `forge:qc-conf`
  and the skill say. The three-round rule no longer cites a consuming project's ticket in
  `qc-conf.md`, `skills/qc/SKILL.md` and `scripts/parse_output.py`.
- Tests: `MergeMethod` checks the skill's merge line and the template key.
- Human gestures: each project adds `merge-method` to its `docs/agents/usine.md` (`squash` keeps
  the previous behaviour). This repository declares `merge`, as `.claude/rules/git.md` requires.
- Left out: `rebase`, whose merge ignores the body that `guard_git` reads; a `guard_git` check of
  the branch's commit messages under `merge`, left to the skill's reading for now.

## [1.6.0] - 2026-11-14

The factory's rules move from prose into hooks, as a standard shared by every forge project
(decisions of the owner of 2026-11-13 and 2026-11-14, agreed between the two projects that run
forge): agreed and frozen validation cases, the coder's model, a ticket budget per feature with an
admitted reason, a structure for every output, the infrastructure gestures, and the completion
table. Before them: test seams and the `forge:tdd` skill, base replay of added tests, service
objectives, the traceability of a feature to its business source, and the end-to-end review.
Pull request numbers below are those of `ikoro-labs/forge`.

### Hooks

- `guard_cases`, new (#172): with the `validation-cases` key, a PR opens only on a ticket whose
  cases carry an `AGREED:` line for every role, and a verdict blocks only on a case, a rule or a
  regression. Without the key it reads nothing and refuses nothing.
- `guard_coder_model`, new (#172): `forge:coder` runs on `sonnet` with effort `high`; `opus` only
  with a prompt line `ESCALATION: #<n> round 3`, `haiku` only with `MODE: sync`; any other model is
  refused, on an `Agent` call and inside a `Workflow` script. Always on.
- `guard_ticket_budget`, new (#173): a design declares `feature-tickets: N`, and a ticket opens only
  with an admitted `Motif :` line (`to-tickets`, `fusion-bloquee`, `main-rouge`, `securite`,
  `demande-<who>`, `feature-new`) and within its feature's budget. Always on for `gh issue create`.
- `guard_output`, new (#174): subagent returns, GitHub bodies (ticket, PR, comment, verdict) and the
  session's reply follow the templates of `templates/`, with word caps; the `output-*` keys replace a
  template or a cap. An agent is refused once, then passes with a journal line; a gh body is refused
  each time. Always on. `max-lines: 0` in a project's template lifts the line cap, as `0` lifts a
  word cap.
- `guard_infra`, new (#176): Docker, `systemctl`, `lxc`, `service` and `networkctl` gestures that
  stop or delete are refused to a subagent and asked to the human in the main session; on a host of
  `infra-hosts`, everything off a read list is. The merge of a PR touching the guards is the owner's.
- `guard_completion`, new (#175): a question on progress is answered with the table of
  `scripts/completion.py` (completed, open, total, % with its denominator); it fails open.
- `guard_git`: refuses an agent the owner's gestures (#14), fails closed (#22), reads them without
  opening its standard input (#30), counts a line break as a command separator (#160), refuses any
  agent the merge of a PR touching `protected-path` (#90); `never-weaken` decodes `rename to`
  without a prefix (#164).
- `guard_coder`: the coder works in its worktree and pushes without `-u` or `-f` (#86).

### Agents

- `forge:coder`: tests at the declared seams, one vertical slice at a time (#48); the PR body shows
  the change, its gate and its blast radius (#52); a token budget per ticket (#161).
- `forge:qc-gate` replays each added or changed test on the base, where it must fail (#51).
- `forge:qc-conf` reads every added or changed test and flags the tautological, the coupled and the
  off-seam (#47); screen labels are checked against the glossary and refused words (#104, #107).
- `forge:product-owner` reads the business source before the agents' documents (#103).

### Skills

- `forge:tdd`, new (#49). `feature-design` splits into prerefactoring first, then expand and
  contract (#50), and writes a journey file screen by screen (#110). `feature-spec` ingests the
  business source in Markdown and reaches the grain of a target procedure (#108, #109). A
  traceability matrix per feature (#111), a guided design with a non-developer expert (#112), front
  verification capabilities on the command line (#113), the journey replayed in CI (#115), and an
  end-to-end review of a feature, run in a loop on each merge (#116, #117, #120).
- `/forge:qc` hands merges back to the human and freezes features when an error budget is spent
  (#87), and moves stacked PRs before deleting a merged branch (#171).
- Service objectives: indicators computed without a model, objectives and error budgets in
  `usine.md`, their report, severity classes and SLA (#78, #79, #83, #85, #89).

### Tests and CI

- ruff, mypy and SHA-pinned actions in CI, with lint required (#162, #163). The suite counts 1253
  tests on Linux, 5 skipped (Windows only); it runs in CI on Linux and Windows.

### Upgrading

- Bump the `ref` to `forge--v1.6.0`, then `claude plugin marketplace update ikoro-labs` and a new
  session (`docs/installation.md`, « Monter de version »).
- Five hooks act without a key: `guard_coder_model`, `guard_ticket_budget`, `guard_output`,
  `guard_infra` and `guard_completion`. A project whose own rules differ (another coder model, other
  ticket reasons, its own output formats) declares the matching `output-*` keys or changes its rule
  before upgrading. `guard_cases` waits for `validation-cases`.
- Not tried in a real Claude Code session before this release: the six new hooks ran in the test
  suite and in CI only; `completion.py` was run by hand on two real projects.

### Left out

- #165 (bounded kill of a Windows job object) and #167 (when to write a property test): reviewed
  REJECT on 2026-11-14, fixed on their branches after this release.

## [1.5.0] - 2026-10-23

Une session apprend dès son démarrage quelles autres sessions vivent sur son dépôt (PR #38, critère
5 de ikoro-labs/forge-archive#4, qui est ainsi livré en entier). `/forge:qc` retire `needs-your-attention`
quand un agent l'a posée et que sa raison ne tient plus (#45, #46). Hors du plugin, le `README.md`
devient une page d'accueil et la marketplace référence un second plugin ; le plugin prend l'identité
d'ikoro-labs, icône et manifeste alignés sur ceux d'`ai-delivery-gates` (ikoro-labs/forge#7).

### Hooks

- `sessions_notice.py`, nouveau, déclaré sous `SessionStart` dans `hooks.json` (`timeout` 10, sans
  matcher : toutes les sources, `compact` comprise) (#38). Il appelle la détection de
  `handoff_header.py sessions`, sur le même registre et avec les mêmes exclusions, et, s'il trouve
  une autre session vivante du dépôt, ajoute un `additionalContext` qui nomme chacune et renvoie au
  point 5 de l'étape 0 de `feature-build` sans le réécrire. Il ne dit rien sans autre session, ni
  pour un sous-agent (`agent_id` présent), et sort toujours en 0. Il n'a tourné dans aucune session
  réelle de Claude Code : à la main sous Linux (Claude Code 2.1.306), l'événement passé sur l'entrée
  standard, sur le registre réel d'un poste, il est resté silencieux, les autres sessions vivantes
  étant d'autres dépôts. Qu'il nomme une autre session du dépôt n'a été vu que dans la suite de
  tests ; sous Windows, seulement en CI.

### Skills

- `/forge:qc` ne dit plus « Ne la retire jamais » de `needs-your-attention`. L'agent la retire quand
  la raison écrite dans `Attention` ne tient plus (une revue `FAILED` relancée qui aboutit, un écart
  corrigé), et écrit dans `Attention` ce qu'il a retiré et pourquoi ; la ligne gagne la forme
  `retirée : <raison>` (#45). Seulement une étiquette dont un agent a écrit la raison, dans la ligne
  `Attention` d'un `Rapport d'agent` ou dans un commentaire de revue `FAILED` : l'agent agit sous le
  compte de l'humain, et GitHub ne les distingue pas ; une étiquette sans texte d'agent vient d'un
  humain et reste (#46). Sur une PR qui touche un chemin de la clé `protected-path`, elle reste
  jusqu'à la fusion humaine. Aucun retrait n'a encore été fait par un agent qui lit cette règle.

### Tests

- `tests/test_sessions_notice.py`, nouveau (9 tests) : registre factice sous `HOME` et
  `USERPROFILE` isolés, une autre session du dépôt nommée, silence sans elle et pour un sous-agent,
  le prédécesseur d'une passation exclu, une entrée illisible nommée comme vivante, sortie 0 sur
  toute entrée ou tout échec, et la déclaration dans `hooks.json`.
- `tests/test_plugin_content.py` : la règle de retrait de `/forge:qc` et sa borne (#45, #46) ; les
  autres plugins du catalogue épinglés sur un tag (#47) ; le test qui garde le plugin générique ne
  compare plus que l'empreinte SHA-256 des noms qu'il refuse (#48).
- La suite compte 170 tests sous Linux, dont 3 sautés, propres à Windows. Elle tourne en CI sous
  Linux et sous Windows.

### Manifeste et icône

- Le manifeste du plugin gagne `displayName`, `author.url` et `homepage`, dans l'ordre du manifeste
  d'`ai-delivery-gates`, et l'icône (`plugins/forge/.claude-plugin/icon.png`, l'export de
  `docs/logo.svg`) passe aux couleurs d'ikoro-labs (ikoro-labs/forge#7). Aucun test ne garde ces
  trois champs.

### Hors du plugin

- Le `README.md` s'ouvre sur une bannière (`docs/banniere.svg`, exportée en `docs/banniere.png`) et
  gagne une section Limites connues ; le dépôt reçoit un `.gitignore` et un `.gitattributes` communs
  aux plugins d'ikoro-labs, sans renormaliser aucun fichier (ikoro-labs/forge#7).
- Le `README.md` devient une page d'accueil ; le détail passe dans `docs/installation.md`,
  `docs/sessions.md`, `docs/modeles-et-jetons.md` et `docs/contribuer.md`, qui ajoute à la
  publication la PR d'épingle et celle du tag cité par l'installation (#44).
- La documentation ne cite plus de projet utilisateur ni de personne (#48).
- La marketplace `ikoro-labs` n'est plus dite privée et référence `ai-delivery-gates`, publié
  depuis son propre dépôt (#47), puis épinglé sur `ai-delivery-gates--v0.2.4` : les plugins
  d'ikoro-labs se taguent tous `<plugin>--v<X.Y.Z>`, et le test du catalogue exige cette forme
  (ikoro-labs/forge#7).
- La CI n'active plus le cache de uv, qui n'avait rien à garder (#34, #32). Rien n'en change pour un
  projet consommateur.

### Gestes humains

- Aucun geste n'est obligatoire à la montée, en dehors des deux commandes de **Monter de version**.
- Pour qu'un agent retire l'étiquette en mode auto, le poste doit l'autoriser : sur un poste, le
  classifieur du mode auto a refusé `gh pr edit --remove-label` comme écriture externe, et des
  règles `Bash(gh pr edit:*)` et `Bash(gh issue edit:*)` ont levé ce refus.
- Une étiquette `needs-your-attention` posée par `/forge:feature-build` avec un simple commentaire
  de PR passe pour humaine et reste : l'humain la retire.

### Restés dehors

- Dire en toutes lettres qu'une raison déjà marquée `retirée` ne compte plus quand un humain repose
  l'étiquette, et reconnaître les étiquettes que `/forge:feature-build` pose par commentaire : deux
  NOTE du verdict de la #46, sans ticket. L'erreur va dans le sens prudent, l'étiquette reste.
- Une entrée réelle de `SessionStart`, dans une session `claude --plugin-dir` lancée depuis un
  projet jetable : pas encore faite.

## [1.4.0] - 2026-10-21

Une seule session par dépôt (ikoro-labs/forge-archive#4, en partie) : une session sait quelles autres
sessions vivent sur son dépôt, le relais de la passation refuse d'en lancer une à côté, et la
session de fond cède à la session interactive de l'humain. Le juge rend un verdict lisible pour une
PR sans ticket ou sans critère livré (#24, #28, #29). Le plugin gagne une icône (#26) et une
licence MIT (#31).

### Hooks

- `handoff_header.py sessions <repo>`, nouveau (#4) : lit le registre que Claude Code tient de ses
  sessions (`~/.claude/sessions/*.json`), garde les processus vivants (sous Linux, `procStart` doit
  être l'heure de départ du processus), les sessions dont le dossier se résout sur la même copie
  principale (`.git` puis `commondir`, worktrees compris), et laisse de côté la session appelante
  (`CLAUDE_PID`, le processus qui lance la commande, et leurs ancêtres). Il imprime
  `pid kind name status cwd` par autre session et sort en 0 si aucune ne vit, en 6 sinon ; une
  entrée illisible compte pour vivante. Sous Windows, `procStart` n'est pas comparé : un pid vivant
  y vaut session vivante. Éprouvé sous Linux sur le registre réel d'un poste (Claude Code 2.1.306,
  registre écrit par 2.1.305) ; sous Windows, seulement par la suite en CI.
- `handoff_relay.py` refuse en code 6 quand une autre session du dépôt vit : il imprime les
  sessions trouvées sur stderr, ne lance aucun successeur, ne touche pas au compteur du jour et ne
  ferme pas la session appelante. Le code 5 passe avant lui, et un registre illisible vaut refus en
  6. Le `README.md` gagne la table des codes du relais (0 à 6).
- Le successeur d'une passation ne compte plus la session qui la lui passe : le relais, comme
  `handoff_header.py set-successor`, écrit `auteur` (`CLAUDE_CODE_SESSION_ID`) à côté de
  `successeur`, et `sessions` laisse de côté l'`auteur` d'une passation du projet qui nomme la
  session appelante successeur, encore vivant pendant `CLAUDE_HANDOFF_CLOSE_DELAY`. `auteur`
  n'entre pas dans les clés requises : une passation écrite avant 1.4.0 reste valide, mais n'exclut
  personne.
- La session de fond cède à la session interactive de l'humain. `handoff_header.py self` imprime
  le type que le registre note pour la session appelante et son identifiant (`?` quand il manque).
  `handoff_trigger.py yield <identifiant>`, lancé par la session de fond, imprime sa conduite : ne
  plus rien lancer, laisser finir ses agents sous `CLAUDE_HANDOFF_DRAIN_MINUTES`, écrire sa
  passation au même format qu'au seuil, la donner à la session interactive par `set-successor`,
  lui envoyer le chemin par `SendMessage`, puis lancer `handoff_relay.py --yield [--force]
  <passation>`. Celui-ci fait les contrôles d'agents du relais (code 5) et sa fermeture
  (`claude stop` puis `claude rm` après `CLAUDE_HANDOFF_CLOSE_DELAY`), sans lancer de session ni
  passer par le code 6 ; il refuse en code 1 une session interactive ou un `CLAUDE_PID` inconnu, en
  code 2 une passation sans `successeur`. Sans argument, `handoff_trigger.py` reste le hook qui ne
  bloque jamais. Seul le type `bg` cède ; un type inconnu fait s'arrêter la nouvelle session.
  `self`, `yield`, l'exclusion de l'`auteur` et `--yield` n'ont tourné que dans la suite, sous
  Linux et dans la CI Windows, `--yield` contre un faux `claude` : qu'un vrai `claude rm` retire
  l'entrée du registre n'a été vérifié sur aucun poste, et le parcours interactif entier n'a été
  éprouvé sur aucun système.
  Les types du registre ont été lus sous Linux, sur trois entrées réelles toutes `bg`, et dans le
  code de Claude Code 2.1.306, qui écrit `interactive` par défaut.
- Le `README.md` énonce la règle dans une section **Règles communes** (une session par dépôt, le
  premier geste, qui cède à qui), et décrit `--yield` dans **La passation drainée**.

### Agents

- `qc-conf` : une PR qui ne lie aucun ticket (une montée Dependabot, une montée d'épingle) a une
  seule ligne `SPEC: none (<raison>)`, la raison disant contre quoi elle a été jugée, sans
  s'accrocher à une PR ou un ticket qu'elle ne cite pas (#24). Une PR qui cite des tickets sans en
  livrer aucun critère, comme une PR de publication, se juge contre les règles du projet qui
  décrivent ce type de PR (clés `domain-rules`, `git-rules`) et rend
  `SPEC: none (<règles>: <n> critères couverts, <n> partiels, <n> absents)` (#28). Les juges des
  PR #39 à #42 ont rendu ces deux formes, celui de #39 la seconde ; c'était un `qc-conf` antérieur
  à 1.4.0, à qui l'appelant dictait la consigne. Aucun juge ne l'a encore lue dans son propre
  `qc-conf.md`.

### Skills

- `/forge:qc`, `scripts/parse_output.py verdict` : il admet la ligne unique `SPEC: none (<raison>)`
  et refuse une raison vide ou un `none` mêlé à des lignes `#<ticket>` (#24). Chacun de ses trois
  refus sur `SPEC:` dit ce qui est faux dans la ligne et nomme les deux formes admises, pour que la
  relance du juge suffise (#29). Éprouvé par la suite de tests, sous Linux et dans la CI Windows.
  Sous Linux, il a lu les verdicts `SPEC: none` des revues des PR #39 à #41, lancé à la main depuis
  `main` : l'usine de ce dépôt chargeait encore un parseur qui refuse cette forme.
- `/forge:feature-build`, étape 0, point 5 : « Un seul passage par feature » devient « Une seule
  session par projet ». La session lance `handoff_header.py sessions .`, puis `ListAgents`. Une
  session interactive face à des sessions toutes `bg` leur demande de céder (`yield`) et reprend
  depuis leur passation (`successor-ok`, puis le sauvetage) ; dans tout autre cas, elle envoie sa
  demande à la session en place par `SendMessage` et s'arrête ; une session de fond à qui l'on
  demande de céder draine puis s'arrête (#4). Pas encore éprouvé dans un vrai passage.

### Tests

- `tests/test_handoff.py` : `sessions` sur un registre factice, `HOME` et `USERPROFILE` isolés (pid
  vivant, pid mort, worktree, autre dépôt, entrée illisible, session appelante, et `procStart`
  différent, sous Linux seul par `skipUnless`) ; le code 6 du relais ; `auteur`, l'exclusion du
  prédécesseur et `CLAUDE_HANDOFF_DIR` ; `self`, `yield` et `--yield`, dont une troisième session
  qui ne voit plus la session de fond qui a cédé.
- `tests/test_parse_output.py` : les formes de `SPEC: none` et les deux formes nommées par chaque
  refus.
- `tests/test_plugin_content.py` : les consignes de `qc-conf`, le point 5 de `feature-build`, la
  règle du `README.md`, aucun projet ni aucune personne nommés sous `plugins/forge/`, l'icône (un
  PNG carré de 512 à 2048 px, de moins de 2 Mo) et la licence (`LICENSE` MIT à la racine,
  `"license": "MIT"` dans `plugin.json`).
- La suite compte 158 tests sous Linux, dont 3 sautés, propres à Windows. Elle tourne en CI sous
  Linux et sous Windows.

### Gestes humains

- Aucun geste n'est obligatoire à la montée, en dehors des deux commandes de **Monter de version**.
- Monter l'épingle hors d'un `/forge:feature-build` actif, comme le veut déjà **Monter de
  version**, et plus largement hors d'une chaîne de relais en cours : une passation écrite par
  1.3.0 n'a pas d'`auteur`, et son successeur en 1.4.0 s'arrêterait derrière son prédécesseur
  encore vivant.
- L'humain qui ouvre une session interactive sur un dépôt où une session de fond agit la voit
  drainer puis s'arrêter, au plus `CLAUDE_HANDOFF_DRAIN_MINUTES` minutes. Pour la suivre sans
  l'arrêter : `claude attach <id>`, l'identifiant étant celui que donne `claude agents`.

### Restés dehors

- Le hook `SessionStart` qui nomme, au démarrage d'une session, les autres sessions vivantes du
  dépôt (PR #38, critère 5 de #4) : ACCEPT, en attente d'une fusion humaine, car il touche
  `plugins/forge/hooks/hooks.json`, chemin protégé. #4 n'est donc livré qu'en partie : critères 1
  à 4, 6 et 7.
- Ne plus activer le cache de uv dans la CI (PR #34, #32) : ACCEPT, en attente d'une fusion
  humaine, car elle touche `.github/`, chemin protégé. Rien n'en change pour un projet consommateur.

## [1.3.0] - 2026-10-21

Ce que coûte chaque rôle : un niveau de modèle et un effort de réflexion par agent
(ikoro-labs/forge-archive#10, #12), un audit des jetons pour en mesurer l'effet (#14), et la sortie d'une
suite de tests qui passe raccourcie (#19). Avec trois correctifs : la fermeture d'une session
Windows depuis un job (#3), le dossier de la passation depuis un worktree, et la protection d'une
branche lue dans ses rulesets (#17).

### Agents

- Chaque agent fixe dans son front matter un niveau de modèle et un effort de réflexion, le moins
  cher qui fait le travail : `qc-gate` en `haiku`, effort `low` ; `coder` en `sonnet`, effort
  `medium` ; `qc-conf` et `product-owner` en `opus`, effort `medium` ; `staff-engineer` en `opus`,
  effort `high`. En 1.2.0, `qc-gate`, `coder` et `qc-conf` prenaient le modèle de la session,
  `staff-engineer` et `product-owner` le niveau `fable`. Un niveau est un alias : chaque poste le
  fait pointer vers le modèle et le fournisseur de son choix (`ANTHROPIC_DEFAULT_<NIVEAU>_MODEL`,
  `ANTHROPIC_BASE_URL` vers une passerelle), sans toucher au plugin. `CLAUDE_CODE_EFFORT_LEVEL`,
  posé sur un poste, l'emporte sur l'effort. Le gain n'est pas mesuré, et aucune usine servie par
  un autre fournisseur n'a été essayée.
- `qc-gate` démarre sans `CLAUDE.md` (`omitClaudeMd: true`, Claude Code 2.1.271 et plus) et lit ses
  portes dans `docs/agents/usine.md` par Bash. Le champ retire aussi le `~/.claude/CLAUDE.md` du
  poste et le `CLAUDE.local.md`.
- `qc-gate`, sonde « Contextes obligatoires » : elle prend l'union des checks exigés par les
  rulesets actifs de la base (`rules/branches/<base>`) et par l'ancienne protection de branche.
  Elle ne lisait que la seconde, qui rend `contexts: []` pour une branche que seul un ruleset
  protège : chaque revue sur une telle base rendait un `FAIL` à tort. Les deux lectures ont été
  lancées à la main sur ce dépôt ; la sonde modifiée n'a pas encore tourné dans une vraie revue.
- `qc-gate`, sondes des tests sautés : sur une sortie raccourcie par `trim_output.py`, elle relève
  les sauts dans le journal que nomme la première ligne, puisque l'agent ne reçoit plus le milieu
  de la sortie.

### Hooks

- `trim_output.py` (`PostToolUse`, sur `Bash`), nouveau : pour une commande que nomme la clé
  `trimmed-command` de `docs/agents/usine.md`, une sortie réussie de plus de 60 lignes est écrite
  en entier dans `~/.claude/hooks/state/trimmed/` (les 20 journaux les plus récents gardés, jamais
  celui qui vient d'être écrit), et l'agent n'en reçoit que les 20 dernières lignes de chaque flux,
  avec le chemin du journal. Sans la clé, rien ne change. Une commande en échec arrive entière, à
  condition que son code de sortie le dise : derrière un tube ou suivie de `; echo fini`, une suite
  en échec sort à 0 et se raccourcit. Le hook observe : toute erreur sort à 0, la sortie d'origine
  intacte. Éprouvé avec Claude Code 2.1.305 sous Linux, dans une session `claude -p --plugin-dir` ;
  pas encore sous Windows ni dans une session interactive. Une commande lancée par l'outil
  `PowerShell` n'est pas raccourcie.
- `handoff_trigger.py` : la passation se range sous le nom de la copie principale du dépôt, lu dans
  le fichier `.git` du worktree et son `commondir`, sans lancer git. Depuis un worktree, elle se
  rangeait sous le nom du worktree. Un sous-module garde son propre nom. Les passations déjà mal
  rangées restent où elles sont.
- `handoff_relay.py` : sous Windows, une commande que le relais lance et attend reste dans le job de
  la session ; seul le lancement du successeur demande encore à en sortir, avec son repli. Dans un
  job qui interdit d'en sortir (celui d'un runner GitHub, ou celui d'une session dont le lancement
  a dû se replier), `CreateProcess` levait `OSError` : `--exit-console` mourait au `taskkill` d'une
  session sourde à `/exit`, et `--close` sautait chaque commande de son plan sans fermer la
  session. Éprouvé sur les runners Windows de GitHub seulement.

### Skills

- `/forge:audit-jetons` et son script `scripts/token_audit.py`, nouveaux : les jetons dépensés par
  chaque rôle sur un projet, par modèle et par effort, lus dans les journaux que Claude Code écrit
  déjà (`~/.claude/projects/`, ou `CLAUDE_CONFIG_DIR`), worktrees compris. `--depuis` et `--jusqua`
  bornent la période, `--coupure` compare un avant et un après en jetons par lancement d'agent.
  Aucun prix. Claude Code note la plupart des réponses de sous-agents avant leur fin : leur sortie
  est sous-comptée, et le rapport les compte dans une colonne « Sortie partielle ». Le format des
  journaux n'est pas documenté ; il a été lu dans Claude Code 2.1.302 à 2.1.305. Seul le script a
  tourné sur un vrai poste, sous Linux ; le skill n'a été lancé dans aucune session.

### Tests

- `tests/test_plugin_content.py` : le niveau et l'effort de chaque agent, `omitClaudeMd` sur
  `qc-gate` seul, et la sonde de protection qui lit les rulesets.
- `tests/test_trim_output.py` (12 tests, dont la lecture du journal d'une sortie raccourcie par
  `qc-gate`) et `tests/test_token_audit.py` (16 tests), sur des sorties et des journaux factices,
  `HOME` et `USERPROFILE` isolés.
- `tests/test_handoff.py` : la passation d'une session lancée dans un worktree, rangée sous le
  projet ; sous Windows, `CloseInAJob`, un plan de fermeture qui s'exécute dans un job sans
  `JOB_OBJECT_LIMIT_BREAKAWAY_OK`.
- `tests/test_guard_readonly.py` : `guard_readonly` laisse passer la lecture des rulesets.
- La suite tourne en CI sous Linux et sous Windows, avec `claude plugin validate` sur la
  marketplace et le plugin (`.github/workflows/tests.yml`).

### Gestes humains

- Aucun geste n'est obligatoire à la montée, en dehors des deux commandes de **Monter de version**.
- Un projet qui veut raccourcir la sortie de sa suite de tests ajoute la clé `trimmed-command` à
  son `docs/agents/usine.md` (gabarit `templates/usine.md`).
- Un poste servi par une passerelle ou un autre fournisseur fait pointer chaque niveau
  (`ANTHROPIC_DEFAULT_HAIKU_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_OPUS_MODEL`)
  vers un modèle qu'il sert.

### Restés dehors

- Le cache d'une heure pour le coder (`experimental.cacheTtl: 1h` dans son front matter) : une
  écriture dans ce cache coûte 2 fois le prix d'entrée, contre 1,25 fois pour celui de 5 minutes,
  et aucun journal de ce poste ne montre un lancement de `forge:coder` qui en prouverait le gain.
  Abandonné.
- Le hook de routage des modèles (PR #6) : fermé, remplacé par le niveau de chaque agent (#11).
- Une seule session par projet (#4) : ouvert, pas commencé.

## [1.2.0] - 2026-10-20

La passation drainée sous Windows (ikoro-labs/forge-archive#3) : elle ne tournait que sous Linux, parce que
le relais était un script bash et que les questions de processus lisaient `/proc`.

### Hooks

- `handoff_relay.py` remplace `handoff_relay.sh` : même usage, mêmes codes de sortie (1 à 5),
  mêmes variables, mêmes messages, en Python de la bibliothèque standard lancé par
  `uv run --no-project --quiet python`. La fermeture différée de la session appelante est une copie
  détachée du relais (`--close`), sortie du job de la session sous Windows quand il le permet. Sous
  Windows, l'exécutable `claude.exe` est préféré au lanceur `.cmd`, pour qu'aucun `cmd.exe` ne
  relise le prompt du successeur ; une session interactive y reçoit `/exit` dans sa console
  (`--exit-console`), et n'est tuée qu'au bout de 15 secondes, le relais coupant alors lui-même le
  suivi de la souris : essayée tuée d'emblée par `taskkill /F`, elle avait laissé chaque mouvement
  de souris s'écrire dans le shell. Une session de fond est arrêtée par `claude stop` puis
  `claude rm`, ses fenêtres `claude attach` fermées d'abord. `CLAUDE_HANDOFF_TERMINAL` accepte
  `wt.exe`. Le nom du compteur du jour remplace aussi `\` et `:` d'un chemin Windows.
- Le relais reconnaît une session interactive au registre de Claude Code
  (`~/.claude/sessions/<pid>.json`, `"kind": "interactive"`) : elle porte elle aussi
  `CLAUDE_CODE_CHILD_SESSION=1` (Claude Code 2.1.304), et la 1.1.0 la traitait en session de fond.
- `feature` ne compte que ses identifiants `F-NNNN` : essayé sous Windows, un « aucune (demande
  ponctuelle) » avait donné au successeur le seuil de 400 k. La consigne du hook le dit.
- `CLAUDE_HANDOFF_CLOSE_DRY_RUN` : `0`, `false`, `no`, `off` ou vide laissent le relais à blanc
  coupé ; toute valeur non vide l'allumait, `0` compris.
- `handoff_header.py` : `process_alive`, `process_start`, `parent_pid` et `ancestors` répondent par
  `/proc` sous Linux et par l'API Win32 (`ctypes`) sous Windows ; ailleurs, un processus compte pour
  vivant. Le verrou d'un worktree d'agent est lu avec ou sans heure de départ : Claude Code n'en
  écrit pas sous Windows (`claude agent <nom> (pid N)`), et l'ancienne expression, qui l'exigeait,
  aurait compté pour vivant tout verrou, même d'un agent mort ou d'une autre session. Sans heure, un
  pid vivant vaut détenteur.
- `handoff_trigger.py` : la consigne lance le relais par `uv run --no-project --quiet python`, et
  la liste des agents en vol passe par `handoff_header.ancestors`. Le prompt du successeur ne cite
  plus `python3`, qui sous Windows est un alias du Microsoft Store.
- `CLAUDE_HANDOFF_DIR` : dossier des passations, `~` et variables développés, par défaut
  `~/.claude/hooks/state/handoffs` comme avant. Essayé sur un poste Windows sous politique gérée :
  le hook s'est déclenché, mais la session n'a pas pu écrire la passation, l'outil Write étant
  refusé sous tout dossier `.claude` ; le relais a répondu `handoff document not found`. Les
  marqueurs et compteurs, écrits par les hooks eux-mêmes, restent dans `~/.claude/hooks/state`.

### Tests

- `tests/test_handoff.py` : le relais tourne sous Windows comme sous Linux (seul git est requis),
  sur un `claude` simulé en Python ; verrou lu avec et sans heure de départ ; processus vivant,
  fini, et ancêtres d'un enfant ; détenteur mort qui libère son worktree ; passation sous
  `CLAUDE_HANDOFF_DIR`, variable développée, marqueur resté dans l'état ; plan de fermeture d'une
  session interactive et d'une session de fond à blanc, registre des sessions ; `feature` en prose
  à 150 k ; `DRY_RUN=0` coupé ; sous Windows, `/exit` tapé dans la console cachée d'une session
  simulée, et session sourde à `/exit` tuée. Les tests isolent `USERPROFILE` comme
  `HOME`, sans quoi sous Windows ils écrivaient dans le vrai `~/.claude/hooks/state`, et ne passent
  plus aux relais les variables `CLAUDE_` de la session qui les lance. `enterContext` (Python 3.11)
  cède la place à `patch.start` : la suite tourne sous le Python 3.10 que `uv` peut choisir.

### Gestes humains

- La règle de permission qui autorisait `bash …/hooks/handoff_relay.sh` vise désormais
  `uv run --no-project --quiet python …/hooks/handoff_relay.py` (README, **Gestes humains**, point 5).

## [1.1.0] - 2026-10-20

La passation drainée d'une session à sa limite de contexte (ikoro-labs/forge-archive#3), décidée dans
un projet qui utilise forge, puis adoptée par les autres. Le plugin devient la source des scripts qui vivaient en copie dans `~/.claude/hooks`.

### Hooks

- `handoff_trigger` (`UserPromptSubmit`, `PostToolUse`) : au seuil de contexte, la session ne
  lance plus rien et attend ses agents (drainage, point A) ; plafond dur au seuil plus 35 k jetons
  ou 45 minutes après le premier avis, avec la liste `sauvetage`. Seuil
  `CLAUDE_SESSION_TOKEN_LIMIT`, 150 k par défaut. Filtre `agent_id` : un sous-agent n'est jamais
  averti. Le hook se tait tant que `~/.claude/settings.json` déclare encore une copie hors
  plugin, pour qu'aucun avis n'arrive deux fois. `hooks_version` de l'en-tête est lu dans
  `plugin.json`. Le skill `handoff` de l'utilisateur n'est cité que s'il existe. La consigne
  rappelle qu'un agent relancé par `SendMessage` ne reverrouille pas son worktree et doit figurer
  sous `en_vol`.
- `handoff_relay.sh` : refuse le relais (code 5) tant qu'un agent de la session est vivant ou que
  `en_vol` est non vide, `--force` seulement avec `sauvetage` non vide (point B) ; plafond du jour
  par projet (code 3), compteur avancé après les contrôles seulement ; écrit `successeur` et
  `seuil` dans l'en-tête, arrête puis supprime la session fermée (`claude stop`, `claude rm`,
  point C). Le successeur démarre à 400 k quand la passation porte une feature, à 150 k sinon
  (point F). Fenêtre de terminal optionnelle par `CLAUDE_HANDOFF_TERMINAL`, aucun terminal câblé ;
  nom de session horodaté.
- `handoff_header.py` : valide le front matter de la passation (point E : onze clés), écrit le
  successeur, dit à une session de relais si elle est le successeur désigné (code 3 sinon), liste
  les worktrees d'agents dont le processus tient encore le verrou.
- État et passations hors du cache du plugin : `~/.claude/hooks/state/`, passations sous
  `handoffs/<projet>/<date>-r<N>.md`.

### Agents

- `forge:coder` : un commit Conventional Commits poussé par critère vert, jamais « wip » (point
  D) : ce qui est poussé se reprend quand la session qui l'a lancé se ferme.

### Tests

- `tests/test_handoff.py` : en-tête invalide (2), agent vivant de la session (5) et agent d'une
  autre session ignoré, `en_vol` (5), `--force` sans `sauvetage` (5), plafond du jour (3) sans
  mouvement du compteur, seuil 400 k avec feature et 150 k sans, même hérité de 400 k, étapes
  drain et hard, copie hors plugin, relais à blanc (`CLAUDE_HANDOFF_CLOSE_DRY_RUN=1`) et relais
  réel sur un `claude` simulé.

## [1.0.0] - 2026-10-19

Première version : la partie générique de l'usine Forge telle qu'elle vivait dans les projets qui
l'utilisaient, plus les capacités que l'un d'eux avait et que Forge n'avait pas. Tout ce qui est propre à un
projet en est sorti : chaque élément qui en dépendait lit désormais la clé correspondante de
`docs/agents/usine.md`, et une clé absente rend l'étape « sans objet », jamais `PASS`.

### Agents

- `forge:coder` : un ticket jusqu'à sa PR, en test-first et dans son worktree, sans la relire ni
  la fusionner ; bloc `RESULT` final, `BLOCKED` sur toute ambiguïté ; mode sync pour une PR en
  retard sur sa base, mode correction pour les `BLOCKER` d'un verdict.
- `forge:qc-gate` : le mesureur de la revue, sondes dans un ordre fixe, rejeu dans une copie de la
  tête, `NOT RUN` jamais `PASS`.
- `forge:qc-conf` : le juge, deux axes (standards, spec du ticket), constats `BLOCKER`,
  `MINOR`, `NOTE`, deux tours au plus.
- `forge:staff-engineer` et `forge:product-owner` : les décideurs délégués de la technique et du
  produit, en lecture seule, qui tranchent selon la matrice de décision du projet ou disent quelle
  case réserve la question à un humain.

### Skills

- `/forge:qc` : revue en deux temps, verdict et rapport postés sur la PR, fusion sur ACCEPT, chemins
  protégés laissés à un humain.
- `/forge:feature-build` : l'aval d'une feature, chaque ticket prêt confié à `forge:coder`, revue
  par `/forge:qc`, questions passées aux décideurs délégués.
- La chaîne des features, de l'idée à la livraison : `/forge:feature-new`,
  `/forge:feature-brainstorm`, `/forge:feature-frame`, `/forge:feature-spec`,
  `/forge:feature-design`, `/forge:feature-accept` (réservé à un humain), `/forge:feature-verify`,
  `/forge:feature-close` et `/forge:feature-status`.
- `forge:codebase-design`, `forge:domain-modeling` et `/forge:improve-codebase-architecture`,
  adaptés de mattpocock/skills (licence dans `plugins/forge/THIRD_PARTY_NOTICES.md`).

### Hooks

- `guard_git` : la partie générique (commit ou push sur `main`, force-push, `branch -D`,
  `reset --hard`, `clean -f`, `--no-verify`, fusion sans checks verts, ticket en `Refs` fermé par
  la fusion).
- `guard_coder` : filtré sur `agent_type == "forge:coder"`, refuse au coder la fusion, la revue,
  l'édition des tickets et le skill `qc` sous ses deux noms, `forge:qc` et `qc`.
- `guard_readonly` (G1) : les juges et les décideurs ne modifient rien ; liste blanche pour
  `forge:qc-conf` et les décideurs, liste noire pour `forge:qc-gate`, étendues par les clés
  `readonly-agent` et `readonly-command`.
- `guard_pause` (G7) : tant que `.claude/PAUSED` existe, aucun agent n'est lancé.
- `after_write` : aucun tiret cadratin au-delà de la tolérance du fichier (clé
  `em-dash-allowances`).

### Scripts, gabarits et tests

- `scripts/parse_output.py` (G19) : lit le `RESULT` du coder et le verdict du juge, et dit
  exactement ce qui ne va pas, pour une seule relance.
- `templates/usine.md` : le gabarit de `docs/agents/usine.md`, avec chaque clé que lisent le plugin
  et ses hooks.
- `templates/adr.md` et `templates/features/` (protocole, idée, séance, cadrage, spec, design,
  recette, livrée).
- `tests/` : les tests des hooks, du parseur et de la configuration, et le test des noms cités
  (G9) : tout `forge:<nom>` cité dans le plugin désigne un agent ou un skill qui existe.

### Restés hors du plugin

- G3, G4, G5, G8 et G15 : encore en cours dans le projet qui les porte ; ils arriveront par une
  montée de version.
- G6 et G18 : demandent une décision qui n'est pas prise.
- G13 : demande un accès réseau que les hooks n'ont pas.
- Le contrôleur `factory/` d'un projet, son contrat de revue d'architecture
  (`docs/architecture/reviews/<FEATURE-ID>.json`) et `python -m factory prepare` : propres à ce projet.
- Les skills de domaine, l'arbitre de domaine, `run-app` et les skills propres à un projet :
  chacun applique les règles de son projet. Un projet les garde dans `.claude/` et les désigne par les clés `domain-skill`,
  `domain-rules`, `review-grid` et `domain-arbiter`.
- Les gardes de CI, `scripts/features.py`, `ci_local`, le modèle de PR et les hooks git : lus par la
  CI, GitHub ou git, qui ne chargent aucun plugin ; ils restent en copie dans chaque dépôt.
- Les gestes de propriétaire de `guard_git` (runners, variables, protection de branche, Dependabot)
  : propres à chaque projet, dans ses hooks de `.claude/settings.json`.
- ruff et Prettier après une écriture : chaque projet formate dans ses propres hooks.
