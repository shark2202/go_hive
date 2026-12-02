package main

import (
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/credentials"
)

// Parity: core/framework/credentials/models.py::CredentialObject.provider_id
// (“str | None“) and core/framework/credentials/storage.py::
// EncryptedFileStorage._serialize_credential (“model_dump“ keeps the key as
// null when no provider is set). The single-credential cross-read used to print
// provider_id as "", which made the two implementations look different on the
// wire even though the store round-trips null to Python's None.
func TestCredentialDetailProbeNormalizesUnsetProviderID(t *testing.T) {
	key, err := credentials.GenerateFernetKey()
	if err != nil {
		t.Fatal(err)
	}
	t.Setenv(credentials.CredentialKeyEnvVar, key)
	store, err := credentials.NewEncryptedFileStorage(t.TempDir(), key)
	if err != nil {
		t.Fatal(err)
	}

	apiKey := credentials.NewCredentialObject("python_api_key")
	apiKey.Keys.Set(credentials.NewCredentialKey("api_key", "value"))
	if err := store.Save(apiKey); err != nil {
		t.Fatal(err)
	}
	loadedAPIKey, err := store.Load("python_api_key")
	if err != nil || loadedAPIKey == nil {
		t.Fatalf("load api key = %+v, %v", loadedAPIKey, err)
	}
	if got, ok := credentialDetailProbe(loadedAPIKey)["provider_id"]; !ok || got != nil {
		t.Fatalf("unset provider_id = %#v (present=%v), want explicit null", got, ok)
	}

	oauth := credentials.NewCredentialObject("python_oauth")
	oauth.CredentialType = credentials.CredentialTypeOAuth2
	oauth.ProviderID = "oauth2"
	oauth.Keys.Set(credentials.NewCredentialKey("access_token", "token"))
	if err := store.Save(oauth); err != nil {
		t.Fatal(err)
	}
	loadedOAuth, err := store.Load("python_oauth")
	if err != nil || loadedOAuth == nil {
		t.Fatalf("load oauth = %+v, %v", loadedOAuth, err)
	}
	if got := credentialDetailProbe(loadedOAuth)["provider_id"]; got != "oauth2" {
		t.Fatalf("provider_id = %#v, want oauth2", got)
	}
}
