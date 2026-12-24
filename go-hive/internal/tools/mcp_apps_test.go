package tools

import (
	"encoding/json"
	"strings"
	"testing"
)

func TestParseMCPToolUI(t *testing.T) {
	cases := []struct {
		name  string
		meta  map[string]any
		uri   string
		vis   []string
		isNil bool
	}{
		{"nil meta", nil, "", nil, true},
		{"nested", map[string]any{"ui": map[string]any{"resourceUri": "ui://w/dash"}}, "ui://w/dash", []string{"model", "app"}, false},
		{"nested with visibility", map[string]any{"ui": map[string]any{"resourceUri": "ui://w/dash", "visibility": []any{"app"}}}, "ui://w/dash", []string{"app"}, false},
		{"nested visibility model only", map[string]any{"ui": map[string]any{"resourceUri": "ui://w/dash", "visibility": []any{"model"}}}, "ui://w/dash", []string{"model"}, false},
		{"deprecated flat", map[string]any{"ui/resourceUri": "ui://w/flat"}, "ui://w/flat", []string{"model", "app"}, false},
		{"nested wins over flat", map[string]any{"ui/resourceUri": "ui://w/flat", "ui": map[string]any{"resourceUri": "ui://w/nested"}}, "ui://w/nested", []string{"model", "app"}, false},
		{"non-ui scheme ignored", map[string]any{"ui": map[string]any{"resourceUri": "https://evil.example/x"}}, "", nil, true},
		{"empty uri", map[string]any{"ui": map[string]any{"resourceUri": "ui://"}}, "", nil, true},
		{"whitespace in uri", map[string]any{"ui": map[string]any{"resourceUri": "ui://a b"}}, "", nil, true},
		{"unknown visibility entries dropped", map[string]any{"ui": map[string]any{"resourceUri": "ui://w/d", "visibility": []any{"admin", "app", "app"}}}, "ui://w/d", []string{"app"}, false},
		{"all-unknown visibility falls back to default", map[string]any{"ui": map[string]any{"resourceUri": "ui://w/d", "visibility": []any{"admin"}}}, "ui://w/d", []string{"model", "app"}, false},
		{"wrong types", map[string]any{"ui": "string", "ui/resourceUri": 42}, "", nil, true},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			ui := ParseMCPToolUI(tc.meta)
			if tc.isNil {
				if ui != nil {
					t.Fatalf("expected nil, got %+v", ui)
				}
				return
			}
			if ui == nil {
				t.Fatalf("expected UI, got nil")
			}
			if ui.ResourceURI != tc.uri {
				t.Errorf("uri = %q, want %q", ui.ResourceURI, tc.uri)
			}
			if strings.Join(ui.Visibility, ",") != strings.Join(tc.vis, ",") {
				t.Errorf("visibility = %v, want %v", ui.Visibility, tc.vis)
			}
		})
	}
}

func TestMCPToolUIVisibleTo(t *testing.T) {
	var nilUI *MCPToolUI
	if !nilUI.VisibleTo("model") || !nilUI.VisibleTo("app") {
		t.Fatal("nil UI must default to model+app")
	}
	app := &MCPToolUI{Visibility: []string{"app"}}
	if app.VisibleTo("model") || !app.VisibleTo("app") {
		t.Fatal("app-only visibility misreported")
	}
}

func TestIsUIResourceURI(t *testing.T) {
	yes := []string{"ui://a", "ui://weather-server/dashboard-template", "ui://x/y?z=1#f"}
	no := []string{"", "ui://", "ui:/a", "http://a", "ui://a b", "ui://a\n", "UI://a", "ui://a\x7f"}
	for _, u := range yes {
		if !IsUIResourceURI(u) {
			t.Errorf("%q should be a ui:// uri", u)
		}
	}
	for _, u := range no {
		if IsUIResourceURI(u) {
			t.Errorf("%q should not be a ui:// uri", u)
		}
	}
}

func TestNormalizeMCPAppsMimeType(t *testing.T) {
	cases := map[string]string{
		"text/html;profile=mcp-app":               "text/html;profile=mcp-app",
		"Text/HTML ; Profile=MCP-App":             "text/html;profile=mcp-app",
		"text/html;charset=utf-8;profile=mcp-app": "text/html;charset=utf-8;profile=mcp-app",
		"text/html":     "text/html",
		"":              "",
		"  TEXT/HTML  ": "text/html",
	}
	for in, want := range cases {
		if got := NormalizeMCPAppsMimeType(in); got != want {
			t.Errorf("Normalize(%q) = %q, want %q", in, got, want)
		}
	}
}

func TestIsMCPAppMimeType(t *testing.T) {
	yes := []string{"text/html;profile=mcp-app", "TEXT/HTML;PROFILE=MCP-APP", "text/html ; profile = mcp-app", "text/html;charset=utf-8;profile=mcp-app"}
	no := []string{"text/html", "text/html;profile=mcp-app-2", "text/html;profile=other", "application/json;profile=mcp-app", "text/html;profile=\"mcp-app\"", ""}
	for _, m := range yes {
		if !IsMCPAppMimeType(m) {
			t.Errorf("%q should pass the gate", m)
		}
	}
	for _, m := range no {
		if IsMCPAppMimeType(m) {
			t.Errorf("%q must not pass the gate", m)
		}
	}
}

func TestMCPAppsClientCapabilities(t *testing.T) {
	raw, _ := json.Marshal(mcpClientCapabilities())
	want := `{"extensions":{"io.modelcontextprotocol/ui":{"mimeTypes":["text/html;profile=mcp-app"]}}}`
	if string(raw) != want {
		t.Fatalf("capabilities = %s, want %s", raw, want)
	}
	if !ServerSupportsMCPApps(json.RawMessage(`{"capabilities":{"extensions":{"io.modelcontextprotocol/ui":{"mimeTypes":["text/html;profile=mcp-app"]}}}}`)) {
		t.Fatal("server declaration not recognised")
	}
	if ServerSupportsMCPApps(json.RawMessage(`{"capabilities":{"extensions":{"io.modelcontextprotocol/ui":{"mimeTypes":["application/vnd.other"]}}}}`)) {
		t.Fatal("wrong mime accepted")
	}
	if ServerSupportsMCPApps(json.RawMessage(`{"capabilities":{}}`)) || ServerSupportsMCPApps(nil) {
		t.Fatal("missing declaration accepted")
	}
}

func TestDecodeUIResourceGate(t *testing.T) {
	raw := func(contents string) json.RawMessage {
		return json.RawMessage(`{"contents":[` + contents + `]}`)
	}
	ok := raw(`{"uri":"ui://w/d","mimeType":"text/html;profile=mcp-app","text":"<p>hi</p>","_meta":{"ui":{"prefersBorder":true}}}`)
	c, err := DecodeUIResource("ui://w/d", ok)
	if err != nil {
		t.Fatalf("valid resource rejected: %v", err)
	}
	if c.Text != "<p>hi</p>" || c.MimeType != MCPAppMimeType {
		t.Fatalf("decoded = %+v", c)
	}
	if pb, _ := c.Meta["ui"].(map[string]any)["prefersBorder"].(bool); !pb {
		t.Fatal("_meta.ui not preserved")
	}
	blob := raw(`{"uri":"ui://w/d","mimeType":"text/html;profile=mcp-app","blob":"PGh0bWw+"}`)
	if _, err := DecodeUIResource("ui://w/d", blob); err != nil {
		t.Fatalf("blob resource rejected: %v", err)
	}
	bad := []struct {
		name, uri, contents, code string
	}{
		{"wrong uri", "ui://w/d", `{"uri":"ui://other","mimeType":"text/html;profile=mcp-app","text":"x"}`, "resource_not_found"},
		{"plain html", "ui://w/d", `{"uri":"ui://w/d","mimeType":"text/html","text":"<p>x</p>"}`, "unsupported_mime_type"},
		{"empty content", "ui://w/d", `{"uri":"ui://w/d","mimeType":"text/html;profile=mcp-app"}`, "empty_content"},
		{"no contents", "ui://w/d", ``, "resource_not_found"},
	}
	for _, tc := range bad {
		_, err := DecodeUIResource(tc.uri, raw(tc.contents))
		if err == nil {
			t.Errorf("%s: accepted", tc.name)
			continue
		}
		var appsErr *MCPAppsError
		if !asMCPAppsError(err, &appsErr) || appsErr.Code != tc.code {
			t.Errorf("%s: err = %v, want code %s", tc.name, err, tc.code)
		}
	}
	if _, err := DecodeUIResource("https://x/y", ok); err == nil {
		t.Fatal("non-ui uri accepted")
	}
}

func asMCPAppsError(err error, target **MCPAppsError) bool {
	e, ok := err.(*MCPAppsError)
	if ok {
		*target = e
	}
	return ok
}

func TestDecodeMCPCallResultKeepsFidelity(t *testing.T) {
	raw := json.RawMessage(`{"content":[{"type":"text","text":"hi"}],"structuredContent":{"temperature":72},"_meta":{"a":1},"isError":false}`)
	res, err := DecodeMCPCallResult(raw)
	if err != nil {
		t.Fatal(err)
	}
	if string(res.StructuredContent) != `{"temperature":72}` {
		t.Errorf("structuredContent = %s", res.StructuredContent)
	}
	m := res.ToMap()
	if m["isError"] != nil {
		t.Errorf("isError:false must be omitted (spec omits it), got %v", m["isError"])
	}
	if len(res.Meta) != 1 || res.Meta["a"] != float64(1) {
		t.Errorf("meta = %v", res.Meta)
	}
	// A null structuredContent is dropped, not forwarded as null.
	res, _ = DecodeMCPCallResult(json.RawMessage(`{"content":[],"structuredContent":null,"isError":true}`))
	if res.StructuredContent != nil {
		t.Errorf("null structuredContent should be nil, got %s", res.StructuredContent)
	}
	if res.ToMap()["isError"] != true {
		t.Error("isError:true not forwarded")
	}
}
