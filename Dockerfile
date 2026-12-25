FROM python:3.12-slim-bookworm AS phone-page
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_NO_SYNC=1
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-default-groups --group dev --no-install-project
COPY package.json package-lock.json ./
COPY phone_page/page/package.json phone_page/page/
COPY src/voicewell/benchmark/viewer/page/package.json src/voicewell/benchmark/viewer/page/
RUN uv run npm ci --no-audit --no-fund
COPY vite.config.ts tsconfig.base.json ./
COPY phone_page/page phone_page/page
COPY scripts/build-phone-page scripts/
RUN scripts/build-phone-page

FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-default-groups --group front-desk --no-install-project
COPY src src
RUN uv sync --locked --no-default-groups --group front-desk
COPY --from=phone-page /app/phone_page/dist phone_page/dist
CMD ["/app/.venv/bin/front-desk"]
