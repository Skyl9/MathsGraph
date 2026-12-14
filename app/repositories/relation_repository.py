from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text
from app.db.models import Concept, Relation


class RelationRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_concept_id_by_name(self, name: str):
        query = select(Concept.id).where(func.trim(Concept.nom) == name.strip())
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_relation_id(self, source_id: int, cible_id: int, type_relation: str | None = None):
        query_rel = select(Relation.id).where(
            Relation.concept_source == source_id,
            Relation.concept_cible == cible_id,
        )
        if type_relation is not None:
            query_rel = query_rel.where(Relation.type_relation == type_relation)
        res_rel = await self.db.execute(query_rel)
        return res_rel.scalar_one_or_none()

    async def has_deductive_path(self, start_id: int, target_id: int) -> bool:
        """Vérifie s'il existe un chemin orienté déductif de start_id vers target_id."""
        if start_id == target_id:
            return True
        stmt = text(
            """
            WITH RECURSIVE reach(node_id) AS (
                SELECT concept_cible
                FROM relations
                WHERE concept_source = :start_id
                  AND relation_nature = 'deductive'
                UNION
                SELECT r.concept_cible
                FROM relations r
                JOIN reach ON r.concept_source = reach.node_id
                WHERE r.relation_nature = 'deductive'
            )
            SELECT 1 FROM reach WHERE node_id = :target_id LIMIT 1
            """
        )
        res = await self.db.execute(stmt, {"start_id": start_id, "target_id": target_id})
        return res.scalar_one_or_none() is not None

    async def add(self, relation: Relation):
        self.db.add(relation)
        await self.db.flush()
