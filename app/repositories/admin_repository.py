from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, cast, Numeric
from sqlalchemy.orm import selectinload, joinedload
from datetime import date, datetime, timedelta, timezone
from app.db.models import User, UserFavorite, Concept, Category, Mathematicien, ApiMetricDaily


class AdminRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_stats(self):
        users_count = await self.db.scalar(select(func.count()).select_from(User))
        favorites_count = await self.db.scalar(select(func.count()).select_from(UserFavorite))
        concepts_count = await self.db.scalar(select(func.count()).select_from(Concept))
        categories_count = await self.db.scalar(select(func.count()).select_from(Category))
        mathematicien_count = await self.db.scalar(select(func.count()).select_from(Mathematicien))

        thirty_days_ago = date.today() - timedelta(days=30)
        users_growth = await self.db.scalar(
            select(func.count()).select_from(User).where(User.created_at >= thirty_days_ago)
        )
        concepts_growth = await self.db.scalar(
            select(func.count()).select_from(Concept).where(Concept.date_modification >= thirty_days_ago)
        )

        return {
            "users": users_count or 0,
            "favorites": favorites_count or 0,
            "concepts": concepts_count or 0,
            "categories": categories_count or 0,
            "mathematicien": mathematicien_count or 0,
            "users_growth": users_growth or 0,
            "concepts_growth": concepts_growth or 0,
        }

    async def get_users(self, skip: int, limit: int):
        total = await self.db.scalar(select(func.count()).select_from(User))
        query = select(User).offset(skip).limit(limit)
        result = await self.db.execute(query)
        return {"items": result.scalars().all(), "total": total or 0}

    async def get_concepts_admin(self, skip: int, limit: int):
        total = await self.db.scalar(select(func.count()).select_from(Concept))
        query = select(Concept).options(selectinload(Concept.type)).offset(skip).limit(limit)
        result = await self.db.execute(query)
        return {"items": result.scalars().all(), "total": total or 0}

    async def get_api_analytics(self):
        total_hits = func.coalesce(func.sum(ApiMetricDaily.hits), 0)
        avg_duration_expr = func.coalesce(
            func.round(
                cast(
                    func.sum(ApiMetricDaily.total_duration_ms) / func.nullif(func.sum(ApiMetricDaily.hits), 0),
                    Numeric,
                ),
                2,
            ),
            0.0,
        )
        query_top = (
            select(
                ApiMetricDaily.method,
                ApiMetricDaily.endpoint,
                total_hits.label("total_hits"),
                avg_duration_expr.label("avg_duration_ms"),
            )
            .group_by(ApiMetricDaily.method, ApiMetricDaily.endpoint)
            .order_by(desc("total_hits"))
            .limit(10)
        )
        result_top = await self.db.execute(query_top)
        top_routes = result_top.all()

        today = datetime.now(timezone.utc).date()
        query_daily = select(func.coalesce(func.sum(ApiMetricDaily.hits), 0)).where(ApiMetricDaily.metric_date == today)
        daily_hits = await self.db.scalar(query_daily)

        seven_days_ago = today - timedelta(days=7)
        query_weekly = (
            select(
                ApiMetricDaily.metric_date.label("date_hit"),
                func.coalesce(func.sum(ApiMetricDaily.hits), 0).label("hits"),
            )
            .where(ApiMetricDaily.metric_date >= seven_days_ago)
            .group_by(ApiMetricDaily.metric_date)
            .order_by(ApiMetricDaily.metric_date)
        )
        result_weekly = await self.db.execute(query_weekly)
        weekly_data = result_weekly.all()

        return {"top_routes": top_routes, "daily_hits": daily_hits or 0, "weekly_data": weekly_data}

    async def get_recent_activity_concepts(self, limit: int):
        query_concepts = (
            select(Concept)
            .options(joinedload(Concept.type), joinedload(Concept.category), joinedload(Concept.mathematicien))
            .order_by(desc(Concept.date_modification))
            .limit(limit)
        )
        return (await self.db.execute(query_concepts)).scalars().all()

    async def get_recent_activity_users(self, limit: int):
        query_users = select(User).order_by(desc(User.created_at)).limit(limit)
        return (await self.db.execute(query_users)).scalars().all()
