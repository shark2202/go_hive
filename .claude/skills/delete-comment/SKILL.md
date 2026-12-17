---
name: delete-comment
description: Audit and shrink the comment volume of the go_hive Go tree. Use when asked to "clean up comments", "delete stale comments", "reduce comment noise", "run the comment ratchet", or when the comment ratchet gate (internal/quality/comment_ratchet_test.go) fails and you need to bring counts back down. Classifies every comment as redundant / excuse / stale / decision-record, deletes the safe ones, migrates decisions to docs/adr/, and lowers the ratchet baseline.
---

# /delete-comment

Reduce comment volume in `go-hive/` without breaking the build gates.

## Non-negotiable: three protected classes

Deleting these breaks the build or CI. **Never** remove them:

| Class | Count | Enforced by |
| --- | ---: | --- |
| `//go:build`, `//go:embed`, `//nolint`, `//line`, `//export` | 84 lines | compiler / linters |
| `// Parity: …` and `// Parity-exempt: …` | 12,028 lines | `scripts/check_parity.sh` (in `make ci`) |
| `// Package <name> …` | 1,619 lines | `internal/quality/package_doc_test.go` (may not shrink) |

Also exempt: any `*_gen.go` carrying `// Code generated … DO NOT EDIT.`

If a request says "delete all comments", report this table first and get an explicit decision on
whether those three classes are in scope. They should not be.

## Workflow

### 1. Measure

```bash
cd go-hive/tools && go build -o /tmp/commentaudit ./cmd/commentaudit
/tmp/commentaudit -root ../.. -json /tmp/cr.json -md /tmp/cr.md
```

Prints totals plus a per-category breakdown. Baseline for comparison: ~57k comment lines across
~2,220 files (9.3% of lines).

### 2. Triage only the deletable buckets

Read `/tmp/cr.json` and look at `category` in `redundant`, `excuse`, `stale`. **Do not** bulk-delete
on the tool's verdict — it is a heuristic and this repo produces many false positives.

Known false positives (verify each hit, almost all are benign):

| Marker | Why it is not an excuse/stale comment |
| --- | --- |
| `naive` | *naive datetime* — a Python term for an offset-less timestamp |
| `stub` | test stubs, or a deliberately defensive stub executor |
| `placeholder` | SQL placeholders, or a placeholder block inserted into a conversation |
| `deferred` | a domain concept: the deferred (searchable) tool tier, or argparse's deferred error |
| `P0` / `P1` | lane/contract identifiers (`P0-14` colony contract), not "P0 incomplete" |
| `deprecated` | a deliberately retained compatibility alias — that is a decision record |
| `shortcut` | `rg` filetype shortcuts, or an API shortcut |
| `Page.goBack`, `*_gen.go` | CDP method names and glob patterns, not missing files |

A reference to a sibling file is only stale if the path (containing `/`) does not resolve under
either the repo root or `go-hive/`.

### 3. Delete high-confidence redundancy only

Redundant = the doc comment restates the signature with no added information, e.g.

```go
// WSAddr returns the bound WebSocket address.
func (b *Bridge) WSAddr() string

// Close releases the current log file.
func (l *Logger) Close() error
```

Safe filter: single-line doc comment, `decl == first word`, shape `X <verb> the <…>.`, length
≤ 52, and **no** qualifier (`if`, `any`, `may`, `call`, `upstream`, `only`, `each`, `when`,
`after`, `before`, `unless`, `bound`, `pending`, `tracked`, …). Exclude `hive/` (public SDK),
`internal/quality/`, and `e2e/`.

Verify the target line still matches the expected text before deleting (line numbers drift).

### 4. Migrate decisions to ADR

When a comment explains **why** (a trade-off, an upstream divergence, an invariant), do not delete
it — capture it in `docs/adr/NNNN-<slug>.md` (see `docs/adr/README.md` for the template and index),
then reduce the inline comment to a pointer or remove it.

### 5. Lower the baseline

```bash
cd go-hive && make comment-baseline   # regenerates; refuses to record any increase
make comment-ratchet                  # must pass
```

### 6. Verify

```bash
cd go-hive
gofmt -l ./internal ./cmd        # must be empty
CGO_ENABLED=0 go build ./...
CGO_ENABLED=0 go vet ./...
CGO_ENABLED=0 go test ./internal/quality ./internal/<touched>/
```

Then re-run the audit and report the delta.

## Rules

- The ratchet is a **budget, not permission**: `make comment-ratchet` failing means you added
  comments, not that you should raise the baseline.
- A new file gets a zero comment budget. If it needs explanation, that explanation goes to an ADR.
- Never weaken a gate to make a deletion pass (do not edit `check_parity.sh` or
  `package_doc_test.go`).
- Report honestly: after the 2026-12-18 audit, true redundant comments were ~900 candidates;
  true stale and true excuse comments were effectively **zero**. Most volume is load-bearing.
