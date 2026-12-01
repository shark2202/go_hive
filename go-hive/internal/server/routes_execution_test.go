package server

// Execution route fixtures shared with the cancel-flow integration test that
// stayed in this package. The execution route tests moved to routesexecution
// and keep their own copies of the request helpers; these two remain because
// chat_turn_cancel_test.go drives the root wrapper with a real *ChatRuntime.

import (
	"net/http"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
)

func executionDeps(t *testing.T) (ExecutionRouteDeps, hivehome.Home) {
	t.Helper()
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatalf("resolve home: %v", err)
	}
	return ExecutionRouteDeps{Home: home, Manager: NewSessionManager()}, home
}

func executionMux(deps ExecutionRouteDeps) *http.ServeMux {
	mux := http.NewServeMux()
	RegisterExecutionRoutes(mux, deps)
	return mux
}

// Parity-exempt: 所有 execution 路由对未知 session 的统一 404 信封（上游 resolve_session）。
func TestExecutionRoutesRejectUnknownSession(t *testing.T) {
	deps, _ := executionDeps(t)
	mux := executionMux(deps)
	for _, route := range []string{"queen-context", "record-message", "cancel-queen", "presence", "mark-colony-spawned", "compact-and-fork"} {
		recorder, body := serveColonyRequest(mux, colonyRequest(t, http.MethodPost, "/api/sessions/ghost/"+route, map[string]any{"message": "x", "colony_id": "x"}))
		if recorder.Code != http.StatusNotFound {
			t.Fatalf("%s = %d, want 404", route, recorder.Code)
		}
		expected := "Session 'ghost' not found"
		if route == "record-message" {
			expected = "session not found"
		}
		if body["error"] != expected {
			t.Fatalf("%s error = %v", route, body["error"])
		}
	}
}
