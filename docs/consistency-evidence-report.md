# Consistency evidence report

- generated: `2026-12-02T17:49:47.933383+00:00`
- commit: `09698685675c78f21eb21205ed86b77a3d5f0a7c`
- matrix: `go_hive/docs/consistency-matrix.json` (`16ed96246ef61828982fcc429eb8057f1588d0ce196dc235150b3627fa8d6e44`)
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
