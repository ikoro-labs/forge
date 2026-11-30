---
feature: F-0004
document: cadrage
statut: en-revue
taille: L
destinataires: ikoro-labs (humain de la clé `accepting-human`) ; acceptation par `/forge:feature-accept`, lancée par le modèle sous la clé `agent-autonomy` une fois les points ouverts tranchés ; forge:qc relit
contexte: forge (plugin) ; touchés : manifeste et marketplace, `skills/`, `agents/`, `hooks/hooks.json` et les hooks, les scripts lancés par les skills, gabarit `usine.md`, `docs/installation.md`, `docs/sessions.md`
base: c2ecef9
date: 2026-11-28
type: framing
description: "Le cadrage fixe comment séparer forge en un cœur qui ne dépend d'aucun outil d'agent et en adaptateurs minces, Claude Code restant le premier, sans régression."
tags: [outils-agent, adaptateurs, compatibilite, perimetre]
---

# F-0004 : cadrage

F-0004 sépare forge en un coeur qui ne dépend d'aucun outil d'agent et en adaptateurs minces, un par
outil : Claude Code reste le premier, sans régression ; Codex puis Kimi Code, puis Google Antigravity viennent au lot B,
les modèles à poids ouverts au lot C, par un seul agent de terminal ouvert (section 2). Elle prouve
qu'un projet peut mener la chaîne des features, le coder et la revue `forge:qc`, gardes comprises,
depuis un autre outil que Claude Code, sans copie du plugin.

Repassé en revue le 2026-11-30 : les réponses humaines imposent les gardes, ajoutent Kimi Code et
demandent des équivalents de modèles ; elles révisent le périmètre accepté et Q10.
L'attente de F-0003 est levée pour toute la feature (#395, commentaire 7281702803, rapporté dans la
séance du 2026-11-30). Les changements de `plugins/forge/hooks/` dépendent de #402 / PR #467.
L'audit du plugin est en annexe A, la correspondance aux standards en annexe B.

## 1. Problème

**Qui souffre, de quoi.** L'humain de la clé `accepting-human`, qui tient forge et un second plugin,
et tout projet qui voudrait l'usine sans Claude Code. Faits relevés le 2026-11-28 sur `c2ecef9`, dans
`plugins/forge/` (commandes en annexe A) :

- 64 fichiers Python sous `hooks/` et `scripts/`, 24 286 lignes ; 22 commandes de hook dans
  `hooks/hooks.json`, sur 6 événements, qui lancent 18 scripts distincts ;
- 35 fichiers hors `evals/` citent une variable `CLAUDE_*` (11 Python, 24 Markdown ou JSON) ;
  `${CLAUDE_PLUGIN_ROOT}` revient 101 fois dans les Markdown des skills, agents et gabarits : 19 des
  21 skills et 2 des 7 agents en dépendent pour trouver un fichier partagé ;
- les 7 agents fixent `model`, `effort` et `tools` aux noms de Claude Code (`sonnet`, `haiku`, `Bash`,
  `Skill`...), un format qu'aucun standard ne couvre ;
- sous `hooks/`, 10 fichiers lisent l'identité de l'agent appelant (`agent_type`, `agent_id`) dans la
  charge de Claude Code et 3 lisent `file_path` ; 4 fichiers Python lisent un transcript, 6 appellent
  la CLI `claude` ;
- l'orchestration (lancer un rôle, l'isoler dans un arbre de travail, attendre son retour) est écrite
  dans les skills avec les outils de Claude Code (`subagent_type`, `SendMessage`, `ScheduleWakeup`) :
  6 fichiers hors `evals/`, dont `skills/feature-build/SKILL.md`.

Un projet sur Codex ne peut donc pas utiliser forge aujourd'hui, et le second plugin, de la même
famille, a le même verrou. Fait plus grave, relevé dans la documentation de Codex : Codex lit par
défaut `hooks/hooks.json` à la racine d'un plugin et pose `CLAUDE_PLUGIN_ROOT` pour compatibilité.
Les gardes de forge pourraient donc tourner sous Codex sur une charge qu'elles ne savent pas lire
(`apply_patch` porte un correctif dans `tool_input.command`, pas de `file_path`), et laisser passer
ce qu'elles devraient refuser. Non éprouvé : aucun essai sous Codex n'a été fait.

**Pourquoi pas plus simple.** Trois voies plus simples ont été regardées.

- Ne rien changer et dire « Claude Code seulement » : c'est l'état actuel, il ne répond pas à la
  demande.
- Copier le plugin par outil : deux copies de 24 286 lignes divergent, et chaque correctif de garde
  se ferait deux fois.
- Se conformer aux standards seuls : Agent Plugins 1.0 ne couvre que les skills et les serveurs MCP ;
  les hooks, les agents et les commandes en sont exclus (annexe B). Or les gardes sont ce qui rend
  l'usine sûre : sans elles, un autre outil aurait les skills et pas les refus.

La voie retenue garde une seule copie : un coeur en Markdown et en Python de la bibliothèque standard,
des adaptateurs minces qui traduisent la charge d'un outil vers un événement neutre et la décision
neutre vers la sortie de l'outil. Aucun LLM n'est ajouté. Une chance réduit le coût : le format des
hooks de Codex reprend les noms d'événements, `hooks.json`, le code de sortie 2 et
`hookSpecificOutput.permissionDecision` de Claude Code (annexe B), si bien que l'adaptateur porte
surtout sur la charge (noms d'outils, chemins, identité de l'agent), pas sur le transport.

**Le cas d'usage unique.** Un projet consommateur, qui tient déjà `docs/agents/usine.md`, travaille
sous Codex. Il installe forge depuis la marketplace d'ikoro-labs, lance la chaîne d'une feature,
puis le coder sur un ticket prêt. Le coder tente un `git push` sur `main` : le garde le refuse,
comme sous Claude Code. La PR passe par `forge:qc` et ses deux juges. Le même projet, rouvert sous
Claude Code, se comporte exactement comme avant F-0004.

## 2. Périmètre

Trois lots, avec un premier incrément du lot B : Codex puis Kimi Code, chacun prouvé séparément
avec les mêmes critères et les gardes exigés. Cet ordre est une décision par défaut ; le reste de
l'ordre est lot A, reste du lot B (dont Antigravity), puis lot C. Aucune construction n'attend
F-0003 (#395, commentaire 7281702803). Aucun essai Kimi avant que l'accès soit pris.
Le lot A ne change aucun comportement sous Claude Code. Un outil sans preuve de ses gardes reste
non éprouvé : il n'obtient pas d'essai sans gardes ni d'autorisation `agent-autonomy`.

| Exigence | Contenu | Preuve |
|---|---|---|
| EXI-01 | Lot A. L'audit de l'annexe A, recompté sur la base de la spec, devient la carte du coeur et des adaptateurs : chaque fichier rangé coeur, adaptateur ou propre à un outil | demande de l'humain du 2026-11-28 ; annexe A |
| EXI-02 | Lot A. Un manifeste Agent Plugins 1.0 (`plugin.json` à la racine du plugin, `$schema` épinglé) à côté de `.claude-plugin/plugin.json`, sans `version` : la version reste dans `.claude-plugin/plugin.json` seul, et un test garde qu'elle ne vit qu'à un endroit (Q12). Le manifeste racine n'entre pas sans une valeur Codex explicite pour les hooks, pour que Codex ne charge pas `hooks/hooks.json` par défaut (Q5) | spécification Agent Plugins 1.0, section 4.1 ; `.claude/rules/forge.md`, version et journal |
| EXI-03 | Lot A. Les 21 skills restent conformes à la spécification Agent Skills, et un test le garde : `name` égal au dossier, `description` de 1 024 caractères au plus (vrai aujourd'hui), corps sous 500 lignes (`feature-build` en a 561), références à un niveau de `SKILL.md` | agentskills.io/specification ; annexe A |
| EXI-04 | Lot A. Un fichier partagé (`autonomie.md`, `protocole.md`, gabarits, scripts) se trouve sans dépendre de la substitution de `${CLAUDE_PLUGIN_ROOT}` dans le Markdown, propre à Claude Code. Décidé (Q8) : sous Claude Code, la substitution reste ; sous Codex, la sonde dit si elle a lieu ; à défaut, une copie produite par adaptateur, gardée par un test, une seule source dans le dépôt | doc Claude Code, variables d'environnement des plugins ; Agent Plugins 1.0, section des variables de chemin |
| EXI-05 | Lot A. Le coeur des hooks lit un événement neutre (événement, nature de l'outil, commande, chemins, rôle de l'agent, session) et rend une décision neutre ; un adaptateur par outil traduit l'entrée et la sortie. Un garde de rôle ou de commande qui reçoit une charge qu'il ne sait pas lire refuse et l'écrit au journal des refus ; un hook qui avertit ou observe laisse passer (Q7). `guard_ticket_budget.py`, qui admet aujourd'hui un `tool_input` qui n'est pas un dictionnaire, s'aligne | `.claude/rules/forge.md`, hooks et scripts (un garde vaut refus quand il échoue) ; doc des hooks de Codex |
| EXI-06 | Lot A. Adaptateur Claude Code par extraction pure : `hooks.json`, les sorties et les refus inchangés ; les 127 fichiers de tests (2 778 méthodes `test_`) passent sans changement d'attente sous Linux et Windows, `claude plugin validate` passe sur le dépôt et le plugin | `CLAUDE.md`, vérifier avant toute PR ; demande (« sans régression ») |
| EXI-07 | Lot A. Les rôles en source neutre : le corps de chaque agent ne cite aucun outil propre ; ce qui l'est (modèle, effort, outils permis) vit dans un en-tête par outil, produit depuis une table unique et gardé par un test ; les en-têtes produits pour Claude Code sont identiques octet pour octet à ceux d'aujourd'hui (Q9). Le modèle et l'effort suivent EXI-17, qui révise Q10 | doc Claude Code des plugins ; doc des sous-agents de Codex (fichiers TOML) |
| EXI-08 | Lot A. Le contrat d'orchestration en verbes neutres (lancer un rôle dans un contexte neuf et isolé, attendre son retour, reprendre plus tard), avec une table par outil chargée à la demande ; le lanceur sans interface du répartiteur de F-0003 devient une commande de l'adaptateur | `skills/feature-build/SKILL.md` ; F-0003, EXI-12 |
| EXI-15 | Premier incrément du lot B, avant le lot A : un agent de code sous Codex, avec gardes, bac à sable, contrôle du diff et publication par le script seul ; borne proposée : PR en brouillon. Kimi suit selon EXI-16 | réponses humaines du 2026-11-30, séance dédiée ; borne et ordre : défauts proposés |
| EXI-16 | Kimi Code est visé au lot B et au premier incrément, après Codex par défaut : mêmes critères, preuves séparées, aucun essai avant accès. Traducteur rendant tout échec en refus et enfermement fourni par nous, réseau limité au fournisseur et écriture au seul worktree ; sondes d'un garde planté et trop lent, résultat réel consigné. Une limite non garantie est déclarée et bloque l'essai si elle invalide un critère | réponses et faits vérifiés du 2026-11-30, séance dédiée ; docs Kimi citées dans la spec, aucun essai |
| EXI-17 | Équivalents de modèles par niveau, défauts proposés par outil, remplaçables dans `usine.md` ; efforts des rôles conservés, medium devient high sous Kimi ; refus clair avant lancement si le modèle n'est pas proposé par l'outil installé. Révise Q10, qui laissait le modèle non fixé sans clé | demande humaine et table proposée du 2026-11-30, séance dédiée ; critères dans la spec |
| EXI-09 | Lot B. Adaptateur Codex : manifeste Codex (`extensions.com.openai` ou `.codex-plugin/plugin.json`), hooks branchés par l'adaptateur, correspondance des outils (`Bash`, `apply_patch`, `spawn_agent`, MCP), rôles en fichiers d'agent Codex, entrée de marketplace Codex | doc Codex des plugins, des hooks et des sous-agents, lue le 2026-11-28 ; rien d'éprouvé |
| EXI-10 | Lot B. L'essai de bout en bout (`e2e_trial.py`, dépôt d'essai de la clé `e2e-repo`) passe sous Codex, avec un défaut planté que les gardes refusent | `docs/agents/usine.md`, essai de bout en bout |
| EXI-11 | Lots A et B. Les instructions d'un projet : le gabarit `usine.md` et `docs/installation.md` disent comment tenir un `AGENTS.md` lu par tous les outils et un `CLAUDE.md` qui importe `@AGENTS.md` puis ajoute les règles propres à Claude Code, sans lien symbolique ; ce dépôt garde son `CLAUDE.md` (Q13) ; la page dit ce qui marche sous chaque outil, et ce qui reste propre à Claude Code | agents.md ; doc Claude Code de la mémoire (lecture d'`AGENTS.md` dès 2.1.277) |
| EXI-13 | Lot B, après Codex et Kimi. Adaptateur Antigravity, sonde d'abord : ses hooks refusent par une réponse JSON (`decision: deny`) en sortie 0, pas par le code 2, et un hook qui plante laisse passer ; l'adaptateur rend donc chaque échec de garde en refus explicite. La charge ne porte ni l'identité de l'agent ni `file_path`. Skills, `AGENTS.md`, plugins et sous-agents existent ; lancement sans interface par `agy -p`. Jamais promis à parité complète (Q15) | doc Antigravity (hooks, build-plugins, cli/headless, subagents), lue le 2026-11-28, pages non datées ; rien d'éprouvé |
| EXI-14 | Lot C. Les modèles à poids ouverts par un seul agent de terminal ouvert, sans adaptateur par modèle : Codex CLI (Apache-2.0) avec un fournisseur à poids ouverts, sur l'adaptateur Codex du lot B. Codex n'accepte plus que l'API Responses : Ollama et LM Studio la servent, un autre serveur demande un traducteur. Repli si la sonde échoue : Qwen Code, puis OpenCode (Q16) | discussion openai/codex 7782, doc de compatibilité OpenAI d'Ollama, lues le 2026-11-28 ; rien d'éprouvé |
| EXI-12 | Lots A, B et C. Documentation : chaque clé nouvelle dans le gabarit `plugins/forge/templates/usine.md`, la page de `docs/` qui en traite, `docs/sessions.md` pour la passation, l'entrée du `CHANGELOG.md` | `.claude/rules/forge.md`, version et journal |

Défauts proposés pour EXI-17 (fort / courant / léger), remplaçables dans `usine.md` :

| Outil | Fort : escalade coder | Courant : coder, juges, décideurs | Léger : qc-gate, synchronisation |
|---|---|---|---|
| Claude Code | opus | sonnet | haiku |
| Codex | gpt-6-astra | gpt-6.1-sol | gpt-6-luna |
| Kimi Code | k3.1-pro | k3-256k | kimi-for-coding |

Les efforts restent ceux des en-têtes actuels des rôles ; sous Kimi, `medium` devient `high`.
Ces équivalences sont proposées, sans preuve de qualité égale ; la disponibilité Kimi reste à vérifier.

**La stratégie d'adaptateur, pour ce qu'aucun standard ne couvre.** Elle se fixe dans la spec ; le
cadrage en pose la forme.

Les réponses du 2026-11-30 exigent les gardes. La spec fixe les preuves par outil ; la PR en
brouillon reste une borne proposée par défaut. La voie sans gardes est écartée.

- *Hooks.* Une table neutre dit quel garde s'applique à quel geste (commande shell, écriture de
  fichier, lancement d'un rôle, message de fin, appel à GitHub). Chaque adaptateur en tire son fichier
  de hooks (filtres aux noms de son outil, commande pour son shell) et un traducteur d'entrée et de
  sortie. Le coeur de chaque garde ne voit que l'événement neutre. Le transport étant commun à Claude
  Code et à Codex, le traducteur porte la charge : `apply_patch` contre `Edit` et `Write`, l'identité
  du rôle appelant, les outils propres (`SubagentHandback`, `SendMessage`, `Skill`). Décidé : un fichier de
  hooks par adaptateur, et au lot A `hooks/hooks.json` de Claude Code reste inchangé (Q5, fusion par
  l'humain, H1) ; l'adaptateur passe l'outil en argument de la commande du hook (`--outil codex`), sans
  argument le comportement de Claude Code (Q6) ; charge illisible : voir EXI-05 (Q7).
- *Orchestration.* Les skills décrivent les gestes en verbes neutres ; une table par outil, chargée
  à la demande comme une référence, dit l'outil qui les fait (sous Claude Code l'outil `Agent` avec
  isolation en arbre de travail, sous Codex `spawn_agent` et les fichiers d'agent). Le répartiteur
  de F-0003, script sans LLM qui lance un agent sans interface par ticket, prend la commande de
  lancement de l'adaptateur (`claude -p` sous Claude Code ; `codex exec` sous Codex, d'après sa
  documentation, non éprouvé). C'est la raison de fond de l'ordre : F-0003 sort l'orchestration des
  longues sessions vers un script, ce qui rend l'adaptateur plus mince.

**Le second plugin de l'humain.** Son audit a été fait pendant ce cadrage et vit hors de ce dépôt,
dans un fichier local non suivi. Son adaptation, s'il y en a une, se fait dans son propre dépôt. Rien
ici ne le nomme ni ne décrit son contenu.

**La parité attendue sous Codex (Q3, décidé).** La chaîne des features, le coder, `forge:qc`, les
décideurs et tous les gardes. Restent propres à Claude Code, et listés comme tels dans
`docs/installation.md` : la passation drainée d'une session à sa limite de contexte (registre des
sessions, relance d'un terminal, seuil lu dans le transcript), l'audit des jetons, les objectifs de
service tirés des transcripts, dont le format n'est pas stable sous Codex selon sa documentation, et les
évaluations. Si les gardes ne se chargent pas sous un outil, son adaptateur le dit.

**Hors périmètre.** Un adaptateur Gemini CLI : ses événements ont d'autres noms (`BeforeTool`,
`AfterTool`...), le modèle neutre doit seulement ne pas l'exclure (annexe B). herdr (herdr.dev, la
référence citée par l'humain) n'est ni un agent ni un garde : il n'a ni refus d'outil ni mode sans
interface, et ne remplace pas le répartiteur de F-0003 (Q16). Un adaptateur par modèle. Cursor, Copilot et les
autres clients d'Agent Plugins 1.0 : ils n'ont que les skills, sans gardes. Un serveur MCP pour les
scripts déterministes (Q11, décidé : les outils visés lancent des commandes). La traduction du contenu en anglais, chantier à
part (`.claude/rules/forge.md`, prose). La configuration des projets consommateurs, qui reste à leur
session. macOS. Les suites de ces points se commentent sur l'issue de suivi #395.

## 3. Condition d'entrée

Sans objet (clé `entry-gate` absente) : les besoins de ce dépôt viennent de ses tickets
(`docs/agents/usine.md`, clés absentes). La feature est admise par son issue de suivi #395 (ligne
`Motif : feature-new F-0004`), ouverte le 2026-11-28 à la demande de l'humain de la clé
`accepting-human` (`idee.md`).

## 4. Observabilité

| Question | Réponse |
|---|---|
| Quelle métrique prouve que ça marche | Non-régression : les 2 778 méthodes de test vertes sous Linux et Windows à chaque PR, et l'essai de bout en bout sous Claude Code qui passe avant et après le lot A. Parité : par outil, la part des 18 scripts de hook et des 21 skills qui ont un test d'adaptateur vert (cible lot A : 18 sur 18 pour Claude Code ; lot B : les gardes sur 18 pour Codex). Un test de contrat par garde : le même événement neutre rend la même décision quel que soit l'adaptateur. Lot B : l'essai de bout en bout sous Codex qui passe. Premier incrément (borne proposée par la session) : un ticket d'essai sous Codex puis sous Kimi, chacun jusqu'à une PR en brouillon avec les mêmes preuves. Antigravity : la sonde de la section 8 passe, sinon adaptateur non éprouvé, sans essai ; la réponse du 2026-11-30 révise le repli de Q15. Lot C : l'essai de bout en bout sous Codex CLI avec un modèle à poids ouverts qui passe, défaut planté refusé |
| Quelle alerte si ça casse | Un job de CI rouge (tests, `validate`, `lint`) ; un essai de bout en bout en `FAIL` sous l'un des outils ; un garde qui refuse pour charge illisible plus d'une fois sur un même outil, relevé par le journal des refus |
| Que voit-on dans une trace | À ajouter : la ligne du journal des refus porte l'adaptateur et la nature de l'événement neutre ; une ligne par charge illisible (outil, événement, champs manquants) ; le rapport de l'essai de bout en bout nomme l'outil sous lequel il a tourné |

## 5. Risques

| Risque | Mitigation | Signal |
|---|---|---|
| Les gardes ne se chargent pas sous Codex : la page Codex de construction des plugins dit les hooks de cycle de vie réservés aux plugins installés à la main dans l'application de bureau, hors de l'annuaire public ; la page des hooks dit qu'un plugin activé peut en livrer | Sonde sur une vraie installation de Codex avant la spec du lot B ; si les gardes ne se chargent pas, l'essai est bloqué et l'adaptateur reste non éprouvé | L'essai sous Codex laisse passer le défaut planté |
| Aujourd'hui déjà, les gardes de forge tournent sous Codex sur une charge mal lue et laissent passer (risque non prouvé, aucun essai) | EXI-05 : charge illisible vaut refus ; une fixture de charge Codex par garde ; une ligne « non pris en charge sous Codex » dans `docs/installation.md` | Un test de fixture Codex qui rend « admis » |
| Sans `agent_type` dans la charge de Codex, deux filtres de garde par rôle seraient inertes, en silence | La sonde Codex relève la charge réelle ; un filtre qui ne peut pas s'appliquer est dit par l'adaptateur | Un test de filtre de rôle qui passe sous Claude Code et pas sur une fixture Codex |
| Régression sous Claude Code pendant l'extraction | Lot A par extraction pure, derrière les tests existants, attentes inchangées ; une PR par garde | Une méthode de test rouge, un essai de bout en bout en `FAIL` |
| Travail simultané avec #402 : des fichiers ou interfaces peuvent se recouper avec EXI-15 | Qui modifie `plugins/forge/hooks/` porte aussi #402 / PR #467 et aligne les interfaces (recommandé sur #395, commentaire 7281702803, repris ici) ; aucune attente de F-0003 | Un conflit ou une interface modifiée par les deux travaux |
| Beaucoup de PR de chemins protégés, donc de fusions humaines (H1) | Grouper par garde ; dire dans la spec combien de PR touchent `hooks.json` | Plus de PR en attente de l'humain que de PR fusionnées sur une semaine |
| Les standards bougent : une source secondaire dit Agent Plugins 1.0 en brouillon, la page de la spec le dit publié ; deux pages Codex se contredisent sur les sous-agents | `$schema` épinglé ; textes relus et datés avant la spec | Une page de référence changée depuis la lecture |
| Un `plugin.json` à la racine gêne Claude Code, qui lit `.claude-plugin/plugin.json` | `claude plugin validate` dans la CI dès la première PR du lot A | Un avertissement ou un échec de `validate` |
| Quatre adaptateurs à tenir sans preuve réelle hors de Claude Code | Choix de l'humain (Q2) ; chaque sonde peut bloquer l'essai et laisser l'adaptateur non éprouvé | Un adaptateur sans test vert pendant un mois |
| Kimi laisse passer un garde planté ou trop lent ; aucune identité de sous-agent ni bac à sable documentés | EXI-16 : refus traduit, enfermement fourni par nous, sondes réelles ; si un refus manque, essai bloqué ; aucune garantie masquée | Une sonde laisse exécuter le geste interdit ou ne permet pas d'attribuer le rôle |
| Sous Antigravity, un garde qui plante laisse passer (doc des plugins), contre la règle « un garde vaut refus quand il échoue » | L'adaptateur attrape tout échec du coeur et rend `decision: deny` ; la sonde plante un garde exprès | Un garde planté qui rend « admis » sous Antigravity |
| L'accès à Codex du compte connecté au poste est d'un mois et finit vers le 2026-12-28 | Essayer d'abord un agent de code Codex avant cette date, jusqu'à une PR en brouillon (borne proposée par la session) ; décider de la suite de l'accès au vu de l'essai (Q14) | Aucun ticket d'essai arrivé à une PR en brouillon avant le 2026-12-28 |
| Le lot C hérite des limites de Codex : API Responses seule, un traducteur à poser pour un serveur autre qu'Ollama ou LM Studio | Ollama sur le poste pour la sonde du lot C, à faire plus tard ; repli Qwen Code puis OpenCode (Q17, Q16) | La sonde du lot C sans refus de garde sous `codex exec` |

## 6. Faisabilité des données

Aucune donnée d'un client. Le lot A se mesure sur les tests et l'essai de bout en bout existants.
Pour le premier incrément du lot B, le poste a une connexion ChatGPT Codex correspondant au compte à
un mois d'accès (Q14) ; sa suite après le 2026-12-28 sera décidée au vu de l'essai.
La note de pilotage du 2026-11-30 relève Codex 0.163.0-alpha.10.2 et Kimi Code 2.5.0 installé,
jamais lancé pour ce travail ; l'accès Kimi n'est pas pris. Les charges réelles, les filtres et
l'enfermement restent à éprouver séparément. Aucun bac à sable Kimi n'est documenté dans les pages
lues ; ses hooks échouent ouverts. Ces faits sont consignés dans la séance dédiée, sans nouvelle
vérification ici. Les chiffres de l'audit restent ceux de l'annexe A.

## 7. Décisions

| Date | Décision | Par | Séance |
|---|---|---|---|
| 2026-11-28 | Forge garde tout ce qu'il fait et se sépare en un coeur neutre et des adaptateurs minces ; Claude Code reste le premier adaptateur, sans régression ; Codex est le deuxième candidat | ikoro-labs, demande relayée par sa session de pilotage (`idee.md`) | sans objet |
| 2026-11-28 | Le cadrage s'écrit tout de suite ; la construction attend la fusion du lot 1 de F-0003 (#340), les deux touchant les hooks. Attente levée pour toute la feature le 2026-11-30 | ikoro-labs, même demande | sans objet |
| 2026-11-28 | L'audit du second plugin de l'humain vit hors de ce dépôt ; rien ici ne le nomme ni ne décrit son contenu | ikoro-labs, même demande | sans objet |
| 2026-11-28 | Q1, ordre révisé le 2026-11-30 : une feature, deux lots, un point de décision entre eux, une issue (#395) ; lot A d'abord | `forge:product-owner` (P2) | tour 1 |
| 2026-11-28 | Q3 : parité pour la chaîne des features, le coder, `forge:qc`, les décideurs et tous les gardes ; passation, audit des jetons et évaluations propres à Claude Code (section 2) | `forge:product-owner` (P3, P1) | tour 1 |
| 2026-11-28 | Q4, levée le 2026-11-30 : l'ordre posé par l'humain est gardé : toute la construction attend la fusion du lot 1 de F-0003, y compris ce qui ne touche pas les hooks | `forge:staff-engineer` (T2) | tour 1 |
| 2026-11-28 | Q5 : un fichier de hooks par adaptateur ; au lot A, `hooks/hooks.json` inchangé ; pas de manifeste racine sans valeur Codex explicite | `forge:staff-engineer` (T5, fusion H1) | tour 1 |
| 2026-11-28 | Q6 : l'outil passé en argument `--outil` dans la commande du hook ; sans argument, Claude Code | `forge:staff-engineer` (T2) | tour 1 |
| 2026-11-28 | Q7 : charge illisible vaut refus pour un garde ; `guard_ticket_budget.py` s'aligne | `forge:staff-engineer` (T2) | tour 1 |
| 2026-11-28 | Q8 : substitution de Claude Code gardée ; Codex à sonder ; repli par copie produite | `forge:staff-engineer` (T2) | tour 1 |
| 2026-11-28 | Q9 : en-têtes des rôles produits depuis une table ; Claude Code identique octet pour octet | `forge:staff-engineer` (T2) | tour 1 |
| 2026-11-28 | Q10, révisée par EXI-17 : une clé de modèle par outil dans `usine.md` | `forge:staff-engineer` (T4) | tour 1 |
| 2026-11-28 | Q11 : serveur MCP hors périmètre | `forge:staff-engineer` (T2) | tour 1 |
| 2026-11-28 | Q12 : coeur en place sous `plugins/forge/`, `skills/` à la racine du plugin, adaptateurs sous `plugins/forge/adapters/<outil>/`, manifeste racine sans `version` | `forge:staff-engineer` (T2) | tour 1 |
| 2026-11-28 | Q13 : un `AGENTS.md` commun, un `CLAUDE.md` qui importe `@AGENTS.md`, sans lien symbolique ; ce dépôt garde son `CLAUDE.md` | `forge:product-owner` (P1) | tour 1 |
| 2026-11-28 | Q2 : la recommandation du tour 1 est remplacée par le choix de l'humain : des plugins aussi indépendants de l'outil que possible ; lot B, Codex puis Google Antigravity (Kimi ajouté le 2026-11-30) ; lot C, les modèles à poids ouverts par un seul agent de terminal ouvert, pas un adaptateur par modèle | ikoro-labs, relayé par sa session de pilotage | tour 2 |
| 2026-11-28 | Q15, repli révisé le 2026-11-30 : Antigravity sondé d'abord, gardes inconnues jusqu'à la sonde, repli sans gardes ; jamais parité complète | `forge:staff-engineer` (T2) | tour 2 |
| 2026-11-28 | Q16 : lot C sur Codex CLI avec un fournisseur à poids ouverts ; repli Qwen Code puis OpenCode ; herdr hors cible | `forge:staff-engineer` (T2 ; fusion H1) | tour 2 |
| 2026-11-30 | Q1 révise la décision du 2026-11-28, tour 1 : un premier incrément du lot B, limité à un agent de code sous Codex, précède le lot A ; le reste suit. La cible est un agent de code qui tourne sous Codex avant le 2026-12-28, sans date garantie. La forme « deux lots, un point de décision » avait déjà été remplacée par Q2 | ikoro-labs, réponses relayées par sa session de pilotage, #395, commentaire 7276412805 | sans objet |
| 2026-11-30 | Q14 : la connexion Codex présente sur le poste est le compte à un mois d'accès ; `codex` est dans le `PATH` depuis cette date et `codex --version` ainsi que `codex login status` ont été lancés ; la suite de l'accès après le 2026-12-28 sera décidée au vu de l'essai | ikoro-labs, réponses relayées par sa session de pilotage, #395, commentaire 7276412805 | sans objet |
| 2026-11-30 | L'attente de Q4 est levée pour le premier incrément EXI-15, avant de l'être pour toute la feature (ligne suivante) | ikoro-labs, réponse relayée par sa session de pilotage, #395, commentaire 7277980264 | sans objet |
| 2026-11-30 | Le premier incrément s'étend à Kimi (EXI-16) ; l'ordre Codex puis Kimi est proposé par défaut | ikoro-labs pour l'incrément, session pour l'ordre | séance du 2026-11-30 |
| 2026-11-30 | Q17 : Ollama sur le poste pour la sonde, plus tard | ikoro-labs, réponse relayée par sa session de pilotage, #395, commentaire 7276412805 | sans objet |
| 2026-11-30 | Q4 est levée pour toute F-0004 : aucune attente de F-0003. Recommandé avec la question, et repris ici : qui change les gardes pour F-0004 porte aussi #402 / PR #467 | ikoro-labs, #395, commentaire 7281702803 | séance du 2026-11-30 |
| 2026-11-30 | Gardes exigés, voie sans gardes écartée ; révise aussi le repli sans gardes de Q15 | ikoro-labs | séance du 2026-11-30 |
| 2026-11-30 | Kimi Code visé, mêmes critères que Codex ; aucun essai avant accès | ikoro-labs | séance du 2026-11-30 |
| 2026-11-30 | EXI-17 révise Q10 : défauts de modèles par niveau, remplaçables dans `usine.md` | ikoro-labs pour la demande, session pour les défauts | séance du 2026-11-30 |

Les réponses de la séance `seances/2026-11-28-ikoro-labs-cadrage.md`, tour 1, sont reportées ci-dessus.
Réponses humaines du 2026-11-30 relayées par la session de pilotage : #395, commentaire 7276412805.
Sources des décideurs, lues le 2026-11-28 : https://learn.chatgpt.com/docs/hooks,
https://developers.openai.com/codex/plugins/build.md, https://code.claude.com/docs/en/plugins-reference,
https://code.claude.com/docs/en/memory.

Aucun point ouvert n'est réservé à l'humain depuis le 2026-11-30. Les choix techniques que les réponses
ne tranchent pas, notamment les preuves des gardes du premier incrément, restent à la spec.

## 8. Critères d'arrêt

Dates historiques proposées par la session, non garanties. Décisions par défaut : Codex puis Kimi,
pour éprouver un adaptateur à la fois ; modèles selon la table de la spec, issus des notes de
pilotage. Le relecteur peut inverser l'ordre ou remplacer les modèles dans `usine.md`, sans réduire
les preuves. Le reste de l'ordre est inchangé.

| Vérification | Condition de poursuite | Si non atteinte |
|---|---|---|
| 2026-12-05 | Cadrage accepté après revue normale | Reporter les dates d'autant, sur l'issue de suivi |
| 2026-12-19, sonde Codex, avant la fin de l'accès | Sur une vraie installation de Codex : les hooks d'un plugin se chargent, des charges réelles sont capturées pour chaque garde, y compris sous `codex exec` avec un fournisseur à poids ouverts (lot C) | Essai Codex bloqué ; lot C sur le repli avec ses propres preuves (Q16) |
| 2026-12-28, premier incrément (date visée, non garantie) | Avant cette date, un ticket d'essai mené sous Codex jusqu'à une PR en brouillon (borne proposée par la session) ; gardes et protocole de la spec exigés ; Kimi suit sans date avant accès | Consigner l'état atteint et l'écart sur l'issue de suivi, sans réduire les critères, et décider de la suite de l'accès au vu de l'essai (Q14) |
| Après accès Kimi, sans date | Mêmes critères et preuves séparées que Codex, dont garde planté et trop lent ; résultat réel des sondes consigné | Aucun essai Kimi si une preuve manque ou contredit le refus exigé |
| 2027-01-15 | Lot A fusionné ; aucune attente de test changée ; essai de bout en bout sous Claude Code qui passe | Garder ce qui est fusionné ; le reste se commente sur l'issue de suivi |
| 2027-01-22, sonde Antigravity | Sur une vraie installation : un garde refuse par `decision: deny`, un garde planté refuse aussi, les hooks tournent dans un sous-agent et sous `agy -p` | Essai bloqué, adaptateur non éprouvé (Q15 révisée) |
| 2027-02-26 | Lot B fusionné ; essai de bout en bout sous Codex qui passe, défaut planté refusé | Clore sur ce qui a tenu ; l'adaptateur Codex reste marqué non éprouvé |
| 2027-03-26 | Lot C fusionné ; essai de bout en bout sous Codex CLI avec un modèle à poids ouverts, défaut planté refusé | Clore sur ce qui a tenu ; l'adaptateur du lot C reste marqué non éprouvé |

## Annexe A : audit du plugin

Relevé le 2026-11-28 sur `c2ecef9`, dans `plugins/forge/`. Commandes, lancées depuis ce dossier :
`find skills -type f | wc -l` (27 fichiers, dont 21 `SKILL.md`) ; `find agents -type f | wc -l` (7) ;
`find hooks scripts -name '*.py' | wc -l` (64) et leur `cat ... | wc -l` (24 286 lignes) ;
`grep -rlE 'CLAUDE_' --exclude-dir=evals .` (35) ; `grep -rlE "claude -p|\"claude\"|'claude'"` sur les
Python (6) ; `grep -rlE 'hookSpecificOutput|permissionDecision' hooks scripts` (6) ;
`grep -rlE 'transcript_path'` sur les Python (4) ; `grep -rlE 'subagent_type|SendMessage|ScheduleWakeup'`
(26, dont 20 sous `evals/`, donc 6 hors `evals/`).

**Écarts avec les chiffres relayés** (session de pilotage, `6572e1a`) : 24 286 lignes contre 24 199,
la base a avancé ; 35 fichiers `CLAUDE_*` contre 33, la commande d'origine n'est pas connue, l'écart
n'est pas expliqué. Les autres chiffres sont égaux : 27, 7, 64, 6, 6, 4, 6. Événements de hook :
`PreToolUse`, `PostToolUse`, `SessionStart`, `Stop`, `SubagentStop`, `UserPromptSubmit`, confirmés.

| Partie | Coeur | Propre à Claude Code | Standard | Adaptateur |
|---|---|---|---|---|
| Manifeste `.claude-plugin/plugin.json` | nom, version, description | l'emplacement, `displayName` | Agent Plugins 1.0 (`plugin.json` racine) | manifeste par outil, version en un seul lieu |
| Marketplace `.claude-plugin/marketplace.json` | la liste des plugins | l'emplacement, le format | aucun ; Codex lit `.agents/plugins/marketplace.json` | une entrée par outil |
| 21 skills (`SKILL.md`) | le corps, les étapes | `argument-hint` (17), `${CLAUDE_PLUGIN_ROOT}` (19 skills), noms d'outils dans le texte | Agent Skills : conformes sur `name` et `description` ; `feature-build` dépasse 500 lignes | chemin des fichiers partagés (Q8) |
| 6 fichiers de référence de skills | entier | aucun | Agent Skills, `references/` | aucun |
| `autonomie.md` (14 skills), `protocole.md` (10), `socle.md` | entier | le chemin par `${CLAUDE_PLUGIN_ROOT}` | hors standard : hors d'un dossier de skill | Q8 |
| 7 agents | le corps du rôle | `model`, `effort`, `tools`, `omitClaudeMd` ; nom préfixé `forge:` | aucun (exclus d'Agent Plugins 1.0) | en-tête par outil (EXI-07) |
| `hooks/hooks.json` | la table : quel garde sur quel geste | noms d'outils des filtres (`PowerShell`, `MultiEdit`, `NotebookEdit`, `Skill`, `Task`, `Workflow`, `SubagentHandback`, `SendMessage`), commande en shell POSIX | aucun ; Codex a le même format, Gemini CLI un autre | fichier par outil (Q5) |
| 18 scripts de hook | la règle de chaque garde | lecture de `tool_input`, `agent_type`, `file_path` ; sortie `hookSpecificOutput` (6) | aucun | traduction entrée et sortie (EXI-05) |
| Passation et sessions (`handoff_*.py`, `sessions_notice.py`) | le contrat de passation | registre sous `~/.claude`, `CLAUDE_PID`, relance de la CLI, seuil lu dans le transcript | aucun | propre à Claude Code (Q3) |
| 35 scripts (`scripts/`) | presque tout : `factory_slo`, `matrice`, `ticket_graph`, `question_delay`... | `e2e_trial`, `pin_sync`, `eval_reference`, `token_audit` (CLI ou transcripts de Claude Code) | MCP possible, non retenu (Q11) | commande de lancement par outil |
| Gabarits (`templates/`) | entiers | aucun | aucun ; Markdown | aucun |
| Orchestration dans les skills | les étapes, l'ordre, les arrêts | `subagent_type`, isolation en arbre de travail, `SendMessage`, `ScheduleWakeup` | aucun | table des gestes par outil (EXI-08) |
| `evals/` et `eval-traps/` | les cas | `claude plugin eval` | aucun | propre à Claude Code |

**La documentation progressive.** Le modèle tient : chaque skill charge à la demande le protocole,
l'autonomie et les gabarits, et un seul exemplaire de chacun sert 10 à 14 skills. Trois limites. Ces
fichiers partagés vivent hors des dossiers de skill, donc hors de ce qu'Agent Plugins 1.0 sait
adresser. `feature-build` (561 lignes) dépasse la borne de 500 lignes conseillée par Agent Skills, et
trois agents sont longs (`qc-conf` 420, `coder` 310, `qc-gate` 306), chargés en entier à chaque
lancement. Côté projet, `CLAUDE.md` et `.claude/rules/` ne sont lus que par Claude Code, alors
qu'`AGENTS.md` est lu par Codex, Gemini CLI et Claude Code (en repli). Les chemins des règles passent
déjà par des clés (`domain-rules`, `git-rules`), donc neutres.

## Annexe B : correspondance aux standards

Textes lus le 2026-11-28.

| Standard | Statut et gardien | Ce qu'il couvre | Forge aujourd'hui |
|---|---|---|---|
| Agent Skills, https://agentskills.io/specification | Format ouvert, créé par Anthropic ; aucun texte lu ne le dit sous l'AAIF | `SKILL.md`, `name` et `description` requis, `scripts/`, `references/`, `assets/`, chargement progressif, corps sous 500 lignes, références à un niveau | conforme sur l'en-tête ; une skill trop longue ; fichiers partagés hors des dossiers |
| AGENTS.md, https://agents.md | Gardé par l'Agentic AI Foundation, sous la Linux Foundation (page lue) | Markdown libre ; le fichier le plus proche l'emporte | absent ; projets sur `CLAUDE.md` |
| MCP, https://modelcontextprotocol.io/specification/latest (version 2026-07-28) | Projet fondateur de l'AAIF, annoncé le 2025-12-09 (communiqué de la Linux Foundation, vu en résultat de recherche, non relu) | outils, ressources, invites ; extensions dont une pour servir des skills | aucun serveur MCP ; seuls des filtres de hook visent les outils MCP de GitHub |
| Agent Plugins 1.0, https://agent-plugins.org/specification | Publié (page de la spec, sans date) ; billet invité sur aaif.io du 2026-08-06 qui dit le format **hors de l'AAIF**, porté par son propre comité | `plugin.json` racine, `skills/`, `mcp.json`, dossiers d'extension par espace de noms ; commandes, hooks, agents et règles exclus ; `${PLUGIN_ROOT}` développé dans les champs MCP seulement | absent ; clients cités : VS Code, Cursor, Copilot, Codex, Kiro ; Claude Code n'y est pas, et sa doc dit ignorer `$schema` |
| Hooks de Codex, https://developers.openai.com/codex/hooks (redirigé vers learn.chatgpt.com/docs/hooks) | Doc de l'éditeur, sans mention d'essai | mêmes noms d'événements que Claude Code et d'autres ; `hooks.json` ; code 2 ; `permissionDecision` ; `Bash`, `apply_patch` (filtrable en `Edit` ou `Write`), `spawn_agent` (filtrable en `Agent`) ; pose `CLAUDE_PLUGIN_ROOT` ; hooks à approuver par l'utilisateur | même format de transport ; charge différente |
| Plugins de Codex, https://developers.openai.com/codex/plugins/build.md | Doc de l'éditeur | `plugin.json` racine Agent Plugins ou `.codex-plugin/plugin.json` ; `extensions.com.openai.hooks` ; marketplace `.agents/plugins/marketplace.json` | la contradiction sur les hooks de plugin est le premier risque |
| Skills et sous-agents de Codex | Doc de l'éditeur (pages build-skills et subagents, vue en résultat de recherche) | skills sous `.agents/skills` ; agents en TOML sous `.codex/agents/` ; livraison d'agents par un plugin non vérifiée | rôles à traduire |
| Antigravity, https://antigravity.google/docs/hooks, /docs/build-plugins/, /docs/cli/headless, /docs/subagents | Doc de l'éditeur, pages non datées, lues le 2026-11-28 | `PreToolUse` refuse par `decision: deny` en sortie 0 ; code 2 inopérant ; échec ouvert ; ni `SubagentStop` ni `UserPromptSubmit` ; skills, `AGENTS.md`, plugins (`plugin.json`, `agents/`, `hooks.json`), sous-agents ; `agy -p` sans plafond de dépense | lot B, sonde d'abord (Q15) |
| Hooks de Gemini CLI, https://geminicli.com/docs/hooks/reference/ | Doc de l'éditeur | `BeforeTool`, `AfterTool`, `BeforeAgent`, `AfterAgent`, `SessionStart`... ; code 2 ; `decision: deny` ; livraison par une extension non vérifiée | hors périmètre |

Non vérifié : l'article de The New Stack sur les écarts de portabilité (accès refusé, HTTP 403) ; la
gouvernance d'Agent Skills ; la livraison d'agents par un plugin Codex ; la substitution de chemins
dans le Markdown d'une skill sous Codex ; les extensions de Gemini CLI. La demande plaçait les quatre
standards sous l'AAIF : seuls AGENTS.md et MCP le sont dans les textes lus.
