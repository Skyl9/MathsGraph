# Rapport de Sécurité 02 - Audit Rate Limiting & Anti-Scraping

## 1. Résumé Exécutif
L'audit du backend (FastAPI) révèle que le module `slowapi` est correctement configuré et appliqué sur la plupart des routes d'authentification majeures (login, register, demande de reset). Cependant, l'écrasante majorité des routes métier (recherche, concepts, commentaires, relations) est dépourvue de toute limitation. Cela expose l'API de MathGraph à trois risques majeurs :
1. **Scraping massif** : Exfiltration de la base de données via les endpoints de recherche et les listes globales.
2. **Spam et corruption de données** : Création massive de concepts, commentaires ou relations non régulée.
3. **Attaques DoS applicatives** : Surcharge de la base de données via des requêtes lourdes non limitées.

## 2. Tableau des Vulnérabilités (Rate Limiting)

| Route | Méthode | Type (Auth, Scraping, Spam) | Limite Actuelle | Recommandation/Statut |
|---|---|---|---|---|
| `/password-reset/confirm` | POST | Auth / Brute force | **Aucune** | 🔴 Ajouter `5/minute` |
| `/search/quick` | GET | Scraping / Heavy Read | **Aucune** | 🔴 Ajouter `60/minute` |
| `/search/advanced` | POST | Scraping / Heavy Read | **Aucune** | 🔴 Ajouter `60/minute` |
| `/concept/{concept_id}` | GET | Scraping / Heavy Read | **Aucune** | 🟡 Ajouter `100/minute` |
| `/getAllConceptName` | GET | Scraping / Enumération | **Aucune** | 🔴 Ajouter `60/minute` |
| `/recent-history` | GET | Scraping | **Aucune** | 🟡 Ajouter `100/minute` |
| `/graph` | GET | Scraping / Heavy Read | **Aucune** | 🟡 Ajouter `120/minute` |
| `/concept` | POST | Spam / Mutation | **Aucune** | 🔴 Ajouter `20/minute` |
| `/concept/{concept_id}` | PATCH | Spam / Mutation | **Aucune** | 🔴 Ajouter `20/minute` |
| `/concept/rollback/{concept_id}`| PATCH | Spam / Mutation | **Aucune** | 🔴 Ajouter `10/minute` |
| `/comments/{concept_id}` | POST | Spam / Mutation | **Aucune** | 🔴 Ajouter `20/minute` |
| `/comments/{comment_id}` | PATCH | Spam / Mutation | **Aucune** | 🔴 Ajouter `20/minute` |
| `/relation` | POST | Spam / Mutation | **Aucune** | 🔴 Ajouter `20/minute` |

*Note: Les endpoints de `/register`, `/token` et `/password-reset/request` sont correctement limités dans `auth_routes.py`.*

## 3. Recommandations d'Implémentation

Pour corriger ces vulnérabilités, il faut importer le `limiter` depuis `app.core.limiter` et appliquer le décorateur `@limiter.limit("X/minute")` sur la route.
**Attention :** `slowapi` exige que l'objet `Request` de FastAPI soit passé dans les paramètres de la fonction de la route.

**Exemple de correction pour `/search/quick` :**

```python
from fastapi import Request
from app.core.limiter import limiter

@router.get("/quick")
@limiter.limit("60/minute") # Ajout du limiter
async def quick_search(
    request: Request,       # Obligatoire pour slowapi
    q: str,
    db: AsyncSession = Depends(get_db)
):
    # ...
```
