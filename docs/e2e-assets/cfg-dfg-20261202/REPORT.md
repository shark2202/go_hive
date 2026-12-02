# CFG/DFG differential — P3-CFG scoped pair

- Scope: `P3-CFG/session-detail-live` — `GET /api/sessions/{session_id}`
- Baseline: `ec2a78111` (lane/cfg-dfg)
- Python: `core/framework/server/routes_sessions.py` :: `handle_get_live_session`
- Go: `go_hive/go-hive/internal/server/routes_session_detail.go` :: `handleGetLiveSession, buildEntryPoints`
- Artifact: `go_hive/docs/e2e-assets/cfg-dfg-20261202/cfg-dfg.json`
- This report is generated from the artifact; it is not a behavioural equivalence claim.

## Extraction criteria

- Nodes: One CFG node per executable statement. if/for/while/switch tests get explicit condition nodes, compound statements get explicit join nodes, and each function gets entry/exit nodes. Python bare-string docstring expressions are omitted as no-ops.
- Edges: Control flow inside the listed functions only: seq/true/false/loop/loop-back/loop-exit/break/continue/return/raise/except/case/default. Calls are opaque.
- DFG: Statement-level reaching definitions over the extracted CFG for parameters and local variables only. obj.attr and obj[key] are uses of obj; attributes/keys/selectors are not separate variables. Function/module/builtin names are not data-flow variables.
- Order: Order diff is an LCS over normalized node signatures (kind:first-op) in source order, excluding entry/exit/join nodes. It reports structural order, not semantic equivalence.
- Scope: Only the listed function bodies. No interprocedural expansion; framework calls and method dispatch remain unresolved call sites.

## Reproduction

```bash
uv run --no-project python3 go_hive/scripts/cfg_dfg_evidence.py
uv run --no-project python3 go_hive/scripts/cfg_dfg_evidence.py --check
```

## Function summary

| Side | Function | Line | Nodes | Edges | DFG facts | Calls | Dynamic calls |
|---|---|---:|---:|---:|---:|---:|---:|
| Python | `handle_get_live_session` | 1062 | 35 | 41 | 40 | 22 | 8 |
| Go | `buildEntryPoints` | 141 | 37 | 43 | 45 | 9 | 5 |
| Go | `handleGetLiveSession` | 117 | 20 | 22 | 21 | 10 | 2 |

Totals: Python 35 nodes / 41 edges / 40 facts / 22 calls; Go 57 nodes / 65 edges / 66 facts / 19 calls.

Graph validation: **pass** (5 checks: edge endpoints exist in the function node set; exactly one entry and one exit node per function; reachable non-terminal nodes have an outgoing edge; condition nodes have at least one branch/loop edge; def-use fact nodes exist).

## Node-kind diff

| Kind | Python | Go | Delta |
|---|---:|---:|---:|
| `basic` | 15 | 29 | +14 |
| `condition` | 7 | 10 | +3 |
| `entry` | 1 | 2 | +1 |
| `exit` | 1 | 2 | +1 |
| `join` | 7 | 10 | +3 |
| `return` | 4 | 4 | +0 |

## Edge-kind diff

| Kind | Python | Go | Delta |
|---|---:|---:|---:|
| `false` | 6 | 9 | +3 |
| `loop` | 1 | 1 | +0 |
| `loop-back` | 1 | 1 | +0 |
| `loop-exit` | 1 | 1 | +0 |
| `return` | 4 | 4 | +0 |
| `seq` | 22 | 40 | +18 |
| `true` | 6 | 9 | +3 |

## Order diff — handler entry

LCS 12 of max(26, 15); ratio 0.4615. Signatures are `node-kind:first-op`.

| Opcode | Python | Go |
|---|---|---|
| delete | basic:assign | — |
| equal | basic:assign, basic:assign, condition:cond, condition:cond | basic:assign, basic:assign, condition:cond, condition:cond |
| insert | — | basic:call |
| equal | return:return, basic:assign, condition:cond | return:return, basic:assign, condition:cond |
| insert | — | basic:call |
| equal | return:return | return:return |
| insert | — | basic:call |
| equal | return:return, basic:assign, basic:assign | return:return, basic:assign, basic:assign |
| … | 3 more opcode blocks | |

## Order diff — entry-point projection

Python inline `for` region vs Go `buildEntryPoints`. The region starts at the loop condition node; Go helper entry/exit/join nodes are excluded by the same rule.

LCS 12 of max(13, 28); ratio 0.4286.

Go hoists five session getters (`AvailableTriggers`, `TriggerNextFire`, `TriggerFireStats`, `NowMonotonic`, `NowWall`) plus the output-slice allocation before its range loop; Python evaluates the getters inside the loop. The leading inserted Go assignments in the opcode table are that hoist, not missing Python statements.

| Opcode | Python | Go |
|---|---|---|
| insert | — | basic:assign, basic:assign, basic:assign, basic:assign, basic:assign, basic:assign |
| equal | condition:loop, basic:assign | condition:loop, basic:assign |
| insert | — | condition:cond, basic:assign, basic:assign, condition:cond, basic:assign, basic:assign, basic:assign, condition:cond |
| equal | basic:assign, condition:cond, basic:assign, basic:assign, basic:assign, basic:assign, condition:cond, basic:assign, condition:cond, basic:assign | basic:assign, condition:cond, basic:assign, basic:assign, basic:assign, basic:assign, condition:cond, basic:assign, condition:cond, basic:assign |
| replace | basic:call | basic:assign, return:return |

## DFG mapped variables

Only the curated variable map is compared. Counts are definition occurrences, use occurrences, and emitted reaching-definition facts, not SSA equivalence.

| Python | Go | Py defs/uses/facts | Go defs/uses/facts | Counts equal |
|---|---|---:|---:|---|
| `cold_info` | `cold` | 1/2/2 | 1/2/2 | yes |
| `data` | `data` | 1/3/3 | 1/2/2 | no |
| `entry` | `entry` | 1/5/5 | 1/5/5 | yes |
| `mono` | `mono` | 1/2/2 | 1/1/1 | no |
| `remaining` | `remaining` | 1/2/2 | 2/3/5 | no |
| `request` | `r` | 1/2/2 | 1/1/1 | no |
| `session` | `session` | 1/5/5 | 2/8/8 | no |
| `session_id` | `sessionID` | 1/5/5 | 1/5/5 | yes |
| `stats` | `stat` | 1/4/4 | 1/3/3 | no |
| `t` | `def` | 1/8/8 | 1/8/8 | yes |

Mapped variables with equal counts: 4/10. Unmapped Python names: 1; unmapped Go names: 11.

Visible count differences are structural: Go defines `remaining` twice (initial value plus the `remaining < 0` clamp) where Python defines it once; Go has a second `session` definition because the helper takes it as a parameter; Go uses `data` one fewer time because it passes the map to `writeJSON` while Python returns it. These are recorded, not judged as defects.

## Proven / not proven

**Proven for this scoped pair**

- Both listed function bodies parse and produce CFG nodes/edges with source line anchors.
- Every conditional and loop in the listed functions is represented by explicit condition nodes and branch/loop edges within the extracted functions.
- Local-variable def-use facts are emitted for both sides with statement-level reaching definitions.
- The scoped pair is structurally non-identical under the stated criteria; observed differences include Go's separate buildEntryPoints helper (hoisted getters and helper entry/exit) and a defensive remaining<0 clamp absent from Python.

**Not proven**

- No behavioural or semantic equivalence is claimed for the handler pair.
- No interprocedural CFG/DFG: calls (writeJSON, web.json_response, lookupSession, session methods) are opaque.
- Dynamic dispatch, framework routing, JSON serialization, and error text are outside the extraction.
- Only one handler pair is covered; no whole-codebase or cross-module CFG/DFG claim.
- Python and Go are compared at statement level, not SSA or machine-level data flow.

## Limitations

- Extraction is AST/statement level; it does not model exceptions, goroutine/asyncio scheduling, or JSON serialization behaviour.
- Function calls are opaque. `writeJSON`/`web.json_response`, `lookupSession`/`manager.get_session`, and session methods are unresolved call sites.
- Python `getattr`/attribute chains and Go selectors are recorded on the base local identifier only; field/key flow is not tracked.
- The Go port decomposes entry-point projection into `buildEntryPoints`; the Python side keeps it inline. The per-function diff reflects that decomposition.
- No dynamic dispatch, interface implementation, or reflection resolution is attempted.

Verdict: **structure=differs**, **equivalence=not-assessed**. Diffs are expected because Go extracts entry-point projection into buildEntryPoints (with hoisted getters and a defensive remaining<0 clamp) while Python keeps the projection inline; the artifact records the difference rather than treating it as a defect or as equivalence.
