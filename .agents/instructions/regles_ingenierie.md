## Règles d'Ingénierie & Conventions Non Négociables

### 1. Langue de Communication
Toutes les synthèses, explications, documentations et propositions de commits adressées à l'utilisateur sont rédigées en **français**.

### 2. Architecture en Couches Stricte
- **Routes (`app/api/routes/`)** : validation Pydantic, dépendances de sécurité (`Depends`), délégation au service et formatage `ApiResponse`. Aucune logique métier complexe.
- **Services (`app/services/`)** : orchestration métier et gestion des transactions (`commit` côté route ou service cohérent).
- **Repositories (`app/repositories/`)** : requêtes SQLAlchemy 2.0 asynchrones (`AsyncSession`).
- **Exceptions (`app/core/exceptions.py`)** : toujours utiliser les exceptions métier (`BadRequestException`, `NotFoundException`, `AuthenticationException`, `ForbiddenException`, `ConflictException`, `InternalServerError`).

### 3. Qualité, Typage & Logging
- **Lint & Typage** : respecter `ruff` (`line-length = 120`) et `mypy` (Python 3.13) définis dans `pyproject.toml`.
- **Zéro `print()` en production** : utiliser `logger = logging.getLogger(__name__)` avec le niveau approprié (`DEBUG`, `INFO`, `WARNING`, `ERROR`).

### 4. Sécurité & Base de Données
- **Contrôle d'accès** : toute route de mutation (`POST`, `PATCH`, `DELETE`) protégée doit utiliser `Depends(get_current_user)` ou `Depends(get_current_admin_payload)` (sauf routes publiques explicitement voulues comme `/register`, `/token`, `/password-reset/*`, `/statistics/concepts/{id}`).
- **Requêtes SQL** : requêtes préparées SQLAlchemy exclusivement ; aucune interpolation `f-string` dans du SQL.
- **CORS & Secrets** : `validate_production_security` interdit `*` dans `BACKEND_CORS_ORIGINS` et les valeurs par défaut de `SECRET_KEY` / `PASSWORD_SALT` en production. Ne jamais copier de secrets dans les dépôts ni dans `mathgraph_obsidian/`.
- **Tests isolés** : ne jamais exécuter de tests sur une base de production ; la fixture de transaction assure le `ROLLBACK` automatique.

### 5. Discipline Git (Zéro Commit Autonome)
L'agent ne doit **JAMAIS** exécuter `git commit` ou `git push` sans accord explicite préalable de l'utilisateur. En fin de tâche modifiant l'arbre Git, appliquer le skill `proposer-commits` (Conventional Commits v1.0.0 en français, fichiers ciblés, sans `git add .`).

### 6. Parcimonie & Doute Pré-Implémentation
- Lire directement les fichiers sources concernés avant toute hypothèse (schémas SQLAlchemy, routes, `api.ts` frontend).
- En itération, lancer d'abord le test ou contrôle ciblé ; exécuter `scripts/verify.py` avant de proposer le commit final.
- Si `>= 2` inconnus techniques subsistent (schéma BDD, migration `pgvector`, contrat API Front/Back, auth cross-origin), lever les doutes avant d'écrire du code.

### 7. Isolation `Portfolio_Obsidian`
Ne jamais écrire dans `Portfolio_Obsidian/`. Le suivi des tickets MathGraph se fait exclusivement dans `../mathgraph_obsidian/` via le skill `obsidian-vault`.
