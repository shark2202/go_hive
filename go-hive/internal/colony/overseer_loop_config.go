package colony

import (
	"path/filepath"

	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
	"github.com/shark2202/go_hive/go-hive/internal/pyenv"
)

// overseerLoopConfig is the persistent overseer's loop profile. The overseer
// is the colony's queen, so it runs upstream's colony-queen loop config
// (selected when effective_phase == "colony"): an effectively unbounded
// 999_999-iteration loop with the 50/500 tool-call envelope. HIVE_MAX_ITER
// caps it for single-reply deployments, exactly as it caps the DM queen.
//
// Parity: core/framework/agents/queen/agent.py::queen_colony_loop_config
// Parity: core/framework/server/queen_orchestrator.py::_queen_loop (HIVE_MAX_ITER)
func overseerLoopConfig(storagePath string) agentloop.LoopConfig {
	config := agentloop.ColonyQueenLoopConfig()
	if cap, ok := hiveMaxIterCap(); ok {
		config.MaxIterations = cap
	}
	// Upstream builds the queen loop with spillover_dir=queen_dir/data; the
	// colony storage directory is the overseer's equivalent home, so an
	// oversized tool result spills there instead of staying in context.
	if storagePath != "" {
		config.SpilloverDir = filepath.Join(storagePath, "data")
	}
	return config
}

// hiveMaxIterCap reads HIVE_MAX_ITER with upstream's `.isdigit()` gate: only a
// non-empty run of decimal digits settles, with no whitespace trim and no sign.
// A parsed value must still be positive: the Go loop configs treat <=0 as
// "unset" and keep their autonomous default, while upstream's isdigit path
// would accept "0" literally. Zero is therefore a registered residual
// (go_hive/contracts/env-vars.json, p0_residuals), not a silently accepted cap.
//
// Parity: core/framework/server/queen_orchestrator.py::_queen_loop (HIVE_MAX_ITER)
func hiveMaxIterCap() (int, bool) {
	value, ok := pyenv.DigitsInt("HIVE_MAX_ITER")
	if !ok || value <= 0 {
		return 0, false
	}
	return value, true
}
