---
feature: F-0004
seance: 2026-11-30-ikoro-labs-spec
auteur: ikoro-labs
participants: ikoro-labs (réponses relayées par la session de pilotage), session de spec
sujet: gardes, outils visés et équivalents de modèles
type: session
---

# Séance du 2026-11-30 : réponses sur la spec

Consignation des réponses déjà recueillies, depuis la note de pilotage ; aucune nouvelle question
posée ici. Cette séance amende les conclusions de `2026-11-28-ikoro-labs-cadrage.md`, notamment Q4 et Q10,
sans réécrire cette séance ni les lignes historiques du cadrage. Les recommandations ci-dessous situent les choix, sans prétendre précéder les réponses.

## Sources apportées

| Source | Où | Empreinte | Ce qui en est retenu |
|---|---|---|---|
| Réponses et faits vérifiés du 2026-11-30 | hors dépôt : note de pilotage `reponses.md`, seule source nouvelle | sha256 `a6254b740ac000bd142fb6fc8cd9eb85bf96faab46e491d6ba4e629c08e391f5` | Trois réponses, modèles proposés, limites Kimi et voisinage #402 / PR #467 |
| Modèle et effort des rôles | `plugins/forge/agents/*.md` | sans objet : fichiers du dépôt | Sept en-têtes, escalade et synchronisation du coder |

## Tours

### Tour 1

**Q1. Quel niveau de garde ?** Recommandation de la spec précédente : voie A sans gardes.
Réponse de ikoro-labs, rapportée : les protections sont requises, et codées par Codex.
La voie sans gardes est écartée.

**Q2. Quels outils couvrir ?** Proposition pour l'ordre : Codex puis Kimi, le reste inchangé.
Réponse de ikoro-labs, rapportée : ne pas traiter le seul cas Codex, mais trois cas, Claude (déjà
en place), Codex et Kimi. L'accès Kimi n'est pas encore pris.
L'ordre Codex puis Kimi est un défaut proposé par la session, ouvert O-P1 ; l'humain ne l'a pas fixé.

**Q3. Quels modèles par rôle ?** Proposition : niveaux fort, courant et léger, remplaçables par projet.
Réponse de ikoro-labs, rapportée : prendre chez les autres outils les équivalents des modèles de
Claude, que la session peut proposer, et les brancher.
La table proposée des notes est reprise dans la spec ; elle révise Q10.

### Tour 2 (2026-12-01) : décisions des agents

L'humain a demandé le 2026-12-01 que cette session accepte le cadrage puis la spec sous la clé
`agent-autonomy`, après que les agents décideurs ont tranché les points ouverts. Verdicts rendus à la
tête `b6ce644`, résumés sur #395, commentaire 7296553670 ; texte complet reporté dans la spec.

| Question | Décideur | `MATRIX_CELL` | Décision | Veto |
|---|---|---|---|---|
| O-P1, ordre et borne | `forge:product-owner` | P2, P3 | Codex puis Kimi, un ticket désigné par outil jusqu'à la PR en brouillon ; spec §4 | non |
| O-D1, périmètre et ordre | `forge:product-owner` | P2, P1 | U1 à U6, essai Codex indépendant de U5, U6 et Kimi ; spec §11 | non |
| O-T1, protections et dépendance | `forge:staff-engineer` | T5 | Critères adoptés et précisés ; spec §7 | non |
| O-T2, modèles et sorties | `forge:staff-engineer` | T4 | Table, clé `adapter-model`, états et erreurs adoptés ; spec §6 et §16 | non |
| O-D1, découpage | `forge:staff-engineer` | T6, T9 | Douze tickets publiés sans design et sans `ready-for-agent` ; spec §11 | oui, `needs-your-attention` |
| Passages historiques « sans gardes » | `forge:staff-engineer` | T9 | Une ligne ajoutée au cadrage §9 : rien sans gardes, aucun outil ni lot ; lignes historiques conservées | oui, `needs-your-attention` |

Corrections de rédaction demandées par `forge:product-owner` (P1) et appliquées : date Codex gardée,
suspension du seul cas Codex, U6 qui n'attend plus Kimi, accès Codex nommé pour U5, ordre des
arbitrages avant l'acceptation, A8 et A10 parmi les critères avant ticket réel.

Limite signalée par le décideur : T9 vise deux textes acceptés ; ici le cadrage accepté sur `main` et
la réponse humaine, l'amendement étant alors en revue.

### Faits relayés, non vérifiés à nouveau

- Codex 0.163.0-alpha.10.2 propose notamment gpt-6-astra, gpt-6.1-sol et gpt-6-luna ; la page des
  modèles cite aussi gpt-6.2-astra et gpt-6.2-sol, absents de cette offre installée.
- Kimi Code 2.5.0 est installé et n'a jamais été lancé pour ce travail. Les modèles proposés dans
  les notes sont k3.1-pro, k3-256k et kimi-for-coding ; `medium` devient `high`.
- Selon les pages Kimi citées dans la spec, un hook refuse par code 2 ou JSON `deny` ; autre code,
  plantage et dépassement du délai laissent passer. Aucun bac à sable système, aucune identité de
  sous-agent et aucun fichier de hooks par projet n'y sont documentés. Le déclenchement des hooks
  sous `kimi -p` n'est pas documenté. Ces absences ne valent pas preuve d'impossibilité.
- #395, commentaire 7281702803 : attente de F-0003 levée pour toute la feature ; il recommande que qui
  change les gardes porte aussi #402 / PR #467, ouverte, qui touche `plugins/forge/hooks/`.

## Demandé, proposé, relayé

| Élément | Origine exacte | Suite |
|---|---|---|
| Protections obligatoires, codées par Codex ; voie sans gardes écartée | Réponse humaine 1 | Spec §4 et §7 ; futurs tickets de protections attribués à Codex |
| Cas Claude, Codex et Kimi | Réponse humaine 2 | Cadrage §9, EXI-15/16 ; accès Kimi : prérequis matériel manquant |
| Proposer et brancher les équivalents | Réponse humaine 3 | EXI-17 ; table des notes reprise comme défaut proposé par la session |
| Codex puis Kimi, mêmes critères, ticket unique, PR brouillon | Défaut proposé par la session | O-P1 pour ordre/borne, O-T1 pour critères |
| Protections cumulées, droits du lanceur, gel et rejeu | Défaut proposé par la session | O-T1 ; aucun choix détaillé attribué à l'humain |
| Attente de F-0003 levée | Fait relayé par `reponses.md`, #395 commentaire 7281702803 | Amendement daté, sans modifier Q4 historique |
| Porter #402 / PR #467 avec les hooks | Recommandation relayée, défaut proposé par la session | O-T1 ; pas de dépendance décidée ici |

## Vérification des deux relectures

Rapports hors dépôt : `rapport-technique.md`, `rapport-produit.md`, même dossier que `reponses.md`.
Vérifications locales avant correction ; aucune consultation, sonde d'agent ou décision nouvelle.

| Constat vérifié | Preuve locale | Correction |
|---|---|---|
| Publication insuffisamment séparée | `guard_coder.py:75` ne refuse pas création de PR ; `:282` ne refuse que commit global, `:290` propose le push ordinaire | A4/C06 : droits au lanceur, quatre sondes séparées |
| Gardes internes modifiables | `guard_coder.py:440` borne seulement le chemin au worktree | A2/C02 : gardes, configurations et scripts de confiance hors écritures, altération temporaire sondée |
| Diff et fin de processus incomplets | `bounded_run.py:175` tue les restants ; ancienne A3 sans inventaire ni gel | A3/§7 : descendants arrêtés, non suivis, suppressions, renommages, concurrence, arbre immuable publié tel quel |
| `after_write` insuffisant avant publication | `after_write.py:6,26,216` laisse l'écriture et ignore shell/sans `file_path` ; `hooks/hooks.json:173` filtre `Edit/Write/MultiEdit` | A10/C03 : rejeu sur tous fichiers livrés ; tests shell et multifichier rouges |
| Verrou seulement vérifié | `dispatch.py:613` appelle `claim` ; `agent_lock.py:152` utilise `O_EXCL` | A1/C01/C07 : acquisition atomique commune, maintien, reprise et libération contrôlées |
| Racine de pause ambiguë | `usine.py:99`, `guard_pause.py:32` : variable Claude sinon `cwd` | §7 : checkout principal commun, sonde depuis worktree |
| Windows surpromis ; Claude absent des critères | `.github/workflows/tests.yml:31` : Windows manuel ; ancienne table A1-A8 sans preuve Claude | Cadrage annoté ; A9 dès cet incrément, Windows exécuté manuellement ou déclaré non exécuté |
| Construction par Codex perdue | Réponse 1 présente ici, absente de l'ancien déroulé | EXI-15, A2 et §7 imposent Codex pour coder les protections |
| Demandes humaines surinterprétées | Trois réponses sans ordre, borne ni détail des critères | Séparation ci-dessus ; prérequis d'accès distingué |
| Arbitrages sans décideur consigné | Protocole §5 ; aucune trace de verdict pour les choix nouveaux | O-P1/O-T1/O-T2/O-D1, décideur attendu, question et recommandation ; aucun verdict inventé |
| Réglages et sorties indéfinis | Ancienne spec §6 renvoie priorité à l'implémentation ; §16 ne nomme pas les états | Contrats proposés §6/§16, soumis à O-T2 |
| Traçabilité partielle | Ancienne spec §3 ne relie que EXI-15 à EXI-17 | §3 relie transverses et preuves, autres identifiants explicitement différés |
| Q14 supprimée, autres décisions réécrites | `git diff origin/main` ; séance du 28, tour 2 : abonnement sans clé d'API | Historique du cadrage rétabli, mises à jour séparées au §9 |
| Découpage absent | Ancienne spec §11 : lot unique ; cadrage §5 demande nombre de PR `hooks.json` ; rôle product-owner : trois PR au plus | §11 : six unités et dépendances, huit PR dont deux `hooks.json`, estimation ouverte O-D1 |
| Acceptations manquantes | Statuts en revue ; protocole chaîne et §6 | Faire accepter cadrage amendé, puis spec avant tickets ; aucune acceptation rétablie artificiellement |

Constats écartés : aucun, les quinze constats sont confirmés localement. Les numéros de lignes
ci-dessus désignent le code relu, pas une exécution. État distant des issues/PR, fraîcheur
d'`origin/main`, pages externes, disponibilité future et protections effectives non revérifiés.

## Resté ouvert

Aucun point ouvert depuis le tour 2 (spec §20). L'accès Kimi et les preuves propres à chaque outil
restent à obtenir ; les gestes réservés à l'humain sont nommés en spec §7, précision 11.

## Tests de cette correction

238 tests documentaires sous `tests/`, réussis sous Linux via `unittest` et `bounded_run.py` :
les cinq modules `*_docs.py`, `test_templates`, `test_plugin_content`, `test_source_ids`,
`test_feature_guide`, `test_ci_windows_freeze`. `pytest` absent, aucune installation.
Aucune sonde Codex/Kimi, aucune exécution Windows, aucun résultat de CI distante revendiqué.
