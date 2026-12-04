# Consistency evidence report

- generated: `2026-12-04T15:10:55.676076+00:00`
- commit: `b8ed4cc558921d876d0e1a5fda333491f265cd52`
- matrix: `go_hive/docs/consistency-matrix.json` (`af5b3c241fdef267c288028e0c47d436955868e3ef89f170e00067ae665c56cc`)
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
