# Rapport d'Audit Asynchrone - Concurrence

## Résumé exécutif
**Sévérité globale** : Élevée (Goulots d'étranglement majeurs sur des requêtes CPU-bound bloquant l'Event Loop et manque de parallélisation pour les accès BDD séquentiels).
L'API souffre particulièrement de calculs de graphes lourds exécutés de manière synchrone, ce qui paralyse l'Event Loop de FastAPI pendant le rendu. De nombreuses opportunités de `asyncio.gather` existent pour optimiser les temps de réponse sur les modifications complexes.

## I/O Bloquants Détectés (Event Loop Gelée)
1. **Fichier** : `app/services/layout_service.py`
   - **Lignes** : 44, 99
   - **Problème** : L'algorithme `nx.spring_layout` (NetworkX) est un traitement CPU-bound très lourd. Son exécution directe gèle l'API pour tous les autres utilisateurs pendant le calcul des coordonnées.
   - **Solution** : Déporter l'appel dans `run_in_threadpool` de FastAPI ou via `asyncio.to_thread()`.
2. **Fichier** : `app/services/layout_service.py`
   - **Lignes** : 86-97
   - **Problème** : Boucle itérative `for _ in range(50)` exécutant un algorithme de relaxation synchrone.
   - **Solution** : Déporter dans un thread avec le reste du calcul de layout.

## Oublis d'`await` (Coroutines non attendues)
- **Bilan** : Aucun oubli direct détecté dans l'arborescence inspectée (`app/services`, `app/api/routes`). Les dépendances FastAPI et les appels aux repos utilisent correctement `await`.

## Opportunités de Parallélisation (`asyncio.gather`)
1. **Fichier** : `app/services/concept_service.py` (Lignes 512-520)
   - **Problème** : Récupération des sources en série dans une boucle `for`.
   ```python
   # ❌ Anti-pattern :
   for s_data in new_value_raw:
       source = await self.repo.get_source_by_id(s_data["id"])
   ```
   - **Solution** :
   ```python
   # ✅ Bon pattern :
   tasks = [self.repo.get_source_by_id(s_data["id"]) for s_data in new_value_raw]
   sources = await asyncio.gather(*tasks)
   ```

2. **Fichier** : `app/services/concept_service.py` (Lignes 484-500, 539-540, 555-562)
   - **Problème** : Boucles d'insertions séquentielles dans `_update_relations`, `_update_aliases`, et `_update_foreign_names` (ex: `await self.repo.add(...)` itéré).
   - **Solution** : Rassembler ces ajouts dans un `gather` ou utiliser `self.repo.add_all(...)` en bulk sans boucle I/O.

3. **Fichier** : `app/services/concept_service.py` (Lignes 228-242)
   - **Problème** : Préfetche de dictionnaires indépendant exécuté de façon séquentielle.
   ```python
   # ❌ Anti-pattern :
   if math_ids: math_dict = await self.repo.get_math_dict(math_ids)
   if cat_ids: cat_dict = await self.repo.get_cat_dict(cat_ids)
   ```
   - **Solution** : Créer les tâches conditionnelles et les attendre d'un coup avec `asyncio.gather`.

4. **Fichier** : `app/services/admin_service.py` (Lignes 61-62)
   - **Problème** : Récupération d'entités indépendantes.
   ```python
   concepts = await self.repo.get_recent_activity_concepts(limit)
   users = await self.repo.get_recent_activity_users(limit)
   ```
   - **Solution** :
   ```python
   concepts, users = await asyncio.gather(
       self.repo.get_recent_activity_concepts(limit),
       self.repo.get_recent_activity_users(limit)
   )
   ```
