from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from typing import Optional
from .base import TimestampModel


class NomEtrangerBase(BaseModel):
    translated_name: str = Field(
        validation_alias=AliasChoices("translated_name", "nom_etranger", "Nom_étranger", "nom"),
        description="Le nom du concept dans la langue étrangère.",
        examples=["Pythagorean theorem"],
    )
    language_code: str = Field(
        validation_alias=AliasChoices("language_code", "langue"),
        description="Le code ISO ou le nom de la langue.",
        examples=["en"],
    )
    pays: Optional[str] = Field(
        default=None, description="Le pays d'origine de cette appellation.", examples=["Royaume-Uni"]
    )
    notes: Optional[str] = Field(
        default=None,
        description="Des notes explicatives sur ce nom étranger.",
        examples=["Appellation commune dans le monde anglo-saxon"],
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class NomEtrangerCreate(NomEtrangerBase):
    concept_id: int = Field(description="L'identifiant du concept associé.", examples=[42])


class NomEtrangerResponse(NomEtrangerBase, TimestampModel):
    id: int = Field(description="L'identifiant unique de l'entrée.", examples=[1])
