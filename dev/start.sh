#!/bin/sh
set -eu
umask 077
cd /app/superset_home
rm -f ./*.db
test -f /app/extension/dist/manifest.json || { echo "Build the extension first"; exit 1; }
superset db upgrade
if [ -n "${SUPERSET_ADMIN_PASSWORD:-}" ]; then
  printf '%s\n' "$SUPERSET_ADMIN_PASSWORD" >admin_password.tmp
  mv admin_password.tmp admin_password
elif [ ! -f admin_password ]; then
  python -c 'import secrets; print(secrets.token_urlsafe(24))' >admin_password.tmp
  mv admin_password.tmp admin_password
fi
superset fab create-admin --username admin --firstname Local --lastname Admin \
  --email admin@example.test --password "$(cat admin_password)" || true
superset init
python /app/dev/seed_demo.py
exec superset run -h 0.0.0.0 -p "${PORT:-8088}" --with-threads
