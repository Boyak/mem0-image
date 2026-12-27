#!/bin/sh
set -eu

HISTORY_DIR=$(dirname "${HISTORY_DB_PATH:-/app/history/history.db}")
mkdir -p "$HISTORY_DIR"
chown -R mem0:mem0 "$HISTORY_DIR" || true

python - <<'PY'
import os
import time

import psycopg

host = os.environ.get("POSTGRES_HOST", "postgres")
port = os.environ.get("POSTGRES_PORT", "5432")
user = os.environ.get("POSTGRES_USER", "postgres")
password = os.environ.get("POSTGRES_PASSWORD", "")
admin_db = os.environ.get("POSTGRES_DB", "postgres")
app_db = os.environ.get("APP_DB_NAME", "mem0_app")

deadline = time.time() + int(os.environ.get("POSTGRES_WAIT_SECONDS", "60"))
last_error = None
while time.time() < deadline:
    try:
        with psycopg.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            dbname=admin_db,
            autocommit=True,
        ) as conn:
            exists = conn.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s",
                (app_db,),
            ).fetchone()
            if not exists:
                conn.execute(f'CREATE DATABASE "{app_db}"')
            break
    except Exception as exc:  # noqa: BLE001 - retry until Postgres is ready
        last_error = exc
        time.sleep(2)
else:
    raise SystemExit(f"Postgres is not ready: {last_error}")
PY

echo "Running Alembic migrations"
gosu mem0 alembic upgrade head

exec gosu mem0 uvicorn main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers "${UVICORN_WORKERS:-1}"
