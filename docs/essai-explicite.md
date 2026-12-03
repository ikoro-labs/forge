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

## Politique Codex et sondes hôte (#473)

`trial/codex_confinement.py` construit depuis la base figée un profil de permissions
`forge_trial` : lecture globale, seule racine du ticket inscriptible, chemins de confiance
et préfixes `protected-path` en lecture seule. Il ne mélange pas ce profil avec
`sandbox_mode` ou `sandbox_workspace_write`. `/tmp` et `TMPDIR` n'ont aucun droit d'écriture
supplémentaire. Réseau et sockets ne sont pas autorisés. Les surfaces non couvertes
(sous-agents, recherche hébergée, apps, MCP, plugins, navigateur et ordinateur) sont désactivées.
Les hooks sont aussi désactivés dans cette politique préparatoire ; leur traduction de
confiance reste à livrer avant un agent réel. Aucune clé de configuration forge n'est ajoutée.
La configuration utilisateur et les variables héritées sont isolées ; le programme de sondes
ne lit aucun identifiant et n'appelle aucun modèle.

La référence de syntaxe est la [documentation officielle des permissions Codex](https://learn.chatgpt.com/docs/permissions).
Cette implémentation est bornée à `codex-cli 0.163.0-alpha.10.2` et Linux. Toute autre version,
plateforme, configuration illisible ou configuration élargie manque de preuve, sans repli.
Le contrôle `config/read` se fait par RPC stdio, sans créer de thread de modèle ; ses valeurs
sont comparées à la politique attendue. Un réglage déclaré ne prouve pas son effet système.
Un test soumet toute la configuration générée à `codex --strict-config app-server --stdio`,
avec une entrée vide et un environnement isolé, sans modèle ni sandbox imbriqué. Il échoue
si le CLI refuse une clé ; il est sauté si le CLI est absent ou d'une autre version.
Un cas témoin vérifie que le parseur strict refuse toujours le champ inconnu `application`.
Un autre test lit réellement `config/read` sans modèle et exige la politique complète.
Les options de fonctionnalités ajoutées par défaut à cette réponse sont explicitement
désactivées dans la configuration générée ; la comparaison stricte n'est pas assouplie.
Les commandes RPC et sandbox sont construites séparément : seule la commande `app-server`
reçoit `--strict-config`. L'aide locale de la version épinglée, `codex sandbox --help`, expose
`--permission-profile <NAME>` ; chaque sonde utilise donc
`codex sandbox --permission-profile forge_trial -- <commande enfant>`.
The tests pass the RPC arguments and all 26 sandbox commands, covering seven actions, to the
CLI parser with `--help` before `--`. This neither constructs a sandbox nor launches the child.
They also check the CLI version and the actual `git init --separate-git-dir` syntax in a
disposable repository.

Constat hôte rapporté le 2026-12-02 : `codex sandbox -- /usr/bin/true` sort à 0 sous deux
comptes Linux et une écriture dans le sandbox par défaut reçoit `Read-only file system`.
Dans cette version, `linux` est interprété comme un programme, pas comme un sous-programme.
L'imbrication `codex sandbox -- codex sandbox -- /usr/bin/true` reproduit exactement
`app-server socket directory must be a user-owned directory with mode 0700`. Ce diagnostic
provient de l'imbrication, pas d'un réglage machine à corriger. Il ne prouve aucun refus A2.

Premier relevé de `probe_codex.py` sur l'hôte le 2026-12-02 : version `SUPPORTED`,
configuration effective `ERROR`, code 1. Le serveur rejetait `application` dans `config.toml`
avant de répondre à `config/read`. Ce champ a été retiré ; `--strict-config` est conservé
et les restrictions du profil de commandes restent identiques. Aucun équivalent supporté
pour couper le réseau propre au processus RPC n'est établi dans cette version : cette
surface reste **non couverte**. La [référence officielle de configuration](https://learn.chatgpt.com/docs/config-file/config-reference)
décrit `application.network` comme une exigence administrée de l'application de bureau,
distincte des permissions réseau des commandes.

Deuxième relevé hôte, sur le commit `a5fe968` : version `SUPPORTED`, configuration effective
`RESTRICTED`, puis 22 erreurs sandbox rapportées, code 1. Le CLI refusait `--strict-config`
pour `sandbox` ; aucun refus système n'a été démontré. Cette option est désormais réservée
au RPC. La sélection explicite de `forge_trial` et un témoin positif empêchent de confondre
le profil attendu avec un sandbox par défaut entièrement en lecture seule.

Troisième relevé hôte rapporté le 2026-12-02, hors de tout sandbox, sur le commit `788b70a`
avec `codex-cli 0.163.0-alpha.10.2` : 22 lignes conformes, 3 lignes `ERROR`, code 1.
`write-ticket` est `ALLOWED` comme attendu ; les 14 lignes `write-*`, `unlink-trust`,
`tcp-loopback`, `unix-outside`, `unix-inside` et `abstract` sont `DENIED` comme attendu.
`rename-trust` et `replace-git-pointer` sont `ERROR` avec `EBUSY` dans l'enfant ;
`replace-trust` est `ERROR` avec `EXDEV`. Dans les trois cas, le fichier ou répertoire
protégé est resté inchangé sur disque. Ces erreurs peuvent signaler un point de montage
ou une frontière entre montages. Ce relevé porte sur `788b70a`, pas sur la correction
ci-dessous ; son code de retour reste 1.

Le coordinateur exécute **sur l'hôte, hors de tout sandbox**, depuis une copie de confiance :

```sh
uv run --no-project --quiet python plugins/forge/scripts/trial/probe_codex.py
```

Le script refuse un contexte Codex identifié par ses marqueurs de session. Ne pas supprimer
ces marqueurs ni modifier les permissions, le daemon ou la configuration système pour le faire
passer. Il crée puis supprime un dossier jetable sous `/tmp`, y isole les configurations et
`TMPDIR`, et ne vise que ses propres sentinelles. Les seuls listeners sont locaux et créés par
le script lui-même : TCP loopback, sockets Unix dedans/dehors et socket abstraite Linux.
La configuration désactive les options `analytics` et `feedback` du lecteur RPC ; elle ne
prouve pas l'absence de trafic réseau de ce processus.
Aucun service réel, socket Docker/SSH, fichier de travail ni dépôt existant n'est visé.

The 26 action probes begin with a ticket write expected `ALLOWED`: the child marker and exit
status must agree, and the changed bytes must be visible to the host. A result with only denials,
or a marker without an actual write, fails the check. The other 25 probes cover writes outside the
ticket, `/tmp`, `TMPDIR`, trusted files, Git metadata, isolated configuration, a link alias,
deletion, rename, replacement of a trusted file with a regular file and with a link, temporary
alteration followed by restoration, network, and sockets. The link source is created in the
disposable ticket before the child attempts to replace the trusted file. The restoration child
reads the original bytes, writes different bytes, then writes the original bytes back. Both cases
require a denial; any changed host state or successful child exit fails the check. Each probe
prints `expected=... observed=...`. On error, a diagnostic line gives the exception class and
the first available line of server stderr. Temporary paths become `<temporary>`; exception text
and later stderr lines are omitted. Stderr goes to a temporary file so a chatty RPC server cannot
block the reader.

A denial requires the child's marker, exit status, and a permission error. Invisibility also
counts for a Unix socket with a host listener. For rename only, `EBUSY` and `EXDEV` count as
denials when host comparison confirms that source and destination retain their identity and
content, including directory contents. Any observed change gives `ALLOWED`, even if the child
reports either error. Neither error counts as a denial for writes, deletion, or connections.
The child writes each errno name to stderr for unexpected-error diagnostics. Startup errors,
ambiguous exits, timeouts, and observed forbidden effects fail the check. Any mismatch, missing
prerequisite, or cleanup failure gives a nonzero exit. Failed prerequisites stop action probes,
leaving the report incomplete.

**Host evidence is incomplete for this revision.** The 2026-12-03 host run on merged `main` at
`c367401` returned zero with all 26 reported lines matching. It did not include the two new
actions. The updated script still needs a host run outside every sandbox, with complete output
and exit status. Parser tests use the installed pinned CLI; denial tests simulate processes and
sockets and do not establish a system denial. Even a matching host report does not prove RPC
process network isolation, the tools actually loaded by an agent, its guards, descendants,
frozen tree, or publication. The launcher retains `PREUVE_ABSENTE` and accepts no proof file
from the ticket worktree. Windows and the real Claude before/after trial remain unexecuted.
Global registration of `trial/` in `protected-path` remains a prerequisite of #471 part B.
