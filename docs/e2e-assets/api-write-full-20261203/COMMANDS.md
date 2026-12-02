# API write/full matrix — commands

Repository: `/Users/mac/hive` (original lane worktree removed after merge)
Branch: `main` (lane `lane/api-write-full`, merged at `02b4f4739`)
Commit: `97f6d8093`
Baseline: `cfc8a0999`
Generated: `2026-12-03T07:51:12+08:00`

## Build the embedded binary

```bash
cd /Users/mac/hive
mkdir -p core/frontend/dist go_hive/go-hive/internal/server/uiembed
cp -R /Users/mac/hive/core/frontend/dist core/frontend/dist
cp -R /Users/mac/hive/go_hive/go-hive/internal/server/uiembed/dist go_hive/go-hive/internal/server/uiembed/dist
cd go_hive/go-hive
FRONTEND_DIR=/Users/mac/hive/core/frontend \
FRONTEND_DIST=/Users/mac/hive/core/frontend/dist \
SKIP_FRONTEND_BUILD=1 OUT=dist/hive-embed bash ../scripts/embed_ui.sh
cd ../..
```

## Run the write/state matrix

```bash
cd /Users/mac/hive
uv run python go_hive/scripts/api_write_matrix.py --no-build --port-python 18900 --port-go 18901
```

Exit code 0 means every probe passed except registered gaps. Artifacts:

- `/Users/mac/hive/go_hive/docs/e2e-assets/api-write-full-20261203/REPORT.md`
- `/Users/mac/hive/go_hive/docs/e2e-assets/api-write-full-20261203/matrix.json`
- `/Users/mac/hive/go_hive/docs/e2e-assets/api-write-full-20261203/route-coverage.json`

The matrix starts both servers with throwaway `HIVE_HOME` directories under
`$TMPDIR` and per-side `TMPDIR`; no real home or network credential is used.
Pass `--keep` to preserve homes and logs for inspection.

## Read parity (unchanged)

The read harness is not modified by this lane. Its existing coverage is recorded in
`go_hive/docs/e2e-assets/api-write-matrix-20261202/` and the source of truth is
`go_hive/scripts/api_parity.py`:

```bash
cd /Users/mac/hive
uv run python go_hive/scripts/api_parity.py --skip-flow
```

## Commit order

1. `api_write_matrix.py` + `api_write_coverage.py` (runner and route classification).
2. `go_hive/docs/e2e-assets/api-write-full-20261203/` (report, matrix, route coverage).
