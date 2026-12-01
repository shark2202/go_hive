package server

// Parity: framework/server/routes_soul.py::register_routes
//
// Composition alias for the queen soul route family. The handlers, the soul
// view and the reflection bookkeeping live in internal/server/routescredentials;
// this wrapper keeps the server-package entry point, the deps type and the
// historical SoulRoutes name other server files and tests already use.

import (
	"net/http"

	"github.com/shark2202/go_hive/go-hive/internal/server/routescredentials"
)

// SoulRouteDeps carries the seams the soul routes read. The implementation
// lives in routescredentials.
type SoulRouteDeps = routescredentials.SoulRouteDeps

// SoulRoutes keeps the historical parent-local name for the soul route state.
type SoulRoutes = routescredentials.SoulRoutes

// RegisterSoulRoutes mounts the queen soul routes through the extracted
// subpackage.
func RegisterSoulRoutes(mux *http.ServeMux, deps SoulRouteDeps) {
	routescredentials.RegisterSoulRoutes(mux, deps)
}
