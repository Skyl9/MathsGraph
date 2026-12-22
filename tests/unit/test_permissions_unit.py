from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

import app.services.draft_service as draft_service_module
import app.services.notification_service as notification_service_module
from app.core.exceptions import ConflictException, ForbiddenException, NotFoundException
from app.schemas.draft import DraftUpdate
from tests.utils import auth_headers_for_user


pytestmark = pytest.mark.unit


def _draft_service(monkeypatch: pytest.MonkeyPatch, repo: SimpleNamespace):
    monkeypatch.setattr(draft_service_module, "DraftRepository", lambda _: repo)
    return draft_service_module.DraftService(db=None)


def _notification_service(monkeypatch: pytest.MonkeyPatch, repo: SimpleNamespace):
    monkeypatch.setattr(notification_service_module, "NotificationRepository", lambda _: repo)
    return notification_service_module.NotificationService(db=None)


@pytest.mark.asyncio
async def test_draft_get_missing_raises_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    repo = SimpleNamespace(get_draft_by_id=AsyncMock(return_value=None))
    service = _draft_service(monkeypatch, repo)

    with pytest.raises(NotFoundException, match="Brouillon introuvable"):
        await service.get_draft(99, uuid4())


@pytest.mark.asyncio
@pytest.mark.parametrize("actor_kind", ["owner", "other"])
async def test_draft_get_checks_ownership(monkeypatch: pytest.MonkeyPatch, actor_kind: str) -> None:
    owner_id = uuid4()
    actor_id = owner_id if actor_kind == "owner" else uuid4()
    draft = SimpleNamespace(id=1, user_id=owner_id, status="draft")
    repo = SimpleNamespace(get_draft_by_id=AsyncMock(return_value=draft))
    service = _draft_service(monkeypatch, repo)

    if actor_kind == "owner":
        assert await service.get_draft(1, actor_id) is draft
    else:
        with pytest.raises(ForbiddenException, match="ne vous appartient pas"):
            await service.get_draft(1, actor_id)


@pytest.mark.asyncio
async def test_draft_update_and_delete_reject_other_user_without_writes(monkeypatch: pytest.MonkeyPatch) -> None:
    owner_id = uuid4()
    other_id = uuid4()
    draft = SimpleNamespace(id=5, user_id=owner_id, status="draft")
    repo = SimpleNamespace(
        get_draft_by_id=AsyncMock(return_value=draft),
        update_draft=AsyncMock(),
        delete_draft=AsyncMock(),
    )
    service = _draft_service(monkeypatch, repo)

    with pytest.raises(ForbiddenException):
        await service.update_draft(5, other_id, DraftUpdate(draft_data={"enonce": "Pirate"}))
    with pytest.raises(ForbiddenException):
        await service.delete_draft(5, other_id)

    repo.update_draft.assert_not_awaited()
    repo.delete_draft.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["approved", "rejected"])
async def test_draft_publish_rejects_non_publishable_status_without_writes(
    monkeypatch: pytest.MonkeyPatch, status: str
) -> None:
    owner_id = uuid4()
    draft = SimpleNamespace(id=8, user_id=owner_id, status=status)
    repo = SimpleNamespace(get_draft_by_id=AsyncMock(return_value=draft), mark_draft_approved=AsyncMock())
    service = _draft_service(monkeypatch, repo)
    concept_service = SimpleNamespace(apply_concept_changeset=AsyncMock(), create_concept=AsyncMock())
    monkeypatch.setattr(draft_service_module, "ConceptService", lambda _: concept_service)

    with pytest.raises(ConflictException, match=status):
        await service.publish_draft(8, owner_id, "owner")

    concept_service.apply_concept_changeset.assert_not_awaited()
    concept_service.create_concept.assert_not_awaited()
    repo.mark_draft_approved.assert_not_awaited()


@pytest.mark.asyncio
async def test_notification_service_scopes_queries_to_user_and_handles_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    repo = SimpleNamespace(
        get_unread_notifications=AsyncMock(return_value=[]),
        mark_all_as_read=AsyncMock(),
        mark_as_read=AsyncMock(return_value=None),
    )
    service = _notification_service(monkeypatch, repo)

    assert await service.get_unread_notifications(user_id) == []
    repo.get_unread_notifications.assert_awaited_once_with(user_id)

    await service.mark_all_as_read(user_id)
    repo.mark_all_as_read.assert_awaited_once_with(user_id)

    with pytest.raises(NotFoundException, match="introuvable"):
        await service.mark_as_read(123)


def test_auth_headers_for_user_returns_bearer_header() -> None:
    user = SimpleNamespace(id=uuid4(), username="alice", role="user")
    headers = auth_headers_for_user(user)
    assert headers["Authorization"].startswith("Bearer ")
