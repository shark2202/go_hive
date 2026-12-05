package claudecode

// Phase 0 golden contract: pin the Claude Code queen's exact command line,
// environment and audit-line shape so the Phase 1 interface refactor cannot
// drift them. These assertions describe current behaviour; they must stay
// byte-for-byte true for every Claude Code queen.

import (
	"encoding/json"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"testing"
)

var sessionIDPattern = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$`)

// TestHerTurnCommandLineIsTheFrozenContract pins the full argv of a first turn
// and of the resumed second turn, in order. Anything the refactor moves must
// show up here first.
// Parity-exempt: Claude Code frozen CLI contract (gohive extension)
func TestHerTurnCommandLineIsTheFrozenContract(t *testing.T) {
	h := newClaudeHarness(t, nil)
	h.queueResult(t, "First.")
	h.queueResult(t, "Second.")

	if _, err := h.mail.Send(ava, "session_ava", claude, "Hello?", nil); err != nil {
		t.Fatal(err)
	}
	h.waitReplies(t, 1)
	if _, err := h.mail.Send(ava, "session_ava", claude, "Again?", nil); err != nil {
		t.Fatal(err)
	}
	h.waitReplies(t, 2)

	runs := h.runs(t)
	if len(runs) != 2 {
		t.Fatalf("runs = %d, want 2", len(runs))
	}

	// The fake records "$@" (arguments only), not $0.
	first := runs[0]
	if len(first.args) != 15 {
		t.Fatalf("first args (%d) = %#v", len(first.args), first.args)
	}
	if got := first.args[0:3]; strings.Join(got, " ") != "-p --output-format json" {
		t.Fatalf("output flags = %#v", got)
	}
	if first.args[3] != "--session-id" || !sessionIDPattern.MatchString(first.args[4]) {
		t.Fatalf("session args = %#v", first.args[3:5])
	}
	sessionID := first.args[4]
	if got := first.args[5:7]; strings.Join(got, " ") != "--permission-mode default" {
		t.Fatalf("permission args = %#v", got)
	}
	if first.args[7] != "--mcp-config" || first.args[9] != "--strict-mcp-config" {
		t.Fatalf("mcp args = %#v", first.args[7:10])
	}
	mcpPath := first.args[8]
	if _, err := os.Stat(mcpPath); !os.IsNotExist(err) {
		t.Fatalf("mcp config must be removed after the turn: %v", err)
	}
	if first.args[10] != "--allowedTools" ||
		first.args[11] != claudeMCPTools[0] ||
		first.args[12] != claudeMCPTools[1] {
		t.Fatalf("allowed tools = %#v", first.args[10:13])
	}
	if first.args[13] != "--append-system-prompt" {
		t.Fatalf("system prompt flag = %q", first.args[13])
	}
	if first.args[14] != claudeSystemNote("Claude") {
		t.Fatalf("system note = %q", first.args[14])
	}

	second := runs[1]
	if len(second.args) != 15 {
		t.Fatalf("second args (%d) = %#v", len(second.args), second.args)
	}
	if second.args[3] != "--resume" || second.args[4] != sessionID {
		t.Fatalf("resume args = %#v", second.args[3:5])
	}

	home := filepath.Join(h.home.Root, "claude_code", claude)
	if got := first.env["CLAUDE_CONFIG_DIR"]; got != filepath.Join(home, "config") {
		t.Fatalf("CLAUDE_CONFIG_DIR = %q", got)
	}
	if first.env["ANTHROPIC_API_KEY"] != "sk-ant-test-key" {
		t.Fatalf("ANTHROPIC_API_KEY = %q", first.env["ANTHROPIC_API_KEY"])
	}
	if _, present := first.env["HIVE_CREDENTIAL_KEY"]; present {
		t.Fatalf("Hive's secret leaked into her environment")
	}
}

// TestTheAuditLineKeepsItsFrozenShape pins the audit line's field order and
// keeps the letter text out of queens/mail.jsonl. A future provider field
// (runner) may only be appended at the end; nothing else may move.
// Parity-exempt: Claude Code frozen audit contract (gohive extension)
func TestTheAuditLineKeepsItsFrozenShape(t *testing.T) {
	h := newClaudeHarness(t, nil)
	h.queueResult(t, "Noted.")
	if _, err := h.mail.Send(ava, "session_ava", claude, "A secret letter.", nil); err != nil {
		t.Fatal(err)
	}
	h.waitReplies(t, 1)

	data, err := os.ReadFile(filepath.Join(h.home.Root, "queens", "mail.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	lines := strings.Split(strings.TrimSpace(string(data)), "\n")
	var messageLine string
	for _, line := range lines {
		if strings.Contains(line, `"kind":"message"`) {
			messageLine = line
			break
		}
	}
	if messageLine == "" {
		t.Fatalf("no message hop in audit log: %s", strings.Join(lines, "\n"))
	}
	keys := jsonObjectKeys(t, messageLine)
	want := []string{
		"id", "at", "kind", "from", "to", "from_session", "to_session",
		"caused_by", "depth", "chars",
	}
	if len(keys) < len(want) || strings.Join(keys[:len(want)], ",") != strings.Join(want, ",") {
		t.Fatalf("audit keys = %#v, want prefix %#v", keys, want)
	}
	// Phase 1 may append runner; nothing else is allowed after the frozen set.
	for _, key := range keys[len(want):] {
		if key != "runner" {
			t.Fatalf("unexpected audit key %q", key)
		}
	}
	for _, line := range lines {
		if strings.Contains(line, "A secret letter.") {
			t.Fatalf("the audit log must not carry the letter text: %s", line)
		}
	}

	var record map[string]any
	if err := json.Unmarshal([]byte(messageLine), &record); err != nil {
		t.Fatal(err)
	}
	if record["kind"] != "message" {
		t.Fatalf("kind = %#v, want message", record["kind"])
	}
	if _, present := record["text"]; present {
		t.Fatalf("audit record carries text: %#v", record)
	}
}

func jsonObjectKeys(t *testing.T, line string) []string {
	t.Helper()
	decoder := json.NewDecoder(strings.NewReader(line))
	token, err := decoder.Token()
	if err != nil {
		t.Fatal(err)
	}
	if delim, ok := token.(json.Delim); !ok || delim != '{' {
		t.Fatalf("audit line is not an object: %s", line)
	}
	var keys []string
	for decoder.More() {
		keyToken, err := decoder.Token()
		if err != nil {
			t.Fatal(err)
		}
		key, ok := keyToken.(string)
		if !ok {
			t.Fatalf("object key is not a string: %#v", keyToken)
		}
		keys = append(keys, key)
		var value json.RawMessage
		if err := decoder.Decode(&value); err != nil {
			t.Fatal(err)
		}
	}
	return keys
}
