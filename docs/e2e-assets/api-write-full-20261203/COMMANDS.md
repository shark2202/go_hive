# API write/full matrix — commands

Repository: `/Users/mac/hive/.wt/lane-api-nonget`
Branch: `lane/api-nonget`
Commit: `7bf03ee1d`
Baseline: `e3a99fb01`
Generated: `2026-12-05T07:36:04+08:00`

## Run the write/state matrix

```bash
cd /Users/mac/hive/.wt/lane-api-nonget
uv run python go_hive/scripts/api_write_matrix.py --port-python 18900 --port-go 18901
```

The matrix builds `go_hive/go-hive/dist/hive-embed` when missing (with the
`embed_ui` build tag only when a UI dist is present) and starts both servers on
the given local ports with throwaway `HIVE_HOME` directories and per-side
`TMPDIR`. Pass `--no-build` to reuse an existing binary.

Exit code 0 means every probe passed except registered gaps. Artifacts:

- `/Users/mac/hive/.wt/lane-api-nonget/go_hive/docs/e2e-assets/api-write-full-20261203/REPORT.md`
- `/Users/mac/hive/.wt/lane-api-nonget/go_hive/docs/e2e-assets/api-write-full-20261203/matrix.json`
- `/Users/mac/hive/.wt/lane-api-nonget/go_hive/docs/e2e-assets/api-write-full-20261203/route-coverage.json`

The matrix starts both servers with throwaway `HIVE_HOME` directories under
`$TMPDIR` and per-side `TMPDIR`; no real home or network credential is used.
Pass `--keep` to preserve homes and logs for inspection.

## Read parity (unchanged)

The read harness is not modified by this lane. Its existing coverage is recorded in
`go_hive/docs/e2e-assets/api-write-matrix-20261202/` and the source of truth is
`go_hive/scripts/api_parity.py`:

```bash
cd /Users/mac/hive/.wt/lane-api-write-full
uv run python go_hive/scripts/api_parity.py --skip-flow
```

## Commit order

1. `api_write_matrix.py` + `api_write_coverage.py` (runner and route classification).
2. `go_hive/docs/e2e-assets/api-write-full-20261203/` (report, matrix, route coverage).
