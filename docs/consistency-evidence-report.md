# Consistency evidence report

- generated: `2026-12-02T17:43:50.586334+00:00`
- commit: `507092bfeb8b570bf12d1da3fe525c673dc63d2b`
- matrix: `go_hive/docs/consistency-matrix.json` (`3226f314687b0d3d531013924748915ab1a71d18bf409d4fe6b7b38ccd5e5803`)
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
