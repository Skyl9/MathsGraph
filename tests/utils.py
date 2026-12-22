import datetime
import uuid

from app.core.security import create_access_token
from app.schemas.TokenType import TokenPayload


def create_headers_token(setup_user_token_admin):
    # 1. Correctly retrieve the token value and type from the fixture
    access_token = setup_user_token_admin["access_token"]
    token_type = setup_user_token_admin["token_type"]

    # 2. Construct the headers dictionary in the correct format
    headers = {"Authorization": f"{token_type.capitalize()} {access_token}"}
    return headers


def auth_headers_for_user(user, *, expires_minutes: int = 15) -> dict[str, str]:
    """Génère des en-têtes Authorization Bearer signés pour un utilisateur donné sans bcrypt."""
    token = create_access_token(
        TokenPayload(sub=user.username, id=user.id, role=user.role, jti=uuid.uuid4()),
        expires_delta=datetime.timedelta(minutes=expires_minutes),
    )
    return {"Authorization": f"Bearer {token}"}
