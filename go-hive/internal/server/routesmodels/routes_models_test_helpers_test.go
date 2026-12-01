package routesmodels

// Model route fixtures for the tests that moved with the handlers. They keep
// the narrow Deps seams the subpackage exposes: an in-memory credential store,
// the real configuration.json writer shape, and a session-list projection that
// needs no parent SessionManager.

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/credentials"
	"github.com/shark2202/go_hive/go-hive/internal/hiveconf"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
)

type fakeModelKeyStore struct {
	saved map[string]string
}

func newFakeModelKeyStore() *fakeModelKeyStore {
	return &fakeModelKeyStore{saved: map[string]string{}}
}

func (s *fakeModelKeyStore) SaveCredential(credential *credentials.CredentialObject) error {
	value, _ := credential.GetKeyValue("api_key")
	s.saved[credential.ID] = value
	return nil
}

func (s *fakeModelKeyStore) DeleteCredential(credentialID string) (bool, error) {
	_, found := s.saved[credentialID]
	delete(s.saved, credentialID)
	return found, nil
}

type modelReconfigureCall struct {
	Model   string
	APIKey  *string
	APIBase *string
	Extra   any
}

type fakeModelProvider struct {
	calls []modelReconfigureCall
}

func (p *fakeModelProvider) Reconfigure(fullModel string, apiKey, apiBase *string, extraBody any) {
	p.calls = append(p.calls, modelReconfigureCall{Model: fullModel, APIKey: apiKey, APIBase: apiBase, Extra: extraBody})
}

func modelTestHome(t *testing.T) hivehome.Home {
	t.Helper()
	root := t.TempDir()
	t.Setenv("HIVE_HOME", root)
	llm.Forget(llm.Magpie)
	llm.Forget("ollama")
	t.Cleanup(func() {
		llm.Forget(llm.Magpie)
		llm.Forget("ollama")
	})
	return hivehome.Home{Root: root}
}

func writeModelTestConfig(t *testing.T, home hivehome.Home, config map[string]any) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(home.ConfigurationFile()), 0o755); err != nil {
		t.Fatalf("mkdir home: %v", err)
	}
	data, err := json.MarshalIndent(config, "", "  ")
	if err != nil {
		t.Fatalf("marshal config: %v", err)
	}
	if err := os.WriteFile(home.ConfigurationFile(), append(data, '\n'), 0o644); err != nil {
		t.Fatalf("write config: %v", err)
	}
}

func readModelTestConfig(t *testing.T, home hivehome.Home) map[string]any {
	t.Helper()
	data, err := os.ReadFile(home.ConfigurationFile())
	if err != nil {
		t.Fatalf("read config: %v", err)
	}
	var config map[string]any
	if err := json.Unmarshal(data, &config); err != nil {
		t.Fatalf("decode config: %v", err)
	}
	return config
}

// mutateModelTestConfig mirrors the parent package's MutateHiveConfig: read
// through hiveconf (JSON numbers stay json.Number), apply the mutation and
// replace the file atomically enough for a test home.
func mutateModelTestConfig(home hivehome.Home, mutate func(map[string]any) bool) error {
	config := hiveconf.Load(home)
	if !mutate(config) {
		return nil
	}
	data, err := json.MarshalIndent(config, "", "  ")
	if err != nil {
		return err
	}
	data = append(data, '\n')
	if err := os.MkdirAll(filepath.Dir(home.ConfigurationFile()), 0o755); err != nil {
		return err
	}
	return os.WriteFile(home.ConfigurationFile(), data, 0o644)
}

func modelTestWireWrites(deps *Deps) {
	home := deps.Home
	if deps.MutateConfig == nil {
		deps.MutateConfig = func(mutate func(map[string]any) bool) error {
			return mutateModelTestConfig(home, mutate)
		}
	}
	if deps.Reconfigure == nil {
		endpointKey := deps.EndpointKey
		if endpointKey == nil {
			endpointKey = llm.KeyFor
		}
		llmDeps := deps.LLM
		deps.Reconfigure = func(holder any, callbackHome hivehome.Home, section map[string]any) bool {
			recon := Deps{
				Home:        callbackHome,
				LLM:         llmDeps.withDefaults(callbackHome),
				EndpointKey: endpointKey,
			}
			return reconfigureTestSection(recon, holder, section)
		}
	}
}

// reconfigureTestSection is the test-side stand-in for the parent's
// ReconfigureSection: it rebuilds the fake provider from the written section
// with the same model/base/extra_body the production walker would pass.
func reconfigureTestSection(deps Deps, holder any, section map[string]any) bool {
	reconfigurable, ok := holder.(SessionModelReconfigurer)
	if !ok || section == nil || !sectionConfigured(section) {
		return false
	}
	apiKey := sectionAPIKey(deps, section)
	var apiBase *string
	if base := modelSectionString(section, "api_base"); base != "" {
		apiBase = &base
	}
	reconfigurable.Reconfigure(sectionFullModel(section), apiKey, apiBase, section["extra_body"])
	return true
}

func modelTestDeps(home hivehome.Home, store *fakeModelKeyStore) Deps {
	deps := Deps{Home: home}
	if store != nil {
		deps.Credentials = func() CredentialStore { return store }
		deps.StoredKey = func(name string) (string, bool) {
			value, found := store.saved[llm.CredentialID(name)]
			return value, found
		}
		deps.EndpointKey = func(name string) string {
			if value, found := store.saved[llm.CredentialID(name)]; found {
				return value
			}
			if name == llm.Magpie {
				return "magpie"
			}
			return "no-key"
		}
	}
	modelTestWireWrites(&deps)
	return deps
}

func modelTestMux(deps Deps) *http.ServeMux {
	mux := http.NewServeMux()
	RegisterRoutes(mux, deps)
	return mux
}

func modelRequest(t *testing.T, mux *http.ServeMux, method, target, body string) *httptest.ResponseRecorder {
	t.Helper()
	var reader io.Reader
	if body != "" {
		reader = strings.NewReader(body)
	}
	recorder := httptest.NewRecorder()
	mux.ServeHTTP(recorder, httptest.NewRequest(method, target, reader))
	return recorder
}

func decodeModelBody(t *testing.T, recorder *httptest.ResponseRecorder) map[string]any {
	t.Helper()
	var body map[string]any
	if err := json.Unmarshal(recorder.Body.Bytes(), &body); err != nil {
		t.Fatalf("decode body %q: %v", recorder.Body.String(), err)
	}
	return body
}

var modelGatewayModels = []map[string]any{
	{"id": "kimi/k3", "context_length": 262144, "magpie_label": "Kimi K3 · Moonshot"},
	{"id": "deepseek/deepseek-v4-pro"},
	{"id": "group/opus-anywhere"},
}

func newModelGateway(t *testing.T) (*httptest.Server, *[]string) {
	t.Helper()
	seen := &[]string{}
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/models" {
			http.NotFound(w, r)
			return
		}
		*seen = append(*seen, r.Header.Get("Authorization"))
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{"data": modelGatewayModels})
	}))
	t.Cleanup(server.Close)
	return server, seen
}

func gatewayBase(server *httptest.Server) string { return server.URL + "/v1" }
