// Package routescolonytools serves the colony Tool Library routes: the colony
// index that populates the tool-library picker, the per-colony tool catalogue
// read, and the allowlist PATCH that persists tools.json and refreshes live
// runtimes. It depends on routeutil, hivehome and the routescoloniesimport
// validators, never on the parent server package.
package routescolonytools

// Parity: framework/server/routes_colony_tools.py::handle_get_tools
// Parity: framework/server/routes_colony_tools.py::handle_patch_tools
// Parity: framework/server/routes_colony_tools.py::handle_list_colonies
// Parity: framework/host/colony_tools_config.py::load_colony_tools_config
// Parity: framework/host/colony_tools_config.py::update_colony_tools_config
//
// HTTP routes for the colony Tool Library. The allowlist lives in a tools.json
// sidecar next to metadata.json; a legacy metadata.json field is migrated on
// first read. PATCH validates the body, rejects unknown tool names, rewrites
// the sidecar, refreshes every live runtime for the colony and broadcasts
// TOOLS_CONFIG_CHANGED. Paths, payload shapes, status codes and error strings
// mirror the aiohttp originals.

import (
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routescoloniesimport"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
)

const colonyToolNote = "Changes apply to the next worker spawn. Running workers keep their booted tool list."

type ColonyToolEntry struct {
	Name        string
	Description string
	InputSchema map[string]any
	Provider    string
}

// SessionRef is the live-session projection the tool-library routes read.
// ToolRegistry carries Session.QueenToolRegistry and Colony carries
// Session.Colony; both stay untyped on purpose so the routes keep their
// historical interface assertions instead of widening the seam.
type SessionRef struct {
	ColonyID     string
	ToolRegistry any
	Colony       any
}

// Deps carries the seams the tool-library routes read. Sessions is the live
// session registry (nil means no session runtime is wired); MCPCatalog is the
// registry snapshot (nil means no registry is available yet, which the route
// reports as stale).
type Deps struct {
	Home       hivehome.Home
	Sessions   func() []SessionRef
	MCPCatalog func() map[string][]map[string]any
	Lifecycle  func(colonyID string) []map[string]any
	Providers  func() map[string]string
	Connected  func() []string
	// PublishToolsConfigChanged broadcasts TOOLS_CONFIG_CHANGED on the global
	// bus so other Tool Library tabs viewing this colony refetch.
	PublishToolsConfigChanged func(scope, scopeID, action string)
	AppVersion                func() string
	Clock                     func() time.Time
	// ColonyGuard overrides the on-disk colony existence probe; nil keeps the
	// metadata.json stat that the routes have always used.
	ColonyGuard func(colonyID string) bool
}

// RegisterRoutes mounts the three colony Tool Library routes: the colony
// index, the per-colony catalogue read and the allowlist PATCH.
func RegisterRoutes(mux *http.ServeMux, deps Deps) {
	mux.HandleFunc("GET /api/colonies/tools-index", func(w http.ResponseWriter, r *http.Request) {
		handleListColoniesToolsIndex(w, r, deps)
	})
	mux.HandleFunc("GET /api/colony/{colony_id}/tools", func(w http.ResponseWriter, r *http.Request) {
		handleGetColonyTools(w, r, deps)
	})
	mux.HandleFunc("PATCH /api/colony/{colony_id}/tools", func(w http.ResponseWriter, r *http.Request) {
		handlePatchColonyTools(w, r, deps)
	})
}

func (d Deps) colonyMetadataPath(colonyID string) string {
	return filepath.Join(d.Home.ColoniesDir(), colonyID, "metadata.json")
}

func (d Deps) colonyExists(colonyID string) bool {
	if routescoloniesimport.ValidateColonyName(colonyID) != "" {
		return false
	}
	if d.ColonyGuard != nil {
		return d.ColonyGuard(colonyID)
	}
	info, err := os.Stat(d.colonyMetadataPath(colonyID))
	return err == nil && !info.IsDir()
}

func (d Deps) appVersion() string {
	if d.AppVersion != nil {
		return d.AppVersion()
	}
	return routeutil.AppVersionFromEnv()
}

func (d Deps) now() time.Time {
	if d.Clock != nil {
		return d.Clock()
	}
	return time.Now()
}

func (d Deps) connectedProviders() []string {
	if d.Connected == nil {
		return []string{}
	}
	seen := map[string]struct{}{}
	out := []string{}
	for _, name := range d.Connected() {
		if name == "" {
			continue
		}
		if _, ok := seen[name]; ok {
			continue
		}
		seen[name] = struct{}{}
		out = append(out, name)
	}
	sort.Strings(out)
	return out
}

func (d Deps) syntheticEntries() []map[string]any {
	return []map[string]any{{
		"name":        "ask_user",
		"description": "Pause and ask the user a structured question.",
		"editable":    false,
	}}
}

func (d Deps) catalog(colonyID string) map[string][]ColonyToolEntry {
	out := map[string][]ColonyToolEntry{}
	appendCatalog := func(raw map[string][]map[string]any) {
		for server, entries := range raw {
			converted := make([]ColonyToolEntry, 0, len(entries))
			for _, entry := range entries {
				name, _ := entry["name"].(string)
				description, _ := entry["description"].(string)
				schema, _ := entry["input_schema"].(map[string]any)
				if schema == nil {
					schema = map[string]any{}
				}
				provider, _ := entry["provider"].(string)
				converted = append(converted, ColonyToolEntry{
					Name:        name,
					Description: description,
					InputSchema: schema,
					Provider:    provider,
				})
			}
			sort.SliceStable(converted, func(i, j int) bool { return converted[i].Name < converted[j].Name })
			out[server] = converted
		}
	}

	if d.MCPCatalog != nil {
		appendCatalog(d.MCPCatalog())
		return out
	}
	if d.Sessions != nil {
		for _, session := range d.Sessions() {
			if session.ColonyID != colonyID {
				continue
			}
			if source, ok := session.ToolRegistry.(interface {
				GetFullMCPCatalog() map[string][]map[string]any
			}); ok {
				appendCatalog(source.GetFullMCPCatalog())
				return out
			}
		}
	}
	return out
}

func (d Deps) toolProviders() map[string]string {
	if d.Providers == nil {
		return map[string]string{}
	}
	out := map[string]string{}
	for name, provider := range d.Providers() {
		if name != "" && provider != "" {
			out[name] = provider
		}
	}
	return out
}

func (d Deps) lifecycle(colonyID string) []map[string]any {
	if d.Lifecycle != nil {
		entries := d.Lifecycle(colonyID)
		if entries == nil {
			return []map[string]any{}
		}
		return entries
	}
	if d.Sessions != nil {
		for _, session := range d.Sessions() {
			if session.ColonyID != colonyID {
				continue
			}
			if source, ok := session.ToolRegistry.(interface {
				LifecycleToolEntries() []map[string]any
			}); ok {
				entries := source.LifecycleToolEntries()
				if entries == nil {
					return []map[string]any{}
				}
				return entries
			}
		}
	}
	return []map[string]any{}
}

func renderColonyToolServers(catalog map[string][]ColonyToolEntry, enabled []string, connected []string) []map[string]any {
	var allowed map[string]struct{}
	if enabled != nil {
		allowed = map[string]struct{}{}
		for _, name := range enabled {
			allowed[name] = struct{}{}
		}
	}
	providerConnected := map[string]struct{}{}
	for _, name := range connected {
		providerConnected[name] = struct{}{}
	}

	names := make([]string, 0, len(catalog))
	for name := range catalog {
		names = append(names, name)
	}
	sort.Strings(names)

	servers := make([]map[string]any, 0, len(names))
	for _, name := range names {
		tools := make([]map[string]any, 0, len(catalog[name]))
		for _, entry := range catalog[name] {
			provider := entry.Provider
			var providerValue any
			if provider != "" {
				providerValue = provider
			}
			enabledTool := true
			if allowed != nil {
				_, enabledTool = allowed[entry.Name]
			}
			connectedTool := true
			if provider != "" {
				_, connectedTool = providerConnected[provider]
			}
			tools = append(tools, map[string]any{
				"name":               entry.Name,
				"description":        entry.Description,
				"input_schema":       entry.InputSchema,
				"enabled":            enabledTool,
				"provider":           providerValue,
				"provider_connected": connectedTool,
			})
		}
		servers = append(servers, map[string]any{"name": name, "tools": tools})
	}
	return servers
}

func (d Deps) toolsConfigPath(colonyID string) string {
	return filepath.Join(d.Home.ColoniesDir(), colonyID, "tools.json")
}

func stringList(value any) ([]string, bool) {
	if value == nil {
		return nil, true
	}
	items, ok := value.([]any)
	if !ok {
		return nil, false
	}
	out := make([]string, 0, len(items))
	for _, item := range items {
		text, ok := item.(string)
		if !ok {
			return nil, false
		}
		out = append(out, text)
	}
	return out, true
}

// LoadColonyToolsConfig mirrors framework/host/colony_tools_config.py: the
// tools.json sidecar wins, and a legacy metadata.json field is migrated on
// first read.
func LoadColonyToolsConfig(home hivehome.Home, colonyID string) []string {
	sidecar := filepath.Join(home.ColoniesDir(), colonyID, "tools.json")
	if _, err := os.Stat(sidecar); err == nil {
		data, readErr := routeutil.ReadJSONObject(sidecar)
		if readErr != nil {
			return nil
		}
		raw, present := data["enabled_mcp_tools"]
		if !present || raw == nil {
			return nil
		}
		values, ok := stringList(raw)
		if !ok {
			return nil
		}
		return values
	}
	return migrateColonyToolsConfig(home, colonyID)
}

func migrateColonyToolsConfig(home hivehome.Home, colonyID string) []string {
	metadataPath := filepath.Join(home.ColoniesDir(), colonyID, "metadata.json")
	data, err := routeutil.ReadJSONObject(metadataPath)
	if err != nil {
		return nil
	}
	raw, present := data["enabled_mcp_tools"]
	if !present {
		return nil
	}
	delete(data, "enabled_mcp_tools")
	var enabled []string
	if raw != nil {
		if values, ok := stringList(raw); ok {
			enabled = values
		}
	}
	_ = writeColonyToolsSidecar(home, colonyID, enabled)
	_ = routeutil.WriteJSONObjectAtomic(metadataPath, data, ".metadata.")
	return enabled
}

func writeColonyToolsSidecar(home hivehome.Home, colonyID string, enabled []string) error {
	payload := map[string]any{
		"enabled_mcp_tools": enabled,
		"updated_at":        time.Now().UTC().Format(time.RFC3339Nano),
		"saved_on_version":  routeutil.AppVersionFromEnv(),
	}
	return routeutil.WriteJSONObjectAtomic(filepath.Join(home.ColoniesDir(), colonyID, "tools.json"), payload, ".tools.")
}

// UpdateColonyToolsConfig writes the colony tools.json sidecar
// (framework/host/colony_tools_config.py::update_colony_tools_config).
func UpdateColonyToolsConfig(home hivehome.Home, colonyID string, enabled []string) error {
	colonyDir := filepath.Join(home.ColoniesDir(), colonyID)
	if info, err := os.Stat(colonyDir); err != nil || !info.IsDir() {
		return os.ErrNotExist
	}
	return writeColonyToolsSidecar(home, colonyID, enabled)
}

func handleListColoniesToolsIndex(w http.ResponseWriter, r *http.Request, deps Deps) {
	entries, err := os.ReadDir(deps.Home.ColoniesDir())
	colonies := []map[string]any{}
	if err == nil {
		names := make([]string, 0, len(entries))
		for _, entry := range entries {
			if !entry.IsDir() {
				continue
			}
			if _, statErr := os.Stat(filepath.Join(deps.Home.ColoniesDir(), entry.Name(), "metadata.json")); statErr != nil {
				continue
			}
			names = append(names, entry.Name())
		}
		sort.Strings(names)
		for _, name := range names {
			meta, _ := routeutil.ReadJSONObject(filepath.Join(deps.Home.ColoniesDir(), name, "metadata.json"))
			allowlist := LoadColonyToolsConfig(deps.Home, name)
			var enabledCount any
			if allowlist != nil {
				enabledCount = len(allowlist)
			}
			colonies = append(colonies, map[string]any{
				"name":          name,
				"queen_name":    meta["queen_name"],
				"created_at":    meta["created_at"],
				"has_allowlist": allowlist != nil,
				"enabled_count": enabledCount,
			})
		}
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{"colonies": colonies})
}

func handleGetColonyTools(w http.ResponseWriter, r *http.Request, deps Deps) {
	colonyID := r.PathValue("colony_id")
	if !deps.colonyExists(colonyID) {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "Colony '" + colonyID + "' not found"})
		return
	}

	enabled := LoadColonyToolsConfig(deps.Home, colonyID)
	catalog := deps.catalog(colonyID)
	providers := deps.toolProviders()
	for server, entries := range catalog {
		for index := range entries {
			if entries[index].Provider == "" {
				entries[index].Provider = providers[entries[index].Name]
			}
		}
		catalog[server] = entries
	}
	connected := deps.connectedProviders()

	var enabledValue any
	if enabled != nil {
		enabledValue = enabled
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{
		"colony_id":           colonyID,
		"enabled_mcp_tools":   enabledValue,
		"stale":               len(catalog) == 0,
		"lifecycle":           deps.lifecycle(colonyID),
		"synthetic":           deps.syntheticEntries(),
		"mcp_servers":         renderColonyToolServers(catalog, enabled, connected),
		"connected_providers": connected,
	})
}

func handlePatchColonyTools(w http.ResponseWriter, r *http.Request, deps Deps) {
	colonyID := r.PathValue("colony_id")
	if !deps.colonyExists(colonyID) {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "Colony '" + colonyID + "' not found"})
		return
	}

	decoded, err := routeutil.DecodeJSONValue(r)
	body, ok := decoded.(map[string]any)
	if err != nil || !ok {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "Invalid JSON body"})
		return
	}
	raw, present := body["enabled_mcp_tools"]
	if !present {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{
			"error": "Body must be an object with an 'enabled_mcp_tools' field",
		})
		return
	}

	var enabled []string
	if raw != nil {
		values, valid := stringList(raw)
		if !valid {
			routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{
				"error": "'enabled_mcp_tools' must be null or a list of strings",
			})
			return
		}
		enabled = values
	}

	catalog := deps.catalog(colonyID)
	known := map[string]struct{}{}
	for _, entries := range catalog {
		for _, entry := range entries {
			if entry.Name != "" {
				known[entry.Name] = struct{}{}
			}
		}
	}
	if enabled != nil && len(known) > 0 {
		unknown := []string{}
		for _, name := range enabled {
			if _, ok := known[name]; !ok {
				unknown = append(unknown, name)
			}
		}
		sort.Strings(unknown)
		if len(unknown) > 0 {
			routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{
				"error":   "Unknown MCP tool name(s)",
				"unknown": unknown,
			})
			return
		}
	}

	if err := UpdateColonyToolsConfig(deps.Home, colonyID, enabled); err != nil {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "Colony '" + colonyID + "' not found"})
		return
	}

	refreshed := 0
	if deps.Sessions != nil {
		for _, session := range deps.Sessions() {
			if session.ColonyID != colonyID || session.Colony == nil {
				continue
			}
			if setter, ok := session.Colony.(interface {
				SetToolAllowlist([]string, map[string]struct{})
			}); ok {
				setter.SetToolAllowlist(enabled, nil)
				refreshed++
			}
		}
	}
	if deps.PublishToolsConfigChanged != nil {
		deps.PublishToolsConfigChanged("colony", colonyID, "update")
	}

	var enabledValue any
	if enabled != nil {
		enabledValue = enabled
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{
		"colony_id":          colonyID,
		"enabled_mcp_tools":  enabledValue,
		"refreshed_runtimes": refreshed,
		"note":               colonyToolNote,
	})
}
