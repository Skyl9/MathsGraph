# Audit OpenAPI : FastAPI & Pydantic

## 🎯 Synthèse

- **Routes FastAPI** : 100% de conformité ! Les 60+ routes examinées possèdent toutes un `summary`, une `description` et un `response_model` explicite. Un travail exemplaire garantissant une excellente expérience développeur.
- **Schémas Pydantic** : Excellente couverture globale sur les types scalaires. Cependant, **4 modèles** possèdent des attributs complexes (listes, dictionnaires ou modèles imbriqués) qui manquent d'exemples (`examples=[...]`), et aucun modèle ne fournit d'exemples complets de payload via `model_config`.

---

## 🔍 Détail des anomalies Pydantic

### 1. `app/schemas/concept.py`
Le modèle `ConceptResponse` manque d'exemples sur ses relations imbriquées. L'attribut `noms_etrangers` (typé `List[Dict]`) est particulièrement problématique car OpenAPI ne pourra déduire aucun schéma ou exemple sans précision pour le dictionnaire interne.

**Attributs concernés :**
- `mathematicien`
- `categorie`
- `sources`
- `relations`
- `noms_etrangers` (Critique)
- `tags`

**Correction suggérée pour `noms_etrangers` :**
```python
# app/schemas/concept.py
class ConceptResponse(ConceptBase):
    # ...
    noms_etrangers: Optional[List[Dict]] = Field(
        default=[],
        description="Les traductions ou noms étrangers du concept.",
        examples=[[{"nom": "Pythagorean theorem", "langue": "en", "pays": "Royaume-Uni", "notes": "Appellation commune"}]]
    )
```

### 2. `app/schemas/admin.py`
Le modèle `ApiAnalytics` manque d'exemples explicites pour illustrer le contenu de ses listes d'objets imbriqués.

**Attributs concernés :**
- `top_routes`
- `weekly_hits`

### 3. `app/schemas/relation.py`
Le modèle `RelationResponse` manque d'exemples pour les concepts liés.

**Attributs concernés :**
- `concept_source`
- `concept_cible`

### 4. `app/schemas/search.py`
Le modèle `AdvancedSearchPayload` inclut un sous-modèle sans exemple complet pour illustrer l'objet.

**Attributs concernés :**
- `filters`

---

## 🛠 Recommandation globale

Bien que l'ajout d'exemples champ par champ (`Field(examples=[...])`) soit très bien implémenté pour les données primitives, l'utilisation d'une propriété `model_config` avec un bloc `json_schema_extra` sur la classe entière est la meilleure pratique pour documenter un payload complet contenant des objets imbriqués.

**Exemple de bonne pratique sur `ConceptResponse` :**
```python
class ConceptResponse(ConceptBase):
    # ... déclaration des champs ...

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "id": 42,
                    "nom": "Théorème de Pythagore",
                    "type": "Théorème",
                    "noms_etrangers": [
                        {"nom": "Pythagorean theorem", "langue": "en", "pays": "UK"}
                    ],
                    "tags": [{"id": 1, "tag": "Géométrie"}],
                    "mathematicien": {"id": 1, "mathematicien": "Pythagore de Samos"}
                }
            ]
        }
    }
```
