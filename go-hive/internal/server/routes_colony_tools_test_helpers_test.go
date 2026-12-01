package server

// Colony Tool Library fixtures shared by the tools-config broadcast and
// tools-sidecar migration tests that stayed in this package. The
// routescolonytools subpackage owns its own copy for the route tests that
// moved with the handlers.

import (
	"encoding/json"
	"net/http"
	"os"
	"path/filepath"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
)

func colonyToolsDeps(t *testing.T) (ColonyToolsDeps, hivehome.Home) {
	t.Helper()
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatalf("resolve home: %v", err)
	}
	return ColonyToolsDeps{Home: home}, home
}

func seedToolColony(t *testing.T, home hivehome.Home, name string, metadata map[string]any) {
	t.Helper()
	dir := filepath.Join(home.ColoniesDir(), name)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatalf("mkdir colony: %v", err)
	}
	data, _ := json.Marshal(metadata)
	if err := os.WriteFile(filepath.Join(dir, "metadata.json"), data, 0o644); err != nil {
		t.Fatalf("write metadata: %v", err)
	}
}

func catalogWith(names ...string) map[string][]map[string]any {
	entries := make([]map[string]any, 0, len(names))
	for _, name := range names {
		entries = append(entries, map[string]any{
			"name":         name,
			"description":  "desc of " + name,
			"input_schema": map[string]any{"type": "object"},
		})
	}
	return map[string][]map[string]any{"files-tools": entries}
}

func colonyToolsMux(deps ColonyToolsDeps) *http.ServeMux {
	mux := http.NewServeMux()
	RegisterColonyToolRoutes(mux, deps)
	return mux
}
