---
name: proposer-commits
description: Analyse les modifications de l'arbre Git et propose un découpage en commits atomiques au format Conventional Commits v1.0.0 en français sans jamais committer sans accord explicite. Use when code changes are complete, before ending a turn with modified git files, or when asked to "proposer les commits", "commit", "messages de commit", "préparer le commit".
---

# Proposer des Commits Atomiques (Conventional Commits)

Ce skill encadre la fin de toute intervention modifiant l'arbre Git de MathGraph. Il interdit tout commit autonome non sollicité et formule des propositions conformes à **Conventional Commits v1.0.0 en français**.

## Règle d'Or : Aucun Commit Sans Accord Explicite
- **Interdiction formelle** : l'agent ne doit JAMAIS exécuter `git commit` ou `git push` sans confirmation explicite préalable de l'utilisateur.
- **Validation** : inspecter `git status` et `git diff`, vérifier que la porte de vérification (`scripts/verify.py` ou `npm run verify`) est au vert, puis proposer des commits atomiques avec la liste exacte des fichiers cibles.
- **Topologie Multi-Dépôts** : `mathgraph_backend/`, `maths_graph_typescript/` et `mathgraph_obsidian/` sont trois dépôts Git indépendants. Ne jamais mélanger des fichiers de dépôts différents et formuler une proposition dédiée par dépôt modifié (en précisant `git -C <depot> ...`).

## Découpage Atomique
1. **Un commit par préoccupation** : séparer `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`, `build:`, `ci:`.
2. **Ciblage strict** : lister explicitement les fichiers dans `git add <fichiers>` ; ne jamais utiliser `git add .` ni `git add -A`.
3. **Contrôle des modes** : vérifier `git diff --summary` pour éviter les changements de permissions involontaires.

## Formalisme Conventional Commits v1.0.0 (Français)
- Format : `<type>(<scope>): <description courte à l'impératif présent, sans majuscule initiale ni point final>`
- Corps détaillé en puces expliquant le *pourquoi* et les changements structurants (lignes <= 100 caractères recommandées, max 250).
- Scopes backend utiles : `(api)`, `(auth)`, `(db)`, `(deploy)`, `(ia)`, `(scripts)`, `(docs)`.

## Format de Présentation Attendu
Pour chaque commit suggéré :
```markdown
### Commit [N] (`<depot>`) : `<type>(<scope>): <description>`
- **Fichiers :** `fichier1`, `fichier2`
- **Commande suggérée :**
  ```bash
  git -C <depot> add fichier1 fichier2
  git -C <depot> commit -m "<type>(<scope>): <description>" -m "<corps>"
  ```
```
Terminer en demandant : *« Souhaites-tu que j'exécute ce(s) commit(s) ou veux-tu ajuster les messages ou le découpage ? »*
