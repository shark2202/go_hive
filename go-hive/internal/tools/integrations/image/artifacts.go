package image

// Artifact-directory resolution for generated images, mirroring the Python
// order:
//
//	<HIVE_STORAGE_PATH>/data       per-agent session data dir
//	<HIVE_HOME>/tool-artifacts     shared install dir
//	~/.hive/tool-artifacts         OSS default
//
// HIVE_STORAGE_PATH is used verbatim: upstream's `_resolve_image_artifact_dir`
// takes the raw os.environ value, tests it for truthiness and joins "data",
// without trimming whitespace and without expanduser(). HIVE_HOME, by
// contrast, is upstream's expanduser() target and keeps the Go expansion.
//
// This file deliberately mirrors the root batch3_shared.go resolver that
// web_scrape still uses. The two converge when the resolver moves to
// integrationkit.

import (
	"os"
	"path/filepath"
	"strings"
)

// storageEnv carries the injectable filesystem environment of the artifact
// writer. The zero value reads the process environment.
type storageEnv struct {
	getenv      func(string) string
	userHomeDir func() (string, error)
}

func (env storageEnv) value(name string) string {
	if env.getenv == nil {
		return strings.TrimSpace(os.Getenv(name))
	}
	return strings.TrimSpace(env.getenv(name))
}

// raw reads a variable without trimming, mirroring os.environ.get. It is used
// for HIVE_STORAGE_PATH, whose Python readers preserve whitespace and "~".
func (env storageEnv) raw(name string) string {
	if env.getenv == nil {
		return os.Getenv(name)
	}
	return env.getenv(name)
}

func (env storageEnv) home() (string, error) {
	if env.userHomeDir != nil {
		return env.userHomeDir()
	}
	return os.UserHomeDir()
}

// artifactDir is the single artifact-directory resolver for the image tool.
func artifactDir(env storageEnv) (string, error) {
	if storage := env.raw("HIVE_STORAGE_PATH"); storage != "" {
		return filepath.Join(storage, "data"), nil
	}
	if home := env.value("HIVE_HOME"); home != "" {
		return filepath.Join(expandHome(home, env), "tool-artifacts"), nil
	}
	userHome, err := env.home()
	if err != nil {
		return "", err
	}
	return filepath.Join(userHome, ".hive", "tool-artifacts"), nil
}

// expandHome expands a leading "~" without touching any other path.
func expandHome(path string, env storageEnv) string {
	if path != "~" && !strings.HasPrefix(path, "~/") {
		return path
	}
	home, err := env.home()
	if err != nil {
		return path
	}
	if path == "~" {
		return home
	}
	return filepath.Join(home, path[2:])
}
