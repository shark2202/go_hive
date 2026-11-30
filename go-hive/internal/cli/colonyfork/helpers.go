package colonyfork

// Small file helpers the fork paths share. They mirror the internal/cli
// helpers of the same behaviour (isSessionDir, pythonISOFormat,
// truncateRunes); keeping leaf copies here lets the subpackage stay free of an
// internal/cli import. meta.json decoding arrives through Deps.ReadJSONObject,
// so the two packages share one decoder contract.

import (
	"fmt"
	"os"
	"time"
)

// isSessionDir reports whether path names an existing directory.
func isSessionDir(path string) bool {
	info, err := os.Stat(path)
	return err == nil && info.IsDir()
}

// pythonISOFormat renders Python's datetime.isoformat(): a UTC stamp with
// microseconds only when non-zero, always +00:00.
func pythonISOFormat(value time.Time) string {
	value = value.UTC()
	out := value.Format("2006-01-02T15:04:05")
	if micro := value.Nanosecond() / 1000; micro != 0 {
		out += fmt.Sprintf(".%06d", micro)
	}
	return out + "+00:00"
}

// truncateRunes cuts text to limit runes, returning it unchanged when shorter.
func truncateRunes(text string, limit int) string {
	runes := []rune(text)
	if len(runes) <= limit {
		return text
	}
	return string(runes[:limit])
}

// stringPtrIfNotEmpty is the create-params pointer helper: an empty name is an
// absent override.
func stringPtrIfNotEmpty(value string) *string {
	if value == "" {
		return nil
	}
	return &value
}
