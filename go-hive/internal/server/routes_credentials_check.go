package server

// Parity: framework/server/routes_credentials.py::handle_check_agent
//
// Composition alias for the credential semantics behind the check-agent route.
// The handler, the row shapes and the store/validation wiring live in
// internal/server/routescredentials; the route itself is mounted by
// internal/server/routesagents, which reads this parent-package entry point.

import (
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routescredentials"
)

// checkAgentCredentialRequirements keeps the historical parent-local name for
// the check-agent requirements projection app.go wires into routesagents.
func checkAgentCredentialRequirements(home hivehome.Home, ensureCredentialEnv func(), agentPath string, verify bool) (map[string]any, error) {
	return routescredentials.CheckAgentCredentialRequirements(home, ensureCredentialEnv, agentPath, verify)
}
