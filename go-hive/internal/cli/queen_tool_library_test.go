package cli

// Tool Library projection tests: the /api/queen/{id}/tools catalog must expose
// the same harness groups the upstream bare registry serves, with the upstream
// group membership, and the lifecycle list with its 16 entries.

import (
	"encoding/json"
	"os"
	"sort"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	hiveserver "github.com/shark2202/go_hive/go-hive/internal/server"
	"github.com/shark2202/go_hive/go-hive/internal/skills"
	"github.com/shark2202/go_hive/go-hive/internal/tools"
)

type fakeToolRegistryCatalog struct {
	catalog map[string][]map[string]any
}

func (f fakeToolRegistryCatalog) GetFullMCPCatalog() map[string][]map[string]any { return f.catalog }

func newTestLibrary(t *testing.T) *QueenToolLibrary {
	t.Helper()
	home := hivehome.Home{Root: t.TempDir()}
	if err := os.MkdirAll(home.Root, 0o755); err != nil {
		t.Fatal(err)
	}
	return NewQueenToolLibrary(home)
}

func catalogNames(t *testing.T, library *QueenToolLibrary, group string) []string {
	t.Helper()
	entries := library.Catalog("queen_growth", nil)[group]
	names := make([]string, 0, len(entries))
	for _, entry := range entries {
		name, _ := entry["name"].(string)
		names = append(names, name)
	}
	sort.Strings(names)
	return names
}

// Parity: framework/server/routes_queen_tools.py::_build_tools_snapshot
func TestQueenToolLibraryProjectsHarnessGroups(t *testing.T) {
	library := newTestLibrary(t)
	catalog := library.Catalog("queen_growth", nil)

	groups := make([]string, 0, len(catalog))
	for group := range catalog {
		groups = append(groups, group)
	}
	sort.Strings(groups)
	wantGroups := []string{"chart-tools", "files-tools", "hive_tools", "terminal-tools"}
	if len(groups) != len(wantGroups) {
		t.Fatalf("groups = %v, want %v", groups, wantGroups)
	}
	for i := range wantGroups {
		if groups[i] != wantGroups[i] {
			t.Fatalf("groups = %v, want %v", groups, wantGroups)
		}
	}

	wantHive := []string{
		"attach_file", "csv_append", "csv_info", "csv_read", "csv_sql", "csv_write",
		"get_account_info", "get_current_time", "image_generate", "pdf_read", "web_scrape",
	}
	if got := catalogNames(t, library, "hive_tools"); !equalStrings(got, wantHive) {
		t.Fatalf("hive_tools = %v, want %v", got, wantHive)
	}
	if got := catalogNames(t, library, "files-tools"); !equalStrings(got, []string{"edit_file", "read_file", "search_files", "write_file"}) {
		t.Fatalf("files-tools = %v", got)
	}
	if got := catalogNames(t, library, "chart-tools"); !equalStrings(got, []string{"chart_render"}) {
		t.Fatalf("chart-tools = %v", got)
	}
	if got := catalogNames(t, library, "terminal-tools"); len(got) != 10 {
		t.Fatalf("terminal-tools = %v, want 10 tools", got)
	}
}

// Parity-exempt: csv_sql is not ported (DuckDB); pins the explicitly marked
// unavailable row instead of a silent omission or a fake implementation.
func TestQueenToolLibraryMarksUnportedCSVSQL(t *testing.T) {
	library := newTestLibrary(t)
	var entry map[string]any
	for _, candidate := range library.Catalog("queen_growth", nil)["hive_tools"] {
		if candidate["name"] == "csv_sql" {
			entry = candidate
		}
	}
	if entry == nil {
		t.Fatal("csv_sql row missing from hive_tools")
	}
	description, _ := entry["description"].(string)
	if !contains(description, "NOT AVAILABLE IN THIS BUILD") {
		t.Fatalf("csv_sql description does not mark the tool unavailable: %q", description)
	}
	schema, _ := entry["input_schema"].(map[string]any)
	properties, _ := schema["properties"].(map[string]any)
	if properties == nil || properties["path"] == nil || properties["query"] == nil {
		t.Fatalf("csv_sql schema = %#v", schema)
	}
}

// Parity: framework/server/routes_queen_tools.py::_render_mcp_servers
func TestQueenToolLibrarySchemaKeepsContextParamAndFloatDefaults(t *testing.T) {
	library := newTestLibrary(t)
	byName := map[string]map[string]any{}
	for _, entry := range library.Catalog("queen_growth", nil)["terminal-tools"] {
		name, _ := entry["name"].(string)
		byName[name] = entry
	}
	exec := byName["terminal_exec"]
	if exec == nil {
		t.Fatal("terminal_exec missing")
	}
	schema, _ := exec["input_schema"].(map[string]any)
	properties, _ := schema["properties"].(map[string]any)
	if _, present := properties["session_cwd"]; !present {
		t.Fatalf("terminal_exec schema is missing the session_cwd context param: %#v", properties)
	}

	var attach map[string]any
	for _, entry := range library.Catalog("queen_growth", nil)["hive_tools"] {
		if entry["name"] == "attach_file" {
			attach = entry
		}
	}
	if attach == nil {
		t.Fatal("attach_file missing")
	}
	attachSchema, _ := attach["input_schema"].(map[string]any)
	attachProps, _ := attachSchema["properties"].(map[string]any)
	maxBytes, _ := attachProps["max_bytes_mb"].(map[string]any)
	// The upstream contract carries 25.0 (a JSON float); the lexical form must
	// survive so the wire JSON stays 25.0, not 25.
	if _, ok := maxBytes["default"].(json.Number); !ok {
		t.Fatalf("max_bytes_mb default type = %T, want json.Number", maxBytes["default"])
	}
	if got := string(maxBytes["default"].(json.Number)); got != "25.0" {
		t.Fatalf("max_bytes_mb default = %s, want 25.0", got)
	}
}

// Parity: framework/tools/queen_lifecycle_tools.py::register_queen_lifecycle_tools
func TestQueenToolLibraryLifecycleHasSixteenEntries(t *testing.T) {
	library := newTestLibrary(t)
	lifecycle := library.Lifecycle("queen_growth", nil)
	names := make([]string, 0, len(lifecycle))
	for _, entry := range lifecycle {
		names = append(names, entry["name"].(string))
	}
	want := []string{
		"get_playbook_status", "get_worker_status", "inject_message", "list_browser_profiles",
		"list_playbook_runs", "list_triggers", "list_worker_questions", "remove_trigger",
		"reply_to_worker", "run_playbook", "run_worker", "set_trigger", "stop_playbook",
		"stop_worker", "update_worker_profile", "write_skill",
	}
	if !equalStrings(names, want) {
		t.Fatalf("lifecycle = %v, want %v", names, want)
	}
	for _, name := range []string{"get_playbook_status", "list_playbook_runs", "stop_playbook"} {
		entry := findLifecycle(lifecycle, name)
		if entry == nil {
			t.Fatalf("%s missing", name)
		}
		// The three standalone playbook-control tools are real definitions now
		// (§14); the Tool Library row carries the registered Python
		// description, not an \"unavailable\" placeholder.
		description, _ := entry["description"].(string)
		if contains(description, "Unavailable") {
			t.Fatalf("%s is still marked unavailable: %q", name, description)
		}
		if !contains(description, "run_id") {
			t.Fatalf("%s description does not document its run_id argument: %q", name, description)
		}
	}
	for _, entry := range lifecycle {
		if entry["editable"] != false {
			t.Fatalf("%s editable = %#v", entry["name"], entry["editable"])
		}
	}
	// write_skill's entry is the real registered def, not a placeholder.
	if entry := findLifecycle(lifecycle, skills.WriteSkillToolName); entry == nil ||
		!contains(entry["description"].(string), "skill") {
		t.Fatalf("write_skill entry = %#v", entry)
	}
}

// Parity: framework/server/routes_queen_tools.py::_catalog_from_live_session
func TestQueenToolLibraryMergesLiveRegistryExtras(t *testing.T) {
	library := newTestLibrary(t)
	live := map[string][]map[string]any{
		"browser": {
			{"name": "browser_setup", "description": "setup", "input_schema": map[string]any{"type": "object", "properties": map[string]any{}, "required": []any{}}},
			{"name": "browser_navigate", "description": "legacy navigate", "input_schema": map[string]any{}},
		},
		"hive_tools": {
			{"name": "read_file", "description": "duplicate", "input_schema": map[string]any{}},
			{"name": "excel_read", "description": "excel", "input_schema": map[string]any{}},
			{"name": "attach_file", "description": "duplicate", "input_schema": map[string]any{}},
		},
		"memory-tools": {
			{"name": "search_messages", "description": "recall", "input_schema": map[string]any{"type": "object", "properties": map[string]any{}}},
		},
	}
	session := &hiveserver.Session{QueenToolRegistry: fakeToolRegistryCatalog{catalog: live}}
	catalog := library.Catalog("queen_growth", session)

	groups := make([]string, 0, len(catalog))
	for group := range catalog {
		groups = append(groups, group)
	}
	sort.Strings(groups)
	wantGroups := []string{"browser", "chart-tools", "files-tools", "hive_tools", "memory-tools", "terminal-tools"}
	if !equalStrings(groups, wantGroups) {
		t.Fatalf("groups = %v, want %v", groups, wantGroups)
	}

	// The four boot groups keep their projection membership: the live
	// registry's duplicate read_file/edit_file and excel_* rows stay out.
	wantHive := []string{
		"attach_file", "csv_append", "csv_info", "csv_read", "csv_sql", "csv_write",
		"get_account_info", "get_current_time", "image_generate", "pdf_read", "web_scrape",
	}
	if got := catalogEntryNames(catalog["hive_tools"]); !equalStrings(got, wantHive) {
		t.Fatalf("hive_tools = %v, want %v", got, wantHive)
	}
	if got := catalogEntryNames(catalog["browser"]); !equalStrings(got, []string{"browser_setup"}) {
		t.Fatalf("browser = %v, want only browser_setup", got)
	}
	if got := catalogEntryNames(catalog["memory-tools"]); !equalStrings(got, []string{"search_messages"}) {
		t.Fatalf("memory-tools = %v", got)
	}

	entry := findCatalogEntry(catalog["browser"], "browser_setup")
	schema, _ := entry["input_schema"].(map[string]any)
	if schema["type"] != "object" || schema["additionalProperties"] != false {
		t.Fatalf("browser_setup schema = %#v", schema)
	}
	if _, present := schema["required"]; present {
		t.Fatalf("browser_setup schema must omit empty required: %#v", schema)
	}
	if properties, _ := schema["properties"].(map[string]any); len(properties) != 0 {
		t.Fatalf("browser_setup properties = %#v, want none", properties)
	}

	// Boot schema projection survives a live session: session_cwd is still
	// present, and Python's omitted required key is not reintroduced.
	exec := findCatalogEntry(catalog["terminal-tools"], "terminal_exec")
	execSchema, _ := exec["input_schema"].(map[string]any)
	execProps, _ := execSchema["properties"].(map[string]any)
	if _, present := execProps["session_cwd"]; !present {
		t.Fatalf("terminal_exec lost session_cwd under a live session: %#v", execProps)
	}
	account := findCatalogEntry(catalog["hive_tools"], "get_account_info")
	accountSchema, _ := account["input_schema"].(map[string]any)
	if _, present := accountSchema["required"]; present {
		t.Fatalf("get_account_info schema must omit empty required: %#v", accountSchema)
	}
}

// Parity: framework/server/routes_queen_tools.py::_render_mcp_servers
func TestQueenToolLibraryServesContractDescriptions(t *testing.T) {
	library := newTestLibrary(t)
	entry := findCatalogEntry(library.Catalog("queen_growth", nil)["hive_tools"], "csv_read")
	description, _ := entry["description"].(string)
	want, ok := toolContractRawDescription("csv_read")
	if !ok {
		t.Fatal("csv_read missing from the contract manifest")
	}
	if description != want {
		t.Fatalf("csv_read description = %q, want %q", description, want)
	}
}

type fakeLivePhaseState struct {
	current []tools.Tool
}

func (f fakeLivePhaseState) GetCurrentTools() []tools.Tool { return f.current }

// Parity: framework/server/routes_queen_tools.py::_lifecycle_entries
func TestQueenToolLibraryLifecycleUsesLivePhaseTools(t *testing.T) {
	library := newTestLibrary(t)
	session := &hiveserver.Session{PhaseState: fakeLivePhaseState{current: []tools.Tool{
		{Name: "search_tools", Description: "search the tool registry"},
		{Name: "terminal_exec", Description: "run a command"},
		{Name: "attach_file", Description: "attach a file"},
		{Name: "ask_user", Description: "ask the user"},
	}}}
	lifecycle := library.Lifecycle("queen_growth", session)
	if len(lifecycle) != 1 || lifecycle[0]["name"] != "search_tools" {
		t.Fatalf("lifecycle = %#v, want only search_tools", lifecycle)
	}
	if lifecycle[0]["description"] != "search the tool registry" || lifecycle[0]["editable"] != false {
		t.Fatalf("lifecycle entry = %#v", lifecycle[0])
	}
}

func findCatalogEntry(entries []map[string]any, name string) map[string]any {
	for _, entry := range entries {
		if entry["name"] == name {
			return entry
		}
	}
	return map[string]any{}
}

func catalogEntryNames(entries []map[string]any) []string {
	names := make([]string, 0, len(entries))
	for _, entry := range entries {
		name, _ := entry["name"].(string)
		names = append(names, name)
	}
	sort.Strings(names)
	return names
}

func equalStrings(left, right []string) bool {
	if len(left) != len(right) {
		return false
	}
	for i := range left {
		if left[i] != right[i] {
			return false
		}
	}
	return true
}

func contains(haystack, needle string) bool {
	return strings.Contains(haystack, needle)
}

func findLifecycle(entries []map[string]any, name string) map[string]any {
	for _, entry := range entries {
		if entry["name"] == name {
			return entry
		}
	}
	return nil
}
