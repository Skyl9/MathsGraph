# Product — MathGraph

## Plateforme
Application web collaborative (SPA React 19 / Three.js + API REST FastAPI / PostgreSQL), hébergée sur Railway.

## Utilisateurs
Étudiants, enseignants, passionnés de mathématiques et contributeurs souhaitant explorer les liens logiques entre théorèmes, axiomes, lemmes et mathématiciens, et enrichir une base de connaissances collaborative en LaTeX.

## Finalité Produit
MathGraph transforme les connaissances mathématiques en un graphe 3D interactif et naviguable, couplé à une encyclopédie collaborative versionnée (historique, diff, rollback, brouillons, commentaires par champ, notifications et modération).

## Périmètre du Dépôt Backend (`mathgraph_backend`)
- Exposer une API REST asynchrone rapide, typée et sécurisée (FastAPI + SQLAlchemy 2.0 + PostgreSQL 16).
- Assurer l'intégrité du graphe (concepts, relations, positions 3D, catégories, types, mathématiciens, sources, alias, tags).
- Gérer l'authentification (JWT par cookie), les rôles (contributeur / administrateur), les brouillons (`drafts`), les notifications et l'historique versionné (`concept_versions`).
- Rester sobre en mémoire et fiable en production sur Railway (embeddings désactivés par défaut en prod, Redis strictement optionnel).

## Principes Produit
1. **Fiabilité en production d'abord** : le service doit démarrer vite, répondre sur `/health` et `/db-health`, et ne jamais dépendre de services optionnels absents (`Redis`, `pgvector`) pour servir le graphe.
2. **Traçabilité collaborative** : toute modification de concept est historisée et réversible (`rollback`).
3. **Contrat Front ↔ Back explicite** : format `ApiResponse` unifié et cohérence stricte avec `maths_graph_typescript/src/services/api.ts`.
