from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException, Response
from fastapi.security import OAuth2PasswordRequestForm

import app.services.auth_service as auth_service_module
from app.core.exceptions import AuthenticationException
from app.schemas.TokenType import TokenPayload
from app.schemas.auth import PasswordResetConfirmSchema


pytestmark = pytest.mark.unit


def _service_with_repository(monkeypatch: pytest.MonkeyPatch, repository: SimpleNamespace):
    monkeypatch.setattr(auth_service_module, "AuthRepository", lambda _: repository)
    return auth_service_module.AuthService(db=None)


@pytest.mark.asyncio
async def test_login_creates_session_and_cookie_without_bcrypt_or_jwt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = SimpleNamespace(id=uuid4(), username="alice", role="user", password_hash="stored-hash")
    repository = SimpleNamespace(get_user_by_username=AsyncMock(return_value=user), add_session=AsyncMock())
    service = _service_with_repository(monkeypatch, repository)
    verify_password = Mock(return_value=True)
    token_payloads: list[TokenPayload] = []

    def create_token(data: TokenPayload, expires_delta: timedelta) -> str:
        token_payloads.append(data)
        return "unit-test-token"

    monkeypatch.setattr(auth_service_module, "verify_password", verify_password)
    monkeypatch.setattr(auth_service_module, "create_access_token", create_token)
    monkeypatch.setattr(auth_service_module, "hash_token", lambda token: "token-fingerprint")
    response = Response()

    result = await service.login_for_access_token(
        OAuth2PasswordRequestForm(username="alice", password="password"), response
    )

    assert result == {"access_token": "unit-test-token", "token_type": "bearer"}
    verify_password.assert_called_once_with("password", "stored-hash")
    repository.add_session.assert_awaited_once()
    session = repository.add_session.await_args.args[0]
    assert session.user_id == user.id
    assert session.token_sha256 == "token-fingerprint"
    assert token_payloads[0].sub == "alice"
    assert "access_token=unit-test-token" in response.headers["set-cookie"]


@pytest.mark.asyncio
@pytest.mark.parametrize("user_exists,password_matches", [(False, False), (True, False)])
async def test_login_rejects_missing_user_or_wrong_password(
    monkeypatch: pytest.MonkeyPatch, user_exists: bool, password_matches: bool
) -> None:
    user = SimpleNamespace(password_hash="stored-hash") if user_exists else None
    repository = SimpleNamespace(get_user_by_username=AsyncMock(return_value=user), add_session=AsyncMock())
    service = _service_with_repository(monkeypatch, repository)
    verify_password = Mock(return_value=password_matches)
    monkeypatch.setattr(auth_service_module, "verify_password", verify_password)

    with pytest.raises(HTTPException) as error:
        await service.login_for_access_token(OAuth2PasswordRequestForm(username="alice", password="wrong"), Response())

    assert error.value.status_code == 401
    repository.add_session.assert_not_awaited()
    assert verify_password.called is user_exists


@pytest.mark.asyncio
async def test_password_reset_for_unknown_email_does_not_send_email(monkeypatch: pytest.MonkeyPatch) -> None:
    repository = SimpleNamespace(get_user_by_email=AsyncMock(return_value=None), add_reset_token=AsyncMock())
    service = _service_with_repository(monkeypatch, repository)
    send_email = AsyncMock()
    monkeypatch.setattr(auth_service_module.AuthService, "send_email", send_email)

    result = await service.request_password_reset("unknown@example.com")

    assert result["detail"] == "Un e-mail contenant un lien de réinitialisation de mot de passe a été envoyé."
    send_email.assert_not_awaited()
    repository.add_reset_token.assert_not_awaited()


@pytest.mark.asyncio
async def test_password_reset_request_captures_email_without_smtp(monkeypatch: pytest.MonkeyPatch) -> None:
    user = SimpleNamespace(id=uuid4())
    repository = SimpleNamespace(get_user_by_email=AsyncMock(return_value=user), add_reset_token=AsyncMock())
    service = _service_with_repository(monkeypatch, repository)
    outbox: list[tuple[str, str, str]] = []

    async def capture_email(to_email: str, subject: str, body: str) -> None:
        outbox.append((to_email, subject, body))

    monkeypatch.setattr(auth_service_module.AuthService, "send_email", capture_email)
    monkeypatch.setattr(auth_service_module.secrets, "token_urlsafe", lambda _: "captured-reset-token")
    monkeypatch.setattr(auth_service_module, "hash_token", lambda token: "reset-token-fingerprint")

    await service.request_password_reset("alice@example.com")

    assert len(outbox) == 1
    assert outbox[0][0:2] == ("alice@example.com", "Réinitialisation de votre mot de passe")
    assert "captured-reset-token" in outbox[0][2]
    repository.add_reset_token.assert_awaited_once()
    assert repository.add_reset_token.await_args.args[0].token_sha256 == "reset-token-fingerprint"


@pytest.mark.asyncio
async def test_password_reset_expiration_is_checked_with_controlled_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    expired_entry = SimpleNamespace(expires_at=now - timedelta(seconds=1), user_id=uuid4())
    repository = SimpleNamespace(get_valid_reset_token=AsyncMock(return_value=expired_entry))
    service = _service_with_repository(monkeypatch, repository)

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz: timezone | None = None) -> datetime:
            return now

    monkeypatch.setattr(auth_service_module, "datetime", FrozenDateTime)

    with pytest.raises(AuthenticationException, match="Token expiré"):
        await service.reset_password(PasswordResetConfirmSchema(token="expired", new_password="long-enough"))

    repository.get_valid_reset_token.assert_awaited_once_with("expired")
