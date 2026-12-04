package cli

// MCP cross-check evidence dump: the Go half of the Python-vs-Go double run.
//
// Gated: runs only when MCP_CROSSCHECK_OUT and MCP_CROSSCHECK_SERVERS are set,
// because it spawns the real stdio fixture server. go_hive/scripts/mcp_crosscheck.py
// sets both, runs this test, then diffs the output against the Python-side dump
// produced by go_hive/scripts/mcp_crosscheck_python.py over the same fixture.
//
// Both runtimes take the fixture from their MCP registry; configuration.json
// has no MCP block on either side.

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
	"github.com/shark2202/go_hive/go-hive/internal/tools"
	"github.com/shark2202/go_hive/go-hive/internal/tools/builtin"
)

// crosscheckCanonical renders a value the same way the Python probe's
// canonical() does (sorted keys, compact separators, no HTML escaping) so
// sha256 digests are comparable across the two implementations.
func crosscheckCanonical(value any) string {
	var buf bytes.Buffer
	encoder := json.NewEncoder(&buf)
	encoder.SetEscapeHTML(false)
	if err := encoder.Encode(value); err != nil {
		panic(err)
	}
	return strings.TrimSuffix(buf.String(), "\n")
}

func crosscheckSha256Text(text string) string {
	sum := sha256.Sum256([]byte(text))
	return hex.EncodeToString(sum[:])
}

func crosscheckSha256(value any) string {
	return crosscheckSha256Text(crosscheckCanonical(value))
}

type crosscheckToolRecord struct {
	Name        string         `json:"name"`
	Description string         `json:"description"`
	Parameters  map[string]any `json:"parameters"`
	Sha256      string         `json:"parameters_sha256"`
}

func crosscheckRecordDefs(defs []llm.ToolDef, include func(string) bool) []crosscheckToolRecord {
	out := []crosscheckToolRecord{}
	for _, def := range defs {
		if !include(def.Name) {
			continue
		}
		out = append(out, crosscheckToolRecord{
			Name:        def.Name,
			Description: def.Description,
			Parameters:  def.Parameters,
			Sha256:      crosscheckSha256(def.Parameters),
		})
	}
	return out
}

func crosscheckStatuses(statuses []tools.MCPServerStatus) []map[string]any {
	out := []map[string]any{}
	for _, status := range statuses {
		out = append(out, map[string]any{
			"name":       status.Name,
			"transport":  status.Transport,
			"connected":  status.Connected,
			"tool_count": status.Tools,
			"tool_names": status.ToolNames,
			"namespace":  status.Namespace,
			"error":      status.Error,
		})
	}
	return out
}

// mcpCrosscheckRegistryEntry is the installed.json entry `hive mcp add local`
// writes for the fixture server: connect details live in the manifest.
func mcpCrosscheckRegistryEntry(serverName, command string, args []any, enabled bool) map[string]any {
	return map[string]any{
		"source":    "local",
		"transport": "stdio",
		"mode":      "tools",
		"enabled":   enabled,
		"manifest": map[string]any{
			"transport": map[string]any{"supported": []any{"stdio"}, "default": "stdio"},
			"stdio":     map[string]any{"command": command, "args": args},
		},
	}
}

func mcpCrosscheckRegistryInstalled(t *testing.T, serverName, command string, args []any, enabled bool) string {
	t.Helper()
	payload, err := json.Marshal(map[string]any{
		"servers": map[string]any{serverName: mcpCrosscheckRegistryEntry(serverName, command, args, enabled)},
	})
	if err != nil {
		t.Fatalf("marshal installed.json: %v", err)
	}
	return string(payload)
}

func writeMCPCrosscheckRegistry(t *testing.T, home hivehome.Home, content string) {
	t.Helper()
	registryDir := home.MCPRegistryDir()
	if err := os.MkdirAll(registryDir, 0o700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(registryDir, "installed.json"), []byte(content), 0o600); err != nil {
		t.Fatal(err)
	}
}

// Parity-exempt: this is the Go half of a two-runtime evidence dump; its Python
// half is go_hive/scripts/mcp_crosscheck_python.py and the comparison happens in
// go_hive/scripts/mcp_crosscheck.py, so there is no upstream unit test to mirror.
func TestMCPCrosscheckDump(t *testing.T) {
	outPath := os.Getenv("MCP_CROSSCHECK_OUT")
	serversFile := os.Getenv("MCP_CROSSCHECK_SERVERS")
	if outPath == "" || serversFile == "" {
		t.Skip("set MCP_CROSSCHECK_OUT and MCP_CROSSCHECK_SERVERS to write the Go-side MCP cross-check dump")
	}

	raw, err := os.ReadFile(serversFile)
	if err != nil {
		t.Fatalf("read fixture servers: %v", err)
	}
	var fixture struct {
		Servers []map[string]any `json:"servers"`
	}
	if err := json.Unmarshal(raw, &fixture); err != nil {
		t.Fatalf("parse fixture servers: %v", err)
	}
	if len(fixture.Servers) == 0 {
		t.Fatal("fixture servers file carries no servers")
	}
	entry := fixture.Servers[0]
	serverName, _ := entry["name"].(string)
	if serverName == "" {
		t.Fatal("fixture entry has no name")
	}
	command, _ := entry["command"].(string)
	args, _ := entry["args"].([]any)
	entryCanonical := crosscheckCanonical(entry)

	home := hivehome.Home{Root: t.TempDir()}
	installedPath := filepath.Join(home.MCPRegistryDir(), "installed.json")
	writeMCPCrosscheckRegistry(t, home, mcpCrosscheckRegistryInstalled(t, serverName, command, args, true))

	runner := newMCPRuntime(home, io.Discard)
	if err := runner.Reload(); err != nil {
		t.Fatalf("initial reload: %v", err)
	}
	tools.SetProcessMCP(runner)
	t.Cleanup(func() {
		tools.SetProcessMCP(nil)
		runner.Close()
	})

	root := filepath.Join(home.Root, "session")
	if err := os.MkdirAll(root, 0o755); err != nil {
		t.Fatal(err)
	}
	buildCatalogue := func() *sessionToolCatalogue {
		return newSessionToolCatalogue(root, builtin.New(root), home)
	}
	bareTool := func(remote string) string { return remote }

	initialStatuses := runner.Status()

	catalogue := buildCatalogue()
	defs := catalogue.Defs()
	// GetServerToolNames is the registry's registered set: bare remote names
	// that won first-wins against built-ins. Advertised names shadowed by a
	// built-in (the fixture's read_file) are absent, just like Python.
	registeredSet := catalogue.registry.GetServerToolNames(serverName)
	registeredMCP := make([]string, 0, len(registeredSet))
	for name := range registeredSet {
		registeredMCP = append(registeredMCP, name)
	}
	sort.Strings(registeredMCP)
	registeredNames := map[string]bool{}
	for _, name := range registeredMCP {
		registeredNames[name] = true
	}

	include := func(name string) bool {
		return registeredNames[name] || name == "read_file"
	}
	toolRecords := crosscheckRecordDefs(defs, include)

	calls := map[string]any{}
	ctx := context.Background()
	if content, isError, err := catalogue.Execute(ctx, bareTool("echo_text"), map[string]any{
		"text": "Hello MCP", "count": 2, "mode": "upper",
	}); err != nil {
		t.Fatalf("echo_text execute: %v", err)
	} else {
		calls["echo_text"] = map[string]any{"content": content, "is_error": isError}
	}
	if content, isError, err := catalogue.Execute(ctx, bareTool("read_file"), map[string]any{
		"path": "/tmp/fixture.txt",
	}); err != nil {
		t.Fatalf("read_file execute: %v", err)
	} else {
		calls["read_file"] = map[string]any{"content": content, "is_error": isError}
	}

	barePresence := map[string]bool{}
	for _, name := range []string{"echo_text", "read_file"} {
		barePresence[name] = hasToolDef(defs, name)
	}

	// ── registration source: the registry, not configuration.json ────────
	// A contradictory block (kill switch, namespace, timeout, server
	// overrides) must leave the registry-loaded set untouched.
	deadURL := "http://127.0.0.1:1"
	writeConfiguration(t, home, `{"mcp":{
		"enabled": false,
		"namespace": "mcp",
		"timeout_seconds": 1,
		"servers": {
			"`+serverName+`": {"transport": "http", "url": "`+deadURL+`"},
			"fileonly": {"transport": "http", "url": "`+deadURL+`"}
		}
	}}`)
	if err := runner.Reload(); err != nil {
		t.Fatalf("reload with a contradictory mcp block: %v", err)
	}
	configBlockIgnoredCount := len(runner.Status())
	configBlockIgnoredStatuses := runner.Status()

	// ── registry installed.json enable/disable (the UI path) ─────────────
	if err := os.WriteFile(installedPath, []byte(mcpCrosscheckRegistryInstalled(t, serverName, command, args, true)), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := runner.Reload(); err != nil {
		t.Fatalf("reload with registry server enabled: %v", err)
	}
	registryEnabledStatuses := runner.Status()

	if err := os.WriteFile(installedPath, []byte(mcpCrosscheckRegistryInstalled(t, serverName, command, args, false)), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := runner.Reload(); err != nil {
		t.Fatalf("reload with registry server disabled: %v", err)
	}
	registryDisabledCount := len(runner.Status())

	if err := os.WriteFile(installedPath, []byte(mcpCrosscheckRegistryInstalled(t, serverName, command, args, true)), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := runner.Reload(); err != nil {
		t.Fatalf("reload with registry server re-enabled: %v", err)
	}
	registryReenabledCount := len(runner.Status())

	// ── reload replaces the server set (clearing drops the stale tools) ──
	// Bare-name registration keys tools by the server's remote name, exactly
	// like Python, so the server name cannot distinguish a rename. Clearing
	// the registry must drop the tool; re-adding it must bring it back.
	if err := os.WriteFile(installedPath, []byte(`{"servers":{}}`), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := runner.Reload(); err != nil {
		t.Fatalf("reload after registry clear: %v", err)
	}
	stalePresent := hasToolDef(buildCatalogue().Defs(), bareTool("echo_text"))

	if err := os.WriteFile(installedPath, []byte(mcpCrosscheckRegistryInstalled(t, serverName, command, args, true)), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := runner.Reload(); err != nil {
		t.Fatalf("reload after registry restore: %v", err)
	}
	freshPresent := hasToolDef(buildCatalogue().Defs(), bareTool("echo_text"))

	// ── timeout: HIVE_MCP_CALL_RESULT_TIMEOUT only (env > 240s default) ──
	previousEnv, hadEnv := os.LookupEnv("HIVE_MCP_CALL_RESULT_TIMEOUT")
	t.Cleanup(func() {
		if hadEnv {
			_ = os.Setenv("HIVE_MCP_CALL_RESULT_TIMEOUT", previousEnv)
		} else {
			_ = os.Unsetenv("HIVE_MCP_CALL_RESULT_TIMEOUT")
		}
	})
	_ = os.Unsetenv("HIVE_MCP_CALL_RESULT_TIMEOUT")
	defaultTimeoutSeconds := tools.MCPCallResultTimeout().Seconds()
	if err := os.Setenv("HIVE_MCP_CALL_RESULT_TIMEOUT", "37"); err != nil {
		t.Fatal(err)
	}
	envTimeout := tools.MCPCallResultTimeout().Seconds()

	payload := map[string]any{
		"side":                  "go",
		"go_version":            runtime.Version(),
		"config_file":           serversFile,
		"config_sha256":         crosscheckSha256File(t, serversFile),
		"server_entry":          entry,
		"server_entry_sha256":   entryCanonical,
		"server_name":           serverName,
		"namespace":             "",
		"statuses_on_load":      crosscheckStatuses(initialStatuses),
		"registered_mcp_names":  registeredMCP,
		"tools":                 toolRecords,
		"bare_registered_names": barePresence,
		"calls":                 calls,
		"config_block_ignored": map[string]any{
			"status_count": configBlockIgnoredCount,
			"statuses":     crosscheckStatuses(configBlockIgnoredStatuses),
		},
		"registry_enabled_status": crosscheckStatuses(registryEnabledStatuses),
		"lifecycle": map[string]any{
			"config_block_ignored_status_count": configBlockIgnoredCount,
			"registry_disabled_status_count":    registryDisabledCount,
			"registry_reenabled_status_count":   registryReenabledCount,
			"cleared_stale_tools_present":       stalePresent,
			"restored_new_tools_present":        freshPresent,
		},
		"timeout": map[string]any{
			"default_seconds": defaultTimeoutSeconds,
			"env_seconds":     envTimeout,
			"source":          "HIVE_MCP_CALL_RESULT_TIMEOUT env only; configuration.json is not read",
		},
	}
	encoded, err := json.MarshalIndent(payload, "", "  ")
	if err != nil {
		t.Fatalf("marshal dump: %v", err)
	}
	if err := os.MkdirAll(filepath.Dir(outPath), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(outPath, append(encoded, '\n'), 0o644); err != nil {
		t.Fatalf("write dump: %v", err)
	}
	fmt.Printf("mcp crosscheck dump written: %s (%d MCP tools)\n", outPath, len(registeredMCP))
}

func crosscheckSha256File(t *testing.T, path string) string {
	t.Helper()
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatalf("read %s: %v", path, err)
	}
	sum := sha256.Sum256(raw)
	return hex.EncodeToString(sum[:])
}
