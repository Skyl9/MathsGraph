from __future__ import annotations  # Activer les annotations différées (Python 3.7+)
from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from typing import Optional, List
from datetime import datetime

from typing import TYPE_CHECKING

from .enums import YearPrecision, FormalizationMaturityLevel

if TYPE_CHECKING:
    from relation import RelationResponse
    from source import SourceResponse
    from tags import Tag


class ConceptBase(BaseModel):
    nom: str = Field(description="Le nom du concept mathématique.", examples=["Théorème de Pythagore"])
    enonce: Optional[str] = Field(
        default=None,
        description="L'énoncé formel du concept.",
        examples=[
            "Dans un triangle rectangle, le carré de l'hypoténuse est égal à la somme des carrés des deux autres côtés."
        ],
    )
    demonstration: Optional[str] = Field(
        default=None,
        description="La démonstration mathématique du concept.",
        examples=["Soit un triangle ABC rectangle en A..."],
    )
    verification: Optional[bool] = Field(
        default=False, description="Indique si le concept a été vérifié par un pair.", examples=[True]
    )
    type: Optional[str] = Field(
        default=None, description="Le type du concept (ex: théorème, lemme, conjecture).", examples=["Théorème"]
    )
    origin_year: Optional[int] = Field(
        default=None,
        description="Année d'origine historique signée (négative pour av. J.-C., ex: -300).",
        examples=[-300],
    )
    year_precision: Optional[YearPrecision] = Field(
        default=YearPrecision.unknown,
        description="Précision de l'année d'origine (exact, circa, century, unknown).",
        examples=["circa"],
    )
    summary_intuitive: Optional[str] = Field(
        default=None,
        description="Résumé intuitif et vulgarisé du concept.",
    )
    historical_context: Optional[str] = Field(
        default=None,
        description="Contexte historique de la découverte ou formalisation du concept.",
    )


class RollbackConcept(BaseModel):
    version_number: int = Field(description="Le numéro de la version à restaurer.", examples=[2])
    field_modified: str = Field(description="Le nom du champ qui a été modifié.", examples=["enonce"])
    username: str = Field(description="Le nom de l'utilisateur ayant demandé le rollback.", examples=["admin"])


class ConceptMathematicienInput(BaseModel):
    mathematicien_id: int = Field(description="L'identifiant du mathématicien.", examples=[1])
    attribution_role: str = Field(
        default="auteur", description="Rôle d'attribution (ex: auteur, co-auteur, formalisateur).", examples=["auteur"]
    )
    display_order: int = Field(default=0, description="Ordre d'affichage (0 pour le principal).", examples=[0])


class ConceptCreate(ConceptBase):
    mathematicien_id: Optional[int] = Field(
        default=None, description="L'identifiant du mathématicien principal associé au concept.", examples=[1]
    )
    mathematiciens: Optional[List[ConceptMathematicienInput]] = Field(
        default=None, description="Liste des mathématiciens associés avec leurs rôles et ordre."
    )
    category_id: Optional[int] = Field(
        default=None,
        validation_alias=AliasChoices("category_id", "categorie_id"),
        description="L'identifiant de la catégorie du concept.",
        examples=[5],
    )

    model_config = ConfigDict(populate_by_name=True)


class Mathematicien(BaseModel):
    id: int = Field(description="L'identifiant unique du mathématicien.", examples=[1])
    mathematicien: str = Field(description="Le nom complet du mathématicien.", examples=["Pythagore de Samos"])


class ConceptMathematicienItem(BaseModel):
    id: int = Field(description="L'identifiant unique du mathématicien.", examples=[1])
    mathematicien: str = Field(description="Le nom complet du mathématicien.", examples=["Pythagore de Samos"])
    attribution_role: str = Field(default="auteur", description="Le rôle du mathématicien.", examples=["auteur"])
    display_order: int = Field(default=0, description="Ordre d'affichage.", examples=[0])


class Categorie(BaseModel):
    id: int = Field(description="L'identifiant unique de la catégorie.", examples=[5])
    category: str = Field(description="Le nom de la catégorie.", examples=["Géométrie"])


class ConceptName(BaseModel):
    nom: str = Field(description="Le nom du concept.", examples=["Théorème de Pythagore"])
    id: int = Field(description="L'identifiant unique du concept.", examples=[42])


class ConceptFormalizationSummary(BaseModel):
    maturity_level: FormalizationMaturityLevel = Field(
        default=FormalizationMaturityLevel.none,
        description="Palier de formalisation Lean 4.",
        examples=["proof_verified"],
    )
    mathlib_identifier: Optional[str] = Field(
        default=None,
        description="Identifiant qualifié dans Mathlib4.",
        examples=["EuclideanGeometry.dist_sq_eq_dist_sq_add_dist_sq"],
    )
    doc_gen4_url: Optional[str] = Field(
        default=None,
        description="URL vers la documentation doc-gen4.",
    )
    lean_toolchain: Optional[str] = Field(
        default=None,
        description="Toolchain Lean 4 utilisée pour la vérification.",
        examples=["leanprover/lean4:v4.12.0"],
    )
    mathlib_commit: Optional[str] = Field(
        default=None,
        description="Commit Mathlib4 de référence.",
    )
    source_sha256: Optional[str] = Field(
        default=None,
        description="Condensat SHA-256 du code Lean 4 vérifié.",
    )
    axioms_used: Optional[List[str]] = Field(
        default=None,
        description="Axiomes Lean utilisés lors de la compilation.",
    )
    verified_at: Optional[datetime] = Field(
        default=None,
        description="Horodatage de la dernière vérification Lean 4 réussie.",
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        description="Horodatage de la dernière mise à jour de la formalisation.",
    )


class ConceptForeignNameItem(BaseModel):
    id: Optional[int] = Field(default=None, description="L'identifiant unique de la traduction.", examples=[1])
    translated_name: str = Field(description="Nom traduit du concept.", examples=["Pythagorean theorem"])
    language_code: str = Field(description="Code de la langue (ISO 639-1).", examples=["en"])


class ConceptResponse(ConceptBase):
    id: int = Field(description="L'identifiant unique du concept.", examples=[42])
    mathematicien: Optional[Mathematicien] = Field(
        default=None, description="Les informations du mathématicien principal (display_order = 0)."
    )
    mathematiciens: List[ConceptMathematicienItem] = Field(
        default_factory=list, description="Liste ordonnée des mathématiciens associés au concept."
    )
    categorie: Optional[Categorie] = Field(default=None, description="La catégorie du concept.")
    sources: Optional[List["SourceResponse"]] = Field(default=[], description="Les sources associées au concept.")
    aliases: Optional[List[str]] = Field(
        default=[], description="Les alias ou autres noms du concept.", examples=[["Théorème de la corde"]]
    )
    relations: Optional[List["RelationResponse"]] = Field(
        default=[], description="Les relations avec d'autres concepts."
    )
    noms_etrangers: Optional[List[ConceptForeignNameItem]] = Field(
        default=[], description="Les traductions ou noms étrangers du concept."
    )
    date_modification: Optional[datetime] = Field(
        default=None, description="La date de la dernière modification.", examples=["2026-06-25T14:30:00Z"]
    )
    tags: Optional[List["Tag"]] = Field(default=[], description="Les tags associés au concept.")
    formalization: Optional[ConceptFormalizationSummary] = Field(
        default=None, description="Résumé optionnel de la formalisation Lean 4."
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "id": 42,
                    "nom": "Théorème de Pythagore",
                    "enonce": "Dans un triangle rectangle, le carré de l'hypoténuse est égal à la somme des carrés des deux autres côtés.",
                    "demonstration": "Soit un triangle ABC rectangle en A...",
                    "verification": True,
                    "type": "Théorème",
                    "mathematicien": {"id": 1, "mathematicien": "Pythagore de Samos"},
                    "categorie": {"id": 5, "category": "Géométrie"},
                    "sources": [{"id": 1, "source": "Livre I des Éléments d'Euclide"}],
                    "aliases": ["Théorème de la corde"],
                    "relations": [
                        {
                            "id": 10,
                            "type_relation": "implication",
                            "concept_cible": {"id": 8, "nom": "Axiome d'Euclide"},
                        }
                    ],
                    "noms_etrangers": [{"id": 1, "translated_name": "Pythagorean theorem", "language_code": "en"}],
                    "date_modification": "2026-06-25T14:30:00Z",
                    "tags": [{"id": 1, "tag": "Géométrie"}],
                }
            ]
        }
    }


class WantedConcept(BaseModel):
    id: int = Field(description="L'identifiant unique du concept.")
    nom: str = Field(description="Le nom du concept.")
    categorie: Optional[str] = Field(default=None, description="La catégorie du concept.")
    missing_fields: List[str] = Field(description="Liste des champs manquants (ex: demonstration, sources).")
