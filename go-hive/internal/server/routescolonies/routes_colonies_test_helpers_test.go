package routescolonies

// Colony lifecycle route fixtures. The parent package keeps its own copy for
// the worker-profile, repoint and coexistence tests that stayed there; the
// lifecycle tests own this projection so the subpackage tests only need its
// narrow Deps seams.

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
)

func colonyTestDeps(t *testing.T) (Deps, hivehome.Home) {
	t.Helper()
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatalf("resolve home: %v", err)
	}
	return Deps{Home: home}, home
}

func colonyMux(deps Deps) *http.ServeMux {
	mux := http.NewServeMux()
	RegisterRoutes(mux, deps)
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

func readJSONObject(path string) (map[string]any, error) {
	return routeutil.ReadJSONObject(path)
}
