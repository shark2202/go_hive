package server

// The Models routes themselves live in internal/server/routesmodels. This file
// is the composition root's projection of the live session manager onto that
// package's narrow seam, plus the shared main-model walker the config routes
// still call.

import (
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routesmodels"
)

// modelRouteSessions projects the live SessionManager onto the narrow session
// list routesmodels walks for hot-swaps and queen-model switches.
func modelRouteSessions(manager *SessionManager) func() []routesmodels.SessionRef {
	return func() []routesmodels.SessionRef {
		if manager == nil {
			return nil
		}
		sessions := manager.ListSessions()
		refs := make([]routesmodels.SessionRef, 0, len(sessions))
		for _, session := range sessions {
			if session == nil {
				continue
			}
			refs = append(refs, routesmodels.SessionRef{
				ID:        session.ID,
				QueenName: session.QueenName,
				LLM:       session.LLM,
				Colony:    session.Colony,
			})
		}
		return refs
	}
}

// SwapMainModel reconfigures every running session (and its colony worker
// slot) onto a new main-model provider, skipping queens with a model of their
// own. This is the shared walker behind PUT /api/models/slots/llm,
// PUT /api/config/llm and PUT /api/config/llm-sections.
//
// Parity: framework/server/routes_config.py::_hot_swap_sessions
func SwapMainModel(home hivehome.Home, manager *SessionManager, fullModel string, apiKey, apiBase *string, extraBody any) int {
	if manager == nil {
		return 0
	}
	return routesmodels.SwapMainModel(home, modelRouteSessions(manager)(), fullModel, apiKey, apiBase, extraBody)
}
