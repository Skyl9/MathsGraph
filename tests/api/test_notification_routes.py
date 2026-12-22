import pytest
from httpx import AsyncClient
from sqlalchemy import select
from app.db.models import User
from app.services.notification_service import NotificationService
from sqlalchemy.ext.asyncio import AsyncSession

from tests.utils import auth_headers_for_user


pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_get_notifications(async_client: AsyncClient, db_session: AsyncSession, setup_user_token_admin):
    token = setup_user_token_admin["access_token"]

    # Récupérer l'utilisateur admin généré par la fixture
    result = await db_session.execute(select(User).where(User.username == "admin"))
    admin_user = result.scalars().first()

    service = NotificationService(db_session)
    await service.create_notification(
        user_id=admin_user.id,
        message="Admin Notif",
        event_type="comment_added",
        actor_id=admin_user.id,
        metadata={"field": "demonstration"},
    )

    response = await async_client.get("/notifications", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["error"] is None
    assert len(data["data"]) == 1
    assert data["data"][0]["message"] == "Admin Notif"
    assert data["data"][0]["event_type"] == "comment_added"
    assert data["data"][0]["actor_id"] == str(admin_user.id)
    assert data["data"][0]["metadata"] == {"field": "demonstration"}


@pytest.mark.asyncio
async def test_mark_notification_read(async_client: AsyncClient, db_session: AsyncSession, setup_user_token_admin):
    token = setup_user_token_admin["access_token"]

    result = await db_session.execute(select(User).where(User.username == "admin"))
    admin_user = result.scalars().first()

    service = NotificationService(db_session)
    notif = await service.create_notification(user_id=admin_user.id, message="Admin Notif")

    response = await async_client.patch(f"/notifications/{notif.id}/read", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["data"]["is_read"] is True

    unread = await service.get_unread_notifications(admin_user.id)
    assert len(unread) == 0


@pytest.mark.asyncio
async def test_mark_all_notifications_read(async_client: AsyncClient, db_session: AsyncSession, setup_user_token_admin):
    token = setup_user_token_admin["access_token"]

    result = await db_session.execute(select(User).where(User.username == "admin"))
    admin_user = result.scalars().first()

    service = NotificationService(db_session)
    await service.create_notification(user_id=admin_user.id, message="Notif 1")
    await service.create_notification(user_id=admin_user.id, message="Notif 2")

    response = await async_client.patch("/notifications/read-all", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "marquées comme lues" in data["data"]

    unread = await service.get_unread_notifications(admin_user.id)
    assert len(unread) == 0


@pytest.mark.asyncio
async def test_get_notifications_unauthorized(async_client: AsyncClient):
    response = await async_client.get("/notifications")
    assert response.status_code == 401
    data = response.json()
    assert data["success"] is False
    assert data["error"] == "Authentification requise : aucun token trouvé."


@pytest.mark.asyncio
async def test_notifications_visibility_and_read_all_isolated_between_users(
    async_client: AsyncClient, db_session: AsyncSession, user_factory
):
    user_a = await user_factory(role="user")
    user_b = await user_factory(role="user")
    headers_a = auth_headers_for_user(user_a)
    headers_b = auth_headers_for_user(user_b)

    service = NotificationService(db_session)
    await service.create_notification(user_id=user_a.id, message="Notif A")
    await service.create_notification(user_id=user_b.id, message="Notif B")

    list_a = await async_client.get("/notifications", headers=headers_a)
    assert list_a.status_code == 200
    assert [n["message"] for n in list_a.json()["data"]] == ["Notif A"]

    list_b = await async_client.get("/notifications", headers=headers_b)
    assert list_b.status_code == 200
    assert [n["message"] for n in list_b.json()["data"]] == ["Notif B"]

    read_all_a = await async_client.patch("/notifications/read-all", headers=headers_a)
    assert read_all_a.status_code == 200

    assert await service.get_unread_notifications(user_a.id) == []
    still_unread_b = await service.get_unread_notifications(user_b.id)
    assert [n.message for n in still_unread_b] == ["Notif B"]
