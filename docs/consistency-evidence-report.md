# Consistency evidence report

- generated: `2026-11-30T14:16:43.245876+00:00`
- commit: `c50237379f3a9774dfffb234419230694ed3bbc7`
- matrix: `go_hive/docs/consistency-matrix.json` (`690f08a119298ab9d4718661e5feaed4a24dccaf7453ece8fd78a7e6b6ee02e4`)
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
