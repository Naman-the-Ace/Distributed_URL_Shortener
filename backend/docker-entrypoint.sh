#!/bin/sh
set -e

echo "Running database migrations..."
python -m alembic upgrade head

echo "Starting FastAPI application..."
# Render/Railway inject PORT and route traffic to whatever it's set to;
# docker-compose doesn't set it, so this falls back to the fixed port
# docker-compose.yml and the Dockerfile's HEALTHCHECK both expect.
exec python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
