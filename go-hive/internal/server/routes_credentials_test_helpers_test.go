package server

// Credential route fixtures shared by the parent tests that stayed in this
// package (form submission projection, specs registry, security regression,
// and the unrelated route tables that reuse the JSON assertions). The
// routescredentials subpackage owns its own copies for the route tests that
// moved with the handlers.

import (
	"net/http"
	"testing"
)

func credentialRouteTestMux(deps CredentialRouteDeps) *http.ServeMux {
	mux := http.NewServeMux()
	RegisterCredentialRoutes(mux, deps)
	return mux
}

func credentialRouteJSONMap(t *testing.T, value any) map[string]any {
	t.Helper()
	mapping, ok := value.(map[string]any)
	if !ok {
		t.Fatalf("value is %T, want object", value)
	}
	return mapping
}

func credentialRouteJSONList(t *testing.T, value any) []any {
	t.Helper()
	list, ok := value.([]any)
	if !ok {
		t.Fatalf("value is %T, want list", value)
	}
	return list
}
