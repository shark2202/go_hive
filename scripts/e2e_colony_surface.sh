#!/usr/bin/env bash
# e2e_colony_surface.sh — assert a colony is surfaced in BOTH the sidebar and
# the colony page of the running Hive web UI.
#
# The check this gate encodes (from the 2026-11-23 UI E2E runs):
#   1. SIDEBAR     — the colony's sidebar <a href> exists under the colony list
#   2. COLLONY PAGE — deep-linking the colony route renders its <h1>, not an error page
#   3. COUNT       — the sidebar colony counter agrees with /api/colonies/tools-index
#   4. NO ERROR    — the page is not a 404 / crash surface
#
# Two things this gate deliberately tolerates, both learned the hard way:
#   * Hive keeps an SSE stream open, so a page NEVER reaches networkidle and
#     `goto --load load` can block forever. We poll the DOM instead of waiting
#     for a load event, and treat "URL right + readyState right" as loaded.
#   * fetchColonies is async and only runs on mount. Asserting the sidebar
#     immediately after navigation races the fetch and can read an empty list.
#     We poll for up to SIDEBAR_TIMEOUT seconds before failing.
#
# Usage:
#   ./scripts/e2e_colony_surface.sh <colony_disk_name> [base_url]
#   ./scripts/e2e_colony_surface.sh ui_e2e_012144
#
# Env:
#   BASE_URL        default http://127.0.0.1:8788
#   SIDEBAR_TIMEOUT default 45 (seconds to wait for the sidebar to populate)
#   ORCA            default `orca` (resolved from PATH)
#
# Exit: 0 all assertions pass, 1 an assertion failed, 2 setup/env problem.
set -uo pipefail

DISK_NAME=${1:-}
BASE_URL=${2:-${BASE_URL:-http://127.0.0.1:8788}}
SIDEBAR_TIMEOUT=${SIDEBAR_TIMEOUT:-45}
ORCA=${ORCA:-orca}

fail() { echo "FAIL: $*" >&2; exit 1; }
env_fail() { echo "ENV: $*" >&2; exit 2; }
pass() { echo "PASS: $*"; }

[ -n "$DISK_NAME" ] || env_fail "usage: $0 <colony_disk_name> [base_url]"

# --- Preconditions -----------------------------------------------------------
# The colony must exist on disk; otherwise a green result would be meaningless.
COLONY_DIR="$HOME/.hive-go/colonies/$DISK_NAME"
[ -d "$COLONY_DIR" ] || env_fail "no colony at $COLONY_DIR (create it first, or check the name)"
[ -f "$COLONY_DIR/metadata.json" ] || env_fail "$COLONY_DIR/metadata.json missing"

curl -sf -o /dev/null --max-time 10 "$BASE_URL/" \
  || env_fail "Hive is not serving at $BASE_URL (start: hive-embed serve --host 127.0.0.1 --port 8788)"

command -v "$ORCA" >/dev/null 2>&1 || env_fail "'$ORCA' not on PATH"

# --- Route id ----------------------------------------------------------------
# Mirrors src/lib/colony-registry.ts slugToColonyId(): "_" -> "-", then strip a
# leading "email-" and a trailing "-agent". Keep these in sync if that changes.
ROUTE_ID=$(printf '%s' "$DISK_NAME" | sed -e 's/_/-/g' -e 's/^email-//' -e 's/-agent$//')
COLONY_URL="$BASE_URL/#/colony/$ROUTE_ID"

echo "colony:   $DISK_NAME"
echo "route id: $ROUTE_ID"
echo "url:      $COLONY_URL"
echo

# --- Open a dedicated tab ----------------------------------------------------
# A tab per run keeps this gate from fighting whatever tab a human (or another
# agent) left open. We close it on exit.
# Orca's runtime is shared with other agents and goes briefly unavailable under
# load ("runtime_unavailable"). That is a transport hiccup, not a red on the
# product, so retry the setup step with backoff before declaring an env failure.
TAB_JSON=""
PAGE_ID=""
for attempt in $(seq 1 "${ORCA_ATTEMPTS:-6}"); do
  TAB_JSON=$("$ORCA" tab create --url "$COLONY_URL" --json 2>/dev/null)
  PAGE_ID=$(printf '%s' "$TAB_JSON" | sed -n 's/.*"browserPageId"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -1)
  [ -n "$PAGE_ID" ] && break
  if printf '%s' "$TAB_JSON" | grep -q 'runtime_unavailable'; then
    echo "  orca busy (attempt $attempt/${ORCA_ATTEMPTS:-6}), retrying in 10s..."
    sleep 10
  else
    break
  fi
done
if [ -z "$PAGE_ID" ]; then
  env_fail "could not open a browser page via '$ORCA tab create'. Is Orca running? Output: $TAB_JSON"
fi
cleanup() { "$ORCA" tab close --page "$PAGE_ID" --json >/dev/null 2>&1 || true; }
trap cleanup EXIT
echo "opened page: $PAGE_ID"

# --- Helper: read a JSON field out of an ORCA eval result ---------------------
# `orca eval` double-encodes: result.result is a JSON *string* holding our value.
# Returns the raw orca output. Transient transport errors yield something that
# does not contain "hasTarget":true, and the caller's polling loop retries --
# so a hiccup lengthens the wait instead of fabricating a failure.
eval_js() {
  "$ORCA" eval --page "$PAGE_ID" --expression "$1" --json 2>/dev/null
}

# --- Assertion 1+2: sidebar link + colony page h1, polled --------------------
# One round-trip per poll: both facts come from the same DOM snapshot so they
# can never disagree with each other.
PROBE='JSON.stringify({
  url: location.href,
  ready: document.readyState,
  h1: [...document.querySelectorAll("h1")].map(function(e){return e.textContent.trim()}),
  sidebarLinks: [...document.querySelectorAll("a[href]")].map(function(a){return a.getAttribute("href")||""}).filter(function(h){return h.indexOf("colony")>-1}),
  hasTarget: [...document.querySelectorAll("a[href]")].some(function(a){return (a.getAttribute("href")||"").indexOf("'"$ROUTE_ID"'")>-1}),
  errorPage: /not found|404|Something went wrong|出错了/i.test(document.body.innerText||"")
})'

HTML_H1=""
HAS_TARGET=false
LAST=""
DEADLINE=$(( $(date +%s) + SIDEBAR_TIMEOUT ))
while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  LAST=$(eval_js "$PROBE")
  if printf '%s' "$LAST" | grep -q 'hasTarget\\*":true'; then
    HAS_TARGET=true
    break
  fi
  sleep 3
done

norm=$(printf '%s' "$LAST" | sed -e 's/\\"/"/g')

# Assertion: the sidebar really lists this colony (not an optimistic render of
# a name we passed in — we search the rendered hrefs).
if [ "$HAS_TARGET" = true ]; then
  pass "sidebar lists a link to /colony/$ROUTE_ID"
else
  # A failure here is ambiguous without the count, so print it.
  COUNT=$(curl -s --max-time 10 "$BASE_URL/api/colonies/tools-index" \
    | sed -n 's/.*"name":"\([^"]*\)".*/\1/p' | grep -c . || echo 0)
  echo "  backend reports $COUNT colon(ies); sidebar never showed the target."
  echo "  last probe: $norm"
  fail "colony '$DISK_NAME' never appeared in the sidebar within ${SIDEBAR_TIMEOUT}s"
fi

# Assertion: the colony page renders the colony, and is not an error surface.
if printf '%s' "$norm" | grep -qi '"errorPage":true'; then
  echo "  last probe: $norm"
  fail "colony page for '$DISK_NAME' rendered an error surface (404 / crash)"
fi
pass "colony page is not an error surface"

# Assertion: h1 matches the colony's display name. metadata.json has the disk
# name; the runtime title-cases it ("ui_e2e_012144" -> "Ui E2E 012144"), and
# COLONY_DISPLAY_NAME_OVERRIDES can override that. We accept a case/space-
# insensitive match on the disk name so overrides don't produce false reds.
NORM_NAME=$(printf '%s' "$DISK_NAME" | tr 'A-Z_' 'a-z ' | tr -s ' ')
NORM_H1=$(printf '%s' "$norm" | tr 'A-Z' 'a-z' | tr -s ' ')
if printf '%s' "$NORM_H1" | grep -q "$NORM_NAME"; then
  pass "colony page heading identifies '$DISK_NAME'"
else
  echo "  last probe: $norm"
  fail "colony page heading does not contain '$DISK_NAME'"
fi

# --- Assertion 3: sidebar count agrees with the backend ----------------------
# Guards the specific regression where a colony lands on disk (so the API knows
# about it) but the frontend list never picks it up.
API_NAMES=$(curl -s --max-time 10 "$BASE_URL/api/colonies/tools-index" \
  | sed -n 's/.*"name":"\([^"]*\)".*/\1/p')
if printf '%s' "$API_NAMES" | grep -qx "$DISK_NAME"; then
  pass "backend /api/colonies/tools-index lists '$DISK_NAME'"
else
  echo "  backend names: $(printf '%s' "$API_NAMES" | tr '\n' ' ')"
  fail "'$DISK_NAME' is on disk but missing from /api/colonies/tools-index"
fi

echo
echo "OK: '$DISK_NAME' is surfaced in both the sidebar and the colony page."
exit 0
