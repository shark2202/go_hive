package server

// Colony-load announcement.
//
// Parity: framework/server/session_manager.py::SessionManager._emit_colony_loaded
// Parity: framework/server/session_manager.py::SessionManager.load_colony
//
// load_colony binds a colony to an existing session and then emits
// WORKER_COLONY_LOADED on the session bus, so the frontend can switch the
// conversation into colony mode without polling. The event is published once,
// only after the bind succeeded; a failed or rejected load must not announce
// anything.

import (
	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
)

// publishWorkerColonyLoaded announces a successful colony load on the session
// bus. The payload mirrors upstream: the session's bound colony id and worker
// path, with the always-empty goal and node count (upstream hardcodes both the
// same way — the colony runtime owns no graph here).
func publishWorkerColonyLoaded(session *Session) {
	if session == nil || session.EventBus == nil {
		return
	}
	event := eventbus.NewAgentEvent(eventbus.EventWorkerColonyLoaded, "queen")
	event.Data = map[string]any{
		"colony_id":  session.ColonyID,
		"agent_path": session.WorkerPath,
		"goal":       "",
		"node_count": 0,
	}
	session.EventBus.Publish(event)
}
