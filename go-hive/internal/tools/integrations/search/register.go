package search

// Registry construction and assembly. NewRegistry builds a standalone
// search-only registry; Register adds the catalog and implementation to a
// registry the root assembly already owns. The root's InstallBatch3Media
// facade forwards here so the CLI keeps its historical entry point.

import (
	"context"
	"strings"

	"github.com/shark2202/go_hive/go-hive/internal/tools/integrationkit"
)

const (
	braveSearchModuleID = "brave_search"
	googleCSEModuleID   = "google_cse"
)

// NewRegistry builds a registry containing only the web_search tool, sharing
// the Runtime surface used by the rest of the port.
func NewRegistry(opts ...Option) *Registry {
	deps := DefaultDeps()
	for _, opt := range opts {
		opt(&deps)
	}
	deps = deps.withDefaults()
	modules := modules()
	if deps.BaseURL != "" {
		for _, module := range modules {
			module.BaseURL = deps.BaseURL
		}
	}
	runtime := &Runtime{
		HTTP:    integrationkit.NewHTTPClient(deps.HTTP),
		Now:     deps.Clock,
		Modules: modules,
		Getenv:  deps.Getenv,
	}
	return Register(integrationkit.NewRegistry(runtime), deps)
}

// Register adds the web_search catalog and implementation to a registry the
// caller owns. The caller's Runtime supplies the transport, environment and
// module endpoints; Deps supplies the retry sleep the action reads directly.
func Register(registry *Registry, deps Deps) *Registry {
	deps = deps.withDefaults()
	registry.AddTool(webSearchTool())
	registry.AddImpl("web_search", "web_search", func(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
		return webSearch(ctx, rt, input, deps)
	})
	return registry
}

// modules declares the default endpoints.
func modules() map[string]*ModuleConfig {
	return map[string]*ModuleConfig{
		braveSearchModuleID: {ID: braveSearchModuleID, BaseURL: "https://api.search.brave.com"},
		googleCSEModuleID:   {ID: googleCSEModuleID, BaseURL: "https://www.googleapis.com"},
	}
}

// moduleBaseURL resolves a module endpoint, falling back to the compiled-in
// default when no configuration is present.
func moduleBaseURL(rt *Runtime, moduleID, fallback string) string {
	base := ""
	if rt != nil && rt.Modules != nil {
		if cfg := rt.Modules[moduleID]; cfg != nil {
			base = cfg.BaseURL
		}
	}
	if strings.TrimSpace(base) == "" {
		base = fallback
	}
	return strings.TrimRight(strings.TrimSpace(base), "/")
}
