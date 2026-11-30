---
feature: F-0004
seance: 2026-11-30-ikoro-labs-spec
auteur: ikoro-labs
participants: ikoro-labs (réponses relayées par la session de pilotage), session de spec
sujet: gardes, outils visés et équivalents de modèles
---

# Séance du 2026-11-30 : réponses sur la spec

Consignation des réponses déjà recueillies, depuis la note de pilotage ; aucune nouvelle question
posée ici. Cette séance corrige `2026-11-28-ikoro-labs-cadrage.md`, notamment Q4 et Q10, sans la
réécrire. Les recommandations ci-dessous situent les choix, sans prétendre précéder les réponses.

## Sources apportées

| Source | Où | Empreinte | Ce qui en est retenu |
|---|---|---|---|
| Réponses et faits vérifiés du 2026-11-30 | hors dépôt : note de pilotage `reponses.md`, seule source nouvelle | sha256 `a6254b740ac000bd142fb6fc8cd9eb85bf96faab46e491d6ba4e629c08e391f5` | Trois réponses, modèles proposés, limites Kimi et voisinage #402 / PR #467 |
| Modèle et effort des rôles | `plugins/forge/agents/*.md` | sans objet : fichiers du dépôt | Sept en-têtes, escalade et synchronisation du coder |

## Tours

### Tour 1

**Q1. Quel niveau de garde ?** Recommandation de la spec précédente : voie A sans gardes.
Réponse de ikoro-labs : « Il faut les protections », à faire coder par Codex.
La voie sans gardes est écartée.

**Q2. Quels outils couvrir ?** Proposition pour l'ordre : Codex puis Kimi, le reste inchangé.
Réponse de ikoro-labs : « Je veux que tu fasses pas que le cas Codex [...] je veux que tu fasses
3 cas. Donc là, on a déjà pour Claude, on a Codex, et aussi, il faut permettre pour Kimi [...] pour
l'instant on a déjà pour Claude, fais Codex et fais Kimi. » L'accès Kimi n'est pas encore pris.
L'ordre Codex puis Kimi est une décision par défaut de la session, pas un ordre cité de l'humain.

**Q3. Quels modèles par rôle ?** Proposition : niveaux fort, courant et léger, remplaçables par projet.
Réponse de ikoro-labs : « Comme pour Claude, on prend les équivalents Sonnet chez Codex, un peu les
mêmes équivalents [...] toi tu peux proposer des équivalents, et que ces équivalents soient branchés. »
La table proposée des notes est reprise dans la spec ; elle révise Q10.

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

## Décidé

| Décision | Par | Va dans |
|---|---|---|
| Gardes exigés ; voie B retenue, voie A écartée le 2026-11-30 ; autres protections cumulées | ikoro-labs | cadrage et spec |
| Kimi visé, mêmes critères que Codex, preuves séparées, essai après accès seulement | ikoro-labs pour la cible ; session pour les critères | cadrage EXI-16 et spec |
| Codex puis Kimi, reste inchangé | session, décision par défaut | cadrage et spec |
| Équivalents par niveau branchés ; défauts des notes, remplaçables dans `usine.md`, révision Q10 | ikoro-labs pour la demande ; session pour les défauts | cadrage EXI-17 et spec |
| Attente de F-0003 levée | ikoro-labs, réponse relayée sur #395 | cadrage et spec |
| Dépendance #402 / PR #467 sur les hooks | recommandation du même commentaire, reprise par la session | cadrage et spec |

## Resté ouvert

- Aucun choix de voie restant pour l'humain. Accès Kimi à fournir par l'humain avant tout essai.
- Gardes, enfermement et disponibilité des modèles à prouver par l'implémentation, séparément par
  outil ; résultat réel des sondes de panne et délai Kimi à consigner, sans présumer un refus.
