from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.db.models import Mathematicien
from .base_repository import BaseRepository


class MathematicienRepository(BaseRepository[Mathematicien]):
    def __init__(self, db: AsyncSession):
        super().__init__(Mathematicien, db)

    async def get_all_names(self):
        query = select(Mathematicien.id, Mathematicien.nom)
        result = await self.db.execute(query)
        return result.all()

    async def get_id_by_name(self, nom: str):
        query = select(Mathematicien.id).where(Mathematicien.nom == nom)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_timeline_data(self):
        effective_birth_year = func.coalesce(
            Mathematicien.birth_year,
            func.extract("year", Mathematicien.date_naissance),
        )
        query = select(Mathematicien).where(effective_birth_year.isnot(None)).order_by(effective_birth_year.asc())
        result = await self.db.execute(query)
        return result.scalars().all()
