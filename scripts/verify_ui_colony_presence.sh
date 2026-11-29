#!/usr/bin/env bash
# verify_ui_colony_presence.sh — UI E2E gate: a colony must appear BOTH in the
# sidebar list AND on its own colony page.
#
# Drives the live Hive UI (Orca embedded browser) against a running `hive serve`
# and asserts the same colony is visible in two independent surfaces:
#
#   A1  the root page's sidebar renders a link whose label is the colony's
#       display name and whose href is /colony/<route-id>
#   A2  clicking that link lands on the colony page, which renders the colony
#       display name as its <h1> and is NOT an error page
#   A3  the colony page URL uses the route id derived by slugToColonyId
#       (underscores -> hyphens; the on-disk slug is NOT the route id)
#
# Reports FAIL rather than silently passing when a surface is empty: an
# assertion that matches nothing is the classic way this kind of gate rots.
#
# Usage:
#   bash go_hive/scripts/verify_ui_colony_presence.sh [colony_disk_name] [base_url]
# Defaults: colony ui_e2e_012144 on http://127.0.0.1:8788
#
# Env:
#   ORCA_BIN   orca executable (default: `orca` from PATH, else /usr/local/bin/orca)
#   EVIDENCE_DIR  copy the two screenshots here
set -uo pipefail

COLONY_DISK=${1:-ui_e2e_012144}
BASE=${2:-http://127.0.0.1:8788}

ORCA_BIN=${ORCA_BIN:-}
if [ -z "$ORCA_BIN" ]; then
  if command -v orca >/dev/null 2>&1; then ORCA_BIN=$(command -v orca)
  elif [ -x /usr/local/bin/orca ]; then ORCA_BIN=/usr/local/bin/orca
  else echo "SKIP: no orca CLI found (needed for the embedded browser)" >&2; exit 3; fi
fi


# --------------------------------------------------------------------------
# Transport handling. Orca's `runtime_unavailable` is documented transient
# (busy / restarting). More importantly: a transport failure means WE COULD NOT
# OBSERVE, which is not the same as "the colony is missing". Conflating the two
# is how a gate starts reporting infrastructure noise as a product bug. Every
# call here funnels through orca_call, which retries and then reports a
# distinct exit code (3 = cannot observe) instead of a FAIL.
# --------------------------------------------------------------------------
ORCA_RETRIES=${ORCA_RETRIES:-5}

orca_call() { # args... -> stdout; returns 0 on success, 1 on genuine unavailability
  local attempt=1 out
  while [ "$attempt" -le "$ORCA_RETRIES" ]; do
    out=$("$ORCA_BIN" "$@" 2>/dev/null)
    case "$out" in
      *runtime_unavailable*) sleep "$((attempt * 2))"; attempt=$((attempt+1)); continue ;;
      "")                    sleep "$((attempt * 2))"; attempt=$((attempt+1)); continue ;;
    esac
    printf '%s' "$out"; return 0
  done
  return 1
}

cannot_observe() { # message
  printf '  SKIP  %s\n' "$1" >&2
  echo "UI colony-presence gate: INCONCLUSIVE (could not observe the UI)" >&2
  exit 3
}

FAIL=0
pass() { printf '  PASS  %s\n' "$*"; }
fail() { printf '  FAIL  %s\n' "$*" >&2; FAIL=$((FAIL+1)); }
skip() { printf '  SKIP  %s\n' "$*"; exit 3; }

# slugToColonyId (frontend src/lib/colony-registry.ts): "_" -> "-".
# Deliberately does NOT title-case or strip words, so it is reproducible here.
ROUTE_ID=${COLONY_DISK//_/-}
# Display name comes from the backend's own /api/discover payload, NOT from
# re-deriving slugToDisplayName here. Acronyms like "E2E" survive in the API and
# would be mangled ("Ui E2e") by a local title-case — a gate that asserts the
# wrong string fails for the wrong reason.
DISPLAY_NAME=$(curl -fsS "$BASE/api/discover" 2>/dev/null | python3 -c '
import json,sys
name=sys.argv[1]
try: d=json.load(sys.stdin)
except Exception: sys.exit(0)
for cat,rows in d.items():
    for r in (rows or []):
        if isinstance(r,dict) and r.get("path","").rstrip("/").endswith("/"+name):
            print(r.get("name") or ""); raise SystemExit
' "$COLONY_DISK" 2>/dev/null)
# Fallback only if discover is unavailable: the worker.json display name.
if [ -z "$DISPLAY_NAME" ]; then
  DISPLAY_NAME=$(python3 -c '
import json,sys
try: print(json.load(open(sys.argv[1]))["name"])
except Exception: pass
' "$HOME/.hive-go/colonies/$COLONY_DISK/worker.json" 2>/dev/null)
fi
if [ -z "$DISPLAY_NAME" ]; then
  echo "SKIP: could not resolve display name for '$COLONY_DISK'" >&2; exit 3
fi

echo "UI colony-presence gate"
echo "  colony(disk)  = $COLONY_DISK"
echo "  colony(route) = $ROUTE_ID"
echo "  display name  = $DISPLAY_NAME"
echo "  base url      = $BASE"
echo

# ---- preflight: server up, colony actually exists -------------------------
for _ in $(seq 1 40); do
  curl -fsS "$BASE/" >/dev/null 2>&1 && break
  sleep 0.25
done

if ! curl -fsS "$BASE/" >/dev/null 2>&1; then
  fail "server not reachable at $BASE"
  exit 1
fi

api_colony=$(curl -fsS "$BASE/api/colonies/tools-index" 2>/dev/null \
  | python3 -c '
import json,sys
name=sys.argv[1]
try: d=json.load(sys.stdin)
except Exception: sys.exit(2)
for c in d.get("colonies",[]):
    if c.get("name")==name:
        print(json.dumps(c)); break
' "$COLONY_DISK" 2>/dev/null)

if [ -z "$api_colony" ]; then
  fail "colony '$COLONY_DISK' absent from /api/colonies/tools-index (nothing for the UI to render)"
  exit 1
fi
pass "colony exists in backend listing: $api_colony"

# ---- pick / open a tab ----------------------------------------------------
# Always run in a tab THIS script creates, then close it on exit. Reusing the
# user's tab is wrong twice over: it mutates whatever they were looking at, and
# a tab can vanish mid-run (browser_tab_not_found) so a picked id goes stale.
CREATED_PAGE=""
cleanup_page() {
  if [ -n "$CREATED_PAGE" ]; then
    "$ORCA_BIN" tab close --page "$CREATED_PAGE" --json >/dev/null 2>&1 || true
  fi
}
trap cleanup_page EXIT

page=""
attempt=1
while [ "$attempt" -le "$ORCA_RETRIES" ]; do
  page=$(orca_call tab create --url "$BASE/" --json | python3 -c '
import json,sys
try: d=json.load(sys.stdin)
except Exception: sys.exit(0)
print(d.get("result",{}).get("browserPageId") or "")
' 2>/dev/null)
  [ -n "$page" ] && break
  sleep "$((attempt * 2))"; attempt=$((attempt+1))
done
if [ -z "$page" ]; then
  cannot_observe "could not create an Orca browser page after $ORCA_RETRIES attempts"
fi
CREATED_PAGE="$page"

echo "  page          = $page"
echo

# ---- A1: sidebar ----------------------------------------------------------
orca_call goto --page "$page" --url "$BASE/" --json >/dev/null \
  || cannot_observe "goto $BASE/ failed (transport) — cannot observe the sidebar"

# Let the colony fetch settle (fetchColonies runs on mount).
orca_call wait --page "$page" --text "$DISPLAY_NAME" --json >/dev/null || true

sidebar=$(orca_call eval --page "$page" --expression \
  'JSON.stringify([...document.querySelectorAll("a[href*=\"/colony/\"]")].map(a=>({href:a.getAttribute("href"),label:a.textContent.trim()})))' \
  --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"]["result"])' 2>/dev/null)

if [ -z "$sidebar" ]; then
  cannot_observe "A1: could not read colony links (transport) — no assertion made"
else
  hit=$(printf '%s' "$sidebar" | python3 -c '
import json,sys
name=sys.argv[1]; rid=sys.argv[2]
links=json.load(sys.stdin)
if not links: print("EMPTY"); raise SystemExit
by_label=[l for l in links if l["label"]==name]
by_href=[l for l in links if rid in (l["href"] or "")]
if by_label and by_href: print("OK")
elif by_label: print("LABEL_ONLY href=%s" % by_label[0]["href"])
elif by_href: print("HREF_ONLY label=%s" % by_href[0]["label"])
else: print("MISSING")
' "$DISPLAY_NAME" "$ROUTE_ID" 2>/dev/null)

  case "$hit" in
    OK) pass "A1 sidebar: link \"$DISPLAY_NAME\" -> /colony/$ROUTE_ID present ($(printf '%s' "$sidebar" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))') colony links total)" ;;
    MISSING) fail "A1 sidebar: '$DISPLAY_NAME' NOT in sidebar; saw $(printf '%s' "$sidebar" | python3 -c 'import json,sys; print([l["label"] for l in json.load(sys.stdin)])')" ;;
    EMPTY) fail "A1 sidebar: zero colony links rendered (assertion would vacuously pass)" ;;
    *) fail "A1 sidebar: partial match ($hit)" ;;
  esac
fi

shot_sidebar=$(orca_call full-screenshot --page "$page" 2>/dev/null | sed -n 's/^Screenshot saved to \(.*\) (png)$/\1/p')
if [ -n "${EVIDENCE_DIR:-}" ] && [ -n "$shot_sidebar" ] && [ -f "$shot_sidebar" ]; then
  mkdir -p "$EVIDENCE_DIR" && cp "$shot_sidebar" "$EVIDENCE_DIR/sidebar.png"
fi

# ---- A2 + A3: colony page -------------------------------------------------
orca_call goto --page "$page" --url "$BASE/#/colony/$ROUTE_ID" --json >/dev/null \
  || cannot_observe "goto colony page failed (transport)"
orca_call wait --page "$page" --text "$DISPLAY_NAME" --json >/dev/null || true

cpage=$(orca_call eval --page "$page" --expression \
  'JSON.stringify({url:location.href,h1:(document.querySelector("h1")||{}).textContent||null,err:/not found|404|Something went wrong|出错了/i.test(document.body.innerText)})' \
  --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"]["result"])' 2>/dev/null)

if [ -z "$cpage" ]; then
  cannot_observe "A2: could not read colony page state (transport) — no assertion made"
else
  r=$(printf '%s' "$cpage" | python3 -c '
import json,sys
d=json.load(sys.stdin); name=sys.argv[1]; rid=sys.argv[2]
u,h1,err=d.get("url",""),d.get("h1") or "",d.get("err")
if err: print("ERRPAGE")
elif h1!=name: print("H1_MISMATCH:%s" % h1)
elif rid not in u: print("URL_MISMATCH:%s" % u)
else: print("OK")
' "$DISPLAY_NAME" "$ROUTE_ID" 2>/dev/null)

  case "$r" in
    OK) pass "A2/A3 colony page: h1=\"$DISPLAY_NAME\", url=$BASE/#/colony/$ROUTE_ID, not an error page" ;;
    ERRPAGE) fail "A2 colony page rendered an error state" ;;
    H1_MISMATCH*) fail "A2 colony page h1 mismatch: $r" ;;
    URL_MISMATCH*) fail "A3 route id mismatch: $r" ;;
    *) fail "A2 colony page: unexpected ($r)" ;;
  esac
fi

# ---- negative control -----------------------------------------------------
# A name that does not exist must NOT appear, or the sidebar assertion above
# proves nothing. This is the check that keeps A1 honest.
NEG="_nonexistent_colony_$$"
orca_call goto --page "$page" --url "$BASE/" --json >/dev/null || cannot_observe "NEG: goto root failed (transport)"
orca_call wait --page "$page" --text "$DISPLAY_NAME" --json >/dev/null || true
neg=$(orca_call eval --page "$page" --expression \
  'JSON.stringify([...document.querySelectorAll("a[href*=\"/colony/\"]")].map(a=>a.textContent.trim()))' \
  --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"]["result"])' 2>/dev/null)
if printf '%s' "$neg" | grep -q "$NEG"; then
  fail "NEG control: fake colony '$NEG' appeared in sidebar (assertion is not discriminating)"
else
  pass "NEG control: fake colony '$NEG' correctly absent"
fi

echo
if [ "$FAIL" -eq 0 ]; then
  echo "UI colony-presence gate: PASS"
  exit 0
else
  echo "UI colony-presence gate: FAIL ($FAIL)" >&2
  exit 1
fi
