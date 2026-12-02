package cli

import (
	"encoding/json"
	"os"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
)

// Parity-exempt: Go-only longmemeval benchmark config writer; upstream has no
// equivalent Go writer path or created_at preservation test.
//
// TestBenchmarkConfigWritePreservesCreatedAt covers the only Go writer outside
// internal/server: the longmemeval benchmark helper merges its llm section into
// the unmarshalled document, so installer-only metadata such as created_at
// must survive it too.
func TestBenchmarkConfigWritePreservesCreatedAt(t *testing.T) {
	home := hivehome.Home{Root: t.TempDir()}
	seed := map[string]any{
		"created_at":  "2026-01-15T12:00:00+00:00",
		"gcu_enabled": false,
		"llm":         map[string]any{"provider": "anthropic"},
	}
	data, err := json.Marshal(seed)
	if err != nil {
		t.Fatalf("marshal seed: %v", err)
	}
	if err := os.WriteFile(home.ConfigurationFile(), data, 0o644); err != nil {
		t.Fatalf("write seed: %v", err)
	}

	if err := ensureBenchmarkLLMConfig(home, "bench-model", "https://bench.example/v1", "BENCH_KEY"); err != nil {
		t.Fatalf("ensureBenchmarkLLMConfig: %v", err)
	}

	raw, err := os.ReadFile(home.ConfigurationFile())
	if err != nil {
		t.Fatalf("read config: %v", err)
	}
	var disk map[string]any
	if err := json.Unmarshal(raw, &disk); err != nil {
		t.Fatalf("parse config: %v", err)
	}
	if disk["created_at"] != "2026-01-15T12:00:00+00:00" {
		t.Fatalf("created_at = %#v, want the installer timestamp preserved", disk["created_at"])
	}
	if disk["gcu_enabled"] != false {
		t.Fatalf("gcu_enabled = %#v, want the unrelated key preserved", disk["gcu_enabled"])
	}
	llm, ok := disk["llm"].(map[string]any)
	if !ok {
		t.Fatalf("llm = %#v, want an object", disk["llm"])
	}
	if llm["provider"] != "anthropic" || llm["model"] != "bench-model" ||
		llm["api_base"] != "https://bench.example/v1" || llm["api_key_env_var"] != "BENCH_KEY" {
		t.Fatalf("llm = %#v, want provider preserved and the benchmark fields merged", llm)
	}
}
