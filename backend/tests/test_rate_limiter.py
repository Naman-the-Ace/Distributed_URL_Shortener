"""Tests for the Redis-backed token bucket rate limiter.

Split into three layers:
- TestSequentialBehavior / TestRefillAndReset: the algorithm's math,
  exercised one call at a time.
- TestConcurrency: the actual point of using a single EVAL instead of a
  read-then-write - correctness under real concurrent access.
- TestRateLimitMiddlewareUnit / TestRateLimitMiddlewareHTTP: the HTTP-
  facing behavior (which routes are guarded, headers, fail-open), at both
  the middleware unit level and through the real app.
"""

import asyncio

from redis.exceptions import RedisError
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient as StarletteTestClient

from app.middleware.rate_limiter import RateLimitMiddleware, TokenBucketRateLimiter


def make_limiter(redis_client, *, capacity, refill_tokens, refill_interval_seconds):
    return TokenBucketRateLimiter(
        redis_client,
        capacity=capacity,
        refill_tokens=refill_tokens,
        refill_interval_seconds=refill_interval_seconds,
    )


class TestSequentialBehavior:
    async def test_allows_up_to_capacity_then_blocks(self, fake_async_redis):
        limiter = make_limiter(fake_async_redis, capacity=3, refill_tokens=3, refill_interval_seconds=60)

        results = [await limiter.check("k") for _ in range(4)]

        assert [r.allowed for r in results] == [True, True, True, False]
        assert [r.remaining for r in results[:3]] == [2, 1, 0]
        assert results[3].remaining == 0
        assert results[3].retry_after > 0
        assert all(r.limit == 3 for r in results)

    async def test_different_keys_are_independent_buckets(self, fake_async_redis):
        limiter = make_limiter(fake_async_redis, capacity=1, refill_tokens=1, refill_interval_seconds=60)

        first_a = await limiter.check("a")
        first_b = await limiter.check("b")
        second_a = await limiter.check("a")

        assert first_a.allowed is True
        assert first_b.allowed is True  # separate bucket, unaffected by "a" being spent
        assert second_a.allowed is False  # "a" is now exhausted

    async def test_cost_greater_than_one(self, fake_async_redis):
        limiter = make_limiter(fake_async_redis, capacity=5, refill_tokens=5, refill_interval_seconds=60)

        first = await limiter.check("k", cost=3)
        second = await limiter.check("k", cost=3)

        assert first.allowed is True
        assert first.remaining == 2
        assert second.allowed is False  # only 2 left, cost is 3


class TestRefillAndReset:
    async def test_partial_refill_after_short_wait(self, fake_async_redis):
        limiter = make_limiter(fake_async_redis, capacity=2, refill_tokens=2, refill_interval_seconds=1)
        await limiter.check("k")
        await limiter.check("k")
        assert (await limiter.check("k")).allowed is False

        await asyncio.sleep(0.7)  # rate = 2 tokens/sec -> ~1 token back

        assert (await limiter.check("k")).allowed is True

    async def test_limit_fully_resets_after_a_complete_interval(self, fake_async_redis):
        # The "limit reset" edge case: after waiting a full refill
        # interval, the bucket behaves like new again - a fresh burst up
        # to capacity succeeds, not just "one token back".
        limiter = make_limiter(fake_async_redis, capacity=3, refill_tokens=3, refill_interval_seconds=1)
        for _ in range(3):
            assert (await limiter.check("k")).allowed is True
        assert (await limiter.check("k")).allowed is False

        await asyncio.sleep(1.2)

        results = [await limiter.check("k") for _ in range(3)]
        assert all(r.allowed for r in results)
        assert (await limiter.check("k")).allowed is False  # exhausted again

    async def test_refill_never_exceeds_capacity(self, fake_async_redis):
        limiter = make_limiter(fake_async_redis, capacity=2, refill_tokens=2, refill_interval_seconds=1)
        await asyncio.sleep(1.5)  # bucket starts full; nothing to refill past capacity

        results = [await limiter.check("k") for _ in range(3)]
        assert [r.allowed for r in results] == [True, True, False]


class TestConcurrency:
    async def test_atomic_under_concurrent_requests(self, fake_async_redis):
        # The actual correctness claim of using one EVAL instead of a
        # read-then-write: concurrent callers must never push total
        # grants above capacity, no matter how many race in at once.
        limiter = make_limiter(fake_async_redis, capacity=10, refill_tokens=10, refill_interval_seconds=3600)

        results = await asyncio.gather(*(limiter.check("shared-key") for _ in range(200)))

        allowed = sum(1 for r in results if r.allowed)
        assert allowed == 10

    async def test_concurrent_bursts_on_distinct_keys_do_not_interfere(self, fake_async_redis):
        limiter = make_limiter(fake_async_redis, capacity=5, refill_tokens=5, refill_interval_seconds=3600)

        async def burst(key):
            results = await asyncio.gather(*(limiter.check(key) for _ in range(20)))
            return sum(1 for r in results if r.allowed)

        allowed_a, allowed_b = await asyncio.gather(burst("a"), burst("b"))

        assert allowed_a == 5
        assert allowed_b == 5


def _build_middleware_test_app(*, enabled, guarded_routes, limiter):
    async def endpoint(request):
        return PlainTextResponse("ok")

    starlette_app = Starlette(
        routes=[
            Route("/guarded", endpoint, methods=["GET"]),
            Route("/free", endpoint, methods=["GET"]),
        ]
    )
    starlette_app.state.rate_limiter = limiter
    starlette_app.add_middleware(RateLimitMiddleware, guarded_routes=guarded_routes, enabled=enabled)
    return starlette_app


class TestRateLimitMiddlewareUnit:
    def test_disabled_never_invokes_the_limiter(self, fake_async_redis):
        # capacity=0 would always block if the limiter actually ran, so
        # a 200 here proves "disabled" really means "skipped", not just
        # "very permissive".
        limiter = make_limiter(fake_async_redis, capacity=0, refill_tokens=1, refill_interval_seconds=60)
        app = _build_middleware_test_app(enabled=False, guarded_routes={("GET", "/guarded")}, limiter=limiter)

        with StarletteTestClient(app) as client:
            assert client.get("/guarded").status_code == 200

    def test_only_configured_routes_are_guarded(self, fake_async_redis):
        limiter = make_limiter(fake_async_redis, capacity=1, refill_tokens=1, refill_interval_seconds=60)
        app = _build_middleware_test_app(enabled=True, guarded_routes={("GET", "/guarded")}, limiter=limiter)

        with StarletteTestClient(app) as client:
            assert client.get("/guarded").status_code == 200
            assert client.get("/guarded").status_code == 429  # bucket now exhausted
            assert client.get("/free").status_code == 200  # never guarded
            assert client.get("/free").status_code == 200

    def test_fails_open_when_redis_call_raises(self, fake_async_redis, monkeypatch):
        limiter = make_limiter(fake_async_redis, capacity=1, refill_tokens=1, refill_interval_seconds=60)

        async def boom(*args, **kwargs):
            raise RedisError("redis is down")

        monkeypatch.setattr(limiter, "check", boom)
        app = _build_middleware_test_app(enabled=True, guarded_routes={("GET", "/guarded")}, limiter=limiter)

        with StarletteTestClient(app) as client:
            resp = client.get("/guarded")
            assert resp.status_code == 200  # allowed through despite Redis failing


class TestRateLimitMiddlewareHTTP:
    """Same behavior, exercised through the real FastAPI app rather than
    a minimal Starlette stand-in - confirms guarded_routes/response
    headers are wired up correctly in app.main, not just correct in
    isolation."""

    def test_headers_present_on_a_successful_request(self, api_client):
        from app.core.config import get_settings

        resp = api_client.post("/shorten", json={"original_url": "https://example.com/rl-1"})

        assert resp.status_code == 201
        assert resp.headers["x-ratelimit-limit"] == str(get_settings().RATE_LIMIT_BUCKET_CAPACITY)
        assert int(resp.headers["x-ratelimit-remaining"]) == get_settings().RATE_LIMIT_BUCKET_CAPACITY - 1

    def test_429_with_retry_after_once_bucket_is_exhausted(self, api_client):
        from app.main import app

        # Swap in a tiny bucket so the test doesn't need to make 20+ calls.
        app.state.rate_limiter = TokenBucketRateLimiter(
            app.state.redis, capacity=2, refill_tokens=2, refill_interval_seconds=60
        )

        for _ in range(2):
            assert api_client.post("/shorten", json={"original_url": "https://example.com/rl"}).status_code == 201

        resp = api_client.post("/shorten", json={"original_url": "https://example.com/rl"})
        assert resp.status_code == 429
        assert int(resp.headers["retry-after"]) > 0
        assert resp.headers["x-ratelimit-remaining"] == "0"

    def test_redirect_endpoint_is_not_rate_limited(self, api_client):
        from app.main import app

        app.state.rate_limiter = TokenBucketRateLimiter(
            app.state.redis, capacity=1, refill_tokens=1, refill_interval_seconds=60
        )

        create = api_client.post("/shorten", json={"original_url": "https://example.com/rl-redirect"})
        assert create.status_code == 201  # consumes the only token
        code = create.json()["short_code"]

        for _ in range(5):
            resp = api_client.get(f"/{code}", follow_redirects=False)
            assert resp.status_code == 307  # never blocked; only POST /shorten is guarded
