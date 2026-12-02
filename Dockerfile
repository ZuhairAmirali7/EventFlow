# EventFlow: single container serving the FastAPI API and the compiled React SPA.
#
# Base images are parameterised (see docs/DECISIONS.md D8). CI and normal builds use the
# defaults below. For reproducible production builds pin by digest, e.g.
#   --build-arg PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:<digest>
#   --build-arg NODE_IMAGE=node:22.12-alpine@sha256:<digest>
# (digests are intentionally not hard-coded: resolve them with
#  `docker buildx imagetools inspect <image>` on a machine that can reach the registry).
ARG NODE_IMAGE=node:22.12-alpine
ARG PYTHON_IMAGE=python:3.12-slim-bookworm

# ---------------------------------------------------------------- frontend build
FROM ${NODE_IMAGE} AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------------------------------------------------------------- python deps
FROM ${PYTHON_IMAGE} AS deps
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
RUN python3 -m venv /opt/venv
WORKDIR /build
COPY backend/requirements.txt ./
RUN /opt/venv/bin/python -m pip install --no-cache-dir -r requirements.txt

# ---------------------------------------------------------------- runtime
FROM ${PYTHON_IMAGE} AS runtime

ARG APP_VERSION=0.0.0-dev
ARG GIT_SHA=unknown
ARG BUILD_DATE=unknown

LABEL org.opencontainers.image.title="EventFlow" \
      org.opencontainers.image.description="EventFlow event booking platform (FastAPI + React), university project" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${GIT_SHA}" \
      org.opencontainers.image.created="${BUILD_DATE}" \
      org.opencontainers.image.licenses="UNLICENSED"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    STATIC_DIR=/app/static \
    PORT=8080 \
    APP_VERSION=${APP_VERSION}

# Non-root user: fixed uid/gid, no home directory, no login shell.
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid 10001 --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin app

WORKDIR /app

# Code stays owned by root and read-only for the app user (--chmod gives a=rX, no write bits).
COPY --from=deps --chmod=a+rX /opt/venv /opt/venv
COPY --chmod=a+rX backend/app ./app
COPY --chmod=a+rX backend/alembic ./alembic
COPY --chmod=a+rX backend/alembic.ini ./alembic.ini
COPY --from=frontend --chmod=a+rX /src/dist ./static

USER 10001:10001
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=3s --start-period=15s --retries=3 \
  CMD ["python3", "-c", "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/health/live', timeout=2).status == 200 else 1)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-access-log"]
