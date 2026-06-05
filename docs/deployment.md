# Deployment

Status: **Configuration ready, not yet deployed.** [`render.yaml`](../render.yaml)
and [`frontend/vercel.json`](../frontend/vercel.json) exist and the app has
been adjusted to run correctly on managed infrastructure (see
[Code changes made for this](#code-changes-made-for-this) below), but no
one has clicked deploy yet — this repo doesn't have a live URL. Update this
line once it does, the same way every other status claim in this repo's
docs is expected to track reality.

This gets you: FastAPI + Postgres + Redis on **Render** (free tier), React
on **Vercel** (free tier). Total cost: $0, with the caveats in
[Free-tier caveats](#free-tier-caveats) below.

## Prerequisites

- This repo pushed to GitHub (both Render and Vercel deploy from a Git
  connection, not a local `git push` to them directly).
- A [Render](https://render.com) account and a [Vercel](https://vercel.com)
  account, both connected to that GitHub account.

## Part 1 — Backend + Postgres + Redis on Render

1. **Push `render.yaml` to the repo** (already at the repo root) — Render's
   "Blueprint" feature reads it directly.
2. In the Render dashboard: **New +** → **Blueprint** → select this repo.
   Render parses `render.yaml` and shows three resources it's about to
   create: `url-shortener-db` (Postgres), `url-shortener-redis` (Redis),
   `url-shortener-api` (the backend, built from
   [`backend/Dockerfile`](../backend/Dockerfile)).
3. Render will prompt for the two env vars marked `sync: false` in
   `render.yaml` — `BASE_URL` and `ALLOWED_ORIGINS`. **You don't know either
   value yet** (both depend on URLs Render/Vercel haven't assigned). Enter
   placeholders for now (e.g. `https://placeholder.com`) — you'll fix both
   in step 5 and 8.
4. Click **Apply**. Render provisions Postgres and Redis first, then builds
   and starts the backend — `docker-entrypoint.sh` runs `alembic upgrade
   head` automatically before `uvicorn` starts, so the schema is created on
   this very first deploy with no separate migration step.
5. Once the backend service shows **Live**, copy its URL from the Render
   dashboard (`https://url-shortener-api-xxxx.onrender.com` — the `xxxx` is
   assigned by Render, not predictable in advance). Open that service's
   **Environment** tab and set `BASE_URL` to this exact URL. Saving
   triggers an automatic redeploy (fast — no rebuild needed, just a
   restart with the new env var).
6. Verify: `curl https://<your-backend-url>/health` → `{"status":"ok"}`.

Leave `ALLOWED_ORIGINS` on its placeholder for now — it gets its real value
in Part 3, after Vercel hands you a frontend URL to put in it.

### If Blueprints don't work for you

Render's Blueprint YAML schema isn't something this repo can validate by
actually running a deploy — if the dashboard rejects a field in
`render.yaml`, provision the three resources manually instead (New +
→ PostgreSQL, New + → Redis (Key Value), New + → Web Service with
Environment = Docker, Dockerfile Path = `backend/Dockerfile`, Docker
Context = `backend`) and set the env vars from the
[reference table](#environment-variable-reference) below by hand. The app
itself doesn't care which path provisioned its infrastructure.

## Part 2 — Frontend on Vercel

1. In the Vercel dashboard: **Add New** → **Project** → import this repo.
2. Vercel scans the repo root and won't find a frontend by default — set
   **Root Directory** to `frontend`. It should then auto-detect the
   **Vite** framework preset (build command `npm run build`, output
   directory `dist`); leave those as detected.
3. Under **Environment Variables**, add `VITE_API_BASE_URL` = the Render
   backend URL from Part 1, step 5. This has to be set *before* the first
   build — Vite inlines `VITE_`-prefixed vars into the built JS at build
   time (see the comment in
   [`frontend/Dockerfile`](../frontend/Dockerfile) — same constraint
   applies here, just a different build system reading it).
4. Deploy. Vercel gives you a URL like `https://your-app.vercel.app`.
   [`frontend/vercel.json`](../frontend/vercel.json) adds the SPA rewrite
   rule react-router needs (a direct link to `/analytics/abc123` would
   otherwise 404 — this is the Vercel-specific equivalent of the
   `try_files` line in [`nginx.conf`](../frontend/nginx.conf), which only
   applies to the Docker/nginx path, not Vercel's own static hosting).

## Part 3 — Close the loop: CORS

Back in Render, open `url-shortener-api`'s **Environment** tab and set
`ALLOWED_ORIGINS` to the Vercel URL from Part 2, step 4 (exactly as shown
by Vercel, no trailing slash — e.g. `https://your-app.vercel.app`). Save;
the backend redeploys and now accepts requests from your live frontend.

Visit the Vercel URL, shorten a link, and follow it — that exercises the
whole chain (Vercel → Render API → Postgres write → Postgres read →
Redis cache write → redirect).

## Environment variable reference

| Variable | Set on | Value |
| --- | --- | --- |
| `DATABASE_URL` | Render backend | Auto-filled by `render.yaml`'s `fromDatabase` link. Manual setup: Postgres service's **Internal Connection String**. |
| `REDIS_URL` | Render backend | Auto-filled by `render.yaml`'s `fromService` link. Manual setup: Redis service's **Internal Connection String**. |
| `BASE_URL` | Render backend | The backend's own Render URL (Part 1, step 5). Used to build the `short_url` field in `POST /shorten` responses. |
| `ALLOWED_ORIGINS` | Render backend | The Vercel frontend's URL (Part 3). Comma-separated if you ever add a second origin (e.g. a custom domain). |
| `APP_DEBUG` | Render backend | `false` — already set by `render.yaml`. |
| `VITE_API_BASE_URL` | Vercel frontend | The backend's Render URL (Part 2, step 3). Build-time only — changing it requires a redeploy, not just a restart. |

Everything else (`RATE_LIMIT_*`, `URL_CACHE_TTL_SECONDS`,
`SHORT_CODE_LENGTH`, `MAX_URL_LENGTH`, `ANALYTICS_MAX_RECENT_ACCESSES`) is
already set to the same defaults documented in
[`.env.example`](../.env.example) — change them in the Render dashboard
only if you specifically want different limits in production than in
local dev.

## Code changes made for this

Two adjustments were needed for the existing code to run correctly on
managed infrastructure — both narrow, both still fully compatible with
local `docker-compose`:

- **`DATABASE_URL` scheme normalization**
  ([`app/core/config.py`](../backend/app/core/config.py)). Render (like
  Railway, Heroku, and Supabase) hands out Postgres connection strings as
  `postgres://` or a bare `postgresql://`. SQLAlchemy 2.0 requires the
  driver in the scheme (`postgresql+psycopg2://`) and raises on anything
  else. A `field_validator` on `Settings.DATABASE_URL` rewrites the scheme
  if needed, so the exact string a provider gives you can be pasted in
  directly. Covered by
  [`tests/test_config.py`](../backend/tests/test_config.py).
- **`$PORT` binding** ([`backend/docker-entrypoint.sh`](../backend/docker-entrypoint.sh)).
  Render and Railway both assign the public port via a `PORT` env var and
  route traffic there — a hardcoded `--port 8000` would mean the platform
  routes traffic to a port nothing is listening on. Now
  `--port "${PORT:-8000}"`: unset locally (docker-compose doesn't set
  `PORT`), so local behavior is unchanged.

## Free-tier caveats

Worth knowing before treating this as a permanent link, not discovering it
after:

- **Backend cold starts.** Render's free web services spin down after 15
  minutes of no traffic. The first request after that takes 30–60 seconds
  while it spins back up; every request after is normal speed until it
  idles out again. A demo link shared cold will feel like it's hanging
  before it works — that's this, not a bug.
- **Free Postgres expires after 30 days.** Render deletes free-tier
  PostgreSQL databases 30 days after creation. For an ongoing portfolio
  link, either recreate it periodically, upgrade that one resource to a
  paid plan, or point `DATABASE_URL` at a database from a provider whose
  free tier doesn't expire (e.g. [Neon](https://neon.tech) or
  [Supabase](https://supabase.com)) — the app only cares that
  `DATABASE_URL` is a working Postgres connection string, not which
  provider issued it.
- **Redis free-tier limits** — check the current storage/connection limits
  in Render's dashboard at provisioning time; they're a moving target this
  doc won't try to pin down. [Upstash](https://upstash.com) is a
  non-expiring alternative if needed, for the same reason as above.
- **Rate limiting is real in production too.** `RATE_LIMIT_BUCKET_CAPACITY=20`
  applies to your own testing, not just outside traffic — repeatedly
  hammering `POST /shorten` while verifying the deploy will hit your own
  429s. That's the feature working, not a deployment problem.

## Alternative: Railway instead of Render

Railway can run the same backend Docker image and provision Postgres/Redis
as add-on services from its dashboard. Two reasons this doc doesn't give
Railway the same `render.yaml`-equivalent treatment:

- Railway no longer has an ongoing free tier — new accounts get a one-time
  trial credit, then it's usage-billed (Hobby plan, ~$5/month minimum).
  For a demo link meant to stay up indefinitely at $0, Render is the
  option that actually satisfies that.
- Railway's declarative config (`railway.json`/`railway.toml`) shapes a
  single service's build/deploy behavior, not multi-service infra
  provisioning the way `render.yaml` does — there's no direct equivalent
  to hand you here with the same confidence.

If you still prefer Railway: New Project → Deploy from GitHub repo → Root
Directory `backend` (Railway auto-detects the Dockerfile) → add Postgres
and Redis from Railway's own add-on catalog → wire up the same env vars
from the [reference table](#environment-variable-reference) above using
the connection strings Railway provides for each add-on. The
`DATABASE_URL` scheme normalization and `$PORT` binding described above
apply identically on Railway.
