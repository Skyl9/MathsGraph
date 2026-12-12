from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from uuid import UUID as PyUUID
from app.core.security import hash_token
from app.db.models import User, PasswordResetToken, UserSession


class AuthRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_user_by_username_or_email(self, username: str, email: str):
        query = select(User).where((User.username == username) | (User.email == email))
        result = await self.db.execute(query)
        return result.scalars().first()

    async def get_user_by_username(self, username: str):
        query = select(User).where(User.username == username)
        result = await self.db.execute(query)
        return result.scalars().first()

    async def get_user_by_email(self, email: str):
        query = select(User).where(User.email == email)
        result = await self.db.execute(query)
        return result.scalars().first()

    async def add_user(self, user: User):
        self.db.add(user)
        await self.db.flush()
        return user

    async def get_user_by_id(self, user_id: PyUUID):
        result = await self.db.execute(select(User).filter(User.id == user_id))
        return result.scalars().first()

    async def add_session(self, session: UserSession):
        self.db.add(session)
        await self.db.flush()

    async def add_reset_token(self, reset_token: PasswordResetToken):
        self.db.add(reset_token)
        await self.db.flush()

    async def get_valid_reset_token(self, token: str):
        token_hash = hash_token(token)
        query = select(PasswordResetToken).where(
            PasswordResetToken.token_sha256 == token_hash,
            PasswordResetToken.used.is_(False),
        )
        result = await self.db.execute(query)
        return result.scalars().first()

    async def flush(self):
        await self.db.flush()
