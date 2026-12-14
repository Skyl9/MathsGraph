import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, cast

from sqlalchemy import CursorResult, delete
from app.db.database import AsyncSessionLocal
from app.db.models import UserSession, PasswordResetToken

logger = logging.getLogger(__name__)

CLEANUP_INTERVAL_SECONDS = 86400
STARTUP_RETRY_DELAYS = (2.0, 5.0, 10.0, 30.0)


async def run_cleanup_once() -> tuple[int, int]:
    """Exécute une passe de suppression des sessions et tokens expirés."""
    logger.info("Début du job de nettoyage des sessions et tokens expirés...")
    now = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as session:
        stmt_sessions = delete(UserSession).where(UserSession.expires_at < now)
        res_sessions = cast(CursorResult[Any], await session.execute(stmt_sessions))

        stmt_tokens = delete(PasswordResetToken).where(PasswordResetToken.expires_at < now)
        res_tokens = cast(CursorResult[Any], await session.execute(stmt_tokens))

        await session.commit()

        deleted_sessions = res_sessions.rowcount or 0
        deleted_tokens = res_tokens.rowcount or 0
        logger.info(
            f"Nettoyage terminé: {deleted_sessions} sessions expirées, {deleted_tokens} tokens expirés supprimés."
        )
        return deleted_sessions, deleted_tokens


async def clean_expired_tokens_and_sessions(
    interval_seconds: float = CLEANUP_INTERVAL_SECONDS,
    retry_delays: tuple[float, ...] = STARTUP_RETRY_DELAYS,
) -> None:
    """Tâche de fond qui nettoie les tokens/sessions expirés avec retries bornés en cas d'erreur transitoire DB."""
    consecutive_failures = 0

    while True:
        try:
            await run_cleanup_once()
            consecutive_failures = 0
            sleep_for = interval_seconds
        except Exception as e:
            if consecutive_failures < len(retry_delays):
                sleep_for = retry_delays[consecutive_failures]
                consecutive_failures += 1
                logger.warning(
                    "Erreur transitoire lors du nettoyage des tokens/sessions "
                    f"(tentative {consecutive_failures}/{len(retry_delays)}, nouvel essai dans {sleep_for}s): {e}"
                )
            else:
                logger.error(
                    "Échec du nettoyage des tokens et sessions après "
                    f"{len(retry_delays)} tentatives; prochain cycle dans {interval_seconds}s: {e}"
                )
                consecutive_failures = 0
                sleep_for = interval_seconds

        await asyncio.sleep(sleep_for)
