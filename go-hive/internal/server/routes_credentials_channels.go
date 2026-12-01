package server

// Parity: framework/server/channels.py::register
//
// Composition alias for the channels list route. The handler lives in
// internal/server/routescredentials; this wrapper keeps the parent-package
// entry point and deps type app.go and the channel tests already use.

import (
	"net/http"

	"github.com/shark2202/go_hive/go-hive/internal/server/routescredentials"
)

// ChannelRouteDeps carries the seams the channels route reads. The
// implementation lives in routescredentials.
type ChannelRouteDeps = routescredentials.ChannelRouteDeps

// RegisterChannelRoutes mounts the channels list route through the extracted
// subpackage.
func RegisterChannelRoutes(mux *http.ServeMux, deps ChannelRouteDeps) {
	routescredentials.RegisterChannelRoutes(mux, deps)
}
