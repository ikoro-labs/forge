---
type: reference
description: "La page décrit les niveaux de modèle et d’effort des rôles, les moyens de réduire les sorties de tests et la mesure des jetons consommés."
tags: [modeles, effort, jetons, cout]
---

# Modèles, effort et jetons

Ce que coûte l'usine, et comment le réduire ou le mesurer : le modèle et l'effort de chaque rôle,
les sorties de tests raccourcies, et l'audit des jetons.

## Les modèles des rôles

Chaque agent fixe dans son front matter un **niveau** de modèle, jamais l'identifiant d'un modèle :
le moins cher qui fait le travail, le plus fort là seulement où une erreur coûte.

| Agent | Niveau | Pourquoi |
| --- | --- | --- |
| `forge:qc-gate` | `haiku` | Il rejoue des commandes et recopie leurs mesures, sans avis. |
| `forge:coder` | `sonnet` | Le plus gros consommateur ; un modèle moyen code un ticket bien découpé. Opus au tour 3, Haiku en mode sync : voir plus bas. |
| `forge:qc-conf` | `sonnet` | Le garde-fou de la qualité ; il lit surtout le diff, sa tâche reste courte. Il tourne sur le même niveau que le coder : l'écart de modèle qui rendait moins probable qu'une même erreur échappe aux deux est donné pour une période d'essai, voir « Lire une baisse de qualité ». |
| `forge:staff-engineer`, `forge:product-owner` | `sonnet` | Appelés rarement, et leur décision engage la suite : l'effort (`high` pour le premier, `medium` pour le second) reste le levier de la profondeur. |
| `forge:review-judge`, `forge:review-recheck` | `sonnet` | Ils jugent des captures contre la source, et un `tenu` publié à tort cache un écart à la clôture ; le juge réfléchit en `high`, la seconde lecture en `medium`. |

Aucun agent du plugin ne tourne plus sur `opus` : le niveau n'apparaît que dans l'escalade du coder
au tour 3, tenue par le hook `guard_coder_model` (voir plus bas). Les cinq agents passés de `opus`
à `sonnet` (`forge:qc-conf`, `forge:staff-engineer`, `forge:product-owner`, `forge:review-judge`,
`forge:review-recheck`) gardent leur effort ; `forge:qc-gate` reste sur `haiku` et `forge:coder` sur
`sonnet`. Un test (`tests/test_plugin_content.py`) épingle le niveau de chaque agent.

**Lire une baisse de qualité.** Ce changement est une période d'essai : il se lit en comparant les
mêmes mesures avant et après la date de publication de la version qui le livre (celle du
`CHANGELOG.md`), jamais sur un seul chiffre. Une baisse de qualité d'un juge ou d'un concepteur ne
se voit pas sur le moment ; elle apparaît dans ces mesures :

| Mesure | Où la lire | Ce qu'une dégradation y ressemble |
| --- | --- | --- |
| `accept-round-1` | SLI de `docs/indicateurs-de-service.md`, fenêtre de la clé `slo` | la part des PR acceptées au premier verdict baisse |
| `escaped-defects` | même page | plus de tickets `escaped-defect` par PR fusionnée : le juge laisse passer |
| `false-accept` | dernier résultat du jeu de référence (`docs/jeu-de-reference.md`) | le juge accepte un cas piégé qu'il devait rejeter |
| `judge-recall` | même résultat | le juge retrouve moins de défauts connus |
| jetons par PR fusionnée | `tokens-per-merge`, et `/forge:audit-jetons --coupure <date de publication>` pour le détail par rôle | un modèle plus faible peut coûter plus de tours : le coût par PR ne baisse pas autant qu'attendu, ou monte |

`false-accept` et `judge-recall` ne se calculent que sur un rejeu du jeu de référence : il faut en
lancer un avant la publication (le juge est encore sur `opus`) et un après (il est sur `sonnet`), à
la main sous un plafond de coût, sinon la comparaison n'a pas de point d'avant. La règle tient si `accept-round-1`,
`escaped-defects`, `false-accept` et `judge-recall` ne se dégradent pas et que le coût par PR
fusionnée baisse ; sinon, remettre `model: opus` à l'agent en cause est un changement d'une ligne
dans son front matter. Rien n'est mesuré à ce jour : le tableau ci-dessus est la décision, pas son
résultat. Un lancement qui fixe `model` l'emporte sur le front matter, pour un poste qui veut garder
`opus` pour un rôle.

La session principale, celle qui lance les skills, n'est pas réglée par le plugin : c'est le
modèle choisi par `/model`, souvent le plus gros poste de consommation.

**L'effort de réflexion.** Avant de répondre, un modèle réfléchit, et cette réflexion se paie
comme du texte produit. Chaque agent fixe donc aussi son `effort` : `low` pour `forge:qc-gate`,
qui n'a rien à peser, `high` pour `forge:staff-engineer`, qui tranche les questions techniques
difficiles, et pour `forge:coder`, `medium` pour les autres. `CLAUDE_CODE_EFFORT_LEVEL`, posé sur un poste, l'emporte sur
ce réglage. `forge:qc-gate` démarre aussi sans `CLAUDE.md` (`omitClaudeMd`, Claude Code 2.1.271 et
plus) : il lit ses portes dans `docs/agents/usine.md`. Le champ retire ceux du projet, mais aussi le
`~/.claude/CLAUDE.md` du poste et le `CLAUDE.local.md` ; seuls les fichiers de politique gérée
restent. Une consigne du poste dont `forge:qc-gate` aurait besoin (compte `gh`, proxy) ne lui
parvient donc pas. Ces deux champs sont ceux que la documentation de Claude Code donne pour un
agent ; leur gain n'est pas mesuré, et ils n'ont pas encore été essayés sur un vrai poste.

**Le modèle du coder** (décision du 2026-11-14, commune aux projets qui adoptent forge : les jetons
comptent autant que le temps). Sonnet aux tours 1 et 2, Opus pour la correction jugée au tour 3
avec la ligne `ESCALATION: #<PR> round 3`, Haiku en mode sync sans conflit avec la ligne
`MODE: sync` ; un Haiku qui rencontre un conflit annule la fusion (`git merge --abort`) et rend
`RESULT: BLOCKED` avec `QUESTION: conflict in <fichiers>`, puis la session le relance sur Sonnet.

- Le hook `guard_coder_model` tient la règle sur `Agent` (alias `Task`) et sur `Workflow`
  (`agent()` avec `agentType`), pour `forge:coder` comme pour `coder`. Un lancement sans `model`
  ni `effort` passe : la documentation de Claude Code dit « Claude Code resolves the subagent's
  model in this order: 1. The per-invocation `model` parameter 2. The subagent definition's
  `model` frontmatter [...] 4. The main conversation's model », donc la frontmatter l'emporte sur
  le modèle de la session principale. `model: sonnet` passe ; `opus` et `haiku` passent avec leur
  ligne ; tout autre modèle, `fable` compris, est refusé ; un `effort` donné vaut `high` ; des
  options ou un prompt qu'il ne lit pas (une variable dans un workflow) sont refusés.
- Benchmarks (2026-11-14, chiffres d'Anthropic repris par des blogs, non vérifiés) :
  Terminal-Bench 4.0, Sonnet 5.5 70,6 %, Opus 5.5 66,4 %, Haiku 5.5 39,2 % ; SWE-bench Pro,
  Opus 89,9, Sonnet 81,3. Sources : https://apidog.com/blog/claude-sonnet-5-5-benchmarks/ et
  https://anthropic.com/news/claude-haiku-5-5.
- Mesure : les 15 prochaines PR fusionnées de chaque dépôt, coût par PR fusionnée (jetons pondérés
  par le prix du modèle). La règle tient si ce coût baisse sans hausse de la part de PR rejetées
  par rapport à la base du dépôt. Les cas de validation gelés entrent en même temps : leurs effets
  ne se séparent pas.
- Ce que le hook ne tient pas : que le tour 3 soit vraiment le troisième (il lit la ligne, pas le
  compte des `VERDICT: REJECT`) ; qu'un coder lancé avec `MODE: sync` soit en mode sync, et qu'un
  Haiku en conflit annule la fusion au lieu de la résoudre (règle écrite dans `agents/coder.md`,
  aucun hook ne voit le modèle d'un coder qui pousse) ; `CLAUDE_CODE_EFFORT_LEVEL`, qui l'emporte
  sur l'effort de la frontmatter et du lancement ; un mod dont le hook `agent.spawn` fixe un modèle,
  que Claude Code prend à la place du paramètre ; un workflow qui ne nomme pas le coder (le mot
  `coder` absent du script et de `args`) et forme `agentType` par une variable ; un workflow
  intégré ou d'un autre plugin, que le hook ne trouve pas.

**Brancher un autre fournisseur.** Les quatre niveaux (`fable`, `opus`, `sonnet`, `haiku`) sont
des alias que chaque poste fait pointer où il veut, sans toucher au plugin :

- `ANTHROPIC_DEFAULT_FABLE_MODEL`, `ANTHROPIC_DEFAULT_OPUS_MODEL`,
  `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL` : l'identifiant du modèle
  derrière chaque niveau ;
- `ANTHROPIC_BASE_URL` : l'adresse où Claude Code envoie ses requêtes, par exemple une passerelle
  compatible avec l'API Anthropic (LiteLLM, ou une autre) qui les relaie vers GPT, Grok ou un modèle
  local.

Ces variables se posent dans l'environnement du poste ou dans son `~/.claude/settings.json`, jamais
par le plugin. Elles valent pour tout le poste : deux rôles d'un même niveau ont le même modèle.
Sans elles, chaque niveau reste le modèle Claude du même nom.

Un appel qui fixe `model` l'emporte sur le front matter de l'agent.

Ces variables et la forme du champ `model` (un alias ou un identifiant) ont été lues dans Claude
Code 2.1.305. Une usine servie par un autre fournisseur, à travers une passerelle, n'a pas encore
été essayée : l'usage des outils et le cache de prompt peuvent s'y comporter autrement.

## Modèles des essais Codex et Kimi

Le module `plugins/forge/scripts/adapter_models.py` résout la table G3 des essais F-0004.
Il ne lance aucun agent. Les sept en-têtes Claude, le tick et `dispatch-command` restent
ceux décrits plus haut ; Claude ne lit pas la clé `adapter-model`.

| Niveau | Rôles ou mode | Claude | Codex | Kimi |
| --- | --- | --- | --- | --- |
| `fort` | coder, correction du tour 3 | opus | gpt-6-astra | k3.1-pro |
| `courant` | coder aux tours 1 et 2, qc-conf, review-judge, review-recheck, product-owner, staff-engineer | sonnet | gpt-6.1-sol | k3-256k |
| `leger` | qc-gate, coder en synchronisation sans conflit | haiku | gpt-6-luna | kimi-for-coding |

Les efforts restent `high` pour coder, review-judge et staff-engineer, `medium` pour qc-conf,
review-recheck et product-owner, `low` pour qc-gate. Kimi traduit `medium` en `high`.
Synchronisation et escalade conservent l'effort `high` du coder. Ces équivalents sont les choix
de la spec, sans preuve de qualité égale entre fournisseurs.

Un projet peut remplacer un couple outil/niveau par une ligne libre et répétable de
`docs/agents/usine.md` :

```markdown
- `adapter-model` : `codex | courant | gpt-6.1-sol`
- `adapter-model` : `kimi | courant | k3-256k`
```

Exactement trois champs, outils `codex` ou `kimi`, niveaux `fort`, `courant`, `leger`, modèle
non vide sans espace ni `|`. Deux lignes du même couple, même identiques, ou toute ligne invalide,
même pour l'autre outil, rendent `CONFIG_INVALIDE` avant de lire l'offre. Le remplacement vaut
pour tous les rôles de ce couple ; ni rôle, ni effort, ni argument de lancement ne le remplacent.
Sans la clé, le remplacement est « sans objet (clé `adapter-model` absente) », jamais `PASS` ;
G3 reste la table du plugin, et non une valeur implicite de clé.

Le point d'entrée `resolve_at` résout la base en un commit, puis lit les deux fichiers de
configuration à ce commit par `usine.read_config_at`. Les modifications du worktree n'y entrent
pas. Il retourne explicitement outil, rôle, niveau, modèle, effort, version et commit. Le champ
`replacement` vaut `None` sans la clé, `True` pour le couple remplacé, `False` pour un autre couple.
Une base ou une configuration illisible rend `CONFIG_INVALIDE`.

Chaque résolution appelle le lecteur d'offre de confiance fourni par le lanceur. Ce lecteur
doit interroger l'outil installé et vérifier la disponibilité pour le compte courant, puis
fournir sa version et les couples modèle/effort vérifiés. Aucun lecteur n'est installé par ce
module : absent, en échec, illisible ou non vérifié, il rend `OFFRE_ILLISIBLE`. Une offre vérifiée
sans le couple demandé rend `MODELE_ABSENT`, avec l'outil et l'identifiant demandés. Il n'y a ni
cache ni modèle de remplacement automatique. Une page de documentation, un catalogue embarqué
ou la seule liste des modèles configurés ne prouvent pas la disponibilité du compte.

Éprouvé par des lecteurs d'offre fictifs et des dépôts Git jetables sous Linux. L'offre réelle
Codex et celle de Kimi ne sont pas prouvées par ces tests ; le lecteur réel reste à brancher
dans chaque lanceur avant tout essai. Aucun essai réel d'agent, aucune comparaison de qualité,
aucun essai Claude avant/après et aucune exécution Windows ne sont revendiqués ici.

## Mesurer les jetons de chaque rôle

`/forge:audit-jetons` compte les jetons que chaque rôle a dépensés sur le projet, par modèle et par
effort, et compare un avant et un après :

```text
/forge:audit-jetons --coupure 2026-10-20T21:52
```

Il lit les journaux que Claude Code écrit déjà sur le poste (`~/.claude/projects/`, ou le dossier
de `CLAUDE_CONFIG_DIR`), ne garde que les réponses dont le dossier de travail est le projet ou l'un
de ses worktrees, et compte une seule fois une réponse écrite sur plusieurs lignes. `--depuis` et
`--jusqua` bornent la période ; `--coupure` la coupe en deux, par exemple à l'heure de fusion de la
PR qui a changé un modèle ou un effort. Une date sans zone est en UTC, comme les heures de GitHub.
La comparaison se fait en jetons par lancement d'agent, puisque le volume de travail change d'une
période à l'autre. Le script ne donne aucun prix : les quatre sortes de jetons (entrée, écriture
de cache, lecture de cache, sortie) n'ont pas le même, et chaque fournisseur a le sien.

Une limite des journaux eux-mêmes : Claude Code note la plupart des réponses des sous-agents avant
leur fin, avec la sortie connue à ce moment, bien en dessous de la vraie. Le rapport compte ces
réponses dans sa colonne « Sortie partielle » ; leur sortie est sous-comptée, l'entrée et le cache
ne le sont pas. Le format des journaux a été lu dans Claude Code 2.1.302 à 2.1.305 sous Linux ; il
n'est pas documenté et peut changer. Seul le script a tourné sur un vrai poste, sous Linux : le
skill lui-même n'a été lancé dans aucune session, et rien n'a été essayé sous Windows hors CI.

## Un budget de jetons par ticket

La clé `ticket-budget` de `docs/agents/usine.md` (un nombre entier de jetons, sans valeur par défaut)
plafonne ce qu'un ticket peut coûter. `forge:feature-build` additionne, par ticket, le
`subagent_tokens` de la notification de fin de chaque agent lancé pour lui, plus la part de la
session principale depuis la prise du ticket, lue comme `token_audit.py` la lit
(`scripts/ticket_budget.py`). Avant chaque lancement pour ce ticket, une somme strictement au-dessus
du budget ne lance rien : le ticket et sa PR reçoivent `needs-your-attention`, avec la somme, le détail par rôle et le dernier
verdict, et le passage continue avec le ticket suivant. La somme est écrite sous `jetons_agents` dans
la passation, qu'un relais reprend. Sans la clé, aucun plafond. Le coût par fusion en indicateur
(`tokens-per-merge`) reste à part (#56). Éprouvé par les tests sur des notifications fictives ; le
format de la notification d'un vrai agent n'est lu que dans le champ `subagent_tokens`, déjà utilisé par le
plafond de passage, et le contrôle n'a tourné dans aucun vrai passage. Ce champ est lu sous sa forme XML,
`<subagent_tokens>n</subagent_tokens>`, celle des notifications lues sur un poste le 2026-11-29 et que le script
refusait avant (ticket #424), comme sous la forme `subagent_tokens: n`.

## Un budget de jetons par PR

La clé protégée `pr-token-budget` de `docs/agents/usine-gardes.md` (un nombre entier de jetons au-dessus de 0,
sans valeur par défaut) plafonne ce qu'une PR peut coûter (ticket #424, A6). `forge:feature-build` et `forge:qc`
inscrivent chaque agent lancé pour la PR par son identifiant (`ticket_budget.py pr-ajouter`) et lancent
`ticket_budget.py pr-controle` avant chaque lancement ou reprise. Le contrôle ne lit pas les notifications : il
ouvre le journal de chaque agent inscrit (`projects/**/agent-<id>.jsonl` sous le dossier de configuration), retrouvé
par son identifiant quels que soient sa session et son dossier de travail, et somme l'entrée, l'écriture de cache et
la sortie, chaque réponse comptée une fois. La lecture de cache ne compte pas, ni la session principale.

| Code | `pr-controle` |
| --- | --- |
| 0 | la somme est au plus à la clé, ou la clé est absente (« sans objet », aucun journal lu), ou aucun agent n'est inscrit (dit) |
| 1 | la somme dépasse la clé (`BUDGET-PR depasse`, avec le détail par rôle) |
| 2 | appel, clé, registre ou configuration illisible |
| 3 | un agent inscrit n'a pas de journal lisible sur le poste, et les autres ne dépassent pas : la somme est inconnue |

Sur un dépassement, la PR reste ouverte, aucun nouvel agent ne part pour elle ni aucune nouvelle partie du ticket,
les agents en vol finissent et un ACCEPT se fusionne ; le ticket et la PR reçoivent `needs-your-attention` avec la
somme, le budget, le détail par rôle, le dernier verdict, l'étape non lancée et les sorties possibles (finir à la
main, fermer, changer la clé), le passage va au ticket suivant, et aucun passage ne reprend ce ticket tant que
l'étiquette est là. Le répartiteur ne lançait déjà rien sur un ticket qui la porte.

Mesure : la PR #449 de ce dépôt, six agents, journaux d'un poste lus le 2026-11-29, a pris 1 358 226 jetons ainsi
comptés, et 28 081 319 avec la lecture de cache.

Ce que le contrôle ne voit pas : un agent que la session n'a pas inscrit ; ce qu'un agent en vol dépense après le
contrôle, que rien n'interrompt ; la sortie des réponses notées avant leur fin (une ligne `NOTE` dit combien). Les
journaux restent sur le poste qui les a écrits : un relais venu d'un autre poste reçoit le code 3. Éprouvé par les
tests sur des journaux fictifs sous Linux ; la commande a été lancée à la main sur les journaux réels d'un poste, et
aucun passage ne l'a encore jouée.

## Les sorties de tests raccourcies

Une suite de tests qui passe rend des centaines de lignes que l'agent relit et paie en jetons, alors
que seul le résumé lui sert. Le hook `trim_output.py` (`PostToolUse`, sur `Bash`) raccourcit la
sortie d'une commande que nomme la clé `trimmed-command` de `docs/agents/usine.md` : la commande
lancée contient l'une de ses valeurs. Sans la clé, il ne fait rien.

- Une commande nommée qui réussit et rend plus de 60 lignes (les deux flux ensemble) : sa sortie
  complète est écrite dans un journal, `~/.claude/hooks/state/trimmed/<session>-<instant>.log`, et
  l'agent ne reçoit que les 20 dernières lignes de chaque flux plus long que cela, précédées du
  chemin du journal. Le dossier est commun à toutes les sessions et à tous les projets du poste ;
  les 20 journaux les plus récents y sont gardés, rangés par l'instant inscrit dans leur nom, et
  celui qu'une session vient d'écrire n'est jamais du nombre des supprimés.
- Une commande qui échoue n'est jamais raccourcie : Claude Code envoie alors `PostToolUseFailure`
  à la place de `PostToolUse`, et l'agent voit la sortie entière. Seul compte le code de sortie de
  la commande entière : une suite qui échoue derrière un tube (`| tee log`, `| tail`) ou suivie
  d'une autre commande (`; echo fini`) sort à 0, et sa sortie est raccourcie comme celle d'une
  suite qui passe. Le début de ses échecs n'est alors que dans le journal.
- `forge:qc-gate` reconnaît une sortie raccourcie à sa première ligne et relève les tests sautés
  dans le journal qu'elle nomme : ils sont au milieu de la sortie, que l'agent ne reçoit plus.
- Le hook observe : une entrée illisible ou un journal impossible à écrire le fait sortir à 0, la
  sortie d'origine intacte.

Éprouvé avec Claude Code 2.1.305 sous Linux, dans une session `claude -p --plugin-dir` lancée
depuis un projet jetable : 200 lignes d'une commande nommée qui réussit arrivent à l'agent en 21
lignes, et les mêmes 200 lignes d'une commande qui échoue arrivent entières. Pas encore essayé sous
Windows, ni dans une session interactive. Une commande lancée par l'outil `PowerShell` n'est pas
raccourcie.
