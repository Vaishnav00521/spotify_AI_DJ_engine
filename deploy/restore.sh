#!/usr/bin/env sh
set -eu
[ $# -eq 1 ] || { echo "usage: deploy/restore.sh <db-dump-file>" >&2; exit 2; }
cd "$(dirname "$0")/.."
compose="docker compose --env-file ${ENV_FILE:-.env.production} -f docker-compose.prod.yml"
$compose stop backend web
$compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' < "$1"
$compose up -d backend web
