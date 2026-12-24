package routesmcp

// MCP Apps host routes (io.modelcontextprotocol/ui, spec 2026-01-26).
//
// Three routes serve the frontend's View bridge. They are Go-only additions
// and are registered as such in contracts/api-routes.json:
//
//	GET  /api/mcp/apps-config                         -> {enabled, sandboxOrigin, ...}
//	GET  /api/mcp/servers/{name}/ui-resource?uri=ui://…  -> {html, csp, mimeType, ...}
//	POST /api/mcp/servers/{name}/ui-call {tool,arguments} -> CallToolResult
//
// The server is always a path parameter chosen by the host frontend from
// the tool descriptor; the View's message body only names a tool. That is

import (
	"encoding/json"
	"errors"
	"net/http"
	"strings"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/hiveconf"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
	"github.com/shark2202/go_hive/go-hive/internal/tools"
)

type MCPAppsConfig struct {
	Enabled         bool
	SandboxOrigin   string
	MaxHTMLBytes    int
	CacheTTLSeconds int
}

func DefaultMCPAppsConfig() MCPAppsConfig {
	return MCPAppsConfig{Enabled: false, MaxHTMLBytes: 2 << 20, CacheTTLSeconds: 600}
}

func LoadMCPAppsConfig(home hivehome.Home, hostOrigin string) MCPAppsConfig {
	cfg := DefaultMCPAppsConfig()
	section := hiveconf.Section(home, "mcp")
	if apps, ok := section["apps"].(map[string]any); ok {
		if v, ok := apps["enabled"].(bool); ok {
			cfg.Enabled = v
		}
		if v, ok := apps["sandbox_origin"].(string); ok {
			cfg.SandboxOrigin = strings.TrimSpace(v)
		}
		if n, ok := hiveconf.JSONInt(apps["max_html_bytes"]); ok && n > 0 {
			cfg.MaxHTMLBytes = n
		}
		if n, ok := hiveconf.JSONInt(apps["cache_ttl_seconds"]); ok && n > 0 {
			cfg.CacheTTLSeconds = n
		}
	}
	if v := strings.TrimSpace(envValue("HIVE_MCP_APPS_ENABLED")); v != "" {
		cfg.Enabled = v == "1" || strings.EqualFold(v, "true")
	}
	if v := strings.TrimSpace(envValue("HIVE_MCP_APPS_SANDBOX_ORIGIN")); v != "" {
		cfg.SandboxOrigin = v
	}
	// An empty origin means "auto": serve picks a loopback port. A provided
	// origin must be a valid absolute http(s) origin different from the
	// host's (INV-MCPAPP-12); otherwise the feature is disabled, never
	// silently served same-origin.
	if cfg.SandboxOrigin != "" && !ValidSandboxOrigin(cfg.SandboxOrigin, hostOrigin) {
		cfg.Enabled = false
	}
	return cfg
}

var envValue = func(key string) string { return "" }

func SetEnvLookup(lookup func(string) string) {
	envValue = lookup
}

func ValidSandboxOrigin(sandbox, host string) bool {
	if sandbox == "" {
		return false
	}
	if !(strings.HasPrefix(sandbox, "http://") || strings.HasPrefix(sandbox, "https://")) {
		return false
	}
	if strings.ContainsAny(strings.TrimPrefix(strings.TrimPrefix(sandbox, "http://"), "https://"), "/?#") {
		return false
	}
	if host != "" && strings.EqualFold(strings.TrimRight(sandbox, "/"), strings.TrimRight(host, "/")) {
		return false
	}
	return true
}

func (d *Deps) appsCache() *tools.UIResourceCache {
	if d.appsCacheInst != nil {
		return d.appsCacheInst
	}
	opts := tools.DefaultUIResourceCacheOptions()
	if d.AppsCacheOptions != nil {
		opts = *d.AppsCacheOptions
	} else if cfg := d.appsConfig(); cfg.MaxHTMLBytes > 0 {
		opts.MaxBytes = cfg.MaxHTMLBytes
		if cfg.CacheTTLSeconds > 0 {
			opts.TTL = time.Duration(cfg.CacheTTLSeconds) * time.Second
		}
	}
	return tools.NewUIResourceCache(opts)
}

func (d *Deps) appsHost() tools.MCPAppsHost {
	if d.Apps != nil {
		return d.Apps()
	}
	return tools.ProcessMCPApps()
}

func (d *Deps) appsConfig() MCPAppsConfig {
	if d.AppsConfig != nil {
		return d.AppsConfig()
	}
	return DefaultMCPAppsConfig()
}

func (d *Deps) audit(line string) {
	if d.AppsAuditLog != nil {
		d.AppsAuditLog(line)
	}
}

func registerMCPAppsRoutes(mux *http.ServeMux, deps *Deps) {
	deps.appsCacheInst = deps.appsCache()
	mux.HandleFunc("GET /api/mcp/apps-config", func(w http.ResponseWriter, r *http.Request) {
		cfg := deps.appsConfig()
		routeutil.WriteJSON(w, http.StatusOK, map[string]any{
			"enabled":          cfg.Enabled,
			"sandbox_origin":   cfg.SandboxOrigin,
			"mime_types":       []string{tools.MCPAppMimeType},
			"protocol_version": tools.MCPAppsProtocolVersion,
			"max_html_bytes":   cfg.MaxHTMLBytes,
		})
	})
	mux.HandleFunc("GET /api/mcp/servers/{name}/ui-resource", func(w http.ResponseWriter, r *http.Request) {
		handleUIResource(w, r, deps)
	})
	mux.HandleFunc("POST /api/mcp/servers/{name}/ui-call", func(w http.ResponseWriter, r *http.Request) {
		handleUICall(w, r, deps)
	})
	mux.HandleFunc("POST /api/mcp/servers/{name}/ui-read", func(w http.ResponseWriter, r *http.Request) {
		handleUIRead(w, r, deps)
	})
}

func handleUIRead(w http.ResponseWriter, r *http.Request, deps *Deps) {
	name := r.PathValue("name")
	value, err := routeutil.DecodeJSONValue(r)
	if err != nil {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "Invalid JSON body"})
		return
	}
	body, ok := value.(map[string]any)
	if !ok {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "Body must be a JSON object"})
		return
	}
	uri, _ := body["uri"].(string)
	if uri == "" {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "'uri' is required"})
		return
	}
	host := deps.appsHost()
	if host == nil {
		mcpAppsUnavailable(w)
		return
	}
	client, ok := host.AppClient(name)
	if !ok {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "MCP server '" + name + "' is not connected", "code": "server_not_connected"})
		return
	}
	raw, err := client.ReadResource(uri)
	if err != nil {
		deps.audit("mcp_app_rpc server=" + name + " resources/read outcome=error")
		routeutil.WriteJSON(w, http.StatusBadGateway, map[string]any{"error": err.Error(), "code": "resources/read_failed"})
		return
	}
	deps.audit("mcp_app_rpc server=" + name + " resources/read outcome=ok")
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{"raw": json.RawMessage(raw)})
}

func mcpAppsUnavailable(w http.ResponseWriter) {
	routeutil.WriteJSON(w, http.StatusServiceUnavailable, map[string]any{
		"error": "MCP Apps host is not available",
		"code":  "mcp_apps_unavailable",
	})
}

func handleUIResource(w http.ResponseWriter, r *http.Request, deps *Deps) {
	name := r.PathValue("name")
	uri := r.URL.Query().Get("uri")
	if !tools.IsUIResourceURI(uri) {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "uri must be a ui:// resource", "code": "invalid_uri"})
		return
	}
	if deps.appsHost() == nil {
		mcpAppsUnavailable(w)
		return
	}
	if cached, ok := deps.appsCache().Get(name, uri); ok {
		writeUIResource(w, cached)
		return
	}
	client, ok := deps.appsHost().AppClient(name)
	if !ok {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "MCP server '" + name + "' is not connected or cannot read resources", "code": "server_not_connected"})
		return
	}
	cfg := deps.appsConfig()
	resource, err := tools.FetchUIResource(client, name, uri, tools.UIResourceCacheOptions{MaxBytes: cfg.MaxHTMLBytes})
	if err != nil {
		writeMCPAppsError(w, err)
		return
	}
	resource.HTML = tools.InjectCSPMeta(resource.HTML, resource.CSP)
	deps.appsCache().Put(name, uri, resource)
	writeUIResource(w, resource)
}

func writeUIResource(w http.ResponseWriter, resource tools.UIResource) {
	body := map[string]any{
		"uri":       resource.URI,
		"mimeType":  resource.MimeType,
		"html":      resource.HTML,
		"csp":       resource.CSP,
		"fetchedAt": resource.FetchedAt.UnixMilli(),
	}
	if ui, ok := resource.Meta["ui"].(map[string]any); ok {
		if v, ok := ui["prefersBorder"].(bool); ok {
			body["prefersBorder"] = v
		}
		if v, ok := ui["permissions"].(map[string]any); ok {
			body["permissions"] = v
		}
	}
	routeutil.WriteJSON(w, http.StatusOK, body)
}

func handleUICall(w http.ResponseWriter, r *http.Request, deps *Deps) {
	name := r.PathValue("name")
	value, err := routeutil.DecodeJSONValue(r)
	if err != nil {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "Invalid JSON body"})
		return
	}
	body, ok := value.(map[string]any)
	if !ok {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "Body must be a JSON object"})
		return
	}
	toolName, _ := body["tool"].(string)
	if toolName == "" {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "'tool' is required"})
		return
	}
	arguments, _ := body["arguments"].(map[string]any)
	if arguments == nil {
		arguments = map[string]any{}
	}
	host := deps.appsHost()
	if host == nil {
		mcpAppsUnavailable(w)
		return
	}
	tool, ok := host.AppTool(name, toolName)
	if !ok || tool.UI == nil || !tool.UI.VisibleTo(tools.MCPUIVisibilityApp) {
		deps.audit("mcp_app_rpc server=" + name + " tool=" + toolName + " outcome=refused reason=not_app_visible")
		routeutil.WriteJSON(w, http.StatusForbidden, map[string]any{
			"error": "Tool '" + toolName + "' is not callable by apps on server '" + name + "'",
			"code":  "tool_not_app_visible",
		})
		return
	}
	client, ok := host.AppClient(name)
	if !ok {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "MCP server '" + name + "' is not connected", "code": "server_not_connected"})
		return
	}
	outcome, err := client.CallToolDual(toolName, arguments)
	if err != nil {
		deps.audit("mcp_app_rpc server=" + name + " tool=" + toolName + " outcome=error")
		routeutil.WriteJSON(w, http.StatusBadGateway, map[string]any{"error": err.Error(), "code": "tools/call_failed"})
		return
	}
	result := map[string]any{"content": []any{}}
	if outcome != nil && len(outcome.Raw) > 0 {
		if decoded, derr := tools.DecodeMCPCallResult(outcome.Raw); derr == nil {
			result = decoded.ToMap()
		}
	}
	deps.audit("mcp_app_rpc server=" + name + " tool=" + toolName + " outcome=ok")
	routeutil.WriteJSON(w, http.StatusOK, result)
}

func writeMCPAppsError(w http.ResponseWriter, err error) {
	var appsErr *tools.MCPAppsError
	if !errors.As(err, &appsErr) {
		routeutil.WriteJSON(w, http.StatusBadGateway, map[string]any{"error": err.Error(), "code": "resources/read_failed"})
		return
	}
	status := http.StatusBadGateway
	switch appsErr.Code {
	case "invalid_uri":
		status = http.StatusBadRequest
	case "unsupported_mime_type", "invalid_blob":
		status = http.StatusUnsupportedMediaType
	case "too_large":
		status = http.StatusRequestEntityTooLarge
	case "resource_not_found", "empty_content":
		status = http.StatusNotFound
	}
	routeutil.WriteJSON(w, status, map[string]any{"error": appsErr.Message, "code": appsErr.Code})
}
