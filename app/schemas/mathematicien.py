from datetime import date
from typing import Optional, List, Any

from pydantic import BaseModel, Field

from .base import TimestampModel
from .enums import YearPrecision


class MathematicienBase(BaseModel):
    nom: Optional[str] = Field(default=None, description="Le nom complet du mathématicien.", examples=["Isaac Newton"])
    biographie: Optional[str] = Field(
        default=None,
        description="Une courte biographie du mathématicien.",
        examples=["Physicien, mathématicien, astronome..."],
    )
    date_naissance: Optional[date] = Field(default=None, description="La date de naissance.", examples=["1643-01-04"])
    date_deces: Optional[date] = Field(default=None, description="La date de décès.", examples=["1727-03-31"])
    birth_year: Optional[int] = Field(
        default=None,
        description="L'année de naissance signée (négative pour av. J.-C., ex: -300).",
        examples=[-300],
    )
    death_year: Optional[int] = Field(
        default=None,
        description="L'année de décès signée (négative pour av. J.-C., ex: -212).",
        examples=[-212],
    )
    year_precision: Optional[YearPrecision] = Field(
        default=YearPrecision.exact,
        description="Précision des années (exact, circa, century, unknown).",
        examples=["circa"],
    )
    nationalite: Optional[str] = Field(
        default=None, description="La nationalité du mathématicien.", examples=["Anglais"]
    )
    domaines: Optional[List[str]] = Field(
        default=[],
        description="Les domaines d'expertise du mathématicien.",
        examples=[["Physique", "Mathématiques", "Astronomie"]],
    )
    url: Optional[str] = Field(
        default=None,
        description="URL vers une page externe (ex: Wikipédia).",
        examples=["https://fr.wikipedia.org/wiki/Isaac_Newton"],
    )
    recompense: Optional[str] = Field(
        default=None, description="Les récompenses notables obtenues.", examples=["Fellow of the Royal Society"]
    )
    epoque: Optional[str] = Field(
        default=None, description="L'époque historique à laquelle il a vécu.", examples=["XVIIe siècle"]
    )


class MathematicienResponse(MathematicienBase, TimestampModel):
    id: int = Field(description="L'identifiant unique du mathématicien.", examples=[1])


class MathematicienCreate(MathematicienBase):
    pass


class MathematicienXConcept(MathematicienBase, TimestampModel):
    id: int = Field(description="L'identifiant unique du mathématicien.", examples=[1])
    nombre_concepts: int = Field(
        default=0, description="Le nombre de concepts associés à ce mathématicien.", examples=[5]
    )


class MathematicienName(BaseModel):
    nom: str = Field(description="Le nom du mathématicien.", examples=["Isaac Newton"])
    id: int = Field(description="L'identifiant unique du mathématicien.", examples=[1])


class MathematicienUpdate(BaseModel):
    field: str = Field(description="Le champ à mettre à jour.", examples=["biographie"])
    value: Any = Field(description="La nouvelle valeur du champ.", examples=["Nouvelle biographie détaillée"])
    note: Optional[str] = Field(
        default=None,
        description="Note optionnelle justifiant la modification.",
        examples=["Correction de la biographie"],
    )
