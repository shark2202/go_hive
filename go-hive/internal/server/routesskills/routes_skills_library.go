package routesskills

import (
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"sort"

	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
	"github.com/shark2202/go_hive/go-hive/internal/skills"
)

// ---------------------------------------------------------------------------
// Aggregated library
// ---------------------------------------------------------------------------

// Parity: core/framework/server/routes_skills.py::handle_list_all_skills
func (d Deps) handleListAllSkills(w http.ResponseWriter, r *http.Request) {
	queenIDs := d.queenIDs()
	colonyIDs := d.colonyIDs()
	stores := make(map[string]*skills.SkillOverrideStore, len(queenIDs))
	for _, queenID := range queenIDs {
		stores[queenID] = skills.LoadSkillOverrideStore(
			filepath.Join(d.Home.QueenDir(queenID), "skills_overrides.json"),
			"queen:"+queenID,
		)
	}
	colonyQueens := make(map[string]*string, len(colonyIDs))
	for _, colony := range colonyIDs {
		colonyQueens[colony] = d.colonyQueenID(colony)
	}
	discovered := skills.NewSkillDiscovery(skills.DiscoveryConfig{
		HomeDir:     d.userHomeDir(),
		HiveHome:    d.Home.Root,
		ExtraScopes: d.allScopeExtras(),
	}).Discover()

	rows := []map[string]any{}
	for _, skill := range discovered {
		visibleQueens := []string{}
		for _, queenID := range queenIDs {
			if skillsRouteEffectiveEnabled(skill, stores[queenID]) {
				visibleQueens = append(visibleQueens, queenID)
			}
		}
		visibleColonies := []string{}
		for _, colony := range colonyIDs {
			var store *skills.SkillOverrideStore
			if queenID := colonyQueens[colony]; queenID != nil {
				store = stores[*queenID]
			}
			if skillsRouteEffectiveEnabled(skill, store) {
				visibleColonies = append(visibleColonies, colony)
			}
		}
		sort.Strings(visibleQueens)
		sort.Strings(visibleColonies)

		owner := skillsRouteOwnerFor(skill)
		var provenanceStore *skills.SkillOverrideStore
		if owner != nil && owner.Type == "queen" {
			provenanceStore = stores[owner.ID]
		}
		provenance, _ := skillsRouteResolveProvenance(skill, provenanceStore)
		_, editable := skillsRouteEditableProvenance[provenance]
		rows = append(rows, map[string]any{
			"name":               skill.Name,
			"description":        skill.Description,
			"source_scope":       skill.SourceScope,
			"provenance":         string(provenance),
			"owner":              owner.dict(),
			"visible_to":         map[string]any{"queens": visibleQueens, "colonies": visibleColonies},
			"enabled_by_default": true,
			"editable":           editable,
			"deletable":          editable,
			"location":           skill.Location,
			"visibility":         skill.Visibility,
		})
	}
	sort.SliceStable(rows, func(i, j int) bool {
		left, _ := rows[i]["name"].(string)
		right, _ := rows[j]["name"].(string)
		return left < right
	})

	queens := make([]map[string]any, 0, len(queenIDs))
	for _, queenID := range queenIDs {
		queens = append(queens, map[string]any{"id": queenID, "name": queenID})
	}
	colonies := make([]map[string]any, 0, len(colonyIDs))
	for _, colony := range colonyIDs {
		var queenID any
		if value := colonyQueens[colony]; value != nil {
			queenID = *value
		}
		colonies = append(colonies, map[string]any{"name": colony, "queen_id": queenID})
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{
		"skills":   rows,
		"queens":   queens,
		"colonies": colonies,
	})
}

// Parity: core/framework/server/routes_skills.py::handle_list_scopes
func (d Deps) handleListScopes(w http.ResponseWriter, r *http.Request) {
	queens := []map[string]any{}
	for _, queenID := range d.queenIDs() {
		queens = append(queens, map[string]any{"id": queenID, "name": queenID})
	}
	colonies := []map[string]any{}
	for _, colony := range d.colonyIDs() {
		var queenID any
		if value := d.colonyQueenID(colony); value != nil {
			queenID = *value
		}
		colonies = append(colonies, map[string]any{"name": colony, "queen_id": queenID})
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{"queens": queens, "colonies": colonies})
}

// Parity: core/framework/server/routes_skills.py::handle_get_skill_detail
func (d Deps) handleGetSkillDetail(w http.ResponseWriter, r *http.Request) {
	skillName := r.PathValue("skill_name")
	name, errMsg := skills.ValidateSkillName(skillName)
	if errMsg != "" || name == "" {
		skillsRouteError(w, http.StatusBadRequest, errMsg)
		return
	}
	manager := d.buildAdminManager("", "", d.allScopeExtras())
	for _, skill := range manager.EnumerateSkillsWithSource() {
		if skill.Name != name {
			continue
		}
		body, readErr := os.ReadFile(skill.Location)
		if readErr != nil {
			skillsRouteError(w, http.StatusInternalServerError,
				fmt.Sprintf("failed to read %s: %v", skill.Location, readErr))
			return
		}
		routeutil.WriteJSON(w, http.StatusOK, map[string]any{
			"name":         skill.Name,
			"description":  skill.Description,
			"source_scope": skill.SourceScope,
			"location":     skill.Location,
			"base_dir":     skill.BaseDir,
			"body":         string(body),
			"visibility":   skill.Visibility,
		})
		return
	}
	skillsRouteError(w, http.StatusNotFound, fmt.Sprintf("skill '%s' not found", name))
}
