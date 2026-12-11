# Rapport d'Audit de Sécurité : Strictesse Pydantic (JSON Parsing DoS)

## Résumé exécutif
L'audit des schémas Pydantic du backend de MathGraph (dossier `app/schemas/`) révèle une absence quasi-totale de limites strictes sur les entrées utilisateurs. Presque tous les champs de type chaîne de caractères (`str`) et les listes (`list`) manquent de contraintes `max_length`. Cette permissivité expose directement l'API à des attaques de type **Déni de Service (DoS) par saturation de parsing JSON**, permettant potentiellement à un attaquant d'envoyer des payloads massifs pour saturer la RAM du serveur ou la base de données PostgreSQL.

## Champs Textes sans Limite (`max_length`)
Voici une liste non-exhaustive des champs `str` vulnérables identifiés :

- **`app/schemas/auth.py`** & **`app/schemas/user.py`** :
  - `UserCreate` : `username`, `password` (possède `min_length`, mais pas de `max_length`).
  - `UserUpdate` : `password`
  - `UpdateUser` : `field`, `value`
  - `CommentIn` (dans `comments.py`) : `username`, `content`, `field`
- **`app/schemas/concept.py`** :
  - `ConceptBase` : `nom`, `enonce` (texte riche, vulnérable si sans limite !), `demonstration`, `type`
  - `RollbackConcept` : `field_modified`, `username`
  - `ConceptName` : `nom`
- **`app/schemas/mathematicien.py`** :
  - `MathematicienBase` : `nom`, `biographie`, `nationalite`, `url`, `recompense`, `epoque`
- **`app/schemas/source.py`** :
  - `SourceBase` : `titre`, `auteur`, `url`, `type`, `details`
- **`app/schemas/tags.py`** :
  - `TagsCreate` : `tag_name`

## Listes sans Limite (`max_length`)
Les collections suivantes manquent de contraintes de taille, ce qui peut mener à un "List parsing DoS" :

- **`app/schemas/concept.py`** :
  - `ConceptResponse` : `aliases` (`List[str]`), `noms_etrangers` (`List[Dict]`)
- **`app/schemas/mathematicien.py`** :
  - `MathematicienBase` : `domaines` (`List[str]`)

## Expressions Régulières Manquantes
Certains champs formatés devraient faire l'objet de validations strictes via le paramètre `pattern` de Pydantic :

- **Noms d'utilisateur (`username`)** : Devrait rejeter les caractères spéciaux et limiter le charset autorisé.
- **Types/Catégories** : Des champs comme `type` (dans `Favorite`, `ConceptBase`, etc.) ou `field` (dans `UpdateUser`) gagneraient à utiliser des Enums stricts au lieu de simples strings, ou du moins une regex validant un format kebab-case ou snake_case.
- **URLs** : `avatar_url` et `url` doivent utiliser le type `AnyUrl` ou un `pattern` spécifique au lieu d'un `str` générique.

## Snippets de Remédiation

### 1. Limiter les champs `str` standards
```python
from pydantic import BaseModel, Field
from typing import Optional

class ConceptBase(BaseModel):
    # Limite courte pour un titre
    nom: str = Field(..., max_length=150, description="Le nom du concept mathématique.")

    # Limite large mais finie pour le texte riche/LaTeX
    enonce: Optional[str] = Field(
        default=None,
        max_length=50000,
        description="L'énoncé formel du concept."
    )
```

### 2. Valider et borner les mots de passe et usernames
```python
class UserCreate(UserBase):
    username: str = Field(
        ...,
        min_length=3,
        max_length=50,
        pattern=r"^[a-zA-Z0-9_-]+$",
        description="Nom d'utilisateur unique"
    )
    password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="Mot de passe de l'utilisateur"
    )
```

### 3. Restreindre la taille des listes
```python
class MathematicienBase(BaseModel):
    domaines: Optional[List[str]] = Field(
        default=[],
        max_length=20, # Limite à 20 domaines max
        description="Les domaines d'expertise du mathématicien."
    )
```
