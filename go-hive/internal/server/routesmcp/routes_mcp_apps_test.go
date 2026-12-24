package routesmcp

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/tools"
)

type fakeAppsHost struct {
	servers []string
	clients map[string]tools.MCPAppsClient
	tools   map[string]map[string]tools.MCPTool
}

func (h *fakeAppsHost) AppClient(server string) (tools.MCPAppsClient, bool) {
	c, ok := h.clients[server]
	return c, ok
}

func (h *fakeAppsHost) AppTool(server, remoteName string) (tools.MCPTool, bool) {
	t, ok := h.tools[server][remoteName]
	return t, ok
}

func (h *fakeAppsHost) AppServers() []string { return append([]string(nil), h.servers...) }

// fakeAppsClient scripts resources/read and tools/call raw results.
type fakeAppsClient struct {
	resources map[string]json.RawMessage
	raw       map[string]json.RawMessage
	err       error
}

func (c *fakeAppsClient) CallToolDual(name string, arguments map[string]any) (*tools.MCPCallOutcome, error) {
	if c.err != nil {
		return nil, c.err
	}
	raw, ok := c.raw[name]
	if !ok {
		return nil, &tools.MCPAppsError{Code: "unknown_tool", Message: name}
	}
	return &tools.MCPCallOutcome{Legacy: "x", Raw: raw}, nil
}

func (c *fakeAppsClient) ReadResource(uri string) (json.RawMessage, error) {
	if c.err != nil {
		return nil, c.err
	}
	raw, ok := c.resources[uri]
	if !ok {
		return nil, &tools.MCPAppsError{Code: "resource_not_found", Message: uri}
	}
	return raw, nil
}

func appsDeps(t *testing.T, host *fakeAppsHost, enabled bool) (*Deps, *[]string) {
	t.Helper()
	audit := []string{}
	deps := &Deps{
		Home: hivehome.Home{},
		Apps: func() tools.MCPAppsHost { return host },
		AppsConfig: func() MCPAppsConfig {
			return MCPAppsConfig{Enabled: enabled, SandboxOrigin: "http://127.0.0.1:65535", MaxHTMLBytes: 1 << 20, CacheTTLSeconds: 60}
		},
		AppsAuditLog: func(line string) { audit = append(audit, line) },
	}
	return deps, &audit
}

func newAppsMux(deps *Deps) *http.ServeMux {
	mux := http.NewServeMux()
	registerMCPAppsRoutes(mux, deps)
	return mux
}

func TestAppsConfigRoute(t *testing.T) {
	deps, _ := appsDeps(t, &fakeAppsHost{}, true)
	mux := newAppsMux(deps)
	rec := httptest.NewRecorder()
	mux.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/api/mcp/apps-config", nil))
	if rec.Code != http.StatusOK {
		t.Fatalf("status %d", rec.Code)
	}
	var body map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatal(err)
	}
	if body["enabled"] != true || body["sandbox_origin"] != "http://127.0.0.1:65535" {
		t.Fatalf("body = %v", body)
	}
	mimes, _ := body["mime_types"].([]any)
	if len(mimes) != 1 || mimes[0] != "text/html;profile=mcp-app" {
		t.Fatalf("mime_types = %v", body["mime_types"])
	}
}

func TestUIResourceRouteGateAndCache(t *testing.T) {
	host := &fakeAppsHost{
		servers: []string{"srv"},
		clients: map[string]tools.MCPAppsClient{"srv": &fakeAppsClient{resources: map[string]json.RawMessage{
			"ui://w/d":     json.RawMessage(`{"contents":[{"uri":"ui://w/d","mimeType":"text/html;profile=mcp-app","text":"<html><head></head><body>hi</body></html>","_meta":{"ui":{"csp":{"connectDomains":["https://api.x"]},"prefersBorder":true}}}]}`),
			"ui://w/plain": json.RawMessage(`{"contents":[{"uri":"ui://w/plain","mimeType":"text/html","text":"<html></html>"}]}`),
		}}},
	}
	deps, _ := appsDeps(t, host, true)
	mux := newAppsMux(deps)

	get := func(path string) *httptest.ResponseRecorder {
		rec := httptest.NewRecorder()
		mux.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, path, nil))
		return rec
	}

	rec := get("/api/mcp/servers/srv/ui-resource?uri=ui://w/d")
	if rec.Code != http.StatusOK {
		t.Fatalf("status %d body %s", rec.Code, rec.Body.String())
	}
	var body map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatal(err)
	}
	html, _ := body["html"].(string)
	// The policy is injected and leads the document; the declared domain is
	// present and nothing else is.
	if !strings.HasPrefix(html, "<head><meta http-equiv=\"Content-Security-Policy\"") {
		t.Fatalf("CSP meta not leading: %q", html)
	}
	csp, _ := body["csp"].(string)
	if !strings.Contains(csp, "connect-src 'self' https://api.x;") {
		t.Fatalf("csp = %s", csp)
	}
	if body["prefersBorder"] != true {
		t.Fatalf("prefersBorder = %v", body["prefersBorder"])
	}
	// Second read is served from the cache: mutate the fake and re-read.
	host.clients["srv"] = &fakeAppsClient{err: &tools.MCPAppsError{Code: "boom", Message: "should not be called"}}
	rec = get("/api/mcp/servers/srv/ui-resource?uri=ui://w/d")
	if rec.Code != http.StatusOK {
		t.Fatalf("cached read status %d", rec.Code)
	}

	// MIME gate -> 415; unknown server -> 404; bad uri -> 400.
	host.clients["srv"] = &fakeAppsClient{resources: map[string]json.RawMessage{
		"ui://w/plain": json.RawMessage(`{"contents":[{"uri":"ui://w/plain","mimeType":"text/html","text":"<html></html>"}]}`),
	}}
	if rec := get("/api/mcp/servers/srv/ui-resource?uri=ui://w/plain"); rec.Code != http.StatusUnsupportedMediaType {
		t.Fatalf("plain html status %d", rec.Code)
	}
	if rec := get("/api/mcp/servers/nope/ui-resource?uri=ui://w/d"); rec.Code != http.StatusNotFound {
		t.Fatalf("unknown server status %d", rec.Code)
	}
	if rec := get("/api/mcp/servers/srv/ui-resource?uri=https://evil/x"); rec.Code != http.StatusBadRequest {
		t.Fatalf("bad uri status %d", rec.Code)
	}
}

func TestUICallRouteScopingAndVisibility(t *testing.T) {
	uiMeta := func(vis ...string) map[string]any {
		list := make([]any, 0, len(vis))
		for _, v := range vis {
			list = append(list, v)
		}
		return map[string]any{"ui": map[string]any{"resourceUri": "ui://a/v", "visibility": list}}
	}
	client := &fakeAppsClient{raw: map[string]json.RawMessage{
		"visible": json.RawMessage(`{"content":[{"type":"text","text":"ok"}],"structuredContent":{"n":1}}`),
		"hidden":  json.RawMessage(`{"content":[{"type":"text","text":"secret"}]}`),
	}}
	host := &fakeAppsHost{
		servers: []string{"srv", "other"},
		clients: map[string]tools.MCPAppsClient{"srv": client, "other": client},
		tools: map[string]map[string]tools.MCPTool{
			"srv": {
				"visible": {Name: "visible", UI: tools.ParseMCPToolUI(uiMeta("model", "app"))},
				"hidden":  {Name: "hidden", UI: tools.ParseMCPToolUI(uiMeta("model"))},
			},
			"other": {"visible": {Name: "visible", UI: tools.ParseMCPToolUI(uiMeta("app"))}},
		},
	}
	deps, audit := appsDeps(t, host, true)
	mux := newAppsMux(deps)
	post := func(path, body string) *httptest.ResponseRecorder {
		rec := httptest.NewRecorder()
		mux.ServeHTTP(rec, httptest.NewRequest(http.MethodPost, path, strings.NewReader(body)))
		return rec
	}

	rec := post("/api/mcp/servers/srv/ui-call", `{"tool":"visible","arguments":{"a":1}}`)
	if rec.Code != http.StatusOK {
		t.Fatalf("status %d body %s", rec.Code, rec.Body.String())
	}
	var result map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &result); err != nil {
		t.Fatal(err)
	}
	sc, _ := result["structuredContent"].(map[string]any)
	if n, _ := sc["n"].(float64); n != 1 {
		t.Fatalf("structuredContent not forwarded: %v", result["structuredContent"])
	}
	if len(*audit) != 1 || !strings.Contains((*audit)[0], "outcome=ok") {
		t.Fatalf("audit = %v", *audit)
	}

	// A model-only tool is refused for the View (INV-MCPAPP-08).
	if rec := post("/api/mcp/servers/srv/ui-call", `{"tool":"hidden"}`); rec.Code != http.StatusForbidden {
		t.Fatalf("model-only tool status %d", rec.Code)
	}
	if rec := post("/api/mcp/servers/srv/ui-call", `{"tool":"elsewhere","server":"other"}`); rec.Code != http.StatusForbidden {
		t.Fatalf("cross-server attempt status %d", rec.Code)
	}
	if rec := post("/api/mcp/servers/nope/ui-call", `{"tool":"visible"}`); rec.Code != http.StatusForbidden {
		t.Fatalf("unknown server status %d", rec.Code)
	}
	if rec := post("/api/mcp/servers/srv/ui-call", `{"arguments":{}}`); rec.Code != http.StatusBadRequest {
		t.Fatalf("missing tool status %d", rec.Code)
	}
}

func TestUICallRouteUnavailableWithoutHost(t *testing.T) {
	deps, _ := appsDeps(t, nil, false)
	deps.Apps = func() tools.MCPAppsHost { return nil }
	mux := newAppsMux(deps)
	rec := httptest.NewRecorder()
	mux.ServeHTTP(rec, httptest.NewRequest(http.MethodPost, "/api/mcp/servers/srv/ui-call", strings.NewReader(`{"tool":"x"}`)))
	if rec.Code != http.StatusServiceUnavailable {
		t.Fatalf("status %d", rec.Code)
	}
}

func TestLoadMCPAppsConfig(t *testing.T) {
	home := hivehome.Home{}
	SetEnvLookup(func(string) string { return "" })
	cfg := LoadMCPAppsConfig(home, "http://127.0.0.1:1")
	if cfg.Enabled {
		t.Fatal("default must be disabled (no sandbox origin configured)")
	}
	SetEnvLookup(func(key string) string {
		switch key {
		case "HIVE_MCP_APPS_ENABLED":
			return "true"
		case "HIVE_MCP_APPS_SANDBOX_ORIGIN":
			return "http://127.0.0.1:2"
		}
		return ""
	})
	cfg = LoadMCPAppsConfig(home, "http://127.0.0.1:1")
	if !cfg.Enabled || cfg.SandboxOrigin != "http://127.0.0.1:2" {
		t.Fatalf("cfg = %+v", cfg)
	}
	// Same origin as the host -> disabled (INV-MCPAPP-12).
	SetEnvLookup(func(key string) string {
		if key == "HIVE_MCP_APPS_ENABLED" {
			return "1"
		}
		if key == "HIVE_MCP_APPS_SANDBOX_ORIGIN" {
			return "http://127.0.0.1:1/"
		}
		return ""
	})
	if LoadMCPAppsConfig(home, "http://127.0.0.1:1").Enabled {
		t.Fatal("same-origin sandbox accepted")
	}
	for _, bad := range []string{"ftp://x", "http://127.0.0.1:2/path", "http://127.0.0.1:2?x", "127.0.0.1:2"} {
		SetEnvLookup(func(key string) string {
			if key == "HIVE_MCP_APPS_ENABLED" {
				return "1"
			}
			if key == "HIVE_MCP_APPS_SANDBOX_ORIGIN" {
				return bad
			}
			return ""
		})
		if LoadMCPAppsConfig(home, "http://127.0.0.1:1").Enabled {
			t.Errorf("malformed origin %q accepted", bad)
		}
	}
}
