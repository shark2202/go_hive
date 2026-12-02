#!/usr/bin/env bash
# Storage-residual evidence run (SC-02/03/04/05/07).
#
# Writes two probe homes through the real Python and Go writer APIs, compares
# JSON text/structure and credential provider_id, runs both scaffold writers,
# reuses the SC-04 permission probe, and records the regression tests. No
# Python reference code or Go product behaviour is changed by this script.
#
# Usage:
#   bash go_hive/scripts/storage_residual_run.sh [--work <scratch>] [--out <dir>]
#
# Defaults: work=<mktemp -d>, out=<worktree>/go_hive/docs/e2e-assets/storage-residual-20261203
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
PY_SCRIPTS="$ROOT/go_hive/scripts"
GO_MODULE="$ROOT/go_hive/go-hive"

WORK=""
OUT="$ROOT/go_hive/docs/e2e-assets/storage-residual-20261203"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --work) WORK="$2"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done
if [[ -z "$WORK" ]]; then
  WORK="$(mktemp -d "${TMPDIR:-/tmp}/storage-residual.XXXXXX")"
fi
mkdir -p "$WORK" "$OUT/raw/python" "$OUT/raw/go" "$OUT/sc04" "$OUT/sc05" "$OUT/sc07"
WORK="$(cd "$WORK" && pwd -P)"
OUT="$(cd "$OUT" && pwd -P)"
LOG="$OUT/run.log"
: > "$LOG"

FIXED_KEY="MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="

log() { printf '[storage-residual] %s\n' "$*" | tee -a "$LOG"; }
py() { (cd "$ROOT/core" && PYTHONPATH="$ROOT/core" uv run python "$PY_SCRIPTS/$1" "${@:2}"); }
py_stdin() { (cd "$ROOT/core" && PYTHONPATH="$ROOT/core" uv run python - "${@}"); }
go_half() { (cd "$GO_MODULE" && GOFLAGS=-mod=mod GOPROXY=off go run ./e2e/cmd/storagecompat "$@"); }

# ---------------------------------------------------------------------------
# SC-02/03/05: real writer probes in one home per implementation
# ---------------------------------------------------------------------------
rm -rf "$WORK/probes-py" "$WORK/probes-go"
mkdir -p "$WORK/probes-py/secrets" "$WORK/probes-go/secrets"
printf '%s' "$FIXED_KEY" > "$WORK/probes-py/secrets/credential_key"
printf '%s' "$FIXED_KEY" > "$WORK/probes-go/secrets/credential_key"

log "write probes (python)"
py storage_compat_probes.py probes --home "$WORK/probes-py" > "$WORK/probes-py.json"
log "write probes (go)"
go_half write-probes --home "$WORK/probes-go" > "$WORK/probes-go.json"

log "classify JSON text/structure (SC-02/03)"
py storage_residual_audit.py json-text \
  --py-home "$WORK/probes-py" --go-home "$WORK/probes-go" --out "$OUT/sc02-03.json"
log "compare credential provider_id (SC-05)"
py storage_residual_audit.py credentials \
  --py-home "$WORK/probes-py" --go-home "$WORK/probes-go" --out "$OUT/sc05/sc05.json"

log "cross-read credentials for display evidence (SC-05)"
go_half read-credential --dir "$WORK/probes-py/credentials" \
  --key "$WORK/probes-py/secrets/credential_key" --id demo_api_key > "$WORK/read-go-api.json"
go_half read-credential --dir "$WORK/probes-py/credentials" \
  --key "$WORK/probes-py/secrets/credential_key" --id demo_oauth > "$WORK/read-go-oauth.json"
py storage_compat_probes.py creds-load --home "$WORK/probes-go" > "$WORK/read-py-go.json"
py_stdin "$WORK" "$OUT" <<'PY'
import json
import sys
from pathlib import Path

work, out = Path(sys.argv[1]), Path(sys.argv[2])
api = json.loads((work / "read-go-api.json").read_text())
oauth = json.loads((work / "read-go-oauth.json").read_text())
py = json.loads((work / "read-py-go.json").read_text())
summary = {
    "go_reads_python": {
        "demo_api_key": {"provider_id": api.get("provider_id"), "provider_id_present": "provider_id" in api},
        "demo_oauth": {"provider_id": oauth.get("provider_id"), "provider_id_present": "provider_id" in oauth},
    },
    "python_reads_go": {
        credential["id"]: {
            "provider_id": credential.get("provider_id"),
            "provider_id_present": "provider_id" in credential,
        }
        for credential in py["credentials"]
    },
    "note": "Only provider_id is retained; key values and other credential fields are omitted.",
}
(out / "sc05" / "read-credential-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True))
print(json.dumps(summary, indent=2, sort_keys=True))
PY

# ---------------------------------------------------------------------------
# SC-07: both minimal-scaffold writers, same colony id
# ---------------------------------------------------------------------------
log "scaffold probes (python/go, SC-07)"
rm -rf "$WORK/scaffold-py" "$WORK/scaffold-go"
mkdir -p "$WORK/scaffold-py" "$WORK/scaffold-go"
py storage_compat_probes.py scaffold-probe --home "$WORK/scaffold-py" \
  --colony scaffold_probe --queen queen_x > "$WORK/scaffold-py.json"
go_half scaffold-probe --home "$WORK/scaffold-go" \
  --colony scaffold_probe --queen queen_x > "$WORK/scaffold-go.json"
py_stdin "$WORK" "$OUT" <<'PY'
import json
import sys
from pathlib import Path

work, out = Path(sys.argv[1]), Path(sys.argv[2])
py = json.loads((work / "scaffold-py.json").read_text())
go = json.loads((work / "scaffold-go.json").read_text())
py_layout = [(entry["path"], entry["kind"]) for entry in py["entries"]]
go_layout = [(entry["path"], entry["kind"]) for entry in go["entries"]]
result = {
    "python": py,
    "go": go,
    "presence_equal": py_layout == go_layout,
    "metadata_and_worker_only": py_layout == [("metadata.json", "file"), ("worker.json", "file")]
    and go_layout == [("metadata.json", "file"), ("worker.json", "file")],
}
(out / "sc07" / "sc07-dual.json").write_text(json.dumps(result, indent=2, sort_keys=True))
print(json.dumps({"presence_equal": result["presence_equal"], "metadata_and_worker_only": result["metadata_and_worker_only"]}, indent=2))
PY

# ---------------------------------------------------------------------------
# SC-04: permission posture (Go is stricter)
# ---------------------------------------------------------------------------
log "SC-04 permission probe"
bash "$PY_SCRIPTS/storage_sc04_06_run.sh" --suite sc04 \
  --work "$WORK/sc04-work" --out "$OUT/sc04" >> "$LOG" 2>&1
cp "$WORK/sc04-work/sc04-perms.json" "$OUT/sc04/sc04-perms.json" 2>/dev/null || true

# ---------------------------------------------------------------------------
# Raw JSON evidence (no .enc, no secrets) + regression test logs
# ---------------------------------------------------------------------------
SESS_PY="$WORK/probes-py/queens/queen_growth/sessions/session_compat_probe_py"
SESS_GO="$WORK/probes-go/queens/queen_growth/sessions/session_compat_probe_go"
cp "$SESS_PY/state.json" "$OUT/raw/python/state.json"
cp "$SESS_GO/state.json" "$OUT/raw/go/state.json"
cp "$SESS_PY/conversations/meta.json" "$OUT/raw/python/conversations-meta.json"
cp "$SESS_GO/conversations/meta.json" "$OUT/raw/go/conversations-meta.json"
cp "$SESS_PY/checkpoints/index.json" "$OUT/raw/python/checkpoints-index.json"
cp "$SESS_GO/checkpoints/index.json" "$OUT/raw/go/checkpoints-index.json"
cp "$WORK/probes-py/colonies/probe_colony/metadata.json" "$OUT/raw/python/colony-metadata.json"
cp "$WORK/probes-go/colonies/probe_colony/metadata.json" "$OUT/raw/go/colony-metadata.json"
cp "$WORK/probes-py/credentials/metadata/index.json" "$OUT/raw/python/credentials-index.json"
cp "$WORK/probes-go/credentials/metadata/index.json" "$OUT/raw/go/credentials-index.json"

log "regression tests"
(
  cd "$GO_MODULE"
  GOFLAGS=-mod=mod GOPROXY=off go test -count=1 -run 'TestProviderIDNullRoundTrip' -v ./internal/credentials
) > "$OUT/sc05/go-test.log" 2>&1
(
  cd "$GO_MODULE"
  GOFLAGS=-mod=mod GOPROXY=off go test -count=1 -run 'TestCredentialDetailProbeNormalizesUnsetProviderID' -v ./e2e/cmd/storagecompat
) > "$OUT/sc05/go-probe-test.log" 2>&1
(
  cd "$GO_MODULE"
  GOFLAGS=-mod=mod GOPROXY=off go test -count=1 -run 'TestScaffoldColonyCreatesMinimalLayoutOnly|TestEnsureMinimalColonyWritesOnlyMetadataAndWorker' -v ./internal/server/routescolonies
) > "$OUT/sc07/go-test.log" 2>&1
(
  cd "$GO_MODULE"
  GOFLAGS=-mod=mod GOPROXY=off go test -count=1 ./internal/credentials ./internal/server/routescolonies ./e2e/cmd/storagecompat
) > "$OUT/go-test-packages.log" 2>&1

# ---------------------------------------------------------------------------
# Machine-readable summary
# ---------------------------------------------------------------------------
py_stdin "$OUT" <<'PY'
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
sc02 = json.loads((out / "sc02-03.json").read_text())
sc05 = json.loads((out / "sc05" / "sc05.json").read_text())["sc05"]
sc04 = json.loads((out / "sc04" / "sc04-perms.json").read_text())
sc07 = json.loads((out / "sc07" / "sc07-dual.json").read_text())
read = json.loads((out / "sc05" / "read-credential-summary.json").read_text())
tests = {
    name: (out / name).read_text().strip().splitlines()[-1]
    for name in ("sc05/go-test.log", "sc05/go-probe-test.log", "sc07/go-test.log", "go-test-packages.log")
}
summary = {
    "task": "storage-residual-20261203",
    "baseline": "759c4bb39",
    "residuals": {
        "SC-02": {
            "classification": "accepted-text-level",
            "files_compared": sc02["sc02"]["files_compared"],
            "parsed_structure_different": sc02["sc02"]["parsed_structure_different"],
            "byte_identical": sc02["sc02"]["byte_identical"],
            "text_different_format_only": sc02["sc02"]["text_different_format_only"],
            "decision": "Do not change Go formatting; both parsers accept each other's output.",
        },
        "SC-03": {
            "classification": "accepted-text-level",
            "timestamp_text_only_count": sc02["sc03"]["timestamp_text_only_count"],
            "timestamp_wall_clock_count": sc02["sc03"]["timestamp_wall_clock_count"],
            "timestamp_instant_mismatch_count": sc02["sc03"]["timestamp_instant_mismatch_count"],
            "decision": "Keep RFC3339Nano where it is; tracker timestamp was already aligned in 4.1.",
        },
        "SC-04": {
            "classification": "accepted-security-posture",
            "counts": sc04["counts"],
            "mismatch_count": len(sc04["mismatches"]),
            "direction": "all mismatches are Go-stricter (0700 dirs / 0600 files)",
            "decision": "Do not loosen Go credential permissions.",
        },
        "SC-05": {
            "classification": "fixed",
            "storage_semantics_equal": sc05["storage_semantics_equal"],
            "display_reads": read,
            "change": "single-credential cross-read now uses credentialDetailProbe/nilIfEmpty",
            "tests": ["TestProviderIDNullRoundTrip", "TestCredentialDetailProbeNormalizesUnsetProviderID"],
        },
        "SC-07": {
            "classification": "fixed",
            "note": "Product behaviour was already fixed in baseline commit 546f59146; this lane added a function-level regression test and a dual scaffold probe.",
            "presence_equal": sc07["presence_equal"],
            "metadata_and_worker_only": sc07["metadata_and_worker_only"],
            "extras": {
                "python": sc07["python"]["scaffold_extras_present"],
                "go": sc07["go"]["scaffold_extras_present"],
            },
            "tests": ["TestEnsureMinimalColonyWritesOnlyMetadataAndWorker", "TestScaffoldColonyCreatesMinimalLayoutOnly"],
        },
    },
    "open": ["Windows/Linux not tested on hardware", "real third-party OAuth refresh not exercised"],
    "tests": tests,
}
(out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True))
print(json.dumps(summary, indent=2, sort_keys=True))
PY

log "done; evidence in $OUT (work dir: $WORK)"
