"""Authenticated MCP bridge for a self-hosted Mem0 REST server.

OpenMemory was removed from mem0ai/mem0 in July 2026, and mem0ai/mem0-mcp was
archived in favor of the hosted Mem0 Platform MCP. This process talks only to
the OSS REST API (same pgvector-backed server as the dashboard).
"""

from __future__ import annotations

import json
import os
import secrets
from contextlib import asynccontextmanager
from typing import Any

import httpx
import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route

MEM0_BASE_URL = os.environ.get("MEM0_BASE_URL", "http://mem0:8000").rstrip("/")
MEM0_API_KEY = os.environ.get("MEM0_API_KEY", "")
MCP_AUTH_TOKEN = os.environ.get("MCP_AUTH_TOKEN", "")
DEFAULT_USER_ID = os.environ.get("MEM0_DEFAULT_USER_ID", "default")
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8080"))
REQUEST_TIMEOUT = float(os.environ.get("MEM0_TIMEOUT", "60"))

if not MCP_AUTH_TOKEN:
    raise RuntimeError("MCP_AUTH_TOKEN is required")
if not MEM0_API_KEY:
    raise RuntimeError("MEM0_API_KEY is required")


def _headers() -> dict[str, str]:
    return {"X-API-Key": MEM0_API_KEY, "Content-Type": "application/json"}


def _request(method: str, path: str, **kwargs: Any) -> Any:
    with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
        response = client.request(method, f"{MEM0_BASE_URL}{path}", headers=_headers(), **kwargs)
        if response.status_code >= 400:
            return {
                "error": "mem0_request_failed",
                "status": response.status_code,
                "detail": response.text,
            }
        if not response.content:
            return {"ok": True}
        try:
            return response.json()
        except json.JSONDecodeError:
            return {"raw": response.text}


def _dump(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False)


mcp = FastMCP(
    "mem0",
    host=HOST,
    port=PORT,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


@mcp.tool(description="Store a fact, preference, or conversation snippet in self-hosted Mem0.")
def add_memory(
    text: str,
    user_id: str | None = None,
    agent_id: str | None = None,
    run_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    infer: bool = True,
) -> str:
    payload: dict[str, Any] = {
        "messages": [{"role": "user", "content": text}],
        "user_id": user_id or DEFAULT_USER_ID,
        "infer": infer,
    }
    if agent_id:
        payload["agent_id"] = agent_id
    if run_id:
        payload["run_id"] = run_id
    if metadata:
        payload["metadata"] = metadata
    return _dump(_request("POST", "/memories", json=payload))


@mcp.tool(description="Semantic search over memories stored in self-hosted Mem0.")
def search_memories(
    query: str,
    user_id: str | None = None,
    agent_id: str | None = None,
    run_id: str | None = None,
    limit: int | None = None,
) -> str:
    filters = {"user_id": user_id or DEFAULT_USER_ID}
    if agent_id:
        filters["agent_id"] = agent_id
    if run_id:
        filters["run_id"] = run_id
    payload: dict[str, Any] = {"query": query, "filters": filters}
    if limit is not None:
        payload["top_k"] = limit
    return _dump(_request("POST", "/search", json=payload))


@mcp.tool(description="List memories for a user, agent, or run.")
def get_memories(
    user_id: str | None = None,
    agent_id: str | None = None,
    run_id: str | None = None,
    limit: int | None = None,
) -> str:
    params: dict[str, Any] = {"user_id": user_id or DEFAULT_USER_ID}
    if agent_id:
        params["agent_id"] = agent_id
    if run_id:
        params["run_id"] = run_id
    if limit is not None:
        params["top_k"] = limit
    return _dump(_request("GET", "/memories", params=params))


@mcp.tool(description="Fetch one memory by ID.")
def get_memory(memory_id: str) -> str:
    return _dump(_request("GET", f"/memories/{memory_id}"))


@mcp.tool(description="Replace the text of an existing memory.")
def update_memory(memory_id: str, text: str) -> str:
    return _dump(_request("PUT", f"/memories/{memory_id}", json={"text": text}))


@mcp.tool(description="Delete one memory by ID.")
def delete_memory(memory_id: str) -> str:
    return _dump(_request("DELETE", f"/memories/{memory_id}"))


@mcp.tool(description="Delete every memory for a user, agent, or run.")
def delete_all_memories(
    user_id: str | None = None,
    agent_id: str | None = None,
    run_id: str | None = None,
) -> str:
    params: dict[str, Any] = {}
    if user_id or not (agent_id or run_id):
        params["user_id"] = user_id or DEFAULT_USER_ID
    if agent_id:
        params["agent_id"] = agent_id
    if run_id:
        params["run_id"] = run_id
    return _dump(_request("DELETE", "/memories", params=params))


class BearerAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in {"/healthz", "/health"}:
            return await call_next(request)

        auth = request.headers.get("authorization", "")
        api_key = request.headers.get("x-api-key", "")
        token = ""
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
        elif api_key:
            token = api_key.strip()

        if not token or not secrets.compare_digest(token, MCP_AUTH_TOKEN):
            return JSONResponse(
                {"error": "unauthorized", "detail": "Provide Authorization: Bearer <MCP_AUTH_TOKEN> or X-API-Key."},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
        return await call_next(request)


async def healthz(_request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "backend": MEM0_BASE_URL})


def create_app() -> Starlette:
    streamable = mcp.streamable_http_app()
    sse = mcp.sse_app()

    @asynccontextmanager
    async def lifespan(_app: Starlette):
        # Mounted FastMCP apps do not run their own lifespan, so the
        # Streamable HTTP session manager has to be started here.
        async with mcp.session_manager.run():
            yield

    app = Starlette(
        routes=[
            Route("/healthz", healthz),
            Route("/health", healthz),
            Mount("/sse", app=sse),
            Mount("/", app=streamable),
        ],
        lifespan=lifespan,
    )
    app.add_middleware(BearerAuthMiddleware)
    return app


def main() -> None:
    uvicorn.run(create_app(), host=HOST, port=PORT, log_level="info")


if __name__ == "__main__":
    main()
