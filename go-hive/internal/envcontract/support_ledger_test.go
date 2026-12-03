package envcontract

import (
	"encoding/json"
	"os"
	"path/filepath"
	"regexp"
	"runtime"
	"strings"
	"testing"
)

// supportLedger is go_hive/contracts/config-support-ledger.json: the frozen
// answer to "is this key/variable wired, or is it explicitly not?".
type supportLedger struct {
	Keys []struct {
		Path    string `json:"path"`
		Status  string `json:"status"`
		SameAs  string `json:"same_as"`
		Reason  string `json:"reason"`
		Anchors []struct {
			File     string `json:"file"`
			Contains string `json:"contains"`
		} `json:"anchors"`
		Tests []string `json:"tests"`
	} `json:"keys"`
	EnvVars []struct {
		Names          []string `json:"names"`
		Status         string   `json:"status"`
		Reason         string   `json:"reason"`
		MatchesWildard bool     `json:"matches_wildcard"`
		Anchors        []struct {
			File     string `json:"file"`
			Contains string `json:"contains"`
		} `json:"anchors"`
		Tests []string `json:"tests"`
	} `json:"env_vars"`
}

func repoRoot(t *testing.T) string {
	t.Helper()
	_, src, _, ok := runtime.Caller(0)
	if !ok {
		t.Fatal("cannot locate the test source file")
	}
	// Walk up to the repository root. The monorepo has go_hive/go-hive;
	// the public mirror has go-hive and contracts/ at its root.
	dir := filepath.Dir(src)
	for {
		if _, err := os.Stat(filepath.Join(dir, "go_hive", "go-hive")); err == nil {
			return dir
		}
		if _, err := os.Stat(filepath.Join(dir, "go-hive")); err == nil {
			if _, err := os.Stat(filepath.Join(dir, "contracts", "skill-discovery.json")); err == nil {
				return dir
			}
		}
		parent := filepath.Dir(dir)
		if parent == dir {
			t.Fatalf("cannot locate repository root above %s", src)
		}
		dir = parent
	}
}

func contractsDir(root string) string {
	// Monorepo: <root>/go_hive/contracts. Public mirror: <root>/contracts.
	if _, err := os.Stat(filepath.Join(root, "go_hive", "contracts", "config-keys.json")); err == nil {
		return filepath.Join(root, "go_hive", "contracts")
	}
	return filepath.Join(root, "contracts")
}

func readLedger(t *testing.T) (supportLedger, string) {
	t.Helper()
	root := repoRoot(t)
	path := filepath.Join(contractsDir(root), "config-support-ledger.json")
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatalf("read %s: %v", path, err)
	}
	var ledger supportLedger
	if err := json.Unmarshal(raw, &ledger); err != nil {
		t.Fatalf("parse %s: %v", path, err)
	}
	return ledger, root
}

// ledgerStatuses are the statuses an entry may carry. "wired" claims the
// runtime reads the value and a test proves it; "platform_diff" claims the
// mechanism the name tunes does not exist in the Go port, so the entry owes a
// reason plus the anchor of the substitute mechanism; everything short of a Go
// reader must carry a reason, so an unimplemented item is never silent.
var ledgerStatuses = map[string]bool{
	"wired":         true,
	"partial":       true,
	"unsupported":   true,
	"platform_diff": true,
	"go_extension":  true,
	"unread":        true,
}

// requiresReason reports whether a status must explain itself. Everything that
// stops short of a proven Go reader does, a go_extension must justify why the
// key is a deliberate extension, and an unread key must say who writes it, so
// an unimplemented or unexplained item is never silent.
func requiresReason(status string) bool {
	switch status {
	case "partial", "unsupported", "platform_diff", "go_extension", "unread":
		return true
	}
	return false
}

// TestSupportLedgerCoversEveryGap is the anti-silence check: every key the
// frozen contract calls go_partial or python_only — the two buckets that mean
// "the Go side does not fully honour this" — must appear in the ledger, every
// go_only key must be registered as a go_extension, every unread key must be
// registered as unread, and every recommendation the env audit lists must be
// covered by name.
//
// Parity-exempt: this is a Go-side governance artifact over generated manifests
// plus a hand-maintained ledger; the Python reference has no equivalent test and
// nothing here exercises runtime behaviour.
func TestSupportLedgerCoversEveryGap(t *testing.T) {
	ledger, root := readLedger(t)
	entries := map[string]string{}
	for _, key := range ledger.Keys {
		entries[key.Path] = key.Status
		if key.Status == "" || !ledgerStatuses[key.Status] {
			t.Errorf("key %s has an unknown status %q", key.Path, key.Status)
		}
		if requiresReason(key.Status) && strings.TrimSpace(key.Reason) == "" {
			t.Errorf("key %s is %s without a reason", key.Path, key.Status)
		}
		if key.SameAs != "" && entries[key.SameAs] == "" {
			// same_as may point at an entry declared later in the file, so
			// this is re-checked after the first pass below.
			continue
		}
	}
	for _, key := range ledger.Keys {
		if key.SameAs != "" && entries[key.SameAs] == "" {
			t.Errorf("key %s points at unknown same_as %q", key.Path, key.SameAs)
		}
	}

	cfgRaw, err := os.ReadFile(filepath.Join(contractsDir(root), "config-keys.json"))
	if err != nil {
		t.Fatalf("read config-keys.json: %v", err)
	}
	var cfg configManifest
	if err := json.Unmarshal(cfgRaw, &cfg); err != nil {
		t.Fatalf("parse config-keys.json: %v", err)
	}
	contractPaths := map[string]bool{}
	for _, section := range cfg.Sections {
		for _, key := range section.Keys {
			contractPaths[key.Path] = true
		}
	}
	for _, key := range ledger.Keys {
		if !contractPaths[key.Path] {
			t.Errorf("ledger key %s is not in the frozen config contract; drop the stale entry or add the key", key.Path)
		}
	}
	gaps := 0
	for _, section := range cfg.Sections {
		for _, key := range section.Keys {
			switch key.Status {
			case "go_partial", "python_only":
				gaps++
				if _, ok := entries[key.Path]; !ok {
					t.Errorf("%s is %s but has no support-ledger entry", key.Path, key.Status)
				}
			case "go_only":
				status, ok := entries[key.Path]
				if !ok {
					t.Errorf("%s is go_only (a Go extension) but has no support-ledger entry", key.Path)
					continue
				}
				if status != "go_extension" {
					t.Errorf("%s is go_only in the config contract but %s in the ledger, want go_extension", key.Path, status)
				}
			case "unread":
				status, ok := entries[key.Path]
				if !ok {
					t.Errorf("%s is unread but has no support-ledger entry", key.Path)
					continue
				}
				if status != "unread" {
					t.Errorf("%s is unread in the config contract but %s in the ledger, want unread", key.Path, status)
				}
			}
		}
	}
	if gaps == 0 {
		t.Fatal("no go_partial/python_only keys found; the manifest no longer measures the gap")
	}

	envRaw, err := os.ReadFile(filepath.Join(contractsDir(root), "env-vars.json"))
	if err != nil {
		t.Fatalf("read env-vars.json: %v", err)
	}
	var envDoc struct {
		Recommendations []struct {
			Name string `json:"name"`
		} `json:"recommendations"`
	}
	if err := json.Unmarshal(envRaw, &envDoc); err != nil {
		t.Fatalf("parse env-vars.json: %v", err)
	}
	covered := map[string]bool{}
	for _, entry := range ledger.EnvVars {
		if entry.Status == "" || !ledgerStatuses[entry.Status] {
			t.Errorf("env entry %v has an unknown status %q", entry.Names, entry.Status)
		}
		if requiresReason(entry.Status) && strings.TrimSpace(entry.Reason) == "" {
			t.Errorf("env entry %v is %s without a reason", entry.Names, entry.Status)
		}
		for _, name := range entry.Names {
			covered[name] = true
		}
	}
	for _, rec := range envDoc.Recommendations {
		if !covered[rec.Name] {
			t.Errorf("env recommendation %s has no support-ledger entry", rec.Name)
		}
	}
}

// TestSupportLedgerWiredEntriesResolve checks the evidence claims: every
// "wired" entry must resolve its anchors and name an existing Go test; a
// contract key registered as go_extension must do the same and include at
// least one Go reader anchor; an unread contract key must point at why the key
// exists and how writes preserve it. An entry that claims consumption must
// point at the code that does the consuming.
//
// Parity-exempt: Go-side governance artifact; see TestSupportLedgerCoversEveryGap.
func TestSupportLedgerWiredEntriesResolve(t *testing.T) {
	ledger, root := readLedger(t)
	contractsRoot := filepath.Join(root, "go_hive", "contracts")
	moduleRoot := filepath.Join(root, "go_hive", "go-hive")
	mirrorLayout := false
	if _, err := os.Stat(filepath.Join(root, "go-hive")); err == nil {
		// Public mirror: go-hive/ and contracts/ are repository-root siblings.
		contractsRoot = filepath.Join(root, "contracts")
		moduleRoot = filepath.Join(root, "go-hive")
		mirrorLayout = true
	}
	tests := collectTestFuncs(t, moduleRoot)

	contractStatus := map[string]string{}
	cfgRaw, err := os.ReadFile(filepath.Join(contractsRoot, "config-keys.json"))
	if err != nil {
		t.Fatalf("read config-keys.json: %v", err)
	}
	var cfg configManifest
	if err := json.Unmarshal(cfgRaw, &cfg); err != nil {
		t.Fatalf("parse config-keys.json: %v", err)
	}
	for _, section := range cfg.Sections {
		for _, key := range section.Keys {
			contractStatus[key.Path] = key.Status
		}
	}

	type anchorSet = []struct {
		File     string `json:"file"`
		Contains string `json:"contains"`
	}
	// same_as aliases inherit the target's anchors and tests: the value is
	// consumed by the same reader, so repeating them per key would drift.
	byPath := map[string]int{}
	for i, key := range ledger.Keys {
		byPath[key.Path] = i
	}
	resolve := func(keyIndex int, anchors anchorSet, names []string) (anchorSet, []string) {
		seen := map[int]bool{}
		for {
			key := ledger.Keys[keyIndex]
			if len(anchors) == 0 {
				anchors = key.Anchors
			}
			if len(names) == 0 {
				names = key.Tests
			}
			target, ok := byPath[key.SameAs]
			if !ok || key.SameAs == "" || seen[target] {
				return anchors, names
			}
			seen[target] = true
			keyIndex = target
		}
	}

	check := func(label string, status, reason string, anchors anchorSet, names []string, inContract bool) {
		t.Helper()
		requireEvidence := status == "wired" || (inContract && (status == "go_extension" || status == "unread"))
		if requireEvidence {
			if len(anchors) == 0 {
				t.Errorf("%s is %s without anchors", label, status)
			}
			if len(names) == 0 {
				t.Errorf("%s is %s without a proving test", label, status)
			}
		}
		if requiresReason(status) && strings.TrimSpace(reason) == "" {
			t.Errorf("%s is %s without a reason", label, status)
		}
		if status == "platform_diff" && len(anchors) == 0 {
			// A platform difference is not a gap left open by accident: it
			// must point at the mechanism that replaces the missing one.
			t.Errorf("%s is platform_diff without a substitute anchor", label)
		}
		if inContract && status == "go_extension" {
			goAnchor := false
			for _, anchor := range anchors {
				if strings.HasPrefix(anchor.File, "go_hive/go-hive/") {
					goAnchor = true
					break
				}
			}
			if !goAnchor {
				t.Errorf("%s is go_extension without a Go reader anchor", label)
			}
		}
		for _, anchor := range anchors {
			path := filepath.Join(root, filepath.FromSlash(anchor.File))
			raw, err := os.ReadFile(path)
			if err != nil {
				if mirrorLayout {
					// The public mirror intentionally ships only the Go port and
					// root contracts; Python reference anchors are not present.
					t.Logf("mirror layout: cannot resolve reference anchor %s", anchor.File)
					continue
				}
				t.Errorf("%s anchor %s: %v", label, anchor.File, err)
				continue
			}
			if !strings.Contains(string(raw), anchor.Contains) {
				t.Errorf("%s anchor %s no longer contains %q", label, anchor.File, anchor.Contains)
			}
		}
		for _, name := range names {
			if !tests[name] {
				t.Errorf("%s names test %s, which does not exist", label, name)
			}
		}
	}

	for i, key := range ledger.Keys {
		anchors, names := resolve(i, key.Anchors, key.Tests)
		_, inContract := contractStatus[key.Path]
		check("key "+key.Path, key.Status, key.Reason, anchors, names, inContract)
	}
	for _, entry := range ledger.EnvVars {
		check("env "+strings.Join(entry.Names, ", "), entry.Status, entry.Reason, entry.Anchors, entry.Tests, false)
	}
}

var testFuncRe = regexp.MustCompile(`(?m)^func (Test[A-Za-z0-9_]+)\(`)

func collectTestFuncs(t *testing.T, moduleRoot string) map[string]bool {
	t.Helper()
	found := map[string]bool{}
	err := filepath.Walk(moduleRoot, func(path string, info os.FileInfo, err error) error {
		if err != nil {
			return err
		}
		if info.IsDir() || !strings.HasSuffix(path, "_test.go") {
			return nil
		}
		raw, readErr := os.ReadFile(path)
		if readErr != nil {
			return readErr
		}
		for _, match := range testFuncRe.FindAllStringSubmatch(string(raw), -1) {
			found[match[1]] = true
		}
		return nil
	})
	if err != nil {
		t.Fatalf("walk %s: %v", moduleRoot, err)
	}
	if len(found) == 0 {
		t.Fatal("no Go test functions found")
	}
	return found
}
