# Consistency evidence report

- generated: `2026-12-02T11:23:24.799666+00:00`
- commit: `e333126a4ca82a4810f0923a0dd240ec034ee3ac`
- matrix: `go_hive/docs/consistency-matrix.json` (`0a9772cf3c0495bf43dc95a6bc1bd6c384bed7986182dc01079339d1760ea5c2`)
- status: **OK**

## Totals

| metric | value |
| --- | ---: |
| evidence entries | 322 |
| rows | 34 |
| row drift | 0 |
| dangling refs | 0 |
| evidence ok | 322 |

## Evidence by kind

| kind | ok | drift |
| --- | ---: | ---: |
| artifact | 12 | 0 |
| behavior-registry | 4 | 0 |
| c12-module | 273 | 0 |
| contract | 8 | 0 |
| package | 25 | 0 |

## Reproduce

```bash
uv run --no-project python3 go_hive/scripts/gen_consistency_matrix.py
uv run --no-project python3 go_hive/scripts/verify_consistency_evidence.py --write
uv run --no-project python3 go_hive/scripts/verify_consistency_evidence.py --codegraph --check
```
