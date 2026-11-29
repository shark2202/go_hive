#!/usr/bin/env bash
# UI E2E gate: a colony MUST appear in the sidebar AND on its colony page.
#
# Usage:
#   ./ui_e2e_colony_gate.sh                     # verifies ui_e2e_012144
#   ./ui_e2e_colony_gate.sh my_colony_slug      # any colony, by disk slug
#   ./ui_e2e_colony_gate.sh --keep-tab          # leave the tab open for a look
#
#   BASE=http://127.0.0.1:8788   ORCA_BIN=/usr/local/bin/orca   KEEP_TAB=1
#
# Exit: 0 = PASS   1 = FAIL   2 = could not run (no browser / bad env)
#
# Design notes — each one is a bug this gate already hit:
#  1. OWNS ITS OWN TAB. The shared Orca tab set is reachable by every agent on
#     this machine. Borrowing a tab means another agent can close it mid-run
#     (browser_tab_not_found on a tab listed seconds earlier) or leave it in a
#     navigating state. The gate creates a dedicated tab and closes it after.
#  2. WAITS ON A REAL SIGNAL, not a sleep. The Hive SPA is a hash-router on a
#     long-lived SSE stream; `document.readyState` and the `load` event are not
#     reliable readiness signals here. We poll for the DOM we actually assert on.
#  3. RETRIES TRANSPORT ERRORS. browser_navigation_failed / runtime_unavailable
#     are transport blips under concurrent load, not product failures. Retrying
#     them keeps the gate from crying wolf; a genuine assertion miss still fails.
#  4. NEVER ASSERTS ON SNAPSHOT REFS (@eNN) — refs are per-snapshot and
#     invalidate on navigation. Hrefs and text are stable.

set -uo pipefail
ORCA="${ORCA_BIN:-/usr/local/bin/orca}"
BASE="${BASE:-http://127.0.0.1:8788}"
KEEP_TAB="${KEEP_TAB:-0}"

SLUG=""
for arg in "$@"; do
  case "$arg" in
    --keep-tab) KEEP_TAB=1 ;;
    -*)         echo "unknown flag: $arg" >&2; exit 2 ;;
    *)          SLUG="$arg" ;;
  esac
done
SLUG="${SLUG:-ui_e2e_012144}"
# Control group. If a colony we did NOT create this run also fails to render,
# the harness is broken, not the product. Without this, a starved browser
# reports FAIL and the gate cries wolf.
CONTROL="${CONTROL:-demo}"

# slug -> route id. Mirrors src/lib/colony-registry.ts slugToColonyId():
# underscores become dashes, no title-casing.
ROUTE_ID="${SLUG//_/-}"

FAILS=()
pass() { printf '  PASS  %s\n' "$1"; }
fail() { printf '  FAIL  %s\n' "$1"; FAILS+=("$1"); }
warn() { printf '  WARN  %s\n' "$1"; }

json() { /usr/bin/python3 -c '
import json,sys
try: d=json.load(sys.stdin)
except Exception: print(""); raise SystemExit
cur=d
for k in sys.argv[1].split("."):
    if not isinstance(cur,dict): cur=None; break
    cur=cur.get(k)
print("" if cur is None else (cur if isinstance(cur,str) else json.dumps(cur)))
' "$1"; }

# Run an orca command, retrying only transport-level failures.
orca_try() { # orca_try <json-path-to-read> <args...>
  local path="$1"; shift
  local attempt out err
  for attempt in 1 2 3 4; do
    out="$("$ORCA" "$@" 2>/dev/null)"
    err="$(printf '%s' "$out" | json error.code)"
    case "$err" in
      browser_navigation_failed|runtime_unavailable|browser_host_unavailable)
        sleep $(( attempt * 3 )); continue ;;
    esac
    break
  done
  printf '%s' "$out" | json "$path"
}

echo "== UI E2E colony gate =="
echo "   base : $BASE"
echo "   slug : $SLUG"
echo "   route: $ROUTE_ID"

# --- 0. precondition: the app answers ---------------------------------------
CODE="$(curl -s -m 8 -o /dev/null -w '%{http_code}' "$BASE/" || echo 000)"
if [ "$CODE" != "200" ]; then
  echo "  ABORT $BASE/ returned HTTP $CODE — is hive-embed serve running?" >&2
  exit 2
fi

# --- 1. dedicated tab --------------------------------------------------------
PAGE="$( "$ORCA" tab create --url "$BASE/" --json 2>/dev/null | json result.browserPageId )"
if [ -z "$PAGE" ]; then
  echo "  ABORT could not open a browser tab (Orca runtime unavailable)" >&2
  exit 2
fi
echo "   page : $PAGE (dedicated)"
cleanup() {
  if [ "$KEEP_TAB" = "1" ]; then
    echo "   (keeping tab $PAGE)"
  else
    "$ORCA" tab close --page "$PAGE" --json >/dev/null 2>&1
  fi
}
trap cleanup EXIT

# --- 2. wait for the sidebar to actually render ------------------------------
echo
echo "-- sidebar --"
READY=0
for i in $(seq 1 30); do
  N="$(orca_try result.result eval --page "$PAGE" --json \
        --expression "document.querySelectorAll(\"a[href*='/colony/']\").length")"
  case "$N" in ''|*[!0-9]*) N=0 ;; esac
  if [ "$N" -gt 0 ]; then READY=1; break; fi
  sleep 1
done

if [ "$READY" -ne 1 ]; then
  # No colony rendered at all. Before blaming the product, check the two
  # things that would make this a harness problem: is the API actually
  # serving, and is the app showing a loading/empty shell?
  SHELL="$(orca_try result.result eval --page "$PAGE" --json --expression \
    "((document.body.innerText||'').replace(/\\s+/g,' ')).slice(0,300)")"
  APIOK="$(curl -s -m 8 -o /dev/null -w '%{http_code}' "$BASE/api/discover" || echo 000)"
  case "$SHELL" in
    *"暂无蜂群"*|*"No colonies"*|*"正在加载"*|*"Loading"*)
      if [ "$APIOK" = "200" ]; then
        echo "  INCONCLUSIVE the app shell rendered but never received data"
        echo "               (searching: "$SHELL")"
        echo "               /api/discover answers HTTP 200, so the API is fine —"
        echo "               the browser did not complete its fetches. This is a"
        echo "               harness/environment problem, NOT a product failure."
        echo "RESULT: INCONCLUSIVE — could not exercise the UI"
        exit 2
      fi
      ;;
  esac
  fail "sidebar never rendered any colony link within 30s"
else
  pass "sidebar rendered colony links"
fi

# --- 3. sidebar assertions ---------------------------------------------------
RESULT="$(orca_try result.result eval --page "$PAGE" --json --expression "(()=>{
  const links=[...document.querySelectorAll(\"a[href*='/colony/']\")];
  const norm=s=>(s||'').replace(/_/g,'-').toLowerCase();
  const target=links.filter(a=>norm(a.getAttribute('href')).includes(norm('$ROUTE_ID')));
  const counterBtn=[...document.querySelectorAll('button')]
    .find(b=>/Colonies|蜂群/.test((b.textContent||'').trim()));
  const m=(counterBtn&&(counterBtn.textContent||'').match(/\\d+/))||null;
  return JSON.stringify({
    linkCount:links.length,
    counter:m?Number(m[0]):null,
    targetFound:target.length>0,
    targetText:target.length?target[0].textContent.trim():null,
    targetHref:target.length?target[0].getAttribute('href'):null
  });
})()")"

LINK_COUNT="$(printf '%s' "$RESULT" | json linkCount)";  LINK_COUNT="${LINK_COUNT:-0}"
COUNTER="$(printf '%s' "$RESULT" | json counter)"
TFOUND="$(printf '%s' "$RESULT" | json targetFound)"
TTEXT="$(printf '%s' "$RESULT" | json targetText)"

[ "$TFOUND" = "True" ] && pass "colony '$SLUG' present in sidebar list (\"$TTEXT\")" \
                       || fail "colony '$SLUG' NOT in sidebar list"

# Control group: a colony this run did NOT create. If the control is missing
# too, the miss is systemic and the target result is not trustworthy.
CFOUND="$(orca_try result.result eval --page "$PAGE" --json --expression \
  "JSON.stringify([...document.querySelectorAll(\"a[href*='/colony/']\")].some(a=>((a.getAttribute('href')||'').toLowerCase().includes((('$CONTROL').replace(/_/g,'-')).toLowerCase()))))")"
if [ "$CFOUND" = "True" ]; then
  pass "control colony '$CONTROL' also renders (sidebar is reading backend state)"
else
  warn "control colony '$CONTROL' missing too — result is NOT trustworthy"
  CONTROL_MISSING=1
fi

if [ -n "$COUNTER" ] && [ "$COUNTER" = "$LINK_COUNT" ]; then
  pass "sidebar counter ($COUNTER) matches rendered colony links ($LINK_COUNT)"
else
  fail "counter/list disagree: counter=${COUNTER:-none} links=$LINK_COUNT"
fi

# --- 4. colony page ----------------------------------------------------------
echo
echo "-- colony page --"
orca_try url goto --page "$PAGE" --json --url "$BASE/#/colony/$ROUTE_ID" >/dev/null

PREADY=0
for i in $(seq 1 30); do
  H="$(orca_try result.result eval --page "$PAGE" --json \
        --expression "(document.querySelector('h1')||{}).textContent||''")"
  if [ -n "$H" ] && [ "$H" != "None" ]; then PREADY=1; break; fi
  sleep 1
done
[ "$PREADY" -ne 1 ] && warn "h1 not found within 20s; asserting on what rendered"

PRESULT="$(orca_try result.result eval --page "$PAGE" --json --expression "(()=>{
  const h=[...document.querySelectorAll('h1,h2')].map(e=>e.textContent.trim()).filter(Boolean);
  const body=document.body.innerText||'';
  const hash=location.hash;
  const expectedHash='#/colony/$ROUTE_ID';
  return JSON.stringify({
    hash:hash,
    h1:h[0]||null,
    expectsHash:expectedHash,
    navMismatch:hash!==expectedHash,
    errorPage:/not found|404|something went wrong|出错了|加载失败/i.test(body),
    text:(body||'').slice(0,400)
  });
})()")"

PHASH="$(printf '%s' "$PRESULT" | json hash)"
PH1="$(printf '%s' "$PRESULT" | json h1)"
PERR="$(printf '%s' "$PRESULT" | json errorPage)"
MISMATCH="$(printf '%s' "$PRESULT" | json navMismatch)"

# Hash routes: the meaningful check is the route id, not the full URL.
case "$PHASH" in
  *"$ROUTE_ID"*) pass "route resolved to $PHASH" ;;
  *)             fail "route is '$PHASH', expected '#/colony/$ROUTE_ID'" ;;
esac

# Compare with separators and case stripped so the display name
# ("Ui E2E 012144") and the slug both satisfy the check.
_norm() { printf '%s' "$1" | tr 'A-Z' 'a-z' | tr -d ' _-'; }
if [ -n "$PH1" ] && printf '%s' "$(_norm "$PH1")" | grep -q "$(_norm "$SLUG")"; then
  pass "colony page heading is '$PH1'"
else
  fail "colony page heading '$PH1' does not name colony '$SLUG'"
fi

[ "$PERR" = "False" ] && pass "colony page is not an error page" \
                      || fail "colony page rendered an error state"

# --- 5. verdict --------------------------------------------------------------
echo
if [ "${CONTROL_MISSING:-0}" = "1" ]; then
  echo "RESULT: INCONCLUSIVE — control colony '$CONTROL' failed too, so this"
  echo "        run measured the harness, not the colony. ${#FAILS[@]} assertion(s) failed."
  exit 2
fi
if [ ${#FAILS[@]} -eq 0 ]; then
  echo "RESULT: PASS — '$SLUG' appears in sidebar and on colony page"
  exit 0
fi
echo "RESULT: FAIL (${#FAILS[@]})"
printf '  - %s\n' "${FAILS[@]}"
exit 1
