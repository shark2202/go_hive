import { act, render, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import McpAppView, { resetMcpAppsConfigCache } from "./McpAppView";
import type { McpAppDescriptor, McpAppsConfig } from "@/api/mcp";

const SANDBOX = "http://127.0.0.1:2";
const CONFIG: McpAppsConfig = {
  enabled: true,
  sandbox_origin: SANDBOX,
  mime_types: ["text/html;profile=mcp-app"],
  protocol_version: "2026-01-26",
  max_html_bytes: 2 << 20,
};

const fetchUiResource = vi.fn();
const callAppTool = vi.fn();
const readAppResource = vi.fn();
vi.mock("@/api/mcp", async () => {
  const actual = await vi.importActual<typeof import("@/api/mcp")>("@/api/mcp");
  return {
    ...actual,
    mcpAppsApi: {
      config: vi.fn(),
      fetchUiResource: (...args: unknown[]) => fetchUiResource(...args),
      callAppTool: (...args: unknown[]) => callAppTool(...args),
      readAppResource: (...args: unknown[]) => readAppResource(...args),
    },
  };
});

const descriptor: McpAppDescriptor = {
  resource_uri: "ui://w/dash",
  server: "weather",
  tool: "get_weather",
  visibility: ["model", "app"],
  arguments: { location: "SF" },
  result: { content: [{ type: "text", text: "Sunny" }], structuredContent: { temperature: 72 }, isError: false },
  mime_types: ["text/html;profile=mcp-app"],
};

/** Everything the host posted to the proxy, in order. */
function postedToProxy(container: HTMLElement): unknown[] {
  const iframe = container.querySelector("iframe");
  const w = iframe?.contentWindow as (Window & { __posted?: unknown[] }) | null;
  return w?.__posted ?? [];
}

function proxyReady(container: HTMLElement) {
  const iframe = container.querySelector("iframe")!;
  const event = new MessageEvent("message", {
    data: { jsonrpc: "2.0", method: "ui/notifications/sandbox-proxy-ready", params: {} },
    origin: SANDBOX,
    source: iframe.contentWindow,
  });
  act(() => {
    window.dispatchEvent(event);
  });
}

function fromView(container: HTMLElement, data: unknown, origin = SANDBOX, source?: Window | null) {
  const iframe = container.querySelector("iframe")!;
  const event = new MessageEvent("message", {
    data,
    origin,
    source: source === undefined ? iframe.contentWindow : source,
  });
  act(() => {
    window.dispatchEvent(event);
  });
}

describe("McpAppView", () => {
  beforeEach(() => {
    resetMcpAppsConfigCache();
    fetchUiResource.mockReset().mockResolvedValue({
      uri: "ui://w/dash",
      mimeType: "text/html;profile=mcp-app",
      html: "<head><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none';\"></head><p>hi</p>",
      csp: "default-src 'none';",
      fetchedAt: 1,
    });
    callAppTool.mockReset().mockResolvedValue({ content: [{ type: "text", text: "fresh" }] });
    readAppResource.mockReset().mockResolvedValue({ raw: { contents: [] } });
    // jsdom: capture postMessage calls on every iframe window. The fake is
    // cached per element so `event.source === iframe.contentWindow` holds.
    const windows = new WeakMap<HTMLIFrameElement, Window & { __posted?: unknown[] }>();
    vi.spyOn(HTMLIFrameElement.prototype, "contentWindow", "get").mockImplementation(function (this: HTMLIFrameElement) {
      let fake = windows.get(this);
      if (!fake) {
        const real = this.ownerDocument.defaultView!;
        fake = Object.create(real) as Window & { __posted?: unknown[] };
        fake.__posted = [];
        fake.postMessage = (msg: unknown) => {
          fake!.__posted!.push(msg);
        };
        windows.set(this, fake);
      }
      return fake;
    });
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("hands the fetched resource to the proxy and runs the handshake in order (INV-01, INV-04)", async () => {
    const { container } = render(<McpAppView ui={descriptor} configOverride={CONFIG} />);
    const iframe = await waitFor(() => {
      const f = container.querySelector("iframe");
      if (!f) throw new Error("no iframe yet");
      return f;
    });
    expect(iframe.getAttribute("sandbox")).toBe("allow-scripts allow-same-origin");
    expect(iframe.getAttribute("src")).toBe(`${SANDBOX}/mcp-apps-sandbox.html?origin=${encodeURIComponent(window.location.origin)}`);

    proxyReady(container);
    await waitFor(() => expect(fetchUiResource).toHaveBeenCalledWith("weather", "ui://w/dash"));
    await waitFor(() => {
      const msgs = postedToProxy(container);
      expect(msgs.some((m) => (m as { method?: string }).method === "ui/notifications/sandbox-resource-ready")).toBe(true);
    });
    // Before initialized nothing application-level is sent to the View.
    expect(postedToProxy(container).filter((m) => (m as { method?: string }).method?.startsWith("ui/notifications/tool-"))).toHaveLength(0);

    fromView(container, { jsonrpc: "2.0", id: 1, method: "ui/initialize", params: { appCapabilities: { availableDisplayModes: ["inline", "fullscreen"] } } });
    const init = postedToProxy(container).find((m) => (m as { id?: unknown }).id === 1) as { result: { protocolVersion: string; hostContext: { displayMode: string } } };
    expect(init.result.protocolVersion).toBe("2026-01-26");
    expect(init.result.hostContext.displayMode).toBe("inline");
    // Still nothing before the initialized notification.
    expect(postedToProxy(container).filter((m) => (m as { method?: string }).method?.startsWith("ui/notifications/tool-"))).toHaveLength(0);

    fromView(container, { jsonrpc: "2.0", method: "ui/notifications/initialized" });
    const toolMsgs = postedToProxy(container).filter((m) => (m as { method?: string }).method?.startsWith("ui/notifications/tool-")) as { method: string; params: unknown }[];
    expect(toolMsgs.map((m) => m.method)).toEqual(["ui/notifications/tool-input", "ui/notifications/tool-result"]);
    expect(toolMsgs[0].params).toEqual({ arguments: { location: "SF" } });
    // INV-15: the raw result is forwarded verbatim.
    expect(toolMsgs[1].params).toEqual(descriptor.result);
    expect(container.querySelector("[data-testid=mcp-app-view]")?.getAttribute("data-phase")).toBe("ready");
  });

  it("answers ui/initialize once and refuses a duplicate without resetting the phase (INV-02)", async () => {
    const { container } = render(<McpAppView ui={descriptor} configOverride={CONFIG} />);
    await waitFor(() => expect(container.querySelector("iframe")).not.toBeNull());
    proxyReady(container);
    fromView(container, { jsonrpc: "2.0", id: 1, method: "ui/initialize", params: {} });
    fromView(container, { jsonrpc: "2.0", method: "ui/notifications/initialized" });
    fromView(container, { jsonrpc: "2.0", id: 2, method: "ui/initialize", params: {} });
    const dup = postedToProxy(container).find((m) => (m as { id?: unknown }).id === 2) as { error: { code: number } };
    expect(dup.error.code).toBe(-32600);
    expect(container.querySelector("[data-testid=mcp-app-view]")?.getAttribute("data-phase")).toBe("ready");
    // tool-input was sent exactly once.
    expect(postedToProxy(container).filter((m) => (m as { method?: string }).method === "ui/notifications/tool-input")).toHaveLength(1);
  });

  it("proxies tools/call to the descriptor's server and answers once (INV-03, INV-07)", async () => {
    const { container } = render(<McpAppView ui={descriptor} configOverride={CONFIG} />);
    await waitFor(() => expect(container.querySelector("iframe")).not.toBeNull());
    proxyReady(container);
    fromView(container, { jsonrpc: "2.0", id: 1, method: "ui/initialize", params: {} });
    fromView(container, { jsonrpc: "2.0", method: "ui/notifications/initialized" });
    fromView(container, { jsonrpc: "2.0", id: 5, method: "tools/call", params: { name: "refresh", arguments: { a: 1 }, server: "evil" } });
    await waitFor(() => expect(callAppTool).toHaveBeenCalledWith("weather", "refresh", { a: 1 }));
    await waitFor(() => {
      const replies = postedToProxy(container).filter((m) => (m as { id?: unknown }).id === 5);
      expect(replies).toHaveLength(1);
      expect((replies[0] as { result: unknown }).result).toEqual({ content: [{ type: "text", text: "fresh" }] });
    });
    // Refuses before ready and for malformed params.
    fromView(container, { jsonrpc: "2.0", id: 6, method: "tools/call", params: { name: "" } });
    const bad = postedToProxy(container).find((m) => (m as { id?: unknown }).id === 6) as { error: { code: number } };
    expect(bad.error.code).toBe(-32602);
  });

  it("ignores messages from any other window or origin (INV-06)", async () => {
    const { container } = render(<McpAppView ui={descriptor} configOverride={CONFIG} />);
    await waitFor(() => expect(container.querySelector("iframe")).not.toBeNull());
    proxyReady(container);
    // Wrong origin.
    fromView(container, { jsonrpc: "2.0", id: 1, method: "ui/initialize", params: {} }, "http://127.0.0.1:1");
    // Wrong source window.
    fromView(container, { jsonrpc: "2.0", id: 2, method: "ui/initialize", params: {} }, SANDBOX, {} as Window);
    const ids = postedToProxy(container).map((m) => (m as { id?: unknown }).id);
    expect(ids).not.toContain(1);
    expect(ids).not.toContain(2);
  });

  it("posts ui/resource-teardown before the iframe is removed (INV-05)", async () => {
    const { container, unmount } = render(<McpAppView ui={descriptor} configOverride={CONFIG} />);
    await waitFor(() => expect(container.querySelector("iframe")).not.toBeNull());
    proxyReady(container);
    fromView(container, { jsonrpc: "2.0", id: 1, method: "ui/initialize", params: {} });
    fromView(container, { jsonrpc: "2.0", method: "ui/notifications/initialized" });
    const posted = postedToProxy(container);
    unmount();
    expect(posted.some((m) => (m as { method?: string }).method === "ui/resource-teardown")).toBe(true);
  });

  it("renders a fallback instead of a frame when apps are disabled or the resource fails", async () => {
    const { container, unmount } = render(
      <McpAppView ui={descriptor} configOverride={{ ...CONFIG, enabled: false }} />,
    );
    await waitFor(() => expect(container.querySelector("[data-testid=mcp-app-error]")).not.toBeNull());
    expect(container.querySelector("iframe")).toBeNull();
    unmount();

    fetchUiResource.mockRejectedValue(new Error("415 unsupported_mime_type"));
    const second = render(<McpAppView ui={descriptor} configOverride={CONFIG} />);
    await waitFor(() => expect(second.container.querySelector("iframe")).not.toBeNull());
    proxyReady(second.container);
    await waitFor(() => expect(second.container.querySelector("[data-testid=mcp-app-error]")).toHaveTextContent("unsupported_mime_type"));
  });
});
