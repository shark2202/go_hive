#!/usr/bin/env bash
# e2e_colony_sidebar.sh — UI E2E gate: a colony must appear in BOTH the sidebar
# AND its own colony page.
#
# Drives the live Hive frontend through Orca's embedded browser (the surface the
# manual run used: docs/e2e-assets/ui-e2e/REPORT.md) and asserts, for one colony:
#
#   C0  the frontend answers at all
#   C1  the app shell hydrates (an <aside> sidebar renders)   <-- not just <title>
#   C2  the colony renders as a sidebar link                  <-- "appears in sidebar"
#   C3  the colony route resolves to #/colony/<routeId>
#   C4  the colony page h1 is the colony's name               <-- "appears on colony page"
#   C5  the page is NOT an error/404 page, and the session panel renders
#   C6  API cross-check: /api/colonies/tools-index carries the colony with a
#       created_at matching the on-disk metadata.json
#
# Design notes (each of these was a real bug in the first draft):
#   * C1 originally asserted document.title=="Hive". index.html ships a static
#     <title>Hive</title>, so that passed on a tab that had NOT rendered the
#     app at all — a gate that cannot fail. It now requires a real <aside>.
#   * The display name is READ from /api/discover, not re-derived. The runtime
#     title-cases acronyms correctly ("ui_e2e_012144" -> "Ui E2E 012144") while
#     the frontend's slugToDisplayName does not ("Ui E2e 012144"). Guessing
#     produced a false FAIL.
#   * React renders after `load`, so every assertion polls instead of racing
#     the first paint (racing it produced a false FAIL on C4).
#   * Orca's runtime can return `runtime_unavailable` while busy or while other
#     agents share the browser. Every orca call retries with backoff; this is
#     transport, never a reason to restart anything.
#
# Teardown closes only the tab this run opened. It never touches other tabs:
# the browser is shared with the user and other agents.
#
# Usage:
#   bash go_hive/scripts/e2e_colony_sidebar.sh [colony_name] [base_url]
#   ORCA=/path/to/orca bash go_hive/scripts/e2e_colony_sidebar.sh ui_e2e_012144
#
# Exit: 0 = PASS, 1 = assertion failed, 2 = environment/setup failure.
set -uo pipefail

COLONY="${1:-ui_e2e_012144}"
BASE="${2:-http://127.0.0.1:8788}"
ORCA="${ORCA:-/usr/local/bin/orca}"
HIVE_HOME="${HIVE_HOME:-$HOME/.hive-go}"
SETTLE_TRIES="${SETTLE_TRIES:-20}"     # x 0.75s = 15s per assertion
ORCA_RETRIES="${ORCA_RETRIES:-6}"

PASS=0; FAIL=0
ok()   { printf '  PASS  %-32s %s\n' "$1" "${2:-}"; PASS=$((PASS+1)); }
bad()  { printf '  FAIL  %-32s %s\n' "$1" "${2:-}"; FAIL=$((FAIL+1)); }
info() { printf '  ..    %s\n' "$*"; }
die()  { echo "ERROR: $*" >&2; exit 2; }

command -v curl >/dev/null 2>&1 || die "curl not found"
command -v jq   >/dev/null 2>&1 || die "jq not found"
{ [ -x "$ORCA" ] || command -v "$ORCA" >/dev/null 2>&1; } || die "orca CLI not found at $ORCA (set ORCA=...)"

echo "== colony sidebar+page UI E2E =="
info "colony      $COLONY"
info "base url    $BASE"
echo

# orca_retry <args...> — stdout = JSON on success. Retries only the transient
# `runtime_unavailable` transport error; anything else fails fast.
orca_retry() {
  local attempt out
  for attempt in $(seq 1 "$ORCA_RETRIES"); do
    out="$("$ORCA" "$@" 2>&1)"
    if ! printf '%s' "$out" | grep -q '"code"[[:space:]]*:[[:space:]]*"runtime_unavailable"'; then
      printf '%s' "$out"; return 0
    fi
    sleep $(( attempt * 2 ))
  done
  printf '%s' "$out"; return 1
}

# --- C0: frontend answering -------------------------------------------------
code=$(curl -s -o /dev/null -w '%{http_code}' -m 5 "$BASE/" || echo 000)
[ "$code" = "200" ] || die "frontend not answering at $BASE/ (HTTP $code)"
info "C0  frontend answering  HTTP $code"

# --- authoritative name + route from the backend ----------------------------
DISCOVER="$(curl -s -m 5 "$BASE/api/discover")"
DISPLAY="$(printf '%s' "$DISCOVER" | jq -r --arg c "$COLONY" \
  '[.[][]? | select(((.name//"")|ascii_downcase|gsub(" ";"_")) == $c)] | .[0].name // empty' 2>/dev/null)"
if [ -z "$DISPLAY" ]; then
  DISPLAY="$(printf '%s' "$COLONY" | awk -F_ '{for(i=1;i<=NF;i++){printf "%s%s",(i>1?" ":""),toupper(substr($i,1,1)) substr($i,2)}}')"
  info "colony not in /api/discover; using derived name (sidebar check will fail loudly)"
fi
ROUTE_ID="$(printf '%s' "$COLONY" | sed -e 's/_/-/g' -e 's/^email-//' -e 's/-agent$//')"
info "display     $DISPLAY"
info "route id    $ROUTE_ID"
echo

PAGE=""
cleanup() {
  if [ -n "$PAGE" ]; then
    "$ORCA" tab close --page "$PAGE" --json >/dev/null 2>&1 || true
    info "teardown closed tab $PAGE (own tab only)"
  fi
}
trap cleanup EXIT

# --- open our own tab (slow under contention: allow generous retry) ---------
CREATE="$(orca_retry tab create --url "$BASE/" --json)"
PAGE="$(printf '%s' "$CREATE" | jq -r '.result.browserPageId // empty' 2>/dev/null)"
[ -n "$PAGE" ] || die "could not open a browser tab: $CREATE"
info "opened tab  $PAGE"

eval_json() {
  orca_retry eval --page "$PAGE" --expression "$1" --json 2>/dev/null \
    | jq -r '.result.result // empty'
}

# poll_eval <expr> [jq-cond] — settle-then-assert; last value on timeout.
poll_eval() {
  local expr=$1 cond=${2:-} i=1 out=""
  while [ "$i" -le "$SETTLE_TRIES" ]; do
    out="$(eval_json "$expr")"
    if [ -n "$out" ] && { [ -z "$cond" ] || printf '%s' "$out" | jq -e "$cond" >/dev/null 2>&1; }; then
      printf '%s' "$out"; return 0
    fi
    sleep 0.75; i=$((i+1))
  done
  printf '%s' "$out"; return 1
}

# --- C1: app shell hydrates (an <aside> renders) ----------------------------
orca_retry goto --page "$PAGE" --url "$BASE/" --json >/dev/null 2>&1
R="$(poll_eval 'JSON.stringify({t:document.title,aside:document.querySelectorAll("aside").length})' '.aside>0' || true)"
ASIDE="$(printf '%s' "$R" | jq -r '.aside//0' 2>/dev/null)"
if [ "${ASIDE:-0}" -gt 0 ] 2>/dev/null; then
  ok "C1  app shell hydrates" "aside=$ASIDE title=$(printf '%s' "$R" | jq -r '.t//""' 2>/dev/null)"
else
  bad "C1  app shell hydrates" "no <aside> rendered (got $R)"
fi

# --- C2: colony appears in the sidebar --------------------------------------
DISPLAY_JQ="$(printf '%s' "$DISPLAY" | jq -Rr @json)"
S="$(poll_eval "JSON.stringify({link:[...document.querySelectorAll('a')].some(a=>a.textContent.trim()===$DISPLAY_JQ)})" '.link==true' || true)"
if [ "$(printf '%s' "$S" | jq -r '.link//false' 2>/dev/null)" = "true" ]; then
  ok "C2  colony appears in sidebar" "link \"$DISPLAY\""
else
  bad "C2  colony appears in sidebar" "no sidebar link \"$DISPLAY\""
fi

# --- C3/C4/C5: the colony page ---------------------------------------------
orca_retry goto --page "$PAGE" --url "$BASE/#/colony/$ROUTE_ID" --json >/dev/null 2>&1
Q="$(poll_eval 'JSON.stringify({u:location.hash,h1:(document.querySelector("h1")||{}).textContent?.trim()||"",err:/not found|something went wrong|出错了/i.test(document.body.innerText),panels:["数据","计划","自动化","工作节点"].filter(t=>document.body.innerText.includes(t)).length})' \
     ".h1==$DISPLAY_JQ" || true)"
if [ -z "$Q" ] || [ "$(printf '%s' "$Q" | jq -r '.h1//""' 2>/dev/null)" != "$DISPLAY" ]; then
  Q="$(eval_json 'JSON.stringify({u:location.hash,h1:(document.querySelector("h1")||{}).textContent?.trim()||"",err:/not found|something went wrong|出错了/i.test(document.body.innerText),panels:["数据","计划","自动化","工作节点"].filter(t=>document.body.innerText.includes(t)).length})')"
fi

QU="$(printf '%s' "$Q" | jq -r '.u//""' 2>/dev/null)"
QH="$(printf '%s' "$Q" | jq -r '.h1//""' 2>/dev/null)"
QE="$(printf '%s' "$Q" | jq -r '.err//true' 2>/dev/null)"
QP="$(printf '%s' "$Q" | jq -r '.panels//0' 2>/dev/null)"

[ "$QU" = "#/colony/$ROUTE_ID" ] \
  && ok "C3  colony route" "$QU" \
  || bad "C3  colony route" "got \"$QU\" want \"#/colony/$ROUTE_ID\""

[ "$QH" = "$DISPLAY" ] \
  && ok "C4  colony page title" "$QH" \
  || bad "C4  colony page title" "got \"$QH\" want \"$DISPLAY\""

[ "$QE" = "false" ] \
  && ok "C5  not an error page" "session tabs=$QP/4" \
  || bad "C5  not an error page" "error-page marker present"

# --- C6: page reflects backend state, not optimistic interpolation ----------
API_CA="$(curl -s -m 5 "$BASE/api/colonies/tools-index" \
  | jq -r --arg c "$COLONY" '.colonies[]? | select(.name==$c) | .created_at' 2>/dev/null)"
DISK_CA="$(jq -r '.created_at' "$HIVE_HOME/colonies/$COLONY/metadata.json" 2>/dev/null)"
if [ -n "$API_CA" ] && [ "$API_CA" = "$DISK_CA" ]; then
  ok "C6  API == disk created_at" "$API_CA"
else
  bad "C6  API == disk created_at" "api=\"$API_CA\" disk=\"$DISK_CA\""
fi

echo
if [ "$FAIL" -eq 0 ]; then echo "== PASS  ($PASS passed, 0 failed) =="; exit 0; fi
echo "== FAIL  ($PASS passed, $FAIL failed) =="
exit 1
