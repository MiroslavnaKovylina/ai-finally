#!/usr/bin/env bash
# Start FinAlly in Docker (macOS/Linux). Idempotent: safe to run repeatedly.
# Pass --build to force a rebuild of the image.
set -euo pipefail

IMAGE="finally"
CONTAINER="finally"
PORT="8000"

# Resolve the project root (this script lives in scripts/).
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

FORCE_BUILD="false"
if [ "${1:-}" = "--build" ]; then
  FORCE_BUILD="true"
fi

# Build the image if it is missing, or when --build is passed.
if [ "$FORCE_BUILD" = "true" ] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "Building image '$IMAGE'..."
  docker build -t "$IMAGE" .
fi

# Ensure the bind-mount directory exists and is writable by the container.
mkdir -p db
chmod u+rwx db

# Replace any existing container so a restart picks up a fresh run.
if docker container inspect "$CONTAINER" >/dev/null 2>&1; then
  echo "Removing existing container '$CONTAINER'..."
  docker rm -f "$CONTAINER" >/dev/null
fi

# Only pass --env-file when .env exists; Docker errors on a missing file.
ENV_ARGS=()
if [ -f .env ]; then
  ENV_ARGS+=(--env-file .env)
fi

echo "Starting '$CONTAINER'..."
docker run -d \
  --name "$CONTAINER" \
  -p "${PORT}:8000" \
  -v "${ROOT}/db:/app/db" \
  "${ENV_ARGS[@]}" \
  "$IMAGE" >/dev/null

URL="http://localhost:${PORT}"
echo "FinAlly is running at ${URL}"

# Open the browser as a host-only convenience (best effort).
if command -v open >/dev/null 2>&1; then
  open "$URL" || true
elif command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL" || true
fi
