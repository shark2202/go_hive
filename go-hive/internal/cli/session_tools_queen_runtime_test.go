package cli

// Tests for the queen runtime projection served by
// GET /api/sessions/{id}/colony/tools.

import (
	"encoding/json"
	"os"
	"sort"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	hiveserver "github.com/shark2202/go_hive/go-hive/internal/server"
	"github.com/shark2202/go_hive/go-hive/internal/tools"
	"github.com/shark2202/go_hive/go-hive/internal/tools/builtin"
)

// queenRuntimeTestCatalogue builds the catalogue a queen chat session gets in
// a fresh home: the session catalogue plus the session-bound lifecycle tools
// the loader enables after construction.
func queenRuntimeTestCatalogue(t *testing.T) *sessionToolCatalogue {
	t.Helper()
	root := testTempDir(t)
	home := hivehome.Home{Root: root}
	catalogue := newSessionToolCatalogue(root, builtin.New(root), home)
	enableQueenLifecycleTools(catalogue, &hiveserver.Session{}, home)
	return catalogue
}

func queenRuntimeToolNames(toolsOut []hiveserver.ColonyTool) []string {
	names := make([]string, 0, len(toolsOut))
	for _, tool := range toolsOut {
		names = append(names, tool.Name)
	}
	sort.Strings(names)
	return names
}

// Parity: framework/server/routes_colony_workers.py::handle_list_colony_tools
// (the reference queen runtime's 53-name surface; csv_sql is the one unported
// DuckDB action, so this build serves the other 52).
func TestQueenRuntimeToolsMatchesPythonReferenceSurface(t *testing.T) {
	if len(queenRuntimeMCPToolNames) != 28 {
		t.Fatalf("reference MCP membership = %d names, want 28", len(queenRuntimeMCPToolNames))
	}
	if len(queenRuntimeLocalToolNames) != 25 {
		t.Fatalf("reference local membership = %d names, want 25", len(queenRuntimeLocalToolNames))
	}
	reference := append(append([]string{}, queenRuntimeMCPToolNames...), queenRuntimeLocalToolNames...)
	if len(reference) != 53 {
		t.Fatalf("reference queen runtime = %d names, want the observed Python 53", len(reference))
	}
	hasCSVSQL := false
	for _, name := range queenRuntimeMCPToolNames {
		if name == "csv_sql" {
			hasCSVSQL = true
		}
	}
	if !hasCSVSQL {
		t.Fatal("csv_sql must stay in the reference membership so its absence is an explicit blocker")
	}

	catalogue := queenRuntimeTestCatalogue(t)
	toolsOut, _ := catalogue.QueenRuntimeTools()
	got := queenRuntimeToolNames(toolsOut)

	want := make([]string, 0, 52)
	for _, name := range queenRuntimeMCPToolNames {
		if name == "csv_sql" {
			// csv_sql is catalog-only upstream (DuckDB-backed) and is not
			// registered by this build; the projection must not invent it.
			continue
		}
		want = append(want, name)
	}
	want = append(want, queenRuntimeLocalToolNames...)
	sort.Strings(want)

	if len(got) != 52 {
		t.Fatalf("runtime tool count = %d, want 52 (28 reference MCP - csv_sql + 25 local)", len(got))
	}
	if len(got) != len(want) {
		t.Fatalf("runtime tool count = %d, want %d\n got: %v\nwant: %v", len(got), len(want), got, want)
	}
	for index := range want {
		if got[index] != want[index] {
			t.Fatalf("runtime tools differ at %d: got %q, want %q\n got: %v\nwant: %v", index, got[index], want[index], got, want)
		}
	}

	present := map[string]struct{}{}
	for _, name := range got {
		present[name] = struct{}{}
	}
	if _, ok := present["csv_sql"]; ok {
		t.Fatal("csv_sql must stay unadvertised: this build does not execute the DuckDB action")
	}
	// Catalogue-only Go extensions and direct integrations are not part of the
	// queen runtime upstream; the projection must not leak them.
	for _, name := range []string{
		"browser_activate_tab",
		"excel_read",
		"get_worker_health_summary",
		"list_queens",
		"message_queen",
		"search_timeline",
		"slack_post",
		"postgres_query",
	} {
		if _, ok := present[name]; ok {
			t.Fatalf("%s leaked into the queen runtime surface", name)
		}
	}
	// search_tools is loop-owned (never registered) but is part of the
	// upstream runtime list.
	if _, ok := present["search_tools"]; !ok {
		t.Fatal("search_tools missing from the queen runtime surface")
	}
}

// Parity-exempt: freezes the Python reference MCP catalog membership this
// route serves onto go_hive/contracts/tool-definitions.json; no upstream test
// reads the Go list.
func TestQueenRuntimeMCPMembershipMatchesFrozenContract(t *testing.T) {
	raw, err := os.ReadFile(contractPath())
	if err != nil {
		t.Skipf("contract manifest not present (%v)", err)
	}
	var doc struct {
		Tools []struct {
			Name        string `json:"name"`
			LayerDetail map[string]struct {
				Server string `json:"server"`
			} `json:"layer_detail"`
		} `json:"tools"`
	}
	if err := json.Unmarshal(raw, &doc); err != nil {
		t.Fatalf("contract manifest unreadable: %v", err)
	}
	contractMCP := map[string]struct{}{}
	for _, tool := range doc.Tools {
		if detail, ok := tool.LayerDetail["mcp_catalog"]; ok && detail.Server != "" {
			contractMCP[tool.Name] = struct{}{}
		}
	}
	// browser_setup and search_messages are the browser/memory server members
	// the frozen contract records under the llm_request layer rather than the
	// MCP catalog pass.
	contractMCP["browser_setup"] = struct{}{}
	contractMCP["search_messages"] = struct{}{}

	if len(contractMCP) != 28 {
		t.Fatalf("contract MCP membership = %d names, want 28", len(contractMCP))
	}
	got := map[string]struct{}{}
	for _, name := range queenRuntimeMCPToolNames {
		got[name] = struct{}{}
	}
	if len(got) != len(contractMCP) {
		t.Fatalf("runtime MCP membership = %d names, contract has %d", len(got), len(contractMCP))
	}
	for name := range contractMCP {
		if _, ok := got[name]; !ok {
			t.Fatalf("%s is in the frozen Python MCP catalog but missing from the runtime membership", name)
		}
	}
}

// Parity: framework/loader/tool_registry.py::_build_mcp_admission_gate — a
// credentialed MCP tool is admitted only while its provider has a live
// account.
func TestQueenRuntimeToolsCredentialGatesMCPCatalog(t *testing.T) {
	t.Cleanup(func() { tools.SetMCPGateCredSnapshotProvider(nil) })

	catalogue := queenRuntimeTestCatalogue(t)
	tools.SetMCPGateCredSnapshotProvider(func() (map[string]string, []string) {
		return map[string]string{"pdf_read": "google_drive"}, nil
	})

	dropped, providers := catalogue.QueenRuntimeTools()
	if providers["pdf_read"] != "google_drive" {
		t.Fatalf("provider map pdf_read = %q, want google_drive", providers["pdf_read"])
	}
	for _, tool := range dropped {
		if tool.Name == "pdf_read" {
			t.Fatal("pdf_read must be dropped while google_drive has no live account")
		}
	}

	tools.SetMCPGateCredSnapshotProvider(func() (map[string]string, []string) {
		return map[string]string{"pdf_read": "google_drive"}, []string{"google_drive"}
	})
	admitted, _ := catalogue.QueenRuntimeTools()
	found := false
	for _, tool := range admitted {
		if tool.Name == "pdf_read" {
			found = true
			break
		}
	}
	if !found {
		t.Fatal("pdf_read must be admitted once google_drive has a live account")
	}
	if len(admitted) != 52 {
		t.Fatalf("admitted count = %d, want 52", len(admitted))
	}
}
