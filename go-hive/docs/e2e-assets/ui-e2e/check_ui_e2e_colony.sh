#!/usr/bin/env bash
# UI E2E gate: a colony must appear in the sidebar AND resolve correctly on its
# colony page -- verified through the live UI, not by reading source.
#
# Fails on: missing sidebar entry, raw-slug h1, missing queen subtitle,
#           missing panel tabs.
# Also runs a negative control so a green result can't be vacuous.
#
# Usage: check_ui_e2e_colony.sh <colony_slug> [route_id] [expected_display] [expected_queen]
set -uo pipefail
BASE="${HIVE_UI_BASE:-http://127.0.0.1:8788}"
CHROME="${CHROME_BIN:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
TIME_BUDGET="${TIME_BUDGET:-4000}"
SLUG="${1:?colony slug required}"
RID="${2:-$(printf '%s' "$SLUG" | tr '_' '-')}"
DISP="${3:-}"
QUEEN="${4:-}"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
FAIL=0
say(){ printf '%s %s\n' "$1" "$2"; }

# Pure-bash substring match. Deliberately NOT `printf | grep -q`: with
# `set -o pipefail`, grep exiting early on a match SIGPIPEs the writer and the
# pipeline reports failure -- which silently made earlier versions of this gate
# false-fail on large DOMs.
has(){ case "$1" in *"$2"*) return 0 ;; *) return 1 ;; esac; }

read_h1(){ printf '%s' "$1" | /usr/bin/python3 -c 'import re,sys;h=re.findall(r"<h1[^>]*>(.*?)</h1>",sys.stdin.read(),re.S);print(re.sub("<[^>]+>","",h[0]).strip() if h else "")'; }

# A fresh --user-data-dir guarantees a genuine cold load: no localStorage, no
# cached colonies list. This is the real user path (fresh tab, fresh profile).
dump(){ "$CHROME" --headless=new --disable-gpu --no-first-run \
  --no-default-browser-check --user-data-dir="$TMP/$1" \
  --virtual-time-budget="$2" --dump-dom "$BASE/#/$3" 2>/dev/null; }

# Metadata (queen subtitle, panel tabs) arrives via network fetches; under
# --virtual-time-budget those can lose the race with the virtual clock. Retry
# with a growing budget before believing an element is missing.
loaded(){ has "$1" '数据' && { [ -z "$QUEEN" ] || has "$1" "$QUEEN"; }; }
DOM="$(dump cold "$TIME_BUDGET" "colony/$RID")"
if ! loaded "$DOM"; then
  for b in $((TIME_BUDGET*3)) $((TIME_BUDGET*6)); do
    DOM="$(dump cold$b "$b" "colony/$RID")"; loaded "$DOM" && break
  done
fi
if [ -z "$DOM" ]; then say FAIL "no DOM returned (is the UI up at $BASE?)"; exit 2; fi

# 1. page resolved to a known colony (not the raw-slug fallback)
H1="$(read_h1 "$DOM")"
if [ -n "$DISP" ]; then
  has "$H1" "$DISP" && say PASS "colony page h1 = '$H1'" \
                    || { say FAIL "colony page h1 = '$H1' (expected '$DISP')"; FAIL=1; }
else
  [ "$H1" != "$RID" ] && say PASS "colony page h1 = '$H1' (not the raw slug)" \
                      || { say FAIL "colony page h1 is the raw slug '$RID' -- unresolved route"; FAIL=1; }
fi

# 2. queen subtitle resolved (proves colony metadata, not just the name)
if [ -n "$QUEEN" ]; then
  has "$DOM" "$QUEEN" && say PASS "queen subtitle = '$QUEEN'" \
                      || { say FAIL "queen subtitle '$QUEEN' missing"; FAIL=1; }
fi

# 3. panel tabs present
TABS=0; for t in 数据 计划 自动化 工作节点; do has "$DOM" "$t" && TABS=$((TABS+1)); done
[ "$TABS" -eq 4 ] && say PASS "panel tabs = 4/4" \
                  || { say FAIL "panel tabs = $TABS/4 (panel not bound to colony)"; FAIL=1; }

# 4. sidebar lists the colony
SB="$(dump sb 6000 "")"
LABEL="${DISP:-$SLUG}"
if has "$SB" "$LABEL" || has "$SB" "$SLUG"; then say PASS "sidebar lists '$LABEL'"
else say FAIL "sidebar does not list '$LABEL' / '$SLUG'"; FAIL=1; fi

# 5. negative control -- prove check #1 can actually fail
NH="$(read_h1 "$(dump neg "$TIME_BUDGET" 'colony/does-not-exist-xyz')")"
[ "$NH" = "does-not-exist-xyz" ] \
  && say PASS "negative control renders raw slug (assertion is live)" \
  || { say FAIL "negative control h1='$NH' -- assertions may be vacuous"; FAIL=1; }

echo
[ "$FAIL" -eq 0 ] && { echo "RESULT: PASS -- $SLUG"; exit 0; } || { echo "RESULT: FAIL -- $SLUG"; exit 1; }
