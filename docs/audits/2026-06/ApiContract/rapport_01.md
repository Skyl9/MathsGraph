# Rapport d'Audit : Cohérence du Contrat API

## Résumé exécutif

L'audit de la structure RESTful de l'API révèle que bien que le format des réponses soit globalement homogène (utilisation systématique d'une structure `{"success", "data", "error", "meta"}`), de nombreuses entorses aux conventions REST standard dégradent l'expérience développeur (DX).

**Sévérité globale** : Moyenne.

**Top 3 des problèmes les plus récurrents** :
1. **Ressources au singulier** : Utilisation du singulier au lieu du pluriel pour les URL de base (ex: `/concept`, `/category`, `/user`).
2. **Codes HTTP inappropriés** : Les opérations de création (`POST`) renvoient un `200 OK` au lieu de `201 Created`, et les suppressions (`DELETE`) renvoient `200 OK` au lieu de `204 No Content`.
3. **Absence de pagination sur les ressources massives** : Plusieurs routes listant des entités (ex: `/getAllConceptName`) ne sont pas paginées. De plus, les listes paginées (ex: `/admin/users`) ne renvoient pas le nombre total d'éléments dans la propriété `meta`, rendant la pagination frontend complexe.

---

## Conventions d'URL & Méthodes

L'audit a identifié plusieurs routes dont le nommage ne suit pas les standards RESTful (`kebab-case`, pluriel) ou qui embarquent des verbes dans l'URL.

| Chemin actuel | Méthode | Correction proposée |
| :--- | :--- | :--- |
| `/concept/{concept_id}` | GET | `/concepts/{concept_id}` |
| `/concept/rollback/{concept_id}` | PATCH | `/concepts/{concept_id}/rollback` (POST est souvent préféré pour des actions spécifiques) |
| `/getEditableFieldsOptions` | GET | `/concepts/editable-fields-options` |
| `/getAllConceptName` | GET | `/concepts` (avec requêtes de tri/filtrage) |
| `/category/{id_category}` | GET | `/categories/{id_category}` |
| `/mathematicien/{id_mathematicien}` | GET | `/mathematiciens/{id_mathematicien}` |
| `/user/favorite/{user_id}` | GET | `/users/{user_id}/favorites` |
| `/tags/concept` | POST | `/concepts/{concept_id}/tags` |
| `/tags/id/concept_id/{concept_id}` | GET | `/concepts/{concept_id}/tags/ids` |
| `/type/` | GET | `/types` |

---

## Codes HTTP

Les statuts HTTP utilisés ne sont pas suffisamment descriptifs pour les méthodes de création et de suppression.

- **Créations (201 au lieu de 200)** : Aucune route `POST` ne retourne le statut `201 Created`. (Ex: `POST /concept`, `POST /category`, `POST /tags`, `POST /user/favorite/{general_id}`).
- **Suppressions (204 au lieu de 200)** : Les routes `DELETE` (`/comments/{comment_id}`, `/tags/concept/{concept_id}/tag/{tag_id}`, `/user/favorite/{general_id}`) retournent `200 OK` avec `data: None` au lieu de `204 No Content`.

---

## Formatage & Pagination

- **Consistance de l'enveloppe** : Très bonne. Les requêtes retournent le format standardisé défini dans `Response`. De même, les erreurs HTTP remontent un format standard `{"success": False, "error": "...", "data": None}` via le gestionnaire global d'exceptions.
- **Paramètres de pagination** : Hétérogènes. `/admin/users` et `/admin/contents` utilisent `skip`/`limit`. `/recent-history` et `/comments/recent` utilisent uniquement `limit`.
- **Manque de Pagination** : Les endpoints globaux tels que `/type/`, `/category/`, `/mathematicien/`, et `/getAllConceptName` renvoient toutes les données d'un coup.
- **Propriété `meta`** : Le champ `meta` de la réponse est toujours défini à `None`. Il devrait être exploité pour inclure la pagination (`{"total": 150, "page": 1}`).

---

## Headers et Caching

- **Cache-Control** : Aucun header de mise en cache (`Cache-Control`) n'est présent sur les ressources statiques et peu volatiles comme les catégories (`/category`), les types (`/type`) ou les tags (`/tags/all`). Cela force les clients à récupérer systématiquement la liste complète, impactant les performances.

---

## Tableau récapitulatif

| Problème identifié | Sévérité | Recommandation |
| :--- | :--- | :--- |
| **URLs au singulier / verbes** | Haute | Renommer les préfixes de routeurs (`/concept` → `/concepts`) et remplacer les URL verbeuses par des standards REST. |
| **Statuts 201/204 manquants** | Moyenne | Mettre à jour les décorateurs `@router.post(status_code=status.HTTP_201_CREATED)` et `DELETE (204)`. |
| **Absence de Metadata (Pagination)** | Moyenne | Mettre à jour les requêtes et les schémas de réponse pour inclure le champ `meta` contenant le nombre total lors des retours de listes paginées. |
| **Requêtes de listes sans pagination** | Basse | Implémenter une pagination avec des paramètres par défaut sur `/type`, `/category`, etc., si le volume de données augmente. |
| **Absence de Cache-Control** | Basse | Ajouter des headers de cache pour les tables de référence (`types`, `catégories`, `tags`) pour soulager l'API. |
