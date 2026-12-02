package cli

// Queen runtime tool surface for GET /api/sessions/{id}/colony/tools.
//
// Upstream starts a unified ColonyRuntime for every queen session, even a
// standalone DM session, and the route serializes that runtime's _tools list
// (framework/server/routes_colony_workers.py::handle_list_colony_tools). The
// list is the queen's MCP catalog after the registry admission gate plus the
// queen-only lifecycle/task/tracker tools; it is not the whole integration
// surface the session catalogue can load through search_tools.
//
// Go keeps the DM session runtime-free and its session catalogue is wider
// (every ported integration, the gcu browser extension, the Excel harness
// tools), so the route projects the catalogue back onto the reference surface
// here. The membership lists are the observed Python reference on a fresh
// home (2026-12-02): 28 MCP tools + 25 local tools = 53 names.
//
// csv_sql is the one reference name this build cannot serve: it is the
// DuckDB-backed hive_tools action that gen_catalog.py excludes and Go does not
// port, so the projection reports 52 executable names. That residual is
// intentionally left visible instead of advertising a tool that cannot run.
//
// Credential gating mirrors the MCP admission gate: a catalog tool whose
// credential provider has no live account is dropped, exactly as upstream
// drops it at registration time.
//
// Parity: framework/server/routes_colony_workers.py::handle_list_colony_tools
// Parity: framework/server/routes_colony_workers.py::_tool_to_dict
// Parity: framework/loader/tool_registry.py::_build_mcp_admission_gate

import (
	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
	hiveserver "github.com/shark2202/go_hive/go-hive/internal/server"
)

// queenRuntimeMCPToolNames is the reference queen MCP catalog membership:
// browser (browser_setup only), chart-tools, files-tools, hive_tools,
// memory-tools and terminal-tools as the Python queen registers them. The Go
// catalogue also carries the 21 lazy browser-extension tools and the Excel
// harness actions; those are Go-only extensions and are not part of the
// runtime this route describes.
var queenRuntimeMCPToolNames = []string{
	// browser
	"browser_setup",
	// chart-tools
	"chart_render",
	// files-tools
	"edit_file",
	"read_file",
	"search_files",
	"write_file",
	// hive_tools
	"attach_file",
	"csv_append",
	"csv_info",
	"csv_read",
	"csv_sql", // catalog-only in this build; see the file comment.
	"csv_write",
	"get_account_info",
	"get_current_time",
	"image_generate",
	"pdf_read",
	"web_scrape",
	// memory-tools
	"search_messages",
	// terminal-tools
	"terminal_exec",
	"terminal_glob",
	"terminal_job_logs",
	"terminal_job_manage",
	"terminal_job_start",
	"terminal_output_get",
	"terminal_pty_close",
	"terminal_pty_open",
	"terminal_pty_run",
	"terminal_rg",
}

// queenRuntimeLocalToolNames is the reference non-MCP queen surface: the ten
// session-bound lifecycle tools, the playbook table, run_worker, the task and
// tracker tools, search_tools and write_skill. get_worker_health_summary and
// the queen-mail tools are not in the independent queen's runtime list.
var queenRuntimeLocalToolNames = []string{
	"get_playbook_status",
	"get_worker_status",
	"inject_message",
	"list_browser_profiles",
	"list_playbook_runs",
	"list_triggers",
	"list_worker_questions",
	"remove_trigger",
	"reply_to_worker",
	"run_playbook",
	"run_worker",
	"search_tools",
	"set_trigger",
	"stop_playbook",
	"stop_worker",
	"task_create",
	"task_get",
	"task_list",
	"task_update",
	"tracker_query",
	"tracker_register_writable",
	"tracker_sql",
	"tracker_upsert",
	"update_worker_profile",
	"write_skill",
}

// queenRuntimeOptionalLocalToolNames are Python queen tools registered only
// behind a feature gate: the memory timeline search and queen mail. Include
// them when this catalogue carries them (the same gate), never synthesize
// them; the fresh-home reference has none of the three.
var queenRuntimeOptionalLocalToolNames = []string{
	"search_timeline",
	"list_queens",
	"message_queen",
}

// QueenRuntimeTools projects this session catalogue onto the list upstream's
// unified ColonyRuntime carries. MCP catalog members are admitted only while
// their credential provider has a live account; the local queen tools are
// always part of the runtime. Names the catalogue does not carry (csv_sql in
// this build) are skipped rather than synthesized.
//
// The returned provider map is the admission-gate snapshot, so the route's
// _tool_to_dict equivalent can stamp the same provider the Python route reads
// from runtime._tool_provider_map.
func (c *sessionToolCatalogue) QueenRuntimeTools() ([]hiveserver.ColonyTool, map[string]string) {
	if c == nil {
		return nil, nil
	}
	defs := make(map[string]llm.ToolDef, len(c.defs))
	for _, def := range c.defs {
		if def.Name != "" {
			defs[def.Name] = def
		}
	}

	toolProviders := map[string]string{}
	liveProviders := map[string]struct{}{}
	if c.registry != nil {
		providers, live := c.registry.ComputeMCPGateCredSnapshot()
		for name, provider := range providers {
			if name != "" && provider != "" {
				toolProviders[name] = provider
			}
		}
		for _, provider := range live {
			if provider != "" {
				liveProviders[provider] = struct{}{}
			}
		}
	}

	out := make([]hiveserver.ColonyTool, 0, len(queenRuntimeMCPToolNames)+len(queenRuntimeLocalToolNames))
	for _, name := range queenRuntimeMCPToolNames {
		def, ok := defs[name]
		if !ok {
			continue
		}
		if provider := toolProviders[name]; provider != "" {
			if _, connected := liveProviders[provider]; !connected {
				continue
			}
		}
		out = append(out, hiveserver.ColonyTool{Name: def.Name, Description: def.Description})
	}
	for _, name := range queenRuntimeLocalToolNames {
		if name == "search_tools" {
			// search_tools is loop-owned: the agent loop injects it whenever a
			// tool tier exists, so the catalogue never registers it. Its
			// definition is still part of the queen runtime upstream.
			def := agentloop.SearchToolsToolDef()
			out = append(out, hiveserver.ColonyTool{Name: def.Name, Description: def.Description})
			continue
		}
		if def, ok := defs[name]; ok {
			out = append(out, hiveserver.ColonyTool{Name: def.Name, Description: def.Description})
		}
	}
	for _, name := range queenRuntimeOptionalLocalToolNames {
		if def, ok := defs[name]; ok {
			out = append(out, hiveserver.ColonyTool{Name: def.Name, Description: def.Description})
		}
	}
	return out, toolProviders
}
