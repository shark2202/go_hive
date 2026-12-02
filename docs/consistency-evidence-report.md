# Consistency evidence report

- generated: `2026-12-02T12:35:07.215148+00:00`
- commit: `c2bbe731ec53674b8c77a7e31c3c750dcb466bd0`
- matrix: `go_hive/docs/consistency-matrix.json` (`eab40178777d9a0e1b40c3b6dcd6e8be1eac5425034c14f72d88817f1acd1c17`)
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
