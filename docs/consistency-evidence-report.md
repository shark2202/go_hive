# Consistency evidence report

- generated: `2026-12-03T06:43:33.131614+00:00`
- commit: `4e409ad5f75a384dbf0a36d58d5be049106d5369`
- matrix: `go_hive/docs/consistency-matrix.json` (`c9006864e152acca599e587fb56f3f27f38684b0b875aea01223c82181ac5ef8`)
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
