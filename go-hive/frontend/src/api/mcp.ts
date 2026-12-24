import { api } from "./client";

export type McpTransport = "stdio" | "http" | "sse" | "unix";

/** How agents reach a server. "tools": its tools load into their tool list.
 * "cli": they run it from the terminal with `hive mcp run`, so its tool
 * schemas cost no context until a command is used. */
export type McpMode = "tools" | "cli";

export interface McpServer {
  name: string;
  /** "local": added via UI/CLI (user-editable). "registry": installed from
   * the remote MCP registry. "built-in": baked into the queen package —
   * visible but not removable from the UI. */
  source: "local" | "registry" | "built-in";
  transport: McpTransport | string;
  /** Absent on built-in harness groups. */
  mode?: McpMode;
  description: string;
  enabled: boolean;
  last_health_status: "healthy" | "unhealthy" | null;
  last_error: string | null;
  last_health_check_at: string | null;
  tool_count: number | null;
  /** Servers flagged removable:false cannot be deleted from the UI. */
  removable?: boolean;
}

export interface AddMcpServerBody {
  name: string;
  transport: McpTransport;
  /** stdio */
  command?: string;
  args?: string[];
  env?: Record<string, string>;
  cwd?: string;
  /** http / sse */
  url?: string;
  headers?: Record<string, string>;
  /** unix */
  socket_path?: string;
  description?: string;
  mode?: McpMode;
}

export interface McpHealthResult {
  name: string;
  status: "healthy" | "unhealthy" | "unknown";
  tools: number;
  error: string | null;
}

/** Backend MCPError shape when an operation fails. */
export interface McpErrorBody {
  error: string;
  code?: string;
  what?: string;
  why?: string;
  fix?: string;
}

export const mcpApi = {
  listServers: () => api.get<{ servers: McpServer[] }>("/mcp/servers"),
  addServer: (body: AddMcpServerBody) =>
    api.post<{ server: McpServer; hint: string }>("/mcp/servers", body),
  removeServer: (name: string) =>
    api.delete<{ removed: string }>(`/mcp/servers/${encodeURIComponent(name)}`),
  setEnabled: (name: string, enabled: boolean) =>
    api.post<{ name: string; enabled: boolean }>(
      `/mcp/servers/${encodeURIComponent(name)}/${enabled ? "enable" : "disable"}`,
    ),
  setMode: (name: string, mode: McpMode) =>
    api.post<{ name: string; mode: McpMode; hint: string }>(
      `/mcp/servers/${encodeURIComponent(name)}/mode`,
      { mode },
    ),
  checkHealth: (name: string) =>
    api.post<McpHealthResult>(`/mcp/servers/${encodeURIComponent(name)}/health`),
};

/* ------------------------------------------------------------------ */
/* MCP Apps (io.modelcontextprotocol/ui, spec 2026-01-26)             */
/* ------------------------------------------------------------------ */

/** Host configuration for rendering MCP Apps Views. `sandbox_origin`
 * is a different origin from the dashboard; the sandbox proxy document
 * lives there and hosts the View in a nested allow-scripts iframe. */
export interface McpAppsConfig {
  enabled: boolean;
  sandbox_origin: string;
  mime_types: string[];
  protocol_version: string;
  max_html_bytes: number;
}

/** One validated ui:// resource, ready for the sandbox proxy. The HTML
 * already leads with the host-injected CSP meta; `csp` is echoed for
 * the audit trail. */
export interface McpUiResource {
  uri: string;
  mimeType: string;
  html: string;
  csp: string;
  fetchedAt: number;
  prefersBorder?: boolean;
  permissions?: Record<string, unknown>;
}

/** The `ui` descriptor a tool_call_completed event carries for an MCP Apps
 * tool. Self-contained so transcript replay can re-render the View. */
export interface McpAppDescriptor {
  resource_uri: string;
  server: string;
  tool: string;
  visibility: string[];
  arguments: Record<string, unknown>;
  /** The raw CallToolResult, forwarded to the View verbatim. */
  result: {
    content?: unknown[];
    structuredContent?: unknown;
    _meta?: Record<string, unknown>;
    isError?: boolean;
  };
  mime_types: string[];
}

export const mcpAppsApi = {
  config: () => api.get<McpAppsConfig>("/mcp/apps-config"),
  fetchUiResource: (server: string, uri: string) =>
    api.get<McpUiResource>(
      `/mcp/servers/${encodeURIComponent(server)}/ui-resource?uri=${encodeURIComponent(uri)}`,
    ),
  /** Proxy a View's tools/call. The server is in the path; the body only
   * names a tool, so a View cannot reach another server's tools. */
  callAppTool: (server: string, tool: string, args: Record<string, unknown>) =>
    api.post<Record<string, unknown>>(`/mcp/servers/${encodeURIComponent(server)}/ui-call`, {
      tool,
      arguments: args,
    }),
  /** Proxy a View's resources/read on the same server. */
  readAppResource: (server: string, uri: string) =>
    api.post<{ raw: unknown }>(`/mcp/servers/${encodeURIComponent(server)}/ui-read`, { uri }),
};
