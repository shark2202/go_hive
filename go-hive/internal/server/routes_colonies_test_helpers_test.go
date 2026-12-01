package server

// Colony route fixtures shared by the worker-profile, tool and execution
// route tests that stayed in this package; the lifecycle and repoint route
// tests moved with routescolonies and keep their own copies.

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
)

func colonyTestDeps(t *testing.T) (ColonyRouteDeps, hivehome.Home) {
	t.Helper()
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatalf("resolve home: %v", err)
	}
	return ColonyRouteDeps{Home: home, StagingDir: filepath.Join(home.Root, "uploads")}, home
}

func colonyMux(deps ColonyRouteDeps) *http.ServeMux {
	mux := http.NewServeMux()
	RegisterColonyRoutes(mux, deps)
	return mux
}

func jsonBody(t *testing.T, value any) *bytes.Reader {
	t.Helper()
	data, err := json.Marshal(value)
	if err != nil {
		t.Fatalf("marshal: %v", err)
	}
	return bytes.NewReader(data)
}

func colonyRequest(t *testing.T, method, target string, body any) *http.Request {
	t.Helper()
	var reader *bytes.Reader
	if body == nil {
		reader = bytes.NewReader(nil)
	} else {
		reader = jsonBody(t, body)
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
