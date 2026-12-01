package server

// Go-side composition projection guard. The subpackage owns the route-behavior
// tests; this pins that RegisterColonyToolRoutes still projects the live
// SessionManager onto the colony Tool Library session seam, so a PATCH
// refreshes the allowlist on the real Session.Colony runtime.

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
)

type fakeWiringAllowlistColony struct {
	allowlist []string
	calls     int
}

func (f *fakeWiringAllowlistColony) StreamID() string { return "colony:my_colony" }

func (f *fakeWiringAllowlistColony) SubscribeToEvents([]eventbus.EventType, eventbus.EventHandler, ...eventbus.SubscribeOption) (string, error) {
	return "", nil
}

func (f *fakeWiringAllowlistColony) InjectInput(string, string) error { return nil }

func (f *fakeWiringAllowlistColony) SetToolAllowlist(enabled []string, _ map[string]struct{}) {
	f.allowlist = enabled
	f.calls++
}

// Parity-exempt: Go-side composition projection; the subpackage owns the route
// behavior tests, this pins the SessionManager -> SessionRef adapter that only
// exists in the parent package.
func TestColonyToolRoutesProjectLiveSessionManager(t *testing.T) {
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatalf("resolve home: %v", err)
	}
	colonyDir := filepath.Join(home.ColoniesDir(), "my_colony")
	if err := os.MkdirAll(colonyDir, 0o755); err != nil {
		t.Fatalf("mkdir colony: %v", err)
	}
	if err := os.WriteFile(filepath.Join(colonyDir, "metadata.json"), []byte(`{"colony_id":"my_colony"}`), 0o644); err != nil {
		t.Fatalf("write metadata: %v", err)
	}

	runtime := &fakeWiringAllowlistColony{}
	manager := NewSessionManager()
	manager.AddSession(&Session{ID: "sess-1", ColonyID: "my_colony", Colony: runtime})

	mux := http.NewServeMux()
	RegisterColonyToolRoutes(mux, ColonyToolsDeps{Home: home, Manager: manager})

	body, err := json.Marshal(map[string]any{"enabled_mcp_tools": []string{"read_file"}})
	if err != nil {
		t.Fatalf("marshal: %v", err)
	}
	recorder := httptest.NewRecorder()
	mux.ServeHTTP(recorder, httptest.NewRequest(http.MethodPatch, "/api/colony/my_colony/tools", bytes.NewReader(body)))
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body %s", recorder.Code, recorder.Body.String())
	}
	decoded := map[string]any{}
	if err := json.Unmarshal(recorder.Body.Bytes(), &decoded); err != nil {
		t.Fatalf("decode: %v", err)
	}
	if decoded["refreshed_runtimes"] != float64(1) {
		t.Fatalf("refreshed_runtimes = %v", decoded["refreshed_runtimes"])
	}
	if len(runtime.allowlist) != 1 || runtime.allowlist[0] != "read_file" || runtime.calls != 1 {
		t.Fatalf("runtime allowlist = %v calls %d", runtime.allowlist, runtime.calls)
	}
}
