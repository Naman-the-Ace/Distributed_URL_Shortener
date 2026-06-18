"""FastAPI composition root for legacy and versioned APIs."""

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from app.api.v1.analytics import router as analytics_router
from app.api.v1.auth import router as auth_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.system import router as system_router
from app.api.v1.url_management import router as management_router
from app.api.v1.urls import router as urls_router
from app.core.api_errors import APIError, handle_api_error
from app.core.config import get_settings
from app.core.exceptions import (
    AliasAlreadyExistsError,
    AppError,
    ShortCodeGenerationError,
    ShortCodeNotFoundError,
    ShortURLExpiredError,
)
from app.core.metrics import HTTP_LATENCY, HTTP_REQUESTS
from app.core.redis_client import create_redis_client, create_sync_redis_client
from app.middleware.rate_limiter import RateLimitMiddleware, TokenBucketRateLimiter

settings = get_settings()
logger = logging.getLogger("url_shortener")
_RATE_LIMITED_ROUTES = {
    ("POST", "/shorten"),
    ("POST", "/api/v1/shorten"),
    ("POST", "/api/v1/urls"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/register"),
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    redis_client = create_redis_client()
    sync_redis_client = create_sync_redis_client()
    app.state.redis = redis_client
    app.state.redis_sync = sync_redis_client
    app.state.settings = settings
    app.state.rate_limiter = TokenBucketRateLimiter(
        redis_client,
        capacity=settings.RATE_LIMIT_BUCKET_CAPACITY,
        refill_tokens=settings.RATE_LIMIT_REFILL_TOKENS,
        refill_interval_seconds=settings.RATE_LIMIT_REFILL_INTERVAL_SECONDS,
    )
    try:
        yield
    finally:
        await redis_client.aclose()
        sync_redis_client.close()


app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.APP_DEBUG,
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)
app.add_middleware(RateLimitMiddleware, guarded_routes=_RATE_LIMITED_ROUTES, enabled=settings.RATE_LIMIT_ENABLED)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "Retry-After",
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "X-RateLimit-Reset",
        "X-Service-Instance",
    ],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request.state.request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))[:100]
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - started
    route = request.scope.get("route")
    path = getattr(route, "path", request.url.path)
    if path != "/metrics":
        HTTP_REQUESTS.labels(request.method, path, str(response.status_code), settings.APP_INSTANCE_ID).inc()
        HTTP_LATENCY.labels(request.method, path, settings.APP_INSTANCE_ID).observe(elapsed)
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["X-Service-Instance"] = settings.APP_INSTANCE_ID
    return response


_ERROR_STATUS_MAP: dict[type[AppError], int] = {
    AliasAlreadyExistsError: status.HTTP_409_CONFLICT,
    ShortCodeNotFoundError: status.HTTP_404_NOT_FOUND,
    ShortURLExpiredError: status.HTTP_410_GONE,
    ShortCodeGenerationError: status.HTTP_500_INTERNAL_SERVER_ERROR,
}


@app.exception_handler(AppError)
def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    status_code = _ERROR_STATUS_MAP.get(type(exc), status.HTTP_500_INTERNAL_SERVER_ERROR)
    if status_code == status.HTTP_500_INTERNAL_SERVER_ERROR:
        logger.error("Unhandled app error on %s: %s", request.url.path, exc.message)
    return JSONResponse(status_code=status_code, content={"detail": exc.message})


app.add_exception_handler(APIError, handle_api_error)  # type: ignore[arg-type]


@app.get("/health", tags=["health"])
@app.get("/health/live", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def readiness(request: Request) -> JSONResponse:
    from app.core.database import SessionLocal

    checks = {}
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception:
        checks["postgres"] = "unavailable"
    finally:
        db.close()
    try:
        request.app.state.redis_sync.ping()
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "unavailable"
    healthy = all(value == "ok" for value in checks.values())
    return JSONResponse(
        status_code=200 if healthy else 503, content={"status": "ok" if healthy else "degraded", "checks": checks}
    )


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


app.include_router(auth_router)
app.include_router(management_router)
app.include_router(dashboard_router)
app.include_router(system_router)
app.include_router(analytics_router)
# Catch-all redirect must remain last.
app.include_router(urls_router)
