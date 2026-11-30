# Consistency evidence report

- generated: `2026-11-30T15:23:46.742143+00:00`
- commit: `f0a8e24830e7a6426829ba1d058e8190e015ee0b`
- matrix: `go_hive/docs/consistency-matrix.json` (`1cd83a0732fd33ae5b7ebcc2865ce183f7fc207ebcdbbfb405c928a297818dd5`)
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
