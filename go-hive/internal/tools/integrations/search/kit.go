package search

// Local type aliases keep the moved provider code reading like the rest of the
// integrations port while this package depends on integrationkit only.

import "github.com/shark2202/go_hive/go-hive/internal/tools/integrationkit"

type (
	Tool         = integrationkit.Tool
	Action       = integrationkit.Action
	Runtime      = integrationkit.Runtime
	Registry     = integrationkit.Registry
	ActionFunc   = integrationkit.ActionFunc
	ModuleConfig = integrationkit.ModuleConfig
)

// param builds a JSON-schema property with only a type.
func param(typ string) map[string]any { return integrationkit.Param(typ) }

// paramDefault builds a JSON-schema property with an upstream default.
func paramDefault(typ string, value any) map[string]any {
	return integrationkit.ParamDefault(typ, value)
}

// paramEnumDefault builds an enum property with an upstream default and the
// upstream Literal member order (Python Literal[...]).
func paramEnumDefault(typ string, value any, values []string) map[string]any {
	return integrationkit.ParamEnumDefault(typ, value, values)
}

func stringArg(input map[string]any, name string) string {
	return integrationkit.StringArg(input, name)
}

func intArg(input map[string]any, name string, fallback int) int {
	return integrationkit.IntArg(input, name, fallback)
}
