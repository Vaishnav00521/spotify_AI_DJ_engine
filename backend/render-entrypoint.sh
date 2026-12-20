#!/bin/sh
set -eu
mkdir -p /app/media
chown -R 10001:10001 /app/media
exec setpriv --reuid=10001 --regid=10001 --clear-groups -- \
  uvicorn --factory app.main:create_app \
  --host 0.0.0.0 --port "${PORT:-10000}" \
  --workers 1 --ws-max-size 32768 \
  --no-proxy-headers --no-access-log
