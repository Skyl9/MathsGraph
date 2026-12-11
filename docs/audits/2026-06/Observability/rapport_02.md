# Rapport d'Observabilité - MathGraph

## Résumé exécutif
**Sévérité globale : HAUTE**
Le niveau de maturité de l'observabilité est actuellement insuffisant, particulièrement sur le volet de la sécurité et du respect du RGPD. Des fuites de données personnelles (PII) majeures ont été identifiées dans les logs du backend. La centralisation des erreurs côté frontend est inexistante, ce qui empêche une visibilité temps réel des crashs chez les clients.

## Traçabilité Backend
- **Manque de Correlation ID** : Les requêtes ne reçoivent pas d'identifiant unique (ex: `correlation_id`). Il est impossible de suivre une requête de bout en bout de sa réception jusqu'aux requêtes en base de données.
- **Trace d'erreurs absente pour les exceptions métier** : Dans `app/main.py`, les gestionnaires d'erreurs personnalisés (`BadRequestException`, `NotFoundException`, etc.) renvoient bien une réponse JSON mais omettent d'enregistrer un log de l'incident (ex: `logger.warning`).
- **Logs de Middleware incomplets** : Bien que les métriques d'accès soient insérées en base (`insert_api_log`), les middlewares ne génèrent pas de log console structuré contenant un contexte riche.

## Sécurité des Logs
Plusieurs fuites de données sensibles ou d'objets complets ont été repérées (Data Leakage) en inspectant les fichiers de routing (utilisation dangereuse de `str(...)`) :
- `app/api/routes/auth_routes.py` (Ligne 26) : `logger.debug(f"Route POST /register user {str(user_created)} ...")` - Log de l'objet User complet à l'inscription (fuite potentielle d'email ou identifiants).
- `app/api/routes/admin_routes.py` (Ligne 43) : `logger.debug(f"Route GET /{router.prefix}/users a renvoyé : {str(data)}")` - Fuite massive de toute la liste des utilisateurs de la base en clair dans les logs.
- `app/api/routes/categorie_routes.py` (Ligne 67) : `logger.debug(f"Route POST /{router.prefix}/create a créer correctement la catégorie : ,{str(data)}")` - Log complet des payloads de création.
- `app/api/routes/alias_routes.py` (Ligne 24) : `str(data)` est loggué directement, sans nettoyage préalable.

## Capture Frontend
- **Erreurs Synchrones (React)** : Le composant `src/ErrorBoundary.tsx` ne fait que de la journalisation locale (`console.error`). L'intégration vers un outil type Sentry est commentée (lignes 25-26).
- **Erreurs Réseau** : Dans `src/services/api.ts`, les erreurs des requêtes asynchrones déclenchent un `toast` UI (ligne 150), mais elles ne sont pas centralisées ni envoyées vers un service de télémétrie.

## Plan d'Action

1. **Backend - Sanitization & Sécurité** :
   - Remplacer immédiatement les `str(data)` dans les `logger.debug` des routes par des messages d'action statiques (ex: `logger.debug(f"Création réussie de l'utilisateur {user_created.id}")`).
   - S'il faut vraiment logger le contenu des modèles, privilégier `.model_dump(exclude={'password', 'email', 'hashed_password'})`.
2. **Backend - Traçabilité** :
   - Intégrer un package comme `asgi-correlation-id` pour injecter un Header ID.
   ```python
   from asgi_correlation_id import CorrelationIdMiddleware
   app.add_middleware(CorrelationIdMiddleware)
   ```
   - Modifier `logging_config.py` pour injecter `%correlation_id%` dans le formatteur de logs `standard`.
3. **Frontend - Centralisation** :
   - Décommenter `captureException(error, { extra: errorInfo })` dans `ErrorBoundary.tsx`.
   - Intercepter et remonter les `ApiError` dans `src/services/api.ts` (catch block) vers le service de centralisation.
