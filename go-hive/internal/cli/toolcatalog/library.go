package toolcatalog

// Tool Library projection for GET /api/queen/{id}/tools.
//
// The route's catalog comes from the same in-process harness catalogue the
// queen's chat session is built from (session_tools.go): terminal-tools,
// files-tools, chart-tools and hive_tools. Upstream serves those groups from a
// bare registry when no queen session is live, so this projection is built once
// at boot and reused until a live session's registry supersedes it.
//
// Two presentation rules mirror the upstream Tool Library:
//
//   - the tool schema is the tool's contract surface, not the model-visible
//     one: CONTEXT_PARAMS (session_cwd) stay in the schema the API returns,
//     exactly as upstream's catalog entries do;
//   - a tool the upstream group lists but this build does not implement
//     (csv_sql: DuckDB is not ported) is still listed, with its schema and a
//     description that says it is unavailable and what to use instead. No
//     stub is registered for execution.

import (
	"sort"
	"strings"

	"github.com/shark2202/go_hive/go-hive/internal/colony"
	hiveserver "github.com/shark2202/go_hive/go-hive/internal/server"
	"github.com/shark2202/go_hive/go-hive/internal/skills"
	"github.com/shark2202/go_hive/go-hive/internal/tools"
)

// toolLibraryHarnessGroups is the upstream bare registry's harness set, in the
// order the Tool Library lists servers.
var toolLibraryHarnessGroups = []string{"chart-tools", "files-tools", "hive_tools", "terminal-tools"}

// toolLibraryHiveExcluded is dropped from the hive_tools group:
//   - read_file / edit_file are registered by files-tools first upstream, so
//     the later hive_tools registration is shadowed and they are not listed
//     twice;
//   - excel_* tools only exist upstream when openpyxl is installed, which the
//     frozen contract's hive_tools group does not include (they remain in the
//     integration registry and the spreadsheet_advanced category).
var toolLibraryHiveExcluded = map[string]struct{}{
	"read_file":        {},
	"edit_file":        {},
	"excel_read":       {},
	"excel_write":      {},
	"excel_append":     {},
	"excel_info":       {},
	"excel_sheet_list": {},
	"excel_search":     {},
}

// toolLibrarySessionCwdTools are the tools whose upstream Tool Library schema
// carries the session_cwd context parameter. The contract-parity manifest holds
// the model-visible schema (context params stripped); the API surface adds this
// one back, matching tools/src and the frozen reference response.
var toolLibrarySessionCwdTools = map[string]struct{}{
	"attach_file":        {},
	"edit_file":          {},
	"read_file":          {},
	"terminal_exec":      {},
	"terminal_glob":      {},
	"terminal_job_start": {},
	"terminal_pty_open":  {},
	"terminal_rg":        {},
}

// ContractSchemaFunc resolves the frozen Python Tool Library schema for one
// tool name. The composition root supplies it (the contract manifest lives in
// internal/cli).
type ContractSchemaFunc func(name string) (map[string]any, bool)

// ContractDescriptionFunc resolves the frozen Python Tool Library description
// for one tool name. Descriptions are served from the same manifest as the
// schema so the Tool Library text matches the Python MCP catalog.
type ContractDescriptionFunc func(name string) (string, bool)

// QueenToolLibrary is the process-wide Tool Library snapshot. Its hooks match
// server.AppDeps.QueenToolCatalog / QueenLifecycleTools.
type QueenToolLibrary struct {
	catalog             map[string][]map[string]any
	lifecycle           []map[string]any
	contractSchema      ContractSchemaFunc
	contractDescription ContractDescriptionFunc
}

// NewQueenToolLibrary builds the catalog from the full harness catalogue the
// composition root supplies (the integrations' sandbox roots matter only while
// that catalogue is built; nothing is executed here). contractSchema resolves
// a tool's frozen contract parameters, if any; contractDescription resolves
// its frozen contract text.
func NewQueenToolLibrary(fullCatalog map[string][]map[string]any, contractSchema ContractSchemaFunc, contractDescription ContractDescriptionFunc) *QueenToolLibrary {
	library := &QueenToolLibrary{
		catalog:             map[string][]map[string]any{},
		lifecycle:           toolLibraryLifecycle(),
		contractSchema:      contractSchema,
		contractDescription: contractDescription,
	}
	for _, group := range toolLibraryHarnessGroups {
		entries := fullCatalog[group]
		projected := make([]map[string]any, 0, len(entries))
		for _, entry := range entries {
			name, _ := entry["name"].(string)
			if name == "" {
				continue
			}
			if group == "hive_tools" {
				if _, skip := toolLibraryHiveExcluded[name]; skip {
					continue
				}
			}
			projected = append(projected, map[string]any{
				"name":         name,
				"description":  library.toolDescription(name, entry["description"]),
				"input_schema": library.toolSchema(name, entry["input_schema"]),
				"provider":     nil,
			})
		}
		if group == "hive_tools" {
			projected = append(projected, toolLibraryCSVSQL())
		}
		library.catalog[group] = projected
	}
	return library
}

// Catalog projects the per-server MCP catalog for the route. A live session's
// registry is authoritative for the groups the boot snapshot does not carry
// (memory-tools and the browser tool), but the four harness groups keep the
// boot projection: upstream's live registry serves those with the same
// membership and schemas, and the projection is what fixes the session_cwd
// context parameter and the Python contract text.
func (l *QueenToolLibrary) Catalog(queenID string, session *hiveserver.Session) map[string][]map[string]any {
	source := liveToolCatalog(session)
	if len(source) == 0 {
		return l.catalog
	}
	out := make(map[string][]map[string]any, len(l.catalog)+2)
	for server, entries := range l.catalog {
		out[server] = entries
	}
	for server, entries := range source {
		if _, known := out[server]; known {
			continue
		}
		if server == "browser" {
			out[server] = projectBrowserTools(entries)
			continue
		}
		out[server] = l.projectLiveEntries(entries)
	}
	return out
}

// Lifecycle projects the queen lifecycle tools for the route. A live session
// reports the tools of its current phase (minus MCP-origin and synthetic
// names), matching _lifecycle_entries; the boot snapshot is the
// session-less view.
func (l *QueenToolLibrary) Lifecycle(queenID string, session *hiveserver.Session) []map[string]any {
	if session == nil {
		return l.lifecycle
	}
	provider, ok := session.PhaseState.(interface{ GetCurrentTools() []tools.Tool })
	if !ok {
		return []map[string]any{}
	}
	mcpNames := map[string]struct{}{}
	for _, entries := range l.Catalog(queenID, session) {
		for _, entry := range entries {
			if name, _ := entry["name"].(string); name != "" {
				mcpNames[name] = struct{}{}
			}
		}
	}
	out := make([]map[string]any, 0, len(l.lifecycle))
	for _, tool := range provider.GetCurrentTools() {
		if tool.Name == "" || tool.Name == "ask_user" {
			continue
		}
		if _, isMCP := mcpNames[tool.Name]; isMCP {
			continue
		}
		out = append(out, map[string]any{
			"name":        tool.Name,
			"description": tool.Description,
			"editable":    false,
		})
	}
	sort.SliceStable(out, func(i, j int) bool {
		left, _ := out[i]["name"].(string)
		right, _ := out[j]["name"].(string)
		return left < right
	})
	return out
}

// toolDescription returns the frozen contract text for a tool when the
// manifest carries it, else the catalog's own description. Python serves the
// MCP server description; the manifest was frozen from the same source.
func (l *QueenToolLibrary) toolDescription(name string, live any) any {
	if l.contractDescription != nil {
		if text, ok := l.contractDescription(name); ok {
			return text
		}
	}
	return live
}

// toolSchema returns the contract schema for one tool: the frozen Python Tool
// Library schema where the parity manifest carries it (the eight tools with
// session_cwd get that context parameter added back), else the catalog's own
// schema. Numbers keep the manifest's JSON literals so a float default stays a
// float.
func (l *QueenToolLibrary) toolSchema(name string, live any) map[string]any {
	return toolLibrarySchema(name, live, l.contractSchema)
}

func toolLibrarySchema(name string, live any, contractSchema ContractSchemaFunc) map[string]any {
	schema, _ := live.(map[string]any)
	if contractSchema == nil {
		return schema
	}
	raw, ok := contractSchema(name)
	if !ok {
		return schema
	}
	projected := cloneToolSchema(raw)
	dropEmptyRequired(projected)
	if _, needsCwd := toolLibrarySessionCwdTools[name]; needsCwd {
		properties, _ := projected["properties"].(map[string]any)
		if properties == nil {
			properties = map[string]any{}
			projected["properties"] = properties
		}
		properties["session_cwd"] = map[string]any{
			"anyOf":   []any{map[string]any{"type": "string"}, map[string]any{"type": "null"}},
			"default": nil,
		}
	}
	return projected
}

// dropEmptyRequired removes an empty required array. Python omits the key when
// a tool takes no required argument; the frozen manifest spells it as [].
func dropEmptyRequired(schema map[string]any) {
	switch required := schema["required"].(type) {
	case []any:
		if len(required) == 0 {
			delete(schema, "required")
		}
	case []string:
		if len(required) == 0 {
			delete(schema, "required")
		}
	}
}

// liveToolCatalog returns the catalog a live session's registry exposes.
func liveToolCatalog(session *hiveserver.Session) map[string][]map[string]any {
	if session == nil || session.QueenToolRegistry == nil {
		return nil
	}
	source, ok := session.QueenToolRegistry.(interface {
		GetFullMCPCatalog() map[string][]map[string]any
	})
	if !ok {
		return nil
	}
	return source.GetFullMCPCatalog()
}

// projectLiveEntries shapes catalog entries the boot snapshot does not carry
// (memory-tools and any user-configured MCP server) through the same contract
// projection as the boot groups.
func (l *QueenToolLibrary) projectLiveEntries(entries []map[string]any) []map[string]any {
	out := make([]map[string]any, 0, len(entries))
	for _, entry := range entries {
		name, _ := entry["name"].(string)
		if name == "" {
			continue
		}
		provider := entry["provider"]
		out = append(out, map[string]any{
			"name":         name,
			"description":  l.toolDescription(name, entry["description"]),
			"input_schema": l.toolSchema(name, entry["input_schema"]),
			"provider":     provider,
		})
	}
	return out
}

// browserToolLibraryAllowlist is what upstream's live suite exposes in the
// browser group. framework/tools/browser_tools.py replaced the browser_* MCP
// tools with the terminal-driven hive-browser CLI in 0.3.0; browser_setup is
// the sole in-process tool left. The legacy handlers still exist here, but the
// Tool Library must list the same one-tool surface Python does.
var browserToolLibraryAllowlist = map[string]struct{}{
	"browser_setup": {},
}

// browserSetupSchema is framework/tools/browser_tools.py::build_browser_tools'
// browser_setup contract: no arguments, additionalProperties false.
func browserSetupSchema() map[string]any {
	return map[string]any{
		"type":                 "object",
		"properties":           map[string]any{},
		"additionalProperties": false,
	}
}

// projectBrowserTools filters the live browser group down to the Python
// surface and serves its explicit no-argument schema.
func projectBrowserTools(entries []map[string]any) []map[string]any {
	out := make([]map[string]any, 0, len(browserToolLibraryAllowlist))
	for _, entry := range entries {
		name, _ := entry["name"].(string)
		if _, ok := browserToolLibraryAllowlist[name]; !ok {
			continue
		}
		out = append(out, map[string]any{
			"name":         name,
			"description":  entry["description"],
			"input_schema": browserSetupSchema(),
			"provider":     nil,
		})
	}
	return out
}

// cloneToolSchema deep-copies a JSON schema so the served schema never aliases
// the embedded manifest.
func cloneToolSchema(value any) map[string]any {
	switch typed := value.(type) {
	case map[string]any:
		out := make(map[string]any, len(typed))
		for key, item := range typed {
			out[key] = cloneToolSchemaValue(item)
		}
		return out
	default:
		return map[string]any{}
	}
}

func cloneToolSchemaValue(value any) any {
	switch typed := value.(type) {
	case map[string]any:
		out := make(map[string]any, len(typed))
		for key, item := range typed {
			out[key] = cloneToolSchemaValue(item)
		}
		return out
	case []any:
		out := make([]any, len(typed))
		for i, item := range typed {
			out[i] = cloneToolSchemaValue(item)
		}
		return out
	case []string:
		return append([]string(nil), typed...)
	default:
		return typed
	}
}

// toolLibraryCSVSQL is the catalog-only csv_sql entry. The upstream group lists
// it; this build has no DuckDB, so the row is advertised as unavailable with
// the replacement path instead of a fake implementation.
func toolLibraryCSVSQL() map[string]any {
	return map[string]any{
		"name": "csv_sql",
		"description": "Query a CSV file using SQL (DuckDB). NOT AVAILABLE IN THIS BUILD: DuckDB is not ported, " +
			"so this call is not supported and dispatches nothing. Read the file with csv_read and filter the rows instead.",
		"input_schema": map[string]any{
			"type": "object",
			"properties": map[string]any{
				"path":  map[string]any{"type": "string"},
				"query": map[string]any{"type": "string"},
			},
			"required": []any{"path", "query"},
		},
		"provider": nil,
	}
}

// toolLibraryLifecycle returns the 16 lifecycle entries the Tool Library
// contract carries: the real defs this build registers (ten session-bound
// controls, run_playbook / run_worker, the three standalone playbook-control
// tools) plus write_skill.
func toolLibraryLifecycle() []map[string]any {
	defs := map[string]string{}
	for _, def := range hiveserver.QueenLifecycleToolDefs() {
		defs[def.Name] = def.Description
	}
	defs[colony.RunPlaybookToolName] = colony.RunPlaybookToolDef().Description
	defs[colony.RunWorkerToolName] = colony.RunWorkerToolDef().Description
	defs[skills.WriteSkillToolName] = skills.WriteSkillToolDef().Description
	for _, def := range colony.PlaybookControlToolDefs() {
		defs[def.Name] = def.Description
	}
	names := make([]string, 0, len(defs))
	for name := range defs {
		names = append(names, name)
	}
	sort.Strings(names)
	entries := make([]map[string]any, 0, len(names))
	for _, name := range names {
		description := defs[name]
		if strings.TrimSpace(description) == "" {
			description = "Lifecycle tool " + name + "."
		}
		entries = append(entries, map[string]any{
			"name":        name,
			"description": description,
			"editable":    false,
		})
	}
	return entries
}
