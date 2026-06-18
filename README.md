# LatticeURL — Distributed Link Infrastructure

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Redis](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)](https://redis.io/)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](https://reactjs.org/)
[![Vite](https://img.shields.io/badge/Vite-5-646CFF?logo=vite&logoColor=white)](https://vitejs.dev/)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow)](LICENSE)
[![Tests: 133 passing](https://img.shields.io/badge/tests-133%20passing-0A9EDC)](https://github.com/Naman-the-Ace/Distributed_URL_Shortener/actions)
[![Coverage: 91%](https://img.shields.io/badge/coverage-91%25-0A9EDC)](https://github.com/Naman-the-Ace/Distributed_URL_Shortener/actions)

A portfolio-quality, distributed URL-shortening service built to demonstrate real backend engineering: FastAPI + PostgreSQL + Redis Streams, cookie-session authentication, Redis Lua token-bucket rate limiting, cache-aside reads, Alembic migrations, Prometheus/Grafana observability, Nginx load balancing, and a cybertech React/TypeScript frontend.

> **Upstream inspiration:** This project was initialized from the MIT-licensed [Chittalasailu/scalable-url-shortener](https://github.com/Chittalasailu/scalable-url-shortener) (commit `e14e07b`). The upstream copyright and permission notice are preserved in `LICENSE` and `NOTICE.md`. The current repository contains substantial independent additions: authenticated ownership, Redis Streams analytics with idempotent workers, Prometheus/Grafana, Nginx load balancing, TypeScript frontend, and comprehensive tests. The original MIT license terms apply to the imported portions; new code is licensed under the MIT license in `LICENSE`.

## Problem statement
URL shorteners turn long destinations into short, shareable links. At scale, the hard problems are not generating a short code; they are:
- keeping short-code allocation collision-safe under concurrent writers,
- serving redirects from a fast cache without letting the cache become stale or unsafe,
- enforcing abuse limits across many stateless API instances,
- recording clicks durably without slowing down the redirect,
- and operating the whole thing as observable, horizontally scalable infrastructure.

LatticeURL is built around exactly those trade-offs.

## Key engineering highlights
- **Collision-safe short codes:** cryptographically random Base62 codes and optional custom aliases; PostgreSQL `unique(short_code)` is the final authority, with bounded retries for races.
- **Cache-aside redirects:** Redis is populated lazily on read, never on write; TTL is capped at the link's own expiry; expired/inactive links are never cached; Redis failures degrade to PostgreSQL.
- **Atomic distributed rate limiting:** a single Redis Lua script performs read/refill/consume/write atomically using Redis `TIME`, so API-host clock skew cannot over-refill buckets. `429` responses include `Retry-After` and `X-RateLimit-*` headers; CORS exposes them.
- **Durable analytics:** redirects publish UUID-keyed events to a Redis Stream. Dedicated workers consume with consumer groups, explicit `ACK`, pending-entry recovery, retries, dead-letter handling, and idempotent database insertion. A PostgreSQL outbox provides fallback if stream publication fails. This is at-least-once transport with effectively-once database effects, not exactly-once delivery.
- **Cookie-session auth:** email/password registration/login, Argon2id password hashes, opaque server-side session tokens stored as SHA-256 hashes, HttpOnly/SameSite cookies, and owner-scoped URL management.
- **Observability:** Prometheus metrics (HTTP latency/cache/rate-limit/analytics), PostgreSQL and Redis exporters, Grafana provisioning, structured request IDs, and `/health/live` / `/health/ready` endpoints.
- **Docker Compose:** PostgreSQL, Redis, Alembic migration job, multiple FastAPI instances, analytics workers, React frontend, edge Nginx load balancer, Prometheus, and Grafana. Compose overlays support one, two, or three API instances.

## Technology stack
- **Backend:** Python 3.12+, FastAPI, Pydantic, SQLAlchemy 2, Alembic, asyncpg/psycopg2, Redis, Redis Lua, Prometheus client, pwdlib (Argon2id), email-validator.
- **Testing:** pytest, pytest-asyncio, HTTPX, fakeredis with Lua, Ruff, Black, MyPy.
- **Frontend:** React 18, TypeScript, Vite, React Router, Recharts, Lucide icons, hand-written CSS.
- **Infrastructure:** Docker, Docker Compose, Nginx, PostgreSQL 16, Redis 7, Prometheus, Grafana, postgres/redis exporters.
- **Load testing:** Locust.

## Architecture
```mermaid
flowchart TB
    subgraph Client ["Client / browser"]
        C[("User / curl / Locust")]
    end
    subgraph edge["Edge layer (port 8081)"]
        NGINX["Nginx load balancer"]
    end
    subgraph api["API pool (FastAPI/Uvicorn)"]
        A1["API-1"]
        A2["API-2"]
        A3["API-3"]
    end
    subgraph data["Data layer"]
        PG[("PostgreSQL 16<br/>source of truth")]
        REDIS[("Redis 7<br/>cache + streams + rate limits")]
    end
    subgraph workers["Background workers"]
        W[("Analytics workers<br/>Redis Streams consumer group")]
    end
    subgraph obs["Observability"]
        PROM[("Prometheus")]
        GRAF[("Grafana")]
    end

    C -->|HTTPS/HTTP| NGINX
    NGINX -->|round-robin /api and /{code}| A1
    NGINX --> A2
    NGINX --> A3
    A1 --> PG
    A2 --> PG
    A3 --> PG
    A1 --> REDIS
    A2 --> REDIS
    A3 --> REDIS
    A1 --> W
    A2 --> W
    A3 --> W
    W --> PG
    PROM -.-> A1 & A2 & A3
    PROM -.-> PG
    PROM -.-> REDIS
    GRAF --> PROM
```

### Request flow: URL creation
```mermaid
flowchart LR
    Client["Client"] -->|1. POST /api/v1/urls| API["FastAPI API"]
    API -->|2. Validate URL/alias/expiry| Validation["Pydantic validation"]
    Validation -->|3. Rate limit| RL["Redis Lua token bucket"]
    RL -->|4. Allowed?| DB["PostgreSQL INSERT urls<br/>unique(short_code) authority"]
    DB -->|5. Cache-aside populate| Redis["Redis SET url:v1:<code><br/>TTL = min(default, remaining life)"]
    DB -->|6. 201 + short_url| Client
```

### Request flow: redirect
```mermaid
flowchart LR
    Client["Client GET /{code}"] --> NGINX["Nginx"]
    NGINX -->|1. Look up| Redis["Redis cache url:v1:{code}"]
    Redis -->|hit + valid| API["307 redirect<br/>cache hit, no PostgreSQL"]
    Redis -->|miss/fail| PG["PostgreSQL SELECT urls"]
    PG -->|2. Validate active/expiry| Redis3["Redis SET (TTL capped at expiry)"]
    PG -->|3. 307 redirect| Client
    API -->|4. Publish click event| Stream["Redis Stream analytics:clicks"]
    Stream -->|5. Worker consumer group| Worker["Worker: insert click_events<br/>increment click_count<br/>ACK after DB commit"]
```

## Cache-aside strategy
- Redis is populated **only on read**, never on URL creation. PostgreSQL is the source of truth for whether a short code exists.
- Cache entries store `url_id`, target, expiration, and active state. TTL is `min(configured TTL, seconds until expires_at)`, so a cache entry never outlives the link.
- Expired/inactive URLs are not cached. Deletion/deletion invalidates the Redis key.
- Corrupt cache entries are discarded and treated as misses. Redis failures fall back to PostgreSQL; PostgreSQL failures fall back to cache for reads when possible.

## Token-bucket rate limiting
- Bucket state lives in Redis as `tokens` and `last_refill_ms`.
- A single Lua script reads `TIME`, refills, decides, decrements, and writes atomically.
- `Retry-After` is computed from the actual refill rate. `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset` are returned and exposed through CORS.
- Redis outages fail open by default; fail-closed is configurable.

## PostgreSQL schema
- `users(id, email, password_hash, created_at)`
- `auth_sessions(token_hash PK, user_id FK, expires_at)`
- `urls(id PK, owner_id FK, short_code UNIQUE, original_url, created_at, expires_at, is_active, click_count, is_custom_alias)`
- `click_events(id PK, event_id UNIQUE, url_id FK, occurred_at, referrer, referrer_host, user_agent, ip_hash)`
- `url_click_daily(url_id, bucket_date, clicks)` rollups
- `analytics_outbox(event_id PK, url_id FK, payload, published_at, attempts, last_error)`

Important indexes: `urls.short_code` (unique lookup/collision authority), `urls(owner_id, created_at, id)` (management/dashboard), `click_events(url_id, occurred_at, id)` (recent logs/time series), `click_events.event_id` (idempotency), and `analytics_outbox(published_at, created_at)` (retry relay).

## Local setup
```bash
git clone https://github.com/Naman-the-Ace/Distributed_URL_Shortener.git
cd Distributed_URL_Shortener
cp .env.example .env
# Edit .env if you need different ports or credentials.
docker-compose up --build
```
Services:
- Frontend/edge: `http://localhost:8081`
- API directly: `http://localhost:8002` (API-1), `8001` (API-2), `8003` (API-3 in the three-instance overlay)
- PostgreSQL: `localhost:5433`
- Redis: `localhost:6380`
- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3001` (admin/admin from `.env`)

Compose overlays:
- `docker compose up -d` — one API instance.
- `docker compose -f docker-compose.yml -f compose.two-apis.yml up -d` — two API instances.
- `docker compose -f docker-compose.yml -f compose.three-apis.yml up -d` — three API instances.

## API reference (versioned)
All versioned endpoints are cookie-authenticated except public redirect/health. Errors use `{ "error": { "code", "message", "details?", "request_id" } }`.

- `POST /api/v1/auth/register` — `{email, password}` → user + HttpOnly session cookie.
- `POST /api/v1/auth/login` — credentials → session cookie.
- `POST /api/v1/auth/logout` — clears session cookie.
- `GET /api/v1/auth/me` — current user.
- `POST /api/v1/urls` or legacy `POST /shorten` — `{original_url, custom_alias?, expires_at?}` → short URL.
- `GET /api/v1/urls?q=&status=&sort=&order=&limit=&offset=` — owner-scoped list.
- `DELETE /api/v1/urls/{short_code}` — owner-only soft deactivation.
- `GET /api/v1/stats/overview` — dashboard aggregates.
- `GET /api/v1/analytics/overview` and `GET /api/v1/analytics/urls/{short_code}` — clicks, time series, referrers, user agents, recent events.
- `GET /{short_code}` — public redirect (307), `410` for expired/inactive.
- `GET /api/v1/system/status` — PostgreSQL/Redis readiness.
- `GET /metrics` — Prometheus metrics.
- `GET /api/docs` — Swagger UI.

## Testing
Backend:
```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest --cov=app --cov-report=term-missing
ruff check app tests
black --check app tests
mypy app
```
Results measured locally: **133 backend tests passed, 91% coverage**; Ruff, Black, MyPy, frontend TypeScript, ESLint, Vitest, and Vite production build all pass.

## Load testing
Locust scenarios are in `load-tests/locustfile.py`: URL creation, warm-cache redirect, forced-cache-miss redirect, concurrent redirects, mixed read/write, and rate-limited traffic.

Measured locally (single API instance, 10 users, 60 s):
- URL creation: ~4.9 RPS, P50 ~520 ms, P95 ~1.7 s, P99 ~5.9 s, 0% errors after auth.
- Warm-cache redirect: ~22.5 RPS, P50 ~1.3 ms, P95 ~1.6 s, P99 ~7.4 s, 0% errors.
- Forced-cache-miss redirect: ~19.1 RPS, P50 ~1.5 ms, P95 ~1.9 s, P99 ~8.2 s, 0% errors.

Two API instances behind Nginx measured ~740 valid creations in 60 s (~8.8 RPS) with the same 10-user configuration, demonstrating shared Redis state and load distribution. The three-instance stack started successfully, but the local edge Nginx DNS resolution failed during the final validation window; the three-instance direct API test was not clean. Redis/RabbitMQ choice: Redis Streams was selected to avoid operating a separate RabbitMQ/Celery stack while still providing consumer groups, ACKs, retries, and dead-letter handling.

## Known limitations
- Session cookie is HttpOnly but not marked `Secure` by default; set `SESSION_COOKIE_SECURE=true` behind HTTPS.
- Redis and PostgreSQL are single containers in local Compose; production would need managed/HA offerings.
- Analytics delivery is at-least-once with idempotent DB effects, not exactly-once.
- Rate limiting is per trusted client IP; behind an untrusted proxy it can be spoofed unless `TRUSTED_PROXY_CIDRS` is configured correctly.
- Local benchmark numbers are laptop/Docker measurements, not production capacity estimates.

## Project structure
```
backend/            FastAPI app, SQLAlchemy models, Alembic migrations, tests
frontend/           React/TypeScript Vite SPA
infra/nginx         Edge load balancer and upstream configs
infra/prometheus    Prometheus configuration
infra/grafana       Datasource and dashboard provisioning
deploy/             Compose overlay examples
load-tests/         Locust scenarios
docs/               Architecture, deployment, screenshots, benchmarks
```

## License
MIT. See `LICENSE` and `NOTICE.md` for upstream provenance and attribution.
