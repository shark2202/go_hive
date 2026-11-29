package server

// Tool Library cross-tab refresh signal.
//
// Parity: framework/server/routes_queen_tools.py::_publish_tools_config_changed
// Parity: framework/server/routes_colony_tools.py::handle_patch_tools
// (TOOLS_CONFIG_CHANGED broadcast)
//
// The Tool Library is a scope editor: a PATCH/DELETE on a queen or colony
// allowlist changes what every other window viewing that scope should show.
// Upstream broadcasts on the process-global bus (not the session bus) so a
// subscriber that never opened the session still refetches.

import (
	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
)

// globalEventStreamID is the stream every process-wide broadcast rides.
// Upstream passes stream_id="global" for TOOLS_CONFIG_CHANGED.
const globalEventStreamID = "global"

// publishToolsConfigChanged broadcasts TOOLS_CONFIG_CHANGED on the global bus.
// scope is "queen" or "colony"; action is "update" (PATCH) or "reset"
// (DELETE → fall back to the role default). Callers invoke it only after the
// sidecar write succeeded, so a rejected request never reaches a subscriber.
func publishToolsConfigChanged(scope, scopeID, action string) {
	event := eventbus.NewAgentEvent(eventbus.EventToolsConfigChanged, globalEventStreamID)
	event.Data = map[string]any{
		"scope":    scope,
		"scope_id": scopeID,
		"action":   action,
	}
	eventbus.PublishGlobal(event)
}
