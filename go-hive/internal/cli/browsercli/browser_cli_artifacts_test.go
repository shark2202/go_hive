package browsercli

import (
	"path/filepath"
	"testing"
)

// TestBrowserCLIArtifactDirTrimsStoragePath pins the CLI-side resolver: it
// trims surrounding whitespace but deliberately does not expand a leading "~"
// (the image/web_scrape resolvers do). Python's browser inspection tool takes
// the raw HIVE_STORAGE_PATH and expands only HIVE_HOME; the registered
// path-resolution residual records this variant in contracts/env-vars.json.
//
// Parity: tools/src/gcu/browser/tools/inspection.py::_resolve_browser_artifact_dir
func TestBrowserCLIArtifactDirTrimsStoragePath(t *testing.T) {
	env := func(name string) string {
		switch name {
		case "HIVE_STORAGE_PATH":
			return "  /tmp/hive-store  "
		case "HIVE_HOME":
			return "/tmp/hive-home"
		}
		return ""
	}
	if got, want := browserCLIArtifactDir(env), filepath.Join("/tmp/hive-store", "data"); got != want {
		t.Fatalf("browserCLIArtifactDir = %q, want %q", got, want)
	}

	tilde := func(name string) string {
		if name == "HIVE_STORAGE_PATH" {
			return "~/sessions"
		}
		return ""
	}
	if got, want := browserCLIArtifactDir(tilde), filepath.Join("~/sessions", "data"); got != want {
		t.Fatalf("browserCLIArtifactDir tilde = %q, want %q (no expansion at this site)", got, want)
	}
}
