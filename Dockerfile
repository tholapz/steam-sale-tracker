# Stage 1: Build dependencies with uv
FROM python:3.12-slim AS builder

# Install uv from its official image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Copy dependency files first for layer caching
COPY pyproject.toml uv.lock ./
COPY src/ ./src/

# Install production dependencies into /app/.venv
RUN uv sync --no-dev --frozen

# Stage 2: Lean production image
FROM python:3.12-slim AS final

WORKDIR /app

# Copy the virtual environment and source from builder
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src

# Create data directory for the SQLite volume mount
RUN mkdir -p /data

ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

CMD ["python", "-m", "steam_sale_tracker.main"]
