package server

// Parity: framework/server/tests/test_api.py::TestCredentials

// Composition tests that stayed in the parent package after the credential
// handlers moved to internal/server/routescredentials: the shared-mux
// coexistence check and the serve-startup env bridge the CLI calls.

import (
	"net/http"
	"os"
	"path/filepath"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/credentials"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routesagents"
	"github.com/shark2202/go_hive/go-hive/internal/server/routescredentials"
)

// Parity-exempt: composition check that the credential group shares a mux with the already-ported agent routes.
func TestCredentialRoutesCoexistWithAgentRoutes(t *testing.T) {
	home := hivehome.Home{Root: t.TempDir()}
	mux := http.NewServeMux()
	routesagents.RegisterRoutes(mux, routesagents.Deps{Home: home})
	RegisterCredentialRoutes(mux, CredentialRouteDeps{Store: credentials.ForTesting(nil)})
	RegisterSoulRoutes(mux, SoulRouteDeps{Home: home})
	RegisterChannelRoutes(mux, ChannelRouteDeps{})
	for _, target := range []string{"/api/credentials", "/api/credentials/specs", "/api/channels"} {
		recorder, _ := doSessionJSON(t, mux, http.MethodGet, target, "")
		if recorder.Code != http.StatusOK {
			t.Fatalf("%s status = %d, body = %s", target, recorder.Code, recorder.Body.String())
		}
	}
}

// Parity-exempt: serve startup exports the catalog providers' saved keys before tools are built; no upstream Go startup test exists.
func TestSyncCredentialEnvExportsCatalogProviderKey(t *testing.T) {
	home := t.TempDir()
	t.Setenv("HIVE_HOME", home)
	key, err := credentials.GenerateFernetKey()
	if err != nil {
		t.Fatalf("generate key: %v", err)
	}
	t.Setenv(credentials.CredentialKeyEnvVar, key)

	specs := routescredentials.CredentialSpecsFromCatalog()
	if len(specs) == 0 {
		t.Skip("model catalog has no API-key providers")
	}
	spec := specs[0]
	if spec.EnvVar == "" || spec.CredentialID == "" {
		t.Fatalf("catalog spec = %#v", spec)
	}
	t.Setenv(spec.EnvVar, "")

	storage, err := credentials.NewEncryptedFileStorage(filepath.Join(home, "credentials"), key)
	if err != nil {
		t.Fatalf("open store: %v", err)
	}
	credential := credentials.NewCredentialObject(spec.CredentialID)
	credential.Keys.Set(credentials.NewCredentialKey("api_key", "sk-catalog-test-value"))
	if err := storage.Save(credential); err != nil {
		t.Fatalf("save credential: %v", err)
	}

	result := SyncCredentialEnv(hivehome.Home{Root: home})
	if got := os.Getenv(spec.EnvVar); got != "sk-catalog-test-value" {
		t.Fatalf("%s = %q, want the saved key", spec.EnvVar, got)
	}
	if len(result.Injected) != 1 || result.Injected[0] != spec.EnvVar {
		t.Fatalf("injected = %#v", result.Injected)
	}
}
