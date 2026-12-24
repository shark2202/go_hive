package server

import (
	"context"
	"fmt"
	"io"
	"os"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/mcpappsandbox"
	"github.com/shark2202/go_hive/go-hive/internal/server/routesmcp"
)

type MCPAppsServe struct {
	Config  routesmcp.MCPAppsConfig
	sandbox *mcpappsandbox.Server
	warned  io.Writer
}

func StartMCPApps(home hivehome.Home, hostOrigin string) *MCPAppsServe {
	routesmcp.SetEnvLookup(os.Getenv)
	return StartMCPAppsOut(home, hostOrigin, os.Stderr)
}

func StartMCPAppsOut(home hivehome.Home, hostOrigin string, out io.Writer) *MCPAppsServe {
	serve := &MCPAppsServe{warned: out}
	cfg := routesmcp.LoadMCPAppsConfig(home, "")
	if !cfg.Enabled {
		serve.Config = cfg
		return serve
	}
	origin := cfg.SandboxOrigin
	if origin == "" {
		// Auto mode: a loopback listener on an ephemeral port. Its port is
		// necessarily different from the host's, so the origins differ.
		origin = "http://127.0.0.1:0"
	} else if mcpappsandbox.OriginEqualsHost(origin, hostOrigin) {
		cfg.Enabled = false
		serve.Config = cfg
		fmt.Fprintf(out, "Warning: MCP Apps disabled: mcp.apps.sandbox_origin %q is the host origin; the sandbox must be served from a different origin\n", origin)
		return serve
	}
	srv, err := mcpappsandbox.Listen(origin)
	if err != nil {
		cfg.Enabled = false
		serve.Config = cfg
		fmt.Fprintf(out, "Warning: MCP Apps disabled: %v\n", err)
		return serve
	}
	cfg.SandboxOrigin = srv.Origin
	serve.Config = cfg
	serve.sandbox = srv
	go func() { _ = srv.Serve(context.Background()) }()
	return serve
}

func (s *MCPAppsServe) ConfigFn() routesmcp.MCPAppsConfig { return s.Config }

func (s *MCPAppsServe) Close() {
	if s != nil && s.sandbox != nil {
		_ = s.sandbox.Close()
	}
}
