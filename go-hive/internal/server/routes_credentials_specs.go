package server

// Parity: tools/src/aden_tools/credentials/__init__.py::CREDENTIAL_SPECS
// Parity: framework/server/routes_credentials.py::handle_list_specs
//
// Composition alias for the registry-backed settings spec rows. The projection
// lives in internal/server/routescredentials; this wrapper keeps the
// parent-package entry point app.go and the credential event hook read.

import (
	"github.com/shark2202/go_hive/go-hive/internal/server/routescredentials"
)

// credentialSpecsFromRegistry keeps the historical parent-local name for the
// settings credential rows the specs route serves.
func credentialSpecsFromRegistry() []CredentialSpecView {
	return routescredentials.CredentialSpecsFromRegistry()
}
