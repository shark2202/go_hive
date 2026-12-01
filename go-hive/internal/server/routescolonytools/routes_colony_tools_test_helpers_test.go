package routescolonytools

// Colony Tool Library test fixtures. The parent package keeps its own copies
// for the coexistence and wiring tests that stayed there; the tool-library
// tests own this projection so the subpackage tests only need its narrow Deps
// seams.

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
)

func colonyRequest(t *testing.T, method, target string, body any) *http.Request {
	t.Helper()
	var reader *bytes.Reader
	if body == nil {
		reader = bytes.NewReader(nil)
	} else {
		data, err := json.Marshal(body)
		if err != nil {
			t.Fatalf("marshal: %v", err)
		}
		reader = bytes.NewReader(data)
	}
	return httptest.NewRequest(method, target, reader)
}

func serveColonyRequest(mux *http.ServeMux, request *http.Request) (*httptest.ResponseRecorder, map[string]any) {
	recorder := httptest.NewRecorder()
	mux.ServeHTTP(recorder, request)
	decoded := map[string]any{}
	_ = json.Unmarshal(recorder.Body.Bytes(), &decoded)
	return recorder, decoded
}

func readJSONObject(path string) (map[string]any, error) {
	return routeutil.ReadJSONObject(path)
}

func colonyToolsDeps(t *testing.T) (Deps, hivehome.Home) {
	t.Helper()
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatalf("resolve home: %v", err)
	}
	return Deps{Home: home}, home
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

func colonyToolsMux(deps Deps) *http.ServeMux {
	mux := http.NewServeMux()
	RegisterRoutes(mux, deps)
	return mux
}
