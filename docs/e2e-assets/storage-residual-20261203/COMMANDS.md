# Commands and observed output — storage residual run (2026-12-03)

All commands ran in `/Users/mac/hive/.wt/lane-storage-residual` on macOS arm64. Python commands use `uv`; Go commands use `GOFLAGS=-mod=mod GOPROXY=off`. Temporary homes and fake credentials only; no secrets are printed.

## Environment

```bash
$ git rev-parse HEAD
759c4bb39...                     # baseline before this lane's implementation commit

$ git log --oneline -1
986f530bf storage: close SC-05/SC-07 residuals; register SC-02/03/04

$ git show --stat --oneline 986f530bf
986f530bf storage: close SC-05/SC-07 residuals; register SC-02/03/04
 12 files changed, 1075 insertions(+), 40 deletions(-)
```

## Full evidence run

```bash
$ bash go_hive/scripts/storage_residual_run.sh \
    --work /Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-run \
    --out  /Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-out
[storage-residual] write probes (python)
[storage-residual] write probes (go)
[storage-residual] classify JSON text/structure (SC-02/03)
[storage-residual] compare credential provider_id (SC-05)
[storage-residual] cross-read credentials for display evidence (SC-05)
[storage-residual] scaffold probes (python/go, SC-07)
[storage-residual] SC-04 permission probe
[storage-residual] regression tests
[storage-residual] done; evidence in .../storage-residual-script-out
```

The committed evidence directory is a copy of that output. `run.log` in this directory records the same sequence.

## SC-02 / SC-03 — JSON text and timestamps

```bash
$ (cd core && PYTHONPATH="$PWD" uv run python ../go_hive/scripts/storage_compat_probes.py \
    probes --home "$WORK/probes-py")
$ (cd go_hive/go-hive && GOFLAGS=-mod=mod GOPROXY=off go run ./e2e/cmd/storagecompat \
    write-probes --home "$WORK/probes-go")
$ (cd core && PYTHONPATH="$PWD" uv run python ../go_hive/scripts/storage_residual_audit.py \
    json-text --py-home "$WORK/probes-py" --go-home "$WORK/probes-go" --out "$OUT/sc02-03.json")
{
  "files_compared": 10,
  "byte_identical": 0,
  "format_only": 10,
  "structure_different": 0,
  "timestamp_text_only": 3,
  "timestamp_instant_mismatch": 0
}
```

`sc02-03.json` records:

```json
"sc02": {
  "classification": "accepted-text-level",
  "files_compared": 10,
  "byte_identical": 0,
  "text_different_format_only": 10,
  "parsed_structure_different": 0
},
"sc03": {
  "classification": "accepted-text-level",
  "timestamp_text_only_count": 3,
  "timestamp_wall_clock_count": 5,
  "timestamp_instant_mismatch_count": 0
}
```

Raw examples are in `raw/python/` and `raw/go/` (state, conversations meta, checkpoints index, colony metadata, credentials index). No `.enc` or secret file is copied.

## SC-04 — permissions

```bash
$ bash go_hive/scripts/storage_sc04_06_run.sh --suite sc04 \
    --work "$WORK/sc04-work" --out "$OUT/sc04"
[storage-sc04-06] building the Go storage-compat harness
[storage-sc04-06] SC-04: writing one home per implementation
[storage-sc04-06] writing summary
[storage-sc04-06] done; evidence in .../sc04

$ python3 -c '... sc04-perms.json ...'
counts: {go: 36, mode_equal: 26, mode_mismatch: 10, only_go: 0, only_py: 0, py: 36}
groups:
  {count: 6, go_mode: "0600", py_mode: "0644"}
  {count: 4, go_mode: "0700", py_mode: "0755"}
```

`sc04/summary.json` verdict is `PASS`; `failures: []`.

## SC-05 — provider_id

```bash
$ (cd go_hive/go-hive && GOFLAGS=-mod=mod GOPROXY=off go run ./e2e/cmd/storagecompat \
    read-credential --dir "$WORK/probes-py/credentials" \
    --key "$WORK/probes-py/secrets/credential_key" --id demo_api_key)
{"id": "demo_api_key", ..., "provider_id": null}

$ (cd go_hive/go-hive && GOFLAGS=-mod=mod GOPROXY=off go run ./e2e/cmd/storagecompat \
    read-credential --dir "$WORK/probes-py/credentials" \
    --key "$WORK/probes-py/secrets/credential_key" --id demo_oauth)
{"id": "demo_oauth", ..., "provider_id": "oauth2"}

$ (cd core && PYTHONPATH="$PWD" uv run python ../go_hive/scripts/storage_compat_probes.py \
    creds-load --home "$WORK/probes-go")
demo_api_key: provider_id=None (present=true)
demo_oauth:   provider_id="oauth2" (present=true)
```

Storage comparison (`sc05/sc05.json`, sanitized to provider_id/key names):

```json
"storage_semantics_equal": {
  "provider_id": true,
  "index_providers": true,
  "index_envelope": true
}
```

Before this lane (baseline `759c4bb39`), the single-id Go output was `"provider_id": ""` for `demo_api_key`; the `--all` path already used `nilIfEmpty`. The fix makes both paths share `credentialDetailProbe -> credentialProbe -> nilIfEmpty`.

## SC-07 — scaffold tree

```bash
$ (cd core && PYTHONPATH="$PWD" uv run python ../go_hive/scripts/storage_compat_probes.py \
    scaffold-probe --home "$WORK/scaffold-py" --colony scaffold_probe --queen queen_x)
{"side":"python","colony":"scaffold_probe",
 "entries":[{"path":"metadata.json","kind":"file"},{"path":"worker.json","kind":"file"}],
 "scaffold_extras_present":[]}

$ (cd go_hive/go-hive && GOFLAGS=-mod=mod GOPROXY=off go run ./e2e/cmd/storagecompat \
    scaffold-probe --home "$WORK/scaffold-go" --colony scaffold_probe --queen queen_x)
{"side":"go","colony":"scaffold_probe",
 "entries":[{"path":"metadata.json","kind":"file"},{"path":"worker.json","kind":"file"}],
 "scaffold_extras_present":[]}
```

`sc07/sc07-dual.json`: `presence_equal=true`, `metadata_and_worker_only=true`, extras empty on both sides.

## Regression tests

```bash
$ cd go_hive/go-hive
$ GOFLAGS=-mod=mod GOPROXY=off go test -count=1 -run TestProviderIDNullRoundTrip -v ./internal/credentials
=== RUN   TestProviderIDNullRoundTrip
--- PASS: TestProviderIDNullRoundTrip (0.02s)
PASS
ok  github.com/shark2202/go_hive/go-hive/internal/credentials

$ GOFLAGS=-mod=mod GOPROXY=off go test -count=1 -run 'TestCredentialDetailProbeNormalizesUnsetProviderID|TestReadCredentialCommandPrintsNullProviderID' -v ./e2e/cmd/storagecompat
=== RUN   TestCredentialDetailProbeNormalizesUnsetProviderID
--- PASS: TestCredentialDetailProbeNormalizesUnsetProviderID (0.02s)
=== RUN   TestReadCredentialCommandPrintsNullProviderID
--- PASS: TestReadCredentialCommandPrintsNullProviderID (0.01s)
PASS
ok  github.com/shark2202/go_hive/go-hive/e2e/cmd/storagecompat

$ GOFLAGS=-mod=mod GOPROXY=off go test -count=1 -run 'TestScaffoldColonyCreatesMinimalLayoutOnly|TestEnsureMinimalColonyWritesOnlyMetadataAndWorker' -v ./internal/server/routescolonies
=== RUN   TestEnsureMinimalColonyWritesOnlyMetadataAndWorker
--- PASS: TestEnsureMinimalColonyWritesOnlyMetadataAndWorker (0.01s)
=== RUN   TestScaffoldColonyCreatesMinimalLayoutOnly
--- PASS: TestScaffoldColonyCreatesMinimalLayoutOnly (0.02s)
PASS
ok  github.com/shark2202/go_hive/go-hive/internal/server/routescolonies

$ GOFLAGS=-mod=mod GOPROXY=off go test -count=1 ./internal/credentials ./internal/server/routescolonies ./e2e/cmd/storagecompat
ok  github.com/shark2202/go_hive/go-hive/internal/credentials
ok  github.com/shark2202/go_hive/go-hive/internal/server/routescolonies
ok  github.com/shark2202/go_hive/go-hive/e2e/cmd/storagecompat
```

## Notes

- `storage_residual_run.sh --out` defaults to this evidence directory; the committed copy used an explicit scratch `--out` so the run could be inspected before committing.
- The full `storage_compat_run.sh` was not run because it rewrites `contracts/storage-fields.json`; the focused probes above exercise the same writer APIs needed for these SC items. SC-04 reuses the existing `storage_sc04_06_run.sh`.
- `make ci` was not run by this lane (the main session owns the full gate).
