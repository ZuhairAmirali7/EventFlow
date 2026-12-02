#!/usr/bin/env bash
# Build and start the local stack, run migrations and seed demo data.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example. Edit the placeholder secrets (JWT_SECRET, passwords) and re-run."
  exit 1
fi

docker compose up --build -d db
# migrate runs automatically as a dependency of app; run it explicitly first for clear output.
docker compose build app
docker compose run --rm migrate
docker compose --profile seed run --rm seed
docker compose up -d app
echo "Waiting for the app..."
for _ in $(seq 1 30); do
  if curl -fsS http://localhost:8080/health/ready >/dev/null 2>&1; then
    echo "EventFlow is up: http://localhost:8080"
    exit 0
  fi
  sleep 2
done
echo "App did not become ready. Logs:" >&2
docker compose logs --tail 50 app >&2
exit 1
