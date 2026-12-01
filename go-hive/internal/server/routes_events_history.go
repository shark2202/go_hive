package server

// Parity: framework/server/routes_sessions.py::handle_session_events_history
//
// Composition entry point for the events-history route family. The handler,
// the JSONL tail paging, the total-line scan and the large-event truncation
// live in internal/server/routeseventshistory; this wrapper projects the
// parent's queen-session directory lookup and the shared bounded history-read
// pool onto the subpackage's narrow Deps seams, so the subpackage never
// imports the server assembly package.

import (
	"net/http"

	"github.com/shark2202/go_hive/go-hive/internal/server/routeseventshistory"
)

// registerEventsHistoryRoutes mounts
// GET /api/sessions/{session_id}/events/history through the extracted
// subpackage.
func registerEventsHistoryRoutes(mux *http.ServeMux, deps SessionRouteDeps) {
	routeseventshistory.RegisterRoutes(mux, routeseventshistory.Deps{
		Home:              deps.Home,
		FindSessionDir:    FindQueenSessionDir,
		EventsReadPage:    deps.EventsReadPage,
		EventsReadTimeout: deps.EventsReadTimeout,
		ReadExecutor: func() (routeseventshistory.ReadExecutor, error) {
			return historyReadExecutor()
		},
	})
}
