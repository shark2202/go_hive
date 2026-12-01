package server

// Parity: framework/server/routes_colonies.py::handle_delete_colony
// Parity: framework/server/routes_colonies.py::handle_rename_colony
// Parity: framework/server/routes_colonies.py::handle_reveal_colony_folder
// Parity: framework/server/routes_colonies.py::handle_scaffold_colony
//
// Composition entry point for the colony route family. The import routes live
// in routescoloniesimport and the lifecycle routes (scaffold/delete/reveal/
// rename) live in routescolonies; this wrapper projects the live SessionManager
// onto the subpackage seams and keeps one registration entry point. The
// worker-profile routes still live in this package and are mounted here.

import (
	"net/http"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routescolonies"
	"github.com/shark2202/go_hive/go-hive/internal/server/routescoloniesimport"
)

// ColonyRouteDeps carries the filesystem home plus the two seams the colony
// lifecycle routes need: the live session registry (to stop sessions before a
// directory moves) and the OS file-manager launcher.
type ColonyRouteDeps struct {
	Home       hivehome.Home
	Manager    *SessionManager
	Reveal     func(string) error
	StagingDir string
	MaxUpload  int64
	MaxUploads int
	UploadTTL  time.Duration
	Clock      func() time.Time
	RandID     func() (string, error)
}

func RegisterColonyRoutes(mux *http.ServeMux, deps ColonyRouteDeps) {
	// The import family lives in routescoloniesimport; this wrapper projects
	// the upload seams so callers keep one registration entry point and the
	// defaults stay identical.
	routescoloniesimport.RegisterRoutes(mux, routescoloniesimport.Deps{
		Home:       deps.Home,
		StagingDir: deps.StagingDir,
		MaxUpload:  deps.MaxUpload,
		MaxUploads: deps.MaxUploads,
		UploadTTL:  deps.UploadTTL,
		Clock:      deps.Clock,
		RandID:     deps.RandID,
	})
	// The lifecycle family projects the live session store instead of exposing
	// the server package's SessionManager.
	routescolonies.RegisterRoutes(mux, routescolonies.Deps{
		Home: deps.Home,
		Sessions: func() []routescolonies.SessionRef {
			if deps.Manager == nil {
				return nil
			}
			sessions := deps.Manager.ListSessions()
			refs := make([]routescolonies.SessionRef, 0, len(sessions))
			for _, session := range sessions {
				if session == nil {
					continue
				}
				refs = append(refs, routescolonies.SessionRef{ID: session.ID, WorkerPath: session.WorkerPath})
			}
			return refs
		},
		StopSession: func(id string) {
			if deps.Manager != nil {
				deps.Manager.StopSession(id)
			}
		},
		Reveal: deps.Reveal,
	})
	mux.HandleFunc("GET /api/colonies/{colony_id}/worker_profiles", func(w http.ResponseWriter, r *http.Request) {
		handleListWorkerProfiles(w, r, deps)
	})
	mux.HandleFunc("POST /api/colonies/{colony_id}/worker_profiles", func(w http.ResponseWriter, r *http.Request) {
		handleUpsertWorkerProfile(w, r, deps)
	})
	mux.HandleFunc("DELETE /api/colonies/{colony_id}/worker_profiles/{profile_name}", func(w http.ResponseWriter, r *http.Request) {
		handleDeleteWorkerProfile(w, r, deps)
	})
}
