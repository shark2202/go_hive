# Consistency evidence report

- generated: `2026-12-02T14:58:05.101606+00:00`
- commit: `91a7c94283496d878e4a5f42917094a1b6d1c280`
- matrix: `go_hive/docs/consistency-matrix.json` (`519d4330b7f2545556416f1e091c647e2a4ba1c78f5d380106c1dbec4bcd246f`)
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
