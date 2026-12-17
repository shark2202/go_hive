package data

// The settings rows for mysql and sqlite advertise action names to the
// dashboard (credentials.GoOnlyCredentialSpecs.Tools). Those names are a second
// copy of this package's catalog, so a rename that forgets them would leave the
// dashboard pointing at actions that no longer exist — visible only as a broken
// tool list on the credentials page.

import (
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/credentials"
)

// Parity-exempt: the Go-only settings rows (mysql, sqlite) are a deliberate divergence from the Python settings surface; this pins their advertised action names.
func TestGoOnlyCredentialSpecsNameRealActions(t *testing.T) {
	if len(credentials.GoOnlyCredentialSpecs) == 0 {
		t.Fatal("GoOnlyCredentialSpecs is empty")
	}
	registry := NewRegistry()
	for _, spec := range credentials.GoOnlyCredentialSpecs {
		tool, present := registry.Lookup(spec.CredentialID)
		if !present {
			t.Fatalf("credential %q has no matching tool in the data family", spec.CredentialID)
		}
		if len(spec.Tools) != len(tool.Actions) {
			t.Fatalf("%s advertises %d actions but the tool has %d: %v",
				spec.CredentialID, len(spec.Tools), len(tool.Actions), tool.ActionNames())
		}
		for _, action := range spec.Tools {
			if _, ok := tool.Action(action); !ok {
				t.Fatalf("%s advertises unknown action %q", spec.CredentialID, action)
			}
		}
	}
}
