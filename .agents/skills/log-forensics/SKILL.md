---
name: log-forensics
description: >-
  Triage compact et déduplication déterministe de fichiers de logs volumineux (> 200 lignes),
  flux JSONL, sorties pytest verbeuses ou captures adb logcat via scripts/triage_logs.py
  (summary, dedupe stacktraces Python/Dart/Rust/JS, fenêtre autour de la 1re erreur).
  Use when the user provides a large log file, crash log, JSONL log, adb logcat dump,
  or asks to "analyser ce log", "trier les stacktraces", "trouver la première erreur dans les logs",
  or "log-forensics".
  When NOT to use: Do not use for running the scientific bug-fix loop (use diagnosing-bugs)
  or profiling CPU/RAM hotpaths (use perf-profiling).
---

# 📜 Log Forensics — Triage & Déduplication de Gros Logs

Évite de saturer le contexte avec des mégaoctets de logs ou de rater la **première erreur** (vraie cause racine) noyée sous une cascade de retries.

> **Script déterministe (100 % stdlib Python, lecture seule) :** [scripts/triage_logs.py](scripts/triage_logs.py)

## 1. Discipline Anti-Saturation de Contexte
- **Ne jamais lire un fichier de log > 200 lignes en entier** avec `read_file` ou `cat`.
- **Ne jamais se contenter de `tail -n 50`** : la fin d'un log montre souvent un symptôme en cascade, pas l'incident initial.
- Commencer par `summary`, puis `dedupe`, puis `window` autour de la première erreur identifiée.

## 2. Commandes (`scripts/triage_logs.py`)
1. **Vue d'ensemble (format détecté, volumes par niveau, 1re et dernière erreur, top erreurs) :**
   ```bash
   python3 .agents/skills/log-forensics/scripts/triage_logs.py summary <chemin.log>
   ```
2. **Dédupliquer les stacktraces (Python, Dart/Flutter, Rust, JS/TS) et erreurs par signature :**
   ```bash
   python3 .agents/skills/log-forensics/scripts/triage_logs.py dedupe <chemin.log> --top 10
   ```
3. **Extraire une fenêtre bornée autour de la 1re erreur (ou d'une ligne / regex) :**
   ```bash
   python3 .agents/skills/log-forensics/scripts/triage_logs.py window <chemin.log> --before 15 --after 25
   python3 .agents/skills/log-forensics/scripts/triage_logs.py window <chemin.log> --pattern "TimeoutError" --before 10 --after 20
   ```
4. **Entrée depuis `stdin` (ex. `adb logcat -d` ou `pytest`) :** passer `-` à la place du chemin de fichier (et `--json` pour une sortie structurée).

## 3. Enchaînement Recommandé
- Une fois la **première erreur** et la **signature dominante** isolées, basculer sur `diagnosing-bugs` pour reproduire en test rouge et corriger la cause racine.

## ⛔ Ne PAS utiliser ce skill si...
- La stacktrace tient déjà en 20 lignes et il faut reproduire/corriger le bug → utiliser `diagnosing-bugs`.
- Il s'agit de mesurer des temps CPU ou fuites mémoire → utiliser `perf-profiling`.
