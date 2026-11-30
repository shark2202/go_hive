package search

// Catalog digest: this family moved out of internal/tools/integrations/
// (lane/integrations-p3-close, base 38d6e791a). The published surface (tool
// names, action names, name/description/JSON schema) must be byte-identical to
// the pre-move catalog; the digest below was computed from the former
// in-package registry (newBatch3MediaRegistry → web_search) before the move and
// hashes the same {names, actions, entries} JSON probe used for the before/
// after diff.

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"reflect"
	"testing"
)

// catalogDigestBaseline is the sha256 of the JSON probe
// {names, actions, entries} for web_search at 38d6e791a (531 bytes,
// 00493540eb20fa49f3b878d111b0800f60146088fee0716f3b47a33a988f6fa5).
const catalogDigestBaseline = "00493540eb20fa49f3b878d111b0800f60146088fee0716f3b47a33a988f6fa5"

// probeActions is one tool's ordered action names in the probe payload.
type probeActions struct {
	Tool    string   `json:"tool"`
	Actions []string `json:"actions"`
}

// Parity-exempt: structural-move guard; upstream has no equivalent hash, the
// Python tool surface is covered by the tool contract freeze.
func TestCatalogDigest(t *testing.T) {
	registry := NewRegistry()
	if got := registry.Names(); !reflect.DeepEqual(got, []string{"web_search"}) {
		t.Fatalf("search registry tools = %v, want web_search", got)
	}
	if got := registry.ActionCount(); got != 1 {
		t.Fatalf("search action count = %d, want 1", got)
	}

	names := registry.Names()
	actions := make([]probeActions, 0, len(names))
	entries := make([]any, 0, len(names))
	for _, name := range names {
		tool, ok := registry.Lookup(name)
		if !ok {
			t.Fatalf("tool %q missing from registry", name)
		}
		actions = append(actions, probeActions{Tool: name, Actions: tool.ActionNames()})
		entries = append(entries, map[string]any{
			"name":        tool.Name,
			"description": tool.Description(),
			"schema":      tool.Schema(),
		})
	}
	raw, err := json.Marshal(map[string]any{
		"names":   names,
		"actions": actions,
		"entries": entries,
	})
	if err != nil {
		t.Fatalf("marshal probe: %v", err)
	}
	if got := len(raw); got != 531 {
		t.Fatalf("probe size = %d bytes, want 531 (the pre-move probe size)", got)
	}
	sum := sha256.Sum256(raw)
	if got := hex.EncodeToString(sum[:]); got != catalogDigestBaseline {
		t.Fatalf("search catalog digest drifted:\n  got  %s\n  want %s\n"+
			"The model-facing surface (names/actions/entries) must not change in a structural refactor.",
			got, catalogDigestBaseline)
	}
}
