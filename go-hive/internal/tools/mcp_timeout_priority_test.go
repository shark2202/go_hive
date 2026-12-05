package tools

import (
	"testing"
	"time"
)

// TestMCPCallResultTimeoutEnv pins the resolution of the MCP tools/call
// timeout: HIVE_MCP_CALL_RESULT_TIMEOUT when it carries a positive decimal
// integer, else the built-in 240s ceiling. configuration.json has no MCP block
// (the Python reference has no file-level timeout either), so the environment
// is the only override.
//
// Parity: core/framework/loader/mcp_client.py — _CALL_RESULT_TIMEOUT reads
// HIVE_MCP_CALL_RESULT_TIMEOUT once at import; <=0/garbage keeps 240s.
func TestMCPCallResultTimeoutEnv(t *testing.T) {
	cases := []struct {
		name string
		env  string
		want time.Duration
	}{
		{name: "default", env: "", want: 240 * time.Second},
		{name: "env wins", env: "12", want: 12 * time.Second},
		{name: "invalid env keeps default", env: "abc", want: 240 * time.Second},
		{name: "non-positive env keeps default", env: "0", want: 240 * time.Second},
		{name: "negative env keeps default", env: "-3", want: 240 * time.Second},
		{name: "whitespace env is unset", env: "   ", want: 240 * time.Second},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			t.Setenv("HIVE_MCP_CALL_RESULT_TIMEOUT", tc.env)
			if got := MCPCallResultTimeout(); got != tc.want {
				t.Fatalf("MCPCallResultTimeout() = %s, want %s", got, tc.want)
			}
		})
	}
}
