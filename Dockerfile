# Stage 1: Node.js runtime
FROM node:22-bookworm-slim AS node_runtime


# Stage 2: Python backend
FROM python:3.14-slim-bookworm

WORKDIR /app

# Python and Playwright configuration
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

# Install system dependencies
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        libstdc++6 \
        libatomic1 \
    && rm -rf /var/lib/apt/lists/*

# Copy Node.js and npm from Stage 1
COPY --from=node_runtime /usr/local/bin/node /usr/local/bin/node

COPY --from=node_runtime /usr/local/lib/node_modules \
    /usr/local/lib/node_modules

RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js \
        /usr/local/bin/npm \
    && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js \
        /usr/local/bin/npx

# Match local npm version
RUN npm install -g npm@11.6.2

# Install Python dependencies
COPY requirements.txt requirements-lock.txt ./

RUN python -m pip install --no-cache-dir \
    -r requirements-lock.txt

# Install Playwright Chromium and Linux dependencies
RUN python -m playwright install --with-deps chromium \
    && chmod -R a+rX /ms-playwright \
    && rm -rf /var/lib/apt/lists/*

# Install backend website build dependencies
COPY build_environment/package.json \
     build_environment/package-lock.json \
     ./build_environment/

RUN npm --prefix /app/build_environment ci \
    --no-audit --no-fund

# Copy application source code
COPY . .

# Create non-root application user
RUN groupadd --gid 10001 devagent \
    && useradd \
        --uid 10001 \
        --gid 10001 \
        --create-home \
        --shell /usr/sbin/nologin \
        devagent \
    && mkdir -p \
        /app/data \
        /app/workspaces \
        /app/reports \
        /app/logs \
    && chown -R devagent:devagent \
        /app/data \
        /app/workspaces \
        /app/reports \
        /app/logs

# Allow temporary Tailwind build files
RUN chown devagent:devagent /app/build_environment

ENV HOME=/home/devagent

USER devagent

# Backend and preview ports
EXPOSE 8000 8001

# Start FastAPI
CMD ["python", "-m", "uvicorn", "app.api.main:app", \
     "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]