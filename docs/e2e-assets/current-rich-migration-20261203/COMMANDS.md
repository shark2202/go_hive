# Commands — current-build rich-home acceptance

All commands run from the worktree root unless noted. `S` is the disposable scratch
workspace; `E` is this evidence directory. No command writes to `/Users/mac/.hive` or
`/Users/mac/.hive-go`.

```bash
cd /Users/mac/hive/.wt/lane-current-rich-migration
S=/Users/mac/.hermes/profiles/omh-tui/cache/scratch/current-rich-migration-20261203
E=go_hive/docs/e2e-assets/current-rich-migration-20261203
git rev-parse HEAD   # 818b65d1514509e30f7596cf29469862f45fcb0f
```

## 1. Build the current worktree

```bash
cd /Users/mac/hive/.wt/lane-current-rich-migration/go_hive/go-hive
CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod \
  go build -trimpath -o "$S/hive-current" ./cmd/hive
"$S/hive-current" --version                 # hive 1.0.27-go.1
shasum -a 256 "$S/hive-current"             # e3e5c2ab...657b08
go version -m "$S/hive-current" > "$S/build-info.txt"
```

## 2. Prepare the rich home

The fixture generator is the same one used by `g2-recheck-20261202`; credentials are
synthetic and encrypted with the fixed fixture key.

```bash
python3 go_hive/scripts/g2_home_fixture.py --dest "$S/raw-v2" --version v2-rich
mkdir -p "$S/raw-v2/secrets"
printf '%s' "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=" > "$S/raw-v2/secrets/credential_key"
(cd core && PYTHONPATH=. UV_NO_SYNC=1 uv run python ../go_hive/scripts/storage_compat_probes.py \
  creds-save --home "$S/raw-v2")
python3 "$E/prepare_home.py" --raw "$S/raw-v2" --dest "$S/home" | tee "$S/prepare.json"
cp -R "$S/home" "$S/home-before"
```

Observed: 94 raw fixture files; credentials `demo_api_key`/`demo_oauth`; prepared home
119 files, **13 queens** (2 fixture + 11 live profiles, `queen_ops` renamed to
`queen_operations`), prompts, scout worker meta/tasks/conversation, beta worker config.

## 3. Run the acceptance serve

`run_acceptance.sh` performs prepare, inventory, serve, probes, shutdown and the
logical compare. Port 18944 is inside the required 18940–18949 range.

```bash
PORT=18944 bash "$E/run_acceptance.sh" \
  > "$S/run-acceptance.stdout.txt" 2>&1
```

Key observed output:

```
health 200 after 2s (pid 67244)
maintenance lock: -rw------- server.lock
{"checks": 76, "failed": 0, "passed": 76, "verdict": "pass"}
server exited after 2s; port 18944 free; maintenance directory empty
inventory after: 149 files / 115 dirs
logical compare: {"counts": {... 13 queens, 8 sessions, 2 colonies ...},
                  "expected_layout_moves": 7, "failures": 0, "verdict": "pass"}
```

## 4. Second start (current-format idempotence)

```bash
cp -R "$S/home" "$S/home-run2-before"
python3 "$E/inventory.py" "$S/home-run2-before" "$S/inventory-run2-before.json"
HIVE_HOME="$S/home" HIVE_LOG_LEVEL=info "$S/hive-current" serve \
  --host 127.0.0.1 --port 18945 --verbose > "$S/serve-run2.log" 2>&1 &
# bounded health poll, then:
python3 "$E/probe_api.py" --base http://127.0.0.1:18945 --home "$S/home" \
  --out "$S/api-probes-run2.json"
kill -TERM <pid>
python3 "$E/inventory.py" "$S/home" "$S/inventory-run2-after.json"
python3 "$E/logical_compare.py" "$S/home-run2-before" "$S/home" "$S/compare-run2.json"
```

Observed: 76/76 API checks; 149 files before and after; 0 added, 0 removed, 1 modified
(`logs/hive-server.log`, append only); logical verdict `pass`.

## 5. Credential readability without values

The API list decrypts every credential and reports `unreadable_credentials: []`.
Independently, both `.enc` files were decrypted with the fixture Fernet key and only
the SHA-256 of the plaintext was recorded:

```bash
(cd core && uv run --no-sync python - "$S" <<'PY'
import hashlib, json, sys
from pathlib import Path
from cryptography.fernet import Fernet
S = Path(sys.argv[1])
def proof(home):
    f = Fernet((home/"secrets"/"credential_key").read_text().strip().encode())
    return {p.stem: {"bytes": len(pt), "sha256": hashlib.sha256(pt).hexdigest()}
            for p in sorted((home/"credentials"/"credentials").glob("*.enc"))
            for pt in [f.decrypt(p.read_bytes())]}
before, after = proof(S/"home-before"), proof(S/"home")
print(json.dumps({"before": before, "after": after, "equal": before == after}, indent=2))
PY
)
```

Observed: `equal: true`; no credential values in stdout or artifacts.

## 6. Targeted Go tests (no full make ci)

```bash
cd /Users/mac/hive/.wt/lane-current-rich-migration/go_hive/go-hive
CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod \
  go test ./internal/storage/... ./internal/tracker/... ./internal/session/... \
          ./internal/tasks/... ./internal/agents/... ./internal/hivehome/... -count=1
CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod \
  go test ./internal/server/... \
  -run 'StorageStartup|Task|Prompt|ColonyWorker|SessionHistory|Credentials|Memory|Discover' -count=1
```

All packages passed. Full output: `targeted-tests.log`.

## 7. Preflight / scope checks

```bash
lsof -nP -iTCP:8787 -sTCP:LISTEN          # global server PID 18237, untouched
for p in 18940 18941 18942 18943 18944 18945; do
  lsof -nP -iTCP:$p -sTCP:LISTEN;         # empty: acceptance ports free at the end
done
find /Users/mac/.hive -newermt '2026-12-03 10:00:00' -maxdepth 3
                                           # empty: source home untouched
```

`preflight.txt` records the exact output. The committed evidence contains only
metadata, counts, hashes and fixed-fixture credentials' ciphertext hashes; no real
secret was read or printed.
