import { describe, expect, it } from "vitest";
import {
  RateLimiter,
  buildInitializeResult,
  classifyViewMessage,
  errorResponse,
  isFromOwnProxy,
  isJSONRPCNotification,
  isJSONRPCRequest,
  isJSONRPCResponse,
  notification,
  parseAppCapabilities,
  parseDisplayModeParams,
  parseJSONRPC,
  parseMessageParams,
  parseModelContextParams,
  parseOpenLinkParams,
  parseReadParams,
  parseSizeChangedParams,
  parseToolCallParams,
  resolveDisplayMode,
  response,
  sandboxDocumentUrl,
  RPC_ERROR,
} from "./bridge";

describe("parseJSONRPC", () => {
  it("accepts requests, notifications, responses and errors", () => {
    expect(isJSONRPCRequest(parseJSONRPC({ jsonrpc: "2.0", id: 1, method: "ui/initialize", params: {} })!)).toBe(true);
    expect(isJSONRPCRequest(parseJSONRPC({ jsonrpc: "2.0", id: "a", method: "ping" })!)).toBe(true);
    expect(isJSONRPCNotification(parseJSONRPC({ jsonrpc: "2.0", method: "ui/notifications/initialized" })!)).toBe(true);
    expect(isJSONRPCResponse(parseJSONRPC({ jsonrpc: "2.0", id: 1, result: {} })!)).toBe(true);
    const err = parseJSONRPC({ jsonrpc: "2.0", id: 1, error: { code: -32000, message: "no" } })!;
    expect(isJSONRPCResponse(err)).toBe(true);
    expect("error" in err && err.error.code).toBe(-32000);
  });

  it("rejects everything that is not strict JSON-RPC 2.0", () => {
    const bad: unknown[] = [
      null, undefined, "string", 42, [], [1], {}, { jsonrpc: "1.0", id: 1, method: "x" },
      { jsonrpc: "2.0", id: 1 }, { jsonrpc: "2.0", id: 1, method: "" }, { jsonrpc: "2.0", id: 1, method: 5 },
      { jsonrpc: "2.0", method: "x", id: null }, { jsonrpc: "2.0", id: {}, method: "x" },
      { jsonrpc: "2.0", id: 1, result: {}, error: { code: 1, message: "m" } },
      { jsonrpc: "2.0", id: 1, error: "oops" }, { jsonrpc: "2.0", id: 1, error: { code: "1", message: "m" } },
    ];
    for (const b of bad) expect(parseJSONRPC(b)).toBeNull();
  });
});

describe("classifyViewMessage", () => {
  it("maps only the methods the host handles", () => {
    expect(classifyViewMessage(parseJSONRPC({ jsonrpc: "2.0", id: 1, method: "tools/call" })!)).toBe("tools/call");
    expect(classifyViewMessage(parseJSONRPC({ jsonrpc: "2.0", method: "ui/notifications/initialized" })!)).toBe(
      "ui/notifications/initialized",
    );
    expect(classifyViewMessage(parseJSONRPC({ jsonrpc: "2.0", id: 1, method: "ui/notifications/sandbox-proxy-ready" })!)).toBe(
      "unknown",
    );
    expect(classifyViewMessage(parseJSONRPC({ jsonrpc: "2.0", id: 1, method: "sampling/createMessage" })!)).toBe("unknown");
  });
});

describe("buildInitializeResult", () => {
  it("answers with the spec version, host capabilities and the display modes offered", () => {
    const r = buildInitializeResult({ theme: "dark" });
    expect(r.protocolVersion).toBe("2026-01-26");
    expect(r.hostCapabilities.serverTools).toEqual({ listChanged: false });
    expect(r.hostCapabilities.openLinks).toEqual({});
    expect(r.hostContext.displayMode).toBe("inline");
    expect(r.hostContext.availableDisplayModes).toEqual(["inline", "fullscreen"]);
    expect(r.hostContext.theme).toBe("dark");
  });
});

describe("parameter validators", () => {
  it("tools/call needs a name and an object of arguments", () => {
    expect(parseToolCallParams({ name: "t" })).toEqual({ name: "t", arguments: {} });
    expect(parseToolCallParams({ name: "t", arguments: { a: 1 } })).toEqual({ name: "t", arguments: { a: 1 } });
    expect(parseToolCallParams({ name: "" })).toBeNull();
    expect(parseToolCallParams({ arguments: {} })).toBeNull();
    expect(parseToolCallParams({ name: "t", arguments: [] })).toBeNull();
    expect(parseToolCallParams("x")).toBeNull();
  });
  it("resources/read needs a uri", () => {
    expect(parseReadParams({ uri: "ui://x" })).toEqual({ uri: "ui://x" });
    expect(parseReadParams({ uri: "" })).toBeNull();
    expect(parseReadParams({})).toBeNull();
  });
  it("ui/message only injects a single text block", () => {
    expect(parseMessageParams({ role: "user", content: { type: "text", text: " hi " } })).toEqual({ role: "user", text: "hi" });
    expect(parseMessageParams({ role: "user", content: { type: "image", data: "x" } })).toBeNull();
    expect(parseMessageParams({ role: "system", content: { type: "text", text: "x" } })).toBeNull();
    expect(parseMessageParams({ role: "user", content: { type: "text", text: "   " } })).toBeNull();
    expect(parseMessageParams({ role: "user", content: { type: "text", text: "x".repeat(20001) } })).toBeNull();
  });
  it("ui/open-link accepts absolute http(s) without credentials only (INV-MCPAPP-14)", () => {
    expect(parseOpenLinkParams({ url: "https://example.com/a?b=1" })).toBe("https://example.com/a?b=1");
    expect(parseOpenLinkParams({ url: "http://example.com" })).toBe("http://example.com/");
    for (const bad of ["javascript:alert(1)", "data:text/html,x", "file:///etc/passwd", "/relative", "ftp://x", "not a url", "https://u:p@example.com"]) {
      expect(parseOpenLinkParams({ url: bad })).toBeNull();
    }
    expect(parseOpenLinkParams({})).toBeNull();
  });
  it("ui/update-model-context validates shapes", () => {
    expect(parseModelContextParams({ structuredContent: { a: 1 } })).toEqual({ structuredContent: { a: 1 } });
    expect(parseModelContextParams({ content: [] })).toEqual({ content: [] });
    expect(parseModelContextParams({ content: "x" })).toBeNull();
    expect(parseModelContextParams({ structuredContent: [] })).toBeNull();
    expect(parseModelContextParams({})).toEqual({});
  });
  it("ui/request-display-mode and the grant rule", () => {
    expect(parseDisplayModeParams({ mode: "fullscreen" })).toBe("fullscreen");
    expect(parseDisplayModeParams({ mode: "hologram" })).toBeNull();
    expect(resolveDisplayMode("fullscreen", "inline", ["inline", "fullscreen"])).toBe("fullscreen");
    // A mode the View did not declare, or the host does not support, keeps the current one.
    expect(resolveDisplayMode("fullscreen", "inline", ["inline"])).toBe("inline");
    expect(resolveDisplayMode("pip", "inline", ["inline", "pip"])).toBe("inline");
  });
  it("ui/notifications/size-changed bounds the frame", () => {
    expect(parseSizeChangedParams({ width: 100.4, height: 50 })).toEqual({ width: 101, height: 50 });
    expect(parseSizeChangedParams({ width: -1, height: "x" })).toEqual({});
    expect(parseSizeChangedParams({ height: 5000 }, 800).height).toBe(800);
  });
  it("appCapabilities keeps only known display modes", () => {
    expect(parseAppCapabilities({ appCapabilities: { availableDisplayModes: ["inline", "pip", "3d"], tools: { listChanged: true } } })).toEqual({
      availableDisplayModes: ["inline", "pip"],
      tools: { listChanged: true },
    });
    expect(parseAppCapabilities({ appCapabilities: "x" })).toEqual({});
    expect(parseAppCapabilities(undefined)).toEqual({});
  });
});

describe("response builders", () => {
  it("carry the request id and never both result and error", () => {
    expect(response(7, { ok: 1 })).toEqual({ jsonrpc: "2.0", id: 7, result: { ok: 1 } });
    expect(errorResponse("x", RPC_ERROR.INVALID_REQUEST, "dup")).toEqual({
      jsonrpc: "2.0",
      id: "x",
      error: { code: -32600, message: "dup" },
    });
    expect(notification("ui/notifications/tool-input", { arguments: {} })).toEqual({
      jsonrpc: "2.0",
      method: "ui/notifications/tool-input",
      params: { arguments: {} },
    });
  });
});

describe("RateLimiter", () => {
  it("allows the budget then refuses until the window refills (INV-MCPAPP-13)", () => {
    const rl = new RateLimiter(3, 1000, 0);
    expect([rl.allow(0), rl.allow(0), rl.allow(0)]).toEqual([true, true, true]);
    expect(rl.allow(0)).toBe(false);
    expect(rl.allow(250)).toBe(false); // 0.75 tokens refilled
    expect(rl.allow(1000)).toBe(true); // full window -> 3 tokens
    expect(rl.allow(1000)).toBe(true);
    expect(rl.allow(1000)).toBe(true);
    expect(rl.allow(1000)).toBe(false);
  });
});

describe("sandbox binding", () => {
  it("builds the proxy URL with the host origin as the only query parameter", () => {
    expect(sandboxDocumentUrl("http://127.0.0.1:2/", "http://127.0.0.1:1")).toBe(
      "http://127.0.0.1:2/mcp-apps-sandbox.html?origin=http%3A%2F%2F127.0.0.1%3A1",
    );
  });
  it("accepts a message only from the proxy window on the sandbox origin (INV-MCPAPP-06)", () => {
    const proxy = {} as Window;
    const good = { source: proxy, origin: "http://127.0.0.1:2" } as MessageEvent;
    expect(isFromOwnProxy(good, proxy, "http://127.0.0.1:2")).toBe(true);
    expect(isFromOwnProxy({ ...good, origin: "http://127.0.0.1:1" } as MessageEvent, proxy, "http://127.0.0.1:2")).toBe(false);
    expect(isFromOwnProxy({ ...good, source: {} as Window } as MessageEvent, proxy, "http://127.0.0.1:2")).toBe(false);
    expect(isFromOwnProxy(good, null, "http://127.0.0.1:2")).toBe(false);
  });
});
