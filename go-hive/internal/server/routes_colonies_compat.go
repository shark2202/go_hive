package server

// Thin parent-package aliases for the colony helpers whose single
// implementation now lives in routescolonies. The profile, tool, sentinel,
// migration and end-to-end compat surfaces keep their historical names while
// the lifecycle subpackage owns the code.

import (
	"encoding/json"
	"fmt"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routescolonies"
	"github.com/shark2202/go_hive/go-hive/internal/server/routescoloniesimport"
)

// validateColonyName keeps the package-local name for the colony lifecycle
// callers that stayed in this package; routescoloniesimport owns the single
// implementation shared with the import and lifecycle routes.
func validateColonyName(name string) string {
	return routescoloniesimport.ValidateColonyName(name)
}

func validColonyNameSegment(name string) bool {
	return routescoloniesimport.ValidColonyNameSegment(name)
}

func colonyMetadataPath(home hivehome.Home, colonyID string) string {
	return routescolonies.ColonyMetadataPath(home, colonyID)
}

func loadColonyMetadata(home hivehome.Home, colonyID string) map[string]any {
	return routescolonies.LoadColonyMetadata(home, colonyID)
}

func updateColonyMetadata(home hivehome.Home, colonyID string, updates map[string]any) (map[string]any, error) {
	return routescolonies.UpdateColonyMetadata(home, colonyID, updates)
}

func ensureMinimalColony(home hivehome.Home, colonyID, queenName string) error {
	return routescolonies.EnsureMinimalColony(home, colonyID, queenName)
}

// pythonString mirrors Python's str() as the routes historically consumed it:
// nil is "", bools are True/False, json.Number keeps its textual form and
// everything else falls back to %v. The lifecycle subpackage reads
// JSON-decoded bodies only and uses routeutil.PyStr there.
func pythonString(value any) string {
	switch typed := value.(type) {
	case nil:
		return ""
	case string:
		return typed
	case json.Number:
		return typed.String()
	case bool:
		if typed {
			return "True"
		}
		return "False"
	default:
		return fmt.Sprint(typed)
	}
}
