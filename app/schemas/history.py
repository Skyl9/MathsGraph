from __future__ import annotations  # Activer les annotations différées (Python 3.7+)

from datetime import datetime
from typing import Optional, Any
from uuid import UUID

from pydantic import BaseModel, Field


class History(BaseModel):
    id: int = Field(description="L'identifiant unique de l'entrée d'historique.", examples=[1])
    concept_id: int = Field(description="L'identifiant du concept modifié.", examples=[42])
    modified_by: Optional[UUID] = Field(
        default=None,
        description="L'identifiant de l'utilisateur ayant fait la modification.",
        examples=["123e4567-e89b-12d3-a456-426614174000"],
    )
    modified_at: datetime = Field(
        description="La date et l'heure de la modification.", examples=["2026-06-25T14:30:00Z"]
    )
    field_modified: str = Field(description="Le nom du champ modifié.", examples=["enonce"])
    old_value: Any = Field(description="L'ancienne valeur du champ avant modification.", examples=["Ancien énoncé"])
    new_value: Any = Field(description="La nouvelle valeur du champ après modification.", examples=["Nouvel énoncé"])
    version_number: int = Field(description="Le numéro de version du concept.", examples=[5])
    global_version: int = Field(description="Le numéro de version globale de la base.", examples=[120])
    is_rollback: bool = Field(description="Indique si cette entrée représente un rollback.", examples=[False])
    note: Optional[str] = Field(
        default=None,
        description="Une note optionnelle justifiant la modification.",
        examples=["Correction d'une faute de frappe"],
    )
    changeset_id: Optional[UUID] = Field(
        default=None,
        description="L'identifiant du changeset auquel cette révision est rattachée.",
    )
    mcp_token_id: Optional[UUID] = Field(
        default=None,
        description="L'identifiant du jeton MCP ayant initié la modification, le cas échéant.",
    )
