---
name: proposer-commits
description: >-
  Analyse l'arbre Git local et propose un découpage en commits atomiques Conventional
  Commits en français (commandes git add ciblées + git commit prêtes à valider, jamais
  exécutées sans accord). Use when the user asks to "proposer des commits", "préparer
  les commits", "découper mes changements", or at the end of a coding task modifying Git.
  When NOT to use: Do not use to resolve merge conflicts (use resolving-merge-conflicts)
  or to run a code review (use code-review).
---

# 📦 Proposer Commits — Découpage Atomique (Conventional Commits FR)

Prépare un découpage propre des modifications locales sans **jamais** exécuter `git commit` ni `git push` sans validation explicite de l'utilisateur.

## 1. Inspection en lecture seule
1. Lancer `git status --short` et `git diff --stat` (et `git diff --cached --stat` si des fichiers sont déjà stagés).
2. Ne jamais mélanger des travaux hors périmètre déjà présents dans l'arbre de travail ; bannir `git add .` et `git add -A` sans chemin ciblé. Si un même fichier mélange deux intentions distinctes, renvoyer vers `git-advanced` (`stage_hunks.py`) pour un staging par hunk ou par ligne.
3. Si le projet possède un sous-dépôt indépendant (ex. `*_obsidian/`), le signaler séparément sans le mélanger au dépôt principal.

## 2. Règles de découpage
- **1 commit = 1 intention logique cohérente** (ex. `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `ci`).
- Format **Conventional Commits v1.0.0 en français** : `<type>(<scope>): <résumé impératif concis>`.
- Vérifier avant de proposer qu'aucun fichier parasite (`.DS_Store`, secrets, fichiers temporaires) n'est inclus et que la commande de vérification du projet (voir `AGENTS.md` du dépôt courant) est verte.

## 3. Restitution attendue
Pour chaque commit proposé, présenter :
1. Le titre Conventional Commits et la liste exacte des fichiers inclus.
2. Les commandes exactes `git add -- <fichiers>` + `git commit -m "..."` prêtes à exécuter après accord.

## ⛔ Ne PAS utiliser ce skill si...
- Il faut résoudre des conflits de fusion/rebase → utiliser `resolving-merge-conflicts`.
- L'utilisateur demande une revue qualité du diff → utiliser `code-review`.
