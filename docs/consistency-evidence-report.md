# Consistency evidence report

- generated: `2026-12-02T13:31:25.003505+00:00`
- commit: `f8e507ebb7f46601ce7485a62c0e709f4999072e`
- matrix: `go_hive/docs/consistency-matrix.json` (`5ae96a9b4385993b06646940ecc81d203fe77a027d91b0ed8982844e634a3136`)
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
