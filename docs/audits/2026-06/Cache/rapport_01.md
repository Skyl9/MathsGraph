# Rapport d'Audit : Stratégie de Cache Redis (Rapport 01)

## Résumé exécutif
La stratégie de cache actuelle est centralisée autour d'une clé unique (`mathgraph:data`) qui stocke l'intégralité du graphe, invalidée manuellement lors de mutations sur les concepts, relations et layouts. Bien que ce cache soit fonctionnel pour la route principale du graphe (TTL adéquat de 24h), l'audit a révélé deux lacunes majeures :
1. De nombreuses routes de lecture lourdes (notamment le détail d'un concept) ne bénéficient d'aucune couverture de cache et sollicitent l'ORM à chaque appel.
2. Une importante faille d'invalidation (Stale Data) est présente lors de la modification des entités secondaires. Leurs services respectifs omettent d'invalider le cache du graphe, ce qui conduit à y conserver des métadonnées obsolètes.

## Couverture de Cache Manquante
Les endpoints lourds suivants tapent directement en base de données et devraient être mis en cache :
- **`GET /concept/{concept_id}`** : Effectue de nombreuses jointures pour charger un concept complet (relations, tags, alias, sources, etc.).
  *Action :* Mettre en cache avec une clé déterministe type `mathgraph:concept:{concept_id}`.
- **`GET /getAllConceptName`** : Récupère tous les concepts de la base de données.
- **`GET /search/advanced` et `GET /search/quick`** : Requêtes de recherche textuelle peu sujettes aux changements en temps réel, pouvant être mises en cache court (ex: 5 minutes).

## Audit des TTL
- Le seul objet actuellement mis en cache est le graphe principal (`mathgraph:data`).
- Son TTL est correctement configuré à **86400 secondes (24h)** dans la route `/graph`, ce qui est très pertinent car les mutations déclenchent une invalidation asynchrone avant péremption.
- Lors de l'implémentation de la couverture manquante, appliquer un TTL standard d'une journée pour les clés de concept individuelles.

## Faille d'Invalidation (Stale Data)
Les méthodes de mutation suivantes **omettent d'invalider la clé Redis `mathgraph:data`**. Toute modification via ces méthodes ne sera pas répercutée dans le graphe et restera obsolète côté frontend tant que le TTL de 24h n'aura pas expiré ou qu'un concept n'aura pas été modifié manuellement :

| Fichier | Fonction (Mutation) | Impact |
| --- | --- | --- |
| `app/services/category_service.py` | `update_category`, `add_category` | Stale Data sur les catégories |
| `app/services/mathematicien_service.py` | `update_mathematicien`, `add_mathematicien` | Stale Data sur les mathématiciens |
| `app/services/tags_service.py` | `create_new_tag`, `add_tag_to_concept`, `remove_tag_from_concept` | Stale Data sur les tags |
| `app/services/type_service.py` | `update_type`, `add_type` | Stale Data sur les types |
| `app/services/source_service.py` | `create_source` | Stale Data sur les sources |

## Recommandations

1. **Intégration d'un utilitaire d'invalidation** : Ajouter `await redis_db.delete("mathgraph:data")` à la fin des méthodes de mutation signalées ci-dessus. Si la mise en cache de `mathgraph:concept:{id}` est implémentée, ne pas oublier d'invalider cette clé lors des relations directes.

2. **Standardisation via un Décorateur (Optionnel mais recommandé)**
Afin d'éviter d'oublier l'invalidation, il est possible d'utiliser un décorateur `@cache(ttl=86400)` sur les routes de lecture qui le nécessitent :

```python
from functools import wraps
from app.core.redis_client import redis_db
import json

def cache_response(key_prefix: str, ttl: int = 86400):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            concept_id = kwargs.get("concept_id")
            cache_key = f"{key_prefix}:{concept_id}" if concept_id else key_prefix

            cached_data = await redis_db.get(cache_key)
            if cached_data:
                return json.loads(cached_data)

            result = await func(*args, **kwargs)
            # Vérifier que result est bien sérialisable (modèle Pydantic / Dict)
            await redis_db.set(cache_key, json.dumps(result), ex=ttl)
            return result
        return wrapper
    return decorator
```
