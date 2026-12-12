from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID as PyUUID
from app.repositories.draft_repository import DraftRepository
from app.services.concept_service import ConceptService
from app.schemas.draft import DraftCreate, DraftUpdate
from app.core.exceptions import NotFoundException, ForbiddenException, ConflictException
from app.schemas.concept import ConceptCreate


class DraftService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = DraftRepository(db)

    async def get_my_drafts(self, user_id: PyUUID):
        return await self.repo.get_drafts_by_user(user_id)

    async def get_draft(self, draft_id: int, user_id: PyUUID):
        draft = await self.repo.get_draft_by_id(draft_id)
        if not draft:
            raise NotFoundException(detail="Brouillon introuvable")
        if draft.user_id != user_id:
            raise ForbiddenException(detail="Ce brouillon ne vous appartient pas")
        return draft

    async def create_draft(self, user_id: PyUUID, data: DraftCreate):
        return await self.repo.create_draft(
            user_id,
            data.concept_id,
            data.draft_data,
            base_global_version=data.base_global_version,
            agent_summary=data.agent_summary,
        )

    async def update_draft(self, draft_id: int, user_id: PyUUID, data: DraftUpdate):
        draft = await self.get_draft(draft_id, user_id)
        return await self.repo.update_draft(
            draft.id,
            data.draft_data,
            base_global_version=data.base_global_version,
            agent_summary=data.agent_summary,
        )

    async def publish_draft(self, draft_id: int, user_id: PyUUID, username: str):
        draft = await self.get_draft(draft_id, user_id)
        if draft.status not in ("draft", "pending_review"):
            raise ConflictException(detail=f"Le brouillon ne peut pas être publié (statut actuel : {draft.status})")

        concept_service = ConceptService(self.db)

        if draft.concept_id:
            await concept_service.apply_concept_changeset(
                concept_id=draft.concept_id,
                changes=draft.draft_data,
                username=username,
                edit_source="draft",
                summary=draft.agent_summary,
                mcp_token_id=draft.mcp_token_id,
                base_global_version=draft.base_global_version,
            )
        else:
            create_data = ConceptCreate(**draft.draft_data)
            await concept_service.create_concept(create_data, username)

        await self.repo.mark_draft_approved(draft.id, reviewed_by=user_id)
        return {"message": "Brouillon publié avec succès"}

    async def delete_draft(self, draft_id: int, user_id: PyUUID):
        draft = await self.get_draft(draft_id, user_id)
        await self.repo.delete_draft(draft.id)
