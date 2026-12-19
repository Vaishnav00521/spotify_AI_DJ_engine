#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
dest="${BACKUP_DIR:-/var/backups/aidj}"
keep="${BACKUP_KEEP_DAYS:-14}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
compose="docker compose --env-file ${ENV_FILE:-.env.production} -f docker-compose.prod.yml"
umask 077
mkdir -p "$dest"
$compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' > "$dest/db-$stamp.dump"
$compose exec -T backend tar -C /app/media -cf - . | gzip > "$dest/media-$stamp.tar.gz"
find "$dest" -type f \( -name 'db-*.dump' -o -name 'media-*.tar.gz' \) -mtime +"$keep" -delete
ls -l "$dest/db-$stamp.dump" "$dest/media-$stamp.tar.gz"
