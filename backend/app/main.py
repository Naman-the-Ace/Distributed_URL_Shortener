"""FastAPI application entrypoint."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.analytics import router as analytics_router
from app.api.v1.urls import router as urls_router
from app.core.config import get_settings
from app.core.exceptions import (
    AliasAlreadyExistsError,
    AppError,
    ShortCodeGenerationError,
    ShortCodeNotFoundError,
    ShortURLExpiredError,
)
from app.core.redis_client import create_redis_client, create_sync_redis_client
from app.middleware.rate_limiter import RateLimitMiddleware, TokenBucketRateLimiter

settings = get_settings()
logger = logging.getLogger("url_shortener")

# Routes rate-limited per client IP: (HTTP method, path).
_RATE_LIMITED_ROUTES = {("POST", "/shorten")}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    redis_client = create_redis_client()
    sync_redis_client = create_sync_redis_client()
    app.state.redis = redis_client
    app.state.redis_sync = sync_redis_client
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


app = FastAPI(title=settings.APP_NAME, debug=settings.APP_DEBUG, lifespan=lifespan)

# Middleware order matters here: Starlette treats the *last* add_middleware
# call as outermost. RateLimitMiddleware is added first (so it sits inside)
# and CORSMiddleware last (outermost) so CORS headers still get attached to
# a 429 rate-limit response and to preflight requests — if CORS were inside
# the rate limiter, a browser would see the 429 as an opaque CORS failure
# instead of a response its JS could actually read.
app.add_middleware(
    RateLimitMiddleware,
    guarded_routes=_RATE_LIMITED_ROUTES,
    enabled=settings.RATE_LIMIT_ENABLED,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(analytics_router)

# Registered last: urls_router contains GET /{short_code}, a catch-all path
# parameter that would otherwise shadow any literal route (like /health or
# /analytics/{short_code}) declared after it, since Starlette matches
# routes in registration order.
app.include_router(urls_router)
