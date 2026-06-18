#!/bin/sh
set -e

if [ "$1" = "alembic" ]; then
  echo "Running database migrations..."
  shift
  exec python -m alembic "$@"
fi

echo "Starting FastAPI instance ${INSTANCE_ID:-api} on port ${PORT:-8000}..."
exec python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips '*'
