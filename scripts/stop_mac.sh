#!/usr/bin/env bash
# Stop and remove the FinAlly container (macOS/Linux). Idempotent.
# The db/ directory is left untouched so data persists.
set -euo pipefail

CONTAINER="finally"

if docker container inspect "$CONTAINER" >/dev/null 2>&1; then
  echo "Stopping and removing '$CONTAINER'..."
  docker rm -f "$CONTAINER" >/dev/null
  echo "Stopped."
else
  echo "Container '$CONTAINER' is not running."
fi
