package server

// Parity: framework/server/routes_colony_tools.py::handle_get_tools
// Parity: framework/server/routes_colony_tools.py::handle_patch_tools
// Parity: framework/server/routes_colony_tools.py::handle_list_colonies
// Parity: framework/host/colony_tools_config.py::load_colony_tools_config
// Parity: framework/host/colony_tools_config.py::update_colony_tools_config
//
// Composition entry point for the colony Tool Library route family. The
// handlers, the tools.json sidecar and the allowlist migration live in
// routescolonytools; this wrapper projects the live SessionManager onto the
// subpackage's narrow session seam and keeps one registration entry point.

import (
	"net/http"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routescolonytools"
)

// ColonyToolsDeps carries the seams the tool-library routes read. Manager is
// used to refresh live colony runtimes; MCPCatalog is the registry snapshot
// (nil means no registry is available yet, which the route reports as stale).
type ColonyToolsDeps struct {
	Home       hivehome.Home
	Manager    *SessionManager
	MCPCatalog func() map[string][]map[string]any
	Lifecycle  func(colonyID string) []map[string]any
	Providers  func() map[string]string
	Connected  func() []string
	// PublishToolsConfigChanged broadcasts TOOLS_CONFIG_CHANGED on the global
	// bus so other Tool Library tabs viewing this colony refetch.
	PublishToolsConfigChanged func(scope, scopeID, action string)
	AppVersion                func() string
	Clock                     func() time.Time
	colonyGuard               func(colonyID string) bool
}

func RegisterColonyToolRoutes(mux *http.ServeMux, deps ColonyToolsDeps) {
	routescolonytools.RegisterRoutes(mux, routescolonytools.Deps{
		Home: deps.Home,
		// The tool-library routes only read two fields off each session: the
		// queen tool registry (catalogue + lifecycle entries) and the colony
		// runtime (allowlist refresh). Projecting them keeps the subpackage
		// independent of the server assembly package.
		Sessions: func() []routescolonytools.SessionRef {
			if deps.Manager == nil {
				return nil
			}
			sessions := deps.Manager.ListSessions()
			refs := make([]routescolonytools.SessionRef, 0, len(sessions))
			for _, session := range sessions {
				if session == nil {
					continue
				}
				refs = append(refs, routescolonytools.SessionRef{
					ColonyID:     session.ColonyID,
					ToolRegistry: session.QueenToolRegistry,
					Colony:       session.Colony,
				})
			}
			return refs
		},
		MCPCatalog:                deps.MCPCatalog,
		Lifecycle:                 deps.Lifecycle,
		Providers:                 deps.Providers,
		Connected:                 deps.Connected,
		PublishToolsConfigChanged: deps.PublishToolsConfigChanged,
		AppVersion:                deps.AppVersion,
		Clock:                     deps.Clock,
		ColonyGuard:               deps.colonyGuard,
	})
}
