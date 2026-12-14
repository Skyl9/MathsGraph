import logging
from uuid import UUID as PyUUID

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestException, ForbiddenException, NotFoundException
from app.db.models import Comment
from app.repositories.comments_repository import CommentsRepository
from app.schemas.enums import CommentField

logger = logging.getLogger(__name__)


def _serialize_comment(comment: Comment, username: str | None = None) -> dict:
    return {
        "id": comment.id,
        "concept_id": comment.concept_id,
        "user_id": comment.user_id,
        "content": comment.content,
        "created_at": comment.created_at,
        "updated_at": comment.updated_at,
        "parent_id": comment.parent_id,
        "is_deleted": comment.is_deleted,
        "is_resolved": comment.is_resolved,
        "resolved_by": comment.resolved_by,
        "resolved_at": comment.resolved_at,
        "field": comment.field,
        "username": username,
    }


class CommentsService:
    def __init__(self, db: AsyncSession):
        self.repo = CommentsRepository(db)

    async def get_comments(self, concept_id: int) -> list[dict]:
        comments = await self.repo.get_comments_by_concept(concept_id)

        return [_serialize_comment(c, c.user.username if c.user else None) for c in comments]

    async def add_comment(
        self,
        concept_id: int,
        field: CommentField | str,
        username: str | None,
        content: str,
        parent_id: int | None = None,
    ) -> dict:
        if username is None:
            raise NotFoundException(detail="Utilisateur introuvable")

        # Récupérer l'ID utilisateur
        user_id = await self.repo.get_user_id_by_username(username)
        if user_id is None:
            raise NotFoundException(detail="Utilisateur introuvable")

        # Vérifier si le concept existe
        concept = await self.repo.get_concept_by_id(concept_id)
        if not concept:
            raise NotFoundException(detail="Concept introuvable")

        actual_parent_id = None if parent_id == 0 else parent_id
        field_val = field.value if isinstance(field, CommentField) else field

        new_comment = Comment(
            concept_id=concept_id, user_id=user_id, content=content, parent_id=actual_parent_id, field=field_val
        )
        await self.repo.add_comment(new_comment)

        return _serialize_comment(new_comment, username)

    async def update_comment(
        self,
        comment_id: int,
        content: str | None,
        current_user: dict,
        is_resolved: bool | None = None,
    ) -> dict:
        if content is None and is_resolved is None:
            raise BadRequestException(detail="Aucune modification fournie pour le commentaire.")

        comment = await self.repo.get_comment_by_id(comment_id)

        if not comment or comment.is_deleted:
            raise NotFoundException(detail="Commentaire introuvable ou supprimé")

        comment_user_id = str(comment.user_id) if comment.user_id else ""
        token_user_id = str(current_user.get("id", ""))

        is_author = token_user_id == comment_user_id
        is_admin = current_user.get("role") in ["admin", "moderator"]

        if not (is_author or is_admin):
            raise ForbiddenException(detail="Vous n'êtes pas autorisé à modifier ce commentaire.")

        if content is not None:
            comment.content = content

        if is_resolved is not None:
            comment.is_resolved = is_resolved
            if is_resolved:
                raw_id = current_user.get("id")
                comment.resolved_by = raw_id if isinstance(raw_id, PyUUID) else PyUUID(str(raw_id)) if raw_id else None
                comment.resolved_at = func.now()
            else:
                comment.resolved_by = None
                comment.resolved_at = None

        comment.updated_at = func.now()

        await self.repo.flush()
        await self.repo.refresh(comment)

        return _serialize_comment(comment)

    async def delete_comment(self, comment_id: int, current_user: dict) -> None:
        comment = await self.repo.get_comment_by_id(comment_id)

        if not comment:
            raise NotFoundException("Commentaire introuvable")
        if comment.is_deleted:
            raise NotFoundException("Commentaire déjà supprimé")

        comment_user_id = str(comment.user_id) if comment.user_id else ""
        token_user_id = str(current_user.get("id", ""))

        is_author = token_user_id == comment_user_id
        is_admin = current_user.get("role") in ["admin", "moderator"]

        if not (is_author or is_admin):
            raise ForbiddenException("Vous n'êtes pas autorisé à supprimer ce commentaire.")

        comment.is_deleted = True
        await self.repo.flush()

    async def get_recent_comments(self, limit: int = 20) -> list[dict]:
        comments = await self.repo.get_recent_comments(limit)

        return [
            {
                "id": c.id,
                "concept_id": c.concept_id,
                "concept_nom": c.concept.nom if c.concept else None,
                "user_id": c.user_id,
                "username": c.user.username if c.user else None,
                "content": c.content,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "is_resolved": c.is_resolved,
                "field": c.field,
            }
            for c in comments
        ]
