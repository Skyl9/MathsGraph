import logging
from uuid import UUID as PyUUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.statistics_repository import StatisticsRepository
from app.utils.db_utils import get_id_by_field

logger = logging.getLogger(__name__)


class StatisticsService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = StatisticsRepository(db)

    async def get_concept_views(self, concept_id: int):
        # Vérifier que le concept existe
        await get_id_by_field(self.db, "concepts", "id", concept_id, "Concept not found")

        row = await self.repo.get_views_for_concept(concept_id)

        if row.view_count > 0:
            return {"total_views": int(row.view_count), "unique_viewers": int(row.unique_viewers)}
        return {"total_views": 0, "unique_viewers": 0}

    async def add_concept_view(self, concept_id: int, user_id: PyUUID | None = None):
        # Vérifier que le concept existe
        await get_id_by_field(self.db, "concepts", "id", concept_id, "Concept not found")

        await self.repo.add_view(concept_id=concept_id, is_authenticated=user_id is not None)
        return {"message": "Vue enregistrée"}
