from app.core.redis_client import invalidate_graph_cache
import logging
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.schemas import CreateRelation
from app.schemas.enums import RelationNature
from app.db.models import Relation
from app.repositories.relation_repository import RelationRepository


logger = logging.getLogger(__name__)

DEDUCTIVE_RELATION_TYPES = frozenset({"utilise", "implication"})
HORIZONTAL_RELATION_TYPES = frozenset({"equivalence", "reciproque"})


def infer_relation_nature(type_relation: str) -> str:
    """Déduit la nature ontologique ('deductive' ou 'horizontal') à partir du type de relation."""
    if type_relation in DEDUCTIVE_RELATION_TYPES:
        return RelationNature.deductive.value
    if type_relation in HORIZONTAL_RELATION_TYPES:
        return RelationNature.horizontal.value
    raise BadRequestException(detail=f"Type de relation inconnu : {type_relation}")


class RelationService:
    def __init__(self, db: AsyncSession):
        self.repo = RelationRepository(db)

    async def ensure_no_deductive_cycle(self, source_id: int, cible_id: int, type_relation: str) -> str:
        """Valide la nature de la relation et empêche la création d'un cycle sur les arêtes déductives."""
        if source_id == cible_id:
            raise ConflictException(detail="Concept cannot be related to itself")
        nature = infer_relation_nature(type_relation)
        if nature == RelationNature.deductive.value:
            if await self.repo.has_deductive_path(cible_id, source_id):
                raise ConflictException(detail="Cycle détecté dans le graphe déductif")
        return nature

    async def add_relation(self, data: CreateRelation):
        data_dict = data.model_dump() if isinstance(data, CreateRelation) else data
        val = data_dict["value"]

        # Récupérer les IDs des concepts
        theo1 = await self.repo.get_concept_id_by_name(val["théo1"])
        theo2 = await self.repo.get_concept_id_by_name(val["théo2"])

        if theo1 is None or theo2 is None:
            raise NotFoundException(detail="Concept not found")
        if theo1 == theo2:
            raise ConflictException(detail="Concept cannot be related to itself")

        # Vérifier si la relation existe déjà
        rel_id = await self.repo.get_relation_id(theo1, theo2, val["relation"])
        if rel_id is not None:
            raise ConflictException(detail="Relation already exists")

        nature = await self.ensure_no_deductive_cycle(theo1, theo2, val["relation"])

        new_rel = Relation(
            concept_source=theo1,
            concept_cible=theo2,
            type_relation=val["relation"],
            relation_nature=nature,
            description=val["desc"],
        )
        await self.repo.add(new_rel)

        # Invalidation du cache Redis global du graphe
        try:
            await invalidate_graph_cache()
        except Exception as e:
            logger.warning(f"Erreur lors de l'invalidation du cache Redis: {e}")
