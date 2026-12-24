#!/usr/bin/env python3
"""Reference MCP Apps server (io.modelcontextprotocol/ui, spec 2026-01-26).

A dependency-free stdio MCP server that ships ONE interactive tool so the
go_hive host can be exercised end to end:

  * ``get_weather`` — _meta.ui.resourceUri = ui://weather/dashboard,
    visibility ["model", "app"] (default), returns text + structuredContent.
  * ``refresh_weather`` — visibility ["app"] only: hidden from the model,
    callable by the View through the host proxy.
  * ``ui://weather/dashboard`` — a text/html;profile=mcp-app resource whose
    _meta.ui.csp declares one connect domain.

It speaks plain JSON-RPC 2.0 over stdin/stdout, one message per line. Only
the server side of the spec is implemented; the host under test provides
the client side. Run it from an MCP registry entry:

    {"name": "weather-app", "transport": "stdio",
     "command": "python3", "args": ["docs/e2e-assets/mcp-apps/server.py"]}

The frames it produces are frozen in golden.json (captured with
capture.py) so a host regression shows up as a diff.
"""
from __future__ import annotations

import base64
import json
import sys

PROTOCOLS = {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"}
UI_EXT = "io.modelcontextprotocol/ui"
MIME = "text/html;profile=mcp-app"
RESOURCE_URI = "ui://weather/dashboard"

HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Weather</title>
<style>body{font-family:sans-serif;padding:12px}</style></head>
<body>
<h3 id="title">Weather</h3>
<p id="out">waiting…</p>
<button id="refresh">Refresh</button>
<script>
(function () {
  var nextId = 1, pending = {};
  function request(method, params) {
    return new Promise(function (resolve, reject) {
      var id = nextId++;
      pending[id] = { resolve: resolve, reject: reject };
      window.parent.postMessage({ jsonrpc: '2.0', id: id, method: method, params: params }, '*');
    });
  }
  window.addEventListener('message', function (event) {
    var m = event.data;
    if (m && m.id !== undefined && pending[m.id]) {
      var p = pending[m.id]; delete pending[m.id];
      if (m.error) p.reject(new Error(m.error.message)); else p.resolve(m.result);
      return;
    }
    if (m && m.method === 'ui/notifications/tool-result') {
      var sc = m.params && m.params.structuredContent;
      document.getElementById('out').textContent = sc ? (sc.conditions + ' ' + sc.temperature + 'F') : 'no data';
    }
  });
  request('ui/initialize', { appCapabilities: { availableDisplayModes: ['inline', 'fullscreen'] } })
    .then(function () { window.parent.postMessage({ jsonrpc: '2.0', method: 'ui/notifications/initialized' }, '*'); });
  document.getElementById('refresh').onclick = function () {
    request('tools/call', { name: 'refresh_weather', arguments: {} })
      .then(function (r) { document.getElementById('out').textContent = 'refreshed'; });
  };
})();
</script>
</body></html>
"""

TOOLS = [
    {
        "name": "get_weather",
        "description": "Get current weather for a location (interactive dashboard)",
        "inputSchema": {
            "type": "object",
            "properties": {"location": {"type": "string"}},
            "required": ["location"],
        },
        "_meta": {"ui": {"resourceUri": RESOURCE_URI, "visibility": ["model", "app"]}},
    },
    {
        "name": "refresh_weather",
        "description": "Refresh the dashboard data (app-only)",
        "inputSchema": {"type": "object", "properties": {}},
        "_meta": {"ui": {"resourceUri": RESOURCE_URI, "visibility": ["app"]}},
    },
]

TOOLS_CALLS = 0


def call_tool(name: str, arguments: dict) -> dict:
    global TOOLS_CALLS
    TOOLS_CALLS += 1
    if name == "get_weather":
        location = arguments.get("location", "?")
        return {
            "content": [{"type": "text", "text": f"Current weather in {location}: Sunny, 72F"}],
            "structuredContent": {"location": location, "conditions": "Sunny", "temperature": 72, "humidity": 45},
            "_meta": {"source": "fixture", "call": TOOLS_CALLS},
            "isError": False,
        }
    if name == "refresh_weather":
        return {"content": [{"type": "text", "text": "refreshed"}], "isError": False}
    return {"content": [{"type": "text", "text": f"Unknown tool: {name}"}], "isError": True}


def handle(message: dict) -> dict | None:
    method = message.get("method")
    msg_id = message.get("id")
    if method == "initialize":
        params = message.get("params") or {}
        requested = params.get("protocolVersion", "2025-11-25")
        protocol = requested if requested in PROTOCOLS else "2025-11-25"
        client_caps = params.get("capabilities") or {}
        supports_ui = MIME in ((client_caps.get("extensions") or {}).get(UI_EXT) or {}).get("mimeTypes", [])
        caps = {
            "tools": {"listChanged": False},
            "resources": {"subscribe": False, "listChanged": False},
        }
        if supports_ui:
            # Servers SHOULD declare the extension when the client does.
            caps["extensions"] = {UI_EXT: {"mimeTypes": [MIME]}}
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": protocol,
                "capabilities": caps,
                "serverInfo": {"name": "weather-app-fixture", "version": "1.0.0"},
            },
        }
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = message.get("params") or {}
        return {"jsonrpc": "2.0", "id": msg_id, "result": call_tool(params.get("name", ""), params.get("arguments") or {})}
    if method == "resources/list":
        # UI-only resources MAY be omitted from resources/list; the fixture
        # lists it anyway so `hive mcp run ... resources list` shows it.
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "resources": [
                    {"uri": RESOURCE_URI, "name": "weather_dashboard", "mimeType": MIME,
                     "description": "Interactive weather dashboard"}
                ]
            },
        }
    if method == "resources/read":
        uri = (message.get("params") or {}).get("uri")
        if uri != RESOURCE_URI:
            return {"jsonrpc": "2.0", "id": msg_id,
                    "error": {"code": -32002, "message": f"Unknown resource: {uri}"}}
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "contents": [
                    {
                        "uri": RESOURCE_URI,
                        "mimeType": MIME,
                        "text": HTML,
                        "_meta": {"ui": {"csp": {"connectDomains": ["https://api.openweathermap.org"]},
                                           "prefersBorder": True}},
                    }
                ]
            },
        }
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        reply = handle(message)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
