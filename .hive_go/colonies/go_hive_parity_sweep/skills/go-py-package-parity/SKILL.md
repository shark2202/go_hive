---
name: go-py-package-parity
description: Read-only audit of one Hive package against its Python original, using a pre-built evidence bundle; produces a five-tier verdict with verified file:line evidence on both sides.
---

# go-py-package-parity

One unit = one package. You are auditing **/Users/mac/hive** (Python "hive", package root `core/framework/`) against **/Users/mac/hive/go_hive/go-hive** (Go port, module `github.com/shark2202/go_hive/go-hive`, packages under `internal/`).

**Read-only. Never edit, create, or delete anything inside either repo.** Scratch files go in `/Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/sweep/` only.

## Step 0 — do NOT re-scan the tree

The queen already built a structured evidence bundle for your unit:

```
cat /Users/mac/hive/go_hive/.hive_go/colonies/go_hive_parity_sweep/sweep/bundles/<unit_id with : replaced by __>.json
```

Read it exactly once. It contains:

| key | meaning |
|---|---|
| `py_files[]` / `go_files[]` | file list with LOC and every symbol + line number (AST for Python, declaration regex for Go) |
| `parity_links[]` | every `// Parity: <py path>::<symbol>` annotation pointing at this unit's Python files, with the Go file:line that carries it |
| `importers[]` / `importer_count` | Go production (non-`_test.go`) files that import this package. **`importer_count` is capped at 80** — if it reads 80 the true number is "80 or more". |
| `py_refs_seen_here` | distinct Python packages referenced by `// Parity:` annotations inside this Go package |

## Step 1 — decide which verdict scale applies

This is the step that goes wrong most often. **Not every Go package is "Go-only".**

- If `py_refs_seen_here` is non-empty, **or** a Python package of the same subject exists under `core/framework/`, this unit has a counterpart → use the **five-tier** scale.
- Otherwise it is genuinely Go-only → use the **Go-only** scale.

```bash
ls /Users/mac/hive/core/framework/<pkg> 2>/dev/null
```

Five-tier: `功能一致` / `部分一致` / `可接受差异` / `可疑` / `应删`
Go-only: `合理新增` / `可疑` / `应删`

## Step 2 — five anti-false-positive checks (mandatory before 可疑 / 应删 / 部分一致)

Every one of these has produced a wrong verdict in this repo before. Run all five:

1. **Renamed** — the concept exists under a different name. Search by shape, not name.
   ```bash
   rg -n "TraceContext|RecentLogs|RuntimeLog" --glob '*.go' -g '!*_test.go' internal/
   ```
2. **Re-homed** — the responsibility moved to a different package. `RecentLogs` lives in `internal/server`, not `internal/orchestrator`. Use `parity_links[]` — it is the authoritative symbol map.
3. **Collapsed hierarchy** — Python exception classes normally become Go `Code*` string constants plus one `Error{What,Why,Fix}` struct. See `internal/mcpregistry/errors.go`.
4. **Comment-only** — the symbol name appears in a doc comment, not in a declaration. Always confirm with `rg -n "^(func|type|var|const) "`.
5. **Test-gate package** — `internal/quality`, `internal/envcontract`, `internal/toolgolden` have zero production importers **by design**. That is not dead code.

## Step 3 — verify, don't infer

Pick the **3 to 5 most consequential claims** for the unit and prove each with a real `rg -n` line number. Never estimate a line number. Never conclude "missing" from a name mismatch alone.

For Go units, if `importer_count` is 0, confirm with the compiler before calling anything dead:

```bash
cd /Users/mac/hive/go_hive/go-hive
go list -f '{{.ImportPath}} {{join .Imports " "}}' ./... | grep -c 'internal/<pkg> '
```

## Step 4 — write the row

`tracker_upsert`, table `analysis_units`. Only these columns are writable (structural columns are queen-owned and will be rejected):

```
status, verdict, confidence, evidence_strength, counterpart,
functional, semantic, evidence, notes, updated_at
```

- `status` — **always the literal string `done`** when you finish. Never write `partial`, `blocked`, or `unverified`: anything other than `done` silently drops the row out of the sweep queue. If you genuinely cannot finish, write nothing and say so in your report.
- `confidence` — `high` / `medium` / `low`
- `evidence_strength` — `A` = end-to-end verified with command output, `B` = read both implementations, `C` = bundle metadata only
- `functional` / `semantic` — one clause per finding, `;`-separated, **every clause carries `file:line`**
- `evidence` — two-part: `py: <paths:lines> | go: <paths:lines>`
- `notes` — the anti-false-positive checks you ran, plus an explicit `未复核:` list. A verdict with no stated unverified items is a red flag.

Then call `report_to_parent` with `{unit_id, verdict, confidence, top_gap}`.

## Done means

A row with `status='done'`, a verdict from the correct scale, and every claim traceable to a `file:line` you actually printed. A low-confidence honest row beats a confident guess.
