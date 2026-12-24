package server

import (
	"bytes"
	"net/http"
	"os"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/mcpappsandbox"
	"github.com/shark2202/go_hive/go-hive/internal/server/routesmcp"
)

// TestStartMCPAppsDisabledByDefault: without configuration the feature is
// off, no listener is started, and the config route reports disabled.
func TestStartMCPAppsDisabledByDefault(t *testing.T) {
	var out bytes.Buffer
	SetEnvLookupForTest(t, func(string) string { return "" })
	serve := StartMCPAppsOut(hivehome.Home{}, "http://127.0.0.1:1", &out)
	defer serve.Close()
	if serve.Config.Enabled {
		t.Fatal("enabled without configuration")
	}
	if out.Len() != 0 {
		t.Fatalf("unexpected warning: %s", out.String())
	}
}

// TestStartMCPAppsAutoOrigin: the env override enables the feature and the
// sandbox listener lands on a loopback port different from the host's.
func TestStartMCPAppsAutoOrigin(t *testing.T) {
	SetEnvLookupForTest(t, func(key string) string {
		if key == "HIVE_MCP_APPS_ENABLED" {
			return "1"
		}
		return ""
	})
	serve := StartMCPAppsOut(hivehome.Home{}, "http://127.0.0.1:1", &bytes.Buffer{})
	defer serve.Close()
	if !serve.Config.Enabled {
		t.Fatal("not enabled")
	}
	if !strings.HasPrefix(serve.Config.SandboxOrigin, "http://127.0.0.1:") || mcpappsandbox.OriginEqualsHost(serve.Config.SandboxOrigin, "http://127.0.0.1:1") {
		t.Fatalf("sandbox origin = %q", serve.Config.SandboxOrigin)
	}
	// The document is reachable and carries the sandbox CSP.
	resp, err := http.Get(serve.Config.SandboxOrigin + "/mcp-apps-sandbox.html")
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK || !strings.Contains(resp.Header.Get("Content-Security-Policy"), "frame-ancestors *") {
		t.Fatalf("sandbox document: status %d csp %q", resp.StatusCode, resp.Header.Get("Content-Security-Policy"))
	}
}

// TestStartMCPAppsRejectsHostOrigin (INV-MCPAPP-12): a sandbox origin equal
// to the host origin disables the feature with a warning instead of serving
// the proxy same-origin.
func TestStartMCPAppsRejectsHostOrigin(t *testing.T) {
	var out bytes.Buffer
	SetEnvLookupForTest(t, func(key string) string {
		switch key {
		case "HIVE_MCP_APPS_ENABLED":
			return "true"
		case "HIVE_MCP_APPS_SANDBOX_ORIGIN":
			return "http://127.0.0.1:1"
		}
		return ""
	})
	serve := StartMCPAppsOut(hivehome.Home{}, "http://127.0.0.1:1", &out)
	defer serve.Close()
	if serve.Config.Enabled {
		t.Fatal("same-origin sandbox enabled")
	}
	if !strings.Contains(out.String(), "different origin") {
		t.Fatalf("warning = %q", out.String())
	}
}

func SetEnvLookupForTest(t *testing.T, lookup func(string) string) {
	t.Helper()
	routesmcp.SetEnvLookup(lookup)
	t.Cleanup(func() { routesmcp.SetEnvLookup(os.Getenv) })
}
