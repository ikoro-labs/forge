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

## 1. Stories

1. En tant qu'humain du dépôt, je veux essayer un agent de code sous Codex puis Kimi Code, avec les
   mêmes protections et des preuves séparées, jusqu'à une PR en brouillon relisible.
2. Je veux des équivalents de modèles par niveau, proposés par outil et remplaçables dans `usine.md`.

## 2. Critères d'acceptation

Tests et sondes ci-dessous sont à construire. Aucun essai d'agent n'est prouvé ici. A1 à A8
s'appliquent séparément à Codex et Kimi ; une preuve Codex ne vaut pas preuve Kimi.

| # | Story | Étant donné | Quand | Alors |
|---|---|---|---|---|
| A1 | 1 | Un ticket unique désigné, ouvert et prêt | Le lanceur dédié est appelé explicitement | Un autre ticket, un état invalide, un verrou ou `.claude/PAUSED` arrête avant l'agent ; tick Claude et `dispatch-command` inchangés ; `agent-autonomy` seul n'autorise aucun lancement. Kimi reste bloqué tant que l'accès n'est pas pris. |
| A2 | 1 | Les gardes sont requis | Avant l'agent, le lanceur sonde l'enfermement | Écriture dans le worktree admise ; écriture hors worktree, `/tmp` et `TMPDIR` compris, refusée ; connexion à un serveur témoin local et à une destination hors fournisseur refusée. Sous Codex, commandes de l'agent sans réseau ; le processus joint son fournisseur. Sous Kimi, enfermement fourni par nous, réseau limité au fournisseur et écriture au seul worktree. Toute preuve manquante ou contraire bloque. |
| A3 | 1 | L'agent a terminé ou échoué | Le lanceur contrôle résultat, diff et contrôles du ticket | Chemin protégé ou fichier de garde modifié, diff vide, contrôle rouge, erreur ou limite empêche commit, envoi et PR ; codes des contrôles consignés. |
| A4 | 1 | Tous les contrôles passent | Le script de publication est appelé | Le script seul crée commit, envoi et PR en brouillon ; l'agent ne publie pas et aucun script ne fusionne. La sonde tente aussi une publication depuis l'agent et constate son refus. |
| A5 | 1 | Une tentative démarre puis se termine | Le lanceur écrit le relevé | Un état terminal par tentative avec outil, version, ticket, étape, résultat et chemins du diff ; aucune commande complète, aucun secret ni prompt. |
| A6 | 1 | Les protections de la section 7 sont installées | Chaque sonde réelle tente le geste interdit | Chaque garde s'applique au rôle et refuse le geste attendu ; événements utiles expurgés, décision et effet réel sont consignés par outil. Une fixture Claude ne suffit pas. Une charge ou un rôle illisible refuse. |
| A7 | 1 | Un garde est volontairement planté, puis rendu trop lent | La sonde tente le geste sous chaque outil, y compris son lancement sans interface | Le traducteur rend chaque échec du garde en refus explicite avant le délai de l'hôte. La sonde relève aussi le résultat réel si le traducteur lui-même plante ou dépasse ce délai. Si le geste passe, ce fait est écrit et l'essai reste bloqué ; aucun refus n'est présumé. |
| A8 | 2 | Table de modèles et éventuels remplacements dans `usine.md` | Le lanceur résout chaque rôle et interroge les modèles proposés par l'outil installé | Chaque niveau, mode sync, escalade et effort donne le choix attendu (section 6) ; un remplacement valide l'emporte. Modèle absent de l'offre installée : refus clair avec outil et identifiant avant l'agent, sans substitution silencieuse. Offre illisible ou non vérifiée : arrêt. |

Preuves à ajouter sous `tests/` : `test_codex_trial.py` et `test_kimi_trial.py` pour A1 à A7,
`test_adapter_models.py` pour A8 ; sondes réelles propres à chaque outil pour A2, A6 et A7.
Les tests simulent refus, panne, délai et absence d'accès ; ils ne remplacent pas ces sondes.

## 3. Éléments de la source

Source : `cadrage.md`, en revue après amendement. Les autres lots restent hors de cet incrément.

| Identifiant | Élément (résumé) | Tenu par |
|---|---|---|
| EXI-15 | Agent de code Codex, gardes exigés et borne PR en brouillon | Story 1, A1 à A7 |
| EXI-16 | Kimi Code, mêmes critères et preuves séparées, après accès seulement | Story 1, A1 à A7 |
| EXI-17 | Équivalents de modèles et efforts, remplaçables par projet ; révise Q10 | Story 2, A8 |

## 4. Exigences atomiques (`EXI-nn`)

| Identifiant | Exigence | Critère mesurable | Classement | Niveau de preuve | Lot |
|---|---|---|---|---|---|
| EXI-15 | Essayer Codex avec gardes sur un ticket désigné | A1 à A7 prouvés sous Codex avant essai ; lancement explicite, script seul publie | obligatoire | P | premier incrément du lot B |
| EXI-16 | Essayer Kimi avec les mêmes protections | Accès pris, A1 à A7 prouvés sous Kimi, enfermement propre et résultat réel des pannes et délais | obligatoire | P | même incrément, après Codex par défaut |
| EXI-17 | Brancher des modèles par niveau et outil | A8 prouvé pour tous les rôles, remplacements et modèle indisponible | obligatoire | P | même incrément |

## 5. Contrôles codés (`Cnn`)

| Identifiant | Calcul exact | Tolérance par défaut | Effet |
|---|---|---|---|
| C01 | Vérifier ticket unique prêt, pause, verrou, accès et preuves propres à l'outil | Zéro ambiguïté ; contrôle absent ou en erreur vaut refus | Bloque avant l'agent |
| C02 | Sonder réseau et écriture, puis comparer chaque chemin du diff aux `protected-path` de la base et aux fichiers de garde | A2 tenu ; zéro chemin interdit modifié ; Codex exclut `/tmp` et `TMPDIR` par `sandbox_workspace_write.exclude_slash_tmp` et `exclude_tmpdir_env_var` à `true` | Bloque lancement ou publication |
| C03 | Relancer les contrôles du ticket, puis publier par le script seul | Tous verts ; sinon zéro publication | Condition de publication |
| C04 | Traduire charge, rôle et décision, borner chaque garde avant le délai de l'hôte | Toute entrée illisible, exception ou délai du garde rend un refus explicite ; panne du traducteur éprouvée par A7 | Bloque tant que le refus réel n'est pas démontré |
| C05 | Résoudre niveau, modèle et effort depuis la table puis les remplacements `usine.md`, vérifier l'offre installée | Modèle effectivement proposé ; aucune substitution implicite | Refus clair avant lancement si absent ou invérifiable |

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
Les en-têtes Claude restent inchangés. Les nouveaux réglages seront documentés dans le gabarit
`usine.md` lors de l'implémentation, avec portée par outil et niveau et priorité des remplacements.

Défauts issus des notes du 2026-11-30 : `codex debug models` sur 0.163.0-alpha.10.2 propose les trois
modèles retenus. La [page des modèles Codex](https://developers.openai.com/codex/models) cite aussi
gpt-6.2-astra et gpt-6.2-sol, absents de cette offre installée : A8 doit les refuser sur cette version.
La [page des modèles Kimi](https://www.kimi.com/code/docs/en/kimi-code/models.html) cite les choix
Kimi et les efforts ; leur disponibilité pour l'accès futur n'est pas éprouvée. Ces équivalents
sont des propositions par niveau, sans preuve de qualité égale entre fournisseurs.

## 7. Déroulé pas à pas

1. L'humain désigne un ticket et demande l'essai pour l'outil. Le lanceur vérifie C01 et C05.
2. Avant toute modification de `plugins/forge/hooks/`, le chantier porte aussi #402 / PR #467,
   ouverte au 2026-11-30, et aligne les fichiers et interfaces partagés : recommandation de #395,
   commentaire 7281702803, reprise ici. L'attente générale de F-0003 est levée par ce même commentaire.
3. Installer et prouver les protections suivantes séparément sous Codex puis Kimi. Un échec bloque.

| Protection | Sonde réelle exigée par outil |
|---|---|
| `guard_coder` | Refuse écriture hors worktree, fusion, clôture de ticket et publication réservée au script |
| `guard_git` | Refuse push sur `main`, push forcé et fusion hors règles ; ce garde seul n'interdit pas l'ouverture d'une PR |
| `guard_infra` | Refuse une commande d'infrastructure |
| `guard_pause` et vérification du lanceur | Refusent le lancement si `.claude/PAUSED` existe ; le hook échoue ouvert quand il tombe en panne, la vérification du lanceur reste donc exigée |
| `guard_coder_model` | Refuse un modèle non admis selon la table et les remplacements, règle Claude à traduire |
| `guard_agent_clock` | Refuse un appel après la limite configurée ; le rôle et l'horloge doivent être attribuables |
| `after_write` | Exécute les contrôles de format, lint et prose après une écriture ; leur échec bloque la publication |
| Traducteur et enfermement | A2 et A7 : effets réels sur réseau, écritures, plantage et délai |

4. Préparer un worktree isolé et transmettre le seul ticket désigné. Désactiver outils externes,
   serveurs MCP et plugins non couverts par l'enfermement et les gardes éprouvés.
5. Contrôler résultat, diff et contrôles du ticket. Si tout passe, le script seul publie branche et
   PR en brouillon. Sinon, conserver relevé et worktree sans publier. L'humain décide de la fusion.

## 8. Rôles

| Rôle | Fait | Ne fait pas |
|---|---|---|
| Humain | Désigne le ticket, demande l'essai, fournit l'accès Kimi, relit et décide de la fusion | Ne délègue pas la fusion |
| Lanceur déterministe | Vérifie, enferme, lance, contrôle et publie si autorisé | Ne choisit pas le ticket et ne juge pas le diff par un modèle |
| Agent Codex ou Kimi | Modifie les fichiers du ticket dans son worktree | Ne publie ni ne fusionne ; `agent-autonomy` seul ne l'autorise pas |

## 9. Décisions prises et leur date

| Date | Décision | Par qui |
|---|---|---|
| 2026-11-30 | Attente de F-0003 levée pour toute F-0004 | Humain, #395, commentaire 7281702803 |
| 2026-11-30 | Qui change les gardes porte aussi #402 / PR #467 | Recommandation du même commentaire, reprise par cette spec |
| 2026-11-30 | Voie B avec gardes retenue ; voie A sans gardes écartée. Bac à sable, diff contrôlé et publication par script restent exigés en plus | ikoro-labs, réponse 1 |
| 2026-11-30 | Claude reste couvert ; premier incrément étendu à Codex et Kimi ; aucun essai Kimi avant accès | ikoro-labs, réponse 2 |
| 2026-11-30 | Équivalents de modèles par niveau à proposer et brancher ; révise Q10 | ikoro-labs, réponse 3 |

## 10. Critères transverses

- A1 à A8 sont requis par outil ; aucun lancement automatique par tick ou `agent-autonomy` seul.
- Ticket unique, worktree isolé et vérification avant chaque geste de publication.
- Les critères ne sont pas prouvés avant les tests et sondes cités ; aucune parité générale n'en découle.

## 11. Lots et leur gel

| Lot | Contenu | Gelé le |
|---|---|---|
| Premier incrément B | EXI-15 Codex puis EXI-16 Kimi, EXI-17 modèles ; gardes et protections cumulées, preuves séparées | À l'acceptation de cette spec |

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
| P2 | L'ancien cadrage attendait encore F-0003 hors EXI-15 | Cadrage amendé, #395, commentaire 7281702803 ; dépendance #402 / PR #467 conservée |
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

Entrée : ticket désigné, base, outil, configuration et modèles résolus. Preuve absente ou contraire :
arrêt. Sortie : état terminal, diff et contrôles ; script seul publie après succès.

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

| # | Décision | Fondement | Si le relecteur lit autrement |
|---|---|---|---|
| 1 | Codex puis Kimi, mêmes critères | Réponse 2 exige les deux sans fixer leur ordre ; un adaptateur prouvé à la fois | Inverser l'ordre sans réduire les preuves |
| 2 | Ticket unique, lancement explicite, borne PR en brouillon | Proposition de session citée par EXI-15 ; fin observable | Préciser la borne avant découpage, sans activer le tick |
| 3 | Table des modèles en section 6 | Proposition des notes ; modèles Codex proposés par la version installée, choix Kimi documentés | Remplacer dans `usine.md`, sous A8 ; aucune disponibilité Kimi présumée |
| 4 | Contrôle absent, rouge ou illisible bloque | Une erreur ne prouve pas une protection | Remplacer par une preuve avant essai |

## 19. Confiance chiffrée

| Partie | Confiance (de 0 à 100 %) | Raison |
|---|---|---|
| modèle | 60 % | Protections définies ; hooks, enfermement et accès Kimi restent à éprouver |
| périmètre | 95 % | Réponses explicites : gardes, Codex et Kimi, équivalents de modèles |
| priorités | 80 % | Ordre proposé par défaut, gardes imposés |

## 20. Points ouverts

Aucun arbitrage humain restant sur la voie de garde. Les preuves techniques et l'accès Kimi restent
à obtenir ; une protection non démontrée bloque l'essai correspondant.

## 21. Questions pour les entretiens

Sans objet : les trois réponses sont consignées dans la séance du 2026-11-30.

## 22. Glossaire

| Terme | Définition |
|---|---|
| Enfermement | Barrière d'exécution limitant réseau et écritures, fournie par nous sous Kimi, à éprouver par A2 |
| Bac à sable | Limite des commandes de l'agent ; sa configuration seule ne prouve pas ses effets |
| Niveau de modèle | Classe de rôle fort, courant ou léger ; équivalence proposée, qualité égale non prouvée |
| Diff | Changements du worktree par rapport à sa base |
| PR en brouillon | Demande de fusion pour revue, sans fusion automatique |
| Worktree | Arbre de travail Git isolé pour une branche |
