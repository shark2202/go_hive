// Package routesskills serves the per-queen skill control routes and the
// aggregated skills library route family. It depends on routeutil and the Deps
// callback seams, never on the parent server package.
package routesskills

// Parity: core/framework/server/routes_skills.py::register_routes
//
// HTTP routes for per-queen skill control and the aggregated skills library.
// Paths, payload shapes, status codes and error strings mirror the aiohttp
// originals so the dashboard's skills API behaves the same over the Go
// runtime. The handlers read and write the same on-disk layout the skills
// package already owns: <queen>/skills, <queen>/skills_overrides.json and
// <HIVE_HOME>/skills.

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
	"github.com/shark2202/go_hive/go-hive/internal/skills"
)

const skillsRouteMaxUploadBytes = 2 * 1024 * 1024

var (
	skillsRouteZipMagic           = []byte("PK\x03\x04")
	skillsRouteSessionIDPattern   = regexp.MustCompile(`^[A-Za-z0-9_-]+$`)
	skillsRouteDescriptionLine    = regexp.MustCompile(`(?m)^description:\s*(.+)$`)
	skillsRouteFrontmatterName    = regexp.MustCompile(`(?m)^name:\s*.+$`)
	skillsRouteEditableProvenance = map[skills.Provenance]struct{}{
		skills.ProvenanceUserUICreated: {},
		skills.ProvenanceQueenCreated:  {},
		skills.ProvenanceLearned:       {},
	}
)

// SessionRef is the live-session projection the install-decision route needs.
// Building it at the composition root keeps this package off the server
// package's Session/QueenExecutor types while preserving the exact inputs the
// route reads: the session id, its queen directory, the event bus, and the
// queen-node injection the decision note uses.
type SessionRef struct {
	ID       string
	QueenDir string
	EventBus *eventbus.EventBus
	// TellQueen delivers a note to the queen's live node. Nil means the
	// session has no executor to inject into.
	TellQueen func(message string) bool
}

// Deps carries the seams the skills routes need. Home drives the on-disk
// layout; the callbacks project live sessions onto the narrow shapes above so
// this package never imports the server assembly package. A nil callback
// leaves the corresponding path at its non-live fallback.
type Deps struct {
	Home hivehome.Home
	// UserHome overrides the home directory discovery scans for ~/.agents
	// skills. Empty means os.UserHomeDir; tests pin it to an isolated dir.
	UserHome string
	// GetSession returns the live session with this id, nil when none is
	// loaded.
	GetSession func(id string) *SessionRef
	// LiveSkills returns the reload-facing view of the live sessions; nil
	// leaves the reload fan-out empty.
	LiveSkills func() skills.LiveSessionManager
	// FindSessionDir resolves a stored session's queen directory for a session
	// that is not live. Nil disables the on-disk fallback (404).
	FindSessionDir func(home hivehome.Home, sessionID string) (string, error)
}

// Parity: core/framework/server/routes_skills.py::register_routes
func RegisterRoutes(mux *http.ServeMux, deps Deps) {
	mux.HandleFunc("GET /api/queen/{queen_id}/skills", deps.handleListQueenSkills)
	mux.HandleFunc("POST /api/queen/{queen_id}/skills", deps.handleCreateQueenSkill)
	mux.HandleFunc("PATCH /api/queen/{queen_id}/skills/{skill_name}", deps.handlePatchQueenSkill)
	mux.HandleFunc("GET /api/queen/{queen_id}/skills/{skill_name}/body", deps.handleGetQueenSkillBody)
	mux.HandleFunc("PUT /api/queen/{queen_id}/skills/{skill_name}/body", deps.handlePutQueenSkillBody)
	mux.HandleFunc("POST /api/queen/{queen_id}/skills/{skill_name}/rename", deps.handleRenameQueenSkill)
	mux.HandleFunc("DELETE /api/queen/{queen_id}/skills/{skill_name}", deps.handleDeleteQueenSkill)
	mux.HandleFunc("POST /api/queen/{queen_id}/skills/reload", deps.handleReloadQueenSkills)

	mux.HandleFunc("GET /api/sessions/{session_id}/skill-installs", deps.handleListSkillInstalls)
	mux.HandleFunc("POST /api/sessions/{session_id}/skill-installs/{request_id}", deps.handleDecideSkillInstall)

	mux.HandleFunc("GET /api/skills", deps.handleListAllSkills)
	mux.HandleFunc("GET /api/skills/scopes", deps.handleListScopes)
	mux.HandleFunc("POST /api/skills/reload", deps.handleReloadLibrarySkills)
	mux.HandleFunc("POST /api/skills/upload", deps.handleUploadSkill)
	mux.HandleFunc("GET /api/skills/{skill_name}", deps.handleGetSkillDetail)
}

// ---------------------------------------------------------------------------
// Scope resolution
// ---------------------------------------------------------------------------

type skillsRouteQueenScope struct {
	queenID  string
	writeDir string
	store    *skills.SkillOverrideStore
	manager  *skills.SkillsManager
}

func (d Deps) userHomeDir() string {
	if d.UserHome != "" {
		return d.UserHome
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return ""
	}
	return home
}

// queenScope mirrors _queen_scope: an existing queen directory resolves to her
// write dir, override store and a freshly loaded admin manager. Unknown ids
// return nil so the caller can answer 404.
func (d Deps) queenScope(queenID string) *skillsRouteQueenScope {
	queenHome, ok := d.queenHome(queenID)
	if !ok {
		return nil
	}
	info, err := os.Stat(queenHome)
	if err != nil || !info.IsDir() {
		return nil
	}
	overridesPath := filepath.Join(queenHome, "skills_overrides.json")
	writeDir := filepath.Join(queenHome, "skills")
	store := skills.LoadSkillOverrideStore(overridesPath, "queen:"+queenID)
	manager := d.buildAdminManager(queenID, overridesPath, []skills.ExtraScope{
		{Directory: writeDir, Label: "queen_ui", Priority: 2},
	})
	return &skillsRouteQueenScope{
		queenID:  queenID,
		writeDir: writeDir,
		store:    store,
		manager:  manager,
	}
}

// queenHome keeps an id from stepping outside the queens tree. Upstream joins
// the raw path segment; the Go mux hands us the same segment, so an extra
// containment check costs nothing and rejects ".."/absolute ids.
func (d Deps) queenHome(queenID string) (string, bool) {
	if queenID == "" {
		return "", false
	}
	queensDir := d.Home.QueensDir()
	candidate := filepath.Join(queensDir, queenID)
	rel, err := filepath.Rel(queensDir, candidate)
	if err != nil || rel == "." || rel == "" || filepath.IsAbs(rel) ||
		rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
		return "", false
	}
	return candidate, true
}

func (d Deps) buildAdminManager(queenID, overridesPath string, extras []skills.ExtraScope) *skills.SkillsManager {
	manager := skills.NewSkillsManager(&skills.SkillsManagerConfig{
		SkillsConfig:           skills.NewSkillsConfig(),
		ProjectRoot:            "",
		SkipCommunityDiscovery: true,
		Interactive:            false,
		QueenID:                queenID,
		QueenOverridesPath:     overridesPath,
		ExtraScopeDirs:         extras,
		HomeDir:                d.userHomeDir(),
		HiveHome:               d.Home.Root,
	})
	manager.Load()
	return manager
}

func (d Deps) queenIDs() []string {
	ids := []string{}
	entries, err := os.ReadDir(d.Home.QueensDir())
	if err != nil {
		return ids
	}
	for _, entry := range entries {
		info, statErr := os.Stat(filepath.Join(d.Home.QueensDir(), entry.Name()))
		if statErr != nil || !info.IsDir() {
			continue
		}
		profile := filepath.Join(d.Home.QueensDir(), entry.Name(), "profile.yaml")
		if profileInfo, profileErr := os.Stat(profile); profileErr == nil && !profileInfo.IsDir() {
			ids = append(ids, entry.Name())
		}
	}
	sort.Strings(ids)
	return ids
}

func (d Deps) colonyIDs() []string {
	ids := []string{}
	entries, err := os.ReadDir(d.Home.ColoniesDir())
	if err != nil {
		return ids
	}
	for _, entry := range entries {
		info, statErr := os.Stat(filepath.Join(d.Home.ColoniesDir(), entry.Name()))
		if statErr == nil && info.IsDir() {
			ids = append(ids, entry.Name())
		}
	}
	sort.Strings(ids)
	return ids
}

// colonyQueenID reads metadata.json's queen_name, treating "" as absent.
func (d Deps) colonyQueenID(colonyName string) *string {
	data, err := os.ReadFile(filepath.Join(d.Home.ColoniesDir(), colonyName, "metadata.json"))
	if err != nil {
		return nil
	}
	var meta map[string]any
	if json.Unmarshal(data, &meta) != nil || meta == nil {
		return nil
	}
	queenName, _ := meta["queen_name"].(string)
	if queenName == "" {
		return nil
	}
	return &queenName
}

// Parity: core/framework/server/routes_skills.py::_all_scope_extras
func (d Deps) allScopeExtras() []skills.ExtraScope {
	extras := []skills.ExtraScope{}
	for _, queenID := range d.queenIDs() {
		extras = append(extras, skills.ExtraScope{
			Directory: filepath.Join(d.Home.QueenDir(queenID), "skills"),
			Label:     "queen_ui",
			Priority:  2,
		})
	}
	for _, colony := range d.colonyIDs() {
		colonyDir := filepath.Join(d.Home.ColoniesDir(), colony)
		extras = append(extras, skills.ExtraScope{
			Directory: filepath.Join(colonyDir, "skills"),
			Label:     "colony_ui",
			Priority:  3,
		})
		extras = append(extras, skills.ExtraScope{
			Directory: filepath.Join(colonyDir, ".hive", "skills"),
			Label:     "colony_ui",
			Priority:  3,
		})
	}
	return extras
}

// ---------------------------------------------------------------------------
// Serializers
// ---------------------------------------------------------------------------

// Parity: core/framework/server/routes_skills.py::_resolve_provenance
func skillsRouteResolveProvenance(skill *skills.ParsedSkill, store *skills.SkillOverrideStore) (skills.Provenance, *skills.OverrideEntry) {
	var storeEntry *skills.OverrideEntry
	if store != nil {
		if entry := store.Get(skill.Name); entry != nil {
			storeEntry = entry
			stamped := entry.Provenance
			if stamped == skills.ProvenanceFramework && skill.SourceScope != "framework" {
				stamped = skills.ProvenanceOther
			}
			if stamped != skills.ProvenanceOther {
				return stamped, entry
			}
		}
	}
	switch skill.SourceScope {
	case "framework":
		return skills.ProvenanceFramework, storeEntry
	case "preset":
		return skills.ProvenancePreset, storeEntry
	case "user":
		return skills.ProvenanceUserDropped, storeEntry
	case "queen_ui":
		return skills.ProvenanceUserUICreated, storeEntry
	case "colony_ui":
		return skills.ProvenanceQueenCreated, storeEntry
	default:
		return skills.ProvenanceProjectDropped, storeEntry
	}
}

// Parity: core/framework/server/routes_skills.py::_effective_enabled
func skillsRouteEffectiveEnabled(skill *skills.ParsedSkill, store *skills.SkillOverrideStore) bool {
	if store != nil {
		if entry := store.Get(skill.Name); entry != nil && entry.Enabled != nil {
			return *entry.Enabled
		}
	}
	if skill.SourceScope == "preset" {
		return false
	}
	if store != nil && store.AllDefaultsDisabled && skill.SourceScope == "framework" {
		return false
	}
	return true
}

// Parity: core/framework/server/routes_skills.py::_serialize_skill
func skillsRouteSerializeSkill(skill *skills.ParsedSkill, store *skills.SkillOverrideStore) map[string]any {
	provenance, entry := skillsRouteResolveProvenance(skill, store)
	_, editable := skillsRouteEditableProvenance[provenance]
	paramOverrides := map[string]any{}
	var trust any
	var createdAt any
	var createdBy any
	var notes any
	if entry != nil {
		for key, value := range entry.ParamOverrides {
			paramOverrides[key] = value
		}
		trust = entry.Trust
		if entry.CreatedAt != nil {
			createdAt = skillsRoutePythonISO(*entry.CreatedAt)
		}
		createdBy = entry.CreatedBy
		notes = entry.Notes
	}
	return map[string]any{
		"name":            skill.Name,
		"description":     skill.Description,
		"source_scope":    skill.SourceScope,
		"provenance":      string(provenance),
		"enabled":         skillsRouteEffectiveEnabled(skill, store),
		"editable":        editable,
		"deletable":       editable,
		"location":        skill.Location,
		"base_dir":        skill.BaseDir,
		"visibility":      skill.Visibility,
		"trust":           trust,
		"created_at":      createdAt,
		"created_by":      createdBy,
		"notes":           notes,
		"param_overrides": paramOverrides,
	}
}

// skillsRoutePythonISO renders a timestamp the way datetime.isoformat() does
// for an aware UTC value: +00:00, and microseconds only when non-zero.
func skillsRoutePythonISO(value time.Time) string {
	utc := value.UTC()
	out := utc.Format("2006-01-02T15:04:05")
	if micros := utc.Nanosecond() / 1000; micros != 0 {
		out += fmt.Sprintf(".%06d", micros)
	}
	return out + "+00:00"
}

type skillsRouteOwner struct {
	Type string
	ID   string
}

func (o *skillsRouteOwner) dict() map[string]any {
	if o == nil {
		return nil
	}
	return map[string]any{"type": o.Type, "id": o.ID, "name": o.ID}
}

// Parity: core/framework/server/routes_skills.py::handle_list_all_skills
func skillsRouteOwnerFor(skill *skills.ParsedSkill) *skillsRouteOwner {
	parts := strings.Split(filepath.ToSlash(skill.BaseDir), "/")
	if skill.SourceScope == "queen_ui" {
		for index, part := range parts {
			if part == "queens" && index+1 < len(parts) {
				return &skillsRouteOwner{Type: "queen", ID: parts[index+1]}
			}
		}
	}
	if skill.SourceScope == "colony_ui" {
		for index, part := range parts {
			if part == "colonies" && index+1 < len(parts) {
				return &skillsRouteOwner{Type: "colony", ID: parts[index+1]}
			}
		}
	}
	return nil
}

// ---------------------------------------------------------------------------
// Per-queen handlers
// ---------------------------------------------------------------------------

// Parity: core/framework/server/routes_skills.py::handle_list_queen_skills
func (d Deps) handleListQueenSkills(w http.ResponseWriter, r *http.Request) {
	queenID := r.PathValue("queen_id")
	scope := d.queenScope(queenID)
	if scope == nil {
		skillsRouteError(w, http.StatusNotFound, fmt.Sprintf("queen '%s' not found", queenID))
		return
	}
	rows := []map[string]any{}
	for _, skill := range scope.manager.EnumerateSkillsWithSource() {
		rows = append(rows, skillsRouteSerializeSkill(skill, scope.store))
	}
	sort.SliceStable(rows, func(i, j int) bool {
		left, _ := rows[i]["name"].(string)
		right, _ := rows[j]["name"].(string)
		return left < right
	})
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{
		"queen_id":              queenID,
		"all_defaults_disabled": scope.store.AllDefaultsDisabled,
		"skills":                rows,
	})
}

// Parity: core/framework/server/routes_skills.py::handle_create_queen_skill
func (d Deps) handleCreateQueenSkill(w http.ResponseWriter, r *http.Request) {
	queenID := r.PathValue("queen_id")
	scope := d.queenScope(queenID)
	if scope == nil {
		skillsRouteError(w, http.StatusNotFound, "queen not found")
		return
	}
	payload, ok := skillsRouteDecodeJSONBody(r)
	if !ok {
		skillsRouteError(w, http.StatusBadRequest, "invalid JSON body")
		return
	}
	status, body := d.createQueenSkill(scope, payload, skillsRouteRequesterID(r))
	routeutil.WriteJSON(w, status, body)
}

func (d Deps) createQueenSkill(scope *skillsRouteQueenScope, payload map[string]any, userID string) (int, map[string]any) {
	draft, errMsg := skills.BuildSkillDraft(
		skillsRouteStringValue(payload["name"]),
		skillsRouteStringValue(payload["description"]),
		skillsRouteStringValue(payload["body"]),
		payload["files"],
	)
	if errMsg != "" || draft == nil {
		return http.StatusBadRequest, skillsRouteErrorBody(errMsg)
	}
	replaceExisting := false
	if raw, present := payload["replace_existing"]; present {
		replaceExisting = routeutil.PyTruthy(raw)
	}
	installed, writeErr, replaced := skills.WriteSkill(draft, scope.writeDir, replaceExisting)
	if writeErr != "" || installed == "" {
		status := http.StatusInternalServerError
		if strings.Contains(writeErr, "already exists") {
			status = http.StatusConflict
		}
		return status, skillsRouteErrorBody(writeErr)
	}
	enabled := true
	if raw, present := payload["enabled"]; present {
		enabled = routeutil.PyTruthy(raw)
	}
	var notes *string
	if text, ok := payload["notes"].(string); ok {
		notes = &text
	}
	now := skills.UTCNow()
	scope.store.Upsert(draft.Name, &skills.OverrideEntry{
		Enabled:    &enabled,
		Provenance: skills.ProvenanceUserUICreated,
		CreatedAt:  &now,
		CreatedBy:  &userID,
		Notes:      notes,
	})
	if err := scope.store.Save(); err != nil {
		return http.StatusInternalServerError, skillsRouteErrorBody(err.Error())
	}
	d.reloadQueenSkills(scope)
	return http.StatusCreated, map[string]any{
		"name":           draft.Name,
		"installed_path": installed,
		"replaced":       replaced,
		"enabled":        enabled,
		"provenance":     string(skills.ProvenanceUserUICreated),
	}
}

// Parity: core/framework/server/routes_skills.py::handle_patch_queen_skill
func (d Deps) handlePatchQueenSkill(w http.ResponseWriter, r *http.Request) {
	queenID := r.PathValue("queen_id")
	scope := d.queenScope(queenID)
	if scope == nil {
		skillsRouteError(w, http.StatusNotFound, "queen not found")
		return
	}
	payload, ok := skillsRouteDecodeJSONBody(r)
	if !ok {
		skillsRouteError(w, http.StatusBadRequest, "invalid JSON body")
		return
	}
	status, body := d.patchQueenSkill(scope, r.PathValue("skill_name"), payload)
	routeutil.WriteJSON(w, status, body)
}

func (d Deps) patchQueenSkill(scope *skillsRouteQueenScope, skillName string, payload map[string]any) (int, map[string]any) {
	name, errMsg := skills.ValidateSkillName(skillName)
	if errMsg != "" || name == "" {
		return http.StatusBadRequest, skillsRouteErrorBody(errMsg)
	}
	existing := scope.store.Get(name)
	if existing == nil {
		existing = &skills.OverrideEntry{Provenance: skills.ProvenanceOther}
	}
	if raw, present := payload["enabled"]; present {
		enabled, ok := raw.(bool)
		if !ok {
			return http.StatusBadRequest, skillsRouteErrorBody("'enabled' must be a bool")
		}
		existing.Enabled = &enabled
	}
	if raw, present := payload["param_overrides"]; present {
		params, ok := raw.(map[string]any)
		if !ok {
			return http.StatusBadRequest, skillsRouteErrorBody("'param_overrides' must be an object")
		}
		copied := make(map[string]any, len(params))
		for key, value := range params {
			copied[key] = value
		}
		existing.ParamOverrides = copied
	}
	if raw, present := payload["notes"]; present {
		switch typed := raw.(type) {
		case nil:
			existing.Notes = nil
		case string:
			existing.Notes = &typed
		}
	}
	if raw, present := payload["all_defaults_disabled"]; present {
		if value, ok := raw.(bool); ok {
			scope.store.AllDefaultsDisabled = value
		}
	}
	scope.store.Upsert(name, existing)
	if err := scope.store.Save(); err != nil {
		return http.StatusInternalServerError, skillsRouteErrorBody(err.Error())
	}
	d.reloadQueenSkills(scope)
	var enabledOut any
	if existing.Enabled != nil {
		enabledOut = *existing.Enabled
	}
	return http.StatusOK, map[string]any{"name": name, "enabled": enabledOut, "ok": true}
}

// Parity: core/framework/server/routes_skills.py::handle_get_queen_skill_body
func (d Deps) handleGetQueenSkillBody(w http.ResponseWriter, r *http.Request) {
	queenID := r.PathValue("queen_id")
	scope := d.queenScope(queenID)
	if scope == nil {
		skillsRouteError(w, http.StatusNotFound, "queen not found")
		return
	}
	status, body := d.getQueenSkillBody(scope, r.PathValue("skill_name"))
	routeutil.WriteJSON(w, status, body)
}

func (d Deps) getQueenSkillBody(scope *skillsRouteQueenScope, skillName string) (int, map[string]any) {
	name, errMsg := skills.ValidateSkillName(skillName)
	if errMsg != "" || name == "" {
		return http.StatusBadRequest, skillsRouteErrorBody(errMsg)
	}
	for _, skill := range scope.manager.EnumerateSkillsWithSource() {
		if skill.Name != name {
			continue
		}
		provenance, _ := skillsRouteResolveProvenance(skill, scope.store)
		_, editable := skillsRouteEditableProvenance[provenance]
		return http.StatusOK, map[string]any{
			"name":         skill.Name,
			"description":  skill.Description,
			"source_scope": skill.SourceScope,
			"location":     skill.Location,
			"base_dir":     skill.BaseDir,
			"body":         skill.Body,
			"visibility":   skill.Visibility,
			"editable":     editable,
		}
	}
	return http.StatusNotFound, skillsRouteErrorBody(fmt.Sprintf("skill '%s' not found", name))
}

// Parity: core/framework/server/routes_skills.py::handle_put_queen_skill_body
func (d Deps) handlePutQueenSkillBody(w http.ResponseWriter, r *http.Request) {
	queenID := r.PathValue("queen_id")
	scope := d.queenScope(queenID)
	if scope == nil {
		skillsRouteError(w, http.StatusNotFound, "queen not found")
		return
	}
	payload, ok := skillsRouteDecodeJSONBody(r)
	if !ok {
		skillsRouteError(w, http.StatusBadRequest, "invalid JSON body")
		return
	}
	status, body := d.putQueenSkillBody(scope, r.PathValue("skill_name"), payload)
	routeutil.WriteJSON(w, status, body)
}

func (d Deps) putQueenSkillBody(scope *skillsRouteQueenScope, skillName string, payload map[string]any) (int, map[string]any) {
	name, errMsg := skills.ValidateSkillName(skillName)
	if errMsg != "" || name == "" {
		return http.StatusBadRequest, skillsRouteErrorBody(errMsg)
	}
	entry := scope.store.Get(name)
	provenance := skills.ProvenanceFramework
	if entry != nil {
		provenance = entry.Provenance
	}
	if _, editable := skillsRouteEditableProvenance[provenance]; !editable {
		return http.StatusForbidden, skillsRouteErrorBody(fmt.Sprintf("skill '%s' is not editable (provenance=%s)", name, provenance))
	}
	body, _ := payload["body"].(string)
	if strings.TrimSpace(body) == "" {
		return http.StatusBadRequest, skillsRouteErrorBody("'body' is required")
	}
	description, hasDescription := payload["description"].(string)
	finalDescription := description
	if !hasDescription {
		currentPath := filepath.Join(scope.writeDir, name, "SKILL.md")
		if data, readErr := os.ReadFile(currentPath); readErr == nil {
			if match := skillsRouteDescriptionLine.FindStringSubmatch(string(data)); match != nil {
				finalDescription = strings.Trim(strings.TrimSpace(match[1]), "\"'")
			}
		}
	}
	draft, draftErr := skills.BuildSkillDraft(name, finalDescription, body, payload["files"])
	if draftErr != "" || draft == nil {
		return http.StatusBadRequest, skillsRouteErrorBody(draftErr)
	}
	installed, writeErr, _ := skills.WriteSkill(draft, scope.writeDir, true)
	if writeErr != "" || installed == "" {
		return http.StatusInternalServerError, skillsRouteErrorBody(writeErr)
	}
	d.reloadQueenSkills(scope)
	return http.StatusOK, map[string]any{"name": name, "installed_path": installed}
}

// Parity: core/framework/server/routes_skills.py::handle_rename_queen_skill
func (d Deps) handleRenameQueenSkill(w http.ResponseWriter, r *http.Request) {
	queenID := r.PathValue("queen_id")
	scope := d.queenScope(queenID)
	if scope == nil {
		skillsRouteError(w, http.StatusNotFound, "queen not found")
		return
	}
	payload, ok := skillsRouteDecodeJSONBody(r)
	if !ok {
		skillsRouteError(w, http.StatusBadRequest, "invalid JSON body")
		return
	}
	status, body := d.renameQueenSkill(scope, r.PathValue("skill_name"), payload)
	routeutil.WriteJSON(w, status, body)
}

func (d Deps) renameQueenSkill(scope *skillsRouteQueenScope, skillName string, payload map[string]any) (int, map[string]any) {
	oldName, errMsg := skills.ValidateSkillName(skillName)
	if errMsg != "" || oldName == "" {
		return http.StatusBadRequest, skillsRouteErrorBody(errMsg)
	}
	newName, errMsg := skills.ValidateSkillName(skillsRouteStringValue(payload["new_name"]))
	if errMsg != "" || newName == "" {
		return http.StatusBadRequest, skillsRouteErrorBody(errMsg)
	}
	if newName == oldName {
		return http.StatusBadRequest, skillsRouteErrorBody("new_name matches the current name")
	}
	entry := scope.store.Get(oldName)
	provenance := skills.ProvenanceFramework
	if entry != nil {
		provenance = entry.Provenance
	}
	if _, editable := skillsRouteEditableProvenance[provenance]; !editable {
		return http.StatusForbidden, skillsRouteErrorBody(fmt.Sprintf("skill '%s' is not editable (provenance=%s)", oldName, provenance))
	}
	oldDir := filepath.Join(scope.writeDir, oldName)
	newDir := filepath.Join(scope.writeDir, newName)
	if info, statErr := os.Stat(oldDir); statErr != nil || !info.IsDir() {
		return http.StatusNotFound, skillsRouteErrorBody(fmt.Sprintf("skill '%s' has no editable copy for this queen", oldName))
	}
	if _, statErr := os.Stat(newDir); statErr == nil {
		return http.StatusConflict, skillsRouteErrorBody(fmt.Sprintf("skill '%s' already exists", newName))
	}
	if err := os.Rename(oldDir, newDir); err != nil {
		return http.StatusInternalServerError, skillsRouteErrorBody(fmt.Sprintf("failed to rename skill folder: %v", err))
	}
	skillMD := filepath.Join(newDir, "SKILL.md")
	if data, readErr := os.ReadFile(skillMD); readErr != nil {
		_ = os.Rename(newDir, oldDir)
		return http.StatusInternalServerError, skillsRouteErrorBody(fmt.Sprintf("failed to update SKILL.md: %v", readErr))
	} else if location := skillsRouteFrontmatterName.FindStringIndex(string(data)); location != nil {
		patched := string(data)[:location[0]] + "name: " + newName + string(data)[location[1]:]
		if writeErr := os.WriteFile(skillMD, []byte(patched), 0o644); writeErr != nil {
			_ = os.Rename(newDir, oldDir)
			return http.StatusInternalServerError, skillsRouteErrorBody(fmt.Sprintf("failed to update SKILL.md: %v", writeErr))
		}
	}
	if entry != nil {
		scope.store.Upsert(newName, entry.Clone())
		scope.store.Remove(oldName, false)
		if err := scope.store.Save(); err != nil {
			return http.StatusInternalServerError, skillsRouteErrorBody(err.Error())
		}
	}
	d.reloadQueenSkills(scope)
	return http.StatusOK, map[string]any{"old_name": oldName, "new_name": newName, "ok": true}
}

// Parity: core/framework/server/routes_skills.py::handle_delete_queen_skill
func (d Deps) handleDeleteQueenSkill(w http.ResponseWriter, r *http.Request) {
	queenID := r.PathValue("queen_id")
	scope := d.queenScope(queenID)
	if scope == nil {
		skillsRouteError(w, http.StatusNotFound, "queen not found")
		return
	}
	status, body := d.deleteQueenSkill(scope, r.PathValue("skill_name"))
	routeutil.WriteJSON(w, status, body)
}

func (d Deps) deleteQueenSkill(scope *skillsRouteQueenScope, skillName string) (int, map[string]any) {
	name, errMsg := skills.ValidateSkillName(skillName)
	if errMsg != "" || name == "" {
		return http.StatusBadRequest, skillsRouteErrorBody(errMsg)
	}
	if entry := scope.store.Get(name); entry != nil {
		if _, editable := skillsRouteEditableProvenance[entry.Provenance]; !editable {
			return http.StatusForbidden, skillsRouteErrorBody(fmt.Sprintf("skill '%s' is not deletable (provenance=%s)", name, entry.Provenance))
		}
	}
	removed, removeErr := skills.RemoveSkill(scope.writeDir, name)
	if removeErr != "" {
		return http.StatusInternalServerError, skillsRouteErrorBody(removeErr)
	}
	scope.store.Remove(name, true)
	if err := scope.store.Save(); err != nil {
		return http.StatusInternalServerError, skillsRouteErrorBody(err.Error())
	}
	d.reloadQueenSkills(scope)
	return http.StatusOK, map[string]any{"name": name, "removed": removed}
}

// Parity: core/framework/server/routes_skills.py::handle_reload_queen_skills
func (d Deps) handleReloadQueenSkills(w http.ResponseWriter, r *http.Request) {
	queenID := r.PathValue("queen_id")
	scope := d.queenScope(queenID)
	if scope == nil {
		skillsRouteError(w, http.StatusNotFound, "queen not found")
		return
	}
	// The Python reference returns only ok/target/kind. The Go live fan-out
	// report is useful internally, but including it here changes the frozen
	// response shape; keep the wire contract exact.
	d.reloadQueenSkills(scope)
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{
		"ok":     true,
		"target": scope.queenID,
		"kind":   "queen",
	})
}

// Parity-exempt: upstream has no library-wide reload endpoint. A shared-library
// change reaches the live managers through their own reload (they rescan
// HIVE_HOME/skills), so this endpoint is the unfiltered fan-out — upstream's
// reload_live_skills(session_manager, queen_id=None). There is no request-scoped
// admin manager to rebuild here: the library has none.
func (d Deps) handleReloadLibrarySkills(w http.ResponseWriter, r *http.Request) {
	report := d.reloadLiveSkills(nil)
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{
		"ok":   true,
		"kind": "library",
		"live": report.Dict(),
	})
}
