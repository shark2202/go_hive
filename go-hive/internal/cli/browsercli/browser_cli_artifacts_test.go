package browsercli

import (
	"path/filepath"
	"testing"
)

// TestBrowserCLIArtifactDirPreservesStoragePath pins the CLI-side resolver to
// upstream's `_resolve_browser_artifact_dir`: HIVE_STORAGE_PATH is read with
// os.environ semantics (raw value, truthiness test, no trim, no "~"
// expansion). Only HIVE_HOME is expanduser()'d upstream; this resolver keeps
// its existing HIVE_HOME handling.
//
// Parity: tools/src/gcu/browser/tools/inspection.py::_resolve_browser_artifact_dir
func TestBrowserCLIArtifactDirPreservesStoragePath(t *testing.T) {
	cases := []struct {
		name   string
		values map[string]string
		want   string
	}{
		{
			name:   "unset falls back to hive home",
			values: map[string]string{"HIVE_HOME": "/tmp/hive-home"},
			want:   filepath.Join("/tmp/hive-home", "tool-artifacts"),
		},
		{
			name:   "empty falls back",
			values: map[string]string{"HIVE_STORAGE_PATH": "", "HIVE_HOME": "/tmp/hive-home"},
			want:   filepath.Join("/tmp/hive-home", "tool-artifacts"),
		},
		{
			name:   "absolute storage wins",
			values: map[string]string{"HIVE_STORAGE_PATH": "/tmp/hive-store", "HIVE_HOME": "/tmp/hive-home"},
			want:   filepath.Join("/tmp/hive-store", "data"),
		},
		{
			name:   "padded storage is not trimmed",
			values: map[string]string{"HIVE_STORAGE_PATH": "  /tmp/hive-store  ", "HIVE_HOME": "/tmp/hive-home"},
			want:   filepath.Join("  /tmp/hive-store  ", "data"),
		},
		{
			name:   "whitespace-only storage is truthy",
			values: map[string]string{"HIVE_STORAGE_PATH": "   ", "HIVE_HOME": "/tmp/hive-home"},
			want:   filepath.Join("   ", "data"),
		},
		{
			name:   "tilde storage is not expanded",
			values: map[string]string{"HIVE_STORAGE_PATH": "~/sessions"},
			want:   filepath.Join("~/sessions", "data"),
		},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			env := func(name string) string { return testCase.values[name] }
			if got := browserCLIArtifactDir(env); got != testCase.want {
				t.Fatalf("browserCLIArtifactDir = %q, want %q", got, testCase.want)
			}
		})
	}
}
