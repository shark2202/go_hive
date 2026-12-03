# Commands — UI residual verification (2026-12-03)

All paths are canonical worktree paths.

## 1. Frontend tests and build

```sh
cd /Users/mac/hive/.wt/lane-ui-residual/go_hive/go-hive/frontend

# The host shell exports NODE_ENV=production; vitest must run as test.
NODE_ENV=test ./node_modules/.bin/vitest run
# 52 files passed; 334 passed, 7 skipped

npm run build
```

The worktree had no `node_modules`; the build used the existing dependency tree
via a gitignored symlink to the main checkout's `node_modules` (no install, no
version change):

```sh
ln -s /Users/mac/hive/go_hive/go-hive/frontend/node_modules \
  /Users/mac/hive/.wt/lane-ui-residual/go_hive/go-hive/frontend/node_modules
```

## 2. Embedded binary

```sh
cd /Users/mac/hive/.wt/lane-ui-residual
./go_hive/scripts/embed_ui.sh
# stages frontend/dist -> internal/server/uiembed/dist and builds
# go_hive/go-hive/dist/hive-embed (-tags embed_ui)
```

## 3. Isolated server (no real home, no 8787)

```sh
BASE=/Users/mac/.hermes/profiles/omh-tui/cache/scratch/hive-ui-residual-20261203
mkdir -p "$BASE"
cp -R /Users/mac/.hermes/profiles/omh-tui/cache/scratch/hive-ui-llm-e2e-20261203/home \
  "$BASE/home"

HIVE_HOME="$BASE/home" \
  /Users/mac/hive/.wt/lane-ui-residual/go_hive/go-hive/dist/hive-embed \
  serve --host 127.0.0.1 --port 18951 --model deepseek-flash-1017 \
  > "$BASE/server.log" 2>&1

curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:18951/api/health
# 200
```

No LLM request was made. The copied home supplies an existing empty queen
session, `session_20261203_010300_40117fa9`.

## 4. Orca browser setup

```sh
orca tab create \
  --worktree path:/Users/mac/hive/.wt/lane-ui-residual \
  --url 'http://127.0.0.1:18951/#/queen/queen_growth?session=session_20261203_010300_40117fa9' \
  --json
# browserPageId: ae2474a4-44ce-4052-b7e5-251938f358de

P=ae2474a4-44ce-4052-b7e5-251938f358de

# The browser's navigator language is zh-CN; force the app locale to English
# so the date bug is still reproducible before the fix.
orca storage local set --key hive.locale --value en --page "$P" --json
orca reload --page "$P" --json

# Orca resets the viewport on reload/navigation. Set it AFTER the last reload.
orca viewport --width 1440 --height 900 --page "$P" --json
```

Dismiss the first-run tour once (it is stored in localStorage):

```sh
orca snapshot --page "$P" --json
orca click --element @e128 --page "$P" --json   # "Skip tour"
```

## 5. Capture

```sh
D=/Users/mac/hive/.wt/lane-ui-residual/go_hive/docs/e2e-assets/ui-residual-20261203

# Idle 1440: page load + 10s, Action Plan closed.
orca screenshot --page "$P" --format png --json
cp /var/folders/.../screenshot.png "$D/screenshots/01-queen-dm-en-1440.png"
orca console --page "$P" --limit 1000 --json > "$D/console-1440-idle.json"
orca network --page "$P" --limit 1000 --json > "$D/network-1440-idle.json"

# Empty-state panel (click via a fresh snapshot or by exact button text).
orca eval --page "$P" --expression \
  '(()=>{const b=[...document.querySelectorAll("button")].find(x=>x.textContent.trim()==="Action Plan");b?.click();return !!b})()' \
  --json
sleep 8
orca screenshot --page "$P" --format png --json
cp /var/folders/.../screenshot.png "$D/screenshots/02-action-plan-empty-state-1440.png"
orca console --page "$P" --limit 1000 --json > "$D/console-1440-action-plan.json"
orca network --page "$P" --limit 1000 --json > "$D/network-1440-action-plan.json"

# Narrow viewport. Close the 320px rail first, then resize.
orca eval --page "$P" --expression \
  '(()=>{const b=[...document.querySelectorAll("button")].find(x=>x.textContent.trim()==="Action Plan");b?.click();return !!b})()' \
  --json
orca viewport --width 390 --height 844 --page "$P" --json
sleep 3
orca eval --page "$P" --expression \
  'JSON.stringify({viewport:[innerWidth,innerHeight],lang:document.documentElement.lang,sidebarWidth:document.querySelector("aside")?.getBoundingClientRect().width,mainWidth:document.querySelector("main")?.getBoundingClientRect().width,hasChineseDate:/[0-9]+月[0-9]+日/.test(document.body.innerText),dates:[...new Set((document.body.innerText.match(/[A-Za-z]{3,9} [0-9]{1,2}, [0-9]{1,2}:[0-9]{2} [AP]M/g)||[]))]})' \
  --json > "$D/dom-390.json"
orca screenshot --page "$P" --format png --json
cp /var/folders/.../screenshot.png "$D/screenshots/03-queen-dm-en-390.png"
orca console --page "$P" --limit 1000 --json > "$D/console-390.json"
orca network --page "$P" --limit 1000 --json > "$D/network-390.json"
```

## 6. Counts

```sh
cd /Users/mac/hive/.wt/lane-ui-residual
uv run --no-project python \
  go_hive/docs/e2e-assets/ui-residual-20261203/collect_counts.py
```

Reads the prior run's `console.json`/`network.json` (before) and this
directory's raw captures (after), then writes `counts.json`.

## 7. Stop the isolated server

```sh
pkill -f 'hive-embed serve --host 127.0.0.1 --port 18951'
```

The 18951 process was started by the test harness; no real home or port 8787
was touched.
