package routescolonies

// Parity: framework/server/routes_colonies.py::handle_delete_colony
// Parity: framework/server/routes_colonies.py::handle_rename_colony
// Parity: framework/server/routes_colonies.py::handle_reveal_colony_folder
// Parity: framework/server/routes_colonies.py::handle_scaffold_colony

import (
	"net/http"
	"os"
	"path/filepath"
	"strings"

	"github.com/shark2202/go_hive/go-hive/internal/platform"
	"github.com/shark2202/go_hive/go-hive/internal/server/routescoloniesimport"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
)

func handleDeleteColony(w http.ResponseWriter, r *http.Request, deps Deps) {
	colonyID := r.PathValue("colony_id")
	if err := routescoloniesimport.ValidateColonyName(colonyID); err != "" {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": err})
		return
	}

	purgeValue := strings.ToLower(strings.TrimSpace(r.URL.Query().Get("purge")))
	purge := purgeValue == "1" || purgeValue == "true" || purgeValue == "yes"

	colonyDir := deps.Home.ColonyDir(colonyID)
	agentDir := filepath.Join(deps.agentsDir(), colonyID)

	colonyInfo, colonyErr := os.Stat(colonyDir)
	agentInfo, agentErr := os.Stat(agentDir)
	colonyIsDir := colonyErr == nil && colonyInfo.IsDir()
	agentIsDir := agentErr == nil && agentInfo.IsDir()
	if !colonyIsDir && !agentIsDir {
		routeutil.WriteJSON(w, http.StatusOK, map[string]any{"deleted": colonyID, "purged": purge})
		return
	}

	stopSessionsUnderPaths(deps, colonyDir, agentDir)

	if purge {
		for _, dir := range []string{colonyDir, agentDir} {
			if info, err := os.Stat(dir); err == nil && info.IsDir() {
				if removeErr := os.RemoveAll(dir); removeErr != nil {
					routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{
						"error": "failed to delete colony directory: " + removeErr.Error(),
					})
					return
				}
			}
		}
		routeutil.WriteJSON(w, http.StatusOK, map[string]any{"deleted": colonyID, "purged": true})
		return
	}

	if colonyIsDir {
		if _, err := UpdateColonyMetadata(deps.Home, colonyID, map[string]any{"deleted": true}); err != nil {
			routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{
				"error": "failed to mark colony deleted: " + err.Error(),
			})
			return
		}
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{"deleted": colonyID, "purged": false})
}

func handleRenameColony(w http.ResponseWriter, r *http.Request, deps Deps) {
	oldName := r.PathValue("colony_id")
	if err := routescoloniesimport.ValidateColonyName(oldName); err != "" {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": err})
		return
	}

	decoded, err := routeutil.DecodeJSONValue(r)
	body, ok := decoded.(map[string]any)
	if err != nil || !ok {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "invalid JSON body"})
		return
	}
	newName := strings.TrimSpace(routeutil.PyStr(body["new_name"]))
	if err := routescoloniesimport.ValidateColonyName(newName); err != "" {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": err})
		return
	}
	if newName == oldName {
		routeutil.WriteJSON(w, http.StatusOK, map[string]any{"renamed": false, "old_name": oldName, "new_name": newName})
		return
	}

	oldColonyDir := deps.Home.ColonyDir(oldName)
	newColonyDir := deps.Home.ColonyDir(newName)
	agentsRoot := deps.agentsDir()
	oldAgentDir := filepath.Join(agentsRoot, oldName)
	newAgentDir := filepath.Join(agentsRoot, newName)

	if info, statErr := os.Stat(oldColonyDir); statErr != nil || !info.IsDir() {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "colony '" + oldName + "' not found"})
		return
	}
	if _, err := vacateSoftDeletedColony(deps.Home, newName); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{
			"error": "failed to clear soft-deleted colony '" + newName + "': " + err.Error(),
		})
		return
	}
	_, newColonyErr := os.Stat(newColonyDir)
	_, newAgentErr := os.Stat(newAgentDir)
	if newColonyErr == nil || newAgentErr == nil {
		routeutil.WriteJSON(w, http.StatusConflict, map[string]any{"error": "colony '" + newName + "' already exists"})
		return
	}

	stopSessionsUnderPaths(deps, oldColonyDir, oldAgentDir)

	// Parity: Python only moves the two directories. It deliberately leaves
	// metadata/session/run/worker self-references untouched; do not repair
	// them here or rename becomes a non-upstream disk-state transform.
	if err := os.Rename(oldColonyDir, newColonyDir); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{
			"error": "failed to rename colony directory: " + err.Error(),
		})
		return
	}
	if info, statErr := os.Stat(oldAgentDir); statErr == nil && info.IsDir() {
		if err := os.Rename(oldAgentDir, newAgentDir); err != nil {
			_ = os.Rename(newColonyDir, oldColonyDir)
			routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{
				"error": "failed to rename agent directory: " + err.Error(),
			})
			return
		}
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{"renamed": true, "old_name": oldName, "new_name": newName})
}

func handleRevealColonyFolder(w http.ResponseWriter, r *http.Request, deps Deps) {
	colonyID := r.PathValue("colony_id")
	if err := routescoloniesimport.ValidateColonyName(colonyID); err != "" {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": err})
		return
	}
	folder := deps.Home.ColonyDir(colonyID)
	if info, err := os.Stat(folder); err != nil || !info.IsDir() {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "colony '" + colonyID + "' not found"})
		return
	}
	reveal := deps.Reveal
	if reveal == nil {
		reveal = platform.OpenPath
	}
	if err := reveal(folder); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{"path": folder})
}

func handleScaffoldColony(w http.ResponseWriter, r *http.Request, deps Deps) {
	colonyID := r.PathValue("colony_id")
	if err := routescoloniesimport.ValidateColonyName(colonyID); err != "" {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": err})
		return
	}

	body := map[string]any{}
	if r.Body != nil && r.ContentLength != 0 {
		if decoded, err := routeutil.DecodeJSONValue(r); err == nil {
			if object, ok := decoded.(map[string]any); ok {
				body = object
			}
		}
	}
	queenName := strings.TrimSpace(routeutil.PyStr(body["queen_name"]))

	if err := ensureMinimalColony(deps.Home, colonyID, queenName); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}
	if _, err := UpdateColonyMetadata(deps.Home, colonyID, map[string]any{"scaffolded": true}); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{
			"error": "failed to mark colony scaffolded: " + err.Error(),
		})
		return
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{"colony_id": colonyID, "scaffolded": true})
}
