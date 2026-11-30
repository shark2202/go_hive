// Package colonyfork owns the colony-fork command family: the "Create Colony"
// popup's DM fork (copy the source queen session into a new colony, compact the
// inherited transcript, snapshot the seed conversation) and the colony-phase
// lean handoff that spawns a sibling colony from a stashed task_create pivot.
//
// Parity: framework/server/routes_execution.py::fork_session_into_colony
// Parity: framework/server/routes_sessions.py::_create_colony_from_source
// Parity: framework/server/routes_sessions.py::_create_sibling_colony_from_colony
//
// It is purpose-built for internal/cli and must not import internal/cli: the
// composition root keeps the lifecycle lock, the runtime/session factories, the
// session manager and the on-disk layout helpers, and injects them through
// Deps. Every worker.json field, metadata.json field, event and error message
// stays byte-identical to the pre-split implementation; this package only moves
// code.
package colonyfork
