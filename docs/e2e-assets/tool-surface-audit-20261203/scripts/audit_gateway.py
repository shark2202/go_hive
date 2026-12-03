#!/usr/bin/env python3
"""Fake OpenAI-compatible gateway for the tool-surface audit.

Records `tools[]` and tool results verbatim. The script's second step uses
``{"$inventory": "select"}``, resolved against the newest search_tools
inventory result, so the capture can load every searchable tool in one call.

Usage:
    python3 audit_gateway.py --port 19100 --log requests.jsonl --script script.json
"""

from __future__ import annotations

import argparse
import json
import re
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SEARCHABLE_BLOCK = re.compile(r"<searchable_tools>(.*?)</searchable_tools>", re.DOTALL)
TOOL_NAME = re.compile(r"^[a-z][a-z0-9_]*$")

LOG_PATH = ""
SCRIPT: list[dict] = []
SCRIPT_LOCK = threading.Lock()
CALL_INDEX = 0
LOG_LOCK = threading.Lock()
CALL_PREFIX = "call_" + secrets.token_hex(4)


def _log(entry: dict) -> None:
    with LOG_LOCK:
        with open(LOG_PATH, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _searchable_reminder(messages: list) -> list[str]:
    """Names announced inside the searchable-tools reminder block.

    Python wraps the body in ``<searchable_tools>``; Go emits the same body
    under its standard reminder envelope led by the marker sentence. Accept
    both shapes and keep only plain tool-name lines.
    """
    found: list[str] = []
    marker = "The following tools are available but their schemas are NOT loaded"
    for message in messages:
        if not isinstance(message, dict) or message.get("role") == "tool":
            continue
        content = message.get("content")
        if not isinstance(content, str):
            continue
        blocks = SEARCHABLE_BLOCK.findall(content)
        if marker in content:
            tail = content.split(marker, 1)[1]
            blocks.append(tail.split("\n\n", 1)[0])
        for block in blocks:
            for line in block.splitlines():
                name = line.strip()
                if TOOL_NAME.match(name):
                    found.append(name)
    return sorted(set(found))


def _tool_messages(messages: list) -> list[dict]:
    out = []
    for message in messages:
        if not isinstance(message, dict) or message.get("role") != "tool":
            continue
        content = message.get("content")
        if isinstance(content, str):
            try:
                content = json.loads(content)
            except json.JSONDecodeError:
                pass
        out.append({"tool_call_id": message.get("tool_call_id"), "content": content})
    return out


def _resolve_arguments(arguments, messages: list) -> dict:
    def resolve(value):
        if isinstance(value, dict):
            if set(value) == {"$inventory"}:
                for message in reversed(_tool_messages(messages)):
                    content = message["content"]
                    if isinstance(content, dict) and isinstance(content.get("searchable"), list):
                        names = [n for n in content["searchable"] if isinstance(n, str)]
                        return "select:" + ",".join(names)
                return "select:"
            return {key: resolve(item) for key, item in value.items()}
        if isinstance(value, list):
            return [resolve(item) for item in value]
        return value

    return resolve(arguments or {})


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # type: ignore[override]
        return

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length else b""

    def _send_sse(self, chunks: list[dict]) -> None:
        payload = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n"
        raw = payload.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _json(self, payload: dict, status: int = 200) -> None:
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):  # noqa: N802
        if self.path.endswith("/models"):
            self._json({"object": "list", "data": [{"id": "audit-fake", "object": "model"}]})
            return
        self._json({"error": "not found"}, 404)

    def do_POST(self):  # noqa: N802
        global CALL_INDEX
        raw = self._read_body()
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            body = {"_raw": raw.decode("utf-8", "replace")}
        messages = body.get("messages") or []
        with SCRIPT_LOCK:
            step = SCRIPT[CALL_INDEX] if CALL_INDEX < len(SCRIPT) else {"text": "ack"}
            index = CALL_INDEX
            CALL_INDEX += 1
        tools = body.get("tools") or []
        _log(
            {
                "index": index,
                "path": self.path,
                "model": body.get("model"),
                "stream": bool(body.get("stream")),
                "tool_count": len(tools),
                "tools": tools,
                "searchable_reminder": _searchable_reminder(messages),
                "messages_meta": [
                    {
                        "role": m.get("role"),
                        "tool_calls": [c.get("function", {}).get("name") for c in (m.get("tool_calls") or [])],
                        "content_chars": len(m.get("content") or "") if isinstance(m.get("content"), str) else None,
                    }
                    for m in messages
                    if isinstance(m, dict)
                ],
                "tool_results": _tool_messages(messages),
            }
        )
        model = body.get("model") or "audit-fake"
        tool = step.get("tool")
        arguments = "{}"
        if tool:
            arguments = json.dumps(_resolve_arguments(step.get("arguments"), messages))
            chunks = [
                {
                    "id": "chatcmpl-audit",
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": model,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {
                                "role": "assistant",
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": f"{CALL_PREFIX}_{index}",
                                        "type": "function",
                                        "function": {"name": tool, "arguments": arguments},
                                    }
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                }
            ]
        else:
            text = step.get("text", "ack")
            chunks = [
                {
                    "id": "chatcmpl-audit",
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": model,
                    "choices": [{"index": 0, "delta": {"role": "assistant", "content": text}, "finish_reason": None}],
                },
                {
                    "id": "chatcmpl-audit",
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": model,
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                },
            ]
        if body.get("stream"):
            self._send_sse(chunks)
            return
        message: dict = {"role": "assistant", "content": None if tool else step.get("text", "")}
        if tool:
            message["tool_calls"] = [
                {
                    "id": f"{CALL_PREFIX}_{index}",
                    "type": "function",
                    "function": {"name": tool, "arguments": arguments},
                }
            ]
        self._json(
            {
                "id": "chatcmpl-audit",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": model,
                "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls" if tool else "stop"}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            }
        )


def main() -> None:
    global LOG_PATH
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--script", required=True)
    args = parser.parse_args()
    LOG_PATH = args.log
    open(LOG_PATH, "a", encoding="utf-8").close()
    with open(args.script, encoding="utf-8") as handle:
        SCRIPT.extend(json.load(handle))

    class Server(ThreadingHTTPServer):
        def handle_error(self, request, client_address):
            exc = sys.exc_info()[1]
            if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
                return
            super().handle_error(request, client_address)

    Server(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
