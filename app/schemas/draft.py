from pydantic import BaseModel
from typing import Optional, Any
from datetime import datetime
from uuid import UUID


class DraftCreate(BaseModel):
    concept_id: Optional[int] = None
    draft_data: dict[str, Any]
    base_global_version: Optional[int] = None
    agent_summary: Optional[str] = None


class DraftUpdate(BaseModel):
    draft_data: dict[str, Any]
    base_global_version: Optional[int] = None
    agent_summary: Optional[str] = None


class DraftResponse(BaseModel):
    id: int
    user_id: UUID
    concept_id: Optional[int]
    draft_data: dict[str, Any]
    status: str = "draft"
    mcp_token_id: Optional[UUID] = None
    agent_summary: Optional[str] = None
    base_global_version: Optional[int] = None
    reviewed_by: Optional[UUID] = None
    reviewed_at: Optional[datetime] = None
    review_note: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
