# Consistency evidence report

- generated: `2026-12-03T07:25:04.680739+00:00`
- commit: `f8ca28ee94567adab11e2e82ffc30406cd9cef1f`
- matrix: `go_hive/docs/consistency-matrix.json` (`5203f07de5c1c4824eb50a5e1ece7e731346c2f593aeda911a1bd70c0f95daa9`)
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
