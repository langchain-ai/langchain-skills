FROM node:22-bookworm-slim AS node-runtime
FROM ghcr.io/astral-sh/uv:0.11.24 AS uv-runtime
FROM python:3.14-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl git procps \
    && rm -rf /var/lib/apt/lists/*
COPY --from=node-runtime /usr/local/bin/node /usr/local/bin/node
COPY --from=node-runtime /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx
COPY --from=uv-runtime /uv /uvx /usr/local/bin/
ENV UV_TOOL_BIN_DIR=/usr/local/bin UV_CACHE_DIR=/opt/uv-cache UV_PYTHON_DOWNLOADS=never
RUN uv tool install 'managed-deepagents==0.11.4' \
    && cd /tmp && mda init smoke-cache \
    && cd smoke-cache && uv sync \
    && timeout 180s bash -c 'mda dev --no-browser --port 18102 >/tmp/mda-cache.log 2>&1 & pid=$!; until curl -fs http://127.0.0.1:18102/ok; do if ! kill -0 "$pid" 2>/dev/null; then cat /tmp/mda-cache.log; exit 1; fi; sleep 1; done; kill "$pid"; wait "$pid" || true' \
    && rm -rf /tmp/smoke-cache /tmp/mda-cache.log
COPY model.py /opt/mda-smoke/model.py
COPY README.md /app/README.md
WORKDIR /app
