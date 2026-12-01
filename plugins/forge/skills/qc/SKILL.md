---
name: qc
description: "Revue et fusion d'une PR par l'agent, en deux temps (forge:qc-gate mesure, forge:qc-conf juge), verdict et rapport postés sur la PR, fusion si ACCEPT. À lancer après avoir ouvert ou mis à jour une PR, quand on demande de relire une PR, ou depuis forge:feature-build. Jamais par l'agent qui a codé la PR : sans les deux juges, il jugerait et fusionnerait seul son propre travail."
argument-hint: <numéro de PR>
---

# Revue en deux temps, puis fusion

**La CI d'abord, sans modèle.** Avant de prendre le tour, à chaque tête de la PR (la première, puis après
chaque correction ou remise à jour de sa branche), lance en fond (`run_in_background: true`, avec un
`timeout` d'outil de 3 700 000 ms, au-dessus des 3600 s que le script attend au plus) :

```
uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/ci_wait.py" <projet> <pr>
```

Sa fin te réveille : ne la surveille pas et n'attends les checks par aucun autre moyen. Le script lit
`gh pr checks` toutes les 15 s. Selon sa sortie :

- **Code 0** : chaque contexte de la clé `required-contexts` est là, aucun check en cours ni rouge : prends le tour.
- **Code 0** avec « sans objet (clé `required-contexts` absente) » : rien n'a été lu, et ce code 0 n'est pas un vert,
  ne l'écris nulle part comme tel. Prends le tour ; les checks restent à la mesure.
- **Code 1** : un check rouge, une ligne `ROUGE:` par nom. Pas de tour, pas de verdict, aucun tour de revue consommé :
  les checks nommés se corrigent, et eux seuls, puis l'attente reprend sur la nouvelle tête. Depuis
  `/forge:feature-build`, la correction passe par `forge:coder` en mode correction, avec les noms des checks, pas par
  toi. Poste à chaque rouge un commentaire de PR `CI-ROUGE: <sha de la tête> <noms>` et compte ceux de la PR : au
  troisième rouge d'un même check, pose `needs-your-attention` et arrête-toi, sans correction.
- **Code 2 ou 3** (appel faux ou `gh` illisible ; délai passé, les manquants imprimés), et toute autre fin, commande
  arrêtée par l'hôte comprise : pose `needs-your-attention` avec la sortie, arrête-toi ; la PR sort de la file.

Une seule relecture tourne à la fois par projet : deux revues en même temps se disputeraient la copie du
dépôt et fausseraient le contrôle d'état ci-dessous. La CI attendue, et avant toute autre chose, les relevés d'état compris,
prends le tour (`<projet>` est le dépôt, `.` d'ordinaire), la commande lancée avec un délai d'outil de 600 000 ms :

```
uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/hooks/agent_lock.py" take-review <projet> --wait 540
```

Code 0 : le tour est à toi, passe aux relevés. Code 1 : une autre relecture le tient, et la commande a attendu
540 s sans que tu aies rien relevé ni lancé, donc cette attente ne fait pas échouer le contrôle d'état : relance-la
tant que le code est 1. Code 2 : appel illisible, session inconnue ou verrou de relecture resté illisible après l'attente
(la sortie nomme le fichier, qu'aucune relance ne répare) : pose `needs-your-attention` avec la sortie, arrête-toi.

Le tour est un verrou de la session : une session qui meurt le libère d'elle-même, une qui l'oublie bloque les autres
jusqu'à sa fin. Libère-le (`release-review <projet>`, même commande) à chaque fois que tu cesses de relire : sur ACCEPT
une fois la fusion faite ou arrêtée, sur REJECT avant de laisser la correction se faire, sur `FAILED`, et à chaque arrêt
par `needs-your-attention` (code 3 et budget compris). Tu le reprends à l'étape 1 quand la relecture reprend.

Le mesureur et le juge sont deux agents distincts, aux outils différents à dessein :
`forge:qc-gate` n'a que Bash, `forge:qc-conf` n'a ni Edit ni Write. Le hook `guard_readonly` du
plugin borne leur Bash, et ne rien modifier reste aussi une consigne de leur rôle. Relève
`git rev-parse HEAD`, `git status --short` et `git config --list --local` avant de les lancer,
puis vérifie après leur passage que les trois n'ont pas bougé avant de poster : un commit laisse
le statut vide, et une installation peut écrire dans la configuration git. Un écart : ne poste
rien, pose `needs-your-attention` avec l'écart, arrête-toi.

Toi, tu orchestres, tu postes et tu fusionnes. Personne ne relit après toi : l'humain n'est
qu'alerté.

Le projet décrit son usine dans `docs/agents/usine.md` ; ce skill en lit les clés `agent-autonomy`,
`protected-path`, `never-weaken` et `budget-action`.

## Une passe ou deux

Une PR dont le diff ne touche que des fichiers de verrou et les lignes de version d'une montée
Dependabot mineure ou corrective, ou que du Markdown hors `CLAUDE.md`, `.claude/`, `docs/adr/` et
les chemins de la clé `protected-path` et ceux des entrées de la clé `never-weaken` (le chemin est
la première partie de l'entrée : seul `forge:qc-gate` les mesure), est revue en **une passe** : pas
de `forge:qc-gate`,
`forge:qc-conf` seul, qui relève lui-même les checks de la PR et `git merge-tree` avec la base. Le
verdict, le rapport et la suite sont les mêmes. Tout le reste passe par les deux temps ci-dessous.
Une seule chose de `forge:qc-gate` reste due en une passe : le rejeu des sondes des `BLOCKER` (étape
4), qui est un mode (`MODE: probes`) et non le tableau. Une phrase prouvée fausse en est le cas
habituel, et une PR de prose en rend souvent une.

## Budget de la PR

Une PR dépense au plus les jetons de la clé protégée `pr-token-budget`. `ticket_budget.py` les lit dans les journaux
que Claude Code écrit pour ses agents, sous le dossier de configuration du poste : entrée, écriture de cache et sortie,
chaque réponse une fois. La lecture de cache ne compte pas, ni la session principale.

**Inscrire.** Chaque agent lancé pour la PR s'inscrit dès que son identifiant est connu (l'`agentId` rendu au
lancement, ou le `<task-id>` de sa notification) : `forge:qc-gate` (rejeu des sondes compris), `forge:qc-conf`, le
coder qui l'a ouverte, chaque correction et chaque remise à jour, les coders lancés pour la même partie avant son
ouverture, et un décideur consulté sur elle. Le registre est celui du passage (`/forge:feature-build`) ; lancé seul,
un fichier hors du dépôt que tu gardes toute la session.

```
uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/ticket_budget.py" pr-ajouter <registre> --pr '#m' --role <rôle> --agent <id>
```

**Contrôler**, avant chaque lancement ou reprise d'un agent pour la PR (les étapes 2, 3, 4 et la correction de
l'étape 7), les agents précédents inscrits :

```
uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/ticket_budget.py" pr-controle <registre> <projet> --pr '#m'
```

- Code 0 : lance. Sortie « sans objet (clé `pr-token-budget` absente) » : aucun plafond, dis-le dans `REX`. Sortie
  « aucun agent inscrit » : rien n'est mesuré ; c'est attendu avant le premier agent que tu connais, dis-le dans `REX`.
  Une ligne `NOTE` (réponses partielles, lignes illisibles) dit que la somme réelle peut être plus haute : reporte-la
  dans `REX`.
- Code 1 (`BUDGET-PR depasse`) : l'arrêt sur budget, ci-dessous.
- Code 2 : appel, clé ou registre illisible : pose `needs-your-attention` avec le message, libère le tour
  (`release-review <projet>`), arrête-toi.
- Code 3 (`BUDGET-PR illisible`) : un agent inscrit n'a pas de journal lisible sur ce poste (un relais venu d'un autre
  poste, un journal effacé), la somme est inconnue et ne vaut pas zéro. Aucun agent ne part : pose
  `needs-your-attention` avec la sortie, libère le tour, arrête-toi.

**L'arrêt sur budget.** La somme dépasse la clé : la PR reste ouverte, aucun nouvel agent ne part pour elle, ni
aucune nouvelle partie du ticket ; ceux en vol finissent, et un ACCEPT se fusionne (étape 8, ses arrêts compris : la
fusion ne lance aucun agent). Une étape qui demanderait un agent (rejeu des sondes, correction, remise à jour) ne se
fait pas. Puis :

1. Pose `needs-your-attention` sur le ticket et sur la PR, avec sur chacun un commentaire dont la première ligne est
   la ligne `BUDGET-PR depasse` rendue par le script (la somme, le budget). Le commentaire donne ensuite le détail
   par rôle (lignes `DETAIL`), le dernier verdict, l'étape non lancée et les sorties possibles : finir la PR à la
   main, la fermer, ou changer la clé (un geste de l'humain).
2. Libère le tour (`release-review <projet>`).
3. Tant que l'étiquette est là, aucun passage ne reprend ce ticket et aucun agent ne la retire ; lancé sur une PR qui
   porte cet arrêt, ce skill ne lance aucun agent, le dit et s'arrête. Depuis `/forge:feature-build`, la file passe au
   ticket suivant : ce n'est pas un arrêt sur incident.

## Étapes

1. **Identifier la PR et le tour.** Si tu ne tiens plus le tour (libéré au passage précédent) : prends-le d'abord, par la
   commande du début, une fois la CI de la tête attendue.
   `gh pr view <n> --json number,author,headRefName,headRefOid,baseRefName,labels,body,comments`.
   A PR has three rounds at most, counted by the verdicts posted on it: each one
   posted adds one, so after `ROUND: 1` this is round 2. A `ROUND: 3` already
   rejected: there is no round 4 unless the human grants one, whose link the verdict carries as
   `GRANTED: <https link>`; without it, go to step 6. Chaque verdict porte la ligne
   `HEAD: <sha>` de la tête jugée : un verdict sur la tête actuelle n'est pas à refaire, un
   verdict sur une tête plus ancienne dit quel tour a eu lieu et ce qui a changé depuis.
2. **Mesurer.** Lance l'agent `forge:qc-gate` avec le numéro de PR et le tour. Attends son tableau.
3. **Juger.** Lance l'agent `forge:qc-conf` avec le numéro de PR, le tour, le tableau de
   `forge:qc-gate` recopié tel quel, et aux tours 2 et 3 les bloqueurs du tour précédent. Ne lui impose pas
   d'autre format que le sien.

   **Un juge arrêté par l'horloge.** Un rapport qui s'ouvre par `agent-clock: stopped, no verdict`
   (`forge:qc-gate`, rejeu des sondes compris, ou `forge:qc-conf`, arrêté par `guard_agent_clock` à la minute
   d'arrêt de la clé `agent-clock`) n'est ni un tableau ni un verdict : aucun verdict posté, aucun tour de revue
   consommé, et le script de l'étape 4 ne le lit pas. Relance une fois un agent neuf du même nom, avec la même
   entrée, après le contrôle du budget de la PR. Second arrêt : pose `needs-your-attention` sur la PR et sur son
   ticket, avec un commentaire qui nomme le juge arrêté, libère le tour (`release-review <projet>`), arrête-toi.
4. **Lire le verdict.** Écris-le dans un fichier, puis :

   ```
   uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/parse_output.py" verdict <fichier>
   ```

   Code 0 : le verdict est lisible ; vérifie que son `HEAD` est la tête actuelle de la PR. Code 1 :
   relance `forge:qc-conf` une fois, avec la phrase que le script a rendue. Un second échec, ou un
   `HEAD` qui n'est pas la tête : la revue est `FAILED`, ne fusionne pas, pose
   `needs-your-attention` avec la raison, arrête-toi.

   **Rejouer les sondes.** Un `[BLOCKER]` qui repose sur une exécution porte une sonde (`probe:` en
   dernier champ), et il ne compte qu'une fois cette sonde rejouée. La sonde est le nom d'un fichier
   de test de la tête, que `forge:qc-gate` lance par la commande de la clé `red-replay` de la base :
   rien de ce que le juge écrit n'est exécuté comme commande. Quand le verdict en porte,
   lance `forge:qc-gate` avec la ligne `MODE: probes`, la PR, le tour et le verdict recopié tel
   quel ; il rend une ligne par `BLOCKER` (`CONFIRMED`, `NOT REPRODUCED`, `REFUSED`, `NOT RUN` ou
   `DEDUCED`). Écris ces lignes dans un fichier, puis :

   ```
   uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/parse_output.py" verdict <fichier du verdict> --replay <fichier des lignes> --rewrite <fichier du verdict qui tient>
   ```

   Code 0 : poste le verdict qui tient (le fichier de `--rewrite`) à l'étape 5, jamais l'original.
   Il diffère de celui du juge quand une sonde ne s'est pas reproduite : ce `BLOCKER` est devenu
   une `NOTE` « non reproduit », et un `REJECT` qui n'a plus de `BLOCKER` est devenu un `ACCEPT`.
   Une sonde dont le test a été tué au délai compte parmi celles qui ne se reproduisent pas.
   Code 3 : une sonde n'a pas tourné (`NOT RUN` : budget du poste, borne, copie, absence de la clé
   `run-limits`, `test-path` ou `red-replay`) ou n'a pas de ligne. Le `BLOCKER` ne compte ni ne
   tombe : ne fusionne pas, ne poste pas de verdict, pose `needs-your-attention` avec la raison de la
   ligne `NOT RUN`, arrête-toi. Le test tourne dans une copie de la tête sans `.git`, avec les droits
   de la session, comme tout test de la PR. Éprouvé sous Linux seulement.
   Code 1 : une sonde est mal formée ou refusée (`REFUSED` : le nom n'est pas un fichier de test de
   la tête ; un chemin absolu, une partie `..` ou un caractère de shell est refusé dès la lecture du
   verdict), relance `forge:qc-conf` une fois comme ci-dessus. Un verdict sans sonde (aucun
   `[BLOCKER]`, ou des `BLOCKER` « déduits ») ne passe pas par ce mode.
5. **Poster.** Le verdict, tel quel, en commentaire de PR : `gh pr comment <n> --body-file
   <fichier>`. La trace sur la PR est le but : une revue qui n'y figure pas n'a pas eu lieu.
   Le verdict posé, lance les constats récurrents (section **Constats récurrents** plus bas).
6. **Rapporter.** Écris la section `Rapport d'agent` (forme plus bas). Sur une PR que tu as ouverte,
   dans sa description (`gh pr edit <n> --body-file`) ; sur une autre, Dependabot compris, en
   commentaire. Elle est réécrite à chaque tour, jamais laissée périmée.
7. **Suite.**
   - ACCEPT : fusionne (étape 8), sauf ce que les règles **Autonomie**, **Budget d'erreur** et **Chemins
     protégés** plus bas arrêtent.
   - REJECT in round 1 or 2: corrige chaque `BLOCKER`, et seulement eux, pousse, puis reprends à
     l'étape 1. Les `MINOR` et `NOTE` restent dans le verdict. Depuis `/forge:feature-build`, la
     correction passe par `forge:coder` en mode correction, pas par toi. Modèle du coder :
     Sonnet aux tours 1 et 2, Opus pour la correction jugée au tour 3 avec la ligne `ESCALATION: #<PR> round 3`, Haiku en mode sync sans conflit avec la ligne `MODE: sync` ; tenu par le hook `guard_coder_model`.
   - Après la fusion ou la fermeture : un `MINOR` qui change un comportement (code, porte, règle
     appliquée) est reporté en commentaire sur un ticket déjà ouvert qui touche le même code,
     sinon sur l'issue de suivi de la feature ; hors feature, il reste dans le verdict. Il n'ouvre
     pas de ticket. Les `NOTE` et les `MINOR` de prose restent dans le verdict.
   - Un ticket que tu ouvres, dans les seuls cas que les règles du projet admettent (la ligne `Motif :`),
     porte l'étiquette de la clé `speed-label` (`--label`) quand son but est le délai de l'usine
     elle-même (le temps de la CI, des gardes, des relais) : il passe ainsi devant la file, après
     `sev1`. Un autre but ne la reçoit jamais. Clé absente : « sans objet (clé `speed-label` absente) »,
     aucune étiquette n'est devinée ; l'étiquette doit exister sur le dépôt, tu ne la crées pas.
   - REJECT in round 3, with or without a ticket: `needs-your-attention` on the PR, which stays
     open; its ticket leaves the queue, and no new PR takes up the same points. Never close it.
     A round 4 runs only with the human's grant (`GRANTED:`).
8. **Fusionner.** D'abord, reporte chaque PR empilée : pour chaque numéro que rend
   `gh pr list --base <branche de tête> --state open --json number`, lance
   `gh pr edit <m> --base <base de la PR>`. La suppression par `gh pr merge --delete-branch`
   ferme une PR ouverte qui vise encore la branche de tête (constaté le 2026-11-03 sur un projet
   consommateur, fusion à 16:15:10, PR fille fermée à 16:15:14). Si la fusion est ensuite
   refusée, remets chaque PR reportée sur sa base d'avant, `gh pr edit <m> --base <branche de
   tête>`, sans quoi son diff porterait les commits non fusionnés de la mère. Puis
   `gh pr merge <n> --<méthode> --delete-branch --body-file <fichier>`, où `<méthode>` est la
   valeur de la clé `merge-method` (`merge`, `squash` ou `rebase`), seule dans sa commande
   (`guard_git` refuse une fusion accompagnée d'autre chose), puis, dans une commande à part,
   `gh pr edit <n> --add-label agent-merged` : tu agis sous le compte de l'humain, et sans
   l'étiquette la fusion paraîtrait lue par lui. `merge` donne `--merge`, `squash` donne `--squash`,
   `rebase` donne `--rebase`. Sans la clé `merge-method`, tu ne fusionnes pas : la PR reste ouverte
   sur son ACCEPT, pose `needs-your-attention`, écris dans `Attention` `fusion sans objet (clé
   `merge-method` absente)` et `fusionnée par l'agent : non` dans `Verdict`, puis arrête-toi :
   l'humain fusionne. Toujours avec un corps que tu écris : en `squash`, sans lui, GitHub
   écrit sur la base tous les messages de commit de la branche, périmés compris, et une PR reprise
   au tour 2 ou 3 porte un message d'un tour précédent que son correctif a rendu faux. En `merge`,
   les commits de la branche arrivent sur la base quel que soit le corps, et `guard_git` ne lit
   que le corps et la description : avant de fusionner, relis-en les messages
   (`gh pr view <n> --json commits`), et refuse la fusion si l'un porte un mot-clé de fermeture
   d'un ticket que la PR ne cite qu'en `Refs #n`. Le corps, en
   français, décrit la tête fusionnée : un paragraphe par ticket cité, chacun avec son
   `Closes #n`, ou son `Refs #n` suivi des points que la PR livre, pour que le commit garde la
   trace de chacun. Un ticket en `Refs #n` n'est suivi d'aucun mot-clé de fermeture nulle part, ni
   dans le message ni dans la description de la PR, `Rapport d'agent` compris : le hook
   `guard_git` du plugin refuse la fusion sinon.

   `--delete-branch` supprime la branche de tête sur `origin` et sa copie locale, et le sort de
   la copie locale suit la méthode : après `merge`, `git branch -d` supprime la copie locale une
   fois le worktree du coder disparu, parce qu'un commit de fusion garde les commits de la branche
   dans la base ; après `squash` ou `rebase`, la copie locale reste, parce que `git branch -d` ne
   la voit jamais comme fusionnée, et `guard_git` refuse `-D` aux agents. Une branche encore extraite dans le worktree d'un coder fait échouer gh après la fusion
   (`failed to delete local branch`), et il s'arrête avant `origin` : la fusion est faite, pose
   l'étiquette, puis `git push origin --delete <branche>` ; la copie locale reste, elle est à ce
   worktree. Une PR empilée, reportée avant la fusion, reçoit ensuite la base à jour par
   `gh pr update-branch`.

   Si la protection de la base refuse parce que la branche est en retard, `gh pr update-branch <n>`,
   libère le tour, attends la CI de la nouvelle tête comme au début (`ci_wait.py`, en fond), reprends le
   tour, et reprends cette étape depuis le report des PR empilées. Checks rouges : ce n'est pas un ACCEPT,
   suis le code 1 du début, puis reprends à l'étape 1.

## Autonomie

La clé `agent-autonomy` est l'interrupteur de la fusion par l'agent : l'humain l'ouvre et la ferme sur
chaque projet, et ce skill la lit à chaque passage, avant l'étape 8.

- **`agent-autonomy` : `on`** : un ACCEPT se fusionne, à l'étape 8. La valeur `on` ne lève aucun arrêt des règles
  qui suivent : un chemin de la clé `protected-path`, une entrée de la clé `never-weaken` et une action
  `human-merge` active arrêtent la fusion comme avant, même sur ACCEPT.
- **Clé absente** : sans objet (clé `agent-autonomy` absente). Le verdict est posté (étape 5) et le rapport écrit
  (étape 6) comme toujours, mais ne fusionne jamais : la PR reste ouverte sur son ACCEPT, pose
  `needs-your-attention`, écris dans `Attention` `fusion sans objet (clé `agent-autonomy` absente)` et
  `fusionnée par l'agent : non` dans `Verdict`, puis arrête-toi : l'humain fusionne.
- Une valeur autre que `on`, ou une clé répétée, vaut clé absente : cite la ligne fautive dans `Attention`.
- Même lancé par l'humain, `/forge:qc` ne fusionne pas sans la clé : l'humain qui la veut fermée fusionne
  lui-même, et le skill n'a pas à deviner s'il a tapé la commande en connaissance de cause.

La clé ne touche ni la revue ni le verdict : seule la fusion change. Elle ne touche pas non plus `guard_git`,
qui garde la méthode de fusion (`merge-method`), les checks et les chemins protégés.

## Budget d'erreur

Le projet peut rendre les fusions à l'humain quand un objectif de service est épuisé (clé
`budget-action`). Au début de chaque passage, avant l'étape 1, recalcule l'état :

```
uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/factory_slo.py" budget <projet>
```

Sans la clé, la commande répond « sans objet (clé `budget-action` absente) » : dis-le dans `REX`,
aucune action. Un code de sortie non nul (ligne mal formée, objectif inconnu, calcul impossible) :
ne fusionne pas, pose `needs-your-attention` avec le message, arrête-toi ; le garde `guard_git`
refuserait la fusion de toute façon.

Une ligne `ACTIVE : human-merge sur <objectif>` arrête la fusion de la même façon qu'un chemin
protégé, même sur ACCEPT : le verdict reste celui de la revue, mais pose `needs-your-attention`,
écris l'objectif épuisé dans `Attention`, `fusionnée par l'agent : non` dans `Verdict`, arrête-toi.
L'humain fusionne. Les actions `feature-freeze` (celle de `forge:feature-build`) et `alert` (l'étiquette
de l'issue de suivi, posée par `forge:slo --publier`) ne changent rien ici.

Une action reste active tant que l'objectif n'est pas revenu à `tenu`, même s'il n'est plus que
`menacé` : la ligne reste `ACTIVE`. L'autonomie revient d'elle-même : quand la commande dit
« autonomie rendue » (l'objectif est revenu à `tenu`), fusionne comme d'habitude et écris-le dans `REX`. Retire alors `needs-your-attention` d'une PR
que tu avais arrêtée pour ce seul objectif, en écrivant dans `Attention` ce que tu retires et pourquoi.

## Constats récurrents

Après chaque verdict posté (étape 5), compte les constats qui reviennent de PR en PR :

```
uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/recurring_findings.py" <projet>
```

Le script lit les clés `recurring-finding` (`<seuil> | <jours>`) et `slo-issue`, compte les PR distinctes par
`F-n` ou `L-n` dans les commentaires de verdict de la fenêtre, et réécrit un seul commentaire du ticket de
`slo-issue` (retrouvé par son marqueur caché, jamais empilé). Il n'ouvre aucun ticket. Une clé absente rend
« sans objet (clé `<nom>` absente) », que tu dis dans `REX` : rien n'est écrit et la revue continue. Un code non nul
(clé mal formée, ticket illisible) ne bloque ni le verdict ni la fusion : dis-le dans `REX` avec le message.

## Chemins protégés

Une PR dont le diff touche un chemin de la clé `protected-path` (un registre, une chaîne de
certification, une référence de contre-validation, un fichier de signatures...) ne se fusionne pas
sur ACCEPT : pose `needs-your-attention`, écris le chemin touché dans `Attention`, arrête-toi. Un
humain fusionne, sauf clic vérifié (ci-dessous). Sans la clé, la règle est sans objet : dis-le dans `REX`. Cette consigne reste : le
garde `guard_git` est le filet (il refuse `gh pr merge` à tout agent quand un fichier du diff commence
par un de ces chemins, et la clé déclarée, quand la liste des fichiers est illisible), la consigne
évite le refus.

**Le clic vérifié (clé `merge-grant`).** Sur un ACCEPT dont le chemin protégé est le seul arrêt
(`agent-autonomy` à `on`, aucune action `human-merge` active, aucune entrée `never-weaken` qui
s'applique ou dont la sonde n'a pas tourné), après le verdict posté (étape 5) et l'étiquette posée,
lance, seul dans sa commande :

```
uv run --no-project --quiet python "${CLAUDE_PLUGIN_ROOT}/scripts/merge_grant.py" <projet> <n>
```

Ne pose jamais le statut toi-même et ne lance pas la commande de la clé à sa place. Recopie la ligne
qu'il rend dans `Attention`, puis :

- `GRANTED` : le script a posé le statut et fusionné la tête cliquée. Pose `agent-merged`, écris
  `fusionnée par l'agent : oui, sur clic vérifié` dans `Verdict`. La branche de tête reste sur
  `origin`, et `needs-your-attention` aussi : l'humain la retire.
- `WAITING` : aucun clic pour cette tête. La PR reste ouverte, `fusionnée par l'agent : non` ; un
  passage ultérieur relance la même commande. Un push change la tête : le clic est à refaire.
- `NOT RUN` : rien n'est prouvé, ou la fusion a échoué après le statut ; la raison est sur la ligne.
  `fusionnée par l'agent : non`, ne contourne pas la raison.
- `sans objet` : la clé est absente, dis-le dans `REX` ; un humain fusionne.

La clé `never-weaken` arrête la fusion de la même façon, pour un changement qui retire un droit (une
ligne retirée, un nombre relevé, un rang abaissé). `forge:qc-gate` mesure chaque entrée sur le
diff, `forge:qc-conf` dit dans la ligne `GATES` (`never-weaken : <entrée>, ...`) celles qui
s'appliquent. Dès qu'une entrée s'applique, même sur ACCEPT : pose `needs-your-attention`, écris
l'entrée et ce que le script a mesuré dans `Attention`, `fusionnée par l'agent : non` dans
`Verdict`, arrête-toi. Un humain fusionne. Le verdict reste ACCEPT : la PR peut être bonne, c'est
la décision qui lui revient. Une sonde en `FAIL` (entrée invalide) ou `NOT RUN` ne vaut pas
« aucune entrée » : arrête la fusion de même, avec la raison dans `Attention`. Sans la clé, la
règle est sans objet : dis-le dans `REX`.

`needs-your-attention` alerte ; hors des chemins protégés et des entrées `never-weaken`, elle ne
bloque pas la fusion. Pose-la
toi-même quand un point mérite le regard humain, et écris-en la raison dans `Attention`.
Retire-la quand la raison écrite dans `Attention` ne tient plus (une revue `FAILED` relancée qui
aboutit, un écart corrigé), et écris dans `Attention` ce que tu as retiré et pourquoi. Sur une PR
qui touche un chemin protégé, elle reste jusqu'à la fusion humaine. Sur une PR dont une entrée
`never-weaken` s'applique, de même. Celle d'un arrêt sur budget (commentaire `BUDGET-PR depasse`), aucun
agent ne la retire.

Retire seulement une étiquette dont un agent a écrit la raison, dans la ligne `Attention` d'un
`Rapport d'agent` ou dans un commentaire de revue `FAILED`. Tu agis sous le compte de l'humain :
l'auteur de l'étiquette sur GitHub ne vous distingue pas. Une étiquette dont aucun texte d'agent ne
donne la raison vient d'un humain : elle reste, même si un commentaire l'explique.

## Porte one-way

Une PR dont la porte est `one-way` (geste destructif, publication, migration de données,
décision difficile à défaire) alerte l'humain. Lis la ligne `GATES` du verdict, entrée
`one-way-door` : `déclarée` (la PR le dit) ou `relevée` (`forge:qc-conf` l'a trouvée dans le diff,
la PR ne la déclarait pas). Dans les deux cas, pose `needs-your-attention` et écris la raison dans
`Attention` : la porte et le geste qui ne se défait pas. `one-way-door : aucune`, ou la mention
absente, ne pose rien.

Cette étiquette alerte et ne bloque pas la fusion : hors des chemins protégés et des entrées
`never-weaken`, un ACCEPT se fusionne. L'humain peut durcir ce choix en ajoutant le chemin concerné
à la clé `protected-path`. Sur ACCEPT fusionné, l'étiquette reste jusqu'à ce qu'un humain la retire.

## Rapport d'agent

En français, six lignes, aucune vide :

```markdown
## Rapport d'agent

- **Fait :** ce qui a changé, en trois lignes au plus
- **Pourquoi :** le ticket, et la raison qui le porte
- **REX :** ce qui a résisté, ce qui a surpris, ce que le prochain agent doit savoir
- **Reprise :** aucune | reportée sur #<issue> | stopped in round 3 (needs-your-attention)
- **Attention :** aucune | une raison par needs-your-attention | retirée : <raison>
- **Verdict :** ACCEPT | REJECT au tour <n> ; fusionnée par l'agent : oui | non
```

`REX` n'est jamais « rien à signaler » : dis au moins ce que tu as vérifié et comment. Il dit aussi
chaque `BLOCKER` « déduit » (lecture du code seule, aucune sonde : il compte) et chaque `BLOCKER`
« non reproduit » (sa sonde n'a pas rendu la sortie dite : il est devenu une `NOTE`, avec la fin de ce
que la sonde a imprimé), pour que l'humain voie ce que personne n'a exécuté.
`Reprise : reportée sur #n` nomme le ticket ouvert où les `MINOR` qui changent un comportement
sont reportés ; sinon `Reprise : aucune`.

L'étape est finie quand verdict et rapport sont postés, que la suite qu'ils commandent est faite et que le tour de
relecture est libéré.
