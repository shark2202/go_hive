package image

import (
	"path/filepath"
	"testing"
)

// TestArtifactDirNormalisesStoragePath pins the image resolver's deliberate
// HIVE_STORAGE_PATH normalisation: surrounding whitespace is trimmed and a
// leading "~" is expanded before "/data" is joined. Python's image tool takes
// the raw string and expands only HIVE_HOME, which is the registered
// path-resolution residual in contracts/env-vars.json (p0_residuals).
//
// Parity: tools/src/aden_tools/tools/image_gen_tool/image_gen_tool.py::_resolve_image_artifact_dir
func TestArtifactDirNormalisesStoragePath(t *testing.T) {
	home := t.TempDir()
	env := func(name string) string {
		switch name {
		case "HIVE_STORAGE_PATH":
			return "  ~/sessions  "
		}
		return ""
	}

	got, err := artifactDir(storageEnv{
		getenv:      env,
		userHomeDir: func() (string, error) { return home, nil },
	})
	if err != nil {
		t.Fatalf("artifactDir: %v", err)
	}
	if want := filepath.Join(home, "sessions", "data"); got != want {
		t.Fatalf("artifactDir = %q, want %q", got, want)
	}
}

// TestArtifactDirBlankStoragePathFallsBack pins the other half of the
// normalisation: a whitespace-only HIVE_STORAGE_PATH is ignored instead of
// becoming a literal blank directory name.
//
// Parity-exempt: the blank-value normalisation is a Go-side safety choice with
// no upstream test; Python keeps the whitespace-only value as a relative path.
func TestArtifactDirBlankStoragePathFallsBack(t *testing.T) {
	home := t.TempDir()
	got, err := artifactDir(storageEnv{
		getenv: func(name string) string {
			if name == "HIVE_STORAGE_PATH" {
				return "   "
			}
			return ""
		},
		userHomeDir: func() (string, error) { return home, nil },
	})
	if err != nil {
		t.Fatalf("artifactDir: %v", err)
	}
	if want := filepath.Join(home, ".hive", "tool-artifacts"); got != want {
		t.Fatalf("artifactDir = %q, want %q", got, want)
	}
}
