from app.core.redis_client import invalidate_graph_cache
import logging
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundException, ForbiddenException, ConflictException
from app.schemas import CreateData
from app.schemas.categorie import CategorieBase, CategoryUpdate
from app.db.models import Category
from app.repositories.category_repository import CategoryRepository
from app.repositories.entity_version_repository import EntityVersionRepository
from app.schemas.enums import EntityVersionType
from app.core.security import verify_admin_moderator

logger = logging.getLogger(__name__)


class CategoryService:
    def __init__(self, db: AsyncSession):
        self.repo = CategoryRepository(db)
        self.version_repo = EntityVersionRepository(db)

    async def get_all_categories(self) -> list[CategorieBase]:
        categories = await self.repo.get_all()

        return [
            CategorieBase(
                id=c.id,
                nom=c.nom,
                description=c.description,
                parent_id=c.parent_id,
            )
            for c in categories
        ]

    async def get_one_category(self, id_category: int) -> CategorieBase:
        category = await self.repo.get_by_id(id_category)
        if not category:
            raise NotFoundException(detail=f"Category {id_category} not found")

        return CategorieBase(
            id=category.id,
            nom=category.nom,
            description=category.description,
            parent_id=category.parent_id,
        )

    async def update_category(self, id_category: int, data: CategoryUpdate, current_user: dict) -> None:
        verify_admin_moderator(current_user)

        allowed_fields = {"nom", "description", "parent_id"}
        data_dict = data.model_dump() if isinstance(data, CategoryUpdate) else data
        field = data_dict["field"]
        if field not in allowed_fields:
            raise ForbiddenException(f"Le champ '{field}' n'est pas autorisé pour une mise à jour.")

        category = await self.repo.get_by_id(id_category)
        if not category:
            raise NotFoundException(detail=f"Category {id_category} not found")

        old_value = getattr(category, field)
        new_value = data_dict["value"]
        setattr(category, field, new_value)
        await self.repo.flush()
        await self.version_repo.record_change(
            entity_type=EntityVersionType.category.value,
            entity_id=category.id,
            field_modified=field,
            old_value=old_value,
            new_value=new_value,
            current_user=current_user,
            note=data_dict.get("note"),
            summary=f"Modification de la catégorie '{category.nom}' ({field})",
        )

        try:
            await invalidate_graph_cache()
        except Exception as e:
            logger.warning(f"Erreur d'invalidation cache Redis: {e}")

    async def add_category(self, data: CreateData, current_user: dict) -> None:
        verify_admin_moderator(current_user)

        payload = data.model_dump() if isinstance(data, CreateData) else data
        nom = payload["value"]

        existing_category = await self.repo.get_by_name(nom)
        if existing_category is not None:
            raise ConflictException(detail=f"Category {nom} already exists")

        new_category = Category(nom=nom)
        await self.repo.add(new_category)
        await self.version_repo.record_change(
            entity_type=EntityVersionType.category.value,
            entity_id=new_category.id,
            field_modified="creation",
            old_value=None,
            new_value=nom,
            current_user=current_user,
            note="Création initiale",
            summary=f"Création de la catégorie '{nom}'",
        )

        try:
            await invalidate_graph_cache()
        except Exception as e:
            logger.warning(f"Erreur d'invalidation cache Redis: {e}")

    async def get_category_id_by_name(self, name: str):
        category = await self.repo.get_by_name(name)

        if category is None:
            return None
        return {"id": category.id, "nom": name}
