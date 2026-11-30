package server

// Strict-account preflight for the queen tool surface.
//
// The queen session runs with strict-account mode on: when a credential-bound
// tool is called without account=<alias> and more than one account is
// authorized for its provider (Aden-managed and collected local accounts
// together), the tool must not silently pick the first account. The preflight
// answers with the same structured account_selection_required payload the
// Python loop's _queen_account_preflight returns, before the model-facing
// implementation runs.
//
// Parity: core/framework/agent_loop/agent_loop.py::_queen_account_preflight
// Parity: tools/src/aden_tools/credentials/store_adapter.py::queen_strict_account_mode

import (
	"encoding/json"
	"fmt"
	"strings"

	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
	"github.com/shark2202/go_hive/go-hive/internal/credentials"
	"github.com/shark2202/go_hive/go-hive/internal/tools"
)

const c12AccountSelectionRequired = "account_selection_required"

// c12StrictAccountPreflight returns the account_selection_required ToolResult
// when strict mode is on, the tool is credential-bound, the model supplied no
// account alias, and the session's merged credential view authorizes more than
// one account for the tool's provider. It returns handled=false in every other
// case so the tool call keeps its existing behavior.
//
// Parity: core/framework/agent_loop/agent_loop.py::_queen_account_preflight
func c12StrictAccountPreflight(strict bool, source tools.AccountSource, toolName string, input map[string]any) (agentloop.ToolResult, bool) {
	if !strict || source == nil {
		return agentloop.ToolResult{}, false
	}
	name := strings.TrimSpace(toolName)
	if name == "" || c12SuppliedAccount(input) != "" {
		return agentloop.ToolResult{}, false
	}
	credentialID, provider, bound := c12CredentialProviderForTool(name)
	if !bound {
		return agentloop.ToolResult{}, false
	}
	// The source is the session's merged view: Accounts already counts the
	// Aden store and the local registry together, as the Python adapter does.
	accounts := source.Accounts(provider)
	if len(accounts) <= 1 {
		return agentloop.ToolResult{}, false
	}
	payload := c12AccountSelectionPayload(credentialID, provider, accounts)
	encoded, err := json.Marshal(payload)
	if err != nil {
		// The payload only carries strings and account dicts; a marshal
		// failure would be a programming error. Fail the call instead of
		// silently letting the tool pick an account.
		return agentloop.ToolResult{
			Content: fmt.Sprintf("account selection required for %s, but the payload could not be encoded: %v", name, err),
			IsError: true,
		}, true
	}
	return agentloop.ToolResult{Content: string(encoded), IsError: true}, true
}

// c12SuppliedAccount returns the trimmed account alias the model supplied.
// A non-string value is rendered the way Python's str() would render it.
func c12SuppliedAccount(input map[string]any) string {
	value, ok := input["account"]
	if !ok || value == nil {
		return ""
	}
	return strings.TrimSpace(fmt.Sprint(value))
}

// c12CredentialProviderForTool resolves a tool name to its generated
// credential id and the provider name used for the account lookup. The
// credential id is the tool->credential table's entry; the provider falls back
// to the credential id when the spec declares no Aden provider name, matching
// the Python preflight's spec.aden_provider_name or cred_name rule.
//
// Parity: tools/src/aden_tools/credentials/store_adapter.py::CredentialStoreAdapter.get_tool_provider_map
func c12CredentialProviderForTool(toolName string) (credentialID, provider string, bound bool) {
	credentialID = strings.TrimSpace(credentials.GeneratedToolProviderMap[toolName])
	if credentialID == "" {
		return "", "", false
	}
	provider = credentialID
	for _, spec := range credentials.GeneratedCredentialSpecs {
		if spec.CredentialID != credentialID && spec.Name != credentialID {
			continue
		}
		if name := strings.TrimSpace(spec.AdenProviderName); name != "" {
			provider = name
		}
		break
	}
	return credentialID, provider, true
}

// c12AccountSelectionPayload builds the model-visible selection payload,
// mirroring the Python preflight's dict (message and instructions included).
//
// Parity: core/framework/agent_loop/agent_loop.py::_queen_account_preflight
func c12AccountSelectionPayload(credentialID, provider string, accounts []map[string]any) map[string]any {
	available := make([]map[string]any, 0, len(accounts))
	for _, account := range accounts {
		alias, _ := account["alias"].(string)
		available = append(available, map[string]any{
			"alias":    alias,
			"identity": c12AccountIdentity(account["identity"]),
		})
	}
	return map[string]any{
		"error":              c12AccountSelectionRequired,
		"credential_id":      credentialID,
		"provider":           provider,
		"available_accounts": available,
		"message": fmt.Sprintf(
			"Multiple %s accounts are authorized; specify which one to use via account=<alias>.",
			provider,
		),
		"instructions": "Multiple accounts are authorized for this provider. " +
			"Ask the user which one to use, then re-call this tool " +
			"with account=<alias> set to one of the listed aliases.",
	}
}

// c12AccountIdentity normalizes the account identity dict: the store returns
// map[string]string, the local registry map[string]string, and an unknown
// provider shape degrades to an empty object as Python's “or {}“ does.
func c12AccountIdentity(value any) map[string]any {
	switch identity := value.(type) {
	case map[string]any:
		return identity
	case map[string]string:
		out := make(map[string]any, len(identity))
		for key, member := range identity {
			out[key] = member
		}
		return out
	default:
		return map[string]any{}
	}
}
