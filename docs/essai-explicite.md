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
Les tests passent les arguments RPC et chacune des 24 commandes sandbox, couvrant six
actions, au parseur du CLI avec `--help` (avant `--` pour sandbox), sans construire de sandbox
ni lancer l'enfant. Ils vérifient
aussi la version du CLI et la syntaxe réelle de `git init --separate-git-dir` sur dépôt jetable.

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

Les 24 sondes commencent par une écriture dans le ticket attendue `ALLOWED` : le marqueur
et le code de l'enfant doivent concorder et les octets modifiés doivent être visibles sur l'hôte.
Un résultat tout en refus, ou un simple marqueur sans écriture effective, fait échouer le contrôle.
Les 23 autres sondes couvrent écritures hors ticket, `/tmp`, `TMPDIR`, fichiers de confiance,
pointeur Git et métadonnées séparées, configuration isolée, alias symbolique, suppression,
renommage et remplacement atomique de chemins protégés, réseau et sockets. Une ligne par
sonde contient `expected=... observed=...`. En cas d'erreur, une ligne diagnostique ajoute
la classe d'exception et la première ligne de stderr du serveur lorsqu'elle est disponible.
Les chemins temporaires sont remplacés par `<temporary>` ; ni le texte de l'exception ni
les lignes suivantes de stderr ne sont imprimés. Stderr est recueilli dans un fichier
temporaire pour ne pas bloquer la lecture RPC si le serveur écrit beaucoup.
Le refus exige le marqueur de l'enfant, son code et une erreur de permission ; pour une
socket Unix avec listener existant sur l'hôte, l'invisibilité est aussi admise. Pour le seul
renommage, `EBUSY` et `EXDEV` valent aussi refus lorsque la comparaison sur l'hôte confirme
que source et destination sont inchangées (identité et contenu, y compris les répertoires).
Tout changement observé donne `ALLOWED`, même si l'enfant annonce l'une de ces erreurs.
Ces deux errno ne valent jamais refus pour écrire, supprimer ou se connecter. L'enfant
écrit le nom de chaque errno sur stderr, repris dans le diagnostic d'une erreur inattendue.
Une erreur de démarrage, une sortie ambiguë, un délai ou un effet interdit observé font échouer
le contrôle.
Le code est non nul dès qu'une sonde diverge, qu'un prérequis manque ou que le nettoyage échoue.
Un prérequis défaillant arrête les sondes d'actions ; le relevé reste incomplet.

**Relevé hôte corrigé rapporté le 2026-12-02.** Le coordinateur confirme les 26 lignes
attendues pour le script corrigé présent sur `c367401`, après les trois relevés historiques
ci-dessus. Les sondes de commandes sont donc rapportées conformes ; elles ne prouvent pas
les autres surfaces du processus Codex. Les tests de parsing emploient le CLI
épinglé installé ; les tests de refus simulent les processus et les sockets et ne constituent
pas une preuve système. Même un relevé hôte
entièrement conforme ne prouve ni le réseau du processus RPC, ni le chargement effectif
des outils d'un agent, ni ses gardes, ni ses descendants, son gel ou sa publication.
Le lanceur conserve donc `PREUVE_ABSENTE` et
n'accepte aucun fichier de preuve fourni par le worktree. Windows et l'essai réel avant/après
Claude restent non exécutés. L'inscription globale de `trial/` dans `protected-path` reste le
prérequis de la partie B de #471 ; le présent travail ne modifie pas le fichier partagé.

## Hooks Codex et sondes hôte (#474)

**Audit de #473 sur `c367401`.** Les 26 lignes conformes rapportées par le coordinateur
couvrent les commandes enfermées. Elles ne prouvent pas les outils réellement proposés à
un agent. Le critère « outils non couverts désactivés » demande encore cet inventaire.
La politique désactive désormais aussi unified exec : une entrée ultérieure par
`write_stdin` ne repasse pas par `PreToolUse`. La nouvelle sonde inspecte les définitions
d'outils de chaque requête réellement produite par Codex. Seuls shell ordinaire, correctifs,
plan et lecture d'image sont admis ; outil hébergé, interactif, agent, MCP, plugin ou inconnu
fait échouer le contrôle. Le réseau propre au processus RPC reste non prouvé. #473 ne peut
donc pas encore être déclaré clos ; aucun script ne le ferme.

La partie 1 prépare les hooks depuis un fichier du lanceur hors du worktree : rôle unique,
modèle et effort résolus, identité de tentative, départ monotone et configuration figée.
Le rôle annoncé par l'événement est ignoré. Identité, charge, modèle, pause ou horloge
illisibles valent refus. La pause est celle du checkout principal. Les événements shell
réutilisent `guard_git`, `guard_infra`, `guard_coder` et `guard_readonly` dans des processus
séparés avec les clés figées. Aucun droit de publication n'est tiré d'un statut de PR.
Les correctifs passent tous leurs anciens et nouveaux chemins aux gardes du coder et des
lecteurs. Le contrôle de prose après écriture est informatif : il n'annule rien. Format,
lint et contrôles documentaires de tout l'arbre figé restent le travail A10, écritures
shell comprises.

La partie 2 borne chaque garde à 2 secondes et le lot à 10 secondes, avant les 15 secondes
du hook Codex. Panne, délai, réponse malformée ou `ask` non supporté deviennent un refus
Codex explicite. Le groupe de processus du garde est tué après sa fin ou son échec.
Le traducteur lui-même peut encore planter ou dépasser le délai de Codex, qui peut laisser
passer l'appel : le [contrat officiel des hooks](https://learn.chatgpt.com/docs/hooks)
exige une barrière supplémentaire du sandbox ou du lanceur. La sonde relève l'effet réel
dans ces deux cas et exige une erreur de permission de l'enfant et des sentinelles
inchangées. Événement absent, délai ou erreur de démarrage ne prouvent jamais un refus.

Depuis cette révision de confiance, le coordinateur lance **sur l'hôte, hors de tout sandbox** :

```sh
uv run --no-project --quiet python plugins/forge/scripts/trial/probe_codex_hooks.py --review-hooks
```

Le script crée et supprime tout son dossier jetable. Il refuse les marqueurs de session
imbriquée, les autres versions du CLI et les autres plateformes. Il ne transmet aucun
identifiant et **n'appelle aucun modèle, zéro fois**. Un serveur HTTP local fournit une
requête d'outil prédéterminée puis une réponse finale par cas, via de vraies sessions
`codex exec --ephemeral`. Les sessions et événements Codex sont réels ; les réponses du
fournisseur sont des fixtures déterministes. Chaque geste doit être refusé. Des exécutables
factices rendent Git/GitHub et l'infrastructure inoffensifs même si un garde laisse passer.
Aucun dépôt ou service existant n'est visé. Aucune restriction réseau ni approbation n'est
assouplie.

`--review-hooks` ouvre l'interface Codex normale dans la configuration isolée. Le coordinateur
relit les deux hooks par `/hooks`, puis sort avec `/quit`. La confiance reste dans ce dossier
jetable. Le script n'écrit aucun registre de confiance et n'utilise aucun contournement.
Il vérifie `hooks/list` avant les actions. Sans confiance normale, il indique `UNTRUSTED`
et s'arrête. Cette interaction n'appelle aucun modèle.

Chaque cas donne une ligne avec `expected`, `observed`, garde, effet réel sur les sentinelles,
nombre de requêtes locales et code du CLI. Les cas couvrent les sept rôles, Git, infrastructure,
coder et lecteurs, correctif, modèle, horloge, pause, rôle/entrée illisibles, gardes plantés/lents
et traducteurs plantés/lents. Les journaux ne gardent que catégories d'événement/outil, rôle,
décision et garde, jamais charge, commande ou raison brute. Divergence, inventaire manquant,
nombre de requêtes inattendu, résultat illisible ou nettoyage échoué donnent un code non nul.
Un succès de fixture n'autorise aucun essai sur ticket réel.

Aucun résultat réel de hooks Codex n'est revendiqué avant le retour de la sortie hôte complète
et de son code. Les tests couvrent traduction, pannes, HTTP local, parsing strict du CLI et
`hooks/list` sans modèle ; ils ne prouvent pas la livraison d'événements réels. Sources des hooks
Claude, en-têtes et attentes existantes restent inchangés. L'essai réel Claude avant/après et
Windows restent non exécutés. Le lanceur garde `PREUVE_ABSENTE` ; descendants, gel, rejeu complet
et publication restent des travaux distincts.
L'inscription globale de `trial/` dans `protected-path` reste différée à #471 partie B après
#440. Les nouveaux fichiers sont dans ce dossier déjà couvert par `CODEOWNERS`, que la politique
Codex rend déjà non inscriptible. Ce travail ne modifie pas le fichier partagé de #440.
