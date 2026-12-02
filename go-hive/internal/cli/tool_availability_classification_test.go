package cli

// Availability classification for the Python-only and live-uncaptured tool
// names (lane-tools-p0).
//
// The freeze report's section C compares the frozen Python reference against
// the live *registry union*. Seven reference names intentionally do not appear
// in that union: six are standalone flat-surface tools the model still
// receives (ask_user, collect_result, credentials, search_tools,
// sentinel_setup, suggest_colony) and one (csv_sql) is an upstream MCP-catalog
// entry that is disabled by default and has no executable port (DuckDB/cgo is
// not a dependency of this build). This test pins that classification against
// the production surfaces so a name cannot silently fall out of both the
// registry and the model-visible flat contract.
//
// Parity: go_hive/docs/tool-p0-classification.md (the per-name verdict table).
// Parity-exempt: Go-side availability guard; the Python facts are the runtime
// definitions captured in contracts/tool-definitions.json.

import (
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/cli/toolcatalog"
)

// Parity-exempt: Go-side availability guard over the generated toolcatalog;
// the pinned per-name facts live in contracts/tool-definitions.json, not a
// Python test.
func TestPythonOnlyAndLiveUncapturedToolAvailability(t *testing.T) {
	catalogue := queenFlatCatalogue(t)
	registered := map[string]struct{}{}
	for _, def := range catalogue.Defs() {
		registered[def.Name] = struct{}{}
	}
	modelVisible := map[string]struct{}{}
	for _, def := range catalogue.ModelDefs() {
		modelVisible[def.Name] = struct{}{}
		if def.Parameters == nil {
			t.Fatalf("%s: model-visible definition carries no input schema", def.Name)
		}
	}

	// The seven lifecycle names are real catalogue definitions. The four
	// worker lifecycle tools are colony-phase gated at request time, but the
	// definitions exist in the session catalogue.
	for _, name := range []string{
		"get_playbook_status", "get_worker_status", "inject_message",
		"list_playbook_runs", "run_worker", "stop_playbook", "stop_worker",
	} {
		if _, ok := registered[name]; !ok {
			t.Errorf("%s: lifecycle tool is not registered in the session catalogue", name)
		}
	}

	// The six non-lifecycle names are standalone flat-surface definitions:
	// their executors live in the loop/catalogue, not in the live registry.
	for _, name := range []string{
		"ask_user", "collect_result", "credentials", "search_tools",
		"sentinel_setup", "suggest_colony",
	} {
		if _, ok := modelVisible[name]; !ok {
			t.Errorf("%s: standalone tool is missing from the model-visible flat surface", name)
		}
		if _, ok := registered[name]; ok {
			t.Errorf("%s: unexpectedly moved into the live registry; update the classification", name)
		}
	}

	// csv_sql is catalog-only: upstream keeps the disabled row, this build
	// advertises it with an explicit unavailable notice and never registers an
	// executor.
	if _, ok := modelVisible["csv_sql"]; ok {
		t.Error("csv_sql must not be model-visible (upstream default-disabled, DuckDB not ported)")
	}
	if _, ok := registered["csv_sql"]; ok {
		t.Error("csv_sql must not be registered as an executable tool")
	}
	library := toolcatalog.NewQueenToolLibrary(nil, nil, nil)
	found := false
	for _, row := range library.Catalog("", nil)["hive_tools"] {
		if row["name"] != "csv_sql" {
			continue
		}
		found = true
		description, _ := row["description"].(string)
		if !strings.Contains(description, "NOT AVAILABLE") {
			t.Errorf("csv_sql library row must state it is unavailable, got %q", description)
		}
	}
	if !found {
		t.Error("csv_sql is missing from the Tool Library hive_tools projection")
	}

	// Every name in the union of the two task lists is accounted for by one
	// of the surfaces above; no name may be silently absent from both.
	for _, name := range []string{
		"ask_user", "collect_result", "credentials", "csv_sql",
		"get_playbook_status", "get_worker_status", "inject_message",
		"list_playbook_runs", "run_worker", "search_tools", "sentinel_setup",
		"stop_playbook", "stop_worker", "suggest_colony",
	} {
		_, inRegistry := registered[name]
		_, inModel := modelVisible[name]
		if !inRegistry && !inModel && name != "csv_sql" {
			t.Errorf("%s: unclassified — neither registered nor model-visible", name)
		}
	}
}
