package server

import (
	"sync"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/tools"
)

// fakeMCPAttacher is an in-memory tools.MCPAttacher shared by the root
// package's MCP tool-tier tests. It stayed behind when the MCP registry routes
// moved to internal/server/routesmcp because these tests still use it.
type fakeMCPAttacher struct {
	mu        sync.Mutex
	reloads   int
	reloadErr error
	gen       int64
	statuses  []tools.MCPServerStatus
}

func (f *fakeMCPAttacher) Attach(*tools.ToolRegistry) []tools.ServerResolution { return nil }

func (f *fakeMCPAttacher) Reload() error {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.reloads++
	if f.reloadErr != nil {
		return f.reloadErr
	}
	f.gen++
	return nil
}

func (f *fakeMCPAttacher) Status() []tools.MCPServerStatus {
	f.mu.Lock()
	defer f.mu.Unlock()
	return append([]tools.MCPServerStatus(nil), f.statuses...)
}

func (f *fakeMCPAttacher) Generation() int64 {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.gen
}

func installFakeAttacher(t *testing.T, attacher *fakeMCPAttacher) {
	t.Helper()
	tools.SetProcessMCP(attacher)
	t.Cleanup(func() { tools.SetProcessMCP(nil) })
}
