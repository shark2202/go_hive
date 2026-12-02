# Consistency evidence report

- generated: `2026-12-02T18:27:35.878161+00:00`
- commit: `a6beb9812fcd4f1da69353fa72a0768080b23052`
- matrix: `go_hive/docs/consistency-matrix.json` (`61276a0238d4d29134bad65f5fd585ed6a6db3eceffbc63d013350e02405cca9`)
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
