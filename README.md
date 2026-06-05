# Scalable URL Shortening & Rate-Limiting System

A URL shortener built to demonstrate distributed-systems fundamentals rather than to reinvent bit.ly. The backend is FastAPI over PostgreSQL (source of truth) and Redis (cache-aside reads, atomic token-bucket rate limiting via a Lua script), with a React frontend and a Docker Compose stack that brings the whole system up with one command. The rate limiter's atomicity is verified directly: a test fires 200 concurrent requests at a capacity-10 bucket and asserts exactly 10 are granted.

[![Backend CI](https://github.com/Chittalasailu/scalable-url-shortener/actions/workflows/backend-ci.yml/badge.svg)](https://github.com/Chittalasailu/scalable-url-shortener/actions/workflows/backend-ci.yml)
[![Frontend CI](https://github.com/Chittalasailu/scalable-url-shortener/actions/workflows/frontend-ci.yml/badge.svg)](https://github.com/Chittalasailu/scalable-url-shortener/actions/workflows/frontend-ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![pytest](https://img.shields.io/badge/tests-127%20passing-0A9EDC?logo=pytest&logoColor=white)
![Coverage](https://img.shields.io/badge/coverage-99%25-brightgreen)
![License](https://img.shields.io/badge/license-MIT-yellow)

## Table of Contents

- [Demo](#demo)
- [Quick Start](#quick-start)
- [What This Project Demonstrates](#what-this-project-demonstrates)
- [Key Features](#key-features)
- [Architecture](#architecture)
- [Request Flows](#request-flows)
- [Atomic Redis Rate Limiting](#atomic-redis-rate-limiting)
- [Caching Strategy](#caching-strategy)
- [API Documentation](#api-documentation)
- [Frontend](#frontend)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Database Design](#database-design)
- [Data / Storage Design](#data--storage-design)
- [Testing & Quality](#testing--quality)
- [CI/CD](#cicd)
- [Docker Architecture](#docker-architecture)
- [Deployment](#deployment)
- [Configuration](#configuration)
- [Security & Reliability Considerations](#security--reliability-considerations)
- [Engineering Trade-offs](#engineering-trade-offs)
- [Scalability Considerations](#scalability-considerations)
- [Known Limitations](#known-limitations)
- [Roadmap](#roadmap)
- [Demo Walkthrough](#demo-walkthrough)
- [Interview Talking Points](#interview-talking-points)
- [License](#license)

## Demo

Screenshots below were captured directly from the real application — the actual React frontend and FastAPI backend in this repository, driven end-to-end with Playwright against a locally running instance. One honest caveat: this environment doesn't have Docker available, so instead of `docker-compose up`, the backend ran via `uvicorn` and the frontend via `npm run dev`, against a local Redis and a local SQLite database rather than PostgreSQL (no PostgreSQL credentials were available to script against safely). The application code exercised is identical either way — SQLite is the same substitution [`tests/conftest.py`](backend/tests/conftest.py) already makes for the automated test suite, for the same reason. Every value shown (the URL, the generated code, the click log, the rate-limit headers) is real output from that run, not fabricated.

### URL Shortening

![URL shortening form with a long URL entered](docs/screenshots/url-shortener.png)

The shorten form before submission — a realistic long URL entered, the optional custom-alias field with its validation hint.

### Generated Short URL

![Result card showing the generated short URL and copy button](docs/screenshots/shortened-url.png)

The result card after a successful `POST /shorten` — the generated short code, a copy button, the original URL, creation timestamp, and a link into that code's analytics.

### Analytics

![Analytics page showing total clicks and recent access log](docs/screenshots/analytics.png)

The analytics page for that same code after two real redirects — total click count plus the recent-access table (timestamp, referrer, user agent), sourced from `GET /analytics/{short_code}`.

### API Documentation

![FastAPI-generated Swagger UI listing all routes](docs/screenshots/swagger-api.png)

The interactive Swagger UI FastAPI generates automatically at `/docs` — every route in this README, live from the running server, not hand-written documentation.

### Rate Limiting

![Shorten form showing the rate-limit error banner after exceeding the bucket capacity](docs/screenshots/rate-limit.png)

The real error state after exhausting the token bucket (20 requests, the documented default) and submitting one more. The raw response behind this banner — captured from the same run — was:

```
HTTP/1.1 429 Too Many Requests
Retry-After: 2
X-RateLimit-Limit: 20
X-RateLimit-Remaining: 0
{"detail":"Rate limit exceeded. Please try again later."}
```

The banner itself reads the generic message rather than the specific retry time — a real, verified finding from this capture, not a display bug in the screenshot: `CORSMiddleware` in [`app/main.py`](backend/app/main.py) doesn't set `expose_headers`, so `Retry-After` and `X-RateLimit-*` reach the browser on the wire (as shown above) but aren't readable by the frontend's JavaScript across the CORS boundary. Left as-is here since fixing it wasn't in scope for this pass — noted rather than hidden.

The fastest way to see this yourself is [Quick Start](#quick-start) below. For a scripted, no-UI walkthrough of the same flow, see [Demo Walkthrough](#demo-walkthrough).

## Quick Start

Requires Docker and Docker Compose.

```bash
git clone https://github.com/Chittalasailu/scalable-url-shortener.git
cd scalable-url-shortener
cp .env.example .env
docker-compose up --build
```

Postgres and Redis start first; the backend waits on their healthchecks, runs Alembic migrations, then starts; the frontend waits on the backend's `/health`. Once it settles:

| Service | URL |
| --- | --- |
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| Swagger UI | http://localhost:8000/docs |
| ReDoc | http://localhost:8000/redoc |
| Health check | http://localhost:8000/health |

Ports come from [`.env.example`](.env.example) (`FRONTEND_PORT=5173`, `APP_PORT=8000`); `/docs` and `/redoc` are FastAPI's default interactive-docs routes, not custom endpoints.

## What This Project Demonstrates

- **Distributed rate limiting** — a token bucket whose state lives in Redis, not process memory, so it enforces one shared limit across however many stateless API instances are running, not a per-instance limit.
- **Atomic Redis operations under real concurrency** — the bucket's read-refill-decide-write sequence runs as a single Lua script via `EVAL`, closing a race that a naive read-then-write would have.
- **Concurrency correctness proven by test, not assumed** — `tests/test_rate_limiter.py` fires 200 concurrent `asyncio` requests at a capacity-10 bucket and asserts exactly 10 succeed.
- **Cache-aside architecture** — Redis is populated lazily on read, never on write, keeping PostgreSQL the single place a short code's existence is decided.
- **Graceful degradation on cache failure** — a Redis error on the cache path is caught and treated as a miss; redirects still resolve via PostgreSQL.
- **Database-as-source-of-truth design** — every write goes to PostgreSQL first; Redis holds nothing that PostgreSQL doesn't already have.
- **Asynchronous click tracking** — click logging runs as a FastAPI `BackgroundTask` scheduled after the redirect response is already sent, so a slow or failing log write never adds latency to the redirect.
- **API-level validation** — URL length, alias charset, reserved-alias collisions, and expiry-in-the-past are all rejected before touching the database.
- **Expiration handling** consistent across both the cache and database read paths.
- **Dockerized, multi-service local environment** — Postgres, Redis, the API, and the frontend all come up together with health-check-gated startup ordering.
- **Schema managed through migrations** — two Alembic revisions, applied automatically on container start.
- **Automated testing** — 127 tests, 99% line coverage, requiring no external Postgres/Redis to run.
- **CI/CD** — lint, type-check, and test on every push, for both the backend and the frontend, via GitHub Actions.
- **Frontend/backend separation** — a React SPA that only talks to the API over HTTP, deployable independently of it.

## Key Features

| Feature | Implementation | Why it matters |
| --- | --- | --- |
| Random short codes | `secrets.choice` over a 62-character alphabet, default length 7 ([`base62.py`](backend/app/utils/base62.py)) | Not sequentially enumerable, unlike an encoded auto-increment ID |
| Custom aliases | Optional `custom_alias`, 3–32 chars, `[A-Za-z0-9_-]` ([`schemas/url.py`](backend/app/schemas/url.py)) | Shares one uniqueness check with generated codes via the same `short_code` column |
| Reserved-alias protection | Alias rejected if it collides with `shorten`, `health`, `docs`, `redoc`, `openapi.json`, `favicon.ico`, `analytics` | An alias can never shadow a real route |
| Expiration | Optional `expires_at`, must be in the future at creation; enforced on every lookup | Consistent behavior whether served from cache or database |
| Redis cache-aside reads | Populated on first redirect, not on creation ([`url_cache_repository.py`](backend/app/repositories/url_cache_repository.py)) | A hot short code never touches PostgreSQL after its first lookup |
| PostgreSQL persistence | SQLAlchemy 2.0 models, Alembic-managed schema | Single source of truth for whether a code exists |
| Token-bucket rate limiting | Redis hash + Lua script, per-IP, on `POST /shorten` | Correct under concurrent bursts, not just sequential requests |
| Atomic bucket updates | Read-refill-decide-write in one `EVAL` call | Eliminates the read-then-write race a naive implementation would have |
| Per-IP identity | Direct TCP peer address, not `X-Forwarded-For` | No reverse proxy sits in front today; trusting that header would let a client spoof a fresh IP per request |
| `Retry-After` header | Computed from the bucket's actual refill rate | Tells a blocked client exactly how long until a token is available, not a fixed guess |
| `X-RateLimit-*` headers | `X-RateLimit-Limit`, `X-RateLimit-Remaining` on every guarded response | Standard client-facing rate-limit signaling |
| Async click tracking | `BackgroundTask` after the redirect response is sent | Logging latency or failure never affects the redirect |
| Click analytics | `GET /analytics/{short_code}` — total clicks + recent accesses | Survives the link expiring or being deactivated |
| React frontend | Shorten form, copy-to-clipboard result, analytics lookup — plain CSS, no UI framework | Minimal, dependency-light client for the API |
| Docker Compose | Postgres, Redis, backend, frontend, health-check-gated | One-command local environment |
| Alembic migrations | 2 revisions (`urls`, `url_access_logs`) | Schema changes are versioned, not applied by hand |
| Automated tests | 127 tests, 99% coverage, fixture-based (in-memory SQLite + `fakeredis`) | No external Postgres/Redis needed to run the suite |
| CI | Separate backend and frontend GitHub Actions workflows | Lint, type-check, test, and build enforced on every push |

## Architecture

```mermaid
flowchart TB
    User(["User"])

    subgraph compose["docker-compose stack"]
        FE["React SPA<br/>(nginx)"]
        API["FastAPI<br/>(uvicorn)"]

        subgraph data["Data layer"]
            PG[("PostgreSQL<br/>source of truth")]
            RD[("Redis")]
        end
    end

    User -->|"static assets"| FE
    User -->|"POST /shorten<br/>GET /:code<br/>GET /analytics/:code"| API
    API -->|"cache-aside GET/SET"| RD
    API -->|"token-bucket EVAL (Lua)"| RD
    API -->|"URL rows + click logs"| PG
```

Redis is shared for two unrelated purposes — cached URL lookups and rate-limit bucket state — both keyed separately (`url_cache:{code}` vs `rate_limit:{path}:{ip}`) in the same instance. PostgreSQL is the only store either the cache or the rate limiter can fall back to being wrong about; neither Redis role holds data that doesn't also exist, or can't be recomputed, on the PostgreSQL/request side.

## Request Flows

### URL Creation

```mermaid
flowchart LR
    C1["Client"] --> V["Pydantic validation<br/>(URL, alias, expiry)"]
    V --> RL["Rate limiter<br/>(Redis Lua EVAL)"]
    RL -->|allowed| DB["PostgreSQL INSERT<br/>(short_code unique)"]
    DB --> R1["201 response<br/>short_url, created_at, expires_at"]
    RL -->|blocked| E1["429 Too Many Requests"]
```

### Redirect

```mermaid
flowchart LR
    C2["Client GET /:code"] --> CH{"Redis<br/>cache lookup"}
    CH -->|hit| RD1["307 redirect"]
    CH -->|miss| DBQ["PostgreSQL SELECT"]
    DBQ --> SET["Redis SET<br/>(TTL capped at expiry)"]
    SET --> RD2["307 redirect"]
    RD1 -.->|background task| LOG["Click log write"]
    RD2 -.->|background task| LOG
```

### Analytics

```mermaid
flowchart LR
    C3["Client GET /analytics/:code"] --> API3["FastAPI"]
    API3 --> DB3["PostgreSQL:<br/>URL row + click count + recent accesses"]
    DB3 --> R3["200 response"]
```

### Rate Limiting

```mermaid
flowchart LR
    C4["Client POST /shorten"] --> MW["RateLimitMiddleware"]
    MW --> LUA["Redis Lua script:<br/>refill, check, decrement"]
    LUA -->|token available| PASS["Request proceeds"]
    LUA -->|no token| BLOCK["429 + Retry-After"]
```

## Atomic Redis Rate Limiting

`POST /shorten` is rate-limited per client IP by a **token bucket stored in Redis**, implemented in [`app/middleware/rate_limiter.py`](backend/app/middleware/rate_limiter.py). Default configuration (all overridable via environment variables):

```
RATE_LIMIT_ENABLED=true
RATE_LIMIT_BUCKET_CAPACITY=20              # max burst size
RATE_LIMIT_REFILL_TOKENS=20                # tokens added per interval
RATE_LIMIT_REFILL_INTERVAL_SECONDS=60      # refill interval
```

**Why a Lua script instead of a naive read-modify-write.** Reading the current token count, computing the refill, and writing the new count back are three separate steps. Done as independent Redis calls, two concurrent requests can both read "3 tokens left," both decide they're allowed, and both write back — over-granting the limit exactly during a burst, which is the one moment it matters. The entire read-refill-decide-write sequence instead runs as a single Lua script via `EVAL`, which Redis executes atomically — no other command can interleave partway through:

```lua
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
if available >= cost then
    available = available - cost
    allowed = 1
end
```

**This is verified by test, not just argued.** [`tests/test_rate_limiter.py`](backend/tests/test_rate_limiter.py) fires 200 concurrent `asyncio` requests at a capacity-10 bucket and asserts exactly 10 are granted — checked against the code in this repository as part of writing this document.

**Lazy refill.** Tokens accrue based on elapsed wall-clock time computed inside the same script, not a background job repopulating buckets on a schedule — an idle bucket costs nothing to "keep running."

**Response headers.** A blocked request gets:

```
HTTP/1.1 429 Too Many Requests
Retry-After: 42
X-RateLimit-Limit: 20
X-RateLimit-Remaining: 0
X-RateLimit-Reset: 1798675234
```

`Retry-After` is computed from the bucket's actual refill rate, not a fixed constant — it's exactly how long until at least one token is available again.

**Fail-open on Redis outage.** If Redis itself is unreachable, `RateLimitMiddleware` catches the error, logs it, and lets the request through rather than blocking `/shorten` entirely. The trade-off is explicit: limits go unenforced for the duration of the outage, in exchange for a Redis outage not also taking down URL creation.

**Per-IP identity.** The client's direct TCP peer address is used, not `X-Forwarded-For` — there's no reverse proxy in front of this service today, so trusting that header would let any client spoof a fresh IP on every request and bypass the limit entirely.

## Caching Strategy

Redirect lookups are cache-aside over Redis, implemented in [`app/services/url_service.py`](backend/app/services/url_service.py) and [`app/repositories/url_cache_repository.py`](backend/app/repositories/url_cache_repository.py):

```mermaid
flowchart TB
    R["GET /:code"] --> Q{"Redis GET<br/>url_cache:code"}
    Q -->|hit| H["Return cached value<br/>PostgreSQL not touched"]
    Q -->|miss or Redis error| P["PostgreSQL SELECT"]
    P --> S["Redis SET<br/>TTL = min(default TTL, seconds until expires_at)"]
    S --> H2["Return value"]
```

- **Populated on read, not on write.** Creating a short URL never touches Redis; the first redirect for that code does. PostgreSQL alone decides whether a code exists — the cache and the database never need to agree on that independently.
- **TTL capped at the link's own expiry.** A link expiring in 30 seconds is cached for 30 seconds, not the full default `URL_CACHE_TTL_SECONDS` — a cache entry never outlives its own expiry.
- **No negative caching.** A "not found" lookup is never cached, so a code that starts resolving moments after creation is never masked by a stale 404.
- **Correctness vs. availability, decided explicitly.** A Redis error on either the read or the write is caught and logged inside the repository layer and treated as a cache miss. The redirect still resolves via PostgreSQL — a Redis outage costs latency (every redirect falls back to a database read), not correctness or availability.

## API Documentation

Interactive, always-current docs are generated by FastAPI at `/docs` (Swagger UI) and `/redoc` once the backend is running. Verified directly against [`app/api/v1/urls.py`](backend/app/api/v1/urls.py) and [`app/api/v1/analytics.py`](backend/app/api/v1/analytics.py):

| Method | Path | Purpose | Success status |
| --- | --- | --- | --- |
| POST | `/shorten` | Create a short URL. Rate-limited per IP. | 201 |
| GET | `/{short_code}` | Redirect to the original URL. | 307 |
| GET | `/analytics/{short_code}` | Click count + recent access log. | 200 |
| GET | `/health` | Liveness check. | 200 |

### `POST /shorten`

```bash
curl -X POST http://localhost:8000/shorten \
  -H "Content-Type: application/json" \
  -d '{
        "original_url": "https://example.com/some/very/long/path",
        "custom_alias": "my-link",
        "expires_at": "2026-12-31T23:59:59Z"
      }'
```

`custom_alias` and `expires_at` are both optional. `custom_alias` must be 3–32 characters (letters, digits, `-`, `_`) and cannot be a reserved word.

**201 Created** (example values):

```json
{
  "short_code": "my-link",
  "short_url": "http://localhost:8000/my-link",
  "original_url": "https://example.com/some/very/long/path",
  "created_at": "2026-08-29T10:15:43.123456+00:00",
  "expires_at": "2026-12-31T23:59:59+00:00"
}
```

| Status | When |
| --- | --- |
| 201 | Created. |
| 409 | `custom_alias` is already taken. |
| 422 | Invalid URL, invalid/reserved alias, or `expires_at` in the past. |
| 429 | Rate limit exceeded. |
| 500 | Could not generate a unique code after 5 attempts. |

### `GET /{short_code}`

```bash
curl -i http://localhost:8000/my-link
```

Responds `307 Temporary Redirect` with a `Location` header on success. `404` if the code doesn't exist, `410 Gone` if expired or deactivated. Every successful redirect schedules a background click-log write (referrer, user agent, timestamp).

### `GET /analytics/{short_code}`

```bash
curl "http://localhost:8000/analytics/my-link?limit=20"
```

`limit` is optional (default 20, max 100, configurable via `ANALYTICS_MAX_RECENT_ACCESSES`). Works even after the link has expired or been deactivated.

**200 OK** (example values):

```json
{
  "short_code": "my-link",
  "original_url": "https://example.com/some/very/long/path",
  "created_at": "2026-08-29T10:15:43+00:00",
  "total_clicks": 42,
  "recent_accesses": [
    {
      "accessed_at": "2026-08-29T12:03:11+00:00",
      "referrer": "https://twitter.com/",
      "user_agent": "Mozilla/5.0 ..."
    }
  ]
}
```

`404` if the short code has never existed.

### `GET /health`

```bash
curl http://localhost:8000/health
```

```json
{ "status": "ok" }
```

### Error response shape

Domain errors (404 / 409 / 410 / 429 / 500) return:

```json
{ "detail": "Alias 'my-link' is already in use" }
```

Request validation errors (422, from FastAPI/Pydantic) return the standard FastAPI shape instead:

```json
{
  "detail": [
    { "loc": ["body", "original_url"], "msg": "Input should be a valid URL, relative URL without a base", "type": "url_parsing" }
  ]
}
```

[`frontend/src/services/api.js`](frontend/src/services/api.js) normalizes both shapes into a single user-facing string.

## Frontend

A React 18 + Vite single-page app, plain CSS, no UI framework or state-management library beyond React's own hooks.

| Path | Role |
| --- | --- |
| [`src/App.jsx`](frontend/src/App.jsx) | Route table (`react-router-dom`): `/` (shorten), `/analytics` and `/analytics/:shortCode` (lookup), catch-all 404 |
| [`src/pages/ShortenPage.jsx`](frontend/src/pages/ShortenPage.jsx) | Owns the shorten form's submit/loading/error state, calls `shortenUrl()` |
| [`src/pages/AnalyticsPage.jsx`](frontend/src/pages/AnalyticsPage.jsx) | Reads `:shortCode` from the URL, fetches analytics on change, cancels stale requests on unmount |
| [`src/components/ShortenForm.jsx`](frontend/src/components/ShortenForm.jsx) | Controlled form for `original_url` + optional `custom_alias`, client-side pattern hint matching the backend's alias rules |
| [`src/components/ResultCard.jsx`](frontend/src/components/ResultCard.jsx) | Shows the created short URL, copy-to-clipboard via `navigator.clipboard`, link to that code's analytics |
| [`src/components/AnalyticsLookupForm.jsx`](frontend/src/components/AnalyticsLookupForm.jsx) | Short-code input that navigates to `/analytics/:code` |
| [`src/components/AnalyticsSummary.jsx`](frontend/src/components/AnalyticsSummary.jsx) | Total click count + a table of recent accesses (time, referrer, user agent) |
| [`src/components/Navbar.jsx`](frontend/src/components/Navbar.jsx) | Two links: Shorten, Analytics |
| [`src/services/api.js`](frontend/src/services/api.js) | `axios` client; `extractErrorMessage()` normalizes both FastAPI error shapes (domain `{detail: string}` vs. validation `{detail: [...]}`) into one string, with a specific `429` message reading the `Retry-After` header |

Error handling is done at the page level (`try`/`catch` around each API call, rendered as an inline banner) rather than a global error boundary — there are only two data-fetching pages, so a shared boundary would be more indirection than the app currently needs.

```mermaid
flowchart LR
    U["User"] --> FE["React SPA"]
    FE -->|axios, VITE_API_BASE_URL| API["FastAPI"]
```

## Tech Stack

| Layer | Technology |
| --- | --- |
| **Backend** | FastAPI 0.115, Uvicorn 0.30 |
| **Database** | PostgreSQL 16, SQLAlchemy 2.0, Alembic 1.13 migrations |
| **Caching** | Redis 7 (sync client for cache/clicks, async client + Lua for rate limiting) |
| **Frontend** | React 18.3, Vite 5.4, react-router-dom 6.26, axios 1.7, plain CSS |
| **Testing** | pytest 8.3, pytest-asyncio, httpx, fakeredis 2.24 + lupa (real Lua execution), pytest-cov |
| **Code Quality** | Backend: ruff, black, mypy. Frontend: eslint 9 (flat config, React-aware) |
| **Infrastructure** | Docker, Docker Compose, nginx (serves the built frontend) |
| **CI/CD** | GitHub Actions — [`backend-ci.yml`](.github/workflows/backend-ci.yml), [`frontend-ci.yml`](.github/workflows/frontend-ci.yml) |
| **Deployment** | Configured for Render (backend + Postgres + Redis) and Vercel (frontend) — not currently live; see [Deployment](#deployment) |

## Project Structure

```
scalable-url-shortener/
├── docker-compose.yml
├── render.yaml                 # Render Blueprint: Postgres + Redis + backend
├── .env.example
├── docs/
│   ├── architecture.md
│   └── deployment.md           # Render + Vercel deploy walkthrough
├── backend/
│   ├── app/
│   │   ├── api/v1/              # routes: urls.py (shorten + redirect), analytics.py
│   │   ├── core/                 # config, DB session, Redis client factories, exceptions
│   │   ├── middleware/           # rate_limiter.py — token bucket + ASGI middleware
│   │   ├── models/                # SQLAlchemy models: URL, URLAccessLog
│   │   ├── repositories/          # data access: PostgreSQL + the Redis cache
│   │   ├── schemas/                # Pydantic request/response models
│   │   ├── services/                # business logic (url_service.py)
│   │   ├── utils/                    # base62 short-code generation
│   │   └── main.py                    # app assembly, middleware order, exception mapping
│   ├── alembic/                        # migrations
│   ├── tests/                           # 127 tests — unit, repository, and HTTP-level
│   ├── Dockerfile
│   └── docker-entrypoint.sh              # runs migrations, then starts uvicorn
└── frontend/
    ├── src/
    │   ├── components/       # ShortenForm, ResultCard, AnalyticsSummary, ...
    │   ├── pages/             # ShortenPage, AnalyticsPage
    │   ├── services/api.js     # axios client + error-message normalization
    │   └── styles/index.css
    ├── nginx.conf              # SPA fallback routing (Docker path)
    ├── vercel.json              # SPA fallback routing (Vercel path)
    └── Dockerfile
```

## Database Design

Two tables, defined in [`backend/app/models/`](backend/app/models/) and created by the Alembic migrations in [`backend/alembic/versions/`](backend/alembic/versions/):

```mermaid
erDiagram
    URLS ||--o{ URL_ACCESS_LOGS : "short_code (app-level link, not a DB foreign key)"
    URLS {
        int id PK
        string short_code UK "unique, indexed"
        string custom_alias "nullable"
        string original_url
        datetime created_at
        datetime expires_at "nullable"
        bool is_active
    }
    URL_ACCESS_LOGS {
        int id PK
        string short_code "indexed, not a FK"
        datetime accessed_at
        string referrer "nullable"
        string user_agent "nullable"
    }
```

`url_access_logs.short_code` references `urls.short_code` **by value, not a foreign key** — deliberately, per the comment in [`models/url_access_log.py`](backend/app/models/url_access_log.py): click logging runs from a background task that only has the short code from the request path, and there's no delete flow today that could leave it pointing at a row that no longer exists.

**Analytics stays available after a link expires or is deactivated.** [`get_analytics()`](backend/app/services/url_service.py) deliberately does not check `is_active` or `expires_at` — a link's click history remains queryable after the link itself stops redirecting.

## Data / Storage Design

- **PostgreSQL — source of truth.** URL metadata (`urls`) and click/access logs (`url_access_logs`). Every write lands here first; every fact the system knows ultimately traces back to a PostgreSQL row.
- **Redis — cache and rate-limit state, not source of truth.** Two independent uses of the same instance: (1) cached `short_code → {original_url, expires_at, is_active}` lookups, populated lazily and expendable at any time, and (2) token-bucket hashes for rate limiting. Redis is never consulted to decide whether a short code exists — only PostgreSQL is authoritative for that, which is exactly why a Redis outage degrades to slower reads rather than incorrect ones.

## Testing & Quality

**127 tests, 99% line coverage** — measured by running `pytest --cov=app --cov-report=term-missing` against the current code in this repository while writing this document.

Entirely fixture-based — no external Postgres or Redis needed:

- **PostgreSQL** is substituted with an in-memory SQLite engine. This also exercises a real edge case: SQLite doesn't round-trip timezone info on `DateTime` columns the way PostgreSQL does, which is exactly what `url_service._normalize_to_utc` defends against.
- **Redis** is substituted with `fakeredis`, with the `lupa` extra installed specifically so it executes real Lua (`EVAL`/`EVALSHA`) — without it, fakeredis can't run the rate limiter's script at all. This means `test_rate_limiter.py`'s 200-concurrent-request test exercises the same Lua code path the app runs against real Redis.

```bash
cd backend
pip install -r requirements-dev.txt
pytest                                          # 127 tests
pytest --cov=app --cov-report=term-missing      # with coverage
ruff check app tests                            # lint
black --check app tests                         # formatting
mypy app                                         # type checking
```

All four commands pass against the current code (`ruff`: all checks passed; `black`: no changes needed; `mypy`: no issues in 27 source files).

Test files: [`test_api_shorten.py`](backend/tests/test_api_shorten.py), [`test_api_redirect.py`](backend/tests/test_api_redirect.py), [`test_api_analytics.py`](backend/tests/test_api_analytics.py), [`test_rate_limiter.py`](backend/tests/test_rate_limiter.py) (includes the concurrency test), [`test_url_service.py`](backend/tests/test_url_service.py), [`test_repositories.py`](backend/tests/test_repositories.py), [`test_schemas.py`](backend/tests/test_schemas.py), [`test_base62.py`](backend/tests/test_base62.py), [`test_core.py`](backend/tests/test_core.py), [`test_config.py`](backend/tests/test_config.py).

The frontend has no dedicated test suite — see [Known Limitations](#known-limitations).

## CI/CD

Two independent GitHub Actions workflows, both triggered on push and pull request against `main`:

**[`backend-ci.yml`](.github/workflows/backend-ci.yml)** — Python 3.12, installs `requirements-dev.txt`, then runs `ruff check`, `black --check`, `mypy`, and `pytest --cov=app --cov-report=term-missing`, in that order. No Postgres/Redis service containers — the suite doesn't need them (see [Testing & Quality](#testing--quality)).

**[`frontend-ci.yml`](.github/workflows/frontend-ci.yml)** — Node 20, `npm ci`, then `npm run lint` (eslint) and `npm run build` (a production Vite build, doubling as a compile-level check since a build failure here would also break `docker-compose up`).

Neither workflow uploads coverage to an external service — coverage is measured and printed in the CI log, not tracked over time by a third-party tool.

## Docker Architecture

[`docker-compose.yml`](docker-compose.yml) defines four services:

| Service | Image / build | Healthcheck | Depends on |
| --- | --- | --- | --- |
| `postgres` | `postgres:16-alpine` | `pg_isready` | — |
| `redis` | `redis:7-alpine` | `redis-cli ping` | — |
| `backend` | built from [`backend/Dockerfile`](backend/Dockerfile) | `GET /health` | `postgres`, `redis` (both `service_healthy`) |
| `frontend` | built from [`frontend/Dockerfile`](frontend/Dockerfile), multi-stage (Node build → nginx) | `wget` against `/` | `backend` (`service_healthy`) |

**Startup order is health-gated, not just sequential.** `backend` only starts once both `postgres` and `redis` report healthy, not merely "container started." On start, [`docker-entrypoint.sh`](backend/docker-entrypoint.sh) runs `alembic upgrade head` and then execs `uvicorn`, so the schema is always current before the API accepts traffic. `frontend` only starts once `backend`'s own `/health` check passes.

**nginx** serves the frontend's static build in the Docker path and adds a SPA fallback (`try_files $uri $uri/ /index.html`) so a direct link to a client-side route like `/analytics/abc123` doesn't 404 on refresh — [`nginx.conf`](frontend/nginx.conf). The Vite build itself receives `VITE_API_BASE_URL` as a Docker build **arg** (not a runtime env var), because Vite inlines `VITE_`-prefixed variables into the built JS at build time.

## Deployment

**Configured, not currently deployed** — there is no live URL for this project.

Configuration exists for a free-tier split deployment: [`render.yaml`](render.yaml) is a Render Blueprint that provisions PostgreSQL, Redis, and the backend (built from the same Docker image used locally) together; [`frontend/vercel.json`](frontend/vercel.json) adds the SPA rewrite Vercel needs for the React frontend. The full walkthrough, environment-variable reference, and free-tier caveats (cold starts, free-Postgres expiry) are documented in [`docs/deployment.md`](docs/deployment.md).

Two code changes were made specifically so the existing Docker image would run correctly on managed infrastructure, without diverging from local `docker-compose` behavior: a `DATABASE_URL` scheme normalizer in [`app/core/config.py`](backend/app/core/config.py) (managed providers commonly hand out `postgres://`, which SQLAlchemy 2.0 rejects), and `$PORT`-aware binding in [`docker-entrypoint.sh`](backend/docker-entrypoint.sh) (Render/Railway assign the listening port via an env var rather than a fixed one).

## Configuration

Documented in full in [`.env.example`](.env.example); no secrets are shown here, only variable names and safe placeholder values.

| Variable | Group | Purpose |
| --- | --- | --- |
| `APP_NAME`, `APP_DEBUG`, `APP_PORT`, `BASE_URL` | Application | App title, debug flag, the port the backend listens on, and the base URL used to build `short_url` in responses |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT`, `DATABASE_URL` | Database | Postgres credentials/DSN. `DATABASE_URL` is the actual SQLAlchemy connection string the app reads |
| `REDIS_PORT`, `REDIS_URL`, `URL_CACHE_TTL_SECONDS` | Redis | Connection string and the default cache TTL for URL lookups |
| `RATE_LIMIT_ENABLED`, `RATE_LIMIT_BUCKET_CAPACITY`, `RATE_LIMIT_REFILL_TOKENS`, `RATE_LIMIT_REFILL_INTERVAL_SECONDS` | Rate Limiting | Token-bucket capacity and refill behavior — see [Atomic Redis Rate Limiting](#atomic-redis-rate-limiting) |
| `ALLOWED_ORIGINS`, `SHORT_CODE_LENGTH`, `MAX_URL_LENGTH` | Validation / CORS | Comma-separated CORS origins, generated short-code length, max accepted URL length |
| `ANALYTICS_MAX_RECENT_ACCESSES` | Analytics | Upper bound for `?limit=` on the analytics endpoint |
| `VITE_API_BASE_URL`, `FRONTEND_PORT` | Frontend | Build-time API base URL for the React app, and the host port nginx is published on |

## Security & Reliability Considerations

Only what's actually implemented — no authentication exists in this project, and nothing below claims otherwise:

- **Input validation** on every write — URL length, alias charset, reserved-alias collisions, and expiry-in-the-past are all rejected by Pydantic validators before reaching the database.
- **Reserved-alias protection** so a custom alias can never shadow a real route (`/shorten`, `/health`, `/docs`, `/redoc`, `/openapi.json`, `/favicon.ico`, `/analytics`).
- **Expiration and deactivation checks** applied consistently on both the cache and database read paths — a link can't redirect past its `expires_at` by hitting a stale cache entry.
- **Rate limiting** as the sole abuse control on link creation — see [Atomic Redis Rate Limiting](#atomic-redis-rate-limiting).
- **Parameterized queries throughout**, via SQLAlchemy's Core `select()`/ORM layer — no raw string-interpolated SQL anywhere in the codebase.
- **Secrets never hardcoded** — all credentials and connection strings are read from environment variables (`.env`, gitignored); [`.env.example`](.env.example) contains placeholders only.
- **Redis failure handled explicitly, not left to crash** — both the cache and the rate limiter catch `RedisError` and degrade (to a cache miss, or to allowing the request) rather than propagating a 500.
- **CORS** configured via `ALLOWED_ORIGINS`, enforced by FastAPI's `CORSMiddleware`, applied outside the rate limiter so a browser can still read a `429` response's body instead of seeing an opaque CORS failure.
- **Database constraints as the real backstop for uniqueness** — `short_code` has a unique index; a race between the application's existence check and the insert is caught as an `IntegrityError` and retried, not silently ignored.

## Engineering Trade-offs

### Lua vs. `WATCH`/`MULTI`

A Redis transaction (`WATCH`/`MULTI`/`EXEC`) could also make the token-bucket update atomic, but it requires a round trip per retry when the watched key changes under contention — exactly what happens under the bursty traffic this limiter exists to handle. A single Lua script sent via `EVAL` runs entirely inside Redis in one round trip, with no retry loop needed, and is what [`tests/test_rate_limiter.py`](backend/tests/test_rate_limiter.py) verifies directly.

### Redis cache vs. database

Redis is never the source of truth for whether a short code exists — PostgreSQL is, always. This was a deliberate simplification: it means there's exactly one place uniqueness and existence are decided, instead of the cache and the database needing a consistency protocol between them.

### Fail-open Redis

Both the URL cache and the rate limiter degrade rather than fail when Redis is unreachable: the cache falls back to PostgreSQL, the rate limiter lets the request through. This prioritizes the core feature (URL creation and redirects working) over strict enforcement during a Redis outage — a system with different requirements could reasonably choose to fail closed instead.

### Background click tracking

Click logging happens in a `BackgroundTask` scheduled after the redirect response is already sent. A redirect should not get slower — or fail — because analytics logging is slow or briefly unavailable; the two concerns are decoupled on purpose.

### Random Base62 over sequential IDs

Encoding a sequential database ID would make short codes trivially enumerable (`/1`, `/2`, `/3`, ...) and would need the row's ID before the code could be computed — an awkward two-phase insert. Random generation avoids both, at the cost of a (astronomically unlikely, at 62⁷ ≈ 3.5 × 10¹² possible codes) collision check on insert.

### Per-IP rate limiting

The limiter currently trusts `request.client.host` — the direct TCP peer — rather than `X-Forwarded-For`, because no reverse proxy sits in front of this service today and trusting that header from an untrusted client would let anyone bypass the limit by setting it to a new value per request. Behind a trusted load balancer or reverse proxy, this would need to change to read the client IP from that header instead, trusting it only because the proxy — not the client — is the one setting it.

## Scalability Considerations

**Designed for horizontal scaling, not load-tested at it.** Every piece of shared state — cached URL lookups, rate-limit bucket contents — lives in Redis, and every durable fact lives in PostgreSQL; nothing lives in a FastAPI process's memory. That's what would make running multiple stateless backend instances behind a load balancer behave correctly rather than just look like it does, since none of them would hold private state the others can't see.

What's actually been verified: correctness under concurrency at the request level (the 200-concurrent-request rate-limiter test), not throughput or latency under multi-instance load. No load test has been run against this stack, so no throughput or latency numbers are reported here — see [Known Limitations](#known-limitations).

Architecture-level scalability properties that do exist in the code today:

- Stateless FastAPI instances (nothing cached in process memory).
- Shared Redis for cache and rate-limit state across instances.
- Shared PostgreSQL as the single source of truth.
- Cache-aside reads, so read load against PostgreSQL drops as the cache warms.
- Atomic, Redis-native rate limiting that stays correct regardless of which instance handles a given request.
- Background click writes, decoupled from redirect latency.
- A fully Dockerized service boundary between frontend, backend, and each data store.

## Known Limitations

Listed deliberately rather than left for someone else to discover:

- **No authentication.** Anyone can create or look up short links; rate limiting is the only abuse control that exists today.
- **No admin/edit/delete endpoints.** A link's `expires_at` and `is_active` can't be changed after creation through the API.
- **No frontend test suite.** The backend's 127 tests cover the API; the frontend is checked by lint (`eslint`) and a production build in CI, not by component or integration tests.
- **No multi-instance load test.** The rate limiter and cache are designed to be correct across multiple stateless FastAPI instances, but that hasn't been verified by actually running more than one instance under load.
- **Not deployed.** Deployment configuration exists (see [Deployment](#deployment)) but has not been run — there is no live URL.
- **Per-IP limiting assumes no trusted proxy.** Deploying behind a load balancer or reverse proxy would require switching the rate limiter's client-identity logic to a trusted `X-Forwarded-For` (or similar) header — see [Engineering Trade-offs](#engineering-trade-offs).

## Roadmap

Reasonable next steps given the current architecture — not implemented, and not claimed as such above:

- Authentication (e.g. API keys or user accounts) and per-user link ownership.
- Admin endpoints to edit or deactivate an existing link.
- A frontend test suite (component tests at minimum).
- An actual multi-instance load test against the rate limiter and cache.
- Trusted-proxy-aware client-IP resolution for the rate limiter.
- Observability: structured logging, metrics, and/or distributed tracing.
- Running the existing Render/Vercel deployment configuration for a live demo URL.
- Validating horizontal scaling in practice, not just by design.

## Demo Walkthrough

A scripted path through the core flow using `curl`, reproducible against a local `docker-compose up --build` (see [Quick Start](#quick-start)). All values below are illustrative examples, not live output.

1. **Start the stack:** `docker-compose up --build`, wait for all four services to report healthy.
2. **Open the frontend:** http://localhost:5173.
3. **Shorten a URL** — either in the UI, or directly:
   ```bash
   curl -X POST http://localhost:8000/shorten \
     -H "Content-Type: application/json" \
     -d '{"original_url": "https://example.com/some/very/long/path"}'
   ```
4. **Follow the short link** — the `short_url` from the response above, e.g. `curl -i http://localhost:8000/<short_code>` — returns `307` with a `Location` header pointing back at the original URL.
5. **Open analytics** for that code — in the UI at `/analytics/<short_code>`, or `curl http://localhost:8000/analytics/<short_code>` — `total_clicks` reflects the redirect from step 4.
6. **Trigger the rate limit** by sending more than `RATE_LIMIT_BUCKET_CAPACITY` (default 20) requests to `/shorten` within `RATE_LIMIT_REFILL_INTERVAL_SECONDS` (default 60) — the 21st returns `429` with a `Retry-After` header.
7. **Open Swagger** at http://localhost:8000/docs to explore the same endpoints interactively.

## Interview Talking Points

- **Why Lua instead of `WATCH`/`MULTI` for the rate limiter?** A single `EVAL` call makes the read-refill-decide-write sequence atomic in one round trip, with no retry-on-conflict loop — see [Engineering Trade-offs](#engineering-trade-offs).
- **Why Redis for both caching and rate limiting, in the same instance?** Both need low-latency shared state visible to every backend instance; separate key prefixes (`url_cache:` vs `rate_limit:`) keep the two uses from colliding.
- **Why cache-aside instead of write-through?** Creating a URL and caching it are decoupled — PostgreSQL alone decides existence, so there's one place, not two, that has to be correct.
- **Why is PostgreSQL the source of truth instead of Redis?** Durability and the uniqueness constraint on `short_code` — Redis has no equivalent of a unique index enforced at write time.
- **How does concurrency actually threaten a naive rate limiter?** Two simultaneous requests can both read the same "N tokens left" value before either writes back, both get allowed, and the limit is over-granted right when a burst makes it matter — the scenario the 200-concurrent-request test in `test_rate_limiter.py` reproduces directly.
- **What happens if Redis goes down?** Two independent fail-open paths: the cache falls back to PostgreSQL reads (slower, still correct), and the rate limiter lets requests through unthrottled (faster, unenforced) — a deliberate availability-over-enforcement choice, not an oversight.
- **How is expiration enforced consistently?** The same `_raise_if_unavailable` check runs against both a cache hit and a fresh database read, so a link can't outlive its `expires_at` by being served from a stale cache entry.
- **How does click tracking avoid slowing down redirects?** It's a `BackgroundTask` scheduled after the redirect response object is already returned to the ASGI server — the client never waits on the log write.
- **How would this scale horizontally today?** All shared state (cache, rate-limit buckets) already lives in Redis and PostgreSQL, not in-process — adding backend instances behind a load balancer wouldn't require an architecture change, though it hasn't been load-tested.
- **What would have to change behind a reverse proxy?** The rate limiter's client-identity logic — currently the direct TCP peer, which would need to become a trusted `X-Forwarded-For` read once a proxy, not the client, controls that header.

## License

MIT — see [`LICENSE`](LICENSE).
