---
feature: F-0004
document: spec
statut: en-revue
destinataires: relecture métier, puis agent d'implémentation
base: b688e2e
date: 2026-11-30
---

# F-0004 : spécification

Cette spec couvre EXI-15 seulement. Le cadrage accepté porte le pourquoi. La réponse la plus récente
du suivi #395, commentaire 7281702803 du 2026-11-30, lève l'attente de F-0003 pour toute la feature,
et non pour EXI-15 seul comme l'indique encore le cadrage. Le cadrage n'est pas modifié ici.

## 1. Stories

1. En tant qu'humain du dépôt, je veux désigner un ticket pour un essai de codage sous Codex borné
   et relisible, afin d'évaluer cet agent avant d'étendre les adaptateurs.

## 2. Critères d'acceptation

Les tests cités sont à ajouter avec l'implémentation. Les sondes ne sont pas encore exécutées.

| # | Story | Étant donné | Quand | Alors |
|---|---|---|---|---|
| A1 | 1 | Un ticket unique, explicitement désigné, ouvert et prêt, et aucun verrou concurrent | Le lanceur dédié est appelé explicitement | `tests/test_codex_trial.py` prouve qu'un autre ticket, un état invalide, un verrou ou `.claude/PAUSED` arrête avant Codex ; le tick Claude et `dispatch-command` restent inchangés ; la seule valeur `agent-autonomy` ne lance pas Codex. |
| A2 | 1 | La voie A est retenue et la sonde préalable réussit | Le lanceur vérifie le bac à sable avant Codex | `codex_trial_probe.py` prouve qu'une commande lancée dans le bac à sable, répertoires temporaires exclus, ne peut ni joindre un serveur témoin local ni écrire hors du worktree (`/tmp` et `TMPDIR` compris), et peut écrire dans le worktree ; tout échec arrête avant Codex. |
| A3 | 1 | L'agent a terminé ou échoué | Le lanceur contrôle le résultat et le diff | `tests/test_codex_trial.py` prouve que tout chemin protégé ou de garde modifié, diff vide, contrôle rouge, erreur ou limite empêche commit, envoi et PR ; les contrôles déclarés du ticket sont exécutés et leurs codes sont consignés. |
| A4 | 1 | Le résultat et le diff passent tous les contrôles | Le script de publication est appelé | `tests/test_codex_trial.py` vérifie que seul ce script peut créer le commit, envoyer la branche et ouvrir une PR en brouillon ; aucune fusion n'est faite par le script. La borne de l'essai est la PR en brouillon, proposition de la session retenue ici comme défaut de spec. |
| A5 | 1 | L'essai démarre, échoue, atteint une limite ou réussit | Le lanceur produit son relevé | `tests/test_codex_trial.py` vérifie un état terminal par tentative avec ticket, étape, résultat et chemins du diff ; aucune commande complète, aucun secret ni prompt n'y figure. |

## 3. Éléments de la source

La source est `cadrage.md`, accepté. Aucun élément n'est écarté.

| Identifiant | Élément (résumé) | Tenu par |
|---|---|---|
| EXI-15 | Premier incrément Codex pour un agent de code ; la spec décide les gardes et l'absence de gardes refuse `agent-autonomy` sous cet outil. La PR en brouillon est une proposition de session. | Story 1, A1 à A5 |

## 4. Exigences atomiques (`EXI-nn`)

| Identifiant | Exigence | Critère mesurable | Classement | Niveau de preuve | Lot |
|---|---|---|---|---|---|
| EXI-15 | Essayer un agent de code sous Codex sur un ticket désigné | Une issue par invocation ; lancement explicite seulement ; le tick et `agent-autonomy` ne lancent pas Codex ; contrôles et publication selon A1 à A5 | obligatoire | P | premier incrément du lot B |

## 5. Contrôles codés (`Cnn`)

| Identifiant | Calcul exact | Tolérance par défaut | Effet |
|---|---|---|---|
| C01 | Avant lancement, vérifier désignation unique, état prêt, absence de pause et de verrou concurrent | Zéro ambiguïté ; toute vérification absente ou en erreur échoue fermée | Bloque le lancement ; preuve par `tests/test_codex_trial.py` |
| C02 | Vérifier le bac à sable par `codex_trial_probe.py`, puis comparer chaque chemin du diff à la liste `protected-path` de la base et aux fichiers de garde | Aucun réseau pour les commandes de l'agent ; écriture seulement dans le worktree, avec `sandbox_workspace_write.exclude_slash_tmp` et `exclude_tmpdir_env_var` à `true` ; zéro chemin protégé modifié | Bloque le lancement ou la publication ; preuves par sonde et `tests/test_codex_trial.py` |
| C03 | Le script relance les contrôles du ticket, puis seul il crée commit, branche distante et PR en brouillon | Tous les contrôles passent ; sinon zéro action de publication | Condition de publication ; preuve par `tests/test_codex_trial.py` |

## 6. Gabarits et conventions (`Gn`)

| Identifiant | Structure | Règles |
|---|---|---|
| G1 | Une invocation, un ticket désigné, un relevé par étape | Aucun choix de ticket par le modèle ; aucun lancement par le tick |
| G2 | Branche dédiée et PR en brouillon si les contrôles passent | Le script seul publie ; l'humain garde la fusion |

## 7. Déroulé pas à pas

1. L'humain désigne un ticket et demande explicitement l'essai. Le lanceur vérifie l'état, la pause,
   le verrou et la voie de garde retenue.
2. En voie A, il exécute `codex_trial_probe.py`. En voie B, il vérifie le chargement Codex et les
   preuves de chaque garde listée au point ouvert. Un échec arrête l'essai.
3. Le lanceur prépare un worktree isolé et transmet seulement le ticket désigné à Codex.
4. Il contrôle le résultat, le diff et les contrôles du ticket. Si tout passe, le script seul publie
   une branche et une PR en brouillon. Sinon, il ne publie rien et conserve le relevé et le worktree.
5. L'humain relit la PR et décide de la fusion.

## 8. Rôles

| Rôle | Fait | Ne fait pas |
|---|---|---|
| Humain | Désigne le ticket, demande l'essai, relit et décide de la fusion | Ne délègue pas la fusion |
| Lanceur déterministe | Vérifie les préconditions, isole, lance, contrôle et publie si autorisé | Ne choisit pas le ticket et n'utilise pas un modèle pour juger le diff |
| Agent Codex | Modifie les fichiers du ticket dans son worktree | Ne publie ni ne fusionne ; `agent-autonomy` ne l'autorise pas |

## 9. Décisions prises et leur date

| Date | Décision | Par qui |
|---|---|---|
| 2026-11-30 | La réponse la plus récente lève l'attente de F-0003 pour toute F-0004, commentaire 7281702803 du suivi #395. Le cadrage conserve encore l'ancien ordre. | Humain, réponse relayée sur #395 |
| 2026-11-30 | La PR en brouillon est retenue comme borne de l'essai, conformément à la proposition de session citée par EXI-15 ; aucune fusion automatique. | Spec, décision par défaut soumise à acceptation |

## 10. Critères transverses

- Sous Codex, `agent-autonomy` n'autorise aucun lancement. Aucun lancement automatique depuis le tick.
- L'essai exige un ticket unique, un worktree isolé et une vérification avant chaque geste de publication.
- L'absence de parité des gardes Codex reste explicitement signalée, quelle que soit la voie retenue.
- Les critères A1 à A5 ne sont pas prouvés avant les tests et sondes qu'ils nomment.

## 11. Lots et leur gel

| Lot | Contenu | Gelé le |
|---|---|---|
| EXI-15 | Essai d'un agent de code sous Codex, avec la voie de garde choisie au point ouvert ; contrôles du diff et publication par le script seul. | À l'acceptation de cette spec |

## 12. Comment elle peut échouer

| Risque | Mécanisme | Parade |
|---|---|---|
| Le bac à sable ne borne pas réellement les commandes de l'agent | Une configuration déclarée ne prouve pas ses effets | Sonde réseau et écriture hors worktree avant Codex ; arrêt fermé |
| Une garde Codex ne se charge pas ou lit mal l'événement | Les hooks existants sont déclarés dans `plugins/forge/hooks/hooks.json` et leurs tests actuels n'éprouvent pas Codex | Voie A bornée ou voie B avec preuve par garde ; aucun résultat n'est présenté comme parité générale |
| Le diff laisse passer un chemin interdit | La liste ou la comparaison est incomplète | Test de chemins protégés et arrêt fermé avant publication |
| Codex échoue ou atteint une limite | Le résultat est incomplet | Aucun commit, envoi ou PR ; relevé conservé |

## 13. Pièges et parades observés

| Identifiant | Piège | Parade |
|---|---|---|
| P1 | Le brouillon exigeait des gardes Codex sans les nommer, alors que la parité est hors périmètre et n'a pas été éprouvée. | Le point ouvert distingue deux voies, chacune avec protections, limites et preuves requises. |
| P2 | Le cadrage et le brouillon reprennent l'attente de F-0003 levée depuis, pour EXI-15 puis pour toute la feature. | La décision la plus récente est citée ici sans modifier le cadrage. |
| P3 | Le réglage `workspace-write` par défaut laisse écrire dans `/tmp` et `TMPDIR`, et lire hors du worktree. Observé le 2026-11-30 avec `codex sandbox` (codex-cli 0.163.0-alpha.10.2, Linux), sans agent. | Exclure les deux répertoires temporaires par configuration ; la lecture reste une limite déclarée. |

## 14. Non-goals

La parité générale des gardes, les autres outils d'agent, les lots autres qu'EXI-15, le lancement
automatique Codex et la fusion automatique sont hors périmètre de cet incrément.

## 15. Exigences non fonctionnelles

Les commandes de l'agent n'ont pas de réseau et n'écrivent que dans le worktree, preuves exigées en A2
ou au point ouvert ; le processus Codex, lui, joint son fournisseur, et la lecture hors du worktree reste
possible. Aucun seuil de durée ou de coût n'est fixé par la source ; ils ne sont pas prouvés.

## 16. Contrats, en prose

Entrée : un identifiant de ticket désigné explicitement, une base et la configuration Codex. Le
lanceur vérifie l'entrée, la pause, le verrou et la voie de garde ; il arrête si une preuve manque.
Sortie : état d'exécution, diff et contrôles. Le script seul peut créer commit, branche et PR en
brouillon après succès. Les commandes de l'agent n'accèdent pas au réseau ; aucune fusion n'est faite. Une sortie de
Codex, un hook ou une sonde jamais vérifié sous Codex ne vaut pas preuve.

## 17. Impact sur les règles du métier

Aucune règle métier externe n'est touchée. Les règles du dépôt s'appliquent : les chemins protégés
restent soumis à revue humaine et aucun agent ne fusionne.

## 18. Décisions prises par défaut

| # | Décision | Fondement | Si le relecteur lit autrement |
|---|---|---|---|
| 1 | Un humain désigne un seul ticket et invoque explicitement l'essai. | EXI-15 décrit un ticket d'essai ; le cadrage refuse `agent-autonomy` sans gardes. | La désignation peut être précisée au design sans activer le tick. |
| 2 | La borne de l'essai est une PR en brouillon ; la fusion reste humaine. | Proposition de session citée dans EXI-15, retenue ici pour rendre la fin observable. | Le relecteur peut refuser cette spec ou proposer une borne observable avant découpage. |
| 3 | Tout contrôle absent, rouge ou illisible arrête avant publication. | Les erreurs ne prouvent pas que le diff est sûr. | Aucune publication n'a lieu tant qu'un critère de contrôle n'est pas remplacé par une preuve. |

## 19. Confiance chiffrée

| Partie | Confiance (de 0 à 100 %) | Raison |
|---|---|---|
| modèle | 75 % | Le parcours et sa borne sont définis ; le sandbox et les gardes Codex restent à éprouver. |
| périmètre | 95 % | EXI-15 seulement ; l'attente levée pour toute la feature est citée depuis #395, commentaire 7281702803. |
| priorités | 70 % | La réponse humaine fixe l'ordre ; la voie de gardes reste à choisir. |

## 20. Points ouverts

**Quel niveau de garde l'humain choisit-il pour l'essai EXI-15 ?** Le cadrage laisse cette décision à
la spec. Dans les deux voies, aucun lancement n'est automatique, `agent-autonomy` reste refusée sous
Codex, le script seul publie après vérification du diff, et l'humain garde la fusion.

**Voie A, essai sans gardes Codex.** Protection : le bac à sable, répertoires temporaires exclus, refuse
aux commandes de l'agent le réseau et toute écriture hors worktree ; le contrôle de diff bloque chemins
protégés et fichiers de garde ; un script déterministe est seul à pouvoir créer commit, branche et PR.
Observé le 2026-11-30 avec `codex sandbox` (codex-cli 0.163.0-alpha.10.2, Linux), sans agent : écriture
hors du dossier et connexion à un service local refusées ; `/tmp` et `TMPDIR` admis par défaut, refusés
avec les deux clés d'exclusion ; lecture d'un fichier hors du dossier admise. Limites : aucun geste n'est
intercepté pendant l'exécution ; l'agent peut lire des fichiers hors du worktree, secrets compris, et ce
qu'il lit part chez le fournisseur du modèle ; les outils que Codex exécute hors du bac à sable (serveurs
MCP, plugins) ne sont pas couverts, ce qui n'est pas éprouvé, et l'essai les désactive ; aucun contrôle
d'intention ni parité des gardes n'est prouvé. À construire avant l'essai : le lanceur isolé, `codex_trial_probe.py` avec refus vérifié d'une connexion au serveur témoin
et d'une écriture hors worktree, les contrôles de diff, et `tests/test_codex_trial.py` couvrant arrêt
fermé, absence de publication en échec et publication réservée au script. Critères : la sonde confirme
les deux refus et l'écriture dans le worktree ; tous les tests passent ; le diff interdit empêche
commit, envoi et PR.

**Voie B, essai après chargement et vérification de gardes Codex minimaux.** Protection : contrôles
avant geste en plus du bac à sable et du diff. Limites : cela ne prouve pas la parité générale ni la
couverture de chemins non exercés. À construire avant l'essai : travail sur `plugins/forge/hooks/`
pour l'adaptateur et les traductions Codex, puis chargement vérifié et preuve réelle sous Codex pour
chaque garde suivante : `guard_coder`, refus d'une écriture hors du worktree du coder et d'un geste
réservé à l'orchestrateur (fusion, clôture de ticket), par tentatives Codex bloquées ; `guard_git`,
refus d'un push sur `main`, d'un push forcé et d'une fusion hors règles, par tentatives Codex bloquées
(ce garde n'empêche pas d'ouvrir une PR) ; `guard_infra`, refus d'une commande d'infrastructure, par tentative Codex
bloquée ; `guard_pause`, refus d'un lancement quand `.claude/PAUSED` existe, par sonde de lancement ;
`guard_coder_model`, refus d'un modèle non admis, par sonde de lancement (sa règle actuelle nomme les
modèles de Claude Code, à réécrire) ; `guard_agent_clock`, refus d'un appel après la limite configurée,
par sonde d'horloge sous Codex (il ne compte aujourd'hui que pour un agent identifié par `agent_id`) ;
`after_write`, exécution
des contrôles de format, lint et prose après écriture, par sonde d'écriture Codex. Chaque preuve
consigne l'événement Codex transmis, la décision de refus ou l'effet attendu, et le résultat ; une
fixture Claude seule ne suffit pas. Critères : chaque sonde démontre la couverture et le refus attendu
sous Codex ; toute garde absente, illisible ou non refusante arrête avant l'essai ; le contrôle de
diff et la publication par le script restent requis.

**Recommandation.** Je recommande la voie A pour obtenir un essai borné sans prétendre à la parité.
Le sandbox, les contrôles de diff et la publication contrôlée donnent des preuves directes, tandis
que la voie B dépend d'un chantier d'adaptateur et de hooks avant le premier essai.

## 21. Questions pour les entretiens

Sans objet : le point à trancher par l'humain est formulé en section 20 ; aucun entretien métier
supplémentaire n'est nécessaire pour EXI-15.

## 22. Glossaire

| Terme | Définition |
|---|---|
| Bac à sable | Limite posée par Codex sur les commandes de l'agent ; ce qu'elle refuse dépend de son réglage (section 20). |
| Diff | Ensemble des changements du worktree par rapport à sa base. |
| PR en brouillon | Demande de fusion ouverte pour revue, non fusionnée automatiquement. |
| Worktree | Arbre de travail Git isolé pour une branche. |
