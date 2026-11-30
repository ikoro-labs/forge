---
feature: F-0001
document: cadrage
statut: en-revue
taille: L
destinataires: humain de la clé `accepting-human` ; forge:qc relit
contexte: forge (liaison et répartiteur) ; Shipyard (page dans son dépôt privé) ; touchés : `guard_human_data`, preuve de clic et `merge_grant`, `dispatch.py`, contrat de demande et résultat, projets suivis
base: 9432278
date: 2026-11-30
type: framing
description: "Le cadrage relie la page de pilotage à l'usine dans les deux sens et fixe une première acceptation écrite au dépôt sans session."
tags: [poste-de-pilotage, usine, acceptation, repartiteur]
---

# F-0001 : cadrage

F-0001 relie dans les deux sens la page de pilotage et l'usine : les clics déclenchent des actions à liste fermée sur les projets suivis, et la page en montre le résultat. Elle prouve d'abord qu'une acceptation cliquée est transcrite dans le dépôt sans session, par une règle déterministe et avec une trace vérifiable.

## 1. Problème

**Qui souffre, de quoi.** L'humain qui pilote plusieurs projets doit encore utiliser une session pour connaître leur état ou agir. Les observations faites sur le poste de pilotage le 2026-11-30 indiquent que les pièces de liaison ne sont pas versionnées dans les deux dépôts concernés, à l'exception de `plugins/forge/scripts/dispatch.py` dans forge. Quatre gestes réels seulement ont été observés sur la page les 28 et 29 novembre. Leur état affiché changeait en quatre à huit minutes. Une acceptation affichée comme faite le 29 novembre pour le cadrage d'une autre feature n'était pas inscrite au dépôt le lendemain. Sur les 24 heures observées, 96 passes périodiques ont consommé environ 180,7 millions de jetons, avec une médiane de 1,9 million et 271 secondes par passe ; deux passes avaient une demande à traiter. Ces constats viennent du poste de l'opérateur et ne sont pas reproductibles depuis le dépôt. La lecture de la base dépend aujourd'hui d'un outil Claude Code ; aucun autre canal de lecture n'a été vérifié, et aucun moyen vérifié ne réveille le poste sur un clic.

**Pourquoi pas plus simple.** Une page qui ne fait que lire ne peut pas exécuter une acceptation. Un lien direct de la page vers un modèle ou un second répartiteur dupliquerait la file de travail provisoire, créerait une deuxième voie vers les modèles et ne garantirait pas la même preuve quel que soit l'hébergement ou le fournisseur. Le plus simple qui suffit est un contrat versionné de demande et de résultat, consommé par le répartiteur existant et appliqué par une liaison déterministe. Le répartiteur garde un seul chemin vers les modèles ; F-0004 y branche un autre fournisseur et remplace la file provisoire. L'acceptation elle-même n'appelle aucun modèle.

**Le cas d'usage unique.** Sur un projet suivi, l'humain clique pour accepter le cadrage affiché. La page envoie une demande identifiée au répartiteur. Celui-ci la prend en charge, vérifie par code déterministe l'auteur du clic, l'empreinte du document, l'ascendance du commit vis-à-vis de la branche par défaut et l'absence de changement du document, puis inscrit l'acceptation dans le dépôt avec un journal empêchant le rejeu. La page reçoit et affiche le résultat. Aucun agent ne décide si l'acceptation est valable et aucune session n'est ouverte.

## 2. Périmètre

Les cinq flux de lecture de l'idée restent dans F-0001 et sont reliés aux actions et résultats. Le code de la page va dans le dépôt privé Shipyard ; la liaison va dans forge, public et sans donnée de projet. Le contrat de demande et de résultat ne dépend ni de l'hébergement de la page ni du fournisseur d'agent. Il n'ajoute aucune feature et n'ouvre aucune nouvelle voie vers les modèles.

| Exigence | Contenu | Preuve |
|---|---|---|
| EXI-01 | Maintenir les cinq flux de lecture : `RESERVED` ouvertes, verdicts et `MATRIX_CELL`/`VETO`, refus des hooks, états de passation, versions installée et épinglée | Décision humaine 1 ; idée F-0001 pour les cinq flux |
| EXI-02 | Traiter depuis la page une liste fermée d'actions sur tous les projets suivis, sans ouvrir de session ; renvoyer un résultat corrélé à chaque demande | Décision humaine 1 pour les projets suivis et l'absence de session ; liste fermée et contrat résultat : propositions de cadrage |
| EXI-03 | Premier incrément : clic d'acceptation transcrit dans le dépôt par vérification déterministe de l'auteur, de l'empreinte du document, d'un commit ancêtre de la branche par défaut et de l'absence de changement du document ; journal et protection contre le rejeu ; aucune appréciation de modèle | Décision humaine 2 pour l'acceptation écrite au dépôt ; vérifications, journal et anti-rejeu : propositions de sûreté du cadrage |
| EXI-04 | N'exécuter aucun clic avant que `guard_human_data` protège la page et sa collection sur chaque projet concerné ; ne pas ajouter de droit de fusion ; exclure signature, secret, paiement et commande libre | Conditions de sûreté proposées ; F-0003, spécification, critères A1-A8, A17-A23, A89 et C01-C03 |
| EXI-05 | Prouver un clic par le mécanisme de F-0003 seulement sous ses conditions : `human-collections` protège la collection contre l'écriture d'un agent et l'identité d'application distingue les agents du compte humain ; la vérification prévue par `merge-grant` couvre le clic pour un SHA de PR donné et refuse un `success` si la clé ou l'identité manque | Condition de sûreté proposée ; F-0003, spécification, critères A1-A8, A17-A23, A89 et C01-C03, §§16-17 ; limites à conserver dans la spec F-0001 |
| EXI-06 | Définir un contrat versionné, neutre vis-à-vis du fournisseur et de l'hébergement, pour demande, prise en charge, état et résultat ; réutiliser le répartiteur existant, sans seconde file de travail | Décision humaine 1 pour le fournisseur quel qu'il soit, décision 4 pour l'unique chemin vers les modèles ; indépendance de l'hébergement et contrat : propositions, cohérentes avec F-0003 EXI-12 et F-0004 EXI-08 |
| EXI-07 | Rafraîchir périodiquement les états selon un intervalle de 5 à 15 minutes ; rendre visible le délai et l'état de chaque demande | Décision humaine 6 pour l'intervalle de rafraîchissement ; métriques et seuils : propositions de cadrage |
| EXI-08 | Versionner chaque pièce : page dans le dépôt Shipyard privé, liaison dans forge public sans donnée de projet | Décision humaine 3 |
| EXI-09 | F-0006 réutilise le lien pour les choix d'agents et de portes par projet, sans le redéfinir | Proposition de cadrage issue du contenu attendu et de l'idée F-0006 |

**Premier incrément, livrable seul.** La demande d'acceptation cliquée est vérifiée et inscrite au dépôt, avec résultat visible dans la page, journal et anti-rejeu. Il ne traite que cette action et n'exige pas d'appel à un modèle. Dépendances à livrer et à prouver avant son activation : F-0003 EXI-17 (`human-collections` et `guard_human_data`) et EXI-18, stories 2 et 3 (identité distincte des agents et preuve de clic). Au 2026-11-30, les tickets #400 (EXI-17) et #401 (identité, EXI-18 story 2) sont fermés ; #402 (preuve, story 3) reste ouvert dans la PR #467. Vient ensuite l'intégration au `dispatch.py` existant sans voie ni file parallèle. La vérification de F-0003 vise l'outil de base de page déclaré, et `merge_grant` vise une PR et son SHA : leur réemploi pour une demande d'acceptation devra être défini par la spec, sans étendre leur portée par supposition. Aucun clic ne s'exécute tant que ces prérequis ne sont pas établis sur chaque projet concerné.

**Lots de cette feature.** Lot 1 : premier incrément d'acceptation et contrat demande/résultat. Lot 2 : autres actions sûres de la liste fermée et couverture des cinq flux de lecture. Lot 3 : actualisation périodique, intégration complète au fournisseur raccordé par F-0004 et reprise du lien par F-0006. Ces lots ne créent pas de nouvelles features. La spec peut les réordonner si les dépendances l'imposent, sans contourner la porte de sûreté.

**Hors périmètre.** Un deuxième répartiteur, une deuxième file, un nouvel agent ou une nouvelle feature, le code de la page dans forge, les données ou identifiants des projets dans le dépôt public, tout jugement d'un modèle sur une acceptation, les signatures, secrets, paiements, commandes libres, tout nouveau droit de fusion, et toute garantie concernant des canaux d'écriture ou fournisseurs non vérifiés. Les données réelles de projets restent dans leurs dépôts et systèmes privés.

## 3. Condition d'entrée

Sans objet (clé `entry-gate` absente de `docs/agents/usine.md`). L'idée de F-0001 porte `etat: active` ; la règle d'entrée du dépôt indique que les besoins viennent des tickets de ce dépôt. La décision de portée reçue le 2026-11-30 révise la lecture seule initiale de l'idée, tout en gardant ses cinq flux de lecture.

## 4. Observabilité

Les chiffres ci-dessous sont des cibles proposées pour la spec ; l'humain de la clé `accepting-human` les confirme ou les ajuste en acceptant le cadrage. La base mesurée sur le poste n'est pas reproductible depuis le dépôt.

| Question | Réponse |
|---|---|
| Quelle métrique prouve que ça marche | Taux de demandes avec identifiant, prise en charge, décision déterministe et résultat corrélé ; délai clic-vers-prise-en-charge et clic-vers-résultat au p95 ; compte des clics rejetés, rejoués ou sans protection vérifiée ; jetons des passes périodiques avec file vide. Cibles proposées : prise en charge p95 en 1 minute au plus ; résultat p95 en 5 minutes au plus pour l'acceptation déterministe ; rafraîchissement des états toutes les 5 à 15 minutes ; zéro jeton consommé sur 24 h quand rien n'attend. |
| Quelle alerte si ça casse | Alerte si le p95 sur une fenêtre de mesure dépasse 1 minute pour la prise en charge ou 5 minutes pour le résultat déterministe, si un état n'est pas rafraîchi dans les 15 minutes, en cas de tentative sans protection/identité vérifiée, de rejeu accepté, de divergence entre résultat et dépôt, ou de consommation de jetons avec file vide. |
| Que voit-on dans une trace | Identifiant de demande, projet pseudonymisé hors du dépôt public, type d'action, empreinte avant/après, commit de base, état et horodatages de réception/prise en charge/résultat, décision et motif de refus, preuve de non-rejeu. Jamais de jeton, secret, contenu privé de page ou corps de donnée humaine. |

## 5. Risques

| Risque | Mitigation | Signal |
|---|---|---|
| Une écriture d'agent ressemble à un clic de l'humain parce qu'elle utilise son compte | Préconditionner l'exécution à `human-collections` effectif et à l'identité d'application prévue par F-0003 ; vérifier aussi l'ascendance, l'empreinte et l'état inchangé | Écriture de page par un agent, clé absente, ou résultat de clic sans preuve complète |
| Le garde de F-0003 est pris pour une protection générale | Limiter explicitement son affirmation à l'outil de base de page et aux pages/collections déclarées ; auditer par fournisseur et canal avant d'élargir | Canal d'écriture, fournisseur ou session hors projet déclaré non couvert |
| Rejeu, double clic ou modification concurrente produit une acceptation erronée | Identifiant unique, consommation atomique et idempotente, vérification du document juste avant écriture, journal append-only ; comportement fail-closed | Même demande appliquée deux fois, commit non ancêtre ou empreinte divergente |
| Un lien fragmente les modèles et les files | Un contrat partagé et le répartiteur existant ; F-0004 adapte le fournisseur et remplace la file provisoire | Deux files actives ou deux chemins d'appel modèle |
| Aucun canal vérifié ne permet aujourd'hui une prise en charge en une minute sans modèle | Éprouver un canal de réveil et de réception sans données réelles ; à défaut, appliquer le critère d'arrêt du 2026-12-23 et ne pas activer le lien tant qu'une solution respectant la cible n'est pas prouvée | p95 de prise en charge supérieur à une minute ou absence de canal vérifié |
| La lecture de la base de page ou le réveil du poste ne fonctionne pas hors de l'environnement observé | Mesurer les canaux depuis un environnement d'essai sans données réelles ; ne pas activer l'action avant que réception et protection soient prouvées | Flux manquant, réveil non reçu ou délai supérieur à la cible |
| Le dépôt public révèle des données de projet | Garder la page dans Shipyard privé et la liaison générique dans forge ; tests avec données synthétiques et revue des champs journalisés | Donnée ou identifiant de projet trouvé dans un artefact public |

## 6. Faisabilité des données

Jeu d'acceptation : pages, demandes et projets synthétiques ; dépôts d'essai sans secret ; événements de clic synthétiques pour les cas acceptés, modifiés, rejoués, non ancêtres et non protégés. En essai contrôlé, vérifier les flux avec données minimales et autorisées, puis supprimer les données d'essai selon la procédure de la spec. Pour l'exploitation, chaque projet déclare les pages et collections protégées avant activation. Forge n'en déclare aucune aujourd'hui : F-0003 précise que `guard_human_data` est sans objet sans `human-collections`. Le garde ne protège que l'outil de base de page nommé par cette clé. Il ne prouve rien sur les autres canaux d'écriture, autres fournisseurs, ni sessions hors projet déclaré ; ils restent non couverts tant qu'ils n'ont pas fait l'objet d'une preuve spécifique.

Les observations du 2026-11-30 sont issues du poste de l'opérateur et non reproductibles depuis le clone. La page est lue aujourd'hui via un outil Claude Code ; aucun autre canal de lecture et aucun moyen de réveil sur clic n'ont été vérifiés. Les données réelles, les identifiants de projets, les URL de page et les contenus humains sont exclus de forge. La source de ces mesures reste hors dépôt ; la séance en conserve seulement l'empreinte de la consigne reçue et le résumé utile.

## 7. Décisions

Seules les six décisions numérotées de la séance du 2026-11-30 sont attribuées à l'humain. Les garanties techniques, les conditions de sûreté et les autres choix de cadrage restent des propositions à préciser dans la spec.

| Date | Décision | Par | Séance |
|---|---|---|---|
| 2026-11-30 | 1. Relier la page et l'usine dans les deux sens, pour tous les projets suivis et fournisseurs d'agent, sans session ; garder les cinq flux de lecture | Humain de la clé `accepting-human`, décision relayée | `2026-11-30-ikoro-labs-cadrage.md` |
| 2026-11-30 | 2. Premier résultat : une acceptation cliquée est écrite dans le dépôt sans session | Humain de la clé `accepting-human`, décision relayée | `2026-11-30-ikoro-labs-cadrage.md` |
| 2026-11-30 | 3. Page dans le dépôt Shipyard privé ; liaison dans forge public, sans donnée de projet | Humain de la clé `accepting-human`, décision relayée | `2026-11-30-ikoro-labs-cadrage.md` |
| 2026-11-30 | 4. Un chemin vers les modèles : F-0004 raccorde un autre fournisseur et remplace la file provisoire ; F-0001 n'en crée pas un second | Humain de la clé `accepting-human`, décision relayée | `2026-11-30-ikoro-labs-cadrage.md` |
| 2026-11-30 | 5. N'ajouter aucune pièce à côté d'ici la livraison | Humain de la clé `accepting-human`, décision relayée | `2026-11-30-ikoro-labs-cadrage.md` |
| 2026-11-30 | 6. Prioriser la réduction du temps et des jetons ; le rafraîchissement périodique des états peut rester dans l'intervalle de 5 à 15 minutes | Humain de la clé `accepting-human`, décision relayée | `2026-11-30-ikoro-labs-cadrage.md` |

## 8. Critères d'arrêt

Les dates et seuils ci-dessous sont des propositions. En cas d'échec, arrêter l'activation ou réduire le lot en cours ; aucune pièce adjacente ne s'ajoute pour contourner le critère.

| Vérification | Condition de poursuite | Si non atteinte |
|---|---|---|
| 2026-12-11 : revue des dépendances F-0003 | #400 et #401 sont fermés, #402 est fermé après la PR #467 ; protection, identité et preuve de clic sont validées sur chaque projet d'essai | Ne pas activer de clic ; différer le lot 1 jusqu'à preuve complète |
| 2026-12-18 : essai du premier incrément | 20 scénarios synthétiques dont clic valide, auteur inconnu, document modifié, commit non ancêtre, double clic et clé absente ; un seul résultat correct par scénario, zéro rejeu accepté, aucun modèle appelé | Arrêter l'incrément et corriger le contrat ou la vérification ; aucun élargissement à d'autres actions |
| 2026-12-23 : mesure du lien et du coût | Sur 30 demandes d'essai : prise en charge p95 ≤ 1 min, résultat déterministe p95 ≤ 5 min ; rafraîchissement des états de 5 à 15 min ; sur 24 h à file vide : 0 jeton ; traces corrélées sans donnée réelle. Les alertes p95 sont calculées sur la même fenêtre et les mêmes seuils | Suspendre l'activation si une cible échoue ou si aucun canal vérifié n'atteint la prise en charge p95 d'une minute sans modèle ; reprendre seulement après preuve conforme |
