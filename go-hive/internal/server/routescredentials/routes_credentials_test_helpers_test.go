package routescredentials

// Credential route fixtures for the tests that moved with the handlers. The
// parent package keeps its own copies for the composition, form-projection,
// specs and security tests that stayed there; this projection only needs the
// subpackage's narrow Deps seams.

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/credentials"
)

type credentialRouteTestStore struct {
	ids         []string
	credentials map[string]*credentials.CredentialObject
	unreadable  map[string]bool
	saveErr     error
	deleted     map[string]bool
}

func (s *credentialRouteTestStore) ListCredentials() ([]string, error) {
	return s.ids, nil
}

func (s *credentialRouteTestStore) GetCredential(credentialID string, _ bool) (*credentials.CredentialObject, error) {
	if s.unreadable[credentialID] {
		return nil, &credentials.CredentialDecryptionError{}
	}
	return s.credentials[credentialID], nil
}

func (s *credentialRouteTestStore) SaveCredential(credential *credentials.CredentialObject) error {
	if s.saveErr != nil {
		return s.saveErr
	}
	if s.credentials == nil {
		s.credentials = map[string]*credentials.CredentialObject{}
	}
	s.credentials[credential.ID] = credential
	return nil
}

func (s *credentialRouteTestStore) DeleteCredential(credentialID string) (bool, error) {
	if s.deleted == nil {
		s.deleted = map[string]bool{}
	}
	deleted := s.deleted[credentialID]
	return deleted, nil
}

func credentialRouteTestMux(deps Deps) *http.ServeMux {
	mux := http.NewServeMux()
	RegisterRoutes(mux, deps)
	return mux
}

func credentialRouteTestObject(id string, keys map[string]string) *credentials.CredentialObject {
	credential := credentials.NewCredentialObject(id)
	names := make([]string, 0, len(keys))
	for name := range keys {
		names = append(names, name)
	}
	for _, name := range names {
		credential.Keys.Set(credentials.NewCredentialKey(name, keys[name]))
	}
	return credential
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

func doSessionJSON(t *testing.T, mux *http.ServeMux, method, target, body string) (*httptest.ResponseRecorder, map[string]any) {
	t.Helper()
	var reader *strings.Reader
	if body == "" {
		reader = strings.NewReader("")
	} else {
		reader = strings.NewReader(body)
	}
	request := httptest.NewRequest(method, target, reader)
	recorder := httptest.NewRecorder()
	mux.ServeHTTP(recorder, request)
	var decoded map[string]any
	_ = json.Unmarshal(recorder.Body.Bytes(), &decoded)
	return recorder, decoded
}
