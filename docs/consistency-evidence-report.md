# Consistency evidence report

- generated: `2026-11-30T10:20:39.037411+00:00`
- commit: `82376285a184c476ca151eea583d0ef4b7fefdf9`
- matrix: `go_hive/docs/consistency-matrix.json` (`9f544b545c65667b9f57f74f044a799a0fc917f9b3916aeb6f3d51acd3df351e`)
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
