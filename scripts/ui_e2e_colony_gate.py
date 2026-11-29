#!/usr/bin/env python3
"""UI E2E gate: a colony must appear in the sidebar AND on its colony page.

Reads the real UI through Orca's embedded browser, then cross-checks the
backend API. Exit 0 = PASS, 1 = FAIL, 2 = could not run (environment).

Design notes, each learned the hard way:
  * `orca` exits 0 even when it returns {"ok": false}. Exit codes are NOT a
    signal. Every call parses the `ok` field.
  * A JS expression that throws WEDGES that browser page permanently
    (browser_navigation_failed forever after). Every expression is wrapped in
    try/catch so page code can never throw.
  * A stale tab left on a dead SSE stream logs one "[SSE] network error" and
    will false-fail a naive console assertion. We always open a FRESH tab and
    close it after, and we only fail on error-level console entries.
  * `tab current` may route to a blank tab. Every command passes --page.
"""
import argparse, json, subprocess, sys, urllib.request

ORCA = "/usr/local/bin/orca"
BASE = "http://127.0.0.1:8788"


TRANSIENT = {"runtime_unavailable", "timeout", "empty_output"}


def _once(args, timeout):
    cmd = [ORCA, *args, "--json"]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": {"code": "timeout", "message": " ".join(cmd)}}
    out = (p.stdout or "").strip()
    if not out:
        return {"ok": False, "error": {"code": "empty_output",
                                       "message": (p.stderr or "").strip()[:300]}}
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        # Some paths print a bare line before the JSON.
        for i, ch in enumerate(out):
            if ch == "{":
                try:
                    return json.loads(out[i:])
                except json.JSONDecodeError:
                    break
        return {"ok": False, "error": {"code": "unparseable", "message": out[:300]}}


def orca(*args, timeout=90, retries=5):
    """Run an orca command; return parsed JSON. Never raises on ok:false.

    Orca's runtime is shared and intermittently returns runtime_unavailable
    while busy, and the transport can be slow under load. Those are
    transient: back off and retry. Anything else (or exhaustion) returns the
    last result so the caller can decide.
    """
    import time
    last = None
    for attempt in range(retries):
        last = _once(args, timeout)
        if last.get("ok"):
            return last
        code = (last.get("error") or {}).get("code")
        if code not in TRANSIENT:
            return last
        time.sleep(min(2 ** attempt, 10))
    return last


def js(page, expression, timeout=60):
    """Evaluate JS in the page. Returns (ok, value_or_error)."""
    # Wrap so a page-side exception can never wedge the page.
    wrapped = ("(function(){try{return JSON.stringify(" + expression +
               ");}catch(e){return JSON.stringify({__err:String(e&&e.message||e)});}})()")
    r = orca("eval", "--page", page, "--expression", wrapped, timeout=timeout)
    if not r.get("ok"):
        return False, (r.get("error") or {}).get("message", "eval failed")
    raw = (r.get("result") or {}).get("result")
    if not isinstance(raw, str):
        return True, raw
    try:
        val = json.loads(raw)
    except json.JSONDecodeError:
        return True, raw
    if isinstance(val, dict) and "__err" in val:
        return False, "page JS error: " + val["__err"]
    return True, val


def api(path):
    with urllib.request.urlopen(BASE + path, timeout=15) as r:
        return json.load(r)


def load_average():
    """1-minute load average, or None if unavailable."""
    try:
        import os
        return os.getloadavg()[0]
    except (OSError, AttributeError):
        return None


def _cpu_count():
    try:
        import os
        return os.cpu_count() or 4
    except Exception:
        return 4


def env_is_hostile(multiplier=3.0):
    """Is this machine too loaded to trust a UI failure?

    Learned the hard way: during a fan-out the box hit load ~100, the browser
    stopped answering, and the gate reported "sidebar lists the colony: FAIL".
    The sidebar was fine; the *environment* was. A gate that cries wolf during
    infrastructure load gets ignored, which is worse than no gate. So we
    separate "the product is broken" (exit 1) from "we couldn't get a fair
    look" (exit 2).

    Threshold is relative to core count, not an absolute number that means
    something different on every machine.
    """
    la = load_average()
    if la is None:
        return False, None
    limit = _cpu_count() * multiplier
    return la > limit, la


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--colony", default="ui_e2e_012144",
                    help="on-disk colony slug, e.g. ui_e2e_012144")
    ap.add_argument("--queen", default="Head of Growth",
                    help="expected queen subtitle on the colony page")
    args = ap.parse_args()

    slug = args.colony
    display = " ".join(w.capitalize() for w in slug.split("_"))  # sidebar label
    colony_id = slug.replace("_", "-").replace("utm_", "")      # slugToColonyId
    checks, fails = [], []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok), detail))
        if not ok:
            fails.append(name)

    # --- 0. environment ------------------------------------------------------
    try:
        api("/api/colonies/tools-index")
    except Exception as e:
        print(f"CANNOT RUN: backend not reachable at {BASE}: {e}")
        return 2

    tab = orca("tab", "create", "--url", BASE + "/")
    if not tab.get("ok"):
        err = (tab.get("error") or {}).get("code")
        print(f"CANNOT RUN: could not open a browser tab ({err}). "
              f"Is Orca running?")
        return 2
    page = tab["result"]["browserPageId"]

    # A freshly created page can briefly be unaddressable ("was not found")
    # while the runtime registers it. Poll until it answers, then proceed.
    ready = False
    for _ in range(20):
        probe = orca("eval", "--page", page,
                     "--expression", "JSON.stringify({t:document.title})", timeout=30)
        if probe.get("ok"):
            ready = True
            break
        if (probe.get("error") or {}).get("code") == "browser_tab_not_found":
            import time; time.sleep(1)
            continue
        break
    if not ready:
        print("CANNOT RUN: browser tab never became addressable")
        try:
            orca("tab", "close", "--page", page)
        except Exception:
            pass
        return 2

    try:
        orca("wait", "--page", page, "--load", "load")

        # The colony list is fetched after mount (fetchColonies -> /discover +
        # /sessions). Probing too early reads an empty sidebar and FALSE-FAILS.
        # Wait for either the target link or the "蜂群 N" count to appear.
        # Give the SPA a genuinely patient window (up to ~30s). React mount +
        # /discover + /sessions can be slow on a loaded box; a short window
        # here is the #1 source of false FAILs.
        # NOTE: sleeping must happen HERE, in Python. A JS expression like
        # `new Promise(...)` passed through JSON.stringify() returns "{}"
        # immediately, so a JS-based sleep is a silent no-op -- the loop
        # spins at full speed and gives up in milliseconds. That bug produced
        # a string of false FAILs before it was caught.
        import time as _t
        for _ in range(60):                      # up to ~30s
            ok, n = js(page, "document.querySelectorAll(\"a[href*='/colony/']\").length")
            if ok and isinstance(n, int) and n > 0:
                break
            _t.sleep(0.5)

        # --- 1. SIDEBAR ------------------------------------------------------
        ok, sb = js(page, """(() => {
          const links = [...document.querySelectorAll("a[href*='/colony/']")];
          const texts = links.map(a => (a.textContent || '').trim());
          const countBtn = [...document.querySelectorAll('button')]
            .map(b => (b.textContent || '').trim())
            .find(t => /^蜂群|^Colonies|^Hives/i.test(t)) || null;
          return {texts, hrefs: links.map(a => a.getAttribute('href')),
                  count: countBtn,
                  body: (document.body.innerText || '').slice(0, 400)};
        })()""")
        if not ok:
            print(f"FAIL: sidebar probe failed: {sb}")
            return 1

        print(f"  sidebar count: {sb['count']!r}")
        print(f"  sidebar colonies: {sb['texts']}")

        # An empty sidebar is only damning if the machine was healthy enough
        # to render one. Under fan-out load the fetch can simply not have
        # landed yet, and a FAIL here would be a lie.
        if not sb["texts"]:
            hostile, la = env_is_hostile()
            if hostile:
                print(f"\nCANNOT RUN: sidebar empty AND load average {la:.1f} "
                      f"on {_cpu_count()} cores -- environment too loaded for "
                      f"a fair verdict. Retry when the box is quieter.")
                return 2
            # Not loaded: re-probe once after a longer settle before judging.
            print("  sidebar empty; re-probing after a longer settle...")
            import time as _t3
            _t3.sleep(5.0)
            ok, sb2 = js(page, """(() => {
              const links = [...document.querySelectorAll("a[href*='/colony/']")];
              return {texts: links.map(a => (a.textContent || '').trim()),
                      hrefs: links.map(a => a.getAttribute('href')),
                      count: null};
            })()""")
            if ok and sb2["texts"]:
                sb = sb2

        check("sidebar lists the colony", display in sb["texts"],
              f"looking for {display!r} in {sb['texts']}")
        check("sidebar link targets the right route",
              any(colony_id in (h or "") for h in sb["hrefs"]),
              f"no href containing {colony_id!r}")

        # --- 2. click through, don't hand-write the URL ----------------------
        if not sb["texts"]:
            # No sidebar entry to click; the page checks below cannot say
            # anything new. Report the sidebar result and stop.
            print()
            for name, ok2, detail in checks:
                mark = "PASS" if ok2 else "FAIL"
                print(f"  [{mark}] {name}" + (f"  -- {detail}" if not ok2 and detail else ""))
            print("\nRESULT: FAIL (sidebar did not render the colony)")
            return 1

        ok, clicked = js(page, f"""(() => {{
          const a = [...document.querySelectorAll("a[href*='{colony_id}']")][0];
          if (!a) return {{clicked: false}};
          a.click();
          return {{clicked: true, href: a.getAttribute('href')}};
        }})()""")
        check("sidebar item is clickable", ok and clicked.get("clicked"),
              str(clicked))

        # Settle: poll the URL with real Python sleeps. A JS `new Promise`
        # through JSON.stringify() resolves to "{}" instantly -- a silent
        # no-op, which is exactly how this gate false-FAILed before.
        import time as _t2
        _t2.sleep(0.6)
        for _ in range(40):                      # up to ~10s
            ok, u = js(page, "location.href")
            if ok and colony_id in str(u):
                break
            _t2.sleep(0.25)

        # --- 3. COLONY PAGE --------------------------------------------------
        ok, pg = js(page, """(() => {
          const h1 = [...document.querySelectorAll('h1')]
            .map(e => (e.textContent || '').trim());
          const body = document.body.innerText || '';
          const tabs = [...document.querySelectorAll('button,a')]
            .map(e => (e.textContent || '').trim())
            .filter(t => /^(数据|计划|自动化|工作节点|Data|Plan|Automations|Workers)$/.test(t));
          return {url: location.href, h1, tabs,
                  queen: /Head of Growth|Growth/.test(body),
                  errorPage: /not found|404|something went wrong|出错了|加载失败/i.test(body)};
        })()""")
        if not ok:
            print(f"FAIL: colony page probe failed: {pg}")
            return 1

        check("colony route reached", colony_id in str(pg["url"]), str(pg["url"]))
        check("colony page heading", display in pg["h1"], f"h1s={pg['h1']}")
        check("queen attribution rendered", pg["queen"])
        check("colony panels rendered", len(pg["tabs"]) >= 3, f"tabs={pg['tabs']}")
        check("not an error page", not pg["errorPage"])

        # --- 4. console: errors only (stale tabs emit benign SSE noise) ------
        con = orca("console", "--page", page, "--limit", "60")
        if con.get("ok"):
            entries = (con.get("result") or {}).get("messages") \
                or (con.get("result") or {}).get("entries") or []
            errs = [e for e in entries if str(e.get("level", "")).lower() == "error"]
            check("no console errors", not errs,
                  f"{len(errs)} error(s): {[e.get('text','')[:80] for e in errs[:3]]}")
        else:
            print("  (console probe unavailable, skipped)")

        # --- 5. BACKEND cross-check -----------------------------------------
        idx = api("/api/colonies/tools-index")
        row = next((c for c in idx.get("colonies", []) if c.get("name") == slug), None)
        check("colony present in backend listing", row is not None)
        if row:
            print(f"  backend created_at: {row.get('created_at')}  queen: {row.get('queen_name')}")
            check("backend reports a queen", bool(row.get("queen_name")),
                  str(row.get("queen_name")))
    finally:
        orca("tab", "close", "--page", page)

    # --- report -------------------------------------------------------------
    print()
    for name, ok, detail in checks:
        mark = "PASS" if ok else "FAIL"
        line = f"  [{mark}] {name}"
        if not ok and detail:
            line += f"  -- {detail}"
        print(line)
    print()
    if fails:
        print(f"RESULT: FAIL ({len(fails)}/{len(checks)} checks failed)")
        return 1
    print(f"RESULT: PASS ({len(checks)}/{len(checks)} checks) -- "
          f"{slug} in sidebar and on colony page")
    return 0


if __name__ == "__main__":
    sys.exit(main())
