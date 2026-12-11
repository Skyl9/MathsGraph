import logging
from collections.abc import AsyncIterator
from typing import cast

import redis.asyncio as redis
from app.core.config import settings

logger = logging.getLogger(__name__)


class OptionalRedis:
    """Redis cache adapter that becomes a no-op when REDIS_URL is not configured."""

    def __init__(self, url: str | None):
        self._client: redis.Redis | None = redis.from_url(url, decode_responses=True) if url else None

    async def get(self, name: str) -> str | None:
        if self._client is None:
            return None
        return cast(str | None, await self._client.get(name))

    async def set(self, name: str, value: str, ex: int | None = None) -> bool | None:
        if self._client is None:
            return None
        return cast(bool | None, await self._client.set(name, value, ex=ex))

    async def delete(self, *names: str) -> int:
        if self._client is None or not names:
            return 0
        return cast(int, await self._client.delete(*names))

    async def scan_iter(self, match: str) -> AsyncIterator[str]:
        if self._client is not None:
            async for key in self._client.scan_iter(match=match):
                yield key

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()


redis_db = OptionalRedis(settings.REDIS_URL)


async def invalidate_graph_cache():
    """Invalidate global graph cache and all search caches when an entity is modified."""
    try:
        await redis_db.delete("mathgraph:data")
        # Redis ne permet pas de delete en pattern via DELETE, on utilise scan_iter
        async for key in redis_db.scan_iter("mathgraph:search:*"):
            await redis_db.delete(key)
        logger.debug("Caches invalidés avec succès.")
    except Exception as e:
        logger.warning(f"Erreur lors de l'invalidation du cache: {e}")
