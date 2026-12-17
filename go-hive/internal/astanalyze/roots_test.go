package astanalyze

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

// goProject lays out a minimal Go module under dir so the analyzer has
// something to report.
func goProject(t *testing.T, dir string) {
	t.Helper()
	write(t, dir, "go.mod", "module example.com/proj\n\ngo 1.26\n")
	write(t, dir, "main.go", "package main\n\nfunc main() {}\n")
}

// Parity-exempt: the roots allowlist is a Go-side path-safety gate; upstream ast_analyze has no equivalent root confinement.
func TestAnalyzeRootsAllowsExternalPath(t *testing.T) {
	session := t.TempDir()
	project := t.TempDir()
	goProject(t, project)

	cfg := DefaultConfig()
	cfg.Roots = []string{project}

	report, err := Analyze(context.Background(), cfg, session, Request{Path: project})
	if err != nil {
		t.Fatalf("analyze with configured roots: %v", err)
	}
	if len(report.Units) == 0 {
		t.Fatalf("expected units for %s, got none", project)
	}
	for _, unit := range report.Units {
		if filepath.IsAbs(unit.ID) {
			t.Fatalf("unit id must be relative to the configured root, got %q", unit.ID)
		}
	}
}

// Parity-exempt: the roots allowlist is a Go-side path-safety gate; upstream ast_analyze has no equivalent root confinement.
func TestAnalyzeWithoutRootsRejectsExternalPath(t *testing.T) {
	session := t.TempDir()
	project := t.TempDir()
	goProject(t, project)

	cfg := DefaultConfig()

	_, err := Analyze(context.Background(), cfg, session, Request{Path: project})
	if err == nil {
		t.Fatal("expected an error for a path outside the session root")
	}
	var analyzed *Error
	if !errors.As(err, &analyzed) || analyzed.Kind != ErrPathEscape {
		t.Fatalf("expected ErrPathEscape, got %v", err)
	}
}

// Parity-exempt: the roots allowlist is a Go-side path-safety gate; upstream ast_analyze has no equivalent root confinement.
func TestAnalyzeRootsRejectsNestedPathOutsideConfiguredRoot(t *testing.T) {
	session := t.TempDir()
	project := t.TempDir()
	goProject(t, project)

	cfg := DefaultConfig()
	cfg.Roots = []string{project}

	// A sibling of the configured root must still be rejected.
	sibling := t.TempDir()
	goProject(t, sibling)

	_, err := Analyze(context.Background(), cfg, session, Request{Path: sibling})
	if err == nil {
		t.Fatal("sibling of a configured root must not be analyzable")
	}
	var analyzed *Error
	if !errors.As(err, &analyzed) || analyzed.Kind != ErrPathEscape {
		t.Fatalf("expected ErrPathEscape, got %v", err)
	}
}

// Parity-exempt: the roots allowlist is a Go-side path-safety gate; upstream ast_analyze has no equivalent root confinement.
func TestAnalyzeRootsStillRejectsSymlinkEscape(t *testing.T) {
	session := t.TempDir()
	project := t.TempDir()
	goProject(t, project)
	outside := t.TempDir()
	goProject(t, outside)

	if err := os.Symlink(outside, filepath.Join(project, "escape")); err != nil {
		t.Skipf("symlinks unavailable: %v", err)
	}

	cfg := DefaultConfig()
	cfg.Roots = []string{project}

	_, err := Analyze(context.Background(), cfg, session, Request{Path: filepath.Join(project, "escape")})
	if err == nil {
		t.Fatal("symlink escape out of a configured root must be rejected")
	}
	var analyzed *Error
	if !errors.As(err, &analyzed) || analyzed.Kind != ErrPathEscape {
		t.Fatalf("expected ErrPathEscape, got %v", err)
	}
}

// Parity-exempt: the roots allowlist is a Go-side path-safety gate; upstream ast_analyze has no equivalent root confinement.
func TestSelectRootPrefersDeepestConfiguredRoot(t *testing.T) {
	outer := t.TempDir()
	inner := filepath.Join(outer, "inner")
	if err := os.MkdirAll(inner, 0o755); err != nil {
		t.Fatal(err)
	}
	session := t.TempDir()

	got, err := selectRoot(session, []string{outer, inner}, inner)
	if err != nil {
		t.Fatalf("selectRoot: %v", err)
	}
	wantReal, err := filepath.EvalSymlinks(inner)
	if err != nil {
		t.Fatal(err)
	}
	if got != wantReal {
		t.Fatalf("expected the deepest root %q, got %q", wantReal, got)
	}
}

// Parity-exempt: the roots allowlist is a Go-side path-safety gate; upstream ast_analyze has no equivalent root confinement.
func TestSelectRootFallsBackToSessionRoot(t *testing.T) {
	session := t.TempDir()
	other := t.TempDir()

	got, err := selectRoot(session, []string{other}, session)
	if err != nil {
		t.Fatalf("selectRoot: %v", err)
	}
	if got != session {
		t.Fatalf("expected session root %q, got %q", session, got)
	}

	// A relative path keeps the session root as well; containment then rejects
	// it with the usual error rather than silently resolving against a cwd.
	got, err = selectRoot(session, []string{other}, "relative/dir")
	if err != nil {
		t.Fatalf("selectRoot: %v", err)
	}
	if got != session {
		t.Fatalf("relative path must not switch roots, got %q", got)
	}
}

// Parity-exempt: the roots allowlist is a Go-side path-safety gate; upstream ast_analyze has no equivalent root confinement.
func TestNormalizeRootsDropsRelativeAndDuplicates(t *testing.T) {
	root := t.TempDir()
	got := normalizeRoots([]string{" ", "relative/dir", root, root + "/.", root + "/"})
	// normalizeRoots only cleans; symlink resolution belongs to selectRoot.
	want := filepath.Clean(root)
	if len(got) != 1 || got[0] != want {
		t.Fatalf("expected exactly [%q], got %#v", want, got)
	}
	if normalizeRoots(nil) != nil {
		t.Fatal("nil roots must stay nil")
	}
}
