#!/usr/bin/env bash
# Build, run, test and push the EventFlow image from a developer machine (macOS/Linux/WSL).
# Produces the Task 14 evidence: local build, local run, public registry push and digest.
#
# Usage:  DOCKER_USER=zuhairamirali7 VERSION=v0.1.0 ./scripts/build-and-push.sh [build|run|push|all]
set -euo pipefail

DOCKER_USER="${DOCKER_USER:?set DOCKER_USER to your Docker Hub username}"
VERSION="${VERSION:-v0.1.0}"
IMAGE="docker.io/${DOCKER_USER}/eventflow"
EVIDENCE_DIR="docs/evidence/local"
GIT_SHA="$(git rev-parse --short HEAD 2>/dev/null || echo unknown)"
BUILD_DATE="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
mkdir -p "$EVIDENCE_DIR"

build() {
  echo "==> 1. Local build for this machine (eventflow:${VERSION})"
  docker build \
    --build-arg APP_VERSION="${VERSION#v}" --build-arg GIT_SHA="$GIT_SHA" --build-arg BUILD_DATE="$BUILD_DATE" \
    -t "eventflow:${VERSION}" . 2>&1 | tee "$EVIDENCE_DIR/build-${VERSION}.log"
  docker image ls eventflow | tee "$EVIDENCE_DIR/image-ls-${VERSION}.txt"
}

run() {
  echo "==> 2. Local run with Azure-like limits (0.25 CPU / 512 MiB), Postgres via docker compose"
  [ -f .env ] || { echo "Create .env from .env.example first (set JWT_SECRET, POSTGRES_PASSWORD, SEED_DEMO_PASSWORD)"; exit 1; }
  docker compose up -d db
  docker compose run --rm migrate
  docker compose --profile seed run --rm seed || true   # skips if already seeded
  docker compose up -d app
  for _ in $(seq 1 30); do curl -fsS http://localhost:8080/health/live >/dev/null 2>&1 && break; sleep 1; done
  {
    echo "\$ curl http://localhost:8080/health/live";  curl -fsS http://localhost:8080/health/live;  echo
    echo "\$ curl http://localhost:8080/health/ready"; curl -fsS http://localhost:8080/health/ready; echo
    echo "\$ curl http://localhost:8080/api/system/info"; curl -fsS http://localhost:8080/api/system/info; echo
    echo "\$ docker compose ps"; docker compose ps
    echo "\$ docker stats --no-stream"; docker stats --no-stream
  } | tee "$EVIDENCE_DIR/run-${VERSION}.txt"
  echo "Open http://localhost:8080 in your browser and take screenshots."
}

push() {
  echo "==> 3. Build linux/amd64 (Azure Container Apps) and push ${IMAGE}:${VERSION}"
  docker buildx inspect eventflow-builder >/dev/null 2>&1 || docker buildx create --name eventflow-builder --use
  docker buildx use eventflow-builder
  docker buildx build --platform linux/amd64 \
    --build-arg APP_VERSION="${VERSION#v}" --build-arg GIT_SHA="$GIT_SHA" --build-arg BUILD_DATE="$BUILD_DATE" \
    -t "${IMAGE}:${VERSION}" -t "${IMAGE}:sha-${GIT_SHA}" --push . 2>&1 | tee "$EVIDENCE_DIR/push-${VERSION}.log"
  docker buildx imagetools inspect "${IMAGE}:${VERSION}" | tee "$EVIDENCE_DIR/manifest-${VERSION}.txt"
  DIGEST="$(docker buildx imagetools inspect "${IMAGE}:${VERSION}" --format '{{json .Manifest.Digest}}' | tr -d '"')"
  echo "${IMAGE}@${DIGEST}" | tee "$EVIDENCE_DIR/digest-${VERSION}.txt"
  echo "Pushed. Make the repository PUBLIC on hub.docker.com if it is not already, and send this line back:"
  echo "    ${IMAGE}:${VERSION}  ${DIGEST}"
}

case "${1:-all}" in
  build) build ;;
  run) run ;;
  push) push ;;
  all) build; run; push ;;
  *) echo "usage: $0 [build|run|push|all]"; exit 2 ;;
esac
