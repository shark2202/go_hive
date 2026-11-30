package integrations

// Batch-3 media assembly. The image_generate family lives in
// internal/tools/integrations/image and the web_search family in
// internal/tools/integrations/search; this file keeps the historical
// InstallBatch3Media entry point and the dependency bundle the two
// subpackage registrations use, so the assembly is unchanged.
//
// It is a thin installer: one Runtime carries the three module endpoints, the
// two subpackages register their catalogs into it, and execution forwards to
// their implementations.

import (
	"context"
	"net/http"
	"os"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/tools"
	"github.com/shark2202/go_hive/go-hive/internal/tools/integrations/image"
	"github.com/shark2202/go_hive/go-hive/internal/tools/integrations/search"
)

// InstallBatch3Media publishes the batch-3 media tools (image_generate and
// web_search) into a shared registry and returns the number of tools
// registered.
func InstallBatch3Media(target *tools.ToolRegistry) int {
	if target == nil {
		return 0
	}
	registry := newMediaRegistry()
	for _, tool := range registry.Tools() {
		name := tool.Name
		target.Register(name, tools.Tool{
			Name:            name,
			Description:     tool.Description(),
			Parameters:      tool.Schema(),
			ConcurrencySafe: false,
		}, func(inputs map[string]any) (any, error) {
			return registry.Execute(context.Background(), name, inputs)
		})
	}
	return len(registry.Names())
}

// mediaDeps carries the injectable side effects shared by the two media tools.
// Tests point the HTTP client at an httptest server and replace the clock and
// sleep so retries stay fast.
type mediaDeps struct {
	http        *http.Client
	getenv      func(string) string
	userHomeDir func() (string, error)
	now         func() time.Time
	sleep       func(context.Context, time.Duration) error
	resolver    image.Resolver
	baseURL     string
}

func defaultMediaDeps() mediaDeps {
	return mediaDeps{
		getenv: os.Getenv,
		now:    time.Now,
		sleep:  search.DefaultDeps().Sleep,
	}
}

// newMediaRegistry builds a registry containing only the batch-3 media tools,
// with the same Runtime wiring New() uses so module endpoints and credentials
// resolve identically.
func newMediaRegistry() *Registry {
	deps := defaultMediaDeps()
	modules := mediaModules()
	if deps.baseURL != "" {
		for _, cfg := range modules {
			cfg.BaseURL = deps.baseURL
		}
	}
	runtime := &Runtime{
		HTTP:    newHTTPClient(deps.http),
		Now:     deps.now,
		Modules: modules,
		Getenv:  deps.getenv,
	}
	registry := NewRegistry(runtime)
	image.Register(registry, image.Deps{
		Getenv:      deps.getenv,
		Now:         deps.now,
		Resolver:    deps.resolver,
		UserHomeDir: deps.userHomeDir,
	})
	search.Register(registry, search.Deps{
		HTTP:    deps.http,
		Getenv:  deps.getenv,
		Clock:   deps.now,
		Sleep:   deps.sleep,
		BaseURL: deps.baseURL,
	})
	return registry
}

// mediaModules declares the default endpoints. The image module's BaseURL is
// overridden by HIVE_LLM_BASE_URL at call time.
func mediaModules() map[string]*ModuleConfig {
	return map[string]*ModuleConfig{
		"image_gen_tool": {ID: "image_gen_tool", BaseURL: "https://llm.open-hive.com"},
		"brave_search":   {ID: "brave_search", BaseURL: "https://api.search.brave.com"},
		"google_cse":     {ID: "google_cse", BaseURL: "https://www.googleapis.com"},
	}
}
