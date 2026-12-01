package server

// Parity: framework/server/routes_credentials.py::register_routes
//
// Composition alias for the manual local-credential add/remove pair. The
// handlers and their registry seam live in internal/server/routescredentials;
// this wrapper keeps the parent-package entry point app.go already mounts.

import (
	"net/http"

	"github.com/shark2202/go_hive/go-hive/internal/server/routescredentials"
)

// LocalCredentialRouteDeps carries the seams the local-credential routes read.
// The implementation lives in routescredentials.
type LocalCredentialRouteDeps = routescredentials.LocalCredentialRouteDeps

// RegisterLocalCredentialRoutes mounts the manual local-credential surface
// through the extracted subpackage.
func RegisterLocalCredentialRoutes(mux *http.ServeMux, deps LocalCredentialRouteDeps) {
	routescredentials.RegisterLocalCredentialRoutes(mux, deps)
}
