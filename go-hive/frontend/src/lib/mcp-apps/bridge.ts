/**
 * MCP Apps host bridge — the pure half (io.modelcontextprotocol/ui, spec
 * 2026-01-26). Everything here is a function of its inputs so the protocol
 * rules the host must enforce can be unit-tested without a browser:
 *
 *   - JSON-RPC 2.0 parsing and request/notification/response classification
 *   - the McpUiInitializeResult the host answers ui/initialize with
 *   - parameter validation for every View request the host accepts
 *   - the open-link policy (http(s) only, user consent is the caller's job)
 *   - the message rate limit (INV-MCPAPP-13)
 *
 * The stateful half (phase machine, iframe, postMessage) lives in
 * McpAppView.tsx; the invariant IDs in the comments refer to
 * docs/2026-12-18-mcp-apps-host-design.md.
 */

export type JSONRPCID = string | number;

export interface JSONRPCRequest {
  jsonrpc: "2.0";
  id: JSONRPCID;
  method: string;
  params?: unknown;
}

export interface JSONRPCNotification {
  jsonrpc: "2.0";
  method: string;
  params?: unknown;
}

export interface JSONRPCResponse {
  jsonrpc: "2.0";
  id: JSONRPCID;
  result: unknown;
}

export interface JSONRPCError {
  jsonrpc: "2.0";
  id: JSONRPCID;
  error: { code: number; message: string; data?: unknown };
}

export type JSONRPCMessage =
  | JSONRPCRequest
  | JSONRPCNotification
  | JSONRPCResponse
  | JSONRPCError;

export function isJSONRPCRequest(m: JSONRPCMessage): m is JSONRPCRequest {
  return "method" in m && "id" in m;
}
export function isJSONRPCNotification(m: JSONRPCMessage): m is JSONRPCNotification {
  return "method" in m && !("id" in m);
}
export function isJSONRPCResponse(m: JSONRPCMessage): m is JSONRPCResponse | JSONRPCError {
  return !("method" in m) && "id" in m;
}

/** Standard JSON-RPC error codes the host uses. */
export const RPC_ERROR = {
  INVALID_REQUEST: -32600,
  INVALID_PARAMS: -32602,
  METHOD_NOT_FOUND: -32601,
  /** Implementation-defined failures the spec reserves for denials. */
  APPS_DENIED: -32000,
} as const;

/**
 * Parse one postMessage payload into a JSON-RPC message, or null. Rejects
 * arrays, primitives, wrong version, empty methods, and responses carrying
 * both result and error. Every message from a View passes through here
 * before anything else looks at it ("Validate all incoming messages from UI
 * iframes", spec Security Implications §2).
 */
export function parseJSONRPC(data: unknown): JSONRPCMessage | null {
  if (!data || typeof data !== "object" || Array.isArray(data)) return null;
  const m = data as Record<string, unknown>;
  if (m.jsonrpc !== "2.0") return null;
  const hasId = "id" in m && m.id !== undefined;
  const idOk = hasId && (typeof m.id === "string" || typeof m.id === "number");
  const hasMethod = "method" in m;
  if (hasMethod) {
    if (typeof m.method !== "string" || m.method.length === 0) return null;
    if (!hasId) return m as unknown as JSONRPCNotification;
    if (!idOk) return null;
    return m as unknown as JSONRPCRequest;
  }
  if (!idOk) return null;
  const hasResult = "result" in m;
  const hasError = "error" in m && m.error !== undefined;
  if (hasResult === hasError) return null;
  if (hasError) {
    const err = m.error as Record<string, unknown>;
    if (!err || typeof err !== "object" || typeof err.code !== "number" || typeof err.message !== "string") {
      return null;
    }
    return m as unknown as JSONRPCError;
  }
  return m as unknown as JSONRPCResponse;
}

export type McpUiDisplayMode = "inline" | "fullscreen" | "pip";

/** What the View declared in ui/initialize.appCapabilities. */
export interface AppCapabilities {
  experimental?: Record<string, unknown>;
  tools?: { listChanged?: boolean };
  availableDisplayModes?: McpUiDisplayMode[];
}

export interface HostContext {
  toolInfo?: { tool: { name: string; description?: string; inputSchema?: unknown } };
  theme?: "light" | "dark";
  styles?: { variables?: Record<string, string>; css?: { fonts?: string } };
  displayMode?: McpUiDisplayMode;
  availableDisplayModes?: McpUiDisplayMode[];
  containerDimensions?: { width?: number; maxWidth?: number; height?: number; maxHeight?: number };
  locale?: string;
  timeZone?: string;
  userAgent?: string;
  platform?: "web" | "desktop" | "mobile";
  deviceCapabilities?: { touch?: boolean; hover?: boolean };
}

export interface HostCapabilities {
  experimental?: Record<string, unknown>;
  openLinks?: Record<string, never>;
  serverTools?: { listChanged?: boolean };
  serverResources?: { listChanged?: boolean };
  logging?: Record<string, never>;
}

export interface McpUiInitializeResult {
  protocolVersion: string;
  hostCapabilities: HostCapabilities;
  hostInfo: { name: string; version: string };
  hostContext: HostContext;
}

export const MCP_APPS_PROTOCOL_VERSION = "2026-01-26";

/** The capabilities go_hive offers every View. serverTools/serverResources
 * are proxied by the host (same server only); openLinks goes through a
 * user confirmation. */
export const HIVE_HOST_CAPABILITIES: HostCapabilities = {
  openLinks: {},
  serverTools: { listChanged: false },
  serverResources: { listChanged: false },
  logging: {},
};

/** Display modes this host can switch to. `pip` is not offered. */
export const HIVE_AVAILABLE_DISPLAY_MODES: McpUiDisplayMode[] = ["inline", "fullscreen"];

/** Build the McpUiInitializeResult for one View. */
export function buildInitializeResult(hostContext: HostContext): McpUiInitializeResult {
  return {
    protocolVersion: MCP_APPS_PROTOCOL_VERSION,
    hostCapabilities: HIVE_HOST_CAPABILITIES,
    hostInfo: { name: "go_hive", version: "0.1.0" },
    hostContext: { ...hostContext, availableDisplayModes: HIVE_AVAILABLE_DISPLAY_MODES, displayMode: hostContext.displayMode ?? "inline" },
  };
}

/** Validate ui/initialize params: appCapabilities must be an object when
 * present; availableDisplayModes entries must be known modes. */
export function parseAppCapabilities(params: unknown): AppCapabilities {
  const p = params as { appCapabilities?: unknown } | null | undefined;
  const raw = p?.appCapabilities;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {};
  const caps = raw as Record<string, unknown>;
  const out: AppCapabilities = {};
  if (Array.isArray(caps.availableDisplayModes)) {
    out.availableDisplayModes = caps.availableDisplayModes.filter(
      (m): m is McpUiDisplayMode => m === "inline" || m === "fullscreen" || m === "pip",
    );
  }
  if (caps.tools && typeof caps.tools === "object") {
    const listChanged = (caps.tools as { listChanged?: unknown }).listChanged;
    out.tools = { listChanged: listChanged === true };
  }
  return out;
}

export type ViewMessageKind =
  | "ui/initialize"
  | "ui/notifications/initialized"
  | "tools/call"
  | "resources/read"
  | "ui/message"
  | "ui/open-link"
  | "ui/update-model-context"
  | "ui/request-display-mode"
  | "ui/notifications/size-changed"
  | "ping"
  | "notifications/message"
  | "unknown";

/** Map a View message to the one handler allowed to process it. Anything
 * not listed is "unknown" and is answered with METHOD_NOT_FOUND (requests)
 * or dropped (notifications). */
export function classifyViewMessage(m: JSONRPCMessage): ViewMessageKind {
  if (!("method" in m)) return "unknown";
  switch (m.method) {
    case "ui/initialize":
    case "ui/notifications/initialized":
    case "tools/call":
    case "resources/read":
    case "ui/message":
    case "ui/open-link":
    case "ui/update-model-context":
    case "ui/request-display-mode":
    case "ui/notifications/size-changed":
    case "ping":
    case "notifications/message":
      return m.method;
    default:
      return "unknown";
  }
}

/** tools/call params: a non-empty name and an optional arguments object. */
export function parseToolCallParams(params: unknown): { name: string; arguments: Record<string, unknown> } | null {
  const p = params as { name?: unknown; arguments?: unknown } | null | undefined;
  if (!p || typeof p.name !== "string" || p.name.length === 0) return null;
  if (p.arguments === undefined) return { name: p.name, arguments: {} };
  if (!p.arguments || typeof p.arguments !== "object" || Array.isArray(p.arguments)) return null;
  return { name: p.name, arguments: p.arguments as Record<string, unknown> };
}

/** resources/read params: a non-empty uri string. */
export function parseReadParams(params: unknown): { uri: string } | null {
  const p = params as { uri?: unknown } | null | undefined;
  if (!p || typeof p.uri !== "string" || p.uri.length === 0) return null;
  return { uri: p.uri };
}

/** ui/message params: role plus a single text block. Images and other
 * block types are refused (the host only injects text into the chat). */
export function parseMessageParams(params: unknown): { role: "user" | "assistant"; text: string } | null {
  const p = params as { role?: unknown; content?: unknown } | null | undefined;
  if (!p || (p.role !== "user" && p.role !== "assistant")) return null;
  const content = p.content as { type?: unknown; text?: unknown } | null | undefined;
  if (!content || typeof content !== "object" || content.type !== "text" || typeof content.text !== "string") {
    return null;
  }
  const text = content.text.trim();
  if (!text || text.length > 20000) return null;
  return { role: p.role, text };
}

/** ui/open-link params: an absolute http(s) URL without embedded
 * credentials. javascript:, data:, file:, vbscript: and relative URLs are
 * refused before any confirmation dialog is shown (INV-MCPAPP-14). */
export function parseOpenLinkParams(params: unknown): string | null {
  const p = params as { url?: unknown } | null | undefined;
  if (!p || typeof p.url !== "string") return null;
  let url: URL;
  try {
    url = new URL(p.url);
  } catch {
    return null;
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") return null;
  if (url.username || url.password) return null;
  return url.toString();
}

/** ui/update-model-context params: optional content blocks and an optional
 * structuredContent object. Each request overwrites the previous one. */
export function parseModelContextParams(
  params: unknown,
): { content?: unknown[]; structuredContent?: Record<string, unknown> } | null {
  const p = params as { content?: unknown; structuredContent?: unknown } | null | undefined;
  if (!p || typeof p !== "object") return null;
  const out: { content?: unknown[]; structuredContent?: Record<string, unknown> } = {};
  if (p.content !== undefined) {
    if (!Array.isArray(p.content)) return null;
    out.content = p.content;
  }
  if (p.structuredContent !== undefined) {
    if (!p.structuredContent || typeof p.structuredContent !== "object" || Array.isArray(p.structuredContent)) {
      return null;
    }
    out.structuredContent = p.structuredContent as Record<string, unknown>;
  }
  return out;
}

/** ui/request-display-mode params: a known mode. */
export function parseDisplayModeParams(params: unknown): McpUiDisplayMode | null {
  const p = params as { mode?: unknown } | null | undefined;
  if (!p || (p.mode !== "inline" && p.mode !== "fullscreen" && p.mode !== "pip")) return null;
  return p.mode;
}

/** Decide the display mode the host grants: only a mode the View declared
 * AND the host supports; otherwise the current mode is kept. */
export function resolveDisplayMode(
  requested: McpUiDisplayMode,
  current: McpUiDisplayMode,
  appModes: McpUiDisplayMode[] | undefined,
): McpUiDisplayMode {
  if (HIVE_AVAILABLE_DISPLAY_MODES.includes(requested) && (!appModes || appModes.includes(requested))) {
    return requested;
  }
  return current;
}

/** ui/notifications/size-changed params: finite, positive, bounded. */
export function parseSizeChangedParams(params: unknown, maxHeight = 800): { width?: number; height?: number } {
  const p = params as { width?: unknown; height?: unknown } | null | undefined;
  const out: { width?: number; height?: number } = {};
  const num = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v) && v > 0;
  if (num(p?.width)) out.width = Math.min(Math.ceil(p!.width as number), 4096);
  if (num(p?.height)) out.height = Math.min(Math.ceil(p!.height as number), maxHeight);
  return out;
}

/** Build a JSON-RPC success response. */
export function response(id: JSONRPCID, result: unknown): JSONRPCResponse {
  return { jsonrpc: "2.0", id, result };
}

/** Build a JSON-RPC error response. */
export function errorResponse(id: JSONRPCID, code: number, message: string): JSONRPCError {
  return { jsonrpc: "2.0", id, error: { code, message } };
}

/** Build a JSON-RPC notification. */
export function notification(method: string, params: unknown): JSONRPCNotification {
  return { jsonrpc: "2.0", method, params };
}

/**
 * Token-bucket rate limiter for View -> host messages. A View that floods
 * the host gets its messages dropped (not answered) once the bucket is
 * empty, which keeps the host's request handling bounded without letting a
 * View probe for behaviour under load (INV-MCPAPP-13).
 */
export class RateLimiter {
  private tokens: number;
  private updatedAt: number;
  constructor(
    readonly limit: number,
    readonly windowMs: number,
    now = 0,
  ) {
    this.tokens = limit;
    this.updatedAt = now;
  }
  allow(now: number): boolean {
    const elapsed = Math.max(0, now - this.updatedAt);
    this.tokens = Math.min(this.limit, this.tokens + (elapsed / this.windowMs) * this.limit);
    this.updatedAt = now;
    if (this.tokens < 1) return false;
    this.tokens -= 1;
    return true;
  }
}

/** Default per-View limits (INV-MCPAPP-13). */
export const MCP_APP_LIMITS = {
  messagesPerSecond: 50,
  maxInflight: 8,
  teardownWaitMs: 2000,
  maxHeight: 800,
} as const;

/** The sandbox proxy document URL on the sandbox origin. The host origin
 * rides in the query string so the proxy can target its postMessage. */
export function sandboxDocumentUrl(sandboxOrigin: string, hostOrigin: string): string {
  const base = sandboxOrigin.replace(/\/+$/, "");
  return `${base}/mcp-apps-sandbox.html?origin=${encodeURIComponent(hostOrigin)}`;
}

/** True when a message event comes from the proxy frame this host created:
 * the window must be the iframe's contentWindow and the origin must be the
 * sandbox origin (INV-MCPAPP-06, host side). */
export function isFromOwnProxy(
  event: MessageEvent,
  proxyWindow: Window | null | undefined,
  sandboxOrigin: string,
): boolean {
  if (!proxyWindow || event.source !== proxyWindow) return false;
  return event.origin === new URL(sandboxOrigin).origin;
}
