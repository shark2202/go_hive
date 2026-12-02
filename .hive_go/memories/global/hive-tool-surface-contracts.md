---
name: hive-tool-surface-contracts
description: The tool-surface JSON contracts in Hive are generated from the live Python registry, not hand-written; runtime descriptions come from Go constants, and parity "dependency" status is exempt from verbatim matching
type: environment
author: reflection
learned: 2026-11-24
confirmed: 2026-11-24
---

Three-layer model of "where a tool's description lives" in Hive — getting this wrong makes a one-line fix look like a 3-file regeneration.

- The contract JSONs (`tool_surface_flat.json`, `tool_contract_parity.json`) are **generated** by `scripts/gen_tool_surface_flat.py` / `gen_tool_contract_parity.py` from the live Python registry. They faithfully record the *Python* implementation, so Python-flavoured wording inside them is correct and must not be hand-edited. A Go-side wording bug does not require touching them.
- The description the model actually receives at runtime is the Go constant (wired in from `terminal_tool_descriptions.go`), not the embedded JSON. The JSON only serves `make tool-surface-check`'s verbatim diff against the Python baseline.
- Parity entries carry a status. `aligned` means the test enforces verbatim equality with the Python description and params. `dependency` means Python's description/params are deliberately **not** auto-applied — so that tool is exempt from the equality assertion and its Go text can be changed without breaking parity.
- Practical consequence: always check the parity status before assuming a description edit is constrained, and never diagnose drift in the generated JSON when the bug is a stale hand-copied string in Go.
