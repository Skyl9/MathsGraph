from unittest.mock import patch, AsyncMock
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token, hash_token
from app.db.models import User, PasswordResetToken, UserSession
from tests.constants import TEST_USER_EMAIL, TEST_PASSWORD, TEST_USER_NAME


pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def disable_analytics_database_for_auth_routes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Évite que le middleware ouvre une session hors de la base de test dédiée."""
    monkeypatch.setattr("app.main.upsert_api_metric_daily", AsyncMock())


@pytest.mark.asyncio
async def test_register(async_client: pytest.fixture, db_session: AsyncSession):
    user_data = {"email": TEST_USER_EMAIL, "password": TEST_PASSWORD, "username": TEST_USER_NAME}
    response = await async_client.post("/register", json=user_data)
    assert response.status_code == 201
    response_data = response.json()
    assert response_data["success"] is True
    body = response_data["data"]

    assert body["email"] == user_data["email"]
    assert body["username"] == user_data["username"]

    # Vérifier que l'utilisateur est bien dans la base via SQLAlchemy
    query = select(User).where(User.email == TEST_USER_EMAIL)
    result = await db_session.execute(query)
    user_in_db = result.scalars().first()
    assert user_in_db is not None
    assert user_in_db.email == user_data["email"]


@pytest.mark.asyncio
async def test_login(async_client, db_session: AsyncSession, setup_test_user):
    login_data = {"username": TEST_USER_NAME, "password": TEST_PASSWORD}
    response = await async_client.post("/token", data=login_data)

    assert response.status_code == 201, "Connexion réussie"
    response_body = response.json()
    assert "access_token" in response_body
    assert response_body["token_type"] == "bearer"

    access_token = response_body["access_token"]
    payload = decode_token(access_token)
    assert payload is not None
    assert "jti" in payload

    session_db = await db_session.scalar(select(UserSession).where(UserSession.user_id == setup_test_user["id"]))
    assert session_db is not None
    assert str(session_db.jti) == payload["jti"]
    assert session_db.token_sha256 == hash_token(access_token)
    assert session_db.token_sha256 != access_token


@pytest.mark.asyncio
async def test_reset_password(async_client, db_session: AsyncSession, setup_reset_token, setup_test_user):
    login_data = {"token": setup_reset_token["token"], "new_password": "newpassword123"}
    response = await async_client.post("/password-reset/confirm", json=login_data)
    assert response.status_code == 201
    response_data = response.json()
    assert response_data["success"] is True

    # Vérifier que le mot de passe a été mis à jour (via le login par exemple, ou en vérifiant le hash)
    # Ici on fait simple: on vérifie que le token a été marqué comme utilisé
    query = select(PasswordResetToken).where(PasswordResetToken.token_sha256 == hash_token(setup_reset_token["token"]))
    result = await db_session.execute(query)
    token_db = result.scalars().first()
    assert token_db is not None
    assert token_db.used is True


@pytest.mark.asyncio
@patch("app.services.auth_service.aiosmtplib.send", new_callable=AsyncMock)
async def test_request_password_token(mock_send, async_client, db_session: AsyncSession, setup_test_user):
    login_data = {
        "email": TEST_USER_EMAIL,
    }

    response = await async_client.post("/password-reset/request", json=login_data)

    assert response.status_code == 201
    response_data = response.json()
    assert response_data["success"] is True

    # Vérifier le token en DB
    query_user = select(User).where(User.email == TEST_USER_EMAIL)
    res_user = await db_session.execute(query_user)
    user = res_user.scalars().first()
    assert user is not None

    query_token = select(PasswordResetToken).where(PasswordResetToken.user_id == user.id)
    res_token = await db_session.execute(query_token)
    token = res_token.scalars().first()
    assert token is not None

    # Vérifier que aiosmtplib.send a été appelé une fois
    assert mock_send.called
    message = mock_send.await_args.args[0]
    assert message["To"] == TEST_USER_EMAIL
    body = message.get_payload()[0].get_payload(decode=True).decode("utf-8")
    assert "reset-password-verification/" in body


@pytest.mark.asyncio
async def test_logout(async_client):
    response = await async_client.post("/logout")
    assert response.status_code == 201
    response_data = response.json()
    assert response_data["success"] is True
    # Vérifier que le cookie access_token est supprimé
    # (FastAPI renvoie un set-cookie avec max-age=0)
    set_cookie_header = response.headers.get("set-cookie")
    assert set_cookie_header is not None
    assert "access_token=" in set_cookie_header
    assert "Max-Age=0" in set_cookie_header or "expires=" in set_cookie_header.lower()
