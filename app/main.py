import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from asgi_correlation_id import CorrelationIdMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from starlette.background import BackgroundTask, BackgroundTasks
from starlette.responses import JSONResponse
import asyncio

from app.api.routes import (
    concept_routes,
    auth_routes,
    mathematicien_routes,
    categorie_routes,
    type_routes,
    source_routes,
    relation_routes,
    alias_routes,
    graph_routes,
    user_routes,
    tags_routes,
    comments_routes,
    admin_routes,
    statistics_routes,
    search_routes,
    seo_routes,
    notification_routes,
    draft_routes,
)
from app.core.config import settings
from app.core.exceptions import (
    BadRequestException,
    NotFoundException,
    AuthenticationException,
    ForbiddenException,
    InternalServerError,
    ConflictException,
)
from app.core.logging_config import setup_logging
from app.core.redis_client import redis_db
from app.core.limiter import limiter
from app.db.database import AsyncSessionLocal, engine
from app.core.tasks import clean_expired_tokens_and_sessions

logger = logging.getLogger(__name__)


setup_logging()


def error_response(status_code: int, error: str):
    return {"success": False, "error": error, "data": None}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 Démarrage de l'API MathGraph...")

    # Lancement du job de nettoyage en arrière-plan
    cleanup_task = asyncio.create_task(clean_expired_tokens_and_sessions())

    yield

    logger.info("🛑 Extinction en cours, fermeture propre des pools de connexion...")

    # Annulation propre de la tâche de fond
    cleanup_task.cancel()

    await engine.dispose()

    await redis_db.close()

    logger.info("✅ Extinction terminée en toute sécurité.")


is_dev = settings.ENVIRONMENT == "development"
app = FastAPI(
    title="Math Concepts API",
    description="API pour gérer les concepts mathématiques",
    version="1.0.0",
    docs_url="/docs" if is_dev else None,
    redoc_url="/redoc" if is_dev else None,
    openapi_url="/openapi.json" if is_dev else None,
    redirect_slashes=False,
    lifespan=lifespan,
)

# Attacher le rate limiter à l'app
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore


async def upsert_api_metric_daily(endpoint: str, method: str, status_code: int, duration_ms: float):
    """Agrège une requête API dans `api_metrics_daily` en arrière-plan."""
    try:
        metric_date = datetime.now(timezone.utc).date()
        error_inc = 1 if status_code >= 400 else 0
        async with AsyncSessionLocal() as session:
            await session.execute(
                text(
                    """
                    INSERT INTO api_metrics_daily (metric_date, method, endpoint, hits, error_count, total_duration_ms)
                    VALUES (:metric_date, :method, :endpoint, 1, :error_inc, :duration_ms)
                    ON CONFLICT (metric_date, method, endpoint) DO UPDATE SET
                        hits = api_metrics_daily.hits + 1,
                        error_count = api_metrics_daily.error_count + EXCLUDED.error_count,
                        total_duration_ms = api_metrics_daily.total_duration_ms + EXCLUDED.total_duration_ms
                    """
                ),
                {
                    "metric_date": metric_date,
                    "method": method[:10],
                    "endpoint": endpoint[:255],
                    "error_inc": error_inc,
                    "duration_ms": duration_ms,
                },
            )
            await session.commit()
    except Exception as e:
        logger.error(f"ERREUR ANALYTICS : {e}")


@app.middleware("http")
async def security_and_logging_middleware(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = (time.time() - start_time) * 1000

    # --- Headers de sécurité ---
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    if not is_dev:
        # HSTS uniquement en production (évite de casser le localhost)
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains; preload"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "  # unsafe-inline requis pour React/Vite en prod
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data: https:; "
            "connect-src 'self'; "
            "frame-ancestors 'none';"
        )

    # --- Logging des appels API (agrégé par route template) ---
    ignored_prefixes = ("/docs", "/openapi.json", "/redoc", "/health", "/db-health")
    route = request.scope.get("route")
    endpoint = (getattr(route, "path", None) or request.url.path)[:255]
    is_polling = request.method == "GET" and endpoint in {"/admin/analytics", "/notifications"}
    if (
        request.method != "OPTIONS"
        and not any(request.url.path.startswith(p) for p in ignored_prefixes)
        and not is_polling
    ):
        log_task = BackgroundTask(
            upsert_api_metric_daily,
            endpoint=endpoint,
            method=request.method,
            status_code=response.status_code,
            duration_ms=process_time,
        )
        if response.background is None:
            response.background = log_task
        else:
            new_tasks = BackgroundTasks()
            new_tasks.add_task(response.background)
            new_tasks.add_task(log_task)
            response.background = new_tasks

    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)

app.add_middleware(CorrelationIdMiddleware)


@app.exception_handler(BadRequestException)
async def concept_exception_handler(request: Request, exc: BadRequestException):
    logger.warning(f"BadRequestException on {request.method} {request.url.path}: {exc.detail}")
    return JSONResponse(status_code=exc.status_code, content=error_response(exc.status_code, exc.detail))


@app.exception_handler(NotFoundException)
async def not_found_exception_handler(request: Request, exc: NotFoundException):
    logger.warning(f"NotFoundException on {request.method} {request.url.path}: {exc.detail}")
    return JSONResponse(status_code=exc.status_code, content=error_response(exc.status_code, exc.detail))


@app.exception_handler(AuthenticationException)
async def authentication_exception_handler(request: Request, exc: AuthenticationException):
    logger.warning(f"AuthenticationException on {request.method} {request.url.path}: {exc.detail}")
    return JSONResponse(status_code=exc.status_code, content=error_response(exc.status_code, exc.detail))


@app.exception_handler(ForbiddenException)
async def forbidden_exception_handler(request: Request, exc: ForbiddenException):
    logger.warning(f"ForbiddenException on {request.method} {request.url.path}: {exc.detail}")
    return JSONResponse(status_code=exc.status_code, content=error_response(exc.status_code, exc.detail))


@app.exception_handler(InternalServerError)
async def internal_server_error_handler(request: Request, exc: InternalServerError):
    logger.error(f"InternalServerError on {request.method} {request.url.path}: {exc.detail}")
    return JSONResponse(status_code=exc.status_code, content=error_response(exc.status_code, exc.detail))


@app.exception_handler(ConflictException)
async def conflict_exception_handler(request: Request, exc: ConflictException):
    logger.warning(f"ConflictException on {request.method} {request.url.path}: {exc.detail}")
    return JSONResponse(status_code=exc.status_code, content=error_response(exc.status_code, exc.detail))


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    logger.exception(f"Erreur non gérée sur la route {request.method} {request.url.path}")

    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": "Une erreur inattendue est survenue côté serveur.",
            "data": None,
            "meta": None,
        },
    )


# Inclure les routers
app.include_router(concept_routes.router)
app.include_router(auth_routes.router)
app.include_router(mathematicien_routes.router)
app.include_router(categorie_routes.router)
app.include_router(type_routes.router)
app.include_router(alias_routes.router)
app.include_router(relation_routes.router)

app.include_router(source_routes.router)
app.include_router(statistics_routes.router)
app.include_router(graph_routes.router)
app.include_router(user_routes.router)

app.include_router(tags_routes.router)

app.include_router(comments_routes.router)
app.include_router(admin_routes.router)

app.include_router(search_routes.router)
app.include_router(seo_routes.router)
app.include_router(notification_routes.router)
app.include_router(draft_routes.router, prefix="/drafts", tags=["Drafts"])


@app.get("/health", tags=["Diagnostics"])
async def health_check():
    """Route légère pour vérifier que FastAPI tourne sans taper la DB."""
    return {"status": "ok", "message": "FastAPI is running!"}


@app.get("/db-health", tags=["Diagnostics"])
async def db_health_check():
    """Tente une connexion à la DB avec un timeout de 3s."""
    try:
        async with asyncio.timeout(3.0):
            async with AsyncSessionLocal() as session:
                result = await session.execute(text("SELECT 1"))
                return {"status": "ok", "db": "connected", "result": result.scalar()}
    except asyncio.TimeoutError:
        return JSONResponse(status_code=504, content={"status": "error", "db": "timeout"})
    except Exception as e:
        return JSONResponse(status_code=500, content={"status": "error", "db": "failed", "details": str(e)})
