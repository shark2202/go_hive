package colony

import (
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/llm"
	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// Parity-exempt: 属性测试，由历史缺陷 18f938fb / 1312aaa9（worker 声明的工具集与 MCP allowlist
// 未生效）推导——任意工具定义列表、任意启用的 MCP 工具集合、任意 MCP 工具名全集：
// 过滤结果必须按原顺序保留所有非 MCP 工具与已启用的 MCP 工具，剔除未启用的 MCP 工具；
// allowlist 为 nil 时原样放行。
func TestPropertyToolAllowlistGatesExactlyTheDisabledMCPTools(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		runtime := &ColonyRuntime{}
		var defs []llm.ToolDef
		unique := map[string]bool{}
		for i, n := 0, g.IntRange(0, 8); i < n; i++ {
			name := g.StringOf("abcdefghijklmnopqrstuvwxyz_", 8) + g.OneOf("", "_mcp", "_builtin")
			if unique[name] {
				continue
			}
			unique[name] = true
			defs = append(defs, llm.ToolDef{Name: name})
		}
		mcpNames := map[string]struct{}{}
		for _, def := range defs {
			if g.Bool() {
				mcpNames[def.Name] = struct{}{}
			}
		}
		var enabled []string
		for name := range mcpNames {
			if g.Bool() {
				enabled = append(enabled, name)
			}
		}
		allow := g.Bool()
		if allow && enabled == nil {
			enabled = []string{}
		}
		if allow {
			runtime.SetToolAllowlist(enabled, mcpNames)
		} else {
			runtime.SetToolAllowlist(nil, mcpNames)
		}
		got := runtime.applyToolAllowlist(defs)
		var want []llm.ToolDef
		for _, def := range defs {
			_, isMCP := mcpNames[def.Name]
			if !allow || !isMCP || containsString(enabled, def.Name) {
				want = append(want, def)
			}
		}
		if len(got) != len(want) {
			g.Fatalf("allowlist result %v, want %v (enabled %v, mcp %v)", names(got), names(want), enabled, mcpNames)
		}
		for i := range want {
			if got[i].Name != want[i].Name {
				g.Fatalf("allowlist result %v, want %v (enabled %v, mcp %v)", names(got), names(want), enabled, mcpNames)
			}
		}
	})
}

func names(defs []llm.ToolDef) []string {
	out := make([]string, 0, len(defs))
	for _, def := range defs {
		out = append(out, def.Name)
	}
	return out
}
