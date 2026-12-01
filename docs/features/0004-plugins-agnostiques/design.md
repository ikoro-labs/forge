---
feature: F-0004
document: design
statut: en-revue
destinataires: agent d'implémentation, relecture technique et produit
adr: ADR-0001, ADR-0002, ADR-0003
feature-tickets: 12
base: fcaf659
date: 2026-12-01
---

# F-0004 : conception du premier incrément

Périmètre : EXI-15, EXI-16 et EXI-17 de la [spec acceptée](spec.md). Les douze tickets #470 à #481 sont déjà publiés et leur liste est close. Le présent document décrit leur exécution ; il ne crée ni ne modifie de ticket. Il reste en revue. Les protections sont codées par Codex, y compris pour Kimi. Chaque outil doit fournir ses propres preuves A1 à A8 et A10 avant son ticket réel ; A9 protège Claude à chaque unité. Un brouillon non publié du lot A décrit une extraction ultérieure, écrite depuis une spec alors non acceptée : sa carte de modules et sa génération des rôles ne sont pas un préalable de cet incrément. Le cœur neutre complet, les manifestes, Antigravity et les modèles à poids ouverts restent dans les lots ultérieurs.

## 1. Contextes touchés

| Contexte | Ce qui change | Couture avec les autres |
|---|---|---|
| Répartition et verrou (`hooks/agent_lock.py`, `scripts/dispatch.py`) | Une tentative d'essai tient le verrou du ticket dans l'espace commun au dispatch, sans reprise automatique d'un verrou mort ; les verrous Claude gardent leur comportement. | La racine de contrôle vérifiée identifie le même dépôt ; places et `zones_held` comptent l'essai. Le tick et `dispatch-command` ne lancent pas l'essai. |
| Essai isolé (`scripts/trial/`, dossier neuf) | Le lanceur détermine ticket, accès, pause, modèle, rôle, limites, confinement, gel, contrôles et état terminal ; le publieur agit depuis le gel. | Il lit une base de confiance hors des écritures de l'agent et appelle les modules existants par leurs interfaces. Il ne dépend pas de `merge_grant` de #402. |
| Gardes (`hooks/`, traducteurs de `scripts/trial/`) | Les événements Codex et Kimi sont traduits vers les gardes utiles et leurs refus réels sont sondés. | L'enveloppe Claude, ses sept en-têtes, ses décisions et ses défauts restent inchangés. Chaque geste protégé a aussi une barrière indépendante du hook. |
| Modèles et configuration (`scripts/`, `templates/`, `docs/agents/`) | Table G3 par niveau et outil, réglage libre `adapter-model`, vérification de l'offre et traduction d'effort. | La politique est résolue depuis la base de confiance avant l'agent ; la clé ne touche pas Claude. |
| Documentation et preuves (`docs/`, `tests/`) | Contrats d'essai, gestes, preuves séparées, non-régression et limites par plateforme. | Les contrôles et les relevés suivent la révision exacte livrée. Une preuve Windows absente s'écrit « non exécuté ». |

Cette feature n'a aucun écran ; aucun `parcours.md` n'est créé. La clé `glossary` est absente dans `docs/agents/usine.md` : aucun glossaire de contexte à modifier.

## 2. Ports et adapters

La carte applique `forge:codebase-design` : chaque interface porte un comportement observable, et les détails de processus, de stockage et de fournisseur restent derrière elle. Aucun candidat accepté d'une revue d'architecture de cette zone n'a été trouvé.

| Module, tickets | Interface et invariant | Seam et adaptateurs | Surface de test |
|---|---|---|---|
| Verrou de tentative, #470 et #471 | `claim` atomique par racine et ticket, identité de tentative et zones ; `release` seulement par son propriétaire après nettoyage, ou reprise manuelle avec preuves. `VERROU_OCCUPE` ou `VERROU_ILLISIBLE` avant lancement. | `agent_lock` sert dispatch et lanceur ; stockage de verrou réel et répertoire isolé en test. | Deux claims concurrents, propriétaire mort, verrou illisible, places et zones ; comportement Claude inchangé. |
| Politique d'essai, #471, #472 et #473 | Résoudre la racine principale, pause, ticket, rôle, limites, chemins protégés, modèle et effort depuis une base figée. Aucun repli implicite ; erreurs nommées du §16 de la spec. | Lanceur vers lecteurs Git, configuration et offre installée ; doubles locaux des lecteurs pour tests. | Préparation et refus sans processus d'agent, clé invalide et modèle indisponible. |
| Enfermement, #473 et #479 | Installer une seule politique effective, lancer l'outil et prouver les refus de fichiers, réseau et sockets avant l'agent réel. Un manque de preuve bloque. | Port du lanceur ; adaptateurs Codex et Kimi, chacun avec sa sonde réelle. | Écriture temporaire puis restauration, suppression, renommage, lien, `/tmp`, `TMPDIR`, Git, configurations, sockets et réseau. |
| Décision de garde, #474 et #479 | Pour un rôle fixé par le lanceur, traduire charge, commande, chemins et réponse ; entrée, rôle, garde ou traducteur illisible vaut refus explicite dans le délai. | Traducteurs Codex et Kimi devant les gardes existants ; le chemin Claude reste son enveloppe actuelle. | Geste réellement refusé sous interface et sans interface ; panne et délai du garde puis du traducteur. |
| Résultat figé, #475 et #476 | Arrêter tous descendants, révoquer leurs écritures, inventorier chemins, types, modes et contenus, puis produire un identifiant immuable. Rejouer les contrôles sur une copie de ce gel ; mutation ou contrôle manquant bloque. | Lanceur vers espace de processus, fichiers et contrôleurs issus de la base ; substituts locaux en tests. | Enfant `setsid`, diff vide, chemins interdits, ignorés, renommages, fichier shell et correctif multifichier. |
| Publication, #477 | Avant commit, push et PR distinctement : relire pause, verrou, intégrité et contrôles du même gel ; enregistrer l'intention et les effets. Seul le lanceur possède les droits. | Port du lanceur ; adaptateurs Git et hébergeur ; simulacres sans effet distant en tests. | Quatre refus depuis l'agent, arbre du commit, publication partielle, état et code final. |
| Relevé de tentative, #471, #477 et #480 | Écrire hors des écritures de l'agent un état terminal unique et les champs/erreurs du §16 ; sans relevé lisible, aucun succès. | Stockage du lanceur ; répertoire isolé en tests. | Chaque état/code, interruption, effets inconnus et verrou conservé. |

Le lanceur orchestre ces interfaces ; les adaptateurs ne prennent ni décision de ticket ni droit de publication. Les interfaces restent assez étroites pour tester A1 à A10 sans exposer l'état interne des modules. Les choix précis d'espace de PID ou de cgroup et de transport du rôle restent à prouver par les sondes (§10).

## 3. Modèle de données

Aucune table ni migration de base de données. Le verrou existant est étendu par une identité de tentative et une catégorie d'essai, lisibles par le dispatch sans modifier la sémantique des verrous Claude. Le format exact et sa compatibilité sont un point ouvert (§10). Le gel porte l'inventaire des suivis, non suivis et ignorés, avec anciens et nouveaux chemins, type, mode, contenu ou empreinte ; seuls les suivis et non suivis non ignorés admissibles sont publiés. Les ignorés sont contrôlés, jamais publiés. Le relevé structuré reprend exactement les champs, états, étapes, erreurs et codes du §16 de la spec ; intention avant chaque publication, références d'effets après. Ni secret, prompt ni commande complète n'y entre.

`adapter-model` suit le contrat G3 : ligne `<outil> | <niveau> | <modèle>`, couples uniques, trois champs exacts. Absente, la substitution est « sans objet » et G3 s'applique ; une ligne invalide bloque tout lancement par `CONFIG_INVALIDE`. La valeur provient de la base figée, jamais de l'arbre mutable. Modèle et effort sont passés explicitement ; `MODELE_ABSENT` ou `OFFRE_ILLISIBLE` bloque sans repli. Aucun changement de schéma partagé n'autorise une migration automatique de données ou de verrous.

## 4. Frontière de confiance

Le ticket, le worktree et toute sortie de l'agent sont non fiables. La racine vient des métadonnées Git de confiance et doit être le checkout principal du même dépôt ; le repli de `main_checkout_path` vers le chemin reçu est rejeté (`RACINE_INVALIDE`). La base de confiance est copiée hors du worktree avant l'agent et fournit politique, gardes, contrôleurs et exclusions. Les nouveaux fichiers de protection entrent dans `protected-path` et `CODEOWNERS` dès leur PR ; leur fusion relève de la revue humaine.

Le lanceur garde le verrou du début au nettoyage, même si le processus de l'agent meurt. Le verrou mort ne se reprend que manuellement après preuve des processus terminés et rapprochement des effets. Avant l'agent et avant chacun des trois gestes de publication, le lanceur relit la pause du checkout principal, son verrou et les conditions propres à l'étape. L'agent ne reçoit ni jeton de publication, ni clé SSH, ni aide d'identification Git, ni configuration Git inscriptible, ni canal d'appel du publieur. Les refus A4 se prouvent par quatre sondes distinctes ; un hook seul ne tient pas cette séparation.

Le confinement limite les écritures au contenu admissible du worktree du ticket. Les `protected-path`, scripts, configurations, métadonnées Git, `/tmp`, `TMPDIR` et sockets Unix sont refusés ou invisibles. Codex coupe le réseau des commandes et n'utilise qu'un seul système de permissions vérifié ; Kimi reçoit un enfermement fourni par le lanceur, limitant le réseau au fournisseur. Les options de contournement, sous-agents, recherche web hébergée, MCP et plugins non couverts sont désactivés. La lecture hors worktree et l'accès au fournisseur éventuellement lisible sont des limites à déclarer, non des permissions de publication.

Après l'arrêt prouvé des descendants, le lanceur fige l'inventaire hors des écritures de l'agent. Les deux côtés des renommages, suppressions, non suivis et `.github/` sont jugés contre les interdits de la base. Les contrôles applicables tournent sur une copie jetable du gel, sans réseau ni identifiants, avec dépendances préparées hors de l'arbre. Une modification par contrôleur impose un nouveau gel et un rejeu complet. La publication n'exécute aucun hook ou filtre du worktree et applique elle-même les verdicts de plafond de PR, cas, budget de tickets et corps de PR. Tout doute, y compris un effet distant inconnu, bloque la relance automatique et conserve le verrou si nécessaire.

## 5. Observabilité

| Question | Métrique, alerte ou attribut de trace | Où c'est émis |
|---|---|---|
| Ça marche ? | Un relevé par tentative et par outil : étape, état `PUBLIE` seulement après PR en brouillon et nettoyage, identifiant du gel, codes des sondes et contrôles, version de l'outil. A9 suit séparément Claude. | Lanceur, stockage hors de l'agent ; rapport de tests/sondes par révision. |
| Ça casse ? | Première erreur nommée, état `REFUSE`, `ECHEC`, `ANNULE` ou `PUBLICATION_PARTIELLE`, `verrou_conserve`, effet inconnu et refus réel de chaque sonde. Une sonde qui laisse passer le geste bloque l'outil. | Lanceur et traducteur ; événement expurgé du garde, sans prompt ni secret. |
| Que voit-on dans la trace ? | Ticket, base, outil/version, niveau/modèle/effort, étape, chemins admissibles, contrôles identifiant/code et références de commit, branche ou PR déjà créés. | Intention enregistrée avant chaque geste, résultat après ; relevé terminal lu par le consommateur. |

## 6. Coutures de test

La couture la plus haute est le lancement d'un ticket de démonstration isolé jusqu'au refus ou à la PR en brouillon, avec sondes réelles A1 à A7 et A10 **pour chacun** de Codex et Kimi. Avant cette couture, `tests/test_codex_trial.py` et `tests/test_kimi_trial.py` simulent panne, délai, absence d'accès, descendants, gel et publication partielle ; ils ne valent pas preuve d'un refus réel. `tests/test_adapter_models.py` couvre A8, les sept rôles, trois niveaux, deux modes du coder, les remplacements et l'offre effective. Enfin la suite Linux, les fixtures et sept en-têtes Claude, le tick, la validation du dépôt et du plugin et l'essai Claude avant/après vérifient A9 après chaque unité. Windows exige un relevé manuel daté sur la même révision, ou « non exécuté ».

Les sondes couvrent notamment le lancement sans interface, panne et lenteur du garde et du traducteur, enfant `setsid`, écriture restaurée, chemin interdit, modèle absent et fichier créé par shell puis modifié par correctif multifichier. Chaque test traverse l'interface déclarée au §2 ; la décision du garde et l'effet réel sont tous deux enregistrés.

## 7. Découpage en tickets

La liste publiée est close à douze tickets et dix-neuf PR prévues, dont quinze sur des chemins protégés selon la spec §11. Les dépendances ci-dessous sont celles des copies locales des tickets ; leur présence dans le graphe distant reste à vérifier. Aucun ticket ne reçoit `ready-for-agent` avant acceptation du design.

| Ordre et unité | Ticket, module principal et livraison | Bloqué par |
|---|---|---|
| U1 | #470, verrou de tentative commun, reprise manuelle et compatibilité Claude | aucun |
| U1 | #471, politique d'essai, lancement explicite, racine, pause et relevé terminal | #470 |
| U4, en parallèle de U1 | #472, table G3, `adapter-model`, offre et effort | aucun |
| U2 | #473, enfermement Codex et sondes de fichiers, réseau et sockets | #471 |
| U2 | #474, décision de garde Codex et refus sur panne ou délai | #473 |
| U3, après #473 | #475, arrêt des descendants et résultat figé | #473 |
| U3 | #476, contrôles sur le gel | #475 |
| U3 | #477, publication exclusive, revérification avant chaque geste et effets partiels | #474, #476 |
| U6, part Claude et Codex | #478, non-régression A9 et documentation Codex | #472, #477 |
| U5, écrit par Codex | #479, enfermement et traducteur Kimi | #472, #477 |
| U5, après accès Kimi | #480, sondes Kimi réelles et offre du compte | #479 |
| U6, part Kimi | #481, documentation Kimi et A9 sur sa révision | #478, #480 |

Le jalon du ticket réel Codex suit A1 à A8 et A10 prouvés pour Codex et A9 vert ; il ne dépend ni de #479 à #481 ni de l'accès Kimi. Le ticket réel Kimi vient après la première tentative réelle Codex, ou dès que le cas Codex attend un geste humain, une preuve, ou est suspendu. L'écriture de #479 peut avancer dès #472 et #477, sans dire ses sondes passées avant #480 et l'accès Kimi. Chaque unité documente ses clés et gestes dans sa propre PR ; #478 et #481 consolident.

Pour PR #467, un seul écrivain à la fois sur les fichiers partagés et sur `plugins/forge/hooks/`. L'ordre retenu est : #471 après fusion ou fermeture de #467, ou par son travailleur commun ; #472 peut avancer en parallèle de #470/#471 mais attend cette même condition avant `templates/usine.md` ou `docs/installation.md` ; #474 suit #473 et la condition #467 avant ses gardes et `usine.py` ; #478 suit #472 et #477, puis la condition #467 avant ses pages partagées ; #481 suit #478 et #480, puis la même condition. #470, #473, #475 à #477 et #479 à #480 n'ont pas de fichier partagé déclaré avec #467. Le recouvrement exact sera rapproché de la liste de fichiers de la PR avant chaque modification. Aucun point de #402 n'entre dans ces PR et aucun tour supplémentaire de #467 n'est présumé autorisé.

Chaîne justifiée : #470 > #471 > #473 > #474 > #477 > #478 > #481 | Le verrou et le lanceur précèdent l'enfermement et les gardes Codex ; la publication dépend de leurs refus, puis les preuves et documents suivent la révision livrée.
Chaîne justifiée : #470 > #471 > #473 > #474 > #477 > #479 > #480 > #481 | Kimi réutilise le lanceur et la publication prouvés sous Codex ; ses sondes réelles précèdent sa documentation finale.
Chaîne justifiée : #470 > #471 > #473 > #475 > #476 > #477 > #478 > #481 | Le gel exige l'arrêt des descendants, les contrôles portent sur ce gel et la publication le relit avant la preuve documentaire.
Chaîne justifiée : #470 > #471 > #473 > #475 > #476 > #477 > #479 > #480 > #481 | La même garantie de gel et de contrôles est requise avant la réutilisation par Kimi et ses sondes séparées.
Chaîne justifiée : #472 > #479 > #480 > #481 | Le cas Kimi a besoin du modèle et de l'effort résolus avant ses sondes, puis de la documentation sur la révision éprouvée.

## 8. ADR déclenchés

| ADR | Décision proposée | Statut |
|---|---|---|
| [ADR-0001](../../adr/ADR-0001.md) | Lanceur propriétaire du verrou, gel et droits de publication. | proposé |
| [ADR-0002](../../adr/ADR-0002.md) | Adaptateurs de garde par outil, refus réel et confinement indépendant. | proposé |
| [ADR-0003](../../adr/ADR-0003.md) | Table G3 résolue depuis la base de confiance avec vérification de l'offre. | proposé |

## 9. Décisions prises pendant la construction

| Ticket | Décision | Par | Source |
|---|---|---|---|
| Aucun | Aucune construction commencée dans ce document. | sans objet | sans objet |

## 10. Points ouverts et recommandations

Ces points demandent des preuves ou un choix d'implémentation en revue. Ils ne modifient aucun critère de la spec et ne sont attribués à aucun décideur.

| Point non tranché par le code | Recommandation et condition de clôture |
|---|---|
| Format de l'identité de tentative et compatibilité du verrou partagé | Étendre le JSON existant par un marqueur d'essai et une identité non réutilisable ; vérifier lecture par `occupied` et `zones_held`, reprise manuelle et fixtures Claude sans changement. |
| Mécanisme d'enfermement et preuve des descendants | Choisir le mécanisme Linux qui établit effectivement les refus et un espace de PID ou cgroup v2 observable ; sonder `setsid`, `/tmp`, `TMPDIR`, sockets et réseau. Toute plateforme non éprouvée refuse. |
| Charge réelle et déclenchement des hooks Codex et Kimi, y compris sans interface | Capturer des événements expurgés par outil, fixer le rôle hors de l'agent, sonder garde et traducteur plantés ou lents ; ne déclarer A6/A7 qu'après refus effectif. |
| Offre installée du compte Kimi et accès | Laisser A8 et le cas Kimi ouverts jusqu'à interrogation effective avec le compte fourni ; ne pas assimiler la documentation ou un cache à une preuve. |
| Liste finale de fichiers de PR #467 et état de sa fusion | Comparer la liste distante avant chaque ticket partagé ; attendre fusion/fermeture ou confier le fichier au même travailleur, sans deuxième écrivain. |
| Preuve Windows et essai Claude avant/après sur la révision finale | Relever une exécution manuelle datée, sinon écrire « non exécuté » ; conserver l'essai Claude et les fixtures sur chaque révision concernée. |

