# mem0-image

Production Docker images for a self-hosted [Mem0](https://github.com/mem0ai/mem0) stack, published to GHCR so TrueNAS SCALE can run it as a custom app. TrueNAS cannot build from source, so this repo pins upstream, builds the images, and ships a Compose file that only pulls.

Pinned upstream: **Mem0 Python SDK v2.2.1** (`VERSION`). That is the latest `v*` SDK release as of 27 Dec 2026. `main` has later server/dashboard commits (including the default LLM change away from retired `gpt-5-mini`); bump `VERSION` when a newer SDK tag ships, or temporarily set the Docker build-arg `MEM0_GIT_REF` to a commit SHA.

Official Docker Hub images (`mem0/mem0-api-server`, `mem0/openmemory-*`) are stale. Upstream's own Compose file still builds a `--reload` dev image.

## Images

| Image | Role |
| --- | --- |
| `ghcr.io/boyak/mem0-api` | FastAPI REST server, Alembic on start, no `--reload` |
| `ghcr.io/boyak/mem0-dashboard` | Next.js dashboard |
| `ghcr.io/boyak/mem0-mcp` | Authenticated MCP bridge in front of the same REST API |
| `pgvector/pgvector:pg17` | Postgres + pgvector (pulled from Docker Hub) |

Tags: the upstream version (`2.2.1`) and `latest`. Target platform is `linux/amd64` (Intel N100). arm64 is not published.

## MCP choice

The deployment exposes Mem0 to agents over the network.

| Candidate | Status |
| --- | --- |
| OpenMemory MCP (`openmemory/api` in mem0ai/mem0) | Removed from the monorepo on 29 Jul 2026. Last tree used its own memory runtime, not this pgvector REST server, and had no MCP auth. |
| [mem0ai/mem0-mcp](https://github.com/mem0ai/mem0-mcp) | Archived Mar 2026. Talks to the Mem0 **cloud** `MemoryClient`, not a self-hosted OSS server. |
| Hosted `https://mcp.mem0.ai/mcp` | Cloud platform. Out of scope. |

This repo therefore ships a small MCP server that calls the self-hosted REST API with `ADMIN_API_KEY`. It binds `0.0.0.0`, speaks Streamable HTTP at `/mcp` and SSE at `/sse/sse`, and requires `Authorization: Bearer $MCP_AUTH_TOKEN` or `X-API-Key`.

## TrueNAS deploy

1. Create host paths, for example:
   - `/mnt/Storage_1/mem0/postgres`
   - `/mnt/Storage_1/mem0/history`
2. Make the GHCR packages public (see below), or add a registry login.
3. Apps → Discover Apps → ⋮ → Install via YAML.
4. Paste `docker-compose.yaml`. Put the values from `.env.example` in the environment editor. Replace `truenas.local` with the NAS hostname or IP.
5. Open the dashboard at `DASHBOARD_URL` and finish `/setup`, or call the API with `X-API-Key: $ADMIN_API_KEY`.

Postgres is not published to the host. Only the API (`8888`), dashboard (`3000`), and MCP (`8080`) ports are.

### GHCR visibility

The first publish creates **private** packages. TrueNAS can pull them only after one of:

- Package settings → Change visibility → **Public** for `mem0-api`, `mem0-dashboard`, and `mem0-mcp`.
- Or Apps → Configuration → Docker Registries → Other Registry: URI `https://ghcr.io`, username = GitHub user, password = classic PAT with `read:packages`.

Until the first successful `main` publish, the tags in Compose do not exist yet.

### Environment

| Variable | Purpose |
| --- | --- |
| `OPENAI_API_KEY` | Default LLM + embedder provider |
| `OPENAI_BASE_URL` | Optional OpenAI-compatible base URL |
| `MEM0_DEFAULT_LLM_MODEL` | Set explicitly. v2.2.1 still defaults to retired `gpt-5-mini`; this Compose file uses `gpt-6-luna` |
| `MEM0_DEFAULT_EMBEDDER_MODEL` | Default `text-embedding-3-small` |
| `JWT_SECRET` | Dashboard session signing |
| `POSTGRES_PASSWORD` | Required |
| `ADMIN_API_KEY` | REST `X-API-Key` and the MCP bridge's backend credential |
| `MCP_AUTH_TOKEN` | Token remote MCP clients must send |
| `DASHBOARD_URL` | CORS origin; must match the browser URL of the dashboard |
| `NEXT_PUBLIC_API_URL` | API URL the **browser** uses |
| `MEM0_TELEMETRY` | Keep `false` |

## MCP clients

Streamable HTTP (preferred):

`http://<truenas-host>:8080/mcp`

SSE (legacy):

`http://<truenas-host>:8080/sse/sse`

If Nginx Proxy Manager or a Cloudflare tunnel terminates TLS, use the public HTTPS URL and keep the bearer token.

Cursor `mcp.json`:

```json
{
  "mcpServers": {
    "mem0": {
      "type": "http",
      "url": "http://truenas.local:8080/mcp",
      "headers": {
        "Authorization": "Bearer ${env:MCP_AUTH_TOKEN}"
      }
    }
  }
}
```

Claude Code:

```bash
claude mcp add --transport http mem0 http://truenas.local:8080/mcp \
  --header "Authorization: Bearer $MCP_AUTH_TOKEN"
```

Tools: `add_memory`, `search_memories`, `get_memories`, `get_memory`, `update_memory`, `delete_memory`, `delete_all_memories`.

## Bump the upstream version

1. Check [mem0ai/mem0 releases](https://github.com/mem0ai/mem0/releases) for a newer `vX.Y.Z` Python SDK tag.
2. Put that version in `VERSION` (no `v` prefix).
3. Update the image tags in `docker-compose.yaml` and `.env.example`.
4. Merge to `main`. The publish workflow rebuilds all three images.

A daily workflow opens that bump PR automatically when a newer SDK release appears. A weekly schedule rebuilds the current pin so base-image updates land.

## Local build

```bash
docker build -f docker/api/Dockerfile --build-arg MEM0_GIT_REF=v2.2.1 -t mem0-api:local .
docker build -f docker/dashboard/Dockerfile --build-arg MEM0_GIT_REF=v2.2.1 -t mem0-dashboard:local .
docker build -f mcp/Dockerfile -t mem0-mcp:local .
```

API health: `GET /auth/setup-status` and `GET /docs`.

## License

Build files in this repo are provided for self-hosting. Mem0 itself is Apache-2.0; the images redistribute upstream source at the pinned revision.
