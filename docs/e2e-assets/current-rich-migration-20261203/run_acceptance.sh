#!/usr/bin/env bash
# Current-build rich-home acceptance run.
#
# Prepares a rich v2-format home (13 queen profiles, sessions, colonies,
# workers, tasks, prompts, memories, credentials), snapshots it, starts the
# current Go `hive serve`, runs the read-only API probe, shuts down cleanly and
# compares the logical before/after state.
set -euo pipefail

ROOT="/Users/mac/hive/.wt/lane-current-rich-migration"
E="$ROOT/go_hive/docs/e2e-assets/current-rich-migration-20261203"
S="${S:-/Users/mac/.hermes/profiles/omh-tui/cache/scratch/current-rich-migration-20261203}"
BIN="${BIN:-$S/hive-current}"
PORT="${PORT:-18943}"

mkdir -p "$S"
cd "$ROOT"

echo "== prepare rich home =="
rm -rf "$S/home" "$S/home-before" "$S/raw-v2"
python3 go_hive/scripts/g2_home_fixture.py --dest "$S/raw-v2" --version v2-rich
mkdir -p "$S/raw-v2/secrets"
printf '%s' "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=" > "$S/raw-v2/secrets/credential_key"
(cd core && PYTHONPATH=. UV_NO_SYNC=1 uv run python ../go_hive/scripts/storage_compat_probes.py \
  creds-save --home "$S/raw-v2")
python3 "$E/prepare_home.py" --raw "$S/raw-v2" --dest "$S/home" | tee "$S/prepare.json"
cp -R "$S/home" "$S/home-before"

echo "== inventory before =="
python3 "$E/inventory.py" "$S/home-before" "$S/inventory-before.json"

echo "== serve =="
HIVE_HOME="$S/home" HIVE_LOG_LEVEL=info "$BIN" serve --host 127.0.0.1 --port "$PORT" --verbose \
  > "$S/serve-current.log" 2>&1 &
server_pid=$!
trap 'kill -TERM "$server_pid" 2>/dev/null || true' EXIT

ready=0
for i in $(seq 1 30); do
  code=$(curl -s -o "$S/health.json" -w '%{http_code}' -m 2 "http://127.0.0.1:$PORT/api/health" || true)
  if [ "$code" = "200" ]; then
    echo "health 200 after ${i}s (pid $server_pid)"
    ready=1
    break
  fi
  sleep 1
done
[ "$ready" = "1" ] || { echo "server never became healthy" >&2; tail -50 "$S/serve-current.log" >&2; exit 1; }
echo "maintenance lock:"; ls -la "$S/home/maintenance" || true

echo "== read-only API probe =="
python3 "$E/probe_api.py" --base "http://127.0.0.1:$PORT" --home "$S/home" --out "$S/api-probes.json"

echo "== shutdown =="
kill -TERM "$server_pid"
for i in $(seq 1 20); do
  if ! kill -0 "$server_pid" 2>/dev/null; then
    echo "server exited after ${i}s"
    break
  fi
  sleep 1
done
trap - EXIT
if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "port $PORT still bound" >&2
  exit 1
fi
echo "port $PORT free; maintenance:"; ls -la "$S/home/maintenance" || true

echo "== inventory after =="
python3 "$E/inventory.py" "$S/home" "$S/inventory-after.json"

echo "== logical compare =="
python3 "$E/logical_compare.py" "$S/home-before" "$S/home" "$S/compare.json" | tee "$S/compare.stdout.json"

echo "done"
