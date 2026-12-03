package routescolonies

// Parity-exempt: upstream handle_rename_colony only moves the two directories
// and leaves every self-reference stale. Go deliberately repoints metadata,
// colony session, run, worker and source-session documents so a renamed
// colony stays resumable and cold-discovery keeps resolving it. This is a
// registered Go-only consistency guarantee, not an upstream parity target.
// Decision: A43 in docs/alignment-differences.md §7; evidence:
// docs/e2e-assets/colony-rename-parity-20261203/REPORT.md.

import (
	"encoding/json"
	"maps"
	"net/http"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
)

// TestRenamePersistsNewIdentityAndRepointsReferences is the focused contract
// for current-version rename disk state:
//
//   - metadata identity fields (name, colony_id) name the new directory;
//   - every other metadata field survives byte-for-value;
//   - colony session agent_path, run colony_id, worker meta/state colony_id,
//     and the source session agent_path/spawned_colony_id follow the move;
//   - unrelated documents keep their values.
//
// Parity-exempt: upstream handle_rename_colony leaves these pointers stale;
// Go-only consistency repair registered as decision A43.
func TestRenamePersistsNewIdentityAndRepointsReferences(t *testing.T) {
	deps, home := colonyTestDeps(t)
	makeRouteColony(t, home, "old_colony", false)
	oldColonyDir := home.ColonyDir("old_colony")
	newColonyDir := home.ColonyDir("renamed_colony")

	metadataPath := filepath.Join(oldColonyDir, "metadata.json")
	writeColonyRenameJSON(t, metadataPath, map[string]any{
		"colony_id":         "old_colony",
		"name":              "old_colony",
		"id":                "immutable-id",
		"queen_name":        "queen_x",
		"queen_session_id":  "session_queen",
		"source_session_id": "session_source",
		"created_at":        "2026-01-02T03:04:05+00:00",
		"updated_at":        "2026-01-02T03:04:06+00:00",
		"worker_profiles": []any{
			map[string]any{"name": "default", "task": "", "skill_name": "", "integrations": map[string]any{}},
		},
		"custom_field": map[string]any{"nested": []any{1, 2, 3}, "keep": true},
	})

	sessionPath := filepath.Join(oldColonyDir, "queens", "queen_x", "sessions", "session_queen", "meta.json")
	writeColonyRenameJSON(t, sessionPath, map[string]any{
		"agent_path": oldColonyDir,
		"queen_id":   "queen_x",
		"title":      "history",
	})
	workerMetaPath := filepath.Join(oldColonyDir, "workers", "worker_1", "meta.json")
	writeColonyRenameJSON(t, workerMetaPath, map[string]any{
		"worker_id":  "worker_1",
		"colony_id":  "old_colony",
		"task":       "collect",
		"profile":    "default",
		"created_at": "2026-01-02T03:05:00+00:00",
	})
	workerStatePath := filepath.Join(oldColonyDir, "workers", "worker_1", "state.json")
	writeColonyRenameJSON(t, workerStatePath, map[string]any{
		"worker_id":    "worker_1",
		"colony_id":    "old_colony",
		"status":       "paused",
		"resume_count": 2,
	})
	runPath := filepath.Join(oldColonyDir, "runs", "run_1.json")
	writeColonyRenameJSON(t, runPath, map[string]any{
		"id":        "run_1",
		"colony_id": "old_colony",
		"status":    "running",
	})
	sourcePath := filepath.Join(home.QueensDir(), "queen_x", "sessions", "session_source", "meta.json")
	writeColonyRenameJSON(t, sourcePath, map[string]any{
		"agent_path":        oldColonyDir,
		"spawned_colony_id": "old_colony",
		"colony_spawned":    true,
		"queen_id":          "queen_x",
	})

	before := map[string]map[string]any{}
	for key, path := range map[string]string{
		"metadata":     metadataPath,
		"session":      sessionPath,
		"worker_meta":  workerMetaPath,
		"worker_state": workerStatePath,
		"run":          runPath,
		"source":       sourcePath,
	} {
		content, err := readJSONObject(path)
		if err != nil {
			t.Fatalf("read before %s: %v", key, err)
		}
		before[key] = content
	}

	recorder, body := serveColonyRequest(colonyMux(deps), colonyRequest(t, http.MethodPost, "/api/colonies/old_colony/rename", map[string]any{"new_name": "renamed_colony"}))
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body %s", recorder.Code, recorder.Body.String())
	}
	if body["renamed"] != true || body["old_name"] != "old_colony" || body["new_name"] != "renamed_colony" {
		t.Fatalf("body = %v", body)
	}

	readAfter := func(key, path string) map[string]any {
		t.Helper()
		content, err := readJSONObject(path)
		if err != nil {
			t.Fatalf("read after %s: %v", key, err)
		}
		return content
	}
	after := map[string]map[string]any{
		"metadata":     readAfter("metadata", filepath.Join(newColonyDir, "metadata.json")),
		"session":      readAfter("session", filepath.Join(newColonyDir, "queens", "queen_x", "sessions", "session_queen", "meta.json")),
		"worker_meta":  readAfter("worker_meta", filepath.Join(newColonyDir, "workers", "worker_1", "meta.json")),
		"worker_state": readAfter("worker_state", filepath.Join(newColonyDir, "workers", "worker_1", "state.json")),
		"run":          readAfter("run", filepath.Join(newColonyDir, "runs", "run_1.json")),
		"source":       readAfter("source", sourcePath),
	}

	expected := map[string]map[string]any{
		"metadata":     maps.Clone(before["metadata"]),
		"session":      maps.Clone(before["session"]),
		"worker_meta":  maps.Clone(before["worker_meta"]),
		"worker_state": maps.Clone(before["worker_state"]),
		"run":          maps.Clone(before["run"]),
		"source":       maps.Clone(before["source"]),
	}
	expected["metadata"]["name"] = "renamed_colony"
	expected["metadata"]["colony_id"] = "renamed_colony"
	expected["session"]["agent_path"] = newColonyDir
	expected["worker_meta"]["colony_id"] = "renamed_colony"
	expected["worker_state"]["colony_id"] = "renamed_colony"
	expected["run"]["colony_id"] = "renamed_colony"
	expected["source"]["agent_path"] = newColonyDir
	expected["source"]["spawned_colony_id"] = "renamed_colony"

	for key := range expected {
		if !reflect.DeepEqual(after[key], expected[key]) {
			t.Fatalf("%s after = %#v, want %#v (lossless identity repoint)", key, after[key], expected[key])
		}
	}

	// The pre-rename identity must not survive anywhere in the moved tree.
	if _, err := os.Stat(oldColonyDir); !os.IsNotExist(err) {
		t.Fatalf("old colony dir should be gone: %v", err)
	}
	if _, err := os.Stat(filepath.Join(home.Root, "agents", "old_colony")); !os.IsNotExist(err) {
		t.Fatalf("old agent dir should be gone: %v", err)
	}
	if info, err := os.Stat(filepath.Join(home.Root, "agents", "renamed_colony")); err != nil || !info.IsDir() {
		t.Fatalf("new agent dir missing: %v", err)
	}
	for key, content := range after {
		rendered, err := json.Marshal(content)
		if err != nil {
			t.Fatalf("marshal %s: %v", key, err)
		}
		if got := string(rendered); strings.Contains(got, oldColonyDir) || strings.Contains(got, `"old_colony"`) {
			t.Fatalf("%s still contains a pre-rename reference: %s", key, got)
		}
	}

	oldInfo, oldErr := os.Stat(oldColonyDir)
	newInfo, newErr := os.Stat(newColonyDir)
	probe, err := json.Marshal(map[string]any{
		"side":       "go",
		"status":     recorder.Code,
		"body":       body,
		"before":     before,
		"after":      after,
		"old_exists": oldErr == nil && oldInfo.IsDir(),
		"new_exists": newErr == nil && newInfo.IsDir(),
	})
	if err != nil {
		t.Fatalf("marshal probe: %v", err)
	}
	t.Logf("COLONY_RENAME_PROBE %s", probe)
}
