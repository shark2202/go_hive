# Commands — current-latest migration acceptance

All commands run from the worktree root unless noted. `S` is the disposable scratch
workspace; `E` is this evidence directory. No command writes to `/Users/mac/.hive`.

```bash
cd /Users/mac/hive
S=/Users/mac/.hermes/profiles/omh-tui/cache/scratch/current-migration-20261203
E=go_hive/docs/e2e-assets/current-migration-20261203
git rev-parse HEAD   # 5c692ba1016b90137811b4d07fc40d1bb0ddd94c
```

## 1. Preflight (already performed)

```bash
# Previous interrupted child's Go serve
ps -p 16826 -o pid,ppid,etime,command
lsof -p 16826 | grep cwd
lsof -nP -iTCP:18920 -sTCP:LISTEN
# -> PID 16826, port 18920, cwd = $S, HIVE_HOME = $S/hive-home

kill -TERM 16826
sleep 2
lsof -nP -iTCP:18920 -sTCP:LISTEN || echo "port 18920 free"

# Global 8787 must stay untouched (PID 18237 in this run)
lsof -nP -iTCP:8787 -sTCP:LISTEN
```

Fixture facts and the source/copy fidelity check:

```bash
cd $S
uv run --no-project python3 $E/inventory.py hive-home inventory-copy-before.json
uv run --no-project python3 $E/inventory.py /Users/mac/.hive inventory-source-before.json
uv run --no-project python3 $E/compare_inventory.py \
  inventory-source-before.json inventory-copy-before.json \
  compare-source-copy-before.json
# -> 0 added / 0 removed / 0 modified
```

## 2. Build the current worktree

```bash
cd /Users/mac/hive/go_hive/go-hive
/usr/bin/time -p env CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod \
  go build -trimpath -o $S/hive-current ./cmd/hive
$S/hive-current --version          # hive 1.0.27-go.1
shasum -a 256 $S/hive-current      # 42b8701dc90f73c465214306e55c2e5bf9ab5358c99ca5702e18f763cd9a1bf1
go version -m $S/hive-current > $E/build-info.txt
```

## 3. Start the current build on the frozen home

Port 18932 is inside the required 18930–18939 range.

```bash
cd $S
HIVE_HOME=$S/hive-home HIVE_LOG_LEVEL=info \
  ./hive-current serve --host 127.0.0.1 --port 18932 --verbose \
  > serve-current.log 2>&1 &
echo $!                           # PID 55261
```

Readiness (bounded poll, no blind sleep):

```bash
for i in $(seq 1 20); do
  code=$(curl -s -o $S/health-current.json -w '%{http_code}' -m 2 \
    http://127.0.0.1:18932/api/health || true)
  [ "$code" = 200 ] && { echo "health 200 after ${i}s"; break; }
  sleep 1
done
cat $S/health-current.json
# {"agents_loaded":0,"request_executor":{"max_workers":32,"active":0,"queued":0},
#  "resources":{"verdict":"unknown"},"sessions":0,"status":"ok"}
```

## 4. Read-only API smoke

```bash
uv run --no-project python3 $E/probe_api.py \
  --base http://127.0.0.1:18932 \
  --home $S/hive-home \
  --out $S/api-probes.json
# -> {"checks": 41, "failed": 0, "passed": 41, "verdict": "pass"}
```

The probe records status, byte length, body SHA-256 and non-secret counts/shapes only.
It never writes response bodies.

## 5. Graceful shutdown and inventory

```bash
ls -la $S/hive-home/maintenance        # server.lock present while serving
kill -TERM 55261
for i in $(seq 1 20); do
  kill -0 55261 2>/dev/null || { echo "exited after ${i}s"; break; }
  sleep 1
done
lsof -nP -iTCP:18932 -sTCP:LISTEN || echo "port 18932 free"
ls -la $S/hive-home/maintenance        # empty after exit

cd $S
uv run --no-project python3 $E/inventory.py hive-home inventory-after-run.json
uv run --no-project python3 $E/semantic_compare.py \
  inventory-copy-before.json inventory-after-run.json compare-pristine.json
# -> added=2 (SQLite -wal/-shm), removed=0, modified=1 (log ignored),
#    semantic_change=0, verdict=pass
uv run --no-project python3 $E/semantic_compare.py \
  inventory-before-run2.json inventory-after-run.json compare-run.json
# -> modified=1 (log ignored), mtime_only=2 (the two sidecars), verdict=pass
```

`semantic_compare.py` treats logs as ignored, parsed-JSON equality as format-only, and
SQLite as logically equal when schema/user_version/row counts/row hashes match.

## 6. Artifact inspection

```bash
cd $E
gunzip -c inventory-copy-before.json.gz > /tmp/inv-before.json
gunzip -c inventory-after-run.json.gz  > /tmp/inv-after.json
uv run --no-project python3 compare_inventory.py /tmp/inv-before.json /tmp/inv-after.json /tmp/diff.json
uv run --no-project python3 -c "import json;d=json.load(open('/tmp/diff.json'));print({k:d[k] for k in ('added_count','removed_count','modified_count')})"
```

No full `make ci` was run, per task scope. No dependency, lockfile, or product source
change was made; the commit contains only this evidence directory.
