---
feature: F-0004
document: spec
statut: en-revue
destinataires: relecture métier, puis agent d'implémentation
base: b688e2e
date: 2026-11-30
---

# F-0004 : spécification

Cette spec couvre le premier incrément : EXI-15, EXI-16 et EXI-17. Le cadrage est repassé en revue
pour intégrer les réponses humaines du 2026-11-30, consignées dans
`seances/2026-11-30-ikoro-labs-spec.md`. Cette séance est la source des faits nouveaux cités ici ;
les pages publiques n'ont pas été relues par cette session.

Correction documentaire préparatoire : faire accepter le cadrage amendé, puis cette spec avant
les tickets (protocole §3 et §6). Aucune acceptation ni consultation n'est supposée. Les modalités
sans réponse humaine sont un **défaut proposé par la session**, soumis aux points ouverts §20.
Seules les trois réponses de `reponses.md` sont de nouvelles demandes humaines.

## 1. Stories

1. En tant qu'humain du dépôt, je veux les cas Codex et Kimi Code, avec les
   mêmes protections et des preuves séparées, jusqu'à une PR en brouillon relisible.
2. Je veux des équivalents de modèles par niveau, proposés par outil et remplaçables dans `usine.md`.

## 2. Critères d'acceptation

Tests et sondes ci-dessous sont à construire. Aucun essai d'agent n'est prouvé ici. A1 à A8
s'appliquent séparément à Codex et Kimi ; une preuve Codex ne vaut pas preuve Kimi.

| # | Story | Étant donné | Quand | Alors |
|---|---|---|---|---|
| A1 | 1 | Ticket unique ouvert et prêt, racine de contrôle résolue | Lancement explicite | Pause du checkout principal, accès manquant ou verrou pris bloque avant l'agent. Acquisition atomique commune au dispatch et aux deux outils ; deux lancements concurrents du même ticket ne produisent qu'un agent. Verrou tenu jusqu'au terme, reprise d'un verrou mort contrôlée. Tick Claude et `dispatch-command` inchangés ; `agent-autonomy` seul n'autorise rien. |
| A2 | 1 | Protections codées par Codex | Le lanceur sonde avant l'agent | Seuls les fichiers du ticket dans le worktree sont inscriptibles ; hors worktree, `/tmp`, `TMPDIR`, métadonnées Git, gardes, configurations et scripts de confiance refusés. Sonder aussi altération temporaire puis restauration, suppression, renommage et remplacement par lien. Réseau des commandes Codex coupé ; sous Kimi, enfermement fourni par nous limitant le réseau au fournisseur ; connexion locale témoin et hors fournisseur refusée. Preuve absente ou contraire bloque. |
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

Source : cadrage historique et amendement §9, encore en revue. Aucun élément écarté.

| Identifiant | Application à cet incrément | Preuve ou report |
|---|---|---|
| EXI-15, EXI-16 | Codex et Kimi, protections construites par Codex | Story 1, A1 à A7, A10 ; critères proposés, cibles humaines |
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
| EXI-15 | Essayer Codex avec gardes sur un ticket désigné | Protections codées par Codex ; A1 à A7 et A10 avant ticket réel, A9 sans régression | obligatoire | P | premier incrément du lot B |
| EXI-16 | Essayer Kimi avec les mêmes protections | Accès pris, A1 à A7 et A10 sous Kimi, A9 sans régression ; sondes avant ticket réel | obligatoire | P | même incrément, après Codex par défaut |
| EXI-17 | Brancher des modèles par niveau et outil | A8 prouvé pour tous les rôles, remplacements et modèle indisponible | obligatoire | P | même incrément |

## 5. Contrôles codés (`Cnn`)

Modalités : défaut proposé par la session, O-T1/O-T2.

| Identifiant | Contrôle | Effet |
|---|---|---|
| C01 | Résoudre racine commune, lire pause, acquérir le verrou atomique du ticket via `agent_lock.claim`, vérifier accès, ticket et preuves | A1 ; pas de simple test d'absence ; verrou mort ou illisible sans reprise sûre bloque |
| C02 | Charger la politique depuis la base de confiance, rendre gardes/configurations/scripts immuables et inaccessibles en écriture à l'agent ; sonder réseau et écritures | A2 ; Codex : `sandbox_workspace_write.exclude_slash_tmp` et `exclude_tmpdir_env_var` à `true`, sans les tenir pour preuve suffisante |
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
| G3 | Table unique niveau, rôle, outil, modèle, effort | Défauts proposés ci-dessous, remplaçables explicitement dans `usine.md` ; révision de Q10, qui ne fixait aucun modèle sans clé |

| Niveau | Rôles ou mode | Claude | Codex | Kimi |
|---|---|---|---|---|
| fort | escalade du coder au tour 3 | opus | gpt-6-astra | k3.1-pro |
| courant | coder, qc-conf, review-judge, review-recheck, product-owner, staff-engineer | sonnet | gpt-6.1-sol | k3-256k |
| léger | qc-gate, coder en synchronisation sans conflit | haiku | gpt-6-luna | kimi-for-coding |

Efforts des en-têtes actuels : coder, review-judge et staff-engineer `high` ; qc-conf,
review-recheck et product-owner `medium` ; qc-gate `low`. Sous Kimi, `medium` devient `high`.
A8 vérifie cette traduction, les trois niveaux, les sept rôles et les deux modes du coder.
Les en-têtes Claude restent inchangés. Défaut proposé par la session, O-T2 : clé répétable
`adapter-model` dans `usine.md`, ligne `<outil> | <niveau> | <modèle>`, outils `codex`, `kimi`,
niveaux `fort`, `courant`, `leger`. Portée : projet, outil et niveau seulement, tous leurs rôles ;
aucun réglage par rôle ni argument de lancement. Priorité : remplacement projet, puis table G3 ;
clé absente : étape de remplacement sans objet, table conservée. Doublon, valeur vide ou inconnue
refuse (`CONFIG_INVALIDE`). Efforts des rôles non remplaçables dans cet incrément ; traduction Kimi
après résolution. Claude n'utilise pas cette nouvelle clé. Clé et priorité à documenter dans le
gabarit et tester dès son introduction. Politique résolue avant lancement, conservée hors de ses écritures.

Défauts issus des notes du 2026-11-30 : `codex debug models` sur 0.163.0-alpha.10.2 propose les trois
modèles retenus. La [page des modèles Codex](https://developers.openai.com/codex/models) cite aussi
gpt-6.2-astra et gpt-6.2-sol, absents de cette offre installée : A8 doit les refuser sur cette version.
La [page des modèles Kimi](https://www.kimi.com/code/docs/en/kimi-code/models.html) cite les choix
Kimi et les efforts ; leur disponibilité pour l'accès futur n'est pas éprouvée. Ces équivalents
sont des propositions par niveau, sans preuve de qualité égale entre fournisseurs.

## 7. Déroulé pas à pas

1. Faire accepter cadrage amendé puis spec. Les futurs tickets disent explicitement :
   **protections codées par Codex** (réponse 1), y compris celles nécessaires aux essais Kimi.
2. Arbitrer O-P1, O-T1, O-T2 et O-D1. #395 commentaire 7281702803 lève l'attente F-0003 ;
   porter #402 / PR #467 avec les changements de hooks reste une recommandation, pas une décision.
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

Ordre, critères identiques, protections cumulées, borne brouillon et dépendance #402 restent des
propositions de session (§18/§20). Les décisions historiques restent au cadrage §7, sans réécriture.

## 10. Critères transverses

- A1 à A8 et A10 sont requis par outil ; A9 protège Claude dès cet incrément ; aucun lancement automatique par tick ou `agent-autonomy` seul.
- Ticket unique, worktree isolé et vérification avant chaque geste de publication.
- Les critères ne sont pas prouvés avant les tests et sondes cités ; aucune parité générale n'en découle.

## 11. Lots et leur gel

Défaut proposé par la session, O-D1 : unités envisagées, aucun ticket publié ni gel accepté.
Chaque ticket futur tient en contexte neuf et trois PR au plus (rôle product-owner).

| Unité | Contenu | Dépend de | PR estimées | Dont `hooks.json` |
|---|---|---|---|---|
| U1 | Lanceur, verrou commun, pause, états terminaux | O-T1/O-T2 | 1 | 0 |
| U2 | Politique d'essai Codex, traducteur et protections immuables codés par Codex | U1 ; coordination #402 proposée | 2 | 1 |
| U3 | Arrêt descendants, gel, rejeu, droits du publieur et sondes | U1, U2 | 2 | 0 |
| U4 | Table et réglages des modèles | O-T2 | 1 | 0 |
| U5 | Protections Kimi codées par Codex, enfermement et sondes Kimi | U3, U4 ; accès pour sondes | 1 | 1 |
| U6 | Non-régression consolidée, documentation EXI-12 et recette | U3, U4, U5 | 1 | 0 |

Total : **8 PR, dont 2 touchant `plugins/forge/hooks/hooks.json`**, fusion humaine H1 ;
les deux PR U2 peuvent toucher d'autres chemins protégés. A9 s'applique à chaque unité, sans
attendre U6. Si U5 dépasse trois PR, le redécouper avant publication, sans déborder le budget.
Gel du périmètre après arbitrages et acceptations, estimation à confirmer avant tickets.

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
| P2 | L'ancien cadrage attendait encore F-0003 hors EXI-15 | Cadrage amendé, #395, commentaire 7281702803 ; coordination #402 / PR #467 proposée, O-T1 |
| P3 | `workspace-write` admet `/tmp`, `TMPDIR` et la lecture hors worktree par défaut, observation du 2026-11-30 déjà consignée dans la spec précédente | Exclusions exigées et sonde A2 ; la lecture reste une limite déclarée |
| P4 | Les hooks Kimi admettent après échec ou délai | Traducteur exigé mais insuffisant s'il échoue lui-même ; enfermement indépendant et A7 |

## 14. Non-goals

Parité générale des gardes, Antigravity et lot C, lancement automatique et fusion automatique sont
hors de cet incrément. Kimi en fait partie ; son absence d'accès reporte l'essai, pas les critères.

## 15. Exigences non fonctionnelles

Sous Codex, commandes de l'agent sans réseau, processus relié au fournisseur ; lecture hors
worktree possible. Sous Kimi, aucun bac à sable système n'est documenté dans les pages lues :
l'enfermement doit être fourni par nous et prouvé avant l'essai. Limiter le réseau au fournisseur
ne garantit pas qu'une donnée lue ne lui soit pas transmise. Le contrôle du diff ne protège ni la
lecture ni un geste déjà exécuté. Aucun seuil global de coût ou de durée n'est fixé par la source.

## 16. Contrats, en prose

Défaut proposé par la session, O-T2. Entrée : ticket désigné, base figée, outil `codex|kimi`,
configuration/modèles résolus et racine de contrôle du checkout principal. Racine impossible à
établir sans ambiguïté : `RACINE_INVALIDE`, jamais repli sur le répertoire courant.

Étapes observables : `preparation`, `sondes`, `execution`, `gel`, `controles`, `commit`, `push`,
`pr`, `nettoyage`. Un seul état terminal : `PUBLIE` (PR brouillon créée), `REFUSE` (avant agent),
`ECHEC` (échec sans geste de publication réussi, ou nettoyage échoué après PR créée),
`PUBLICATION_PARTIELLE` (commit ou push réussi, puis arrêt avant PR créée),
`ANNULE` (interruption ou pause après lancement, sans publication réussie). Une interruption
après commit/push suit `PUBLICATION_PARTIELLE`. Sortie structurée : `etat`, `etape`, `erreur`,
`outil`, `version`, `ticket`, `base`, `arbre`, `chemins`, `controles` (identifiant/code),
`effets` (commit, branche, PR créés), `verrou_conserve` ; relevé hors des écritures de l'agent.
Codes processus : 0 `PUBLIE`, 2 `REFUSE`, 3 `ECHEC`, 4 `PUBLICATION_PARTIELLE`, 5 `ANNULE`.

Erreurs nommées : `TICKET_INVALIDE`, `PAUSE`, `VERROU_OCCUPE`, `VERROU_ILLISIBLE`, `ACCES_ABSENT`,
`RACINE_INVALIDE`, `CONFIG_INVALIDE`, `MODELE_ABSENT`, `OFFRE_ILLISIBLE`, `PREUVE_ABSENTE`,
`SONDE_ECHOUEE`, `GARDE_ILLISIBLE`, `AGENT_ECHOUE`, `LIMITE`, `DESCENDANT_VIVANT`,
`CONFIANCE_ALTEREE`, `CHEMIN_INTERDIT`, `DIFF_VIDE`, `ARBRE_MODIFIE`, `CONTROLE_ECHOUE`,
`COMMIT_ECHOUE`, `PUSH_ECHOUE`, `PR_ECHOUEE`, `INTERRUPTION`, `NETTOYAGE_ECHOUE`.
Succès : erreur vide ; nettoyage échoué avant publication bloque. Après publication, conserver
les effets réussis ; si PR créée mais nettoyage échoué : `ECHEC`, erreur `NETTOYAGE_ECHOUE`.
Conserver le verrou si sa libération n'est pas sûre.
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

Aucune décision déléguée acquise. Tout ce qui suit est un **défaut proposé par la session** :

| Proposition | Fondement | Point à arbitrer |
|---|---|---|
| Codex puis Kimi, ticket unique, borne PR brouillon | Réponse 2 sans ordre ; fin observable | O-P1 |
| Critères identiques, protections cumulées, racine commune, droits séparés, gel et rejeu | Limites du code actuel, séance du 30 | O-T1 |
| Porter #402 / PR #467 avec les hooks | Recommandation relayée, pas une demande humaine supplémentaire | O-T1 |
| Table, clé `adapter-model`, priorité et sorties §16 | Réponse 3 autorise des équivalents proposés ; contrats testables | O-T2 |
| Six unités et huit PR | Contexte neuf et trois PR maximum par ticket | O-D1 |

## 19. Confiance chiffrée

| Partie | Confiance (de 0 à 100 %) | Raison |
|---|---|---|
| modèle | 60 % | Protections définies ; hooks, enfermement et accès Kimi restent à éprouver |
| périmètre | 95 % | Réponses explicites : gardes, Codex et Kimi, équivalents de modèles |
| priorités | 80 % | Ordre proposé par défaut, gardes imposés |

## 20. Points ouverts

Questions à router selon le protocole §5 et `docs/agents/decisions.md`. Cases ci-dessous
**applicables**, aucun `MATRIX_CELL` rendu ni décideur consulté ici. Aucun ticket avant résolution.

| Point | Question | Décideur attendu / case applicable | Recommandation de la session |
|---|---|---|---|
| O-P1 | Quel ordre et quelle borne pour les deux cas ? | `forge:product-owner`, P2/P3 | Codex puis Kimi, ticket unique jusqu'à PR brouillon ; aucune date Kimi avant accès |
| O-T1 | Quel contrat des protections et quelle dépendance aux hooks partagés ? | `forge:staff-engineer`, T5 ; fusion H1 ; H3 si permissions nouvelles | C01 à C07 et A1 à A10 ; porter #402 / PR #467 pour les interfaces partagées ; aucun essai sans preuves |
| O-T2 | Adopter la table, la clé/priorité §6 et les états/erreurs §16 ? | `forge:staff-engineer`, T4 ; accès/permissions à l'humain si requis | Conserver ces contrats proposés, refuser toute valeur ambiguë |
| O-D1 | Le découpage respecte-t-il contexte, budget et plafond ? | `forge:product-owner` pour périmètre/ordre P2, puis `forge:staff-engineer` T6 | Six unités, huit PR, deux `hooks.json` ; redécouper avant tickets si estimation dépassée |

Accès Kimi : prérequis matériel à fournir par l'humain, sans présumer achat ou permission.
Preuves d'enfermement, modèles et sondes à obtenir séparément ; un manque bloque le cas concerné.
Acceptations à obtenir : cadrage amendé, puis spec ; leur statut reste `en-revue`.

## 21. Questions pour les entretiens

Les réponses humaines sont citées dans la séance du 30 ; les questions restantes sont nommées §20.

## 22. Glossaire

| Terme | Définition |
|---|---|
| Enfermement | Barrière d'exécution limitant réseau et écritures, fournie par nous sous Kimi, à éprouver par A2 |
| Bac à sable | Limite des commandes de l'agent ; sa configuration seule ne prouve pas ses effets |
| Niveau de modèle | Classe de rôle fort, courant ou léger ; équivalence proposée, qualité égale non prouvée |
| Diff | Changements du worktree par rapport à sa base |
| PR en brouillon | Demande de fusion pour revue, sans fusion automatique |
| Worktree | Arbre de travail Git isolé pour une branche |
