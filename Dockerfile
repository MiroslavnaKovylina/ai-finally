# syntax=docker/dockerfile:1

# Stage 1: build the Next.js frontend as a static export.
# Produces /frontend/out (Next.js `output: 'export'` target).
FROM node:20-slim AS frontend
WORKDIR /frontend
# Install from the committed lockfile for reproducible builds.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python backend served by uvicorn on port 8000.
FROM python:3.12-slim AS backend
# uv is the Python package manager (pinned binary from the official image).
COPY --from=ghcr.io/astral-sh/uv:0.9.9 /uv /uvx /bin/
WORKDIR /app
# Install dependencies from the committed lockfile.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
# Copy backend source and finish the (project) install.
COPY backend/ ./
RUN uv sync --locked --no-dev
# Copy the frontend static export into the directory FastAPI serves.
# The app mounts static files at `static/` with /api/* taking precedence
# and serves one root page (SPA fallback is not supported).
COPY --from=frontend /frontend/out ./static
ENV PATH="/app/.venv/bin:$PATH"
# SQLite database lives on the bind-mounted db/ directory (parent auto-created).
ENV DB_PATH="/app/db/finally.db"
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
