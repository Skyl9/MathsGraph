## Compétences du Dépôt (`.agents/skills/`)

Consulter le `SKILL.md` correspondant avant d'exécuter la tâche associée.

- `.agents/skills/contrat-api-railway/SKILL.md` — synchronisation du contrat Front ↔ Back (`api.ts` / `ApiTypes`) et checklist déploiement Railway.
- `.agents/skills/generate-api-tests/SKILL.md` — génération de tests d'intégration `pytest` / `httpx`.
- `.agents/skills/proposer-commits/SKILL.md` — découpage atomique et propositions Conventional Commits v1.0.0 en français (zéro commit autonome).
- `.agents/skills/code-archaeology/SKILL.md` — cartographie AST Python (`py_graph.py`), détection de cycles d'imports et hotspots.
- `.agents/skills/log-forensics/SKILL.md` — triage compact et déduplication de gros logs (`app.log`, `test_app.log`, pytest) via `triage_logs.py`.
- `.agents/skills/http-api-probe/SKILL.md` — sonde HTTP/REST lecture seule et synthèse/diff `/openapi.json` via `probe_http.py`.
- `.agents/skills/postgres-alembic-ops/SKILL.md` — audit AST offline du graphe Alembic (`check_alembic_graph.py`) et recettes PostgreSQL 16 lecture seule.

*(Le cadrage SDD et le suivi Kanban Obsidian vivent à la racine `../` : `wayfinder`, `grill-with-docs`, `to-spec`, `to-tickets`, `triage` et `mathgraph-obsidian`.)*
