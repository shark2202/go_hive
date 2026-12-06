package queenmail

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func writeQueenProfile(t *testing.T, homeRoot, queenID, name, title string) {
	t.Helper()
	dir := filepath.Join(homeRoot, "queens", queenID)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatal(err)
	}
	body := "name: " + name + "\ntitle: " + title + "\n"
	if err := os.WriteFile(filepath.Join(dir, "profile.yaml"), []byte(body), 0o644); err != nil {
		t.Fatal(err)
	}
}

func decodeSection(t *testing.T, raw string) map[string]any {
	t.Helper()
	var hive map[string]any
	decoder := json.NewDecoder(strings.NewReader(raw))
	decoder.UseNumber()
	if err := decoder.Decode(&hive); err != nil {
		t.Fatal(err)
	}
	return hive
}

// Parity-exempt: the section parser has no Python pytest counterpart; its
// defaults are pinned from framework/config.py::get_queen_mail_config.
func TestQueenMailConfigReadsTheSection(t *testing.T) {
	hive := decodeSection(t, `{"queen_mail": {
		"enabled": true,
		"queens": ["queen_ava", "queen_ivy"],
		"daily_limit": 5,
		"max_depth": 3,
		"max_parallel_turns": 4,
		"claude_code": {"queen_claude": {"name": "Claude", "title": "Engineer"}, "queen_empty": {}}
	}}`)
	config := ConfigFromHive(hive)
	if !config.Enabled || config.DailyLimit != 5 || config.MaxDepth != 3 || config.MaxParallelTurns != 4 {
		t.Fatalf("config = %+v", config)
	}
	if len(config.Queens) != 2 || config.Queens[0] != "queen_ava" {
		t.Fatalf("queens = %#v", config.Queens)
	}
	if entry := config.ClaudeCode["queen_claude"]; entry.Name != "Claude" || entry.Title != "Engineer" {
		t.Fatalf("claude = %+v", entry)
	}
	if entry := config.ClaudeCode["queen_empty"]; entry.Name != "queen_empty" || entry.Title != DefaultClaudeTitle {
		t.Fatalf("default claude = %+v", entry)
	}
}

// Parity-exempt: invalid-value fallbacks have no Python pytest counterpart;
// pinned from get_queen_mail_config's `positive` helper and `is True` check.
func TestQueenMailConfigFallsBackOnInvalidValues(t *testing.T) {
	hive := decodeSection(t, `{"queen_mail": {
		"enabled": "yes",
		"queens": "queen_ava",
		"daily_limit": 0,
		"max_depth": -2,
		"max_parallel_turns": 2.5,
		"claude_code": {"": {"name": "Nobody"}, "queen_claude": "not-an-object"}
	}}`)
	config := ConfigFromHive(hive)
	if config.Enabled {
		t.Fatal("enabled must be strictly true")
	}
	if config.Queens != nil {
		t.Fatalf("queens = %#v, want nil", config.Queens)
	}
	if config.DailyLimit != DefaultDailyLimit || config.MaxDepth != DefaultMaxDepth || config.MaxParallelTurns != DefaultMaxParallelTurns {
		t.Fatalf("limits = %+v", config)
	}
	if len(config.ClaudeCode) != 0 {
		t.Fatalf("claude = %#v", config.ClaudeCode)
	}
}

// Parity: framework/server/tests/test_claude_code_queens.py::test_a_claude_code_queen_takes_part_whatever_queens_says
func TestAClaudeCodeQueenTakesPartWhateverQueensSays(t *testing.T) {
	hive := decodeSection(t, `{"queen_mail": {
		"enabled": true,
		"queens": ["queen_ava", "queen_ivy"],
		"claude_code": {"queen_claude": {"name": "Claude", "title": "Engineer"}}
	}}`)
	config := ConfigFromHive(hive)
	if !config.Includes("queen_claude") {
		t.Fatal("a configured claude queen must take part")
	}
	if config.Includes("queen_zed") {
		t.Fatal("queen_zed is not in queen_mail.queens")
	}
	if !config.Includes("queen_ava") {
		t.Fatal("queen_ava is listed")
	}
}

// Parity-exempt: queen mail groups (gohive extension)
func TestConfigReadsGroupsAndLimitMode(t *testing.T) {
	config := ConfigFromHive(map[string]any{
		"queen_mail": map[string]any{
			"enabled": true,
			"queens":  []any{"queen_ava", "queen_ivy"},
			"groups": map[string]any{
				"research": []any{"queen_ava", "queen_ivy", "queen_ava"},
				"ops":      []any{"queen_zed"},
			},
			"group_limit_mode": "per_recipient",
		},
	})
	if config.GroupLimitMode != GroupLimitPerRecipient {
		t.Fatalf("mode = %q", config.GroupLimitMode)
	}
	got := config.Groups["research"]
	want := []string{"queen_ava", "queen_ivy"}
	if len(got) != len(want) || got[0] != want[0] || got[1] != want[1] {
		t.Fatalf("research = %#v", got)
	}
	if len(config.Groups["ops"]) != 1 || config.Groups["ops"][0] != "queen_zed" {
		t.Fatalf("ops = %#v", config.Groups["ops"])
	}
}

// Parity-exempt: queen mail groups (gohive extension)
func TestConfigGroupLimitModeDefaultsToPerSend(t *testing.T) {
	config := DefaultConfig()
	if config.GroupLimitMode != GroupLimitPerSend {
		t.Fatalf("default mode = %q", config.GroupLimitMode)
	}
	parsed := ConfigFromHive(map[string]any{"queen_mail": map[string]any{"enabled": true}})
	if parsed.GroupLimitMode != GroupLimitPerSend {
		t.Fatalf("parsed default = %q", parsed.GroupLimitMode)
	}
	invalid := ConfigFromHive(map[string]any{"queen_mail": map[string]any{
		"enabled":          true,
		"group_limit_mode": "nonsense",
	}})
	if invalid.GroupLimitMode != GroupLimitPerSend {
		t.Fatalf("invalid mode = %q", invalid.GroupLimitMode)
	}
}

// Parity-exempt: queen mail groups (gohive extension)
func TestConfigRejectsInvalidGroupNames(t *testing.T) {
	config := ConfigFromHive(map[string]any{"queen_mail": map[string]any{
		"enabled": true,
		"groups": map[string]any{
			"Bad Name!": []any{"queen_ava"},
			"ok-name_1": []any{"queen_ava"},
		},
	}})
	if _, present := config.Groups["Bad Name!"]; present {
		t.Fatalf("invalid group name kept: %#v", config.Groups)
	}
	if _, present := config.Groups["ok-name_1"]; !present {
		t.Fatalf("valid group name dropped: %#v", config.Groups)
	}
}

// Parity-exempt: queen mail groups (gohive extension)
func TestConfigDropsInvalidGroupMembers(t *testing.T) {
	config := ConfigFromHive(map[string]any{"queen_mail": map[string]any{
		"enabled": true,
		"groups": map[string]any{
			"research":   []any{"queen_ava", 7, "", "queen_ivy"},
			"not-a-list": "queen_ava",
		},
	}})
	got := config.Groups["research"]
	if len(got) != 2 || got[0] != "queen_ava" || got[1] != "queen_ivy" {
		t.Fatalf("research = %#v", got)
	}
	if _, present := config.Groups["not-a-list"]; present {
		t.Fatalf("a group whose value is not a list must be dropped: %#v", config.Groups)
	}
}
