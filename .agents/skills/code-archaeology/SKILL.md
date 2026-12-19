---
name: code-archaeology
description: >-
  Exploration structurelle rapide d'une base de code sans lire des dizaines de fichiers :
  cartographie AST Python (symboles publics, graphe d'imports, détection de cycles d'imports,
  fonctions volumineuses via scripts/py_graph.py) et requêtes chirurgicales rg/fd/jq.
  Use when the user asks to "cartographier les modules", "détecter les imports circulaires",
  "trouver les grosses fonctions", "analyser les dépendances internes", "code-archaeology",
  or survey an unfamiliar subsystem before refactoring.
  When NOT to use: Do not use for Git history/blame queries (use git-advanced) or for
  rewriting code directly (use codebase-design or code-simplification).
---

# 🧭 Code Archaeology — Cartographie AST & Recherche Chirurgicale

Extrait en une commande une vue structurelle fiable d'un dossier source pour économiser des milliers de tokens de contexte et repérer immédiatement couplages, cycles et points chauds.

> **Script déterministe (100 % stdlib `ast`) :** [scripts/py_graph.py](scripts/py_graph.py)

## 1. Cartographie AST Python (`scripts/py_graph.py`)
1. **Vue d'ensemble d'un package (classes, fonctions publiques, tailles en lignes) :**
   ```bash
   python3 .agents/skills/code-archaeology/scripts/py_graph.py symbols <dossier_ou_fichier>
   ```
2. **Graphe d'imports internes & détection de cycles :**
   ```bash
   python3 .agents/skills/code-archaeology/scripts/py_graph.py imports <dossier>
   ```
3. **Top fonctions/méthodes les plus longues (points chauds de complexité) :**
   ```bash
   python3 .agents/skills/code-archaeology/scripts/py_graph.py hotspots <dossier> --min-lines 60
   ```

## 2. Requêtes Chirurgicales Hors-Python (`rg` / `fd` / `jq`)
- **Trouver uniquement les définitions sans polluer avec les tests :**
  `rg -n --glob '!*test*' '(^|\s)(def|class|fn|struct|interface|export function)\s+<nom>'`
- **Lister les fichiers par extension en excluant les dossiers générés :**
  `fd -e py -e rs -e ts -E .venv -E node_modules -E target`
- **Extraire une clé précise d'un gros JSON (ex. `mcp.json`, `package.json`) sans tout lire :**
  `jq '.tools[].name' mcp.json`

## ⛔ Ne PAS utiliser ce skill si...
- L'objectif est de retracer l'historique Git d'une ligne ou d'une fonction → utiliser `git-advanced` (`git log -L` / `-S`).
- L'objectif est de concevoir une nouvelle interface ou refactorer → utiliser `codebase-design` ou `code-simplification`.
