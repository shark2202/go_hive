package cli

// Model-visible tool-contract parity for the 47 same-name tools (42 core
// tools + 5 queen lifecycle tools).
//
// The Python reference (core/framework/tools/harness_tools.py groups plus the
// aden_tools registries) publishes full docstrings as descriptions and richer
// JSON schemas than the Go catalogs kept: Go dropped the Args paragraphs,
// merged newlines, lost the `required` list on single-action tools and
// flattened list item types. Tool-contract parity means the model sees the
// same description and the same input contract on both runtimes.
//
// The five queen lifecycle tools are dumped from the registered Python Tool
// objects (queen_lifecycle_tools.py + playbook_tools.py): the captured Tool
// Library renders those rows without an input schema, so the source definition
// is the model-visible contract there. Four are byte-aligned with the Go
// definitions; run_playbook is the one recorded partial (Go folds Python's
// standalone playbook-control tools onto run_playbook(action=...), so its
// schema carries action/run_id on top of the four Python parameters).
//
// The manifest (tool_contract_parity.json) is generated from the live Python
// registries by go_hive/scripts/gen_tool_contract_parity.py and frozen here:
// each aligned entry carries the exact upstream description and model-visible
// schema (context params and pydantic titles stripped). applyToolContractParity
// uses it to replace those two fields on the advertised definitions after the
// catalogue has assembled them. Execution is untouched — the registries,
// sandbox and executors keep their own schemas and per-action required lists;
// this layer only fixes what the model is shown.
//
// Terminal tools are owned by the terminal-schema-p0 lane and the Exa module is
// a 7-action aggregate whose flat equivalent would orphan actions; both stay
// out of the override table with their reason recorded (status field), so the
// gap is explicit instead of silently rewritten.

import (
	"bytes"
	_ "embed"
	"encoding/json"
	"fmt"
	"sync"

	"github.com/shark2202/go_hive/go-hive/internal/llm"
)

//go:embed tool_contract_parity.json
var toolContractParityJSON []byte

// toolContractParityEntry is one tool's frozen Python contract.
type toolContractParityEntry struct {
	Status           string         `json:"status"`
	Source           string         `json:"source"`
	Reason           string         `json:"reason"`
	ApplyDescription bool           `json:"apply_description"`
	ApplyParameters  bool           `json:"apply_parameters"`
	Description      string         `json:"description"`
	Parameters       map[string]any `json:"parameters"`
}

type toolContractParityManifest struct {
	Provenance map[string]any                     `json:"provenance"`
	Tools      map[string]toolContractParityEntry `json:"tools"`
}

var toolContractParityOnce = sync.OnceValues(func() (*toolContractParityManifest, error) {
	var manifest toolContractParityManifest
	decoder := json.NewDecoder(bytes.NewReader(toolContractParityJSON))
	// UseNumber keeps the manifest's number spelling: the Python contract has
	// `25.0` for attach_file/pdf_read's size cap, and decoding it into float64
	// would re-marshal as `25`. The recheck compares the serialized request, so
	// the literal has to survive the round trip.
	decoder.UseNumber()
	if err := decoder.Decode(&manifest); err != nil {
		return nil, fmt.Errorf("tool contract parity manifest: %w", err)
	}
	return &manifest, nil
})

// toolContractParityManifestData returns the embedded manifest. A malformed
// manifest is a check-in bug (the file is compiled in and covered by tests),
// so it fails loudly instead of silently advertising the old schema.
func toolContractParityManifestData() *toolContractParityManifest {
	manifest, err := toolContractParityOnce()
	if err != nil {
		panic(err)
	}
	return manifest
}

// applyToolContractParity rewrites the description and input schema of every
// definition whose manifest entry is marked for application. Definitions not
// in the manifest (and the terminal / exa entries) are returned unchanged.
func applyToolContractParity(defs []llm.ToolDef) []llm.ToolDef {
	manifest := toolContractParityManifestData()
	for index := range defs {
		entry, ok := manifest.Tools[defs[index].Name]
		if !ok {
			continue
		}
		if entry.ApplyDescription {
			defs[index].Description = entry.Description
		}
		if entry.ApplyParameters && entry.Parameters != nil {
			defs[index].Parameters = entry.Parameters
		}
	}
	return defs
}

// toolContractRawParameters returns one tool's frozen parameters decoded with
// json.Number values. The API contract distinguishes upstream JSON number
// literals (25.0 is a JSON float, 25 an int — see the contract's NV-02), and a
// plain map[string]any decode collapses both into float64, which then marshals
// back as an int literal. Number keeps the source spelling.
func toolContractRawParameters(name string) (map[string]any, bool) {
	manifest, ok := toolContractManifestEntry(name)
	if !ok || len(manifest.Parameters) == 0 {
		return nil, false
	}
	decoder := json.NewDecoder(bytes.NewReader(manifest.Parameters))
	decoder.UseNumber()
	var params map[string]any
	if err := decoder.Decode(&params); err != nil {
		return nil, false
	}
	return params, true
}

// toolContractRawDescription returns the manifest's Python description for a
// tool, the text the Tool Library must serve in place of the Go harness copy.
func toolContractRawDescription(name string) (string, bool) {
	manifest, ok := toolContractManifestEntry(name)
	if !ok || manifest.Description == "" {
		return "", false
	}
	return manifest.Description, true
}

type toolContractManifestTool struct {
	Description string          `json:"description"`
	Parameters  json.RawMessage `json:"parameters"`
}

func toolContractManifestEntry(name string) (toolContractManifestTool, bool) {
	var manifest struct {
		Tools map[string]toolContractManifestTool `json:"tools"`
	}
	if err := json.Unmarshal(toolContractParityJSON, &manifest); err != nil {
		return toolContractManifestTool{}, false
	}
	entry, ok := manifest.Tools[name]
	return entry, ok
}
