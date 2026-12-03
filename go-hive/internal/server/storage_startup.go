package server

import (
	"fmt"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/storage"
	"github.com/shark2202/go_hive/go-hive/internal/tracker"
)

// storageMigrationSteps lists the three current storage-prep steps, in the
// order startup runs them. Tests swap in stub steps to inject failures;
// production always uses the real migrations.
type storageMigrationSteps struct {
	migrateV3       func(homeRoot string) error
	migrateColonies func(homeRoot string) error
	ensureTrackers  func(coloniesDir string) ([]string, error)
}

var productionStorageMigrationSteps = storageMigrationSteps{
	migrateV3:       storage.RunMigrationV3,
	migrateColonies: storage.RunMigrationColonySessions,
	ensureTrackers:  tracker.EnsureAllColonyTrackerDBs,
}

// RunStorageStartupMigrations runs the storage prep the current Hive runtime
// performs before the server serves any session:
//
//  1. migrate_v3 — v2 home → v3 layout, marker $HIVE_HOME/.migrated-v3
//  2. migrate_colony_sessions — stray colony_fork sessions into the colony
//     tree, marker $HIVE_HOME/colonies/.migrations/colony_sessions_v1
//  3. tracker backfill — a tracker/tracker.db for every colonies/<entry>
//
// The order matters: colony_sessions reads the v3 colony layout. Every step is
// idempotent — its marker file short-circuits a re-run, so a second startup
// changes nothing. A failure in any step only calls warn and returns the
// tracker DBs ensured so far; it never aborts the caller, matching upstream's
// `logger.warning("… (non-fatal)")` semantics. The removed v1 → v2 migration
// is intentionally not part of the current-latest startup path.
//
// Parity: framework/server/session_manager.py::SessionManager.__init__
func RunStorageStartupMigrations(home hivehome.Home, warn func(string)) []string {
	return runStorageStartupMigrations(home, warn, productionStorageMigrationSteps)
}

func runStorageStartupMigrations(home hivehome.Home, warn func(string), steps storageMigrationSteps) []string {
	if home.Root == "" {
		storageWarnf(warn, "storage migrations skipped: empty hive home")
		return nil
	}
	if err := steps.migrateV3(home.Root); err != nil {
		storageWarnf(warn, "v3 migration failed (non-fatal): %v", err)
	}
	if err := steps.migrateColonies(home.Root); err != nil {
		storageWarnf(warn, "colony_sessions migration failed (non-fatal): %v", err)
	}
	ensured, err := steps.ensureTrackers(home.ColoniesDir())
	if err != nil {
		storageWarnf(warn, "tracker_db: backfill at startup failed (non-fatal): %v", err)
	}
	return ensured
}

func storageWarnf(warn func(string), format string, args ...any) {
	if warn != nil {
		warn(fmt.Sprintf(format, args...))
	}
}
