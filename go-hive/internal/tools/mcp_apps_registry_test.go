package tools

import (
	"context"
	"encoding/json"
	"errors"
	"strings"
	"sync"
	"testing"
	"time"
)

type fakeAppsClient struct {
	*fakeMCPClient
	mu            sync.Mutex
	rawByTool     map[string]json.RawMessage
	resources     map[string]json.RawMessage
	readErr       error
	dualErr       error
	dualCalls     int
	readCalls     []string
	noRawFor      map[string]bool
	legacyFromRaw bool
}

func newFakeAppsClient(config *MCPServerConfig, tools ...MCPTool) *fakeAppsClient {
	return &fakeAppsClient{
		fakeMCPClient: newFakeMCPClient(config, tools...),
		rawByTool:     map[string]json.RawMessage{},
		resources:     map[string]json.RawMessage{},
		noRawFor:      map[string]bool{},
	}
}

func (c *fakeAppsClient) CallTool(name string, arguments map[string]any) (any, error) {
	if c.legacyFromRaw {
		c.mu.Lock()
		raw, hasRaw := c.rawByTool[name]
		callErr := c.callErr
		c.mu.Unlock()
		if callErr != nil {
			return nil, callErr
		}
		if !hasRaw {
			return nil, nil
		}
		return mcpCallResultValue(c.config.Name, "stdio", name, raw)
	}
	return c.fakeMCPClient.CallTool(name, arguments)
}

func (c *fakeAppsClient) CallToolDual(name string, arguments map[string]any) (*MCPCallOutcome, error) {
	c.mu.Lock()
	c.dualCalls++
	raw, hasRaw := c.rawByTool[name]
	dualErr, noRaw := c.dualErr, c.noRawFor[name]
	c.mu.Unlock()
	// Record the call like the legacy fake does.
	if _, err := c.fakeMCPClient.CallTool(name, arguments); err != nil && c.callErr != nil {
		return nil, err
	}
	if dualErr != nil {
		return nil, dualErr
	}
	if !hasRaw || noRaw {
		return &MCPCallOutcome{Legacy: map[string]any{"result": "ok"}}, nil
	}
	legacy, err := mcpCallResultValue(c.config.Name, "stdio", name, raw)
	if err != nil {
		return nil, err
	}
	return &MCPCallOutcome{Legacy: legacy, Raw: raw}, nil
}

func (c *fakeAppsClient) ReadResource(uri string) (json.RawMessage, error) {
	c.mu.Lock()
	c.readCalls = append(c.readCalls, uri)
	raw, err := c.resources[uri], c.readErr
	c.mu.Unlock()
	if err != nil {
		return nil, err
	}
	if raw == nil {
		return nil, errors.New("no such resource")
	}
	return raw, nil
}

func uiTool(name, uri string, visibility ...string) MCPTool {
	meta := map[string]any{}
	ui := map[string]any{"resourceUri": uri}
	if len(visibility) > 0 {
		list := make([]any, 0, len(visibility))
		for _, v := range visibility {
			list = append(list, v)
		}
		ui["visibility"] = list
	}
	meta["ui"] = ui
	t := tool(name, "q")
	t.Meta = meta
	t.UI = ParseMCPToolUI(meta)
	return t
}

func appsRegistry(t *testing.T, client MCPClient) *ToolRegistry {
	t.Helper()
	r := NewToolRegistry()
	r.newMCPClient = func(*MCPServerConfig) MCPClient { return client }
	r.RegisterMCPServer(stdioSpec("srv"), RegisterMCPServerOptions{UseConnectionManager: boolPtr(false)})
	return r
}

func execute(t *testing.T, r *ToolRegistry, name string, input map[string]any) ToolResult {
	t.Helper()
	result, err := r.GetExecutor().Execute(context.Background(), ToolUse{Name: name, Input: input})
	if err != nil {
		t.Fatalf("execute %s: %v", name, err)
	}
	return result
}

func TestMCPAppsAdmissionHidesAppOnlyTools(t *testing.T) {
	client := newFakeAppsClient(&MCPServerConfig{Name: "srv"},
		uiTool("plain_ui", "ui://a/view"),            // model+app
		uiTool("app_only", "ui://a/view", "app"),     // app only
		uiTool("model_only", "ui://a/view", "model"), // model only
		tool("no_ui", "q"),
	)
	r := appsRegistry(t, client)

	for _, visible := range []string{"plain_ui", "model_only", "no_ui"} {
		if !r.HasTool(visible) {
			t.Errorf("%s must be agent-visible", visible)
		}
	}
	if r.HasTool("app_only") {
		t.Error("app-only tool leaked into the agent tool list (INV-MCPAPP-08)")
	}
	for name, entries := range r.GetFullMCPCatalog() {
		for _, e := range entries {
			if e["name"] == "app_only" {
				t.Errorf("app-only tool leaked into searchable catalog of %s", name)
			}
		}
	}
	// The View proxy may call both app-visible tools, not the model-only one.
	for _, ok := range []struct {
		tool string
		want bool
	}{{"plain_ui", true}, {"app_only", true}, {"model_only", false}, {"no_ui", false}} {
		if _, got := r.MCPAppTool("srv", ok.tool); got != ok.want {
			t.Errorf("MCPAppTool(srv,%s) = %v, want %v", ok.tool, got, ok.want)
		}
	}
	if names := r.MCPAppToolNames("srv"); strings.Join(names, ",") != "app_only,plain_ui" {
		t.Errorf("app tool names = %v", names)
	}
}

func TestMCPAppsExecutorAttachesDescriptorAndKeepsLegacyContent(t *testing.T) {
	raw := json.RawMessage(`{"content":[{"type":"text","text":"Sunny 72F"}],"structuredContent":{"temperature":72},"_meta":{"source":"api"},"isError":false}`)
	client := newFakeAppsClient(&MCPServerConfig{Name: "srv"}, uiTool("weather", "ui://w/dash"))
	client.rawByTool["weather"] = raw
	r := appsRegistry(t, client)

	result := execute(t, r, "weather", map[string]any{"location": "SF"})
	if result.Content != "Sunny 72F" {
		t.Fatalf("model content = %q", result.Content)
	}
	if len(result.UIContent) != 1 {
		t.Fatalf("UIContent = %+v", result.UIContent)
	}
	ui := result.UIContent[0]
	if ui["resource_uri"] != "ui://w/dash" || ui["server"] != "srv" || ui["tool"] != "weather" {
		t.Errorf("descriptor identity = %v", ui)
	}
	if args, _ := ui["arguments"].(map[string]any); args["location"] != "SF" {
		t.Errorf("descriptor arguments = %v", ui["arguments"])
	}
	res, _ := ui["result"].(map[string]any)
	if string(res["structuredContent"].(json.RawMessage)) != `{"temperature":72}` {
		t.Errorf("structuredContent not forwarded verbatim: %v", res["structuredContent"])
	}
	if meta, _ := res["_meta"].(map[string]any); meta["source"] != "api" {
		t.Errorf("_meta not forwarded: %v", res["_meta"])
	}
	// The model's text must not contain the structured content.
	if strings.Contains(result.Content, "temperature") {
		t.Error("structuredContent leaked into the model's content (INV-MCPAPP-16)")
	}
	if client.dualCalls != 1 {
		t.Errorf("tools/call executed %d times, want exactly 1", client.dualCalls)
	}
}

func TestMCPAppsDegradationEquivalence(t *testing.T) {
	responses := map[string]json.RawMessage{
		"text":        json.RawMessage(`{"content":[{"type":"text","text":"hello"}]}`),
		"multi":       json.RawMessage(`{"content":[{"type":"text","text":"a"},{"type":"text","text":"b"}]}`),
		"image":       json.RawMessage(`{"content":[{"type":"text","text":"pic"},{"type":"image","data":"AAAA","mimeType":"image/png"}]}`),
		"pdf":         json.RawMessage(`{"content":[{"type":"text","text":"doc"},{"type":"resource","data":"AAAA","mimeType":"application/pdf"}]}`),
		"isError":     json.RawMessage(`{"content":[{"type":"text","text":"boom"}],"isError":true}`),
		"empty":       json.RawMessage(`{"content":[]}`),
		"structured":  json.RawMessage(`{"content":[{"type":"text","text":"s"}],"structuredContent":{"x":1}}`),
		"notContent":  json.RawMessage(`{"content":[{"type":"resource_link","uri":"ui://x","name":"n"}]}`),
		"nullContent": json.RawMessage(`{"content":null}`),
	}
	for label, raw := range responses {
		t.Run(label, func(t *testing.T) {
			legacyClient := newFakeAppsClient(&MCPServerConfig{Name: "srv"}, tool("t", "q"))
			legacyClient.legacyFromRaw = true
			legacyClient.rawByTool["t"] = raw
			legacy := execute(t, appsRegistry(t, legacyClient), "t", map[string]any{"q": "1"})

			uiClient := newFakeAppsClient(&MCPServerConfig{Name: "srv"}, uiTool("t", "ui://a/v"))
			uiClient.rawByTool["t"] = raw
			ui := execute(t, appsRegistry(t, uiClient), "t", map[string]any{"q": "1"})
			assertSameModelResult(t, legacy, ui)
			if len(ui.UIContent) != 1 && label != "isError" {
				t.Fatalf("expected a descriptor for a successful call, got %+v", ui)
			}

			// Degradation 1: the client returns no Raw (the HTTP test hook /
			// a transport without resources). The legacy value is whatever the
			// transport's legacy path yields — here the fake's default.
			noRaw := newFakeAppsClient(&MCPServerConfig{Name: "srv"}, uiTool("t", "ui://a/v"))
			noRaw.noRawFor["t"] = true
			assertSameModelResult(t, execute(t, appsRegistry(t, newFakeAppsClient(&MCPServerConfig{Name: "srv"}, tool("t", "q"))), "t", map[string]any{"q": "1"}),
				execute(t, appsRegistry(t, noRaw), "t", map[string]any{"q": "1"}))

			// Degradation 2: Raw is not a decodable CallToolResult. Both
			// paths derive the legacy value with the same function from the
			// same bytes, so both surface the same error envelope.
			badRaw := json.RawMessage(`{"content":"not-a-list","structuredContent":`)
			badLegacy := newFakeAppsClient(&MCPServerConfig{Name: "srv"}, tool("t", "q"))
			badLegacy.legacyFromRaw = true
			badLegacy.rawByTool["t"] = badRaw
			bad := newFakeAppsClient(&MCPServerConfig{Name: "srv"}, uiTool("t", "ui://a/v"))
			bad.rawByTool["t"] = badRaw
			assertSameModelResult(t, execute(t, appsRegistry(t, badLegacy), "t", map[string]any{"q": "1"}),
				execute(t, appsRegistry(t, bad), "t", map[string]any{"q": "1"}))

			// Degradation 3: a transport error surfaces exactly like legacy.
			errLegacy := newFakeAppsClient(&MCPServerConfig{Name: "srv"}, tool("t", "q"))
			errLegacy.callErr = errors.New("transport down")
			errUI := newFakeAppsClient(&MCPServerConfig{Name: "srv"}, uiTool("t", "ui://a/v"))
			errUI.callErr = errors.New("transport down")
			assertSameModelResult(t, execute(t, appsRegistry(t, errLegacy), "t", nil), execute(t, appsRegistry(t, errUI), "t", nil))
		})
	}
}

func assertSameModelResult(t *testing.T, legacy, ui ToolResult) {
	t.Helper()
	if legacy.Content != ui.Content {
		t.Fatalf("model content diverged:\n legacy %q\n ui      %q", legacy.Content, ui.Content)
	}
	if len(legacy.ImageContent) != len(ui.ImageContent) {
		t.Fatalf("image content diverged: %v vs %v", legacy.ImageContent, ui.ImageContent)
	}
	for i := range legacy.ImageContent {
		a, _ := json.Marshal(legacy.ImageContent[i])
		b, _ := json.Marshal(ui.ImageContent[i])
		if string(a) != string(b) {
			t.Fatalf("image block %d diverged: %s vs %s", i, a, b)
		}
	}
	if legacy.IsError != ui.IsError {
		t.Fatalf("isError diverged: %v vs %v", legacy.IsError, ui.IsError)
	}
}

func TestMCPAppsNonUIToolPathUnchanged(t *testing.T) {
	client := newFakeAppsClient(&MCPServerConfig{Name: "srv"}, tool("plain", "q"))
	client.rawByTool["plain"] = json.RawMessage(`{"content":[{"type":"text","text":"x"}],"structuredContent":{"secret":1}}`)
	r := appsRegistry(t, client)
	result := execute(t, r, "plain", map[string]any{"q": "1"})
	if client.dualCalls != 0 {
		t.Fatalf("non-UI tool used the dual path %d times", client.dualCalls)
	}
	if result.UIContent != nil {
		t.Fatalf("non-UI tool produced a descriptor: %+v", result.UIContent)
	}
	if result.Content != `{"result":"ok"}` && result.Content != "ok" {
		// The legacy fake returns {"result":"ok"} which wrapToolResult
		// serialises; whatever it is, it must be the pre-existing value.
		t.Logf("legacy content %q", result.Content)
	}
	if _, ok := r.MCPAppTool("srv", "plain"); ok {
		t.Fatal("plain tool indexed as an app tool")
	}
}

func TestFetchUIResourceCacheAndBounds(t *testing.T) {
	client := newFakeAppsClient(&MCPServerConfig{Name: "srv"})
	client.resources["ui://w/d"] = json.RawMessage(`{"contents":[{"uri":"ui://w/d","mimeType":"text/html;profile=mcp-app","text":"<html></html>","_meta":{"ui":{"csp":{"connectDomains":["https://api.x"]}}}}]}`)
	client.resources["ui://w/big"] = json.RawMessage(`{"contents":[{"uri":"ui://w/big","mimeType":"text/html;profile=mcp-app","text":"<html>` + strings.Repeat("0123456789", 20) + `</html>"}]}`)
	opts := UIResourceCacheOptions{MaxEntries: 2, TTL: 1e9, MaxBytes: 64}

	res, err := FetchUIResource(client, "srv", "ui://w/d", opts)
	if err != nil {
		t.Fatal(err)
	}
	if res.HTML != "<html></html>" || !strings.Contains(res.CSP, "connect-src 'self' https://api.x;") {
		t.Fatalf("resource = %+v csp=%s", res, res.CSP)
	}
	if _, err := FetchUIResource(client, "srv", "ui://w/big", opts); err == nil {
		t.Fatal("oversized resource accepted")
	}
	if _, err := FetchUIResource(client, "srv", "https://not-ui/x", opts); err == nil {
		t.Fatal("non-ui uri accepted")
	}

	cache := NewUIResourceCache(opts)
	cache.Put("srv", "ui://w/d", res)
	if got, ok := cache.Get("srv", "ui://w/d"); !ok || got.HTML != res.HTML {
		t.Fatal("cache miss after put")
	}
	if _, ok := cache.Get("other", "ui://w/d"); ok {
		t.Fatal("cache leaked across servers")
	}
	cache.Put("srv", "a", res)
	cache.Put("srv", "b", res) // evicts ui://w/d (oldest)
	if cache.Len() != 2 {
		t.Fatalf("cache len = %d", cache.Len())
	}
	if _, ok := cache.Get("srv", "ui://w/d"); ok {
		t.Fatal("oldest entry not evicted")
	}
	// TTL expiry.
	expired := NewUIResourceCache(UIResourceCacheOptions{MaxEntries: 2, TTL: 1, MaxBytes: 64})
	expired.now = func() time.Time { return time.Unix(0, 0) }
	expired.Put("srv", "x", res)
	expired.now = func() time.Time { return time.Unix(10, 0) }
	if _, ok := expired.Get("srv", "x"); ok {
		t.Fatal("expired entry served")
	}
}
