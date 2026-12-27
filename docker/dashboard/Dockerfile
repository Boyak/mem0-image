# syntax=docker/dockerfile:1.7

ARG MEM0_GIT_REF=v2.2.1

FROM node:20-alpine AS fetch
ARG MEM0_GIT_REF
RUN apk add --no-cache ca-certificates curl
WORKDIR /src
RUN curl -fsSL "https://github.com/mem0ai/mem0/archive/${MEM0_GIT_REF}.tar.gz" \
    | tar -xz --strip-components=1

FROM node:20-alpine AS base
RUN apk add --no-cache libc6-compat wget
WORKDIR /app

FROM base AS builder
COPY --from=fetch /src/server/dashboard /app
ENV NEXT_TELEMETRY_DISABLED=1
# Placeholders replaced at runtime by upstream entrypoint.sh
ENV NEXT_PUBLIC_API_URL=NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_INSTANCE_NAME=NEXT_PUBLIC_INSTANCE_NAME
RUN corepack enable pnpm \
    && pnpm install --frozen-lockfile \
    && pnpm build

FROM base AS runner
ARG MEM0_GIT_REF
ENV MEM0_GIT_REF=${MEM0_GIT_REF} \
    NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0 \
    NEXT_PUBLIC_API_URL=http://localhost:8888 \
    NEXT_PUBLIC_INSTANCE_NAME=Mem0 \
    API_INTERNAL_URL=http://mem0:8000

RUN addgroup --system --gid 1001 nodejs \
    && adduser --system --uid 1001 nextjs

COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static
COPY --from=builder --chown=nextjs:nodejs /app/entrypoint.sh /home/nextjs/entrypoint.sh
RUN chmod 755 /home/nextjs/entrypoint.sh

USER nextjs
EXPOSE 3000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD wget -qO- http://127.0.0.1:3000/api/health >/dev/null || exit 1

ENTRYPOINT ["/home/nextjs/entrypoint.sh"]
CMD ["node", "server.js"]
