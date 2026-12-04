// Package routescolonies serves the colony lifecycle routes: scaffold, soft
// delete/purge, reveal and rename. Rename follows the Python reference by
// moving only the colony and agent directories; it deliberately leaves
// persisted self-references untouched.
// It depends on routeutil, hivehome and the routescoloniesimport validators,
// never on the parent server package.
package routescolonies

// Parity: framework/server/routes_colonies.py::handle_delete_colony
// Parity: framework/server/routes_colonies.py::handle_rename_colony
// Parity: framework/server/routes_colonies.py::handle_reveal_colony_folder
// Parity: framework/server/routes_colonies.py::handle_scaffold_colony
// Parity: framework/host/colony_metadata.py::load_colony_metadata
// Parity: framework/host/colony_metadata.py::update_colony_metadata
// Parity: framework/host/colony_metadata.py::is_colony_soft_deleted
// Parity: framework/host/colony_metadata.py::vacate_soft_deleted_colony
// Parity: framework/server/session_manager.py::_ensure_minimal_colony
// Parity: framework/utils/text.py::humanize_slug
//
// HTTP routes for the colony lifecycle. The delete route soft-deletes by
// writing metadata.json unless the caller purges, rename moves the colony and
// agent directories only, reveal opens the colony folder in the OS file
// manager, and scaffold materialises metadata.json + worker.json only. Paths,
// payload shapes, status codes and error strings mirror the aiohttp originals.

import (
	"net/http"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
)

// SessionRef is the live-session projection the delete and rename routes need
// to stop sessions whose worker lives under a directory being moved or
// removed. Keeping the seam at this shape lets the routes avoid importing the
// server package's SessionManager/Session types.
type SessionRef struct {
	ID         string
	WorkerPath string
}

// Deps carries the filesystem home plus the two seams the colony lifecycle
// routes need: the live session registry (to stop sessions before a directory
// moves) and the OS file-manager launcher. A nil Sessions hook means no
// session runtime is wired; a nil Reveal falls back to platform.OpenPath.
type Deps struct {
	Home hivehome.Home
	// Sessions returns the currently loaded sessions; nil means no session
	// runtime is wired.
	Sessions func() []SessionRef
	// StopSession stops one session before its worker directory moves or is
	// removed. Nil means there is no session runtime to stop.
	StopSession func(id string)
	// Reveal opens an existing colony folder. Nil uses platform.OpenPath.
	Reveal func(string) error
}

// RegisterRoutes mounts the four colony lifecycle routes: scaffold, delete,
// reveal and rename.
//
// Parity: framework/server/routes_colonies.py::register_routes
func RegisterRoutes(mux *http.ServeMux, deps Deps) {
	mux.HandleFunc("POST /api/colonies/{colony_id}/scaffold", func(w http.ResponseWriter, r *http.Request) {
		handleScaffoldColony(w, r, deps)
	})
	mux.HandleFunc("DELETE /api/colonies/{colony_id}", func(w http.ResponseWriter, r *http.Request) {
		handleDeleteColony(w, r, deps)
	})
	mux.HandleFunc("POST /api/colonies/{colony_id}/reveal", func(w http.ResponseWriter, r *http.Request) {
		handleRevealColonyFolder(w, r, deps)
	})
	mux.HandleFunc("POST /api/colonies/{colony_id}/rename", func(w http.ResponseWriter, r *http.Request) {
		handleRenameColony(w, r, deps)
	})
}

func (d Deps) agentsDir() string {
	return colonyAgentsDir(d.Home)
}
