package colonyfork

// Direct package tests for the fork's on-disk copy contract. The rest of the
// fork behaviour is pinned end to end from internal/cli, where the lifecycle
// fixture lives.

import (
	"os"
	"path/filepath"
	"testing"
)

// Parity: core/framework/server/routes_execution.py::fork_session_into_colony (copytree dirs_exist_ok)
func TestCopyTreeMergeKeepsDestinationOnlyFiles(t *testing.T) {
	src := t.TempDir()
	dst := t.TempDir()
	if err := os.MkdirAll(filepath.Join(src, "conversations", "parts"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(filepath.Join(dst, "conversations", "parts"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(src, "conversations", "parts", "0000000000.json"), []byte("source"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dst, "conversations", "parts", "0000000000.json"), []byte("stale"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dst, "destination-only.txt"), []byte("kept"), 0o644); err != nil {
		t.Fatal(err)
	}

	if err := CopyTreeMerge(src, dst); err != nil {
		t.Fatalf("CopyTreeMerge: %v", err)
	}
	if got, _ := os.ReadFile(filepath.Join(dst, "conversations", "parts", "0000000000.json")); string(got) != "source" {
		t.Fatalf("merged part = %q, want the source file to win", got)
	}
	if got, _ := os.ReadFile(filepath.Join(dst, "destination-only.txt")); string(got) != "kept" {
		t.Fatalf("destination-only file = %q, want it preserved", got)
	}
}
