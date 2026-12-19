---
name: http-api-probe
description: >-
  Sonde HTTP/REST et inspection OpenAPI lecture seule par défaut via scripts/probe_http.py :
  requêtes minutées avec masquage automatique des headers Authorization/Cookie et troncature sûre,
  liste compacte des routes OpenAPI, détail d'une route ($ref résolus) et diff entre deux schémas.
  Use when the user asks to "tester cet endpoint", "inspecter /openapi.json", "comparer deux schémas API",
  "vérifier la réponse HTTP", "déboguer une route REST", or "http-api-probe".
  When NOT to use: Do not use for writing backend route code or tests (use tdd / python-backend-studio /
  generate-api-tests) or checking Railway CORS/deploy rules (use contrat-api-railway).
---

# 🌐 HTTP API Probe — Sonde REST & OpenAPI Sûre

Remplace les commandes `curl` fragiles et évite de saturer le contexte avec des schémas `/openapi.json` bruts ou des réponses HTML/JSON de plusieurs dizaines de kilo-octets.

> **Script déterministe (100 % stdlib `urllib`, lecture seule par défaut) :** [scripts/probe_http.py](scripts/probe_http.py)

## 1. Garde-Fous Non Négociables
- **Lecture seule par défaut (`GET`, `HEAD`, `OPTIONS`) :** toute requête `POST`/`PUT`/`PATCH`/`DELETE` est **bloquée** sauf passage explicite de `--allow-write` (à réserver aux endpoints locaux/dev vérifiés, jamais en production sans accord humain).
- **Zéro fuite de secret :** les headers `Authorization`, `Cookie`, `Set-Cookie` et `X-API-Key` sont automatiquement masqués (`<REDACTED>`) dans la sortie.
- **Troncature bornée :** `--max-bytes 4096` par défaut pour empêcher un payload massif de noyer la conversation.

## 2. Commandes (`scripts/probe_http.py`)
1. **Sonder un endpoint en lecture seule (statut, latence ms, headers clés, JSON formaté) :**
   ```bash
   python3 .agents/skills/http-api-probe/scripts/probe_http.py request http://127.0.0.1:8000/health
   ```
2. **Tester une écriture locale explicitement autorisée :**
   ```bash
   python3 .agents/skills/http-api-probe/scripts/probe_http.py request http://127.0.0.1:8000/items --method POST --allow-write --data '{"name":"demo"}'
   ```
3. **Lister de façon compacte les routes d'un `/openapi.json` (URL ou fichier local) :**
   ```bash
   python3 .agents/skills/http-api-probe/scripts/probe_http.py openapi http://127.0.0.1:8000/openapi.json --filter graph
   ```
4. **Inspecter les paramètres et schémas d'une route précise (`$ref` résolus) :**
   ```bash
   python3 .agents/skills/http-api-probe/scripts/probe_http.py openapi http://127.0.0.1:8000/openapi.json --route /items
   ```
5. **Comparer deux schémas OpenAPI (détection de régressions de contrat) :**
   ```bash
   python3 .agents/skills/http-api-probe/scripts/probe_http.py openapi before.json --diff after.json
   ```

## ⛔ Ne PAS utiliser ce skill si...
- Il s'agit d'écrire ou corriger des routes/tests API → utiliser `tdd` ou le skill backend du projet.
- Il s'agit d'auditer les règles de déploiement Railway / contrat Front-Back → utiliser `contrat-api-railway`.
