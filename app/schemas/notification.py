from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from app.schemas.enums import NotificationEventType


class NotificationBase(BaseModel):
    message: str = Field(..., description="Message de la notification")
    is_read: bool = Field(False, description="Indique si la notification a été lue")
    concept_id: Optional[int] = Field(None, description="ID du concept associé")
    event_type: NotificationEventType = Field(
        NotificationEventType.concept_updated,
        description="Type structuré d'événement à l'origine de la notification",
    )
    actor_id: Optional[UUID] = Field(None, description="ID de l'utilisateur à l'origine de l'événement")
    metadata: Optional[dict[str, Any]] = Field(
        None,
        validation_alias=AliasChoices("event_metadata", "metadata"),
        description="Métadonnées JSONB associées à l'événement",
    )


class NotificationResponse(NotificationBase):
    id: int = Field(..., description="ID de la notification")
    user_id: UUID = Field(..., description="ID de l'utilisateur")
    created_at: datetime = Field(..., description="Date de création")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class NotificationUpdate(BaseModel):
    is_read: bool = Field(..., description="Nouvel état de lecture")
