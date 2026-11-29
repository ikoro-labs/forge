---
name: feature-build
description: "Mener l'aval d'une feature dont la spec est acceptée et les tickets publiés : chaque ticket prêt confié à forge:coder, en parallèle quand le graphe le permet, puis à forge:qc, en série, puis la recette et la clôture, avec arrêt à chaque acceptation humaine."
argument-hint: F-NNNN [--base <branche>] [--max <n>] [--parallel <n>] [--ticket <n>]
---

# Construire une feature, les tickets prêts ensemble, les fusions une à une

Tu es l'**orchestrateur**. Tu n'écris pas de code : l'agent `forge:coder` code un ticket,
`/forge:qc` le relit et le fusionne, et toi tu ordonnes. Les tickets prêts se codent en parallèle ;
la revue et la fusion restent une à une, et une PR en retard sur la base est remise à jour avant sa
revue. Tu parles au décideur dans la langue que fixe le `CLAUDE.md` du projet, et ce qui va sur
GitHub aussi ; seuls les jetons lus par une machine (`Closes #n`, `RESULT:`, `ROUND:`) gardent leur
forme.

Le projet décrit son usine dans `docs/agents/usine.md`. Une clé que ce skill lit et que le fichier
ne porte pas rend l'étape « sans objet » : tu le dis dans le compte rendu, avec le nom de la clé, et
tu ne devines pas de valeur.

Arguments : la feature ; `--base`, la branche où les PR partent et fusionnent (`main` par défaut) ;
`--max`, le plafond de tickets lancés dans le passage ; `--parallel`, le plafond de coders en vol
(1 redonne la série) ; `--ticket`, le numéro d'un ticket que le passage mène seul, jusqu'à la fusion de
sa PR ou son verdict, au lieu de la feature entière (voir « Mode `--ticket` », en fin de page ; sans lui,
cette section ne s'applique pas). Deux plafonds fixes s'y ajoutent, une durée et des jetons d'agents par
passage (étape 4). Par défaut : 5 tickets, 3 coders, 6 heures et 3 000 000 jetons, sauf si le
`CLAUDE.md` du projet en fixe d'autres.

## 0. Avant le premier ticket

1. **La porte.** La commande de la clé `feature-gate`, avec `F-NNNN tickets` : un refus s'affiche et
   tu t'arrêtes. Sans la clé, vérifie à la main que la spec, et le design s'il existe, portent
   `statut: accepte` dans le dossier de la feature (clé `feature-dir`), et dis que la porte est
   « sans objet (clé feature-gate absente) ».
2. **L'issue de suivi** : le champ `issue:` de `idee.md`.
3. **La base porte la spec acceptée** : `git fetch origin`, puis
   `git show origin/<base>:<dossier de la feature>/spec.md` doit exister avec `statut: accepte`.
   Sinon une porte de trace refusera chaque PR : arrête-toi et dis quelle base la porte.
4. **La base peut fusionner.** Relève les jobs du run le plus récent sur le dépôt
   (`gh api "repos/<dépôt>/actions/runs?per_page=1"`, puis
   `gh api repos/<dépôt>/actions/runs/<id>/jobs`). Des jobs terminés sans une seule étape signalent
   Actions coupé (facturation, quota), et aucune fusion ne passera : arrête-toi et dis-le.
5. **Une seule session par projet.** (Avec `--ticket`, ce point est remplacé par le contrôle du verrou du
   ticket : voir « Mode `--ticket` ».) Une seule session, interactive ou de fond, agit sur un dépôt :
   un seul passage par feature en est un cas particulier (deux trains sur la même base se marchent
   dessus). Lance d'abord, depuis le dépôt,
   `uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/hooks/handoff_header.py" sessions .` :
   il liste les autres sessions vivantes du dépôt, worktrees compris, la tienne exceptée et celle
   qui t'a passé la main par une passation, et sort en code 6 s'il en trouve une (une entrée
   illisible du registre compte pour vivante). Puis `ListAgents`, pour une session de fond que le
   registre n'aurait pas vue ; sans registre, `claude agents --json` en tient lieu. Tes propres
   coders ne comptent pas : ce sont des sous-agents de ce passage. Une autre session agit sur le
   dépôt :
   - **Tu es la session interactive de l'humain et chaque session en place est de fond** :
     `uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/hooks/handoff_header.py" self`
     imprime `interactive <ton identifiant>`, et chaque session listée porte le type `bg` (une
     session que seul `ListAgents` montre est de fond). C'est la session de fond qui cède, et tu es
     son successeur de fait. Tu ne lances rien. Tu lui envoies par `SendMessage` (`to` : son nom ou son
     identifiant, tels que `sessions .` les liste) le billet `handoff-request` de
     `templates/billet.md`, en anglais, les champs entre `<>` remplis, `time` relevé juste avant l'envoi
     (le hook refuse un écart de plus de 5 minutes avec l'heure du poste, et un `session` absent du
     registre) :

     ```text
     from: <your session name, as the registry of the host lists it>
     type: handoff-request
     session: <your session id, as `handoff_header.py self` prints it>
     resource: none
     ticket: none
     measure: load=<1-minute load, with a dot> memory=<available memory in MB>MB time=<ISO 8601 with its offset>
     awaits: reply
     ---
     Please hand this repository over to me. From it, run `uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/hooks/handoff_trigger.py" yield` followed by the id in the session field, and follow what it prints.
     ```

     Tu dis à l'humain que tu attends qu'elle draine, au plus le plafond
     de drainage (`CLAUDE_HANDOFF_DRAIN_MINUTES`, 45 minutes par défaut). Quand elle t'a envoyé le
     chemin de sa passation, relance `sessions .` : sa passation te nomme successeur, elle n'y
     figure plus, et elle s'arrête puis se supprime d'elle-même après le délai de fermeture
     (`CLAUDE_HANDOFF_CLOSE_DELAY`), si bien qu'aucune session ouverte après toi ne la trouve en
     place. Lis alors sa passation (`successor-ok` d'abord, avec
     `"${CLAUDE_PLUGIN_ROOT}/hooks/handoff_header.py"`), sauve chaque worktree listé sous
     `sauvetage`, puis reprends l'étape 0 depuis le point 1. Sans réponse passé le plafond, ou si
     `sessions .` la liste encore, tu ne lances toujours rien : tu le dis à l'humain, avec
     `claude attach <id>` pour la suivre.
   - **Sinon** (tu es de fond, ou une session en place n'est pas `bg`) : tu ne lances rien, tu
     envoies ta demande à la session en place par `SendMessage`, qui l'ajoute à sa file, puis tu
     t'arrêtes et tu dis quelle session mène le dépôt.
   - **Tu es de fond et une session interactive te demande de céder**, pendant ce passage ou
     n'importe quel autre travail : tu ne lances plus rien, tu laisses finir tes agents en vol, tu
     écris ta passation et tu t'arrêtes en le disant, sous le plafond de drainage. Dans cet ordre,
     ta passation nomme la session interactive successeur, tu lui en envoies le chemin par
     `SendMessage` (`to` : son identifiant), dans le billet `handoff` (le hook refuse un fichier absent
     ou dont l'en-tête ne la nomme pas successeur) :

     ```text
     from: <your session name, as the registry of the host lists it>
     type: handoff
     handoff: <absolute path of your handoff>
     resource: none
     ticket: none
     measure: load=<1-minute load, with a dot> memory=<available memory in MB>MB time=<ISO 8601 with its offset>
     awaits: nothing
     ---
     Handoff written and addressed to you. Check it with successor-ok, rescue each worktree it lists, then take over. I stop after the close delay.
     ```

     Puis `handoff_relay.py --yield` arrête et supprime ta session après le délai
     de fermeture, sans en lancer aucune. Chaque geste, avec le chemin de la passation, est
     imprimé par
     `uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/hooks/handoff_trigger.py" yield <son identifiant>`,
     lancé depuis le dépôt.
6. **L'agent `forge:coder` existe** dans la liste des agents. Sinon le plugin n'est pas chargé dans
   cette session : arrête-toi et dis-le. Pas de repli sur un agent générique, qui n'aurait ni le
   rôle ni le hook `guard_coder`.
7. **L'heure de départ** : `date -u +%s`, que tu gardes pour le plafond de durée (étape 4). Un relais
   qui reprend le passage garde le `passage_depart` de la passation (son front matter) et recalcule
   la durée depuis lui, jamais depuis une durée écrite dans le corps.
8. **Le budget d'erreur** : recalcule l'état des objectifs de service,

   ```
   uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/factory_slo.py" budget <projet>
   ```

   Sans la clé `budget-action`, la commande répond « sans objet (clé `budget-action` absente) » :
   aucune action, et tu le dis dans le compte rendu. Un code de sortie non nul : arrête-toi et rends
   son message, sans lancer de coder. Une ligne `ACTIVE : feature-freeze` gèle la feature (étape 1,
   frontière). `human-merge` ne te concerne pas : `/forge:qc` s'y plie et `guard_git` refuse la
   fusion ; les PR attendent alors l'humain, et tu le rapportes. `alert` n'ajoute que l'étiquette de
   l'issue de suivi. Une ligne « autonomie rendue » se rapporte aussi.
9. **Les questions restées sans réponse.** Une question qui attend un humain trop longtemps bloque
   l'usine : lance

   ```
   uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/question_delay.py" due <projet>
   ```

   Sans la clé `question-default-delay`, la commande répond « sans objet (clé `question-default-delay`
   absente) » : aucune question n'est tranchée, aucun délai n'est deviné, et tu le dis dans le compte
   rendu. Un code de sortie non nul : arrête-toi et rends son message. Pour chaque ligne `ECHUE: #<n>`
   (un ticket ou une PR portant `ready-for-human`, `needs-info` ou `needs-your-attention` depuis plus
   que le délai), passe la question à `forge:staff-engineer` (outil Agent, au premier plan), ou à
   `forge:product-owner` si elle est produit, avec la question lue sur le ticket ou la PR et la mention
   « sans réponse depuis plus de <délai> : décide si la matrice te donne la décision ». Écris son bloc
   dans un fichier, puis lance

   ```
   uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/question_delay.py" route <projet> <fichier> --item <n> --agent <staff-engineer|product-owner> --apply
   ```

   Le script lit le verdict, jamais toi. `post-default` : il poste la décision par défaut
   (`Décision (<agent>, <case>)`, réversible, que l'humain défait d'un commentaire), retire
   `ready-for-human` et `needs-info`, et rend `ready-for-agent` à un ticket (pas à une PR) ; relance ensuite un `forge:coder` sur le ticket avec ce bloc,
   comme pour un `DECIDED` de l'étape 2. `remind-human` (`RESERVED`, `DOMAIN`, `TECHNICAL`, une
   décision sans source ou irréversible) : il poste le rappel et pose `needs-your-attention`, la
   décision reste à l'humain, et tu ne la prends ni ne la contournes. Une ligne `ECHUE:` d'un ticket ou
   d'une PR arrêté sur le budget d'une PR (commentaire `BUDGET-PR depasse`, étape 4), ou d'un ticket signalé
   inactif par le répartiteur (commentaire `forge-dispatch: no activity`) ou de l'issue qui porte l'alerte
   d'usage (commentaire `forge (usage_alert):`), ne va à aucun décideur
   et ne relance aucun coder : l'arrêt est à l'humain, nomme-le dans le compte rendu. Une ligne `NON DATEE` n'est pas
   traitée : nomme-la dans le compte rendu. Chaque décision par défaut et chaque rappel relance le
   délai de la question. Aucune question n'arrête le passage.

10. **L'usage de la semaine.** Au début du passage et après chaque fusion (étape 3), lance

   ```
   uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/usage_alert.py" <projet> <suivi>
   ```

   Il lit l'usage hebdomadaire du compte (`claude -p /usage`, 20 s au plus) et le compare à la clé
   `weekly-usage-alert`. Au seuil, il pose `needs-your-attention` et un commentaire sur l'issue de suivi, une
   fois par semaine. Il n'arrête rien, quel que soit son code : 0 sous le seuil, 1 seuil atteint, 2 clé ou appel
   illisible, 3 usage non lu. Sa ligne entre au compte rendu (étape 6), « sans objet (clé `weekly-usage-alert`
   absente) » et `Weekly usage unread` compris.

## 1. L'état des tickets

Les sous-issues de l'issue de suivi, dans leur ordre :
`gh api repos/<dépôt>/issues/<suivi>/sub_issues`. Pour chaque ticket ouvert, relève les étiquettes,
les assignés, `issue_dependencies_summary.blocked_by` (bloqueurs ouverts) et une PR ouverte qui le
cite (`gh pr list --state open --search "<n> in:body"`, puis vérifie `Closes #<n>` ou `Refs #<n>`
dans le corps).

Un ticket arrêté sur le budget d'une PR (étape 4) porte `needs-your-attention`, et lui ou sa PR un commentaire
dont la première ligne commence par `BUDGET-PR depasse` : aucun passage ne le reprend tant qu'il porte
l'étiquette (ni revue, ni reprise, ni nouveau coder), et aucun agent ne retire celle-ci. Nomme-le dans le compte
rendu.

Dans cet ordre de priorité :

1. **Une PR ouverte** pour un ticket : elle entre dans la **file de revue** (étape 3), sans recoder.
2. **Un ticket `agent-claimed` sans PR ni coder en vol** : un passage précédent s'est interrompu.
   Retire l'assignation et l'étiquette (`gh issue edit <n> --remove-assignee @me --remove-label
   agent-claimed`), commente la branche orpheline si elle existe sur `origin`, et traite-le comme
   prêt. Un ticket assigné sans `agent-claimed` est pris par un humain : tu n'y touches pas.
3. **La frontière** : ouvert, `ready-for-agent`, aucun bloqueur ouvert, personne d'assigné, aucun
   coder en vol. **Par gravité, puis par échéance**, puis dans l'ordre des sous-issues : lance
   `uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/factory_slo.py" queue <projet> <tickets de la frontière, dans l'ordre des sous-issues>`
   et prends-les dans l'ordre qu'il rend (classes `sev1`, les tickets de la clé `speed-label`, `sev2`, `sev3`,
   puis sans classe, et à classe égale l'échéance de prise en charge la plus proche, d'après la clé `sla`).
   Un `sev1` passe devant tout ticket qui n'est pas encore confié, puis un ticket qui porte l'étiquette de
   la clé `speed-label` (celle d'un ticket dont le but est le délai de l'usine) devant tout autre ; ni l'un
   ni l'autre ne passe devant un coder en vol, ni devant
   un bloqueur ouvert (il n'est pas dans la frontière), et le compte rendu le dit. Sans la clé
   `speed-label`, la commande répond « sans objet (clé `speed-label` absente) » : l'ordre est celui des
   gravités seules, et tu le dis. Sans la clé `sla`,
   la commande répond « sans objet (clé `sla` absente) » pour les échéances : la gravité trie quand
   même, l'ordre des sous-issues départage, et tu le dis dans le compte rendu. Une sortie non nulle
   (clé `sla` mal formée) : arrête-toi et rends son message. Sous un `feature-freeze` actif (étape 0, point 8),
   seuls les tickets portant l'étiquette `bug` ou `escaped-defect` entrent dans la frontière : les
   autres attendent, restent `ready-for-agent`, non assignés, et le compte rendu du passage les
   nomme avec l'objectif épuisé. Le gel ne touche ni les PR ouvertes (priorité 1) ni les reprises.

Tu tiens trois listes, que tu réécris dans ta réponse à chaque changement : **en vol** (ticket,
coder), **file de revue** (PR, ticket, dans l'ordre d'arrivée), **fait** (ticket, PR, verdict).

## 2. Lancer les coders

Tant que la frontière n'est pas vide, que les coders en vol sont moins que `--parallel`, que les
tickets lancés dans le passage sont moins que `--max`, et qu'aucun arrêt n'est posé (étape 4).
Avec `--parallel 1`, une PR en file ou en revue compte aussi comme travail en vol : aucun coder ne
part avant sa fusion, et c'est la série, sans remise à jour. Avant chaque lancement, un fichier
`.claude/PAUSED` arrête le passage comme un plafond : son texte est la raison, que tu rapportes.
Avant chaque lancement aussi, quand la clé `report-repo` est déclarée, lis les places libres :
`uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/report_mail.py" --slots`. Sur
`Free slots: 0`, aucun coder ne part : rapporte la ligne, qui nomme l'hôte sous son plancher ou sans
runner libre, et attends qu'une revue ou un coder en vol se termine avant de la relire. Sur
`Free slots: unknown`, dis-le et garde les seuls plafonds `--parallel` et `--max`.
Avant chaque lancement d'un `forge:coder` ou de `forge:qc` (un sous-agent qui lance des tests), lis le
budget du poste, que partagent tes sessions et leurs workers :
`uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/bounded_run.py" --check`. Code 0 :
lance. Code 120 (`MemAvailable` ou charge hors seuil de la clé `run-budget`, après son attente) :
aucun agent ne part, rapporte la raison de stderr et attends qu'un travail en vol se termine avant de
relire. Sortie « sans objet (clé `run-budget` absente) » : aucun seuil, dis-le avec le nom de la clé.
Un autre code est un appel faux (121) : arrête-toi et rends le message.
Avant chaque lancement encore, relance la commande `due` de l'étape 0.9 :
`uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/question_delay.py" due <projet>`.
Un délai court (`10 min`) échoit entre deux coders, que la seule lecture du début du passage ne verrait
pas ; traite chaque ligne `ECHUE:` comme à l'étape 0.9, puis lance. Sans la clé, « sans objet » : rien
à faire, dis-le une fois dans le compte rendu.

**La durée de la part**, avant la prise du ticket (un agent épinglé, dont le ticket est déjà pris : avant
le lancement) et avant chaque `forge:coder` qui livre une partie, jamais pour une remise à jour ni une
correction. Écris le corps du ticket dans un fichier, puis :

```
uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/ticket_budget.py" duree <projet> <corps> [--partie k]
```

`--partie k` dès que le ticket est coupé, `k` étant la partie que le coder livrera.

- Code 0 : continue. Sortie « sans objet (clé `part-duration-max` absente) » : aucun seuil, dis-le dans
  le compte rendu avec le nom de la clé.
- Code 1 (`DUREE depassee`) : aucun coder ne part sur cette estimation. Coupe en parties du même ticket,
  aucun ticket nouveau : écris dans son corps (`gh issue edit <n> --body-file`), pour chaque partie, ses
  points entiers et sa ligne `Durée estimée (partie k) : <n> min`, au plus à la clé, dans les PR que la
  clé `ticket-pr-cap` admet, puis relance la commande avec `--partie`. Aucune coupe ne tient ainsi :
  aucun coder ne part, et le ticket se traite comme un `BLOCKED` du plafond de PR (plus bas).
- Code 3 (`DUREE absente`) : estime la partie à partir du ticket et des fichiers qu'il nomme, écris sa
  ligne dans le corps, puis relance la commande.
- Code 2 : lis le message. Une ligne `Durée estimée` illisible ou répétée se corrige dans le corps ; une
  clé, un fichier ou un appel illisible : arrête-toi et rends le message.

Alors :

1. `gh issue edit <n> --add-assignee @me --add-label agent-claimed` : le ticket est pris, et
   l'étiquette, qu'un humain ne pose jamais, dit que c'est par un passage et non par un humain.
2. **Tour 0, sans code**, quand la clé `validation-cases` est déclarée et que le ticket a été créé
   depuis sa date (`socle.md`, Validation cases). Le corps du ticket porte ses cas
   `A<n>.<k> | <entrée> | <résultat attendu>`. Lance une fois, au premier plan, chacun avec le seul
   ticket : l'auteur des tests d'acceptation du projet, puis `forge:qc-conf` en mode tour 0, puis
   chaque relecteur de la clé `validation-reviewer` dont le ticket nomme un chemin du périmètre.
   Chacun rend les cas qu'il ajoute, ou `aucun`. Ajoute-les au corps (`gh issue edit <n>
   --body-file`), puis écris la ligne `AGREED:` avec leurs rôles (`test-author`, `qc-conf`, le nom
   de chaque relecteur) et `coder` : le coder signe en prenant le ticket, et c'est toi qui l'écris,
   car `guard_coder` lui refuse `gh issue edit`. Après cette écriture, le corps ne change plus :
   `guard_cases` refuse `gh pr create` sans cas ni `AGREED:` complet, et refuse un verdict quand le
   corps a changé après l'ouverture de la PR. Une liste fausse se corrige par une partie suivante
   du ticket (`Refs #n`), ouverte après la correction, ou par le login de la clé
   `validation-owner`. Le tour 0 ne compte pas comme un REJECT. Ses jetons comptent dans le budget
   du ticket (clé `ticket-budget`, rôles `tour-0-<agent>`), pas dans celui d'une PR (clé
   `pr-token-budget`) : il lit le ticket avant toute PR. Coût : un appel par lecteur, sur le seul
   ticket et les fichiers qu'il nomme, sans diff ni rejeu ; il n'est pas encore mesuré.
3. Lance l'agent `forge:coder` (outil Agent, `subagent_type: "forge:coder"`,
   `isolation: worktree`, `run_in_background: true`) avec : le ticket, la feature, la base, pour un
   ticket coupé la partie à livrer et ses points, et pour une partie suivante les points déjà livrés.
   Tous partent du même `origin/<base>`. Le coder
   lit d'abord les cas du ticket : s'il en manque un, il rend `RESULT: BLOCKED` avec ce cas, que
   tu ajoutes au corps avant de le relancer, jamais après l'ouverture de sa PR. Écris aussi le
   plafond dans son brief, quand la clé `ticket-pr-cap` est déclarée : au plus la valeur de la clé `ticket-pr-cap`
   de PR pour ce ticket, ses parties déjà ouvertes ou fusionnées comprises, que `guard_pr_cap` tient ;
   sans la clé, « sans objet (clé `ticket-pr-cap` absente) », aucun plafond n'est deviné.
   Modèle du coder : Sonnet aux tours 1 et 2, Opus pour la correction jugée au tour 3 avec la ligne `ESCALATION: #<PR> round 3`, Haiku en mode sync sans conflit avec la ligne `MODE: sync` ; tenu par le hook `guard_coder_model`. Sans `model` ni `effort`, sa
   frontmatter (`sonnet`, `high`) s'applique : ne passe `model` qu'avec la ligne qu'il exige.

Puis passe à l'étape 3 si la file de revue n'est pas vide ; sinon attends la notification d'un
coder. N'invente jamais la sortie d'un coder qui n'a pas rendu.

Note la tête de la copie principale (`git rev-parse HEAD`, lancé dans le dépôt où tu travailles)
avant le premier lancement du passage. À la sortie de chaque coder, avant de lire sa sortie, vérifie
que la copie principale n'a pas bougé : `git status --porcelain` vide et même tête. Sinon le coder a
écrit hors de son worktree : pose `needs-your-attention` sur le ticket, dis ce qui a bougé dans un
commentaire, **sans lancer de revue** de sa PR, et ne touche pas à la copie principale. Si tu as
toi-même avancé la tête dans le passage (une remise à jour de la base), note la nouvelle.

À la sortie d'un coder, écris-la dans un fichier, puis :

```
uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/parse_output.py" result <fichier>
```

Code 1 : la sortie n'a pas la forme du contrat. Reprends le coder une fois (`SendMessage`) avec la
phrase que le script a rendue ; un second échec se traite comme `RESULT: FAILED`. Code 0 :

- `RESULT: PR` : inscris sous la PR ce coder et ceux lancés avant lui pour la même partie (étape 4,
  « Le budget d'une PR »). Puis relis le corps de la PR et chaque ligne, test ou sortie qu'il affirme, à la tête de sa
  branche (`git show origin/<branche>:<chemin>`). Une affirmation que la tête ne tient pas renvoie le
  coder une fois (`SendMessage`) avec la phrase fausse ; ensuite, la PR entre dans la file de revue.
  Avant la revue, pose-lui les étiquettes de ses zones, lues sur ses fichiers réels et non sur le ticket :
  `uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/zone_labels.py" pr <n> --apply`
  (`zone_labels.py pr` lance la commande de la clé `zone-command` sur chaque fichier changé). Le script
  va fichier par fichier : une zone imprimée qui n'est pas dans `zones`, une commande qui sort non nulle ou qui
  dépasse son délai laissent ce fichier sans étiquette, et le script le nomme (une ligne `IGNOREE` par fichier,
  avec sa raison) ; les étiquettes des autres fichiers sont posées, et une zone hors de la liste n'est jamais
  créée. Une sortie 3 (au moins un fichier ignoré) se dit dans le commentaire du ticket, avec chaque ligne
  `IGNOREE`, et la PR entre dans la file avec les étiquettes posées. Sans l'une des deux clés, la sortie dit
  « sans objet » et aucune étiquette n'est posée. Une sortie 1 (`gh` a échoué) ou 2 (clé illisible : `{path}`
  manque, ligne répétée) se dit aussi dans le commentaire du ticket, et la PR entre dans la file sans ses
  étiquettes de zone.
- `RESULT: BLOCKED` : d'abord l'agent `forge:staff-engineer` (outil Agent, au premier plan), ou
  `forge:product-owner` si la question est produit ou UX, avec la question, la recommandation du
  coder, le ticket et la feature. Un `TECHNICAL` de `forge:product-owner` part, une fois, vers
  `forge:staff-engineer`. Un `BLOCKED` du plafond de trois PR par ticket (le coder n'ouvre pas de
  quatrième partie, et `guard_pr_cap` refuse la PR qui la porterait) est une décision de découpage :
  commente d'abord le ticket (le plafond de la clé `ticket-pr-cap` atteint, les PR comptées) et pose
  `needs-your-attention`, puis passe-le à `forge:staff-engineer`, qui dit si le ticket tient dans ce qui
  est livré ou si la feature se recoupe ; le budget de tickets est fermé, et aucun ticket ne naît du
  plafond. Seule l'étiquette `pr-cap-raised`, posée par un compte de la clé `pr-cap-raiser`, relève le
  plafond à 6 : tu ne la poses jamais. Selon le verdict :
  - `DECIDED` : commente le ticket (`Décision (<agent>, <ligne MATRIX_CELL>)`, la décision, sa
    source ; `needs-your-attention` si `VETO: yes`), puis relance un `forge:coder` sur le ticket
    avec ce bloc ; sa PR écrit la décision là où dit `WRITE_TO`. Pas d'arrêt.
  - `DOMAIN` : la question porte sur la doctrine du métier. Passe-la à l'agent que nomme la clé
    `domain-arbiter`, avec la même entrée et ce contrat de sortie, que tu recopies dans ton message
    (l'arbitre peut ne pas le connaître) :

    ```text
    ANSWER: DECIDED | INFERRED | OPEN | NOT_DOMAIN
    QUESTION: <la question>
    DECISION: <la décision>            (DECIDED, INFERRED)
    SOURCE: <le corpus ; pour INFERRED, ses prémisses>   (DECIDED, INFERRED)
    OPTIONS: <les options>             (OPEN)
    RECOMMENDATION: <ta recommandation>   (OPEN)
    PRUDENT_PATH: <la voie qui ne produit pas le chiffre>   (OPEN)
    DECIDER: <le décideur nommé>       (NOT_DOMAIN)
    ```

    `OPEN` veut dire que le corpus du projet ne tranche pas. `NOT_DOMAIN` veut dire que la question
    relève d'un autre décideur, nommé. Écris la sortie dans un fichier et lis-la par
    `uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/parse_output.py" domain <fichier>` :
    code 1, relance l'arbitre une fois avec la phrase rendue, puis un second échec se traite comme
    `RESULT: FAILED`. Selon `ANSWER` :
    - `DECIDED` : commente le ticket (décision et source), relance un `forge:coder` avec ce bloc,
      et la décision s'écrit au journal (voir plus bas). Pas d'arrêt.
    - `INFERRED` : comme `DECIDED`, avec les prémisses comme source. Sur `INFERRED`, pose
      `needs-your-attention` sur le ticket, sans arrêter le passage : un humain relira l'inférence.
    - `OPEN` : commente le ticket avec la question, les options, la recommandation et la voie
      prudente, et mentionne `@` suivi du compte de la clé `domain-owner` (la valeur est le login
      sans `@`, tu ajoutes le `@`) ; invite le référent à répondre sur le ticket. Le chiffre n'est
      pas produit. Relance un `forge:coder` avec la voie prudente : sa PR l'écrit au journal
      (« voie prudente en attendant le référent »). Tu ne t'arrêtes pas. Quand le référent répond,
      l'humain, ou une session à sa demande, ouvre le ticket de levée ; tu n'en ouvres pas. Le
      compte rendu liste les questions notifiées. Sans la clé `domain-owner`, la question va à un
      humain par `ready-for-human`, comme pour `RESERVED`.
    - `NOT_DOMAIN` : la question repart une fois vers le décideur nommé ; un second renvoi pose
      `needs-info` (retire `ready-for-agent`, `agent-claimed` et l'assignation) et le passage
      continue sans ce ticket.

    **Le journal** : le coder écrit la décision, ou la voie prudente, à la section 9 du design de
    la feature (« Décisions prises pendant la construction »), sans rouvrir le design : le document
    ne repasse pas en revue. Sans design, elle va dans le corps de la PR et commentaire du ticket ;
    le coder ne crée jamais de design pendant la
    construction, et ne touche jamais à la spec. Le juge compte un critère laissé de côté par une
    voie prudente ainsi sourcée pour un partiel justifié.

    Sans la clé `domain-arbiter`, traite la question comme `RESERVED`.
  - `RESERVED` : une décision réservée à un humain (clé `accepting-human`) ou un geste qu'aucun
    agent ne peut faire (signature, runner, secret, facturation, permission). Commente le ticket
    avec le geste et la recommandation, pose `ready-for-human`, retire `ready-for-agent`,
    `agent-claimed` et l'assignation, et continue les autres tickets ; le compte rendu liste le
    geste.

  Un détail d'implémentation que la spec ne fixe pas relance directement le coder avec « décide-le
  et écris-le dans la PR ». Un ticket n'est jamais relancé deux fois sur la même question : si la
  question revient, commente le ticket, pose `needs-info`, retire `ready-for-agent`,
  `agent-claimed` et l'assignation, et continue. Aucune question n'arrête le passage.
- `RESULT: FAILED` : commente le ticket avec la commande et sa sortie, retire `agent-claimed` et
  l'assignation. **Arrêt sur incident.** `COMMAND: agent-clock` fait exception, ci-dessous.
- `RESULT: FAILED` avec `COMMAND: agent-clock` : `guard_agent_clock` a arrêté le coder à la minute d'arrêt de
  la clé `agent-clock`. Ce n'est pas un incident, ni ici ni à l'étape 3. Premier arrêt d'une partie : après les
  contrôles d'avant lancement, lance un `forge:coder` neuf sur la même partie, qui repart de la branche poussée
  (la consigne de « La reprise », dans la section de l'agent épinglé ; sans branche poussée, de la base) et reprend la même PR en
  mode sync ou correction. Le worktree modifié de l'agent arrêté reste, tu n'y touches pas. Second arrêt sur la
  même partie : commente le ticket (ce qui est poussé et ce qui reste, lus du `STATE`), pose
  `needs-your-attention` sur le ticket et sur sa PR quand elle existe, retire `agent-claimed` et l'assignation,
  libère le verrou du ticket
  (`uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/hooks/agent_lock.py" release . <n>`, code 1 quand
  la session n'en tient pas) ; le ticket quitte la file de ce passage et tu passes au ticket suivant.

## 3. Relire et fusionner, une PR à la fois

Jamais deux `/forge:qc` en même temps : la fusion est sérielle. Prends la première PR de la file.

1. **À jour ?** `git fetch origin`, puis
   `git merge-base --is-ancestor origin/<base> origin/<branche de la PR>`.
   - Oui : étape 3.2.
   - Non : lance un `forge:coder` en **mode sync** (au premier plan, `isolation: worktree`) avec la
     PR, le ticket et la base, `model: haiku` et la ligne `MODE: sync`. Lis sa sortie comme à
     l'étape 2. `RESULT: PR` : étape 3.2. `RESULT: BLOCKED` avec `QUESTION: conflict in ...` :
     relance-le une fois sans `model` ni la ligne, sur Sonnet. Un autre `BLOCKED`, ou
     `FAILED` hors `COMMAND: agent-clock` (étape 2) : commente la PR, pose `needs-your-attention`,
     **arrêt sur incident**.

   Une PR se remet à jour avant sa revue, jamais après son verdict : `forge:qc-gate` doit mesurer
   la tête qui fusionnera.
2. **Intacte ?** `gh pr view <n> --json state,reviews,comments` : la PR est ouverte, sans revue
   GitHub, et sans verdict `ROUND:` si un coder de ce passage l'a ouverte. Sinon elle a été jugée
   ou fusionnée hors de `/forge:qc` : pose `needs-your-attention`, **arrêt sur incident**.
3. Lance le skill `forge:qc` sur la PR. Il attend d'abord la CI de la tête sans modèle (`ci_wait.py`, en
   fond, avant de prendre le tour de relecture), puis mesure, juge, fusionne sur ACCEPT, and stops the PR open with
   `needs-your-attention` on its third REJECT. Sur un REJECT au tour 1 ou 2, la correction
   revient à un `forge:coder` en **mode correction** (au premier plan, `isolation: worktree`), avec
   la PR, le ticket, la base et le verdict ; le coder qui a ouvert la PR, repris par
   `SendMessage`, s'il est encore joignable. Après le REJECT du tour 2, la correction jugée au
   tour 3 part sur un coder neuf, `model: opus` et la ligne `ESCALATION: #<PR> round 3`.
   Lis sa sortie comme à l'étape 2 ; `BLOCKED` ou
   `FAILED` hors `COMMAND: agent-clock` (étape 2) : **arrêt sur incident**. Tu ne corriges rien toi-même. Puis
   `/forge:qc` reprend au tour suivant.

   **CI rouge** (`ci_wait.py`, code 1) : ni verdict ni tour de revue consommé. La correction revient de la même
   façon à un `forge:coder` en mode correction, avec la PR, le ticket, la base et les noms des checks rouges à la
   place du verdict ; `BLOCKED` ou `FAILED` hors `COMMAND: agent-clock` (étape 2) : **arrêt sur incident**. Puis
   `/forge:qc` reprend sur la nouvelle tête. Au troisième rouge d'un même check, ou sur un code 2 ou 3 : `needs-your-attention`, la PR sort de la
   file, et ce n'est pas un arrêt sur incident : le passage continue.

Après `/forge:qc` :

- **Fusionnée sur la branche par défaut** : `Closes #n` ferme le ticket.
- **Fusionnée sur une autre base** : GitHub ne ferme un ticket que sur la branche par défaut.
  Ferme-le toi-même, pour débloquer la suite :
  `gh issue close <n> --comment "Fusionné dans <base> par #<pr> ; atteindra la branche par défaut avec <base>."`
- **Fusionnée, et le ticket qu'elle ferme porte `sev1` ou `sev2`** (`gh issue view <n> --json labels`) :
  c'est un incident à écrire. Note-le pour la revue sans blâme de l'étape 4 (« La revue d'un
  incident »), qui passe avant le compte rendu.
- **Stopped in round 3** (`needs-your-attention`, PR open): the ticket leaves the queue of this
  pass; the human decides, and only their grant (`GRANTED:`) opens a round 4.
- **`needs-your-attention` sans fusion**, ou fusion refusée, hors l'arrêt de la CI de l'étape 3, les
  arrêts sur budget d'une PR (étape 4) et l'arrêt de l'horloge d'un juge après sa relance (la PR sort de la
  file, le passage continue) : **arrêt sur incident**.
- **Après chaque fusion**, relance
  `uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/question_delay.py" due <projet>`
  (l'étape 0.9) et traite chaque ligne `ECHUE:` comme là : la revue et la fusion ont pris du temps, et une question a pu
  passer le délai pendant ce temps. Relance aussi `usage_alert.py` (étape 0.10).

Une fusion déplace la base : les autres PR de la file passeront par 3.1. Elle peut aussi débloquer
des tickets : passe par l'étape 3 bis (la revue de bout en bout), relis l'étape 1, puis retourne à
l'étape 2.

## 3 bis. La revue de bout en bout

Après chaque PR fusionnée sur la base du passage, et avant la fusion suivante (la revue joue
l'application sur une base qui ne bouge pas), tu décides si le parcours de la feature est touché.
Ni minuterie, ni geste humain : la fusion déclenche, ou rien ne se lance.

1. **Déclencher.** Les fichiers de la PR fusionnée (`gh pr diff <n> --name-only`, écrits dans un
   fichier), puis

   ```
   uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/revue_boucle.py" declencher --files <fichier> --matrice <matrice.md> --ticket '#<n>'
   ```

   Code 0 (`REVUE declenchee`) : un fichier du diff est sous un chemin de la clé `journey-paths`
   (le front, ou une API qu'il consomme), et les lignes `ECRAN` disent les écrans touchés, ceux que
   la matrice relie au ticket (`ECRAN tous` : le ticket n'en nomme aucun, le parcours entier se
   joue). Code 1 : pas de revue pour cette fusion, et le diff ne touche pas le parcours, ou la clé
   est absente, « sans objet (clé `journey-paths` absente) », que tu rapportes sans rien deviner.
   Sans `matrice.md` ni `parcours.md` dans le dossier de la feature, la revue est sans objet aussi.
2. **Revoir.** Lance le skill `forge:feature-review F-NNNN` sur les écrans touchés, depuis la base à
   jour. C'est toi qui l'exécutes, jamais un coder : le skill ne se confie pas à l'agent qui a codé.
   Chaque clé qu'il lit et que le fichier ne porte pas rend son étape « sans objet », et sans
   capture il n'y a pas de revue (la revue s'arrête et tu le rapportes).
3. **The gaps go to the existing tickets.** A review opens no ticket: the loop comments each gap
   itself, without the human's agreement (sans accord de l'humain), on an existing ticket of the
   feature. Write to a file the lines `#n<TAB>identifiants` of the feature's open tickets (their
   `Couvre :` line), then pass the `TICKET` lines to

   ```
   uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/revue_boucle.py" doublons <lignes TICKET> <ouverts>
   ```

   A `DEJA-COUVERT` line names the open ticket that covers the identifier: the gap is commented
   there, with title, severity, capture, identifiers, finding, exit criterion and `Couvre :`. A
   `PUBLIER` line has no such ticket: its gap is commented on the feature's tracking issue
   (`issue:` of `idee.md`), and the report names it. `OMIS` is reported, without a comment. A
   commented ticket stays `ready-for-agent` and goes back through the passage as a part of itself
   (`Refs #n`), like any ticket (coder at step 2, `forge:qc` at step 3), and its merge triggers again
   the review of step 1 of this section, which replays the journey (rejoue le parcours). The only
   exception: a defect that prevents a merge opens a ticket (`gh issue create`) whose body carries
   `Motif : fusion-bloquee #<pr>` and `Feature: F-NNNN`. When the goal of that ticket is the lead time
   of the factory itself (CI time, gates, relays), add the label of the key `speed-label` to it
   (`--label`), so it jumps the queue after `sev1`; it replaces no severity. The key absent is
   « sans objet (clé `speed-label` absente) » and no label is guessed; the label must exist on the
   repository, the agent does not create it (`ne la crée pas`). A ticket whose goal is something else
   never gets it.
4. **Le journal et l'arrêt.** Le journal de la feature (`revue/boucle.tsv`, dans le dossier de la
   feature) est écrit sur la branche de la revue et livré dans sa PR, avec la matrice et le compte
   rendu. Quand un ticket qui porte une ligne `Couvre :` fusionne, avant la revue qu'il déclenche,
   inscris-le : `revue_boucle.py correction <journal> --ticket '#n' --couvre '<identifiants>'`.
   Après chaque revue, inscris son verdict (sans `--ecrans` quand la revue a joué le parcours entier) :

   ```
   uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/revue_boucle.py" tour <journal> verdict.tsv --matrice <matrice.md> --ecrans "<écrans touchés>"
   uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/revue_boucle.py" retours <journal>
   ```

   Un écart qui revient est un identifiant de la source de nouveau non `tenu` après un premier écart
   **et** après une correction : un ticket fusionné qui le couvrait (ligne `correction`), ou un tour
   où il était `tenu`. Deux tours sans correction entre eux sont un seul écart vu deux fois, pas un
   retour : l'**identifiant de la source**, son état et les corrections fusionnées font foi, jamais le
   numéro d'un ticket comme clé de l'écart. Un écart revenu deux fois (code 1, ligne `ARRET`) arrête la boucle : plus aucun
   écart n'est commenté pour cet identifiant, tu poses `needs-your-attention` sur l'issue de suivi
   avec un commentaire qui nomme l'identifiant, ses constats de chaque tour et les captures, et
   c'est un **arrêt sur incident** (étape 4). L'humain tranche : la source, la spec ou le code.
5. **Caps.** The loop has no round cap of its own and adds no default: its duration counts in the
   passage's, the tokens of `forge:review-judge` and `forge:review-recheck` in its agent tokens, and
   `.claude/PAUSED` stops it like the rest. A cap reached closes the tap of coders (step 4): the
   commented tickets stay `ready-for-agent`, the report names them, and the next passage takes them
   back. The return of a gap bounds the rounds otherwise.
6. **La PR de la revue.** Chaque revue ouvre une PR (matrice, rapport, captures, compte rendu,
   journal), qui ne ferme aucun ticket. Passe-la par l'étape 3 (`/forge:qc`, fusion si `ACCEPT`)
   **avant la revue suivante** : la revue d'après part ainsi d'une base qui porte la matrice et le
   journal du tour précédent, et le tour est numéroté une fois. Une PR de revue refusée ou non
   fusionnée est un **arrêt sur incident**.

Un arrêt ferme le robinet, il ne coupe pas le travail en cours : plus aucun coder ne part, et ceux
en vol vont jusqu'à leur sortie, que tu traites comme à l'étape 2.

- **Le budget d'un ticket** (clé `ticket-budget`). Chaque agent lancé pour un ticket (coder, remise
  à jour, correction, `forge:qc-gate`, `forge:qc-conf`, décideur) s'inscrit à sa fin, depuis le texte
  de sa notification, dans un registre du passage (un fichier hors du dépôt) :

  ```
  uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/ticket_budget.py" ajouter <registre> --ticket '#n' --role <rôle> --notification <fichier>
  ```

  Une notification sans `subagent_tokens` est refusée (code 2) : dis-le, ne compte pas zéro. Avant
  chaque lancement pour un ticket (coder, remise à jour, correction, `forge:qc`, décideur), lance

  ```
  uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/ticket_budget.py" controle <registre> <projet> --ticket '#n' --depuis <heure de la prise du ticket, ISO> --verdict '<dernier verdict>'
  ```

  `--depuis` ajoute la part de la session principale depuis la prise du ticket, lue par
  `token_audit.py`. Code 0 : lance. Sortie « sans objet (clé `ticket-budget` absente) » : aucun
  plafond, tu le dis dans le compte rendu avec le nom de la clé. Code 1 (`BUDGET depasse`) : tu ne
  lances rien pour ce ticket, tu poses `needs-your-attention` sur le ticket et sur sa PR avec un
  commentaire qui donne la somme, le budget, le détail par rôle (lignes `DETAIL`) et le dernier
  verdict, puis tu passes au ticket suivant : ce n'est pas un arrêt sur incident. Code 2 : la clé
  est mal formée, arrête-toi et rends le message. Les sommes entrent dans la passation : sous
  `jetons_agents`, les lignes de `ticket_budget.py passation <registre>`. Un relais qui reprend le
  passage charge ces lignes (`ticket_budget.py reprendre <registre> <passation>`) avant son premier
  contrôle, et ne repart pas de zéro.
- **Le budget d'une PR** (clé `pr-token-budget`). Les agents d'une PR s'inscrivent aussi sous elle, dans le même
  registre, par `ticket_budget.py pr-ajouter <registre> --pr '#m' --role <rôle> --agent <id>` : dès que la PR
  existe, les coders de sa partie (étape 2), puis chaque agent à son lancement. Avant chaque lancement ou reprise
  d'un agent pour une PR ouverte (remise à jour, correction, `forge:qc`, renvoi du coder, décideur), après le
  contrôle du ticket, lance `ticket_budget.py pr-controle <registre> <projet> --pr '#m'`. Les commandes entières,
  les codes et l'arrêt sont ceux de `/forge:qc`, section **Budget de la PR**. Sur un dépassement (`BUDGET-PR depasse`),
  la PR reste ouverte, aucun nouvel agent ne part pour ce ticket et aucune nouvelle partie, ceux en vol finissent, un
  ACCEPT se fusionne, tu poses `needs-your-attention` sur le ticket et sur la PR avec le commentaire que la section
  décrit, puis tu passes au ticket suivant : ce n'est pas un arrêt sur incident. La passation porte aussi les
  inscriptions (lignes `PR #m rôle id` de `passation`), que `reprendre` recharge ; les journaux, eux, restent sur le
  poste qui les a écrits.
- **Plafond atteint** : `--max` tickets lancés, la durée depuis l'heure de départ, ou les jetons
  d'agents. Ces jetons sont la somme des `subagent_tokens` que rend le bloc `<usage>` de chaque
  agent du passage, coders et agents de `/forge:qc` compris ; les tiens ne se lisent pas. Vérifie
  les trois, et `.claude/PAUSED`, avant chaque lancement de l'étape 2. La file de revue se vide
  normalement (étape 3, remises à jour comprises), puis tu rends compte.
- **Arrêt sur incident** (échec, remise à jour impossible, fusion refusée ; une question n'arrête
  jamais le passage, étape 2) : plus aucun `/forge:qc` ne part non plus. Les PR de la file restent
  ouvertes ; le passage suivant les reprend en tête (étape 1, priorité 1). Tu rends compte dès que
  plus aucun coder n'est en vol.
- **La revue d'un incident.** Chaque arrêt sur incident, et chaque PR fusionnée qui ferme un ticket
  `sev1` ou `sev2` (étape 3), a sa revue sans blâme : lance le skill `forge:incident` avec l'incident en
  une phrase (ou le numéro du ticket `sev1` ou `sev2`), une fois que plus aucun coder n'est en vol et
  avant le compte rendu. Une revue par incident, deux arrêts de même cause comptent pour un. La revue
  se pose dans le dossier de la clé `incident-dir` ; sans cette clé, le skill rend « sans objet (clé
  `incident-dir` absente) » et tu le dis dans le compte rendu avec le nom de la clé, sans écrire de
  revue. Une revue qui sort sans correctif ou refusée par son contrôle ne change pas l'arrêt : dis-le
  au compte rendu. Sa PR se relit par l'étape 3 comme les autres.
- **Frontière vide, rien en vol, file vide** : toutes les sous-issues fermées, étape 5 ; des
  tickets encore ouverts (humains ou bloqués), étape 6.

## 5. Après le dernier ticket

Quand toutes les sous-issues sont fermées, lance d'abord la revue de bout en bout **en entier** :
`forge:feature-review F-NNNN` sur le parcours complet (son compte rendu porte `PORTEE: entière`),
dont la PR est relue et fusionnée comme à l'étape 3 bis, puis la porte de la recette, sur le compte
rendu que la revue a livré (`<dossier de la feature>/revue/compte-rendu.txt`) :

```
uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/revue_boucle.py" porte <dossier de la feature>/revue/compte-rendu.txt
```

`FERMEE` (code 1) : la revue a laissé un `bloquant` ou un `majeur`, ou n'a pas porté sur le parcours
entier. Ses tickets, publiés comme à l'étape 3 bis, rouvrent des sous-issues : retourne à l'étape 1
et rejoue la boucle jusqu'à la porte `OUVERTE` (zéro `bloquant` et zéro `majeur`), un `ARRET` ou un
plafond. Les `mineur` restent au rapport et n'arrêtent rien. Le tour de cette revue entre au journal
comme les autres. La clôture, elle, exige 100 % de la matrice (`matrice.py --cloture`, dans
`forge:feature-close`). Puis lis l'état de la feature (`/forge:feature-status F-NNNN`, ou les
en-têtes des documents de son dossier) :

- pas de recette : lance le skill `forge:feature-verify F-NNNN`, sur la base du passage. Sa PR est
  de la doc, relue par `/forge:qc` en une passe. Puis arrête-toi :
  **`/forge:feature-accept F-NNNN recette`** est à l'humain de la clé `accepting-human` ;
- recette acceptée, pas de doc livrée : lance le skill `forge:feature-close F-NNNN`, puis
  arrête-toi : **`/forge:feature-accept F-NNNN livree`** est à cet humain ;
- un document `en-revue` : arrête-toi, il attend son acceptation.

Tu ne lances jamais `/forge:feature-accept`, et tu ne fermes jamais l'issue de suivi :
`forge:feature-close` le fait, après acceptation.

## 6. Rendre compte

Au décideur :

```text
| Ticket | PR | Remise à jour | Verdict | État |
|---|---|---|---|---|
| #244 | #280 | 1 | ACCEPT au tour 1 | fusionné sur <base>, fermé |
| #245 | #281 | 0 | - | ouverte, en file |
```

Puis, pour chaque incident du passage, la revue que `forge:incident` a écrite (son chemin et sa classe
de correctif), ou « sans objet (clé `incident-dir` absente) » ; la durée du passage et ses jetons
d'agents, qui calibrent les plafonds ; la **raison de l'arrêt**, en une ligne (plafond atteint et lequel, pause, reprise épuisée, remise à jour
impossible, acceptation attendue, tickets humains restants) ; les questions passées à l'arbitre de
domaine et les tickets `ready-for-human` ou `needs-info` ; la dernière ligne d'usage de la semaine
(étape 0.10), `Weekly usage unread` compris ; chaque clé de `docs/agents/usine.md`
trouvée absente ; les actions actives du budget d'erreur et les tickets qui attendent sous un gel ;
et **ce que le décideur doit faire**, jamais répondre à une question : faire un
geste qu'aucun agent ne peut faire sur un ticket `ready-for-human` en le nommant, taper
`/forge:feature-accept`, ou relancer `/forge:feature-build F-NNNN` pour la suite. Une moyenne de
plus d'une remise à jour par PR dit que le parallélisme coûte plus qu'il ne rapporte : signale-le.

## Mode `--ticket`

Avec `--ticket <n>`, tu es un **agent épinglé** : un répartiteur t'a lancé, sans interface, pour un seul
ticket `#<n>` de la feature `F-NNNN`, après l'avoir revendiqué (l'assigné, l'étiquette `agent-claimed` et le
verrou local sont posés avant ton lancement). Tu ne mènes que le ticket `#<n>`, par `forge:coder` puis
`forge:qc`, et tu ne revendiques aucun autre ticket, même prêt. Sans `--ticket`, rien de cette section ne
s'applique : les étapes 0 à 6 sont celles d'avant, à la lettre.

**Le contrôle du ticket.** L'étape 0.5 (une seule session par projet) est remplacée par le contrôle du verrou
du ticket, qui doit être tenu par la session elle-même. Les autres points de l'étape 0 se lisent comme
écrits (la porte, la base, le coder, l'heure de départ, le budget d'erreur), sauf le point 9, sauté : les
questions échues sont celles du répartiteur, et tu n'en lances ni `due` ni `route`. Le fichier
`.claude/PAUSED`, la porte et le budget d'erreur restent lus comme ailleurs. Lis le ticket
(`gh issue view <n> --json state,labels,assignees`, et `gh api repos/<dépôt>/issues/<n>` pour
`issue_dependencies_summary.blocked_by`), puis, depuis ton arbre de travail :

```
uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/hooks/agent_lock.py" check . <n>
```

Tu t'arrêtes, sans rien écrire (ni commentaire, ni étiquette, ni verrou, ni branche), en disant dans ta
sortie pourquoi, quand :

- le ticket est fermé ;
- il a un bloqueur ouvert (`issue_dependencies_summary.blocked_by`, comme à l'étape 1) ;
- il est arrêté sur le budget d'une PR (`needs-your-attention` et un commentaire `BUDGET-PR depasse`, sur lui
  ou sur sa PR, étape 1) ;
- il ne porte ni `ready-for-agent` ni `agent-claimed` : il n'est ni prêt ni revendiqué pour ce lancement ;
- `check` sort en 1 : le ticket n'a pas de verrou, ou le verrou est mort, illisible ou tenu par un autre
  processus que ta session. Sans verrou, tu ne reprends pas l'étape 0.5 d'une session longue : tu n'es pas la
  session du projet. Un code 2 est un appel faux : arrête-toi et rends son message ;
- un fichier `.claude/PAUSED` existe (son texte est la raison), ou la porte, ou le budget d'erreur arrête
  l'étape 0 comme il l'arrêterait ailleurs ; sous un `feature-freeze` actif, un ticket qui ne porte ni `bug` ni
  `escaped-defect` s'arrête de même.

**Ce que tu mènes.** Pas de frontière ni de file ordonnée : l'étape 1 se réduit à ce ticket. Tu ne revendiques
pas le ticket `#<n>` (le répartiteur l'a déjà revendiqué) : saute l'étape 2.1 et ne lis aucun autre ticket
prêt. `--max` et `--parallel` n'ont pas d'objet, un seul coder part à la fois, et les plafonds de durée et de
jetons (étape 4), `.claude/PAUSED` et les contrôles du budget et du poste avant chaque lancement restent ceux
de l'étape 2. Le tour 0, le coder et la lecture de sa sortie suivent l'étape 2, la relecture et la fusion de
sa PR l'étape 3, sur ce ticket seulement, sans les lignes `due` ni les remises à jour d'autres PR.

**La reprise.** Un agent précédent a pu laisser du travail sur ce ticket : cherche-le avant de lancer un coder.
Une PR ouverte qui cite le ticket (`gh pr list --state open --search "<n> in:body"`, puis `Closes #<n>` ou
`Refs #<n>` vérifié dans le corps) donne aussi sa branche ; à défaut, une branche que le ticket nomme dans un
commentaire, que `git ls-remote --heads origin <branche>` trouve.

- **Une PR ouverte** : elle entre dans l'étape 3, sans recoder, et tu n'ouvres aucune nouvelle PR.
- **Une branche sans PR** : lance le coder avec son brief de l'étape 2 et cette consigne en plus : « la branche
  `<b>` porte déjà le travail d'un agent précédent : pars d'elle (`git fetch origin`,
  `git switch --detach origin/<b>`, puis l'installation), complète sans refaire ce qui est fait, pousse par
  `git push origin HEAD:<b>` et ouvre la PR de cette branche, sans en créer une autre ». Le plafond de PR du
  ticket compte comme à l'étape 2 celles qui sont déjà ouvertes ou fusionnées.
- **Ni l'une ni l'autre** : sans branche ni PR, le coder part de la base, comme à l'étape 2.

**Une question.** Un détail d'implémentation que la spec ne fixe pas ne se pose pas : décide-le et écris-le
dans la PR, comme à l'étape 2. Une vraie question (un `RESULT: BLOCKED` du coder qui touche un chiffre, un
contrat, un schéma ou une règle du `CLAUDE.md`) ne part pas à `forge:staff-engineer` ni à
`forge:product-owner` depuis cette session : elle se pose sur le ticket, dans cet ordre.

1. Commente le ticket, un commentaire par question, en trois lignes (format G5) :

   ```text
   Question : <la question du coder>
   Recommandation : <sa recommandation>
   Décideur : staff-engineer
   ```

   `Décideur : product-owner` quand la question est produit ou UX, selon `decision-matrix` ; une ligne absente
   vaut `staff-engineer`. Si le commentaire échoue, n'écris rien d'autre : le ticket n'attend pas une question
   qui n'est pas posée.
2. Pose `needs-info`, retire `ready-for-agent`, `agent-claimed` et l'assignation :
   `gh issue edit <n> --add-label needs-info --remove-label ready-for-agent --remove-label agent-claimed --remove-assignee @me`.
3. Libère ton verrou :

   ```
   uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/hooks/agent_lock.py" release . <n>
   ```

4. Arrête-toi, la question en sortie. Tu ne lances ni décideur ni `route` : au délai de
   `question-default-delay`, le répartiteur fait trancher la question, puis `route --apply` rend
   `ready-for-agent` au ticket sur une décision par défaut, et un agent reprend depuis la branche et la PR.
   Un `BLOCKED` du plafond de PR n'est pas une question : comme à l'étape 2, commente le ticket et pose
   `needs-your-attention`, puis arrête-toi.

**L'arrêt.** Quand la PR est fusionnée, ou que son verdict est posté (un `ACCEPT` sur un chemin protégé qui
attend l'humain, l'arrêt du tour 3, `needs-your-attention`), ou sur l'arrêt de la CI de l'étape 3, ou sur un second arrêt de l'horloge (coder ou juge), ou sur un arrêt sur incident, tu rends compte en
une ligne du tableau de l'étape 6 et tu t'arrêtes : tu ne lances aucun autre ticket, ni la revue de bout en
bout (étapes 3 bis et 5), que mène la session de la feature sans `--ticket`.
