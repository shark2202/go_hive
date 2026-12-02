# Consistency evidence report

- generated: `2026-12-02T14:25:49.348183+00:00`
- commit: `578710e0c7ddfd40cc2a1787d3c7d1f748830c7c`
- matrix: `go_hive/docs/consistency-matrix.json` (`980ae8e40c135d63d100758fdad971a7b5d31ea06591dad5ade9cee6fa4c0547`)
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
