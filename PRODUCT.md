# Product — MathGraph *(nom temporaire — renommage prévu)*

## Promesse Cœur
Une cartographie interactive et collaborative des mathématiques qui permet de voir visuellement d'où provient chaque notion — des axiomes et définitions fondateurs jusqu'aux lemmes et théorèmes démontrés — tout en inscrivant ces idées dans l'histoire des mathématiques et les parcours des mathématiciens qui les ont bâties. Chaque concept réunit énoncé rigoureux, démonstration lorsqu'elle existe, filiation historique, biographies associées et sources, avec une ouverture progressive vers la vérification formelle. La base est enrichie collaborativement par des auteurs humains, qui peuvent aussi déléguer l'édition à des agents externes sous leur responsabilité.

## Utilisateurs Cibles (Double Profondeur)
1. **Curieux & vulgarisation scientifique** : découverte visuelle de la structure des mathématiques, de l'histoire et des liens intuitifs entre concepts.
2. **Communauté avancée & formalisation** : accès direct à la rigueur formelle, aux énoncés précis, aux démonstrations complètes, aux dépendances exactes et (progressivement) aux preuves formelles **Lean 4**.

## Modèle de Contribution, Gouvernance & Non-Objectifs
- **Contributions humaines (modèle Wiki ouvert)** :
  - **Édition directe sans validation administrative préalable** : tout contributeur connecté peut créer et enrichir concepts, relations logiques et sources immédiatement.
  - **Qualité par transparence et réversibilité** : chaque modification est historisée, comparable et réversible en cas d'erreur.
  - **Vie collaborative au cœur de la fiabilité** : les discussions ciblées par champ, les notifications de suivi et les profils de contributeurs assurent la relecture, le débat mathématique et la traçabilité des sources.
- **Édition déléguée aux agents externes (uniquement via MCP)** :
  - L'application n'intègre pas d'IA interne : les agents externes agissent exclusivement comme des **éditeurs délégués**, toujours rattachés à un **compte auteur humain** qui assume la responsabilité éditoriale.
  - Chaque utilisateur décide librement de sa politique pour ses agents : **validation manuelle** avant mise en ligne ou **publication automatique** autorisée sous sa bannière.
- **Mise à jour automatique du graphe** :
  - La cartographie est **toujours recalculée automatiquement** en conséquence d'une mise à jour de concept ou de relation — jamais par une action manuelle de l'utilisateur.
- **Non-objectifs explicites** :
  - Ne pas devenir un manuel linéaire ni un outil de flashcards (aucun couplage avec `AnkiDraft`).
  - Ne pas imposer une preuve formelle pour publier un concept (Lean reste une couche progressive).
  - Infrastructure unique sur **Railway** (abandon définitif de Scaleway).

## Périmètre du Dépôt Backend (`mathgraph_backend`)
- **Moteur du graphe mathématique & API Wiki ouverte** : servir en lecture publique rapide le graphe orienté des concepts, leurs relations logiques, catégories, types, mathématiciens, alias, traductions et sources bibliographiques.
- **Édition collaborative versionnée & Gouvernance** : gérer les comptes utilisateurs, l'édition directe façon Wiki avec historisation intégrale, comparaison et *rollback*, les brouillons, les commentaires ciblés par champ, les favoris et les notifications d'abonnement.
- **Orchestration automatique des layouts** : garantir à chaque mutation pertinente du graphe le recalcul automatique asynchrone, coalescé et stable des vues spatiales et chronologiques.
- **Passerelle MCP & Coordination Lean 4** : exposer l'accès MCP authentifié par compte utilisateur (sans aucun LLM interne) et orchestrer les métadonnées/états de vérification Lean 4 sans jamais exécuter le compilateur Lean dans le processus API.

> Pour l'architecture technique détaillée, les 4 piliers techniques et les contraintes Railway, voir [`CONTEXT.md`](CONTEXT.md).
