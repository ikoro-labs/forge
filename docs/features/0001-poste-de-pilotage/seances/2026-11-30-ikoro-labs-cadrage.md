---
feature: F-0001
seance: 2026-11-30-ikoro-labs-cadrage
participants: ikoro-labs (humain de la clé `accepting-human`, décision relayée), session de cadrage
sujet: portée, sûreté, premier incrément et mesure du lien page-usine
type: session
description: "La séance distingue les six décisions humaines des propositions de sûreté, de mesure et d'intégration du cadrage F-0001."
tags: [cadrage, decisions, poste-de-pilotage, surete]
---

# Séance du 2026-11-30 : lien entre le poste de pilotage et l'usine

Écrite au cadrage à partir de la décision relayée et des sources versionnées. La décision humaine est résumée, jamais citée.

## Sources apportées

| Source | Où | Empreinte | Ce qui en est retenu |
|---|---|---|---|
| Décision et observations reçues pour ce cadrage | hors dépôt : consigne du poste, observations non reproductibles depuis le clone | SHA-256 `a49d3fd3426e5d10` | lien bidirectionnel, premier résultat d'acceptation, contraintes de versionnement et de sécurité, mesures du 2026-11-30 ; ne pas reprendre les formulations d'origine |
| Idée F-0001 | `docs/features/0001-poste-de-pilotage/idee.md` | versionnée à `9432278` | cinq flux de lecture à conserver ; la lecture seule initiale est révisée par la décision reçue |
| Spécification F-0003 | `docs/features/0003-usine-autonome/spec.md`, §§16-17, critères A1-A8, A17-A23, A89 et C01-C03 | versionnée à `9432278` | protection `human-collections`, identité d'application des agents, preuve conditionnelle par `merge-grant`, répartiteur et limites de couverture |
| Cadrages F-0004 et idée F-0006 | `docs/features/0004-plugins-agnostiques/cadrage.md`, `docs/features/0006-usine-modulaire/idee.md` | versionnés à `9432278` | contrat d'orchestration neutre par fournisseur ; F-0006 doit réutiliser le lien |

## Tours

### Tour 1

**Q1. Quelle portée et quelle preuve rendent le poste utile sans session ni seconde voie d'exécution ?** Recommandation : relier page et usine dans les deux sens, conserver les cinq flux de lecture, démarrer par une acceptation cliquée écrite au dépôt. Comme propositions de sûreté, prévoir une règle déterministe, un journal, une protection contre le rejeu et un garde F-0003 en vigueur avant toute action ; comme proposition d'intégration, garder un contrat indépendant de l'hébergement et le répartiteur existant.
Réponse de l'humain de la clé `accepting-human`, relayée par sa session de pilotage : les décisions humaines 1 à 5 sont retenues : lien bidirectionnel, première acceptation écrite au dépôt, répartition des dépôts, chemin unique vers les modèles et absence de pièce latérale. La priorité de temps et de jetons et l'intervalle de rafraîchissement de 5 à 15 minutes constituent la décision 6. La liste fermée, l'absence de commande libre, signature, secret ou paiement, la transcription sans modèle, la vérification déterministe, le journal, l'anti-rejeu et l'absence de droit de fusion nouveau sont des propositions ou conditions de sûreté du cadrage, non des décisions attribuées à l'humain. La reprise par F-0006 est aussi une proposition du cadrage.

**Q2. Quelle preuve de clic peut-on réutiliser, et où s'arrête-t-elle ?** Proposition de sûreté : reprendre les préconditions de F-0003 sans les présenter comme une garantie universelle : déclaration de page/collection par `human-collections`, blocage par `guard_human_data`, identité d'application distincte pour les agents, et vérification associée à un SHA précis. Refuser toute exécution si une précondition manque.
Réponse de la séance : le cadrage retient ces conditions comme porte obligatoire. Le garde ne couvre que l'outil de base de page et les pages/collections déclarées ; le clic de `merge_grant` couvre une preuve pour une PR et sa tête identifiée. Les autres canaux d'écriture, fournisseurs et sessions hors projet déclaré ne sont pas établis comme couverts. La spec doit définir comment transposer cette preuve à une acceptation sans étendre le garde ni le droit de fusion.

**Q3. Quelles cibles de service et quelles dates d'arrêt proposer ?** Recommandation : proposer une prise en charge p95 en une minute, résultat p95 en cinq minutes pour l'acceptation déterministe, rafraîchissement des états toutes les 5 à 15 minutes, et zéro jeton sur 24 heures à file vide ; soumettre les cibles à confirmation à l'acceptation du cadrage. Échelonner la preuve des dépendances, l'essai synthétique et la mesure avant extension.
Réponse de la séance : les cibles p95 d'une et cinq minutes sont des propositions du cadrage ; seul l'intervalle de rafraîchissement de 5 à 15 minutes relève de la décision humaine 6. Les dates d'arrêt proposées sont les 11, 18 et 23 décembre.

## Décidé

| Décision | Par | Va dans |
|---|---|---|
| 1. Lien bidirectionnel sur tous les projets suivis, quel que soit le fournisseur, sans session ; cinq flux conservés | Humain de la clé `accepting-human`, décision relayée | cadrage §§1-2 |
| 2. Première action : acceptation cliquée écrite dans le dépôt sans session | Humain de la clé `accepting-human`, décision relayée | cadrage §§1-2 |
| 3. Page dans Shipyard privé et liaison dans forge public sans donnée de projet | Humain de la clé `accepting-human`, décision relayée | cadrage §2 |
| 4. F-0004 garde l'unique chemin modèle et remplace la file provisoire ; F-0001 n'en crée pas de second | Humain de la clé `accepting-human`, décision relayée | cadrage §§1-2 |
| 5. Aucune pièce latérale ajoutée avant livraison | Humain de la clé `accepting-human`, décision relayée | cadrage §2 |
| 6. Priorité au temps et aux jetons ; rafraîchissement périodique dans l'intervalle de 5 à 15 minutes | Humain de la clé `accepting-human`, décision relayée | cadrage §§2, 4 |
| Vérification déterministe, journal, anti-rejeu, absence de droit de fusion nouveau, liste fermée, protection préalable, indépendance de l'hébergement et reprise par F-0006 | Propositions ou conditions de sûreté du cadrage | cadrage §§2, 5-6 ; détails dans la spec |

## Resté ouvert

Aucun point ouvert n'est réservé à l'humain dans cette séance. Les détails du schéma, de l'idempotence, de la preuve d'auteur, du résultat, du journal et de la validation des dépendances sont du ressort de la spec ; les cibles proposées sont soumises avec le cadrage à l'acceptation prévue par la chaîne.
