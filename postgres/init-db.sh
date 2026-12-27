#!/bin/bash
set -euo pipefail

# Creates the application database used for users, API keys, and request logs.
# pgvector stores memories in POSTGRES_DB (default: postgres).
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    SELECT 'CREATE DATABASE mem0_app'
    WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'mem0_app')\gexec
EOSQL
