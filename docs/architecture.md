# Architecture

Status: **Implemented.** Everything described below reflects the current
code in this repository (verified against it directly, not written first
and implemented later — see [`README.md`](../README.md) for the same
guarantee applied to the top-level docs). This file goes one level deeper
into the *why* behind each decision than the README does.

## 1. Request flow

```
                 ┌──────────────┐
   Client ──────▶│ Load Balancer │  (conceptual — a single backend instance
                 └──────┬───────┘   is what actually runs today; see §7)
        ┌────────────────┼────────────────┐
        ▼                ▼                ▼
  FastAPI #1        FastAPI #2        FastAPI #3
        │                │                │
        └────────────────┼────────────────┘
                          ▼
                 ┌─────────────────┐
                 │      Redis       │  shared cache + rate-limit state
                 └────────┬─────────┘
                          ▼
                 ┌─────────────────┐
                 │   PostgreSQL     │  source of truth for URL mappings
                 └─────────────────┘
```

Each FastAPI instance is stateless by construction: nothing that needs to
be shared across instances — cached URL lookups, rate-limit token buckets
— lives in process memory. Both live in Redis instead. That's what makes
"multiple instances" a meaningful claim rather than a diagram-only one:
[`app/middleware/rate_limiter.py`](../backend/app/middleware/rate_limiter.py)
and
[`app/repositories/url_cache_repository.py`](../backend/app/repositories/url_cache_repository.py)
hold no in-process state at all — every read and write goes to Redis, so
three uvicorn workers (or three containers) enforce one shared limit and
one shared cache, not three independent ones. This has **not** been
verified under an actual multi-instance load test (see §7 and the
README's Known Limitations) — the claim is about the code's design, not
about a measured result.

## 2. URL shortening & redirection

- `POST /shorten` ([`app/api/v1/urls.py`](../backend/app/api/v1/urls.py))
  creates a mapping: long URL → short code, optionally a caller-supplied
  `custom_alias`, optionally an `expires_at`. Written straight to
  PostgreSQL, which is the only source of truth for whether a code exists
  — the cache is never consulted or written on this path (see §4).
- `GET /{short_code}` resolves a short code
  ([`app/services/url_service.py:resolve_short_code`](../backend/app/services/url_service.py)):
  1. Check Redis for `url_cache:{short_code}`.
  2. On a hit, skip Postgres entirely and redirect from the cached value.
  3. On a miss, read PostgreSQL, populate Redis with a TTL capped at the
     link's own `expires_at` (§4), then redirect.
  4. If Redis raises on either the read or the write, the error is caught
     and logged inside the repository layer and treated as a plain cache
     miss — the redirect still resolves via PostgreSQL. Redis being down
     degrades latency, not correctness.
  5. Either way, a click is logged via a FastAPI `BackgroundTask`
     (referrer, user agent, timestamp) scheduled *after* the redirect
     response is already decided, so a slow or failing log write can
     never add latency to, or break, the redirect itself.

## 3. Short code generation

Random base62 (`generate_short_code` in
[`app/utils/base62.py`](../backend/app/utils/base62.py)), not an encoded
auto-increment ID. Two reasons this won over the sequential-ID approach
that's the more obvious default:

- Encoding a sequential ID needs the row's id *before* the code can be
  computed — an awkward two-phase insert (write the row, learn the id,
  write the code, maybe update the row).
- Sequential codes are trivially enumerable (`/1`, `/2`, `/3`, ...);
  random codes aren't.

Random generation also means custom aliases and generated codes share one
uniqueness story: both are just values in the same `short_code` column,
checked against the same index, rather than the cache and the database
needing to agree on two different kinds of key. Collisions are handled by
`create_short_url` in
[`app/services/url_service.py`](../backend/app/services/url_service.py):
an existence check followed by insert, retried up to 5 times on a race
(a concurrent request claiming the same code between the check and the
insert raises `IntegrityError`, caught and retried with a fresh
candidate) — astronomically unlikely to matter at the default length
(`SHORT_CODE_LENGTH=7`, 62⁷ ≈ 3.5 × 10¹² possible codes).

## 4. Caching strategy

- **Cache-aside (lazy loading) — populated on read, not on write.**
  Creating a short URL never touches Redis; the first redirect for that
  code does. This is a deliberate simplification, not just laziness: it
  means there's exactly one place a code's existence is decided
  (PostgreSQL), instead of the cache and the database needing to be kept
  in sync on every write.
- **TTL capped at the link's own expiry**
  (`_cache_ttl_seconds` in
  [`url_service.py`](../backend/app/services/url_service.py)), not a flat
  `URL_CACHE_TTL_SECONDS` for every entry. A link expiring in 30 seconds
  is cached for 30 seconds, not the full default — the cache entry dies
  with the link instead of outliving its own expiry as dead weight.
- **No negative caching.** A "not found" lookup is never cached, so a
  code that starts resolving moments after creation is never masked by a
  stale 404 from before it existed.
- **Fails open, not closed.** A Redis error on either the cache read or
  the cache write is caught at the repository layer, logged, and treated
  as a miss. The request that triggered it still succeeds via
  PostgreSQL — see §1 and §5 for why "degrade, don't fail" is the
  consistent choice across both Redis-backed subsystems here.
- **Verified without a real Redis.** The test suite exercises this
  entire path — including real Lua execution for the rate limiter (§5)
  — against `fakeredis`, not a live Redis instance. `docker-compose`
  still runs real Redis in every environment that matters (local dev,
  CI's integration path, and hypothetically-deployed), so this is a
  testing-speed decision, not a claim that fakeredis and Redis are
  interchangeable in production.

## 5. Rate limiting (token bucket, Redis-backed)

- Each client — currently identified by direct TCP peer IP, **not**
  `X-Forwarded-For` (see the comment on `_client_ip` in
  [`rate_limiter.py`](../backend/app/middleware/rate_limiter.py) for why
  trusting that header would be actively wrong with no reverse proxy in
  front of this service today) — gets a bucket with a capacity and refill
  rate, both configurable via environment variables
  (`RATE_LIMIT_BUCKET_CAPACITY`, `RATE_LIMIT_REFILL_TOKENS`,
  `RATE_LIMIT_REFILL_INTERVAL_SECONDS`).
- Bucket state (`tokens`, `last_refill`) lives in a Redis hash keyed
  `rate_limit:{path}:{ip}`, so every FastAPI instance enforces the same
  limit against the same client — not a per-instance limit that resets
  depending on which worker happens to handle a request.
- Token consumption and refill are **not** a read-then-write from
  application code — that would race under concurrency (two requests
  both read "3 tokens left," both get allowed, both write back,
  over-granting the limit exactly during a burst, which is the one
  moment it matters). Instead the whole
  read-refill-decide-write sequence is one Redis Lua script run via
  `EVAL`, which Redis executes atomically. This is verified directly,
  not assumed: `tests/test_rate_limiter.py` fires 200 concurrent
  `asyncio` requests at a capacity-10 bucket and asserts exactly 10 are
  granted.
- Refill is lazy — computed from elapsed wall-clock time inside the same
  script, not a background job repopulating buckets on a timer. An idle
  bucket costs nothing to "keep running."
- Exceeding the limit returns `429 Too Many Requests` with
  `Retry-After`, `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and
  `X-RateLimit-Reset` — `Retry-After` computed from the bucket's actual
  refill rate, not a fixed constant.
- **Fails open.** If Redis itself is unreachable, `RateLimitMiddleware`
  catches the error, logs it, and lets the request through rather than
  blocking `POST /shorten` entirely — an outage in the limiter's backing
  store shouldn't cascade into taking down URL creation. The cost is
  explicit: limits go unenforced for the duration of the outage. See the
  README's [Rate-Limiting Design](../README.md#rate-limiting-design)
  section for the full tradeoff discussion.
- The limiter key is built as `rate_limit:{path}:{identity}` — swapping
  "by IP" for "by API key / user ID" later is a change to what fills
  `{identity}`, not to the algorithm.

## 6. Data model

Two tables, both in
[`backend/app/models/`](../backend/app/models/), created by Alembic
migrations in
[`backend/alembic/versions/`](../backend/alembic/versions/):

- **`urls`** — `id`, `short_code` (unique, indexed — the actual lookup
  key), `custom_alias` (nullable; recorded separately from `short_code`
  purely as a record of caller intent for analytics/audit, not used for
  lookups), `original_url`, `created_at`, `expires_at` (nullable),
  `is_active` (defaults `true`).
- **`url_access_logs`** — `id`, `short_code` (indexed, referenced *by
  value* rather than a foreign key to `urls.id` — click logging runs from
  a background task that only has the short_code from the request path,
  and there's no delete flow today that could leave this pointing at a
  row that no longer exists), `accessed_at`, `referrer` (nullable),
  `user_agent` (nullable).

Analytics (`GET /analytics/{short_code}`) deliberately does **not** check
`is_active` or `expires_at` — a link's click history stays viewable after
the link itself stops redirecting, on the reasoning that "how many people
clicked this before it expired" is exactly the kind of question an
expired link's stats should still answer.

## 7. Deployment target

Not done, but no longer AWS-shaped either — `infrastructure/aws/` is a
leftover placeholder from an earlier plan and doesn't reflect the current
one. What runs today is only the local `docker-compose` stack described in
the [README](../README.md#getting-started) — Postgres, Redis, the FastAPI
backend, and an nginx-served React build, all on one host.

The actual current plan is a free-tier split deploy: Postgres + Redis +
the FastAPI backend on Render (one `render.yaml` Blueprint provisions all
three), and the React build on Vercel. Fully specified in
[`docs/deployment.md`](deployment.md) — env vars, exact steps, and the two
small code changes ([`app/core/config.py`](../backend/app/core/config.py)'s
`DATABASE_URL` scheme normalization,
[`docker-entrypoint.sh`](../backend/docker-entrypoint.sh)'s `$PORT`
binding) that made the existing Docker image deployable as-is on managed
infrastructure without diverging from what `docker-compose` runs locally.
This section will be updated once something is actually live, not before.

## 8. Non-goals

- No microservices split — this is one FastAPI service, deliberately.
- No custom load balancer implementation — that's infrastructure, not
  application code, and §1's load balancer stays conceptual until §7
  changes.
- No fabricated distributed-systems claims. Where something hasn't been
  verified — multi-instance rate limiting under real concurrent load,
  throughput/latency numbers — it's listed as a limitation in the
  [README](../README.md#known-limitations) rather than implied by a
  diagram.
