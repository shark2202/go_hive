/**
 * McpAppView — the host side of one MCP Apps View (io.modelcontextprotocol/
 * ui, spec 2026-01-26).
 *
 * Lifecycle (one tool call = one View):
 *
 *   mount ──▶ proxy iframe (sandbox origin) ──sandbox-proxy-ready──▶ fetch
 *   ui:// resource ──sandbox-resource-ready──▶ View: ui/initialize ──▶
 *   McpUiInitializeResult ──▶ View: initialized ──▶ tool-input ──▶
 *   tool-result ──▶ interactive phase (tools/call, resources/read,
 *   ui/message, ui/open-link, …) ──▶ ui/resource-teardown ──▶ unmount
 *
 * Security rules enforced here (invariant IDs from
 * docs/2026-12-18-mcp-apps-host-design.md):
 *   INV-01  nothing application-level is sent to the View before its
 *           `initialized` notification;
 *   INV-02  ui/initialize is answered once; a duplicate gets -32600 and
 *           cannot reset a Ready View;
 *   INV-03  exactly one response per View request id, never for a
 *           notification;
 *   INV-05  ui/resource-teardown is posted in the layout-effect cleanup,
 *           i.e. before React removes the iframe;
 *   INV-06  only messages from the proxy window this component created, on
 *           the sandbox origin, are read;
 *   INV-07  tools/call and resources/read go to the server named in the
 *           descriptor's path — the message body never names a server;
 *   INV-13  per-View rate limit and in-flight cap.
 */

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { mcpAppsApi, type McpAppDescriptor, type McpAppsConfig, type McpUiResource } from "@/api/mcp";
import {
  MCP_APP_LIMITS,
  RateLimiter,
  buildInitializeResult,
  classifyViewMessage,
  errorResponse,
  isFromOwnProxy,
  isJSONRPCRequest,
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
  type JSONRPCID,
  type McpUiDisplayMode,
} from "@/lib/mcp-apps/bridge";

export interface McpAppViewProps {
  ui: McpAppDescriptor;
  /** Called when the View asks the host to add a user message to the chat. */
  onSendMessage?: (text: string) => void;
  /** Called with the View's latest model-context update (overwrites). */
  onModelContext?: (update: { content?: unknown[]; structuredContent?: Record<string, unknown> }) => void;
  /** Test seam: overrides the host configuration lookup. */
  configOverride?: McpAppsConfig | null;
}

type Phase = "mounting" | "awaiting-initialize" | "awaiting-initialized" | "ready" | "torn-down";

type FrameState = { status: "loading" } | { status: "error"; message: string } | { status: "ready" };

let configPromise: Promise<McpAppsConfig> | null = null;
function loadConfig(): Promise<McpAppsConfig> {
  if (!configPromise) {
    configPromise = mcpAppsApi.config().catch(() => ({
      enabled: false,
      sandbox_origin: "",
      mime_types: [],
      protocol_version: "",
      max_html_bytes: 0,
    }));
  }
  return configPromise;
}

/** Test seam: forget the cached configuration. */
export function resetMcpAppsConfigCache(): void {
  configPromise = null;
}

function currentTheme(): "light" | "dark" {
  if (typeof document !== "undefined" && document.documentElement.classList.contains("dark")) return "dark";
  return "light";
}

export default function McpAppView({ ui, onSendMessage, onModelContext, configOverride }: McpAppViewProps) {
  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const phaseRef = useRef<Phase>("mounting");
  const [phase, setPhase] = useState<Phase>("mounting");
  const [frame, setFrame] = useState<FrameState>({ status: "loading" });
  const [displayMode, setDisplayMode] = useState<McpUiDisplayMode>("inline");
  const [height, setHeight] = useState<number | undefined>(undefined);
  const appModesRef = useRef<McpUiDisplayMode[] | undefined>(undefined);
  const inflightRef = useRef(0);
  const limiterRef = useRef(new RateLimiter(MCP_APP_LIMITS.messagesPerSecond, 1000, Date.now()));
  const configRef = useRef<McpAppsConfig | null>(null);
  const server = ui.server;
  // The bridge effect must not re-subscribe when these change (its cleanup
  // posts teardown), so the handlers read them through refs.
  const uiRef = useRef(ui);
  uiRef.current = ui;
  const displayModeRef = useRef(displayMode);
  displayModeRef.current = displayMode;
  const onSendMessageRef = useRef(onSendMessage);
  onSendMessageRef.current = onSendMessage;
  const onModelContextRef = useRef(onModelContext);
  onModelContextRef.current = onModelContext;

  const setPhaseBoth = useCallback((p: Phase) => {
    phaseRef.current = p;
    setPhase(p);
  }, []);

  const postToProxy = useCallback((message: unknown) => {
    const cfg = configRef.current;
    const target = cfg ? new URL(cfg.sandbox_origin).origin : "*";
    iframeRef.current?.contentWindow?.postMessage(message, target);
  }, []);

  // Mount: resolve configuration, then create the proxy iframe.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const cfg = configOverride ?? (await loadConfig());
      if (cancelled) return;
      if (!cfg.enabled || !cfg.sandbox_origin) {
        setFrame({ status: "error", message: "MCP Apps are disabled on this host" });
        return;
      }
      configRef.current = cfg;
      setPhaseBoth("awaiting-initialize");
      setFrame({ status: "ready" });
    })();
    return () => {
      cancelled = true;
    };
  }, [configOverride, setPhaseBoth]);

  // The message bridge. Installed in a layout effect so its cleanup — which
  // posts ui/resource-teardown — runs before React detaches the iframe
  // (INV-MCPAPP-05).
  useLayoutEffect(() => {
    if (frame.status !== "ready") return;
    const cfg = configRef.current;
    if (!cfg) return;

    const respond = (id: JSONRPCID, result: unknown) => postToProxy(response(id, result));
    const refuse = (id: JSONRPCID, code: number, message: string) => postToProxy(errorResponse(id, code, message));

    const sendToolData = () => {
      // Sent only once the View announced initialized (INV-01), input
      // before result (INV-04).
      postToProxy(notification("ui/notifications/tool-input", { arguments: uiRef.current.arguments ?? {} }));
      postToProxy(notification("ui/notifications/tool-result", uiRef.current.result ?? { content: [] }));
    };

    const handleToolCall = async (id: JSONRPCID, params: unknown) => {
      const parsed = parseToolCallParams(params);
      if (!parsed) return refuse(id, RPC_ERROR.INVALID_PARAMS, "tools/call requires a name and an object of arguments");
      if (inflightRef.current >= MCP_APP_LIMITS.maxInflight) {
        return refuse(id, RPC_ERROR.APPS_DENIED, "Too many in-flight requests");
      }
      inflightRef.current++;
      try {
        // The server is taken from the descriptor, never from the message
        // (INV-MCPAPP-07).
        const result = await mcpAppsApi.callAppTool(server, parsed.name, parsed.arguments);
        respond(id, result);
      } catch (err) {
        refuse(id, RPC_ERROR.APPS_DENIED, err instanceof Error ? err.message : String(err));
      } finally {
        inflightRef.current--;
      }
    };

    const handleRead = async (id: JSONRPCID, params: unknown) => {
      const parsed = parseReadParams(params);
      if (!parsed) return refuse(id, RPC_ERROR.INVALID_PARAMS, "resources/read requires a uri");
      if (inflightRef.current >= MCP_APP_LIMITS.maxInflight) {
        return refuse(id, RPC_ERROR.APPS_DENIED, "Too many in-flight requests");
      }
      inflightRef.current++;
      try {
        const result = await mcpAppsApi.readAppResource(server, parsed.uri);
        respond(id, result.raw);
      } catch (err) {
        refuse(id, RPC_ERROR.APPS_DENIED, err instanceof Error ? err.message : String(err));
      } finally {
        inflightRef.current--;
      }
    };

    const onMessage = (event: MessageEvent) => {
      if (!isFromOwnProxy(event, iframeRef.current?.contentWindow, cfg.sandbox_origin)) return;
      if (!limiterRef.current.allow(Date.now())) return; // INV-13: drop, never answer
      const message = parseJSONRPC(event.data);
      if (!message) return;
      const kind = classifyViewMessage(message);
      const phaseNow = phaseRef.current;

      if (isJSONRPCRequest(message)) {
        const id = message.id;
        switch (kind) {
          case "ui/initialize": {
            if (phaseNow !== "awaiting-initialize" ) {
              // INV-02: a duplicate or premature initialize is refused and
              // leaves the phase untouched.
              return refuse(id, RPC_ERROR.INVALID_REQUEST, "ui/initialize already answered");
            }
            const caps = parseAppCapabilities(message.params);
            appModesRef.current = caps.availableDisplayModes;
            setPhaseBoth("awaiting-initialized");
            return respond(id, buildInitializeResult({
              toolInfo: { tool: { name: uiRef.current.tool } },
              theme: currentTheme(),
              displayMode: displayModeRef.current,
              containerDimensions: { maxWidth: 760, maxHeight: MCP_APP_LIMITS.maxHeight },
              locale: typeof navigator !== "undefined" ? navigator.language : undefined,
              timeZone: typeof Intl !== "undefined" ? Intl.DateTimeFormat().resolvedOptions().timeZone : undefined,
              userAgent: "go_hive",
              platform: "web",
            }));
          }
          case "tools/call":
            if (phaseNow !== "ready") return refuse(id, RPC_ERROR.APPS_DENIED, "View is not initialized");
            void handleToolCall(id, message.params);
            return;
          case "resources/read":
            if (phaseNow !== "ready") return refuse(id, RPC_ERROR.APPS_DENIED, "View is not initialized");
            void handleRead(id, message.params);
            return;
          case "ui/open-link": {
            const url = parseOpenLinkParams(message.params);
            if (!url) return refuse(id, RPC_ERROR.APPS_DENIED, "Invalid URL");
            // INV-14: explicit user consent; the host never opens silently.
            const ok = typeof window !== "undefined" && typeof window.confirm === "function"
              ? window.confirm(`Open ${url}?`)
              : false;
            if (!ok) return refuse(id, RPC_ERROR.APPS_DENIED, "Link opening denied by user");
            window.open(url, "_blank", "noopener,noreferrer");
            return respond(id, {});
          }
          case "ui/message": {
            const parsed = parseMessageParams(message.params);
            if (!parsed) return refuse(id, RPC_ERROR.INVALID_PARAMS, "Invalid message format");
            if (!onSendMessageRef.current) return refuse(id, RPC_ERROR.APPS_DENIED, "Message sending denied");
            onSendMessageRef.current?.(parsed.text);
            return respond(id, {});
          }
          case "ui/update-model-context": {
            const parsed = parseModelContextParams(message.params);
            if (!parsed) return refuse(id, RPC_ERROR.INVALID_PARAMS, "Invalid content format");
            onModelContextRef.current?.(parsed);
            return respond(id, {});
          }
          case "ui/request-display-mode": {
            const requested = parseDisplayModeParams(message.params);
            if (!requested) return refuse(id, RPC_ERROR.INVALID_PARAMS, "Invalid display mode");
            const granted = resolveDisplayMode(requested, displayModeRef.current, appModesRef.current);
            setDisplayMode(granted);
            return respond(id, { mode: granted });
          }
          case "ping":
            return respond(id, {});
          default:
            return refuse(id, RPC_ERROR.METHOD_NOT_FOUND, `Method not found: ${(message as { method: string }).method}`);
        }
      }

      // Responses from the View (it has nothing to answer) are ignored;
      // notifications are never answered (INV-03).
      if (!("method" in message)) return;
      switch (kind) {
        case "ui/notifications/initialized":
          if (phaseNow === "awaiting-initialized") {
            setPhaseBoth("ready");
            sendToolData();
          }
          return;
        case "ui/notifications/size-changed": {
          const size = parseSizeChangedParams(message.params, MCP_APP_LIMITS.maxHeight);
          if (size.height !== undefined) setHeight(size.height);
          return;
        }
        default:
          return; // notifications/message and unknown notifications are dropped
      }
    };

    window.addEventListener("message", onMessage);
    return () => {
      window.removeEventListener("message", onMessage);
      // INV-05: teardown precedes removal. The spec's "wait for a response"
      // is bounded (LIV-02) and cannot delay an unmount driven by the
      // transcript, so the request is posted and the frame is released.
      if (phaseRef.current === "ready" || phaseRef.current === "awaiting-initialized") {
        postToProxy({
          jsonrpc: "2.0",
          id: `teardown-${Date.now()}`,
          method: "ui/resource-teardown",
          params: { reason: "host unmount" },
        });
      }
      setPhaseBoth("torn-down");
    };
  }, [frame.status, server, postToProxy, setPhaseBoth]);

  // Fetch the ui:// resource once the proxy announced itself, then hand it
  // to the proxy as sandbox-resource-ready (the one host -> proxy message).
  useEffect(() => {
    if (frame.status !== "ready" || !configRef.current) return;
    let cancelled = false;
    const onProxyReady = (event: MessageEvent) => {
      if (!isFromOwnProxy(event, iframeRef.current?.contentWindow, configRef.current!.sandbox_origin)) return;
      const message = parseJSONRPC(event.data);
      if (!message || "id" in message) return;
      if (!("method" in message) || message.method !== "ui/notifications/sandbox-proxy-ready") return;
      window.removeEventListener("message", onProxyReady);
      void (async () => {
        try {
          const resource: McpUiResource = await mcpAppsApi.fetchUiResource(server, uiRef.current.resource_uri);
          if (cancelled) return;
          postToProxy({
            jsonrpc: "2.0",
            method: "ui/notifications/sandbox-resource-ready",
            params: {
              html: resource.html,
              csp: resource.csp,
              permissions: resource.permissions,
            },
          });
        } catch (err) {
          if (!cancelled) {
            setFrame({ status: "error", message: err instanceof Error ? err.message : String(err) });
          }
        }
      })();
    };
    window.addEventListener("message", onProxyReady);
    return () => {
      cancelled = true;
      window.removeEventListener("message", onProxyReady);
    };
  }, [frame.status, server, postToProxy]);

  const sandboxSrc = useMemo(
    () => (configRef.current ? sandboxDocumentUrl(configRef.current.sandbox_origin, window.location.origin) : undefined),
    [frame.status],
  );

  if (frame.status === "loading") {
    return (
      <div className="pl-10 mt-1.5" data-testid="mcp-app-loading">
        <div className="text-[11px] text-muted-foreground">loading app…</div>
      </div>
    );
  }
  if (frame.status === "error") {
    return (
      <div className="pl-10 mt-1.5" data-testid="mcp-app-error">
        <div className="rounded-md border border-border/60 bg-card px-3 py-2 text-[11px] text-muted-foreground">
          App UI unavailable: {frame.message}
        </div>
      </div>
    );
  }
  if (!sandboxSrc) return null;

  const fullscreen = displayMode === "fullscreen";
  return (
    <div
      className={fullscreen ? "fixed inset-0 z-50 bg-background/95 p-4" : "pl-10 mt-1.5"}
      data-testid="mcp-app-view"
      data-phase={phase}
    >
      <iframe
        ref={iframeRef}
        title={`MCP App: ${ui.tool}`}
        src={sandboxSrc}
        // The proxy is a trusted host document on its own origin; it needs
        // allow-same-origin to be that origin. The View it hosts is created
        // by the proxy with sandbox="allow-scripts" only (INV-11).
        sandbox="allow-scripts allow-same-origin"
        style={{
          width: "100%",
          maxWidth: "760px",
          height: height ? `${height}px` : "240px",
          border: "1px solid hsl(var(--border))",
          borderRadius: "8px",
          background: "hsl(var(--card))",
          display: "block",
        }}
      />
    </div>
  );
}
