# Consistency evidence report

- generated: `2026-12-05T04:34:29.359490+00:00`
- commit: `a40a04d5397413e1c406eb3c904f053c49a658a7`
- matrix: `go_hive/docs/consistency-matrix.json` (`78f63f91b3bfeb215a51e11537a341611b86f4c6f92551df9c87e47c7ae26f59`)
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
