#!/usr/bin/env bash
# 每个成功 slot 自动发布 mirror：cadence.last_slot 变化且 status=ok 时，
# 以当前 HEAD 发布，成功后把 slot 记入 publish.json；失败每分钟重试。
# 与 release_slot.sh 解耦，避免发布网络问题影响 slot 构建。
set -u

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
GO_ROOT="$REPO/go_hive"
CADENCE="$GO_ROOT/dist/slots/cadence.json"
STATE="$GO_ROOT/dist/slots/publish.json"
LOG="$GO_ROOT/dist/slots/publish.log"
mkdir -p "$(dirname "$STATE")"
[ -f "$STATE" ] || printf '{"published_slot":"20261201-22"}\n' > "$STATE"

notify() {
  command -v osascript >/dev/null 2>&1 || return 0
  osascript -e "display notification \"${2//\"/\\\"}\" with title \"${1//\"/\\\"}\"" >/dev/null 2>&1 || true
}

while true; do
  if [ -f "$CADENCE" ]; then
    slot=""; status=""
    read -r slot status < <(python3 - "$CADENCE" <<'PY'
import json,sys
try:
    d=json.load(open(sys.argv[1])); print(d.get("last_slot",""), d.get("last_status",""))
except Exception:
    print("", "")
PY
)
    published=""
    [ -f "$STATE" ] && published=$(python3 - "$STATE" <<'PY'
import json,sys
try:
    print(json.load(open(sys.argv[1])).get("published_slot",""))
except Exception:
    print("")
PY
)
    if [ -n "$slot" ] && [ "$status" = "ok" ] && [ "$slot" != "$published" ]; then
      head=$(git -C "$REPO" rev-parse --short HEAD)
      echo "[publish $(date '+%F %T')] slot=$slot head=$head (last=$published)" >>"$LOG"
      if bash "$GO_ROOT/scripts/publish_go_hive.sh" "$head" >>"$LOG" 2>&1; then
        python3 - "$STATE" "$slot" "$head" <<'PY'
import json,sys,time
json.dump({"published_slot":sys.argv[2],"head":sys.argv[3],
           "at":time.strftime("%Y-%m-%d %H:%M:%S")}, open(sys.argv[1],"w"))
PY
        notify "Hive mirror 已发布" "$slot · $head"
        echo "[publish $(date '+%F %T')] ok $slot" >>"$LOG"
      else
        notify "Hive mirror 发布失败" "$slot · 见 dist/slots/publish.log"
        echo "[publish $(date '+%F %T')] failed $slot (will retry)" >>"$LOG"
      fi
    fi
  fi
  sleep 60
done
