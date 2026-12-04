package routescolonies

// Parity: framework/server/routes_colonies.py::handle_rename_colony
//
// Python moves colonies/<old> and agents/<old> but deliberately leaves every
// self-reference inside the moved tree at the old value. This test pins the
// upstream-visible disk state after rename; it replaced the former A43
// Go-only repoint contract.

import (
	"encoding/json"
	"net/http"
	"os"
	"path/filepath"
	"testing"
)

func writeRenameJSON(t *testing.T, path string, value map[string]any) {
	t.Helper()
	data, err := json.Marshal(value)
	if err != nil {
		t.Fatalf("marshal %s: %v", path, err)
	}
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatalf("mkdir %s: %v", path, err)
	}
	if err := os.WriteFile(path, data, 0o644); err != nil {
		t.Fatalf("write %s: %v", path, err)
	}
}

// Parity: framework/server/routes_colonies.py::handle_rename_colony
func TestRenameLeavesSelfReferencesLikePython(t *testing.T) {
	deps, home := colonyTestDeps(t)
	makeRouteColony(t, home, "old_colony", false)
	oldDir := home.ColonyDir("old_colony")
	newDir := home.ColonyDir("renamed_colony")

	metadataPath := filepath.Join(oldDir, "metadata.json")
	writeRenameJSON(t, metadataPath, map[string]any{
		"colony_id": "old_colony",
		"name":      "old_colony",
		"id":        "stable-id",
	})
	sessionPath := filepath.Join(oldDir, "queens", "queen_x", "sessions", "session_1", "meta.json")
	writeRenameJSON(t, sessionPath, map[string]any{
		"agent_path": oldDir,
		"queen_id":   "queen_x",
	})
	workerPath := filepath.Join(oldDir, "workers", "worker_1", "meta.json")
	writeRenameJSON(t, workerPath, map[string]any{
		"colony_id": "old_colony",
		"worker_id": "worker_1",
	})

	recorder, body := serveColonyRequest(colonyMux(deps), colonyRequest(t, http.MethodPost, "/api/colonies/old_colony/rename", map[string]any{"new_name": "renamed_colony"}))
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	if body["renamed"] != true || body["old_name"] != "old_colony" || body["new_name"] != "renamed_colony" {
		t.Fatalf("body = %v", body)
	}

	metadata, err := readJSONObject(filepath.Join(newDir, "metadata.json"))
	if err != nil {
		t.Fatalf("read metadata: %v", err)
	}
	if metadata["colony_id"] != "old_colony" || metadata["name"] != "old_colony" || metadata["id"] != "stable-id" {
		t.Fatalf("metadata after rename = %v, want upstream stale identity", metadata)
	}

	session, err := readJSONObject(filepath.Join(newDir, "queens", "queen_x", "sessions", "session_1", "meta.json"))
	if err != nil {
		t.Fatalf("read session: %v", err)
	}
	if session["agent_path"] != oldDir {
		t.Fatalf("session agent_path = %v, want %q", session["agent_path"], oldDir)
	}

	worker, err := readJSONObject(filepath.Join(newDir, "workers", "worker_1", "meta.json"))
	if err != nil {
		t.Fatalf("read worker: %v", err)
	}
	if worker["colony_id"] != "old_colony" {
		t.Fatalf("worker colony_id = %v, want old_colony", worker["colony_id"])
	}
}
