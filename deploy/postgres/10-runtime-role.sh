#!/bin/sh
set -eu
# Executed only when PostgreSQL initializes a new data volume.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv runtime_password ARENA_DB_PASSWORD
CREATE ROLE arena_api LOGIN PASSWORD :'runtime_password';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO arena_api;
SQL
