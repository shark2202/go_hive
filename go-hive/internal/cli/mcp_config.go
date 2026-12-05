package cli

// MCP configuration resolution for `hive serve`.
//
// The MCP registry the dashboard and `hive mcp` write
// (<HIVE_HOME>/mcp_registry/installed.json) is the only server source: enabled
// servers in "tools" mode only — a "cli" server is exposed as a subcommand, not
// as tools.
//
// configuration.json has no "mcp" block. The Python reference configures MCP
// exclusively through the registry and per-agent mcp files, so a
// configuration.json block would be a Go-only override with no upstream key to
// align with. An operator who writes one today is ignored exactly like Python
// ignores it; the registry stays authoritative.

import (
	"sort"
	"strings"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/mcpregistry"
	"github.com/shark2202/go_hive/go-hive/internal/tools"
)

const (
	// mcpStartupBudget bounds how long serve waits for the configured servers to
	// answer tools/list. A server that misses it is reported as unavailable and
	// serve starts without its tools.
	mcpStartupBudget = 15 * time.Second
)

// registryMCPSpecs reads the servers the MCP registry installed and enabled for
// tool use. Registry IO failures are not fatal: serve starts with whatever else
// is configured (usually nothing) rather than refusing to boot.
func registryMCPSpecs(home hivehome.Home) []tools.MCPServerSpec {
	if strings.TrimSpace(home.Root) == "" {
		return nil
	}
	registry := mcpregistry.NewAtHome(home)
	if err := registry.Initialize(); err != nil {
		return nil
	}
	installed, err := registry.ListInstalled()
	if err != nil {
		return nil
	}
	specs := make([]tools.MCPServerSpec, 0, len(installed))
	for _, entry := range installed {
		name, _ := entry["name"].(string)
		if strings.TrimSpace(name) == "" {
			continue
		}
		if enabled, ok := entry["enabled"].(bool); ok && !enabled {
			continue
		}
		// "cli" mode means the server runs as a subcommand; only "tools"
		// servers contribute tool definitions to a session.
		if mode, _ := entry["mode"].(string); mode == "cli" {
			continue
		}
		config, err := registry.ServerConfig(name)
		if err != nil || config == nil {
			continue
		}
		specs = append(specs, specFromServerConfig(config))
	}
	sort.Slice(specs, func(i, j int) bool { return specs[i].Name < specs[j].Name })
	return specs
}

func specFromServerConfig(config *mcpregistry.ServerConfig) tools.MCPServerSpec {
	deref := func(value *string) string {
		if value == nil {
			return ""
		}
		return *value
	}
	return tools.MCPServerSpec{
		Name:        config.Name,
		Transport:   config.Transport,
		Command:     deref(config.Command),
		Args:        append([]string(nil), config.Args...),
		Env:         copyStringMap(config.Env),
		Cwd:         deref(config.Cwd),
		URL:         deref(config.URL),
		Headers:     copyStringMap(config.Headers),
		SocketPath:  deref(config.SocketPath),
		Description: config.Description,
	}
}

func copyStringMap(in map[string]string) map[string]string {
	if len(in) == 0 {
		return nil
	}
	out := make(map[string]string, len(in))
	for key, value := range in {
		out[key] = value
	}
	return out
}
