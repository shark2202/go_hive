package colony

// Colony skill surface: the `skills/` folders a worker sees (framework, preset,
// user, the owning queen's and the colony's own), the catalog workers read, and
// the read tools they use. Writing a skill is the queen's job (the session
// catalogue owns write_skill); a worker only reads, so this surface adds
// skill_view/list_skills and an allowlisted SkillDirs root for view_file.
//
// Parity: framework/host/colony_runtime.py::_build_default_skills_config
// Parity: framework/skills/manager.py::_apply_overrides

import (
	"path/filepath"
	"strings"
	"unicode/utf8"

	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
	"github.com/shark2202/go_hive/go-hive/internal/queen"
	"github.com/shark2202/go_hive/go-hive/internal/skills"
)

// colonySkillsPhase is the queen phase a bound colony renders its worker
// catalog for. Upstream filters the same manager prompt with "colony" so a
// worker sees what its overseer does: metadata.visibility absent or containing
// "colony" stays, [independent] and [worker] drop out
// (colony_runtime.py::skills_catalog_prompt).
const colonySkillsPhase = "colony"

// colonySkillsDir returns the colony's flat skills/ directory when it exists.
func (r *ColonyRuntime) colonySkillsDir() string {
	if r == nil {
		return ""
	}
	return skills.ExistingColonySkillsDir(r.storagePath)
}

// colonyLegacySkillsDir returns the pre-flatten `colonies/<name>/.hive/skills`
// directory when it exists. Upstream surfaces it as a second colony_ui scope so
// colonies created before the flat layout still resolve with correct
// provenance (_build_default_skills_config).
func (r *ColonyRuntime) colonyLegacySkillsDir() string {
	if r == nil || strings.TrimSpace(r.storagePath) == "" {
		return ""
	}
	return skills.ExistingSkillsDir(filepath.Join(r.storagePath, ".hive"))
}

// queenSkillsDir returns the owning queen's skills/ directory when she is
// known and the directory exists. Upstream a queen's skill scope is visible to
// every colony she owns, so her colonies' workers see it too
// (framework/host/colony_runtime.py::_build_default_skills_config wires the
// queen_ui scope into the colony runtime; 07-memory-and-skills.md §4.2).
func (r *ColonyRuntime) queenSkillsDir() string {
	if r == nil {
		return ""
	}
	return skills.ExistingSkillsDir(r.queenDir)
}

// workerSkillScopes is the ordered extra scope list a worker (and the colony's
// own read surface) sees beyond framework/preset/user: the owning queen's
// scope, then the colony's own flat and legacy scopes. Discovery resolves later
// scopes over earlier ones, so a colony skill overrides the queen's copy of the
// same name and the legacy layout overrides the flat one on a collision — the
// upstream scan order in _build_default_skills_config.
func (r *ColonyRuntime) workerSkillScopes() []skills.ExtraScope {
	if r == nil {
		return nil
	}
	scopes := make([]skills.ExtraScope, 0, 3)
	if dir := r.queenSkillsDir(); dir != "" {
		scopes = append(scopes, skills.ExtraScope{Directory: dir, Label: "queen_ui", Priority: 2})
	}
	if dir := r.colonySkillsDir(); dir != "" {
		scopes = append(scopes, skills.ExtraScope{Directory: dir, Label: "colony_ui", Priority: 3})
	}
	if dir := r.colonyLegacySkillsDir(); dir != "" {
		scopes = append(scopes, skills.ExtraScope{Directory: dir, Label: "colony_ui", Priority: 3})
	}
	return scopes
}

// defaultPresetSkillsForQueenDir resolves the role-default preset skills of the
// queen that owns a colony: the embedded profile's list (DefaultSkillsFor) plus
// the on-disk profile's `default_preset_skills` (a custom queen). No queen dir,
// an unknown/deleted queen, or a profile without the key yields an empty set —
// the same empty frozenset _build_default_skills_config produces for an unknown
// queen.
//
// Parity: framework/host/colony_runtime.py::_build_default_skills_config
// Parity: framework/agents/queen/queen_profiles.py::default_skills_for
func defaultPresetSkillsForQueenDir(queenDir string) map[string]struct{} {
	out := map[string]struct{}{}
	queenDir = strings.TrimSpace(queenDir)
	if queenDir == "" {
		return out
	}
	clean := filepath.Clean(queenDir)
	queenID := filepath.Base(clean)
	if !queen.ValidQueenID(queenID) {
		return out
	}
	for name := range queen.DefaultSkillsFor(queenID) {
		out[name] = struct{}{}
	}
	profile, err := queen.LoadQueenProfile(filepath.Dir(clean), queenID)
	if err != nil {
		return out
	}
	for name := range queen.PresetSkillsFromProfile(profile) {
		out[name] = struct{}{}
	}
	return out
}

// queenOverridesPath is the owning queen's override store. Colonies have no
// store of their own: the queen's file is the single authority and its entries
// apply to every skill a worker discovers, including colony_ui entries
// (upstream _build_default_skills_config passes queen_overrides_path into the
// colony's SkillsManager).
func (r *ColonyRuntime) queenOverridesPath() string {
	if r == nil || strings.TrimSpace(r.queenDir) == "" {
		return ""
	}
	return filepath.Join(r.queenDir, "skills_overrides.json")
}

// queenOverrides loads the owning queen's override store (nil when there is no
// queen scope). workerSkillSurface reads it on every rebuild, so a UI toggle
// reaches workers on the next spawn/reload — the Go counterpart of upstream's
// SkillsManager loading the same file in _apply_overrides.
func (r *ColonyRuntime) queenOverrides() *skills.SkillOverrideStore {
	path := r.queenOverridesPath()
	if path == "" {
		return nil
	}
	return skills.LoadSkillOverrideStore(path, "queen:"+filepath.Base(filepath.Clean(r.queenDir)))
}

// workerSkillSurface is one consistent view of the worker skill hierarchy:
// the catalog entries after preset/default overrides, the rendered catalog
// prompt filtered for the colony phase, and the roots the view_file
// interceptor may read. Rendering both from one discovery keeps the announced
// catalog, the read allowlist, and the reload stats in step.
type workerSkillSurface struct {
	catalog       []*skills.ParsedSkill
	catalogPrompt string
	dirs          []string
}

// workerSkillSurface discovers the full worker hierarchy: framework defaults,
// preset packs (filtered down to this colony's role defaults), user skills
// (~/.agents/skills, external skills, ~/.hive/skills), the owning queen's
// scope, then the colony's own scopes. Later scopes win on name collisions.
// The prompt is phase-filtered for "colony"; the catalog and read dirs are not,
// because GET /colony/skills and the Tier-3 allowlist expose the full filtered
// manager catalog upstream.
func (r *ColonyRuntime) workerSkillSurface() workerSkillSurface {
	discovery := skills.NewSkillDiscovery(skills.DiscoveryConfig{
		ExtraScopes: r.workerSkillScopes(),
	})
	discovered := discovery.Discover()
	filtered := skills.ApplyManagerOverrides(discovered, skills.NewSkillsConfig(), r.queenOverrides(), r.defaultPresetSkills)
	phase := colonySkillsPhase
	return workerSkillSurface{
		catalog:       filtered,
		catalogPrompt: skills.NewSkillCatalog(filtered).ToPrompt(&phase),
		dirs:          discovery.ScannedDirectories(),
	}
}

// attachWorkerSkillSurface wires one worker context to the colony's skill
// hierarchy: the catalog prompt, the Tier-3 read allowlist, and the dynamic
// provider a running worker reads after ReloadSkills. Workers reach it through
// buildWorkerContext; the persistent overseer reaches it in StartOverseer,
// mirroring upstream's start_overseer context (skills_catalog_prompt +
// skill_dirs + dynamic provider).
func (r *ColonyRuntime) attachWorkerSkillSurface(ctx *agentloop.AgentContext) {
	if r == nil || ctx == nil {
		return
	}
	surface := r.workerSkillSurface()
	if len(surface.dirs) == 0 {
		return
	}
	ctx.SkillDirs = surface.dirs
	ctx.SkillsCatalogPrompt = surface.catalogPrompt
	r.storeSkillsCatalog(surface.catalogPrompt)
	ctx.DynamicSkillsCatalogProvider = func() string {
		return r.cachedSkillsCatalogPrompt()
	}
}

// colonySkills returns the skills the colony sees for the read routes: the
// post-override catalog across every scope, without phase filtering (upstream
// GET /colony/skills reads the manager's catalog directly). The bool always
// reports true for a live runtime, matching upstream's always-present
// SkillsManager even when zero skills were discovered.
func (r *ColonyRuntime) colonySkills() ([]*skills.ParsedSkill, bool) {
	if r == nil {
		return nil, false
	}
	return r.workerSkillSurface().catalog, true
}

// SessionSkillsCatalog is the catalog a queen DM session exposes at
// GET /api/sessions/{id}/colony/skills. Upstream starts a unified
// ColonyRuntime for every queen session, so its SkillsManager is the source
// even with no colony binding; the Go DM session has no colony runtime to
// read. This reproduces that read: discover the framework/preset/user scopes
// and apply the owning queen's role-default preset filter plus her override
// store. The colony_ui scopes are absent because there is no colony directory.
func SessionSkillsCatalog(queenDir, hiveHome string) []*skills.ParsedSkill {
	discovery := skills.NewSkillDiscovery(skills.DiscoveryConfig{HiveHome: hiveHome})
	discovered := discovery.Discover()
	var queenStore *skills.SkillOverrideStore
	if cleaned := strings.TrimSpace(queenDir); cleaned != "" {
		queenStore = skills.LoadSkillOverrideStore(
			filepath.Join(cleaned, "skills_overrides.json"),
			"queen:"+filepath.Base(filepath.Clean(cleaned)),
		)
	}
	return skills.ApplyManagerOverrides(
		discovered,
		skills.NewSkillsConfig(),
		queenStore,
		defaultPresetSkillsForQueenDir(queenDir),
	)
}

// workerSkillsCatalogPrompt renders the catalog a spawning worker's prompt
// announces: the full scope hierarchy filtered for phase "colony". The memo is
// primed here; ReloadSkills refreshes the same memo when a skill changes while
// workers are running.
func (r *ColonyRuntime) workerSkillsCatalogPrompt() string {
	surface := r.workerSkillSurface()
	r.storeSkillsCatalog(surface.catalogPrompt)
	return surface.catalogPrompt
}

// cachedSkillsCatalogPrompt is the memo an in-flight worker's dynamic provider
// reads each iteration. It starts at the spawn-time render and is swapped by
// ReloadSkills.
func (r *ColonyRuntime) cachedSkillsCatalogPrompt() string {
	r.skillsCatalogMu.RLock()
	defer r.skillsCatalogMu.RUnlock()
	return r.skillsCatalogPrompt
}

// storeSkillsCatalog publishes one rendered catalog memo.
func (r *ColonyRuntime) storeSkillsCatalog(prompt string) {
	r.skillsCatalogMu.Lock()
	r.skillsCatalogPrompt = prompt
	r.skillsCatalogMu.Unlock()
}

// ReloadSkills rebuilds the colony's catalog after a skill changed on disk.
// Every worker already reads the catalog through the dynamic provider its
// context was spawned with, so one reload reaches in-flight workers on their
// next iteration without a respawn. Returns the stats the HTTP fan-out echoes
// (catalog_chars, skill_dirs), mirroring ColonyRuntime.reload_skills upstream.
func (r *ColonyRuntime) ReloadSkills() (map[string]any, error) {
	if r == nil {
		return nil, nil
	}
	surface := r.workerSkillSurface()
	r.storeSkillsCatalog(surface.catalogPrompt)
	// Publish even the empty result: a colony whose skill folders disappeared
	// must drop the stale catalog instead of keeping the last one.
	stats := map[string]any{"catalog_chars": utf8.RuneCountInString(surface.catalogPrompt)}
	dirs := surface.dirs
	if dirs == nil {
		dirs = []string{}
	}
	stats["skill_dirs"] = dirs
	return stats, nil
}

// skillsWatchDirs is the root set the colony watcher polls: the same
// directories workerSkillSurface discovers (framework defaults, presets,
// user/external scopes, the owning queen's scope and the colony's own). They
// are recomputed by the shared watcher after every reload, so a reload that
// discovers a new root keeps watching it.
func (r *ColonyRuntime) skillsWatchDirs() []string {
	if r == nil {
		return nil
	}
	return r.workerSkillSurface().dirs
}

// startSkillsWatcher starts the colony's skill hot-reload loop. It is a no-op
// when the discovery found no roots, matching upstream's silent skip when a
// manager has no watched paths.
func (r *ColonyRuntime) startSkillsWatcher() {
	if r == nil {
		return
	}
	dirs := r.skillsWatchDirs()
	if len(dirs) == 0 {
		return
	}
	r.skillsWatcherMu.Lock()
	defer r.skillsWatcherMu.Unlock()
	if r.skillsWatcher != nil {
		return
	}
	r.skillsWatcher = skills.StartWatcher(skills.WatcherOptions{
		Interval: r.skillsWatchInterval,
		Debounce: r.skillsWatchDebounce,
		Targets: func() skills.WatchTargets {
			targets := skills.WatchTargets{Dirs: r.skillsWatchDirs()}
			// The queen's override store decides which discovered skills stay
			// visible; watch it so a UI toggle reaches running workers, as
			// upstream's manager watches skills_overrides.json.
			if path := r.queenOverridesPath(); path != "" {
				targets.Files = []string{path}
			}
			return targets
		},
		Reload: func() error {
			_, err := r.ReloadSkills()
			return err
		},
	})
}

// stopSkillsWatcher ends the hot-reload loop, if any. Safe on a runtime that
// never started it.
func (r *ColonyRuntime) stopSkillsWatcher() {
	if r == nil {
		return
	}
	r.skillsWatcherMu.Lock()
	watcher := r.skillsWatcher
	r.skillsWatcher = nil
	r.skillsWatcherMu.Unlock()
	if watcher != nil {
		watcher.Stop()
	}
}

// withoutTool removes one tool definition by name, keeping order otherwise.
func withoutTool(defs []llm.ToolDef, name string) []llm.ToolDef {
	for i, def := range defs {
		if def.Name != name {
			continue
		}
		out := make([]llm.ToolDef, 0, len(defs)-1)
		out = append(out, defs[:i]...)
		out = append(out, defs[i+1:]...)
		return out
	}
	return defs
}
