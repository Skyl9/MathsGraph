from app.core.redis_client import invalidate_graph_cache
import logging
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas import CreateData
from app.core.exceptions import ForbiddenException, ConflictException, NotFoundException
from app.schemas.mathematicien import MathematicienUpdate
from app.db.models import Mathematicien
from app.repositories.entity_version_repository import EntityVersionRepository
from app.repositories.mathematicien_repository import MathematicienRepository
from app.schemas.enums import EntityVersionType
from app.core.security import verify_admin_moderator

logger = logging.getLogger(__name__)


class MathematicienService:
    def __init__(self, db: AsyncSession):
        self.repo = MathematicienRepository(db)
        self.version_repo = EntityVersionRepository(db)

    async def get_all_mathematicien_name(self):
        rows = await self.repo.get_all_names()
        return [{"id": r.id, "nom": r.nom} for r in rows]

    async def get_one_mathematicien(self, id_mathematicien: int) -> dict:
        math = await self.repo.get_by_id(id_mathematicien)
        if not math:
            raise NotFoundException(f"Mathematicien with ID {id_mathematicien} not found")

        birth_year = (
            math.birth_year
            if math.birth_year is not None
            else (math.date_naissance.year if math.date_naissance else None)
        )
        death_year = (
            math.death_year if math.death_year is not None else (math.date_deces.year if math.date_deces else None)
        )

        return {
            "id": math.id,
            "nom": math.nom,
            "date_naissance": math.date_naissance,
            "date_deces": math.date_deces,
            "birth_year": birth_year,
            "death_year": death_year,
            "year_precision": math.year_precision,
            "biographie": math.biographie,
            "nationalite": math.nationalite,
            "domaine": math.domaine,
            "url": math.url,
            "recompenses": math.recompenses,
            "epoque": math.epoque,
        }

    async def update_mathematicien(
        self, mathematicien_id: int, payload: MathematicienUpdate, current_user: dict
    ) -> None:
        verify_admin_moderator(current_user)

        payload_dict = payload.model_dump() if isinstance(payload, MathematicienUpdate) else payload

        allowed_fields = {
            "nom",
            "date_naissance",
            "date_deces",
            "birth_year",
            "death_year",
            "year_precision",
            "biographie",
            "nationalite",
            "domaine",
            "url",
            "recompenses",
            "epoque",
        }
        field = payload_dict["field"]
        if field not in allowed_fields:
            raise ForbiddenException(detail=f"Le champ '{field}' n'est pas autorisé pour une mise à jour.")

        math = await self.repo.get_by_id(mathematicien_id)
        if not math:
            raise NotFoundException(f"Mathematicien with ID {mathematicien_id} not found")

        value = payload_dict["value"]
        if field in {"birth_year", "death_year"}:
            value = None if value in (None, "") else int(value)

        old_value = getattr(math, field)
        setattr(math, field, value)
        await self.repo.flush()
        await self.version_repo.record_change(
            entity_type=EntityVersionType.mathematicien.value,
            entity_id=math.id,
            field_modified=field,
            old_value=old_value,
            new_value=value,
            current_user=current_user,
            note=payload_dict.get("note"),
            summary=f"Modification du mathématicien '{math.nom}' ({field})",
        )

        try:
            await invalidate_graph_cache()
        except Exception as e:
            logger.warning(f"Erreur d'invalidation cache Redis: {e}")

    async def get_all_mathematicien_info(self):
        return await self.repo.get_all()

    async def add_mathematicien(self, data: CreateData, current_user: dict):
        verify_admin_moderator(current_user)

        payload = data.model_dump() if isinstance(data, CreateData) else data
        nom = payload["value"]

        math_id = await self.repo.get_id_by_name(nom)
        if math_id is not None:
            raise ConflictException(detail="Type already exists")

        new_math = Mathematicien(nom=nom)
        await self.repo.add(new_math)
        await self.version_repo.record_change(
            entity_type=EntityVersionType.mathematicien.value,
            entity_id=new_math.id,
            field_modified="creation",
            old_value=None,
            new_value=nom,
            current_user=current_user,
            note="Création initiale",
            summary=f"Création du mathématicien '{nom}'",
        )

        try:
            await invalidate_graph_cache()
        except Exception as e:
            logger.warning(f"Erreur d'invalidation cache Redis: {e}")

    async def get_mathematicien_id(self, nom: str):
        math_id = await self.repo.get_id_by_name(nom)
        if math_id is None:
            return None
        return {"id": math_id, "nom": nom}

    async def get_timeline_data(self):
        rows = await self.repo.get_timeline_data()

        return [
            {
                "id": r.id,
                "nom": r.nom,
                "date_naissance": r.date_naissance.isoformat() if r.date_naissance else None,
                "date_deces": r.date_deces.isoformat() if r.date_deces else None,
                "birth_year": r.birth_year
                if r.birth_year is not None
                else (r.date_naissance.year if r.date_naissance else None),
                "death_year": r.death_year
                if r.death_year is not None
                else (r.date_deces.year if r.date_deces else None),
                "year_precision": r.year_precision,
                "biographie": r.biographie[:200] + "..." if r.biographie and len(r.biographie) > 200 else r.biographie,
                "epoque": r.epoque,
            }
            for r in rows
        ]
