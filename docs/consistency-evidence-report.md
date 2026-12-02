# Consistency evidence report

- generated: `2026-12-02T17:21:30.848154+00:00`
- commit: `a31f03bbf7aa89796c83e61e40896ca0ff4312a5`
- matrix: `go_hive/docs/consistency-matrix.json` (`451dbc999a0b6c280e3b0f9c52768c66c5b8b145a53155201a35bfb298f9cf17`)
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
