#!/bin/sh
set -eu
mkdir -p /app/media
chown -R 10001:10001 /app/media
if [ -n "${BOOTSTRAP_ADMIN_EMAIL:-}" ] && [ -n "${BOOTSTRAP_ADMIN_PASSWORD:-}" ]; then
  setpriv --reuid=10001 --regid=10001 --clear-groups -- python -m scripts.bootstrap \
    || echo "bootstrap did not complete; the server starts anyway"
fi
exec setpriv --reuid=10001 --regid=10001 --clear-groups -- \
  uvicorn --factory app.main:create_app \
  --host 0.0.0.0 --port "${PORT:-10000}" \
  --workers 1 --ws-max-size 32768 \
  --no-proxy-headers --no-access-log
