#!/usr/bin/env python3
"""Minimal OpenAI-compatible server for local/CI smoke tests."""

from __future__ import annotations

import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def embedding_for(text: str) -> list[float]:
    # Token hashing so overlapping words produce similar vectors for smoke tests.
    values = [0.0] * 1536
    tokens = [tok for tok in "".join(ch.lower() if ch.isalnum() else " " for ch in text).split() if tok]
    if not tokens:
        tokens = ["empty"]
    for token in tokens:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        for i, byte in enumerate(digest):
            values[(byte + i * 17) % 1536] += 1.0
    norm = sum(v * v for v in values) ** 0.5 or 1.0
    return [v / norm for v in values]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8") or "{}")

    def _send(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path in {"/healthz", "/v1/models"}:
            self._send({"data": [{"id": "mock"}]})
            return
        self._send({"error": "not found"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        payload = self._read_json()
        if self.path.endswith("/embeddings"):
            raw_input = payload.get("input", "")
            texts = raw_input if isinstance(raw_input, list) else [raw_input]
            self._send(
                {
                    "object": "list",
                    "data": [
                        {"object": "embedding", "index": i, "embedding": embedding_for(str(text))}
                        for i, text in enumerate(texts)
                    ],
                    "model": payload.get("model", "text-embedding-3-small"),
                }
            )
            return

        if self.path.endswith("/chat/completions"):
            user_text = ""
            for message in payload.get("messages", []):
                if message.get("role") == "user":
                    user_text = str(message.get("content", ""))
            memory_text = "User prefers dark mode in the dashboard."
            if "dark mode" not in user_text.lower():
                memory_text = user_text[-240:] or memory_text
            content = json.dumps({"memory": [{"id": "0", "text": memory_text, "attributed_to": "user"}]})
            self._send(
                {
                    "id": "chatcmpl-mock",
                    "object": "chat.completion",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": content},
                            "finish_reason": "stop",
                        }
                    ],
                }
            )
            return

        self._send({"error": f"unhandled path {self.path}"}, 404)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8089), Handler).serve_forever()
