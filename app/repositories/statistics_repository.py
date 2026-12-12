from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ConceptView


class StatisticsRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_views_for_concept(self, concept_id: int):
        query = select(
            func.coalesce(func.sum(ConceptView.view_count), 0).label("view_count"),
            func.coalesce(func.sum(ConceptView.auth_view_count), 0).label("unique_viewers"),
        ).where(ConceptView.concept_id == concept_id)
        result = await self.db.execute(query)
        return result.one()

    async def add_view(self, concept_id: int, is_authenticated: bool):
        view_date = datetime.now(timezone.utc).date()
        auth_inc = 1 if is_authenticated else 0
        stmt = (
            pg_insert(ConceptView)
            .values(
                concept_id=concept_id,
                view_date=view_date,
                view_count=1,
                auth_view_count=auth_inc,
            )
            .on_conflict_do_update(
                index_elements=[ConceptView.concept_id, ConceptView.view_date],
                set_={
                    "view_count": ConceptView.view_count + 1,
                    "auth_view_count": ConceptView.auth_view_count + auth_inc,
                },
            )
        )
        await self.db.execute(stmt)
        await self.db.commit()
