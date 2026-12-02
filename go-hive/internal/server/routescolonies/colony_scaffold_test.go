package routescolonies

import (
	"errors"
	"os"
	"path/filepath"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	triggers_store "github.com/shark2202/go_hive/go-hive/internal/triggers"
)

// Parity: framework/server/session_manager.py::_ensure_minimal_colony
//
// The production bootstrap writer must materialise metadata.json + worker.json
// and nothing else. skills/, runs/ and triggers.json are created when a real
// session opens the colony; creating them here made the Go scaffold differ from
// Python's (SC-07) and an empty triggers.json could shadow later definitions.
func TestEnsureMinimalColonyWritesOnlyMetadataAndWorker(t *testing.T) {
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	if err := EnsureMinimalColony(home, "minimal_colony", "queen_x"); err != nil {
		t.Fatal(err)
	}
	colonyDir := home.ColonyDir("minimal_colony")
	assertScaffoldLayout(t, colonyDir)

	meta, err := readJSONObject(filepath.Join(colonyDir, "metadata.json"))
	if err != nil {
		t.Fatal(err)
	}
	if meta["name"] != "minimal_colony" || meta["queen_name"] != "queen_x" {
		t.Fatalf("metadata = %v", meta)
	}
	worker, err := readJSONObject(filepath.Join(colonyDir, "worker.json"))
	if err != nil {
		t.Fatal(err)
	}
	if worker["name"] != "Minimal Colony" || worker["queen_name"] != "queen_x" {
		t.Fatalf("worker = %v", worker)
	}

	// A pre-existing colony layout is left intact: the scaffold is
	// create-if-missing and never clobbers skills, runs or triggers.
	if err := os.MkdirAll(filepath.Join(colonyDir, "skills"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(filepath.Join(colonyDir, "runs"), 0o755); err != nil {
		t.Fatal(err)
	}
	skillPath := filepath.Join(colonyDir, "skills", "keep_me.md")
	if err := os.WriteFile(skillPath, []byte("---\nname: keep_me\n---\nbody\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	triggers := []map[string]any{{"id": "timer_1", "trigger_type": "timer", "enabled": true}}
	if err := triggers_store.WriteAgentTriggersJSON(colonyDir, triggers); err != nil {
		t.Fatal(err)
	}
	if err := EnsureMinimalColony(home, "minimal_colony", "queen_x"); err != nil {
		t.Fatal(err)
	}
	if _, err := os.Stat(skillPath); err != nil {
		t.Fatalf("scaffold removed an existing skill: %v", err)
	}
	kept := triggers_store.ReadAgentTriggersJSON(colonyDir)
	if len(kept) != 1 || kept[0]["id"] != "timer_1" {
		t.Fatalf("scaffold overwrote triggers.json: %#v", kept)
	}
}

func assertScaffoldLayout(t *testing.T, colonyDir string) {
	t.Helper()
	entries, err := os.ReadDir(colonyDir)
	if err != nil {
		t.Fatal(err)
	}
	got := make(map[string]bool, len(entries))
	for _, entry := range entries {
		got[entry.Name()] = true
	}
	want := map[string]bool{"metadata.json": true, "worker.json": true}
	for name := range want {
		if !got[name] {
			t.Fatalf("scaffold did not create %s", name)
		}
	}
	for name := range got {
		if !want[name] {
			t.Fatalf("scaffold created %s, want only metadata.json + worker.json", name)
		}
	}
	for _, name := range []string{"metadata.json", "worker.json"} {
		if info, err := os.Stat(filepath.Join(colonyDir, name)); err != nil || info.IsDir() {
			t.Fatalf("%s is not a file (err=%v)", name, err)
		}
	}
	if _, err := os.Stat(filepath.Join(colonyDir, "triggers.json")); !errors.Is(err, os.ErrNotExist) {
		t.Fatalf("scaffold created triggers.json (err=%v)", err)
	}
}
