package agentloop

import (
	"context"
	"encoding/json"
	"errors"
	"testing"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/credentials"
)

// c12ExpiredCredentialError produces the real reauth error the credential
// store raises when an OAuth token has expired and no provider can refresh it.
// Building it through the store (instead of a bare struct literal) keeps the
// operator-facing message non-empty, so the test can prove the model receives
// the structured payload rather than that message.
func c12ExpiredCredentialError(t *testing.T) *credentials.CredentialExpiredError {
	t.Helper()
	past := time.Now().Add(-time.Hour).UTC()
	credential := credentials.NewCredentialObject("google")
	credential.CredentialType = credentials.CredentialTypeOAuth2
	credential.AutoRefresh = true
	credential.Keys.Set(&credentials.CredentialKey{Name: "access_token", Value: "stale-token", ExpiresAt: &past})
	credential.Keys.Set(credentials.NewCredentialKey("_alias", "work"))
	credential.Keys.Set(credentials.NewCredentialKey("_integration_type", "google"))
	store := credentials.NewCredentialStore(
		credentials.WithStorage(credentials.NewInMemoryStorage(map[string]*credentials.CredentialObject{
			"google": credential,
		})),
		credentials.WithAutoRefresh(true),
	)
	_, err := store.GetEx("google", true)
	var expired *credentials.CredentialExpiredError
	if !errors.As(err, &expired) {
		t.Fatalf("store error = %T %v, want *credentials.CredentialExpiredError", err, err)
	}
	expired.HelpURL = "https://hive.adenhq.com/credentials/google"
	return expired
}

// Parity: framework/agent_loop/agent_loop.py::_build_tool_error_result
func TestLoopExecutorCredentialExpiredPayload(t *testing.T) {
	expired := c12ExpiredCredentialError(t)
	if expired.Error() == "" {
		t.Fatal("fixture error carries no message")
	}
	cases := []struct {
		name    string
		timeout float64
	}{
		{name: "untimed executor", timeout: 0},
		{name: "timed executor", timeout: 5},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			loop := NewAgentLoop(DefaultLoopConfig(), func(ToolCallRequest) (ToolResult, error) {
				return ToolResult{}, expired
			})
			result := loop.callExecutorWithTimeout(context.Background(), ToolCallRequest{Name: "gmail_get_message"}, tc.timeout)
			if !result.IsError {
				t.Fatalf("result = %#v, want IsError=true", result)
			}
			if result.Content == expired.Error() {
				t.Fatalf("content is the raw error message %q, want a structured payload", result.Content)
			}
			var payload map[string]any
			if err := json.Unmarshal([]byte(result.Content), &payload); err != nil {
				t.Fatalf("content is not JSON: %q: %v", result.Content, err)
			}
			if payload["error"] != "credential_expired" {
				t.Fatalf("error = %v, want credential_expired", payload["error"])
			}
			if payload["reauth_url"] != expired.HelpURL {
				t.Fatalf("reauth_url = %v, want %q", payload["reauth_url"], expired.HelpURL)
			}
			if payload["credential_id"] != "google" || payload["provider"] != "google" || payload["alias"] != "work" {
				t.Fatalf("payload = %#v, want google/google/work", payload)
			}
			if payload["message"] != expired.Error() {
				t.Fatalf("message = %v, want %q", payload["message"], expired.Error())
			}
		})
	}
}

// Parity-exempt: Go-side guard that a non-credential executor error keeps the
// existing raw-message result (the Python converter also falls through).
func TestLoopExecutorNonCredentialErrorKeepsRawMessage(t *testing.T) {
	loop := NewAgentLoop(DefaultLoopConfig(), func(ToolCallRequest) (ToolResult, error) {
		return ToolResult{}, errors.New("executor exploded")
	})
	result := loop.callExecutorWithTimeout(context.Background(), ToolCallRequest{Name: "gmail_get_message"}, 0)
	if !result.IsError || result.Content != "executor exploded" {
		t.Fatalf("result = %#v, want the raw executor error", result)
	}
}
