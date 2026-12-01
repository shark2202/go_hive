#!/usr/bin/env bash
# 每 6 小时治理重算调度器：00/06/12/18 点后触发 governance_recheck.py。
# 短睡眠避免宿主机 idle sleep 冻结整段 sleep。
set -u
REPO=/Users/mac/hive
STATE="$REPO/go_hive/dist/slots/governance.json"
LOG="$REPO/go_hive/dist/slots/governance.log"
mkdir -p "$(dirname "$STATE")"

bucket() { printf '%s-%02d' "$(date +%Y%m%d)" "$(( (10#$(date +%H)) / 6 * 6 ))"; }

last_bucket() {
  [ -f "$STATE" ] || { echo ""; return; }
  python3 - "$STATE" <<'PY'
import json,sys
try:
    at=json.load(open(sys.argv[1])).get("at","")
    print(at[:10].replace("-","") + "-" + f"{int(at[11:13])//6*6:02d}" if at else "")
except Exception:
    print("")
PY
}

while true; do
  h=$((10#$(date +%H))); m=$((10#$(date +%M)))
  if [ $((h % 6)) -eq 0 ] && [ "$m" -ge 5 ]; then
    b=$(bucket); last=$(last_bucket)
    if [ "$b" != "$last" ]; then
      echo "[gov $(date '+%F %T')] recheck $b (last=$last)" >>"$LOG"
      python3 "$REPO/go_hive/scripts/governance_recheck.py" >>"$LOG" 2>&1
      rc=$?
      if [ "$rc" = 0 ]; then
        # 重算产物（台账/目标/hmtl）必须随报告一起入库，否则 watchdog 会把
        # 每 6 小时一次的合法写入当成脏树告警。
        git -C "$REPO" add go_hive/GOVERNANCE_LEDGER.csv go_hive/docs/delivery-targets.json go_hive/docs/delivery-governance.html 2>/dev/null || true
        git -C "$REPO" commit -q -m "docs(governance): 6h recheck at $(date '+%F %H:%M')" >>"$LOG" 2>&1 || true
      fi
      echo "[gov $(date '+%F %T')] rc=$rc" >>"$LOG"
    fi
  fi
  sleep 15
done
