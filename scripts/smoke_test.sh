#!/usr/bin/env bash
set -euo pipefail

COMPOSE_FILE="docker-compose.prod.yml"
BASE_URL="${SMOKE_BASE_URL:-http://localhost}"

echo "[smoke] Booting production stack with ${COMPOSE_FILE}..."
docker compose -f "${COMPOSE_FILE}" up -d --build

cleanup() {
  if [[ "${1:-}" == "--cleanup" ]]; then
    echo "[smoke] Tearing down stack..."
    docker compose -f "${COMPOSE_FILE}" down
  fi
}
trap 'cleanup "${1:-}"' EXIT

echo "[smoke] Waiting for /api/health..."
for i in $(seq 1 30); do
  if curl -fsS "${BASE_URL}/api/health" | grep -q '"status":"ok"'; then
    echo "[smoke] /api/health OK"
    break
  fi
  sleep 2
  if [[ "$i" -eq 30 ]]; then
    echo "[smoke] ERROR: /api/health did not become healthy"
    exit 1
  fi
done

echo "[smoke] Checking /api/ready..."
curl -fsS "${BASE_URL}/api/ready" | grep -q '"status":"ready"'
echo "[smoke] /api/ready OK"

echo "[smoke] Checking frontend..."
curl -fsS "${BASE_URL}/" | grep -qi "MeetWhisper"
echo "[smoke] Frontend OK"

echo "[smoke] All smoke checks passed!"
