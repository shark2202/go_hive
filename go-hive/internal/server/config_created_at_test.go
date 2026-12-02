package server

// created_at is installer-written metadata that neither runtime reads. These
// tests pin the other half of that disposition: Go configuration writes load
// and mutate the parsed document, so unread installer keys survive.

import (
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
)

const installerCreatedAt = "2026-01-15T12:00:00+00:00"

// Parity-exempt: cross-writer Go-only conservation guard for installer
// created_at; upstream Python tests do not exercise Go's feature/profile/
// external-skill writers.
//
// TestCreatedAtSurvivesRepresentativeConfigWriters drives one writer from each
// runtime config surface (feature flags, profile, external skills). All of
// them share MutateHiveConfig, so the table fails if a writer starts from a
// fresh document.
func TestCreatedAtSurvivesRepresentativeConfigWriters(t *testing.T) {
	type configWriter func(home hivehome.Home) (int, map[string]any)
	writers := []struct {
		name  string
		write configWriter
	}{
		{
			name: "features",
			write: func(home hivehome.Home) (int, map[string]any) {
				return UpdateFeatures(home, map[string]any{
					"features": map[string]any{"memory_timeline": true},
				}, nil)
			},
		},
		{
			name: "profile",
			write: func(home hivehome.Home) (int, map[string]any) {
				return UpdateProfile(home, map[string]any{"displayName": "Ada"})
			},
		},
		{
			name: "external_skills",
			write: func(home hivehome.Home) (int, map[string]any) {
				return PutExternalSkills(home, map[string]any{"paths": []any{"/tmp/skills"}})
			},
		},
	}

	for _, testCase := range writers {
		t.Run(testCase.name, func(t *testing.T) {
			home := newFeatureHome(t)
			writeFeatureConfig(t, home, map[string]any{
				"created_at": installerCreatedAt,
				"channels":   map[string]any{"mychat": map[string]any{"enabled": true}},
			})

			if status, response := testCase.write(home); status != 200 {
				t.Fatalf("writer status = %d (%#v)", status, response)
			}
			disk := readFeatureConfig(t, home)
			if disk["created_at"] != installerCreatedAt {
				t.Fatalf("created_at = %#v, want the installer timestamp preserved", disk["created_at"])
			}
			if _, ok := disk["channels"].(map[string]any); !ok {
				t.Fatalf("channels = %#v, want the unrelated section preserved", disk["channels"])
			}
		})
	}
}

// Parity-exempt: Go-only source-level guard that every configuration writer
// uses MutateHiveConfig; upstream has no equivalent Go call-graph invariant.
//
// TestConfigurationWritesGoThroughMutateHiveConfig pins the write-path
// invariant behind "every Go configuration write preserves created_at":
// production code may only mutate the parsed document, never replace it with
// WriteHiveConfig/writeHiveConfigLocked. A new whole-document writer would
// silently drop installer-only keys.
func TestConfigurationWritesGoThroughMutateHiveConfig(t *testing.T) {
	_, source, _, ok := runtime.Caller(0)
	if !ok {
		t.Fatal("cannot locate the test source file")
	}
	dir := filepath.Dir(source)
	entries, err := os.ReadDir(dir)
	if err != nil {
		t.Fatalf("read %s: %v", dir, err)
	}
	for _, entry := range entries {
		name := entry.Name()
		if entry.IsDir() || !strings.HasSuffix(name, ".go") || strings.HasSuffix(name, "_test.go") || name == "config_features.go" {
			continue
		}
		raw, err := os.ReadFile(filepath.Join(dir, name))
		if err != nil {
			t.Fatalf("read %s: %v", name, err)
		}
		for _, forbidden := range []string{"WriteHiveConfig(", "writeHiveConfigLocked("} {
			if strings.Contains(string(raw), forbidden) {
				t.Errorf("%s calls %s; runtime writers must use MutateHiveConfig so unread installer keys survive", name, forbidden)
			}
		}
	}

	raw, err := os.ReadFile(filepath.Join(dir, "config_features.go"))
	if err != nil {
		t.Fatalf("read config_features.go: %v", err)
	}
	for _, want := range []string{
		"config := HiveConfig(home)",
		"return writeHiveConfigLocked(home, config)",
	} {
		if !strings.Contains(string(raw), want) {
			t.Errorf("config_features.go no longer contains %q; MutateHiveConfig must load and rewrite the same document", want)
		}
	}
}
