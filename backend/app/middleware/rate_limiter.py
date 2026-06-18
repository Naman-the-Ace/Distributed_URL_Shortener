"""Redis-backed token-bucket rate limiting.

Split into two pieces:

- TokenBucketRateLimiter: pure Redis interaction. Atomic (single EVAL), so
  it stays correct under concurrent requests hitting the same bucket
  instead of racing on a read-then-write. Testable without an HTTP layer.
- RateLimitMiddleware: HTTP glue. Decides which (method, path) pairs are
  guarded, extracts the client identity, and turns a limiter result into
  either a 429 or the normal response with X-RateLimit-* headers attached.
"""

import logging
import time
from dataclasses import dataclass

from redis.asyncio import Redis
from redis.exceptions import RedisError
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

logger = logging.getLogger("url_shortener.rate_limiter")

# KEYS[1] = bucket key
# ARGV: capacity, refill_tokens, refill_interval_seconds, cost (tokens requested)
# Redis TIME is read inside the script so API-host clock skew cannot over-refill.
#
# Lazy refill: tokens accrue based on elapsed time since the bucket was
# last touched rather than on a background timer, so a bucket with no
# traffic costs nothing to keep "running". State is stored in a Redis hash
# with tokens returned as a string (Redis truncates Lua numbers to
# integers on return, which would silently discard fractional tokens).
_TOKEN_BUCKET_SCRIPT = """
local key = KEYS[1]
local capacity = tonumber(ARGV[1])
local refill_tokens = tonumber(ARGV[2])
local refill_interval = tonumber(ARGV[3])
local cost = tonumber(ARGV[4])
local clock = redis.call('TIME')
local now = tonumber(clock[1]) + (tonumber(clock[2]) / 1000000)

local bucket = redis.call('HMGET', key, 'tokens', 'last_refill')
local tokens = tonumber(bucket[1])
local last_refill = tonumber(bucket[2])

if tokens == nil then
    tokens = capacity
    last_refill = now
end

local refill_rate = refill_tokens / refill_interval
local elapsed = math.max(0, now - last_refill)
local available = math.min(capacity, tokens + elapsed * refill_rate)

local allowed = 0
local retry_after = 0

if available >= cost then
    available = available - cost
    allowed = 1
else
    retry_after = math.ceil((cost - available) / refill_rate)
end

redis.call('HSET', key, 'tokens', tostring(available), 'last_refill', tostring(now))
redis.call('EXPIRE', key, math.ceil((capacity / refill_rate) * 2))

return {allowed, tostring(available), retry_after}
"""


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int  # seconds; 0 when allowed


class TokenBucketRateLimiter:
    def __init__(
        self,
        redis_client: Redis,
        *,
        capacity: int,
        refill_tokens: int,
        refill_interval_seconds: int,
    ) -> None:
        self._capacity = capacity
        self._refill_tokens = refill_tokens
        self._refill_interval_seconds = refill_interval_seconds
        self._script = redis_client.register_script(_TOKEN_BUCKET_SCRIPT)

    async def check(self, key: str, cost: int = 1) -> RateLimitResult:
        allowed_raw, remaining_raw, retry_after_raw = await self._script(
            keys=[key],
            args=[
                self._capacity,
                self._refill_tokens,
                self._refill_interval_seconds,
                cost,
            ],
        )
        return RateLimitResult(
            allowed=bool(int(allowed_raw)),
            limit=self._capacity,
            remaining=int(float(remaining_raw)),
            retry_after=int(retry_after_raw),
        )


def _client_ip(request: Request) -> str:
    # request.client.host is the direct TCP peer. Deliberately not trusting
    # X-Forwarded-For here: with no reverse proxy in front of this service
    # today, that header comes straight from the client and could be set
    # to anything, letting a caller spoof a fresh IP on every request to
    # dodge the limit entirely. Revisit if/when this sits behind a load
    # balancer that can be trusted to set it correctly (Phase 11).
    return request.client.host if request.client else "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Reads the shared TokenBucketRateLimiter from app.state.rate_limiter.

    The limiter isn't taken as a constructor argument because add_middleware
    runs at app-definition time, before the lifespan (which owns the Redis
    connection and builds the limiter) has started. Looking it up per
    request off app.state instead means construction order doesn't matter —
    by the time any request is served, lifespan startup has already run.
    """

    def __init__(
        self,
        app,
        *,
        guarded_routes: set[tuple[str, str]],
        enabled: bool = True,
    ) -> None:
        super().__init__(app)
        self._guarded_routes = guarded_routes
        self._enabled = enabled

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if not self._enabled or (request.method, request.url.path) not in self._guarded_routes:
            return await call_next(request)

        limiter: TokenBucketRateLimiter = request.app.state.rate_limiter
        key = f"rate_limit:{request.url.path}:{_client_ip(request)}"

        try:
            result = await limiter.check(key)
        except RedisError:
            # Fail open: an outage in the rate limiter's backing store
            # shouldn't take down the shortening endpoint along with it.
            # This does mean limits are unenforced while Redis is down.
            logger.error("Rate limiter Redis call failed; allowing request through", exc_info=True)
            return await call_next(request)

        if not result.allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please try again later."},
                headers={
                    "Retry-After": str(result.retry_after),
                    "X-RateLimit-Limit": str(result.limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(int(time.time()) + result.retry_after),
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(result.limit)
        response.headers["X-RateLimit-Remaining"] = str(result.remaining)
        return response
