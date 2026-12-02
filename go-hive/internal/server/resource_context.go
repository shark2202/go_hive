package server

// Resource context for the background resource monitor.
//
// Parity: framework/server/app.py::_runtime_resource_context
// Parity: framework/server/app.py::_resource_sampler_loop (bridge_connected)
//
// Upstream builds this block from the live SessionManager on every sampler
// tick, then adds bridge_connected from _probe_browser_bridge before handing
// it to ResourceMonitor.sample. The monitor publishes it verbatim as the
// `context` object, and the compact history copies active_workers out of it.

import "github.com/shark2202/go_hive/go-hive/internal/server/routesapp"

// browserBridgeConnected is a seam so tests can pin the probe result without a
// bridge process; production uses the same probe order as /api/browser/status.
var browserBridgeConnected = routesapp.ProbeBrowserBridgeConnected

// ResourceContext returns the cheap in-memory context that gives the raw
// resource numbers meaning: how many sessions and colonies are live, how many
// workers they are running, and whether the browser bridge has an extension.
// A nil manager degrades to zero counts; every serve path supplies one.
func ResourceContext(manager *SessionManager) map[string]any {
	sessions := 0
	activeWorkers := 0
	colonies := 0
	if manager != nil {
		live := manager.ListSessions()
		sessions = len(live)
		for _, session := range live {
			if session == nil || session.Colony == nil {
				continue
			}
			colonies++
			// ActiveWorkerCount is the same in-flight gauge upstream's
			// active_worker_count property exposes; a runtime that does not
			// implement it still counts as a colony, contributing zero workers.
			if counter, ok := session.Colony.(interface{ ActiveWorkerCount() int }); ok {
				activeWorkers += counter.ActiveWorkerCount()
			}
		}
	}
	return map[string]any{
		"sessions":         sessions,
		"active_workers":   activeWorkers,
		"colonies":         colonies,
		"bridge_connected": browserBridgeConnected(),
	}
}
