package routescolonies

// Parity: framework/host/colony_metadata.py::load_colony_metadata
// Parity: framework/host/colony_metadata.py::update_colony_metadata
// Parity: framework/host/colony_metadata.py::is_colony_soft_deleted
// Parity: framework/host/colony_metadata.py::vacate_soft_deleted_colony
//
// Colony metadata helpers shared by the lifecycle routes and the parent
// server package's profile/tool/migration routes (which alias them). The
// metadata document is colonies/<colony_id>/metadata.json; a missing or
// malformed document reads as an empty object, matching the Python helpers.

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
)

// ColonyMetadataPath returns the metadata.json path for one colony.
func ColonyMetadataPath(home hivehome.Home, colonyID string) string {
	return filepath.Join(home.ColoniesDir(), colonyID, "metadata.json")
}

// LoadColonyMetadata reads the colony metadata object; a missing or malformed
// document reads as an empty object.
//
// Parity: framework/host/colony_metadata.py::load_colony_metadata
func LoadColonyMetadata(home hivehome.Home, colonyID string) map[string]any {
	data, err := os.ReadFile(ColonyMetadataPath(home, colonyID))
	if err != nil {
		return map[string]any{}
	}
	decoded, err := routeutil.DecodeJSONBytes(data)
	if err != nil {
		return map[string]any{}
	}
	object, ok := decoded.(map[string]any)
	if !ok {
		return map[string]any{}
	}
	return object
}

// UpdateColonyMetadata merges updates into the colony metadata and writes it
// atomically. A colony directory that does not exist is reported with the
// Python error string.
//
// Parity: framework/host/colony_metadata.py::update_colony_metadata
func UpdateColonyMetadata(home hivehome.Home, colonyID string, updates map[string]any) (map[string]any, error) {
	path := ColonyMetadataPath(home, colonyID)
	if info, err := os.Stat(filepath.Dir(path)); err != nil || !info.IsDir() {
		return nil, errors.New("Colony '" + colonyID + "' not found")
	}
	data := map[string]any{}
	if _, err := os.Stat(path); err == nil {
		data = LoadColonyMetadata(home, colonyID)
	}
	for key, value := range updates {
		data[key] = value
	}
	if err := routeutil.WriteJSONObjectAtomic(path, data, ".metadata."); err != nil {
		return nil, err
	}
	return data, nil
}

// isColonySoftDeleted reports whether metadata.json carries the deleted flag.
//
// Parity: framework/host/colony_metadata.py::is_colony_soft_deleted
func isColonySoftDeleted(home hivehome.Home, colonyID string) bool {
	return routeutil.PyTruthy(LoadColonyMetadata(home, colonyID)["deleted"])
}

// vacateSoftDeletedColony parks a soft-deleted colony under
// <colony_id>.deleted.<n> (colonies/ and agents/ move together) so a rename
// onto its name can proceed. A live or missing colony is a no-op.
//
// Parity: framework/host/colony_metadata.py::vacate_soft_deleted_colony
func vacateSoftDeletedColony(home hivehome.Home, colonyID string) (string, error) {
	if !isColonySoftDeleted(home, colonyID) {
		return "", nil
	}
	coloniesRoot := home.ColoniesDir()
	agentsRoot := colonyAgentsDir(home)
	n := 1
	for {
		parked := fmt.Sprintf("%s.deleted.%d", colonyID, n)
		_, colonyErr := os.Stat(filepath.Join(coloniesRoot, parked))
		_, agentErr := os.Stat(filepath.Join(agentsRoot, parked))
		if errors.Is(colonyErr, os.ErrNotExist) && errors.Is(agentErr, os.ErrNotExist) {
			if err := os.Rename(filepath.Join(coloniesRoot, colonyID), filepath.Join(coloniesRoot, parked)); err != nil {
				return "", err
			}
			agentDir := filepath.Join(agentsRoot, colonyID)
			if info, err := os.Stat(agentDir); err == nil && info.IsDir() {
				if err := os.Rename(agentDir, filepath.Join(agentsRoot, parked)); err != nil {
					_ = os.Rename(filepath.Join(coloniesRoot, parked), filepath.Join(coloniesRoot, colonyID))
					return "", err
				}
			}
			return parked, nil
		}
		n++
	}
}

// colonyAgentsDir is the agents/ root that mirrors colonies/ for one home.
func colonyAgentsDir(home hivehome.Home) string {
	return filepath.Join(home.Root, "agents")
}
