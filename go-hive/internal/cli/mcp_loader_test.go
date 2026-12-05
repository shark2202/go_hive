package cli

// MCP loading is a serve-side capability: these tests drive the real loader (a
// fake MCP server over the HTTP transport) and the real session catalogue, so
// what they prove is the production path — registry read, tools/list fetch,
// bare-name registration, and a tool call that reaches the server.
//
// configuration.json has no MCP block: the registry is the only server source,
// matching the Python reference.

import (
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync"
	"testing"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
	"github.com/shark2202/go_hive/go-hive/internal/tools"
	"github.com/shark2202/go_hive/go-hive/internal/tools/builtin"
)

// fakeMCPServer answers the JSON-RPC subset the HTTP client speaks
// (tools/list, tools/call, ping) and records what it was asked to run.
type fakeMCPServer struct {
	server *httptest.Server
	tools  []string

	mu        sync.Mutex
	listCalls int
	calls     []string
	args      []map[string]any
}

func newFakeMCPServer(t *testing.T, toolNames ...string) *fakeMCPServer {
	t.Helper()
	fake := &fakeMCPServer{tools: toolNames}
	mux := http.NewServeMux()
	mux.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"status":"ok"}`))
	})
	mux.HandleFunc("/mcp/v1", fake.handle)
	fake.server = httptest.NewServer(mux)
	t.Cleanup(fake.server.Close)
	return fake
}

func (f *fakeMCPServer) handle(w http.ResponseWriter, r *http.Request) {
	var body map[string]any
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
		http.Error(w, "bad json", http.StatusBadRequest)
		return
	}
	method, _ := body["method"].(string)
	reply := map[string]any{"jsonrpc": "2.0", "id": body["id"]}
	switch method {
	case "tools/list":
		f.mu.Lock()
		f.listCalls++
		f.mu.Unlock()
		entries := make([]any, 0, len(f.tools))
		for _, name := range f.tools {
			entries = append(entries, map[string]any{
				"name":        name,
				"description": name + " tool",
				"inputSchema": map[string]any{
					"type":       "object",
					"properties": map[string]any{"text": map[string]any{"type": "string"}},
				},
			})
		}
		reply["result"] = map[string]any{"tools": entries}
	case "tools/call":
		params, _ := body["params"].(map[string]any)
		name, _ := params["name"].(string)
		args, _ := params["arguments"].(map[string]any)
		f.mu.Lock()
		f.calls = append(f.calls, name)
		f.args = append(f.args, args)
		f.mu.Unlock()
		reply["result"] = map[string]any{
			"content": []any{map[string]any{"type": "text", "text": "pong:" + name}},
		}
	case "ping":
		reply["result"] = map[string]any{}
	default:
		reply["error"] = map[string]any{"code": -32601, "message": "unknown method " + method}
	}
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(reply)
}

func (f *fakeMCPServer) callNames() []string {
	f.mu.Lock()
	defer f.mu.Unlock()
	return append([]string(nil), f.calls...)
}

func (f *fakeMCPServer) firstArgs() map[string]any {
	f.mu.Lock()
	defer f.mu.Unlock()
	if len(f.args) == 0 {
		return nil
	}
	return f.args[0]
}

func writeConfiguration(t *testing.T, home hivehome.Home, content string) {
	t.Helper()
	if err := os.MkdirAll(home.Root, 0o755); err != nil {
		t.Fatalf("mkdir home: %v", err)
	}
	if err := os.WriteFile(home.ConfigurationFile(), []byte(content), 0o644); err != nil {
		t.Fatalf("write configuration.json: %v", err)
	}
}

// writeInstalledServers persists the registry state `hive mcp` and the
// dashboard write. The loader must take every server from here.
func writeInstalledServers(t *testing.T, home hivehome.Home, servers map[string]any) {
	t.Helper()
	dir := home.MCPRegistryDir()
	if err := os.MkdirAll(dir, 0o700); err != nil {
		t.Fatalf("mkdir registry: %v", err)
	}
	payload, err := json.Marshal(map[string]any{"servers": servers})
	if err != nil {
		t.Fatalf("marshal installed.json: %v", err)
	}
	if err := os.WriteFile(filepath.Join(dir, "installed.json"), payload, 0o600); err != nil {
		t.Fatalf("write installed.json: %v", err)
	}
}

// httpServerEntry is the registry entry shape `hive mcp add local --transport
// http --url ...` stores: the connect details live in the manifest.
func httpServerEntry(url string, enabled bool) map[string]any {
	return map[string]any{
		"source":    "local",
		"transport": "http",
		"mode":      "tools",
		"enabled":   enabled,
		"manifest": map[string]any{
			"transport": map[string]any{"supported": []any{"http"}, "default": "http"},
			"http":      map[string]any{"url": url},
		},
	}
}

func hasToolDef(defs []llm.ToolDef, name string) bool {
	for _, def := range defs {
		if def.Name == name {
			return true
		}
	}
	return false
}

// attachFakeRuntime loads MCP for the test home and installs it as the process
// loader for the duration of the test.
func attachFakeRuntime(t *testing.T, home hivehome.Home) *mcpRuntime {
	t.Helper()
	runtime := newMCPRuntime(home, io.Discard)
	if err := runtime.Reload(); err != nil {
		t.Fatalf("Reload: %v", err)
	}
	t.Cleanup(runtime.Close)
	tools.SetProcessMCP(runtime)
	t.Cleanup(func() { tools.SetProcessMCP(nil) })
	return runtime
}

// Parity-exempt: MCP tool loading into a session catalogue is a Go-side
// capability (upstream registers server tools through its own loader); the
// fake server replaces the subprocess upstream tests spawn.
func TestMCPRuntimeLoadsToolsIntoSessionCatalogue(t *testing.T) {
	server := newFakeMCPServer(t, "echo", "add", "x-y", "x_y")
	home := hivehome.Home{Root: t.TempDir()}
	writeInstalledServers(t, home, map[string]any{"demo": httpServerEntry(server.server.URL, true)})

	runtime := attachFakeRuntime(t, home)
	statuses := runtime.Status()
	if len(statuses) != 1 || statuses[0].Name != "demo" || !statuses[0].Connected || statuses[0].Tools != 4 {
		t.Fatalf("statuses = %+v", statuses)
	}
	if statuses[0].Namespace != "" {
		t.Fatalf("status namespace = %q, want empty (bare registration)", statuses[0].Namespace)
	}

	root := filepath.Join(home.Root, "session")
	if err := os.MkdirAll(root, 0o755); err != nil {
		t.Fatal(err)
	}
	catalogue := newSessionToolCatalogue(root, builtin.New(root), home)
	defs := catalogue.Defs()
	for _, want := range []string{"echo", "add", "x-y", "x_y"} {
		if !hasToolDef(defs, want) {
			t.Fatalf("bare MCP tool %q missing from the session catalogue", want)
		}
	}
	if hasToolDef(defs, "mcp__demo__echo") {
		t.Fatal("registry-loaded server tool was prefixed in the catalogue")
	}

	for _, name := range []string{"echo", "x-y", "x_y"} {
		content, isError, err := catalogue.Execute(context.Background(), name, map[string]any{"text": "hi"})
		if err != nil || isError {
			t.Fatalf("execute %q = %q, isError=%v, err=%v", name, content, isError, err)
		}
		if content != "pong:"+name {
			t.Fatalf("execute %q content = %q", name, content)
		}
	}
	if calls := server.callNames(); len(calls) != 3 || calls[0] != "echo" || calls[1] != "x-y" || calls[2] != "x_y" {
		t.Fatalf("server calls = %v (want the remote names verbatim)", calls)
	}
	if args := server.firstArgs(); args["text"] != "hi" {
		t.Fatalf("server args = %v", args)
	}
}

// TestMCPConfigurationBlockIsIgnored pins the upstream-shaped behavior: Python
// never reads an `mcp` block from configuration.json, so neither does Go. The
// block cannot disable the registry, cannot rename tools with a namespace,
// cannot pin a timeout, and cannot inject or shadow servers.
//
// Parity: core/framework/loader/mcp_registry.py + tool_registry.py — servers
// come from the registry / mcp_registry.json / mcp_servers.json only.
func TestMCPConfigurationBlockIsIgnored(t *testing.T) {
	live := newFakeMCPServer(t, "echo")
	dead := httptest.NewServer(http.HandlerFunc(func(http.ResponseWriter, *http.Request) {}))
	deadURL := dead.URL
	dead.Close()

	home := hivehome.Home{Root: t.TempDir()}
	writeInstalledServers(t, home, map[string]any{"demo": httpServerEntry(live.server.URL, true)})
	// Every Go-only switch is present and contradicts the registry.
	writeConfiguration(t, home, `{"mcp":{
		"enabled": false,
		"namespace": "mcp",
		"timeout_seconds": 1,
		"servers": {
			"demo": {"transport": "http", "url": "`+deadURL+`"},
			"fileonly": {"transport": "http", "url": "`+deadURL+`"}
		}
	}}`)

	t.Setenv("HIVE_MCP_CALL_RESULT_TIMEOUT", "   ")
	runtime := attachFakeRuntime(t, home)
	statuses := runtime.Status()
	if len(statuses) != 1 || statuses[0].Name != "demo" || !statuses[0].Connected {
		t.Fatalf("configuration.json mcp block changed the load set: %+v", statuses)
	}
	if statuses[0].Namespace != "" {
		t.Fatalf("configuration.json namespace leaked into the status: %+v", statuses[0])
	}
	if got := tools.MCPCallResultTimeout(); got != 240*time.Second {
		t.Fatalf("configuration.json timeout applied: %s, want the 240s default", got)
	}

	root := filepath.Join(home.Root, "session")
	if err := os.MkdirAll(root, 0o755); err != nil {
		t.Fatal(err)
	}
	defs := newSessionToolCatalogue(root, builtin.New(root), home).Defs()
	if !hasToolDef(defs, "echo") {
		t.Fatalf("registry tool missing after a contradictory mcp block: %+v", defs)
	}
	if hasToolDef(defs, "mcp__demo__echo") || hasToolDef(defs, "fileonly") {
		t.Fatalf("configuration.json block influenced registration: %+v", defs)
	}
}

// Parity-exempt: the colony worker tool pool is the same catalogue the queen
// uses (framework/host/colony_runtime.py resolves it at spawn); this pins that
// a registry MCP tool is selectable there too.
func TestMCPRuntimeReachesColonyWorkerPool(t *testing.T) {
	server := newFakeMCPServer(t, "echo")
	home := hivehome.Home{Root: t.TempDir()}
	writeInstalledServers(t, home, map[string]any{"demo": httpServerEntry(server.server.URL, true)})
	attachFakeRuntime(t, home)

	colonyPath := filepath.Join(home.Root, "colonies", "c1")
	if err := os.MkdirAll(colonyPath, 0o755); err != nil {
		t.Fatal(err)
	}
	base, declared, execute := colonyWorkerToolSurface(colonyPath, builtin.New(colonyPath), home)
	if !hasToolDef(declared, "echo") {
		t.Fatalf("worker tool pool has no bare MCP tool")
	}
	// The real loader reports remote names in Status().ToolNames; promotion
	// must land the same bare name in the worker base surface.
	merged := withMCPWorkerTools(base, declared)
	if !hasToolDef(merged, "echo") {
		t.Fatalf("MCP tool did not reach the worker base surface: %+v", merged)
	}
	if hasToolDef(base, "echo") {
		t.Fatal("worker base surface already had the MCP tool before promotion")
	}
	result, err := execute(agentloop.ToolCallRequest{Name: "echo", Input: map[string]any{}})
	if err != nil || result.Content != "pong:echo" {
		t.Fatalf("worker tool result = %+v, err = %v", result, err)
	}
}

// Parity-exempt: degradation policy for an unreachable server is a serve-side
// decision (upstream's loader logs and continues in-process).
func TestMCPRuntimeDegradesWhenServerUnreachable(t *testing.T) {
	good := newFakeMCPServer(t, "echo")
	dead := httptest.NewServer(http.HandlerFunc(func(http.ResponseWriter, *http.Request) {}))
	deadURL := dead.URL
	dead.Close()

	home := hivehome.Home{Root: t.TempDir()}
	writeInstalledServers(t, home, map[string]any{
		"demo":   httpServerEntry(good.server.URL, true),
		"broken": httpServerEntry(deadURL, true),
	})

	runtime := attachFakeRuntime(t, home)
	statuses := runtime.Status()
	if len(statuses) != 2 {
		t.Fatalf("statuses = %+v", statuses)
	}
	byName := map[string]tools.MCPServerStatus{}
	for _, status := range statuses {
		byName[status.Name] = status
	}
	if !byName["demo"].Connected || byName["demo"].Tools != 1 {
		t.Fatalf("demo status = %+v", byName["demo"])
	}
	if byName["broken"].Connected || byName["broken"].Error == "" {
		t.Fatalf("broken status = %+v", byName["broken"])
	}

	// The reachable server still loads and runs; the unreachable one costs
	// nothing beyond its status entry.
	root := filepath.Join(home.Root, "session")
	if err := os.MkdirAll(root, 0o755); err != nil {
		t.Fatal(err)
	}
	catalogue := newSessionToolCatalogue(root, builtin.New(root), home)
	echoCount := 0
	for _, def := range catalogue.Defs() {
		if def.Name == "echo" {
			echoCount++
		}
	}
	if echoCount != 1 {
		t.Fatalf("reachable server's bare tool loaded %d time(s), want 1", echoCount)
	}
	if content, isError, err := catalogue.Execute(context.Background(), "echo", nil); err != nil || isError || content != "pong:echo" {
		t.Fatalf("reachable tool execute = %q, isError=%v, err=%v", content, isError, err)
	}
}

// Parity-exempt: the registry is the Go port's config path for servers added
// from the dashboard or `hive mcp`; upstream keeps them in the same registry
// state. configuration.json overrides are not read.
func TestRegistryMCPSpecsReadsRegistryOnly(t *testing.T) {
	home := hivehome.Home{Root: t.TempDir()}
	writeInstalledServers(t, home, map[string]any{
		"stdio_srv": map[string]any{
			"source": "local", "transport": "stdio", "mode": "tools", "enabled": true,
			"manifest": map[string]any{
				"transport": map[string]any{"supported": []any{"stdio"}, "default": "stdio"},
				"stdio":     map[string]any{"command": "uvx", "args": []any{"srv"}, "env": map[string]any{"TOKEN": "x"}},
			},
		},
		"off_srv": map[string]any{
			"source": "local", "transport": "stdio", "mode": "tools", "enabled": false,
			"manifest": map[string]any{"stdio": map[string]any{"command": "never"}},
		},
		"cli_srv": map[string]any{
			"source": "local", "transport": "stdio", "mode": "cli", "enabled": true,
			"manifest": map[string]any{"stdio": map[string]any{"command": "cli"}},
		},
	})

	specs := registryMCPSpecs(home)
	if len(specs) != 1 {
		t.Fatalf("specs = %+v", specs)
	}
	spec := specs[0]
	if spec.Name != "stdio_srv" || spec.Transport != "stdio" || spec.Command != "uvx" || spec.Env["TOKEN"] != "x" {
		t.Fatalf("spec = %+v", spec)
	}

	// A configuration.json block cannot shadow, add or drop a registry entry.
	writeConfiguration(t, home, `{"mcp":{"servers":{
		"stdio_srv":{"transport":"http","url":"http://127.0.0.1:9","enabled":false},
		"fileonly":{"transport":"http","url":"http://127.0.0.1:10"}
	}}}`)
	after := registryMCPSpecs(home)
	if len(after) != 1 || after[0].Name != "stdio_srv" || after[0].Transport != "stdio" || after[0].Command != "uvx" {
		t.Fatalf("configuration.json changed registry specs: %+v", after)
	}
}

// Parity-exempt: the lifecycle seam (attach at construction, attach on reload,
// detach on shutdown) is Go-side wiring with no upstream counterpart.
func TestMCPRuntimeReloadReachesNewCatalogues(t *testing.T) {
	first := newFakeMCPServer(t, "echo")
	second := newFakeMCPServer(t, "ping")
	home := hivehome.Home{Root: t.TempDir()}
	writeInstalledServers(t, home, map[string]any{"demo": httpServerEntry(first.server.URL, true)})

	runtime := attachFakeRuntime(t, home)
	root := filepath.Join(home.Root, "session")
	if err := os.MkdirAll(root, 0o755); err != nil {
		t.Fatal(err)
	}
	before := newSessionToolCatalogue(root, builtin.New(root), home)
	if !hasToolDef(before.Defs(), "echo") {
		t.Fatal("initial catalogue lacks the bare MCP tool")
	}

	writeInstalledServers(t, home, map[string]any{"other": httpServerEntry(second.server.URL, true)})
	if err := runtime.Reload(); err != nil {
		t.Fatalf("Reload: %v", err)
	}
	after := newSessionToolCatalogue(root, builtin.New(root), home)
	if !hasToolDef(after.Defs(), "ping") {
		t.Fatalf("reloaded server missing from a new catalogue")
	}
	if hasToolDef(after.Defs(), "echo") {
		t.Fatal("removed server still registered in a new catalogue")
	}

	// configuration.json mcp.enabled:false is not a kill switch; the registry
	// remains authoritative and the server stays loaded.
	writeConfiguration(t, home, `{"mcp":{"enabled":false}}`)
	if err := runtime.Reload(); err != nil {
		t.Fatalf("Reload(contradictory config): %v", err)
	}
	if statuses := runtime.Status(); len(statuses) != 1 || statuses[0].Name != "other" {
		t.Fatalf("configuration.json disabled the registry: %+v", statuses)
	}
	if !hasToolDef(newSessionToolCatalogue(root, builtin.New(root), home).Defs(), "ping") {
		t.Fatal("mcp.enabled:false dropped a registry server from a new catalogue")
	}
}

// fakeStatusAttacher supplies a status snapshot only; withMCPWorkerTools reads
// no more than that.
type fakeStatusAttacher struct {
	statuses []tools.MCPServerStatus
}

func (f *fakeStatusAttacher) Attach(*tools.ToolRegistry) []tools.ServerResolution {
	return nil
}
func (f *fakeStatusAttacher) Reload() error { return nil }
func (f *fakeStatusAttacher) Status() []tools.MCPServerStatus {
	return append([]tools.MCPServerStatus(nil), f.statuses...)
}
func (f *fakeStatusAttacher) Generation() int64 { return 1 }

// Parity-exempt: promoting loaded MCP tools into the colony worker base surface
// is Go-side (upstream's spawn_tools already list them).
//
// Status.ToolNames carries the names the SERVER advertises (the real loader
// fills it from tools/list), while session/worker defs carry registry keys. The
// production loader registers bare names; the fixture also exercises the
// optional tools-layer namespace mapping so that capability is not lost.
func TestWithMCPWorkerToolsPromotesLoadedTools(t *testing.T) {
	tools.SetProcessMCP(&fakeStatusAttacher{statuses: []tools.MCPServerStatus{
		{Name: "demo", Connected: true, Namespace: "mcp", ToolNames: []string{"echo"}},
		{Name: "flat", Connected: true, ToolNames: []string{"flat_ping"}},
		{Name: "broken", Connected: false, ToolNames: []string{"nope"}},
		{Name: "custom", Connected: true, Namespace: "remote", ToolNames: []string{"ping"}},
	}})
	t.Cleanup(func() { tools.SetProcessMCP(nil) })

	base := []llm.ToolDef{{Name: "read_file"}, {Name: "mcp__demo__echo"}, {Name: "flat_ping"}}
	declared := []llm.ToolDef{
		{Name: "read_file"},
		{Name: "mcp__demo__echo"},
		{Name: "mcp__broken__nope"},
		{Name: "remote__custom__ping"},
		{Name: "flat_ping"},
		{Name: "integration_tool"},
	}
	merged := withMCPWorkerTools(base, declared)
	names := map[string]bool{}
	for _, def := range merged {
		names[def.Name] = true
	}
	if !names["read_file"] || !names["mcp__demo__echo"] || !names["flat_ping"] || !names["remote__custom__ping"] {
		t.Fatalf("loaded MCP tool missing from the worker base surface: %v", merged)
	}
	if len(merged) != 4 {
		t.Fatalf("merged = %v", merged)
	}
	if names["mcp__broken__nope"] || names["integration_tool"] {
		t.Fatalf("unloaded or unrelated tool promoted: %v", merged)
	}

	tools.SetProcessMCP(nil)
	if got := withMCPWorkerTools([]llm.ToolDef{{Name: "read_file"}}, declared); len(got) != 1 {
		t.Fatalf("without a loader the base changed: %v", got)
	}
}
