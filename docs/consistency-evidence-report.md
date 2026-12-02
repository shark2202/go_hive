# Consistency evidence report

- generated: `2026-12-02T01:15:36.302953+00:00`
- commit: `959fa8349bd88ca80a68a5444ab1b6015c4ca0f6`
- matrix: `go_hive/docs/consistency-matrix.json` (`cea25853885df0f54e1331fa79b16e9d6e4c21701764e901a951517542220689`)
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
