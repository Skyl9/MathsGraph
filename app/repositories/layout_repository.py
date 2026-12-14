from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import selectinload
from app.db.models import Concept, ConceptMathematicien, Relation, Position
from app.schemas.enums import VueLayout


class LayoutRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_all_concepts_with_mathematicien(self):
        query = (
            select(Concept)
            .options(selectinload(Concept.mathematicien_links).joinedload(ConceptMathematicien.mathematicien))
            .order_by(Concept.id)
        )
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def get_all_edges(self):
        query = select(Relation.concept_source, Relation.concept_cible, Relation.relation_nature)
        result = await self.db.execute(query)
        return result.all()

    async def get_existing_positions(
        self, views: list[VueLayout]
    ) -> dict[tuple[VueLayout, int], tuple[float, float, float]]:
        query = select(Position.vue, Position.concept_id, Position.x, Position.y, Position.z).where(
            Position.vue.in_(views)
        )
        result = await self.db.execute(query)
        return {
            (VueLayout(row.vue), int(row.concept_id)): (float(row.x), float(row.y), float(row.z))
            for row in result.all()
        }

    async def upsert_positions(self, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        batch_size = 1000
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            stmt = pg_insert(Position).values(batch)
            stmt = stmt.on_conflict_do_update(
                index_elements=[Position.vue, Position.concept_id],
                set_={
                    "x": stmt.excluded.x,
                    "y": stmt.excluded.y,
                    "z": stmt.excluded.z,
                },
            )
            await self.db.execute(stmt)

    async def flush(self):
        await self.db.flush()
