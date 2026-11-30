package server

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
	"github.com/shark2202/go_hive/go-hive/internal/credentials"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
	"github.com/shark2202/go_hive/go-hive/internal/tools"
)

// c12RecordedToolCall is one executor invocation the strict-account test sees.
type c12RecordedToolCall struct {
	name    string
	account string
	token   string
}

// c12MergedAccountSource builds the production adapter shape: an Aden-managed
// OAuth credential in the encrypted-store backend plus one collected local
// account for the same provider. GetAllAccountInfo merges both, which is what
// the strict-account preflight counts.
func c12MergedAccountSource(t *testing.T) *credentials.CredentialStoreAdapter {
	t.Helper()
	// The store-backed account: a google credential (the spec's base id) with
	// no alias, like an Aden-managed login.
	storeAccount := credentials.NewCredentialObject("google")
	storeAccount.CredentialType = credentials.CredentialTypeOAuth2
	storeAccount.Keys.Set(credentials.NewCredentialKey("access_token", "default-token"))
	storeAccount.Keys.Set(credentials.NewCredentialKey("_integration_type", "google"))
	store := credentials.NewCredentialStore(
		credentials.WithStorage(credentials.NewInMemoryStorage(map[string]*credentials.CredentialObject{
			"google": storeAccount,
		})),
		credentials.WithAutoRefresh(false),
	)
	// The collected local account: a second google account named "work".
	local := credentials.NewLocalCredentialRegistry(credentials.NewInMemoryStorage(nil))
	if _, err := local.SaveAccount("google", "work", "work-token", false, nil); err != nil {
		t.Fatalf("SaveAccount(google, work): %v", err)
	}
	return credentials.NewCredentialStoreAdapter(store, credentials.CatalogNamedSpecs(), local)
}

// c12SingleAccountSource builds the one-account fallback shape: only the
// collected local google account exists, so strict mode has no ambiguity.
func c12SingleAccountSource(t *testing.T) *credentials.CredentialStoreAdapter {
	t.Helper()
	local := credentials.NewLocalCredentialRegistry(credentials.NewInMemoryStorage(nil))
	if _, err := local.SaveAccount("google", "only", "only-token", false, nil); err != nil {
		t.Fatalf("SaveAccount(google, only): %v", err)
	}
	store := credentials.NewCredentialStore(
		credentials.WithStorage(credentials.NewInMemoryStorage(nil)),
		credentials.WithAutoRefresh(false),
	)
	return credentials.NewCredentialStoreAdapter(store, credentials.CatalogNamedSpecs(), local)
}

// c12NewStrictAccountRuntime builds a queen runtime whose executor records the
// calls it receives and resolves the supplied account's token through the
// session credential view, the way an account-aware integration tool does.
func c12NewStrictAccountRuntime(t *testing.T, strict bool, source tools.AccountSource) (*ChatRuntime, *[]c12RecordedToolCall) {
	t.Helper()
	calls := []c12RecordedToolCall{}
	runtime, err := NewChatRuntime(ChatRuntimeDeps{
		LLM:   &fakeChatLLM{},
		Tools: []llm.ToolDef{{Name: "gmail_get_message"}},
		Execute: func(_ context.Context, name string, input map[string]any) (string, bool, error) {
			account, _ := input["account"].(string)
			token, _ := source.AccountToken("google", account)
			calls = append(calls, c12RecordedToolCall{
				name:    name,
				account: strings.TrimSpace(account),
				token:   token,
			})
			return `{"ok":true}`, false, nil
		},
		Root:          t.TempDir(),
		SessionID:     "s-c12-strict-account",
		StrictAccount: strict,
		AccountSource: source,
	})
	if err != nil {
		t.Fatalf("NewChatRuntime: %v", err)
	}
	t.Cleanup(func() { _ = runtime.Close() })
	return runtime, &calls
}

// Parity: framework/agent_loop/agent_loop.py::_queen_account_preflight
// Parity: tools/src/aden_tools/credentials/store_adapter.py::queen_strict_account_mode
func TestQueenStrictAccountPreflightRequiresAlias(t *testing.T) {
	t.Run("strict on without account returns the selection payload", func(t *testing.T) {
		runtime, calls := c12NewStrictAccountRuntime(t, true, c12MergedAccountSource(t))
		result, err := runtime.executeTool(agentloop.ToolCallRequest{Name: "gmail_get_message"})
		if err != nil {
			t.Fatalf("executeTool: %v", err)
		}
		if !result.IsError {
			t.Fatalf("result = %#v, want IsError=true", result)
		}
		var payload map[string]any
		if err := json.Unmarshal([]byte(result.Content), &payload); err != nil {
			t.Fatalf("content is not JSON: %q: %v", result.Content, err)
		}
		if payload["error"] != "account_selection_required" {
			t.Fatalf("error = %v, want account_selection_required", payload["error"])
		}
		if payload["credential_id"] != "google" || payload["provider"] != "google" {
			t.Fatalf("credential/provider = %v/%v, want google/google", payload["credential_id"], payload["provider"])
		}
		accounts, _ := payload["available_accounts"].([]any)
		if len(accounts) != 2 {
			t.Fatalf("available_accounts = %#v, want 2", payload["available_accounts"])
		}
		if message, _ := payload["message"].(string); !strings.Contains(message, "account=<alias>") {
			t.Fatalf("message = %q, want the account=<alias> instruction", message)
		}
		if instructions, _ := payload["instructions"].(string); !strings.Contains(instructions, "re-call this tool") {
			t.Fatalf("instructions = %q, want the re-call instruction", instructions)
		}
		if len(*calls) != 0 {
			t.Fatalf("implementation ran despite the preflight: %#v", *calls)
		}
	})

	t.Run("strict on with account calls the implementation with the account token", func(t *testing.T) {
		runtime, calls := c12NewStrictAccountRuntime(t, true, c12MergedAccountSource(t))
		result, err := runtime.executeTool(agentloop.ToolCallRequest{
			Name:  "gmail_get_message",
			Input: map[string]any{"account": "work"},
		})
		if err != nil {
			t.Fatalf("executeTool: %v", err)
		}
		if result.IsError {
			t.Fatalf("result = %#v, want the implementation result", result)
		}
		if len(*calls) != 1 {
			t.Fatalf("calls = %#v, want 1", *calls)
		}
		if call := (*calls)[0]; call.name != "gmail_get_message" || call.account != "work" || call.token != "work-token" {
			t.Fatalf("call = %#v, want gmail_get_message with account %q token %q", call, "work", "work-token")
		}
	})

	t.Run("strict off without account keeps the fallback", func(t *testing.T) {
		runtime, calls := c12NewStrictAccountRuntime(t, false, c12MergedAccountSource(t))
		result, err := runtime.executeTool(agentloop.ToolCallRequest{Name: "gmail_get_message"})
		if err != nil {
			t.Fatalf("executeTool: %v", err)
		}
		if result.IsError {
			t.Fatalf("result = %#v, want the implementation result", result)
		}
		if len(*calls) != 1 || (*calls)[0].account != "" {
			t.Fatalf("calls = %#v, want one call without a supplied account", *calls)
		}
	})

	t.Run("single account without account keeps the fallback", func(t *testing.T) {
		runtime, calls := c12NewStrictAccountRuntime(t, true, c12SingleAccountSource(t))
		result, err := runtime.executeTool(agentloop.ToolCallRequest{Name: "gmail_get_message"})
		if err != nil {
			t.Fatalf("executeTool: %v", err)
		}
		if result.IsError {
			t.Fatalf("result = %#v, want the implementation result", result)
		}
		if len(*calls) != 1 || (*calls)[0].account != "" {
			t.Fatalf("calls = %#v, want one call without a supplied account", *calls)
		}
	})
}

// Parity: tools/tests/test_credentials_tool.py::test_strict_mode_counts_local_accounts
func TestQueenStrictAccountPreflightCountsLocalAndAdenAccountsTogether(t *testing.T) {
	source := c12MergedAccountSource(t)
	accounts := source.Accounts("google")
	if len(accounts) != 2 {
		t.Fatalf("Accounts(google) = %#v, want the Aden + local accounts", accounts)
	}
	var aden, local bool
	for _, account := range accounts {
		if account["source"] == "local" {
			local = true
			continue
		}
		aden = true
	}
	if !aden || !local {
		t.Fatalf("accounts = %#v, want one Aden and one local account", accounts)
	}
	// The preflight itself counts that merged view: two authorized accounts
	// and no alias must produce the payload.
	result, handled := c12StrictAccountPreflight(true, source, "gmail_get_message", nil)
	if !handled || !result.IsError {
		t.Fatalf("preflight = (%#v, %v), want the selection payload", result, handled)
	}
	var payload map[string]any
	if err := json.Unmarshal([]byte(result.Content), &payload); err != nil {
		t.Fatalf("content is not JSON: %q: %v", result.Content, err)
	}
	available, _ := payload["available_accounts"].([]any)
	if fmt.Sprint(payload["error"]) != "account_selection_required" || len(available) != 2 {
		t.Fatalf("payload = %#v, want two available accounts", payload)
	}
}
