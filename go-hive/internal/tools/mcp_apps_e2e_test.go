package tools

import (
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

func fixtureServer(t *testing.T) string {
	t.Helper()
	if _, err := exec.LookPath("python3"); err != nil {
		t.Skip("python3 not available")
	}
	if runtime.GOOS == "windows" {
		t.Skip("stdio fixture spawns a python3 process; not run on windows")
	}
	path := filepath.Join("..", "..", "..", "docs", "e2e-assets", "mcp-apps", "server.py")
	if _, err := os.Stat(path); err != nil {
		t.Skipf("fixture not found: %v", err)
	}
	return path
}

// TestMCPAppsEndToEndWithFixture drives the real stdio client against the
// spec-shaped fixture server: the extension is negotiated, _meta.ui is
// parsed, the dual call returns the legacy text and the raw result from
// one response, the ui:// resource passes the MIME gate and yields a CSP
// that contains exactly the declared connect domain.
func TestMCPAppsEndToEndWithFixture(t *testing.T) {
	fixture := fixtureServer(t)
	client := NewMCPClient(&MCPServerConfig{
		Name:      "weather-app",
		Transport: "stdio",
		Command:   "python3",
		Args:      []string{fixture},
	})
	defer client.Disconnect()
	if err := client.Connect(); err != nil {
		t.Fatalf("connect: %v", err)
	}
	apps, ok := client.(MCPAppsClient)
	if !ok {
		t.Fatalf("%T does not implement MCPAppsClient", client)
	}

	tools := client.ListTools()
	if len(tools) != 2 {
		t.Fatalf("tools = %+v", tools)
	}
	var weather, refresh MCPTool
	for _, tool := range tools {
		switch tool.Name {
		case "get_weather":
			weather = tool
		case "refresh_weather":
			refresh = tool
		}
	}
	if weather.UI == nil || weather.UI.ResourceURI != "ui://weather/dashboard" {
		t.Fatalf("get_weather UI = %+v", weather.UI)
	}
	if weather.UI.VisibleTo(MCPUIVisibilityModel) != true || weather.UI.VisibleTo(MCPUIVisibilityApp) != true {
		t.Fatalf("get_weather visibility = %v", weather.UI.Visibility)
	}
	if refresh.UI == nil || refresh.UI.VisibleTo(MCPUIVisibilityModel) || !refresh.UI.VisibleTo(MCPUIVisibilityApp) {
		t.Fatalf("refresh_weather visibility = %+v", refresh.UI)
	}

	outcome, err := apps.CallToolDual("get_weather", map[string]any{"location": "SF"})
	if err != nil {
		t.Fatalf("CallToolDual: %v", err)
	}
	if text, ok := outcome.Legacy.(string); !ok || text != "Current weather in SF: Sunny, 72F" {
		t.Fatalf("legacy = %#v", outcome.Legacy)
	}
	result, err := DecodeMCPCallResult(outcome.Raw)
	if err != nil {
		t.Fatalf("DecodeMCPCallResult: %v", err)
	}
	var structured map[string]any
	if err := json.Unmarshal(result.StructuredContent, &structured); err != nil {
		t.Fatalf("structuredContent = %s: %v", result.StructuredContent, err)
	}
	if structured["temperature"] != float64(72) || structured["location"] != "SF" {
		t.Fatalf("structuredContent = %s", result.StructuredContent)
	}
	// Fidelity: the server's own key order survives the round trip.
	if string(result.StructuredContent) != `{"location": "SF", "conditions": "Sunny", "temperature": 72, "humidity": 45}` {
		t.Fatalf("structuredContent not byte-identical to the server's: %s", result.StructuredContent)
	}

	if _, err := apps.ReadResource("ui://weather/dashboard"); err != nil {
		t.Fatalf("ReadResource: %v", err)
	}
	resource, err := FetchUIResource(apps, "weather-app", "ui://weather/dashboard", DefaultUIResourceCacheOptions())
	if err != nil {
		t.Fatalf("FetchUIResource: %v", err)
	}
	if resource.MimeType != MCPAppMimeType || !strings.Contains(resource.HTML, "<!DOCTYPE html>") {
		t.Fatalf("resource = %+v", resource)
	}
	if !strings.Contains(resource.CSP, "connect-src 'self' https://api.openweathermap.org;") {
		t.Fatalf("csp = %s", resource.CSP)
	}
	if strings.Count(resource.CSP, "https://") != 1 {
		t.Fatalf("csp emits more than the declared origin: %s", resource.CSP)
	}
	injected := InjectCSPMeta(resource.HTML, resource.CSP)
	if !strings.HasPrefix(injected, "<!DOCTYPE html><head><meta http-equiv=\"Content-Security-Policy\"") {
		t.Fatalf("injected document does not lead with the policy: %.80q", injected)
	}

	// The server's initialize result declared the extension for our MIME.
	if !ServerSupportsMCPApps(lastInitializeResult(client)) {
		t.Fatal("fixture did not declare io.modelcontextprotocol/ui")
	}
}

func lastInitializeResult(client MCPClient) json.RawMessage {
	if c, ok := client.(*stdioMCPClient); ok {
		c.mu.Lock()
		defer c.mu.Unlock()
		return c.initResult
	}
	return nil
}
