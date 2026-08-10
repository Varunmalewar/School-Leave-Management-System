#!/bin/sh
# Apply database migrations, then hand control to the web server (gunicorn).
set -e

echo "[entrypoint] Applying database migrations (alembic upgrade head)..."
alembic upgrade head

echo "[entrypoint] Starting web server..."
exec "$@"
