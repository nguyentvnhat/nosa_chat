# Image running the agent in production, next to docker-zulip.
#
#   docker build --build-context web=web/src -t nosa-agent nosa_agent
#
# The web UI imports the settings menu and the task styles from the chat
# app's web/src/moi/, which the "web" build context provides.
#   docker run --env-file agent.env nosa-agent migrate|run|web
#
# The web command needs NOSA_VIEC_HOST=0.0.0.0 to be reachable through
# a published port.

FROM node:24-slim AS web_ui
RUN npm install -g pnpm@12.16.1
# At the same depth as in the repository, for the imports from web/src.
WORKDIR /repo/nosa_agent/web_ui
COPY web_ui/package.json web_ui/pnpm-lock.yaml web_ui/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY --from=web internal_url.ts /repo/web/src/
COPY --from=web moi/ /repo/web/src/moi/
COPY web_ui/ ./
RUN pnpm build

FROM python:3.12-slim-bookworm
# psql and pg_dump, for scripts/create_db.sh and scripts/backup.sh.
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.16 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH=/app/.venv/bin:$PATH
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src/ src/
COPY scripts/ scripts/
RUN uv sync --frozen --no-dev
# The package finds the built UI at web_ui/dist next to src/.
COPY --from=web_ui /repo/nosa_agent/web_ui/dist web_ui/dist
USER nobody
ENTRYPOINT ["python", "-m", "nosa_agent"]
CMD ["run"]
