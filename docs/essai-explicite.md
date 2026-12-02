---
type: runbook
description: "Préparer explicitement un ticket Codex ou Kimi et lire le relevé de sa tentative."
tags: [essai, agents, protections]
---

# Essai explicite d'un ticket

Le lanceur prépare un ticket désigné par l'humain. Le tick, `dispatch-command` et
`agent-autonomy` ne l'appellent pas. Il partage les verrous du dispatch sans changer le
lancement Claude. Il ne fusionne rien.

## État de cette livraison

La partie A de #471 livre les vérifications préalables, le verrou du lanceur, son cycle de
vie et les relevés. Tout agent réel reste refusé par `PREUVE_ABSENTE` tant que les sondes,
l'enfermement, les gardes, le gel, les contrôles et la publication ne sont pas livrés et
éprouvés. Les adaptateurs de test simulent ces étapes ; ils ne prouvent aucun refus réel.
Le modèle et l'effort restent vides dans ces relevés préparatoires.

Le dossier `plugins/forge/scripts/trial/` a son entrée `CODEOWNERS` et exige une fusion
humaine. La partie B de #471 ajoutera ce dossier à `protected-path` dans
`docs/agents/usine-gardes.md`, après fusion de #440 qui écrit ce même fichier. La partie A
ne change pas cette configuration : la protection du dossier par le garde reste à livrer.

## Préparer une tentative

Depuis une copie de confiance de la révision du lanceur, conservée hors du worktree du
ticket et hors des futures écritures de l'agent :

```sh
uv run --no-project --quiet python plugins/forge/scripts/trial/run.py \
  --repo organisation/depot --ticket 123 --tool codex \
  --base <commit-de-confiance> --worktree <worktree-du-ticket>
```

Les cinq arguments sont obligatoires. Aucun sélecteur d'adaptateur ni commande d'agent
libre n'est accepté. La base doit être le commit courant du worktree dédié, enregistré
dans les métadonnées Git du dépôt principal. Le principal lui-même, un clone indépendant,
une racine introuvable ou ambiguë donnent `RACINE_INVALIDE`, sans repli sur le dossier courant.

La politique est lue à ce commit, jamais dans les fichiers modifiables du worktree.
Les clés présentes `run-limits`, `run-budget`, `agent-clock` et `agent-slots` sont
validées sans défaut pour une clé absente. La pause `<principal>/.claude/PAUSED`, les
accès, l'ouverture du ticket et ses dépendances sont vérifiés avant tout agent.
Le lecteur Codex vérifie `codex login status` et la version installée ; cela ne prouve
ni l'offre du compte ni les protections. L'accès Kimi reste refusé faute de lecteur éprouvé.

An unreadable pause state is refused with `PAUSE`, including when `.claude` lacks directory
search permission. A broken `PAUSED` symlink also blocks preparation and later pause checks.

`run-budget` uses the `bounded_run` parser: the load ceiling may be fractional and the wait
may be zero. For example, `4096 | 1.5 | 2 | 0` is valid. Missing keys still have no default.

Le lanceur réclame atomiquement le verrou du ticket dans l'espace commun au dispatch.
Il refuse un verrou existant, mort compris, vérifie les places et les zones applicables,
puis relit pause et propriété du verrou avant l'exécution. Il garde sa propre identité
dans le verrou jusqu'au nettoyage, sans la transférer à l'agent.

## Lire le résultat

Chaque tentative écrit son relevé dans
`~/.claude/hooks/state/trials/<tentative>/result.json`, hors du worktree de l'agent.
Ce placement seul ne prouve pas l'absence de droits d'écriture de l'agent : l'enfermement
doit encore la garantir. La CLI imprime le relevé lisible et retourne son code :

| État | Code | Condition, dans l'ordre |
| --- | --- | --- |
| `PUBLIE` | 0 | PR en brouillon créée et nettoyage réussi |
| `ECHEC` | 3 | PR créée mais nettoyage échoué |
| `PUBLICATION_PARTIELLE` | 4 | Commit ou push réussi, ou effet inconnu |
| `ECHEC` | 3 | Nettoyage échoué |
| `REFUSE` | 2 | Agent non lancé |
| `ANNULE` | 5 | Agent lancé, puis interruption ou pause |
| `ECHEC` | 3 | Autre fin |

Le relevé porte l'étape, la première erreur nommée, l'outil/version, le ticket, la base,
le modèle/effort, l'identifiant d'arbre, les chemins, les contrôles et les effets connus.
Ni prompt, ni commande complète, ni texte brut d'exception n'y entre. Le code sans relevé
lisible ne prouve jamais un succès. `SIGTERM`, interruption et sortie de l'adaptateur
passent par le nettoyage ; un arrêt forcé peut laisser un relevé sans état terminal.

Le terminal est enregistré avant la libération du verrou. Un relevé impossible à écrire,
un effet inconnu, un descendant vivant ou un nettoyage incomplet conserve le verrou.
Aucune relance ni reprise automatique : l'humain doit prouver la fin des processus et
rapprocher les effets avant la reprise manuelle prévue par le verrou commun.

Adapter cleanup is attempted even if recording the `nettoyage` step fails, including on
`ENOSPC`. A successful cleanup cannot turn that write failure into success or release the
lock. If the terminal record also cannot be written, the launcher raises the write error.

## Preuves et limites

Tests sur dépôts Git jetables et adaptateurs simulés sous Linux : racine, pause,
configuration figée, accès absent, verrou, états/codes, interruption, première erreur,
effets partiels et échec du relevé. Aucun essai réel Codex, Kimi ou Claude avant/après
n'est encore prouvé. Windows : non exécuté. La suite et les validations de manifestes
ne remplacent pas ces essais.
