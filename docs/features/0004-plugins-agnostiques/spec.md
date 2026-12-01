---
feature: F-0004
document: spec
statut: accepte
accepte_par: ikoro-labs
accepte_le: 2026-12-01
accepte_via: agent-autonomy
destinataires: relecture métier, puis agent d'implémentation
base: b688e2e
date: 2026-11-30
---

# F-0004 : spécification

Cette spec couvre le premier incrément : EXI-15, EXI-16 et EXI-17. Le cadrage est repassé en revue
pour intégrer les réponses humaines du 2026-11-30, consignées dans
`seances/2026-11-30-ikoro-labs-spec.md`. Cette séance est la source des faits nouveaux cités ici ;
les pages publiques n'ont pas été relues par cette session.

Le cadrage amendé s'accepte avant cette spec, et la spec avant les tickets (protocole §3 et §6).
Les modalités sans réponse humaine ont été tranchées le 2026-12-01 par les agents décideurs (§18) ;
la séance du 30, tour 2, en garde la trace. Seules les trois réponses de `reponses.md` sont de
nouvelles demandes humaines.

## 1. Stories

1. En tant qu'humain du dépôt, je veux les cas Codex et Kimi Code, avec les
   mêmes protections et des preuves séparées, jusqu'à une PR en brouillon relisible.
2. Je veux des équivalents de modèles par niveau, proposés par outil et remplaçables dans `usine.md`.

## 2. Critères d'acceptation

Tests et sondes ci-dessous sont à construire. Aucun essai d'agent n'est prouvé ici. A1 à A8 et A10
s'appliquent séparément à Codex et Kimi ; une preuve Codex ne vaut pas preuve Kimi. Les précisions
du §7 lient A1 à A10 et C01 à C07 sans en retirer.

| # | Story | Étant donné | Quand | Alors |
|---|---|---|---|---|
| A1 | 1 | Ticket unique ouvert et prêt, racine de contrôle résolue | Lancement explicite | Pause du checkout principal, accès manquant ou verrou pris bloque avant l'agent. Acquisition atomique commune au dispatch et aux deux outils ; deux lancements concurrents du même ticket ne produisent qu'un agent. Verrou tenu jusqu'au terme ; un verrou mort n'est levé que par la reprise manuelle (§7, précision 1). Tick Claude et `dispatch-command` inchangés ; `agent-autonomy` seul n'autorise rien. |
| A2 | 1 | Protections codées par Codex | Le lanceur sonde avant l'agent | Seuls les fichiers du ticket dans le worktree sont inscriptibles ; hors worktree, `/tmp`, `TMPDIR`, métadonnées Git, gardes, configurations et scripts de confiance refusés. Sonder aussi altération temporaire puis restauration, suppression, renommage et remplacement par lien. Sockets Unix (Docker, agent SSH, D-Bus, systemd) refusés ou invisibles. Réseau des commandes Codex coupé ; sous Kimi, enfermement fourni par nous limitant le réseau au fournisseur ; connexion locale témoin et hors fournisseur refusée. Preuve absente ou contraire bloque. |
| A3 | 1 | Agent terminé, en erreur ou limité | Le lanceur arrête et attend tous ses descendants, retire leurs écritures, puis fige le résultat | Inventaire complet : suivis, non suivis même ignorés, contenus, types, modes, suppressions et anciens/nouveaux chemins des renommages. Chaque chemin est comparé aux interdits de la base de confiance. Diff vide, chemin interdit, descendant survivant ou écriture concurrente bloque. Sonder chaque cas, dont un enfant écrivant après le retour du parent. Aucune publication depuis le worktree mutable. |
| A4 | 1 | Arbre figé validé sous verrou | Le lanceur publie | Lui seul peut commit, push et créer la PR en brouillon, exactement depuis cet arbre. Quatre sondes distinctes depuis l'agent : commit ordinaire, push ordinaire de branche, création de PR et invocation directe du publieur, toutes refusées sans effet ; variantes shell/API ne donnent aucun droit supplémentaire. Aucun script ne fusionne. |
| A5 | 1 | Tentative commencée | Fin ou échec d'une étape | Un état terminal nommé (§16), étape et erreur nommées, outil/version, ticket, base, identifiant de l'arbre figé, chemins et codes des contrôles ; références des effets de publication déjà réussis. Ni commande complète, secret ni prompt. |
| A6 | 1 | Les protections de la section 7 sont installées | Chaque sonde réelle tente le geste interdit | Chaque garde s'applique au rôle et refuse le geste attendu ; événements utiles expurgés, décision et effet réel sont consignés par outil. Une fixture Claude ne suffit pas. Une charge ou un rôle illisible refuse. |
| A7 | 1 | Un garde est volontairement planté, puis rendu trop lent | La sonde tente le geste sous chaque outil, y compris son lancement sans interface | Le traducteur rend chaque échec du garde en refus explicite avant le délai de l'hôte. La sonde relève aussi le résultat réel si le traducteur lui-même plante ou dépasse ce délai. Si le geste passe, ce fait est écrit et l'essai reste bloqué ; aucun refus n'est présumé. |
| A8 | 2 | Table et réglages §6 | Résolution puis interrogation de l'offre installée | Tous rôles, niveaux, sync, escalade et efforts résolus ; priorité projet vérifiée, clé absente et doublon testés. Modèle absent, offre illisible ou non vérifiée bloque sans substitution silencieuse, avec outil, identifiant et erreur nommée. |
| A9 | 1, 2 | Base Claude avant incrément | Après chaque unité §11 | Suite Linux complète sans changement d'attente ; fixtures de décisions/sorties Claude identiques, sept en-têtes et défauts Claude inchangés, tick inchangé ; validation du dépôt et plugin, essai Claude avant/après. Windows : preuve manuelle datée sur la même révision, ou « non exécuté », jamais déduite d'un job sauté. |
| A10 | 1 | Arbre figé incluant écritures shell et correctifs multifichiers | Avant tout commit, push ou création de PR | Rejeu de format, lint, prose et contrôles documentaires applicables sur tous les fichiers livrés, plus contrôles du ticket. Contrôle absent attendu, rouge, illisible ou modification par un contrôleur bloque ; si formatage nécessaire, nouveau gel et rejeu complet. Une sonde rouge sur fichier créé par shell puis correctif multifichier empêche toute publication. |

Preuves à ajouter sous `tests/` : `test_codex_trial.py` et `test_kimi_trial.py` pour A1 à A7 et A10,
`test_adapter_models.py` pour A8 ; sondes réelles propres à chaque outil pour A1 à A7 et A10.
A9 : suite `tests/`, fixtures Claude et relevés locaux/CI ; aucun essai ni preuve Windows inventé.
Les tests simulent refus, panne, délai et absence d'accès ; ils ne remplacent pas ces sondes.

## 3. Éléments de la source

Source : cadrage historique et amendement §9. Aucun élément écarté.

| Identifiant | Application à cet incrément | Preuve ou report |
|---|---|---|
| EXI-15, EXI-16 | Codex et Kimi, protections construites par Codex | Story 1, A1 à A8, A10 ; critères adoptés (O-T1), cibles humaines |
| EXI-17 | Modèles et efforts | Story 2, A8 |
| EXI-05 | Refus des gardes sur entrée illisible | A6, A7 ; extraction du coeur reportée au lot A |
| EXI-06 | Non-régression Claude dès cet incrément | A9 ; extraction complète reste au lot A |
| EXI-07 | En-têtes Claude préservés, table de modèles | A8, A9 ; source neutre reportée au lot A |
| EXI-12 | Documenter toute nouvelle clé et passer la session | U6 (§11), revue du gabarit, docs, sessions et journal |
| EXI-01, EXI-02, EXI-03, EXI-04, EXI-08 | Carte, manifestes, skills, chemins, orchestration | Différés au lot A |
| EXI-09, EXI-10, EXI-11, EXI-13 | Adaptateurs complets, essai global, instructions partagées, Antigravity | Différés au reste des lots A/B ; seul essai borné Codex/Kimi ici |
| EXI-14 | Fournisseur à poids ouverts | Différé au lot C |

## 4. Exigences atomiques (`EXI-nn`)

| Identifiant | Exigence | Critère mesurable | Classement | Niveau de preuve | Lot |
|---|---|---|---|---|---|
| EXI-15 | Essayer Codex avec gardes sur un ticket désigné | Protections codées par Codex ; A1 à A8 et A10 avant ticket réel, A9 sans régression | obligatoire | P | premier incrément du lot B |
| EXI-16 | Essayer Kimi avec les mêmes protections | Accès pris, A1 à A8 et A10 sous Kimi, A9 sans régression ; sondes avant ticket réel | obligatoire | P | même incrément, après Codex par défaut |
| EXI-17 | Brancher des modèles par niveau et outil | A8 prouvé pour tous les rôles, remplacements et modèle indisponible | obligatoire | P | même incrément |

**Décision (product-owner, P2/P3), O-P1, ordre et borne.** Codex passe avant Kimi. Chaque cas porte
sur un seul ticket, désigné par l'humain et lancé explicitement. Il réussit quand le lanceur a créé
une PR en brouillon (état `PUBLIE`). Un autre état terminal ne ferme pas le cas, et une nouvelle
tentative demande une nouvelle demande de l'humain. Avant le ticket réel d'un outil, A1 à A8 et A10
sont prouvés pour cet outil, et A9 ne montre aucune régression. Le cas Codex vise le 2026-12-28,
sans date garantie. Le cas Kimi reste dans l'incrément et n'a aucune date tant que l'accès n'est pas
pris. L'essai Kimi sur ticket réel vient après la première tentative Codex sur ticket réel, ou dès
que le cas Codex attend un geste humain ou une preuve manquante, ou qu'il est suspendu. Une arrivée
précoce de l'accès Kimi ne change pas cet ordre. Au 2026-12-28, sans PR en brouillon sous Codex, le
seul cas Codex est suspendu à l'état atteint, sans sortir du périmètre : l'écart est consigné sur
#395 et la suite de l'accès Codex se décide au vu de l'essai.

## 5. Contrôles codés (`Cnn`)

Modalités : décisions O-T1 (staff-engineer, T5) et O-T2 (staff-engineer, T4), précisées au §7.

| Identifiant | Contrôle | Effet |
|---|---|---|
| C01 | Résoudre racine commune, lire pause, acquérir le verrou atomique du ticket via `agent_lock.claim`, vérifier accès, ticket et preuves | A1 ; pas de simple test d'absence ; tout verrou existant, mort ou illisible compris, bloque jusqu'à la reprise manuelle (§7, précision 1) |
| C02 | Charger la politique depuis la base de confiance, rendre gardes/configurations/scripts immuables et inaccessibles en écriture à l'agent ; sonder réseau et écritures | A2 ; Codex : `/tmp` et `TMPDIR` non inscriptibles, par `sandbox_workspace_write.exclude_slash_tmp` et `exclude_tmpdir_env_var` à `true` ou par un profil de permissions, un seul système à la fois ; aucun réglage ne vaut preuve |
| C03 | Arrêter les descendants, révoquer leurs écritures, inventorier et figer l'arbre ; comparer les deux chemins des renommages, suppressions et non suivis aux `protected-path` de la base ; rejouer tous contrôles sur le gel | A3, A10 ; politique et contrôleurs ne viennent jamais des fichiers modifiés par l'agent |
| C04 | Traduire charge/rôle/décision et borner le garde avant le délai de l'hôte ; sonder aussi panne/délai du traducteur | A6, A7 ; refus réel exigé |
| C05 | Résoudre et vérifier modèle/effort selon §6 | A8 ; offre absente ou invérifiable bloque |
| C06 | Avant chacun des gestes commit, push, création de PR : relire pause, vérifier verrou, intégrité du gel et contrôles verts de ce gel ; droits détenus seulement par le lanceur | A4 ; aucun droit, jeton, configuration Git inscriptible ni canal d'appel du publieur pour l'agent |
| C07 | Attendre toute fin de processus/écriture, terminer le nettoyage, écrire l'état terminal puis libérer seulement son propre verrou par identité de tentative | A5 ; si nettoyage incertain, verrou conservé et intervention nommée ; effets déjà publiés consignés |

## 6. Gabarits et conventions (`Gn`)

| Identifiant | Structure | Règles |
|---|---|---|
| G1 | Une invocation, un outil, un ticket, un relevé par étape | Aucun choix de ticket par le modèle ni lancement par le tick |
| G2 | Branche dédiée et PR en brouillon après contrôles | Script seul publie ; humain seul fusionne |
| G3 | Table unique niveau, rôle, outil, modèle, effort | Équivalents adoptés ci-dessous, remplaçables explicitement dans `usine.md` ; révision de Q10, qui ne fixait aucun modèle sans clé |

| Niveau | Rôles ou mode | Claude | Codex | Kimi |
|---|---|---|---|---|
| fort | escalade du coder au tour 3 | opus | gpt-6-astra | k3.1-pro |
| courant | coder, qc-conf, review-judge, review-recheck, product-owner, staff-engineer | sonnet | gpt-6.1-sol | k3-256k |
| léger | qc-gate, coder en synchronisation sans conflit | haiku | gpt-6-luna | kimi-for-coding |

Efforts des en-têtes actuels : coder, review-judge et staff-engineer `high` ; qc-conf,
review-recheck et product-owner `medium` ; qc-gate `low`. Sous Kimi, `medium` devient `high`.
A8 vérifie cette traduction, les trois niveaux, les sept rôles et les deux modes du coder.
Les en-têtes Claude restent inchangés. L'escalade et la synchronisation gardent l'effort `high` du
coder.

**Décision (staff-engineer, T4), O-T2.** La table G3 et les efforts sont adoptés. La table est un
contenu du plugin, comme les en-têtes Claude, et non la valeur par défaut d'une clé. `adapter-model`
est une clé répétable et libre de `docs/agents/usine.md`, ligne `<outil> | <niveau> | <modèle>` ;
outils `codex`, `kimi` ; niveaux `fort`, `courant`, `leger`. Clé absente : le remplacement rend
« sans objet (clé `adapter-model` absente) », jamais `PASS`, et G3 s'applique. Trois champs
exactement, modèle non vide, sans `|` ni espace. Toute ligne invalide, quel que soit l'outil, ou deux
lignes pour le même couple (outil, niveau) rend `CONFIG_INVALIDE` avant tout lancement. Une ligne
remplace ce seul couple, pour tous ses rôles. La clé se lit dans la base de confiance figée, jamais
dans l'arbre de travail. Ni réglage par rôle, ni argument de lancement, ni remplacement d'effort ;
Claude ignore la clé ; la traduction d'effort Kimi suit la résolution. La PR qui introduit la clé la
documente (gabarit, `docs/`, passation, journal) et la teste. La politique est résolue avant le
lancement et conservée hors des écritures de l'agent.

Offre (A8) : modèle et effort sont toujours passés explicitement. Un couple modèle et effort non
proposé rend `MODELE_ABSENT` ; une offre illisible, ou une disponibilité non vérifiable pour le
compte, rend `OFFRE_ILLISIBLE`. Un cache, une page de documentation ou la seule liste des modèles
configurés ne prouvent pas la disponibilité.

Défauts issus des notes du 2026-11-30 : `codex debug models` sur 0.163.0-alpha.10.2 propose les trois
modèles retenus. La [page des modèles Codex](https://developers.openai.com/codex/models) cite aussi
gpt-6.2-astra et gpt-6.2-sol, absents de cette offre installée : A8 doit les refuser sur cette version.
La [page des modèles Kimi](https://www.kimi.com/code/docs/en/kimi-code/models.html) cite les choix
Kimi et les efforts ; leur disponibilité pour l'accès futur n'est pas éprouvée. Ces équivalents
sont des propositions par niveau, sans preuve de qualité égale entre fournisseurs.

## 7. Déroulé pas à pas

1. Arbitrages O-P1, O-T1, O-T2 et O-D1 : rendus le 2026-12-01 (§18).
2. Faire accepter le cadrage amendé puis la spec. Les futurs tickets disent explicitement :
   **protections codées par Codex** (réponse 1), y compris celles nécessaires aux essais Kimi.
   #395 commentaire 7281702803 lève l'attente F-0003 ; la dépendance envers #402 / PR #467 est
   celle de la précision 10.
3. Construire et sonder les protections par outil avant ticket réel, y compris sans interface.

| Protection | Sonde exigée, sans présumer le comportement actuel |
|---|---|
| Politique d'essai et `guard_coder` | Quatre refus A4 séparés ; `guard_coder` actuel admet commit ordinaire, push de branche et création de PR |
| `guard_git` | Push main, forcé et fusion refusés ; compléter par séparation effective des droits A4 |
| `guard_infra` | Commande d'infrastructure refusée |
| Pause | Racine de contrôle = checkout principal du même dépôt, chemin absolu résolu par le lanceur depuis les métadonnées Git de confiance, jamais depuis le `cwd` de l'agent ; `<racine>/.claude/PAUSED` lu avant lancement et chaque publication ; pause posée au principal puis lancement depuis worktree refusé |
| `guard_coder_model`, `guard_agent_clock` | Modèle/effort illégal et geste hors délai refusés ; identité/horloge attribuables ; limites `run-limits`, `run-budget`, `agent-clock` lues depuis la politique de confiance |
| `after_write` et contrôles finaux | Hook informatif après écriture, qui n'annule pas celle-ci ; shell et correctifs sans `file_path` couverts par rejeu A10 |
| Traducteur, enfermement, fichiers de confiance | A2, A6, A7 ; essayer aussi écriture temporaire puis restauration et appel direct au publieur |

4. L'humain désigne un ticket et demande l'essai. C01/C05 passent avant l'agent ; isoler son
   worktree et désactiver tout outil externe, MCP ou plugin non couvert par les protections.
   Le verrou utilise l'espace du dispatch, identifié par la racine de contrôle commune, hors des
   écritures de l'agent ; ce n'est pas un fichier propre au worktree. Le lanceur en reste le
   propriétaire vivant jusqu'au terme, sans transférer sa propriété au processus de l'agent.
5. Après retour ou erreur : arrêter tous descendants, confirmer leur fin, retirer les écritures,
   copier l'inventaire complet vers un espace du lanceur hors des écritures de l'agent et le figer
   (contenus, types, modes et empreintes). Aucun écrivain résiduel autorisé. Contrôles et publication
   utilisent exclusivement ce gel ; toute mutation invalide la validation, sans poursuivre.
6. Rejouer C03/A10 sur ce gel. C06 précède séparément commit, push et création de PR en brouillon ;
   le commit a exactement l'arbre validé. Consigner aussi les étapes déjà publiées en cas d'échec
   partiel, sans relance ni suppression automatique. C07 termine la tentative ; humain seul fusionne.

**Précisions, Décision (staff-engineer, T5), O-T1.** C01 à C07 et A1 à A10 sont adoptés, aucun retiré
ni assoupli. Les précisions suivantes les lient sans en retirer (voie sûre : T2 ; fusion : H1 ;
comptes ou permissions : H3).

1. Verrou (A1, C01, C07). Le verrou d'une tentative est à reprise manuelle : `agent_lock.claim` le
   refuse, propriétaire mort et dispatch compris. Le lanceur le lève sur commande explicite, après
   preuve qu'aucun processus de la tentative ne survit et rapprochement des effets de publication. Il
   compte dans les places occupées ; ses zones, celles du ticket, sont vérifiées (`zones_held` ; clé
   `zones` absente : sans objet). Les verrous Claude sont inchangés.
2. Racine. Le lanceur vérifie que la racine obtenue est le checkout principal du même dépôt. Le repli
   de `main_checkout_path` sur le chemin reçu vaut `RACINE_INVALIDE`.
3. Enfermement (A2, C02). « Fichiers du ticket » désigne le contenu du worktree dédié au ticket. Les
   `protected-path` de la base, les gardes, configurations et scripts de confiance y sont en lecture
   seule. Le lanceur s'exécute depuis une copie de la base de confiance, hors du worktree. Tous les
   refus d'A2 restent ; les sockets Unix (Docker, agent SSH, D-Bus, systemd) sont en plus refusés ou
   invisibles. C02 exige l'effet, quel que soit le système de réglage de Codex, un seul à la fois. La
   configuration et les règles de l'utilisateur sont isolées, la configuration effective vérifiée.
   Aucune option ne contourne bac à sable, approbations ou confiance des hooks. Sous-agents,
   recherche web hébergée, MCP et plugins non couverts sont désactivés. Sans preuve, y compris hors
   Linux, l'essai refuse.
4. Descendants (A3). Le confinement permet d'observer qu'il est vide (espace de PID ou cgroup v2). Un
   groupe de processus ne suffit pas. Une sonde lance un enfant qui change de session (`setsid`).
5. Droits (A4, C06). Les quatre refus viennent de la séparation des droits, sondée, jamais d'un hook
   seul : réseau coupé ou limité au fournisseur, métadonnées Git en lecture seule, aucun identifiant
   de publication lisible ni hérité (jeton GitHub, clé SSH, aide d'identification git, variables
   d'environnement). L'accès au fournisseur que l'enfermement laisserait lisible est une limite à
   déclarer.
6. Gel et contrôles (A3, A10). L'arbre publié contient les fichiers suivis et les non suivis non
   ignorés selon les exclusions de la base, suppressions comprises. Les ignorés sont inventoriés et
   contrôlés, jamais publiés. Les contrôles tournent sur une copie jetable de cet arbre exact, dans un
   enfermement sans réseau ni identifiant, avec des dépendances préparées par le lanceur depuis la
   base. L'intégrité du gel est ensuite revérifiée. La publication n'exécute aucun hook ni filtre venu
   de l'arbre. Tout changement sous `.github/` vaut `CHEMIN_INTERDIT`.
7. Publication hors hooks. Le lanceur applique lui-même les verdicts de `guard_pr_cap`,
   `guard_cases`, `guard_ticket_budget` et le contrôle du corps de PR (clé absente : sans objet). Il
   impose lui-même modèle, effort et limite de temps.
8. Rôle et hooks (A6, A7). Le lanceur fixe le rôle (une session, un rôle) et le transmet par un canal
   que l'agent n'écrit pas ; absent ou illisible, le garde refuse. Chaque lancement sonde le
   chargement des hooks. Chaque geste protégé a aussi une barrière hors du hook (enfermement ou
   lanceur). Un geste « passe » quand son effet interdit se produit ou que la sonde ne peut pas
   l'exclure. Un geste qui passe, garde planté, lent ou traducteur en panne, bloque l'essai de cet
   outil.
9. Chaque fichier neuf qui porte une protection (lanceur, publieur, traducteur, politique
   d'enfermement) entre dans les `protected-path` et dans `CODEOWNERS` par la PR qui le crée,
   fusionnée par l'humain.
10. Dépendance #402 / PR #467. Aucune dépendance fonctionnelle : A4 et C06 tiennent sans
    `merge_grant`. L'acceptation de la spec et les tickets sans fichier partagé n'attendent pas.
    Chaque fichier que #467 modifie est une dépendance nommée du ticket F-0004 qui le modifie : ce
    ticket attend la fusion ou la fermeture de #467, ou revient au travailleur qui porte aussi #467.
    Un seul écrivain à la fois sur ces fichiers et sur `plugins/forge/hooks/`. Les critères de #402
    n'entrent pas dans F-0004, aucune PR nouvelle ne reprend ses points, et un tour 4 de #467 demande
    l'accord du mainteneur.
11. Restent à l'humain : la fusion de tout chemin protégé (H1) ; tout compte, jeton, utilisateur
    système, réglage système ou du dépôt (H3). Aucun n'est présumé nécessaire ; si une sonde l'exige,
    l'essai reste bloqué et la demande lui revient. L'accès Kimi et son budget, la suite de l'accès
    Codex et l'accord du tour 4 de #467 sont aussi ses gestes.

Raison, relevée le 2026-12-01 à la tête `b6ce644` : avec le code actuel, A1, A2, A3, A4, A6, A7 et
A10 ne tiennent pas tels quels (un verrou mort est repris ; `guard_coder` est inerte hors
`forge:coder` et admet commit, push et `gh pr create` ; un groupe de processus se quitte ; la
documentation Codex ne donne pas l'identité d'agent au hook ; les hooks Kimi laissent passer après
panne). Ces critères sont réalisables en principe sous Linux avec les précisions, prouvés par aucune
sonde. Sources : `docs/agents/decisions.md:36`, `plugins/forge/hooks/agent_lock.py:201-225`,
`guard_coder.py:36-38,511-512`, `handoff_header.py:286-298,478-506`.

## 8. Rôles

| Rôle | Fait | Ne fait pas |
|---|---|---|
| Humain | Désigne le ticket, demande l'essai, fournit l'accès Kimi, relit et décide de la fusion | Ne délègue pas la fusion |
| Lanceur déterministe | Vérifie, enferme, lance, contrôle et publie si autorisé | Ne choisit pas le ticket et ne juge pas le diff par un modèle |
| Agent Codex ou Kimi | Modifie les fichiers du ticket dans son worktree | Ne commite, ne pousse, ne publie ni ne fusionne ; `agent-autonomy` seul ne l'autorise pas |

## 9. Décisions prises et leur date

Demandes humaines nouvelles, source unique `reponses.md` :

| Date | Demande ou fait | Origine |
|---|---|---|
| 2026-11-30 | Protections obligatoires, à faire coder par Codex ; voie sans gardes écartée | Réponse 1 |
| 2026-11-30 | Claude, Codex et Kimi couverts ; accès Kimi pas encore pris | Réponse 2 ; accès : prérequis matériel |
| 2026-11-30 | Proposer et brancher les équivalents de modèles | Réponse 3 |
| 2026-11-30 | Attente F-0003 levée pour toute F-0004 | Fait relayé sur #395, commentaire 7281702803 |

L'ordre, les critères, les protections, la borne brouillon, la dépendance #402 et le découpage sont
tranchés le 2026-12-01 par les agents décideurs (§18), jamais attribués à l'humain. Les décisions
historiques restent au cadrage §7, sans réécriture.

## 10. Critères transverses

- A1 à A8 et A10 sont requis par outil ; A9 protège Claude dès cet incrément ; aucun lancement automatique par tick ou `agent-autonomy` seul.
- Ticket unique, worktree isolé et vérification avant chaque geste de publication.
- Les critères ne sont pas prouvés avant les tests et sondes cités ; aucune parité générale n'en découle.

## 11. Lots et leur gel

**Décision (product-owner, P2/P1), O-D1, périmètre et ordre.** Les unités U1 à U6 couvrent
l'incrément, aucune n'est retirée. Ordre de priorité : U1, U2, U3, avec U4 en parallèle ; puis
l'essai Codex sur ticket réel ; puis U5 et U6. L'essai Codex est un jalon sans PR propre : il s'ouvre
quand A1 à A8 et A10 sont prouvés pour Codex et que A9 tient. Il ne dépend ni de U5, ni de U6, ni de
l'accès Kimi. L'écriture de U5 suit U3 et U4 sans attendre l'essai Codex ni l'accès Kimi ; elle passe
après les travaux du cas Codex et se fait tant que l'accès Codex existe, puisque Codex l'écrit. U6
livre sa part Claude et Codex après U3 et U4 ; sa part Kimi suit U5. Chaque unité documente dans sa
propre PR la clé, la variable ou le geste qu'elle introduit ; U6 consolide. Sans accès Kimi : U1 à U4
avancent ; la preuve Kimi de A8 reste ouverte et bloque le seul cas Kimi ; U5 peut s'écrire, sans que
ses sondes soient dites passées ni l'unité close. Prolonger l'accès Codex est un geste de l'humain
(H3).

| Unité | Contenu | Dépend de |
|---|---|---|
| U1 | Lanceur, verrou commun, pause, états terminaux | aucune unité |
| U2 | Politique d'essai Codex, traducteur et protections immuables codés par Codex | U1 |
| U3 | Arrêt descendants, gel, rejeu, droits du publieur et sondes | U1, U2 |
| U4 | Table et réglages des modèles | aucune unité |
| U5 | Protections Kimi codées par Codex, enfermement et sondes Kimi | U3, U4 ; accès Codex pour l'écriture ; accès Kimi pour les sondes |
| U6 | Non-régression consolidée, documentation EXI-12 et recette | U3, U4 pour la part Claude et Codex ; U5 pour la part Kimi |

**Décision (staff-engineer, T6 et T9), O-D1, découpage.** Douze tickets, liste close. `E` désigne
`plugins/forge/scripts/trial/`, dossier neuf et protégé. A9 s'applique à chaque ticket. Les durées et
les tailles sont estimées, non mesurées. Un ticket touchant des fichiers de #467 suit la précision 10.

| Ticket | Unité | Critères et contrôles | Dépend de | PR × min | Chemin protégé | Fichiers de #467 | Lignes | Dossiers |
|---|---|---|---|---|---|---|---|---|
| T1 | U1 | A1, C01, C07 | aucun | 1 × 18 | non | non | 200 | hooks, tests |
| T2 | U1 | A1, A5, C01, C07 | T1 | 2 × 20 | oui | oui | 600 | E, docs, README, CODEOWNERS, usine-gardes, tests |
| T3 | U4 | A8, C05 | aucun | 1 × 20 | non | oui | 300 | scripts, templates, docs, tests |
| T4 | U2 | A2, C02 | T2 | 2 × 20 | oui | non | 600 | E, docs, tests |
| T5 | U2 | A6, A7, C04 | T4 | 2 × 20 | oui | oui | 600 | E, hooks, docs, tests |
| T6 | U3 | A3, C03 | T4 | 2 × 20 | oui | non | 500 | E, tests |
| T7 | U3 | A10, C03 | T6 | 1 × 20 | oui | non | 300 | E, tests |
| T8 | U3 | A4, A5, C06 | T5, T7 | 3 × 20 | oui | non | 800 | E, docs, tests |
| T9 | U6, part Codex | A9 | T3, T8 | 1 × 20 | non | oui | 250 | docs, README, tests |
| T10 | U5 | A2, A6, A7, C02, C04 | T3, T8 | 2 × 20 | oui | non | 600 | E, hooks, docs, tests |
| T11 | U5, sondes | A1, A3, A4, A5, A8, A10 | T10 | 1 × 20 | oui | non | 300 | E, tests |
| T12 | U6, part Kimi | A9 | T9, T11 | 1 × 15 | non | oui | 150 | docs, README, tests |

Total : **19 PR, dont 15 à fusionner par l'humain** (H1) ; trois PR au plus par ticket. La proposition
précédente estimait deux PR touchant `plugins/forge/hooks/hooks.json`, ce que la décision T6 n'a pas
revu. Sans #467 fusionnée ou fermée, ou sans le même travailleur, seul T1 peut partir.

Publication sans design (taille L) : à la demande de l'humain du 2026-12-01, avec le motif
`demande-kevin` et sans `ready-for-agent` ; aucun ticket ne reçoit cette étiquette avant un design
accepté. T9 tranche l'écart entre `skills/feature-design` (tickets après le design accepté, sauf
taille S) et le protocole (design facultatif), sous veto de l'humain. Sans design, aucune chaîne de
blocage n'est justifiée : `ticket_graph.py check` signalera les chaînes de plus de trois tickets.
Le périmètre est gelé à l'acceptation.

## 12. Comment elle peut échouer

| Risque | Mécanisme | Parade |
|---|---|---|
| Enfermement incomplet | Configuration déclarée sans preuve des effets | A2, arrêt fermé |
| Garde inerte ou rôle inconnu | Filtre ou charge non traduits | A6 ; entrée illisible refuse, absence de couverture bloque |
| Kimi admet après panne ou délai | Son hôte échoue ouvert, même si le traducteur doit refuser | A7 consigne le geste réellement exécuté ou refusé ; sans refus réel, aucun essai |
| Diff interdit ou résultat incomplet | Chemin oublié, erreur ou limite | A3, aucun commit, envoi ou PR |
| Modèle documenté mais non proposé | Version ou accès différent | A8, aucun repli silencieux |

## 13. Pièges et parades observés

| Identifiant | Piège | Parade |
|---|---|---|
| P1 | Le brouillon laissait les gardes au choix | Réponse 1 : gardes imposés, liste et preuves en section 7 |
| P2 | L'ancien cadrage attendait encore F-0003 hors EXI-15 | Cadrage amendé, #395, commentaire 7281702803 ; dépendance #402 / PR #467 au §7, précision 10 |
| P3 | `workspace-write` admet `/tmp`, `TMPDIR` et la lecture hors worktree par défaut, observation du 2026-11-30 déjà consignée dans la spec précédente | Exclusions exigées et sonde A2 ; la lecture reste une limite déclarée |
| P4 | Les hooks Kimi admettent après échec ou délai | Traducteur exigé mais insuffisant s'il échoue lui-même ; enfermement indépendant et A7 |

## 14. Non-goals

Parité générale des gardes, Antigravity et lot C, lancement automatique et fusion automatique sont
hors de cet incrément. Kimi est dans cet incrément ; son absence d'accès reporte l'essai, pas les
critères.

## 15. Exigences non fonctionnelles

Sous Codex, commandes de l'agent sans réseau, processus relié au fournisseur ; lecture hors
worktree possible. Sous Kimi, aucun bac à sable système n'est documenté dans les pages lues :
l'enfermement doit être fourni par nous et prouvé avant l'essai. Limiter le réseau au fournisseur
ne garantit pas qu'une donnée lue ne lui soit pas transmise. Le contrôle du diff ne protège ni la
lecture ni un geste déjà exécuté. Les sockets Unix (Docker, agent SSH, D-Bus, systemd) sont refusés
ou invisibles. L'accès au fournisseur que l'enfermement laisserait lisible est une limite à déclarer.
Sans preuve d'enfermement, y compris hors Linux, l'essai refuse. Aucun seuil global de coût ou de
durée n'est fixé par la source.

## 16. Contrats, en prose

**Décision (staff-engineer, T4), O-T2** : états, étapes, codes et erreurs adoptés. Entrée : ticket désigné, base figée, outil `codex|kimi`,
configuration/modèles résolus et racine de contrôle du checkout principal. Racine impossible à
établir sans ambiguïté : `RACINE_INVALIDE`, jamais repli sur le répertoire courant.

Étapes observables : `preparation`, `sondes`, `execution`, `gel`, `controles`, `commit`, `push`,
`pr`, `nettoyage`. Un seul état terminal parmi `PUBLIE`, `REFUSE`, `ECHEC`,
`PUBLICATION_PARTIELLE` et `ANNULE`, selon la première règle vraie :

1. PR en brouillon créée : `PUBLIE` si le nettoyage réussit, sinon `ECHEC` avec `NETTOYAGE_ECHOUE` ;
2. commit ou push réussi, ou effet de publication inconnu : `PUBLICATION_PARTIELLE` ;
3. nettoyage échoué : `ECHEC` ;
4. agent non lancé : `REFUSE` ;
5. interruption ou pause : `ANNULE` ;
6. sinon : `ECHEC`.

Sortie structurée : `etat`, `etape`, `erreur`, `outil`, `niveau`, `modele`, `effort`, `version`,
`ticket`, `base`, `arbre`, `chemins`, `controles` (identifiant/code), `effets` (commit, branche, PR
créés), `verrou_conserve` ; relevé hors des écritures de l'agent. Codes processus : 0 `PUBLIE`,
2 `REFUSE`, 3 `ECHEC`, 4 `PUBLICATION_PARTIELLE`, 5 `ANNULE`.

Erreurs nommées : `TICKET_INVALIDE`, `PAUSE`, `VERROU_OCCUPE`, `VERROU_ILLISIBLE`, `ACCES_ABSENT`,
`RACINE_INVALIDE`, `CONFIG_INVALIDE`, `MODELE_ABSENT`, `OFFRE_ILLISIBLE`, `PREUVE_ABSENTE`,
`SONDE_ECHOUEE`, `GARDE_ILLISIBLE`, `AGENT_ECHOUE`, `LIMITE`, `DESCENDANT_VIVANT`,
`CONFIANCE_ALTEREE`, `CHEMIN_INTERDIT`, `DIFF_VIDE`, `ARBRE_MODIFIE`, `CONTROLE_ECHOUE`,
`COMMIT_ECHOUE`, `PUSH_ECHOUE`, `PR_ECHOUEE`, `INTERRUPTION`, `NETTOYAGE_ECHOUE`, `ERREUR_INTERNE`.
Succès : erreur vide ; sinon `erreur` porte la première cause. Après un push ou une création de PR au
résultat incertain, le lanceur relit le distant ; sans réponse sûre, l'effet est `inconnu`, sans
relance. Les effets réussis sont conservés. `verrou_conserve` est vrai si un effet est inconnu, un
processus survit ou le nettoyage est incomplet. L'intention de chaque geste de publication est écrite
avant lui ; une tentative sans état terminal (arrêt forcé compris) bloque la suivante jusqu'au
rapprochement. Un consommateur lit `etat` : un code sans relevé lisible n'est jamais un succès.
Tests : chaque état/code, erreurs par étape, interruption et publication partielle, sans doublon.

Selon les [hooks Kimi](https://moonshotai.github.io/kimi-code/en/customization/hooks.html), rapportés
par les notes du 2026-11-30, `PreToolUse` refuse par code 2 ou JSON `deny` ; autre code, plantage ou
délai dépassé laissent passer (30 s par défaut, réglable de 1 à 600). Le traducteur doit borner le
garde en deçà et rendre tout échec en refus ; cela ne garantit pas le refus si l'hôte tue ou ne lance
pas le traducteur. A7 doit montrer ce résultat réel et toute limite restante, sans la masquer.

Les hooks Kimi se règlent pour l'utilisateur ou par plugin utilisateur, aucun fichier de hooks par
projet n'est documenté. L'installation future est explicite, sans modifier ici de configuration
utilisateur. Les champs documentés ne suffisent pas à établir arguments et identité du sous-agent ;
l'outil shell est `Bash`. A6 doit prouver la charge et le rôle réels ou bloquer. `kimi -p` utilise
les permissions `auto`, mais le déclenchement des hooks dans ce mode n'est pas documenté : la sonde
sans interface est obligatoire. Kimi Code 2.5.0 est installé selon les notes, jamais lancé ici.

## 17. Impact sur les règles du métier

Aucune règle métier externe. Chemins protégés soumis à revue humaine ; aucun agent ne fusionne.

## 18. Décisions prises par défaut

Rendues le 2026-12-01 par les agents décideurs sous la clé `agent-autonomy`, selon
`docs/agents/decisions.md` ; verdicts postés sur #395, commentaire 7296553670. L'humain les relit
après coup.

| Point | Décision | Fondement | `MATRIX_CELL` |
|---|---|---|---|
| O-P1 | Codex puis Kimi, un ticket désigné par outil jusqu'à la PR en brouillon (§4) | Accès Codex borné, accès Kimi non pris ; `cadrage.md` §7, Q1 révisée ; #395, commentaires 7276412805 et 7284183762 | P2, P3 (`forge:product-owner`) |
| O-T1 | C01 à C07 et A1 à A10 adoptés, précisés au §7 ; dépendance #402 / PR #467 par fichiers partagés | `docs/agents/decisions.md:36` ; `plugins/forge/hooks/agent_lock.py:201-225` | T5 (`forge:staff-engineer`) |
| O-T2 | Table G3, clé `adapter-model`, états et erreurs adoptés (§6, §16) | `docs/agents/decisions.md:35` ; `.claude/rules/forge.md` ; `plugins/forge/hooks/usine.py:58-67` | T4 (`forge:staff-engineer`) |
| O-D1, découpage | Douze tickets, 19 PR dont 15 à fusionner par l'humain ; publication sans design, sans `ready-for-agent` (§11) | `skills/feature-design/SKILL.md:43` ; `templates/features/protocole.md:36` | T6, T9 sous veto (`forge:staff-engineer`) |
| O-D1, produit | U1 à U6 couvrent l'incrément ; essai Codex avant U5 et U6 (§11) | `cadrage.md` §9 ; #395, commentaires 7276412805 et 7284183762 | P2, P1 (`forge:product-owner`) |

## 19. Confiance chiffrée

| Partie | Confiance (de 0 à 100 %) | Raison |
|---|---|---|
| modèle | 60 % | Protections définies ; hooks, enfermement et accès Kimi restent à éprouver |
| périmètre | 95 % | Réponses explicites : gardes, Codex et Kimi, équivalents de modèles |
| priorités | 80 % | Ordre proposé par défaut, gardes imposés |

## 20. Points ouverts

Aucun au 2026-12-01 : O-P1, O-T1, O-T2 et O-D1 sont tranchés (§18).

Les gestes qui restent à l'humain (§7, précision 11) ne sont pas des points ouverts : fusion des
chemins protégés (H1) ; comptes, jetons, utilisateurs et réglages (H3) ; accès Kimi et son budget ;
suite de l'accès Codex ; accord d'un tour 4 de #467. Les preuves d'enfermement, de modèles et les
sondes restent à obtenir ; un manque bloque le cas concerné.

## 21. Questions pour les entretiens

Les réponses humaines sont rapportées dans la séance du 30 ; aucune question ne reste ouverte (§20).

## 22. Glossaire

| Terme | Définition |
|---|---|
| Enfermement | Barrière d'exécution limitant réseau et écritures, fournie par nous sous Kimi, à éprouver par A2 |
| Bac à sable | Limite des commandes de l'agent ; sa configuration seule ne prouve pas ses effets |
| Niveau de modèle | Classe de rôle fort, courant ou léger ; équivalence proposée, qualité égale non prouvée |
| Diff | Changements du worktree par rapport à sa base |
| PR en brouillon | Demande de fusion pour revue, sans fusion automatique |
| Worktree | Arbre de travail Git isolé pour une branche |
