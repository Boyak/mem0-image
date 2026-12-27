#!/usr/bin/env python3
"""List MCP tools, add a memory, and search it back."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

MCP_URL = os.environ.get("MCP_URL", "http://127.0.0.1:8080/mcp")
TOKEN = os.environ.get("MCP_AUTH_TOKEN", "ci-mcp-token-change-me")


def rpc(method: str, params: dict | None = None, session_id: str | None = None, req_id: int = 1):
    body = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params is not None:
        body["params"] = params
    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    request = urllib.request.Request(MCP_URL, data=json.dumps(body).encode("utf-8"), headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read().decode("utf-8")
            session = response.headers.get("Mcp-Session-Id") or session_id
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"{method} failed: {exc.code} {exc.read().decode('utf-8', 'replace')}") from exc

    payload = raw
    if raw.startswith("event:") or "data:" in raw:
        for line in raw.splitlines():
            if line.startswith("data:"):
                payload = line[5:].strip()
    data = json.loads(payload)
    if "error" in data:
        raise SystemExit(f"{method} error: {data['error']}")
    return data.get("result", data), session


def tool_text(result: dict) -> str:
    content = result.get("content") or []
    if content and isinstance(content[0], dict):
        return str(content[0].get("text", ""))
    return json.dumps(result)


def main() -> None:
    _, session = rpc(
        "initialize",
        {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "mem0-smoke", "version": "0.1.0"},
        },
        req_id=1,
    )
    # notifications/initialized has no id
    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session:
        headers["Mcp-Session-Id"] = session
    note = urllib.request.Request(
        MCP_URL,
        data=json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode("utf-8"),
        headers=headers,
    )
    try:
        urllib.request.urlopen(note, timeout=30).read()
    except urllib.error.HTTPError:
        pass

    listed, session = rpc("tools/list", {}, session_id=session, req_id=2)
    names = [tool["name"] for tool in listed.get("tools", [])]
    print("tools:", ", ".join(names))
    for required in ("add_memory", "search_memories"):
        if required not in names:
            raise SystemExit(f"missing tool {required}")

    added, session = rpc(
        "tools/call",
        {
            "name": "add_memory",
            "arguments": {
                "text": "Remember that I prefer dark mode in the dashboard.",
                "user_id": "smoke",
                "infer": False,
            },
        },
        session_id=session,
        req_id=3,
    )
    print("add:", tool_text(added)[:500])

    searched, _ = rpc(
        "tools/call",
        {
            "name": "search_memories",
            "arguments": {"query": "dark mode dashboard", "user_id": "smoke", "limit": 5},
        },
        session_id=session,
        req_id=4,
    )
    text = tool_text(searched)
    print("search:", text[:800])
    if "dark mode" not in text.lower() and "dashboard" not in text.lower():
        raise SystemExit("search did not return the stored memory")
    print("MCP smoke test passed")


if __name__ == "__main__":
    sys.exit(main())
