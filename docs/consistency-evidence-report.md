# Consistency evidence report

- generated: `2026-12-03T01:39:39.965346+00:00`
- commit: `4f7328b30ec0a2806d54b03c47009eccf0c41059`
- matrix: `go_hive/docs/consistency-matrix.json` (`3503cf2ff09fb73a198a7b476a63183b7e853a723bac7aea99df47fc81a2270c`)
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
