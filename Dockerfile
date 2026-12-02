# The Front desk's image, which Fly builds on every merge to main (ADR 28).
# The Phone page is built here and served by the Front desk; Node runs only in the first stage (ADRs 38, 54).

FROM python:3.12-slim-bookworm AS phone-page
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv
WORKDIR /app
# Nothing here syncs the libraries again, so this stage keeps only the checks' group installed below.
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_NO_SYNC=1
COPY pyproject.toml uv.lock ./
# Only the checks' group, which holds the pinned Node (pyproject.toml).
RUN uv sync --locked --no-default-groups --group dev --no-install-project
COPY package.json package-lock.json ./
RUN uv run npm ci --no-audit --no-fund
COPY vite.config.ts tsconfig.json ./
COPY phone_page phone_page
COPY scripts/build-phone-page scripts/
RUN scripts/build-phone-page

FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
# Only the Front desk's own group, so no machine-learning library is installed (ADR 62).
RUN uv sync --locked --no-default-groups --group front-desk --no-install-project
COPY src src
RUN uv sync --locked --no-default-groups --group front-desk
COPY --from=phone-page /app/phone_page/dist phone_page/dist
CMD ["/app/.venv/bin/front-desk"]
