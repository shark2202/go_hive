package routescredentials

// Regression guard for the Go-only settings rows (mysql, sqlite).
//
// Those two are the one deliberate divergence from the Python settings surface,
// so they are pinned here rather than inside the upstream-registry test — that
// test must stay a pure projection of GeneratedCredentialSpecs. The chain these
// tests protect is:
//
//	GoOnlyCredentialSpecs → /api/credentials/specs (the page renders a row)
//	                      → CredentialEnvBindings (store → env mapping)
//	                      → SyncCredentialEnv (value reaches os.Getenv)
//	                      → the tool reads it
//
// A break anywhere in the first three links leaves the page showing a row whose
// value never reaches the tool.

import (
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/credentials"
)

// Parity-exempt: the Go-only settings rows are the one deliberate divergence from the Python settings surface and are pinned here, outside the upstream-registry test.
func TestGoOnlyCredentialSpecsAreServed(t *testing.T) {
	if len(credentials.GoOnlyCredentialSpecs) == 0 {
		t.Fatal("GoOnlyCredentialSpecs is empty")
	}
	byID := credentialSpecRouteRows(t, specRouteMux(func() CredentialStore {
		return credentials.ForTesting(nil)
	}))
	for _, spec := range credentials.GoOnlyCredentialSpecs {
		row, present := byID[spec.CredentialID]
		if !present {
			t.Fatalf("%q missing from /api/credentials/specs", spec.CredentialID)
		}
		if got := row["env_var"]; got != spec.EnvVar {
			t.Fatalf("%s env_var = %v, want %q", spec.CredentialID, got, spec.EnvVar)
		}
		if got := row["credential_key"]; got != spec.CredentialKey {
			t.Fatalf("%s credential_key = %v, want %q", spec.CredentialID, got, spec.CredentialKey)
		}
		if got, ok := row["available"].(bool); !ok || got {
			t.Fatalf("%s available = %v, want false without a store entry", spec.CredentialID, row["available"])
		}
		tools := credentialRouteJSONList(t, row["tools"])
		if len(tools) != len(spec.Tools) {
			t.Fatalf("%s tools = %d, want %d", spec.CredentialID, len(tools), len(spec.Tools))
		}
		for index, want := range spec.Tools {
			if tools[index] != want {
				t.Fatalf("%s tool[%d] = %v, want %q", spec.CredentialID, index, tools[index], want)
			}
		}
	}
}

// TestGoOnlyCredentialSpecsProduceEnvBindings is the link that actually makes a
// saved value reach the tool: without a binding the store entry is never
// mirrored into the process environment, so configuredToken would still see "".
// Parity-exempt: the Go-only settings rows are the one deliberate divergence from the Python settings surface and are pinned here, outside the upstream-registry test.
func TestGoOnlyCredentialSpecsProduceEnvBindings(t *testing.T) {
	bindings := CredentialEnvBindings(CredentialSpecsFromRegistry())
	byEnv := make(map[string]credentials.EnvBinding, len(bindings))
	for _, binding := range bindings {
		byEnv[binding.EnvVar] = binding
	}
	for _, spec := range credentials.GoOnlyCredentialSpecs {
		binding, present := byEnv[spec.EnvVar]
		if !present {
			t.Fatalf("no env binding for %s (the page would save it and the tool would never see it)", spec.EnvVar)
		}
		if binding.CredentialID != spec.CredentialID {
			t.Fatalf("%s binding credential_id = %q, want %q", spec.EnvVar, binding.CredentialID, spec.CredentialID)
		}
		if binding.CredentialKey != spec.CredentialKey {
			t.Fatalf("%s binding credential_key = %q, want %q", spec.EnvVar, binding.CredentialKey, spec.CredentialKey)
		}
	}
}

// TestGoOnlyCredentialSpecsStayOutOfTheGeneratedTable: adding a row to
// GeneratedCredentialSpecs would be reverted by gen_credential_specs.py and
// would break the 118/85 upstream parity counters, so the ids must not overlap.
// Parity-exempt: the Go-only settings rows are the one deliberate divergence from the Python settings surface and are pinned here, outside the upstream-registry test.
func TestGoOnlyCredentialSpecsStayOutOfTheGeneratedTable(t *testing.T) {
	generated := make(map[string]struct{}, len(credentials.GeneratedCredentialSpecs))
	for _, spec := range credentials.GeneratedCredentialSpecs {
		generated[spec.CredentialID] = struct{}{}
	}
	for _, spec := range credentials.GoOnlyCredentialSpecs {
		if _, clash := generated[spec.CredentialID]; clash {
			t.Fatalf("%q is declared in both GoOnlyCredentialSpecs and the generated table", spec.CredentialID)
		}
	}
}
