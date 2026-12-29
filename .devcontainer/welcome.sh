#!/usr/bin/env bash
set -euo pipefail

COMPOSE_FILE=".devcontainer/compose.codespaces.yaml"

echo ""
echo "==> Starting PostgreSQL 16 + Apache Superset 6.1 (SupersetGenie)..."
if ! docker compose -f "$COMPOSE_FILE" up -d; then
  echo "==> Prebuilt image unavailable; building locally..."
  docker compose -f "$COMPOSE_FILE" up -d --build
fi

echo "==> Waiting for Apache Superset health check on port 8088..."
for i in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8088/health >/dev/null 2>&1; then
    break
  fi
  sleep 3
done

if ! curl -fsS http://127.0.0.1:8088/health >/dev/null 2>&1; then
  echo "Superset did not become healthy in time. Inspect logs with:"
  echo "  docker compose -f $COMPOSE_FILE logs -f superset"
  exit 1
fi

ADMIN_PASSWORD="$(docker compose -f "$COMPOSE_FILE" exec -T superset cat /app/superset_home/admin_password 2>/dev/null || true)"
if [ -n "${CODESPACE_NAME:-}" ] && [ -n "${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-}" ]; then
  APP_URL="https://${CODESPACE_NAME}-8088.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}"
else
  APP_URL="http://localhost:8088"
fi

echo ""
echo "================================================================"
echo "  SupersetGenie is ready!"
echo "  URL:      ${APP_URL}"
echo "  Username: admin"
echo "  Password: ${ADMIN_PASSWORD}"
echo ""
echo "  Next: Sign in -> SQL -> SQL Lab -> open the ByteGenie sidebar"
echo "  and select the preloaded 'dynamics-zoho-hrstop' model."
echo "================================================================"
echo ""
