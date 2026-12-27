# syntax=docker/dockerfile:1.7

ARG MEM0_GIT_REF=v2.2.1

FROM python:3.12-slim AS fetch
ARG MEM0_GIT_REF
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN curl -fsSL "https://github.com/mem0ai/mem0/archive/${MEM0_GIT_REF}.tar.gz" \
    | tar -xz --strip-components=1

FROM python:3.12-slim AS runtime
ARG MEM0_GIT_REF
ENV MEM0_GIT_REF=${MEM0_GIT_REF} \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HISTORY_DB_PATH=/app/history/history.db \
    PORT=8000

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl gosu \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --home /app --shell /usr/sbin/nologin mem0

WORKDIR /app
COPY --from=fetch /src/server /app
COPY --from=fetch /src/pyproject.toml /src/README.md /src/LICENSE /src/
COPY --from=fetch /src/mem0 /src/mem0

# Install server deps, then replace the PyPI mem0ai wheel with the pinned source tree
# so the REST server and library stay on the same upstream revision.
RUN pip install --no-cache-dir -r /app/requirements.txt \
    && pip install --no-cache-dir --no-deps /src \
    && mkdir -p /app/history \
    && chown -R mem0:mem0 /app

COPY docker/api/entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh

EXPOSE 8000
VOLUME ["/app/history"]
HEALTHCHECK --interval=15s --timeout=5s --start-period=40s --retries=8 \
    CMD curl -fsS "http://127.0.0.1:${PORT}/auth/setup-status" >/dev/null || exit 1

ENTRYPOINT ["/entrypoint.sh"]
