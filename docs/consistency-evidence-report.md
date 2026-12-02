# Consistency evidence report

- generated: `2026-12-02T17:35:20.303124+00:00`
- commit: `cc61de860992b1d4cf9146c8696be4420d99741f`
- matrix: `go_hive/docs/consistency-matrix.json` (`6f051e3a63d1d2a2d579523de0e1fcffa0de86ee7c8981c210e7f4bbc309c824`)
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
