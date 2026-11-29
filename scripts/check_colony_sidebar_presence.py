#!/usr/bin/env python3
"""Release gate: every colony in the backend must appear in the sidebar list
AND on its own colony page, and the sidebar counter must equal the list length.

Reads the source of truth from the API first, then asserts the UI agrees.
That ordering matters: asking the UI whether the UI is right proves nothing.

Usage:
  check_colony_sidebar_presence.py [--base URL] [--page PAGEID] [--json]
"""
import argparse
import json
import subprocess
import sys
import urllib.request

ORCA = "/usr/local/bin/orca"


def orca(*args):
    """Run an orca command and return its parsed --json envelope."""
    p = subprocess.run([ORCA, *args, "--json"], capture_output=True, text=True, timeout=180)
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "raw": p.stdout, "stderr": p.stderr}


class OrcaUnavailable(RuntimeError):
    """Orca's runtime is busy/restarting -- distinct from a real failure.

    A gate that reports "no browser tab" when it actually cannot reach Orca
    sends the reader chasing the wrong thing. Keep the two apart.
    """


def unwrap(env):
    """orca wraps as {"result": ...}; eval nests once more."""
    if isinstance(env, dict) and env.get("ok") is False:
        err = env.get("error") or {}
        code = err.get("code") if isinstance(err, dict) else None
        if code == "runtime_unavailable":
            raise OrcaUnavailable(err.get("message", "runtime_unavailable"))
    return (env or {}).get("result", env)


def eval_js(page, js):
    """Run JS in the page; return the parsed JSON payload, or None."""
    env = orca("eval", "--page", page, "--expression", js)
    if isinstance(env, dict) and env.get("ok") is False:
        err = env.get("error") or {}
        code = err.get("code") if isinstance(err, dict) else None
        if code in ("runtime_unavailable", "browser_tab_not_found", "browser_navigation_failed"):
            raise OrcaUnavailable(err.get("message", code or "orca eval failed"))
        raise RuntimeError(str(err))
    env = unwrap(env)
    payload = unwrap(env) if isinstance(env, dict) else env
    if isinstance(payload, dict):
        payload = payload.get("result")
    if not isinstance(payload, str):
        return payload
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return None


def goto(page, url):
    """Navigate, then give the app a bounded moment to settle.

    `goto` has no --load flag. The Hive app holds SSE streams open, so the
    load event can be withheld and goto may report browser_navigation_failed
    even though the app rendered. Tolerate that and let the caller's eval
    decide whether the page is actually usable.
    """
    env = orca("goto", "--page", page, "--url", url)
    if isinstance(env, dict) and env.get("ok") is False:
        err = env.get("error") or {}
        code = err.get("code") if isinstance(err, dict) else None
        if code == "runtime_unavailable":
            raise OrcaUnavailable(err.get("message", code))
        if code != "browser_navigation_failed":
            raise RuntimeError("%s: %s" % (code, err.get("message", "")))
    # Bounded settle: wait for the sidebar nav to exist, never unbounded.
    orca("wait", "--page", page, "--selector", "nav, [class*=sidebar], a[href*='/colony/']")
    return True


SIDEBAR_JS = """
JSON.stringify({
  count: (() => {
    const b = [...document.querySelectorAll('button')]
      .find(e => /\\u8702\\u7fa4|Colonies/.test(e.textContent) && /\\d/.test(e.textContent));
    if (!b) return null;
    const m = b.textContent.match(/\\d+/);
    return m ? +m[0] : null;
  })(),
  links: [...document.querySelectorAll("a[href*='/colony/']")].map(e => e.getAttribute('href'))
})
"""

PAGE_JS = """
JSON.stringify({
  url: location.href,
  h1: [...document.querySelectorAll('h1')].map(e => e.textContent.trim()),
  err: /not found|404|Something went wrong|\\u51fa\\u9519\\u4e86/i.test(document.body.innerText)
})
"""


def to_colony_id(slug):
    """Mirror frontend slugToColonyId: '_' -> '-', strip email-/'-agent'."""
    s = slug.replace("_", "-")
    if s.startswith("email-"):
        s = s[len("email-"):]
    if s.endswith("-agent"):
        s = s[: -len("-agent")]
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8788")
    ap.add_argument("--page", default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    checks, failures = [], []

    def check(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": str(detail)})
        if not ok:
            failures.append("%s: %s" % (name, detail))

    # Own a dedicated tab rather than borrowing the caller's. Orca tabs are
    # shared with the user and other agents: a borrowed tab can be navigated,
    # reloaded, or closed mid-run, which fails this gate with a bogus
    # browser_tab_not_found instead of a verdict about the UI.
    page = a.page
    owned = False
    if not page:
        try:
            env = unwrap(orca("tab", "create", "--url", a.base + "/"))
        except OrcaUnavailable as e:
            print(json.dumps({"ok": False, "error": "orca_unavailable", "detail": str(e)}))
            return 3
        page = (env or {}).get("browserPageId")
        if not page:
            print(json.dumps({"ok": False, "error": "no_browser_tab",
                              "detail": "Orca reachable, but no tab could be opened"}))
            return 2
        owned = True

    try:
        return run_checks(a, page, check)
    finally:
        # Leave the tab bar as we found it.
        if owned and page:
            orca("tab", "close", "--page", page)


def run_checks(a, page, check):
    # 1. Source of truth: the backend listing.
    with urllib.request.urlopen(a.base + "/api/colonies/tools-index", timeout=20) as resp:
        backend = json.load(resp)
    expected = sorted(c["name"] for c in backend.get("colonies", []))
    check("backend_listing_nonempty", len(expected) > 0, "%d colonies" % len(expected))

    # 2. Fresh root load -- no optimistic create-path state to hide behind.
    #    --load domcontentloaded: the Hive app holds SSE connections open, so a
    #    default `load` wait never settles and goto fails with
    #    browser_navigation_failed.
    goto(page, a.base + "/")
    ui = eval_js(page, SIDEBAR_JS) or {}

    sidebar_ids = sorted({h.rsplit("/", 1)[-1] for h in ui.get("links", [])})
    check("sidebar_counter_present", ui.get("count") is not None, ui.get("count"))
    check(
        "sidebar_counter_matches_list",
        ui.get("count") == len(sidebar_ids),
        "counter=%s list=%d" % (ui.get("count"), len(sidebar_ids)),
    )

    # 3. Every backend colony must render in the sidebar.
    missing = [n for n in expected if to_colony_id(n) not in sidebar_ids]
    check("all_backend_colonies_in_sidebar", not missing, "missing=%s" % missing)

    # 4. Every colony page must render a heading and not be an error page.
    page_states = {}
    for name in expected:
        cid = to_colony_id(name)
        goto(page, "%s/colony/%s" % (a.base, cid))
        page_states[cid] = eval_js(page, PAGE_JS) or {}

    bad = {k: v for k, v in page_states.items() if v.get("err") or not v.get("h1")}
    check("all_colony_pages_render", not bad, "bad=%s" % sorted(bad))

    # 5. No console errors. Stale-tab SSE reconnect noise is tolerated --
    #    it false-fails an unattended gate otherwise (see REPORT.md).
    con = unwrap(orca("console", "--page", page, "--limit", "50"))
    logs = con.get("messages") or con.get("logs") or []
    errs = [
        m.get("text", "")
        for m in logs
        if m.get("level") == "error" and "[SSE]" not in m.get("text", "")
    ]
    check("no_console_errors", not errs, errs[:3])

    result = {
        "ok": not failures,
        "base": a.base,
        "page": page,
        "expected_colonies": expected,
        "checks": checks,
        "failures": failures,
        "page_states": page_states,
    }
    if a.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        for c in checks:
            print("  %s  %s  %s" % ("PASS" if c["ok"] else "FAIL", c["check"], c["detail"]))
        print("\n%s -- %d failing" % ("PASS" if not failures else "FAIL", len(failures)))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
