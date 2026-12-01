package routescoloniesimport

// Colony and archive-member name validation shared with the parent server
// package's lifecycle routes. The parent keeps thin aliases so both callers
// use this single implementation, and the security-sensitive path containment
// check has one definition.

import (
	"os"
	"path/filepath"
	"strings"
)

const colonyNamePattern = "colony name must match [a-z0-9_]+"

// ValidateColonyName mirrors upstream's colony-slug check: non-empty, at most
// 64 chars, [a-z0-9_]+. It returns the error message (empty when valid).
func ValidateColonyName(name string) string {
	if name == "" {
		return "colony name is required"
	}
	if len(name) > 64 {
		return "colony name too long (max 64 chars)"
	}
	if !ValidColonyNameSegment(name) {
		return colonyNamePattern
	}
	return ""
}

// ValidColonyNameSegment reports whether name is a non-empty [a-z0-9_]+ slug.
func ValidColonyNameSegment(name string) bool {
	if name == "" {
		return false
	}
	for _, ch := range name {
		if (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') || ch == '_' {
			continue
		}
		return false
	}
	return true
}

// validateColonySessionSegment mirrors the queen/session segment check the
// multi-root planner applies: non-empty, at most 128 chars, [a-z0-9_]+.
func validateColonySessionSegment(segment, label string) string {
	if segment == "" {
		return label + " is required"
	}
	if len(segment) > 128 {
		return label + " too long (max 128 chars)"
	}
	for _, ch := range segment {
		if (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') || ch == '_' {
			continue
		}
		return label + " must match [a-zA-Z0-9_-]+"
	}
	return ""
}

// PathWithin reports whether path is root or lies under it.
func PathWithin(path, root string) bool {
	if path == root {
		return true
	}
	relative, err := filepath.Rel(root, path)
	if err != nil {
		return false
	}
	return relative != ".." && !strings.HasPrefix(relative, ".."+string(os.PathSeparator))
}
