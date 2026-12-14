from datetime import date, datetime
from typing import Any
from uuid import UUID as PyUUID

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Changeset, EntityVersion, User


def _serialize_version_value(value: Any) -> str | None:
    """Convertit une valeur de champ en représentation textuelle persistable."""
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


class EntityVersionRepository:
    """Repository dédié à l'historisation des entités Wiki (`mathematicien`, `category`)."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def resolve_user_id(self, current_user: dict | None) -> PyUUID | None:
        """Résout l'identifiant `users.id` depuis le payload utilisateur courant."""
        if not current_user:
            return None

        raw_id = current_user.get("id")
        if raw_id is not None:
            try:
                parsed_id = raw_id if isinstance(raw_id, PyUUID) else PyUUID(str(raw_id))
                found_by_id = await self.db.scalar(select(User.id).where(User.id == parsed_id))
                if found_by_id is not None:
                    return found_by_id
            except ValueError:
                pass

        username = current_user.get("sub")
        if username:
            found_by_username: PyUUID | None = await self.db.scalar(
                select(User.id).where(User.username == str(username))
            )
            return found_by_username

        return None

    async def get_next_version_number(self, entity_type: str, entity_id: int, field_modified: str) -> int:
        """Calcule le numéro de version séquentiel pour un champ d'entité donné."""
        query = select(func.coalesce(func.max(EntityVersion.version_number), 0) + 1).where(
            EntityVersion.entity_type == entity_type,
            EntityVersion.entity_id == entity_id,
            EntityVersion.field_modified == field_modified,
        )
        return int(await self.db.scalar(query) or 1)

    async def record_change(
        self,
        *,
        entity_type: str,
        entity_id: int,
        field_modified: str,
        old_value: Any,
        new_value: Any,
        current_user: dict | None = None,
        edit_source: str = "web",
        summary: str | None = None,
        note: str | None = None,
        is_rollback: bool = False,
    ) -> EntityVersion | None:
        """Crée un `Changeset` et l'entrée `EntityVersion` associée sans commiter la transaction."""
        old_serialized = _serialize_version_value(old_value)
        new_serialized = _serialize_version_value(new_value)

        if field_modified != "creation" and old_serialized == new_serialized:
            return None

        user_id = await self.resolve_user_id(current_user)
        version_number = await self.get_next_version_number(entity_type, entity_id, field_modified)

        changeset = Changeset(
            concept_id=None,
            user_id=user_id,
            edit_source=edit_source,
            summary=summary or note or f"{entity_type} #{entity_id}: {field_modified}",
            is_rolled_back=is_rollback,
        )
        self.db.add(changeset)
        await self.db.flush()

        version = EntityVersion(
            entity_type=entity_type,
            entity_id=entity_id,
            changeset_id=changeset.id,
            modified_by=user_id,
            field_modified=field_modified,
            old_value=old_serialized,
            new_value=new_serialized,
            version_number=version_number,
            is_rollback=is_rollback,
            note=note,
        )
        self.db.add(version)
        await self.db.flush()
        return version

    async def get_versions_for_entity(self, entity_type: str, entity_id: int) -> list[EntityVersion]:
        """Retourne l'historique des versions d'une entité trié du plus récent au plus ancien."""
        query = (
            select(EntityVersion)
            .where(
                EntityVersion.entity_type == entity_type,
                EntityVersion.entity_id == entity_id,
            )
            .order_by(desc(EntityVersion.id))
        )
        result = await self.db.execute(query)
        return list(result.scalars().all())
