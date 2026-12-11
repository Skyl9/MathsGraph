# Rapport d'Audit du Schéma de Base de Données

## Résumé exécutif
L'audit du modèle relationnel (`app/db/models.py`) révèle une architecture SQLAlchemy solide, avec une bonne utilisation systématique de `back_populates` pour éviter les requêtes N+1.
Cependant, plusieurs risques ont été identifiés concernant les performances et la sécurité :
- 🔴 **Sécurité / Intégrité** : L'utilisation exclusive d'entiers auto-incrémentés comme clés primaires pour des entités sensibles (ex: `User.id`) expose au risque d'énumération (scraping). L'absence de stratégies `ON DELETE` explicites sur des clés étrangères liées aux utilisateurs (ex: `Comment.user_id`, `UserContribution.user_id`) bloquera la suppression de comptes ou entraînera des comportements non souhaités.
- 🟠 **Performance** : Un manque d'index sur de nombreuses clés étrangères, notamment dans les tables analytiques et de relations (`ConceptView`, `UserFavorite`, `Comment`), risque d'impacter fortement les performances des jointures lorsque le volume de données augmentera.
- 🟡 **Optimisation des Types** : Une utilisation abusive du type `Text` pour des champs intrinsèquement courts (noms, types, langues) et des `DateTime` naïfs (sans timezone) sur certaines colonnes.

## Performance & Indexation

Plusieurs clés étrangères nécessitent l'ajout explicite d'index :
- **Tables d'Analytics / Logs :**
  - `ConceptView` : `user_id` et `concept_id` (idéalement un index composé si recherchés ensemble).
  - `UserContribution` : `user_id`, `concept_id`.
- **Tables de Relations Métier :**
  - `UserFavorite` : `user_id`, `concept_id`, `category_id`, `mathematicien_id`, `type_id`.
  - `ConceptVersion` : `modified_by`.
  - `ForeignName` : `concept_id` et potentiellement un index composé `(concept_id, langue)`.

*Snippet de code recommandé (exemple pour UserFavorite) :*
```python
__table_args__ = (
    Index("idx_user_favorites_user_id", "user_id"),
    Index("idx_user_favorites_concept_id", "concept_id"),
    # ...
)
```

## Optimisation des Types

- **Utilisation abusive de `Text` :** Remplacer `Text` par `String(length=X)` pour :
  - `Category.nom`, `Mathematicien.nom`, `Type.type`, `Concept.nom`, `Alias.alias`.
  - `ForeignName.nom_etranger`, `ForeignName.langue` (ex: `String(10)`).
  - `Relation.type_relation` (pourrait même être un `Enum`).
- **Risque de Scraping (Énumération) :** Remplacer `Integer` par des `UUID` pour la clé primaire de la table `User` et, si nécessaire, d'autres entités sensibles (`UserSession`, etc.).
- **Timezones :** Les colonnes suivantes utilisent un `DateTime` naïf (sans fuseau horaire) contrairement au reste du schéma :
  - `Concept.date_modification`
  - `Relation.date_relation`
  *Recommandation : utiliser `DateTime(timezone=True)`.*

## Intégrité Référentielle

Il est crucial de définir le comportement en cas de suppression (`ON DELETE`) pour éviter les erreurs d'intégrité (IntegrityError) ou la perte involontaire de données (Cascade) :
- **Perte d'historique utilisateur (🔴) :**
  - `ConceptVersion.modified_by` : configurer sur `SET NULL` (pour garder la version même si l'utilisateur est supprimé).
  - `UserContribution.user_id` : configurer sur `SET NULL` pour ne pas perdre la trace de l'action.
- **Blocage de suppression (🟠) :**
  - `Comment.user_id` : aucune règle définie. Impossible de supprimer un compte utilisateur ayant commenté. Recommandation : un soft-delete (utilisateur "Supprimé") ou `SET NULL` si la colonne devient `Optional`.
  - `Concept.mathematicien_id`, `Concept.categorie_id`, `Concept.type_id` : Configurer sur `SET NULL` ou `RESTRICT`.

## Tableau Récapitulatif

| Niveau | Problème Identifié | Composant / Modèle | Recommandation |
|---|---|---|---|
| 🔴 Critique | Manque de stratégies `ON DELETE` sur les liens utilisateurs | `Comment`, `ConceptVersion`, `UserContribution` | Appliquer `ondelete="SET NULL"` pour préserver les contributions/logs lors de la suppression d'un utilisateur. |
| 🔴 Critique | Clés primaires en `Integer` pour les entités sensibles | `User`, `UserSession` | Migrer vers des `UUID` pour éviter l'énumération de profils via l'API. |
| 🟠 Modéré | Absence d'index sur de nombreuses `ForeignKey` | `ConceptView`, `UserFavorite`, `ForeignName`, etc. | Ajouter des index, notamment composites (ex: `(concept_id, langue)`), pour optimiser les jointures fréquentes. |
| 🟡 Optim | Sur-utilisation du type `Text` pour des chaînes courtes | `Category`, `Mathematicien`, `Type`, `ForeignName` | Utiliser `String(X)` pour optimiser le stockage et les index. |
| 🟡 Optim | `DateTime` naïfs (sans timezone) | `Concept`, `Relation` | Standardiser avec `DateTime(timezone=True)`. |
