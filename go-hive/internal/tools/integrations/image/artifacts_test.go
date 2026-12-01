package image

import (
	"path/filepath"
	"testing"
)

// TestArtifactDirPreservesStoragePathVerbatim pins the image resolver to
// upstream's `_resolve_image_artifact_dir`: HIVE_STORAGE_PATH is read with
// os.environ semantics (raw value, truthiness test, no trim, no "~"
// expansion) and only HIVE_HOME is expanduser()'d. The table covers unset,
// empty, whitespace-only, absolute, padded and tilde values.
//
// Parity: tools/src/aden_tools/tools/image_gen_tool/image_gen_tool.py::_resolve_image_artifact_dir
func TestArtifactDirPreservesStoragePathVerbatim(t *testing.T) {
	home := t.TempDir()
	cases := []struct {
		name   string
		values map[string]string
		want   string
	}{
		{
			name:   "unset falls back to hive home",
			values: map[string]string{"HIVE_HOME": filepath.Join(home, "hive")},
			want:   filepath.Join(home, "hive", "tool-artifacts"),
		},
		{
			name:   "empty falls back to dot hive",
			values: map[string]string{"HIVE_STORAGE_PATH": ""},
			want:   filepath.Join(home, ".hive", "tool-artifacts"),
		},
		{
			name:   "absolute storage wins",
			values: map[string]string{"HIVE_STORAGE_PATH": filepath.Join(home, "srv", "storage"), "HIVE_HOME": filepath.Join(home, "hive")},
			want:   filepath.Join(home, "srv", "storage", "data"),
		},
		{
			name:   "padded storage is not trimmed",
			values: map[string]string{"HIVE_STORAGE_PATH": "  /srv/store  "},
			want:   filepath.Join("  /srv/store  ", "data"),
		},
		{
			name:   "whitespace-only storage is truthy",
			values: map[string]string{"HIVE_STORAGE_PATH": "   "},
			want:   filepath.Join("   ", "data"),
		},
		{
			name:   "tilde storage is not expanded",
			values: map[string]string{"HIVE_STORAGE_PATH": "~/sessions"},
			want:   filepath.Join("~/sessions", "data"),
		},
		{
			name:   "hive home tilde still expands",
			values: map[string]string{"HIVE_HOME": "~/hive-root"},
			want:   filepath.Join(home, "hive-root", "tool-artifacts"),
		},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			got, err := artifactDir(storageEnv{
				getenv:      func(name string) string { return testCase.values[name] },
				userHomeDir: func() (string, error) { return home, nil },
			})
			if err != nil {
				t.Fatalf("artifactDir: %v", err)
			}
			if got != testCase.want {
				t.Fatalf("artifactDir = %q, want %q", got, testCase.want)
			}
		})
	}
}

// TestArtifactDirBlankStoragePathIsNotAFallback pins the complement: a
// whitespace-only HIVE_STORAGE_PATH is truthy upstream, so it must not fall
// through to HIVE_HOME or ~/.hive.
// Parity: tools/src/aden_tools/tools/image_gen_tool/image_gen_tool.py::_resolve_image_artifact_dir
func TestArtifactDirBlankStoragePathIsNotAFallback(t *testing.T) {
	got, err := artifactDir(storageEnv{
		getenv: func(name string) string {
			switch name {
			case "HIVE_STORAGE_PATH":
				return "   "
			case "HIVE_HOME":
				return "/should/not/win"
			}
			return ""
		},
		userHomeDir: func() (string, error) { return t.TempDir(), nil },
	})
	if err != nil {
		t.Fatalf("artifactDir: %v", err)
	}
	if want := filepath.Join("   ", "data"); got != want {
		t.Fatalf("artifactDir = %q, want %q", got, want)
	}
}
