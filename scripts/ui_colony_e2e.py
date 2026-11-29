#!/usr/bin/env python3
"""Hive UI colony-surface gate - a colony must surface BOTH in the sidebar AND on
its own colony page, driven through the real SPA in a real browser.

CONSOLIDATION
-------------
A prior session left nine near-duplicate gate scripts in
docs/e2e-assets/ui-e2e/ (several independent implementations plus root-level
copies, several Orca-driven and several Playwright-driven). The Queen decided the
convergence: keep the Playwright `channel="chrome"` approach, retire the rest to
docs/e2e-assets/ui-e2e/archive-duplicates/. This file is the single surviving
gate; its reference implementation was
docs/e2e-assets/ui-e2e/harness/verify_colony_ui.py, and it lives here because
this is where the sibling lane script scripts/journey_e2e.py lives.

Why Playwright `channel="chrome"`:
  * headless, no browser download (`playwright install` is never needed);
  * no Orca dependency - an editor app being busy cannot turn a broken feature
    and a broken rig into the same red;
  * no `hive-browser` / Hive Browser Bridge extension, which is NOT installed on
    this machine and would fail for reasons unrelated to the code under test.

HARDENING - the negative-control discriminator
---------------------------------------------
The reference harness asserted "h1 exists && not an error page". The report's
empirical finding is that this is a FALSE POSITIVE risk: a NON-EXISTENT colony id
ALSO renders a page that looks normal - it has an <h1>, an empty chat area, and
NO error text. In that case the <h1> is the raw URL route id echoed back by the
router fallback, not a backend name. Measured on the live serve:

    real ui-e2e-012144         -> <h1> "Ui E2E 012144"
    fake does-not-exist-777777 -> <h1> "does-not-exist-777777"   (raw URL echo)

So "the heading is not merely the route id" is the discriminator that proves the
name came from the backend rather than from a router fallback. This gate asserts
it explicitly, together with sidebar membership, which no router fallback can
satisfy.

ASSERTIONS (all must pass)
--------------------------
  1. sidebar: a <a href> containing the colony route id is present in the DOM
  2. sidebar: the colony's display name is visible in the nav rail
              (scoped to the rail; checked against /api/discover so it is a
               UI-vs-API cross-check, not an echo of this script's expectation)
  3. route:   page.url contains the colony route id
  4. colony page: the h1 names the colony (carries the timestamp suffix)
  5. colony page: the h1 is NOT an echo of the raw route id  <- THE DISCRIMINATOR
  6. colony page: not an error surface (404 / "页面不存在" / 加载失败, scanned on
              the page chrome with authored chat text excluded - a message body
              legitimately quoting "not found" must not fail the gate)
  7. colony page: colony panel chrome rendered (数据/计划/自动化/工作节点 or the
              English equivalents), scoped to panel chrome, not chat text
  8. no console errors / pageerrors (narrow benign-noise allowlist)

Route-id derivation
-------------------
Mirrors the frontend src/lib/colony-registry.ts::slugToColonyId exactly, which
applies three rewrites to the on-disk slug, in order:

    "_" -> "-", then strip a leading "email-", then strip a trailing "-agent".

It does NOT title-case and does NOT strip other words. Kept in lockstep on
purpose: the route id is the contract every sidebar assertion keys on, so if
that mapping drifts the gate must fail loudly rather than silently accept a
different id. (An earlier revision implemented only the first rewrite and
false-RED `newsletter_agent` -- see slug_to_colony_id's docstring.)

Exit codes (three-valued, so a broken rig never reads as a broken feature):
    0 = every assertion passed
    1 = an assertion failed (the product is broken)
    2 = preflight / harness error (serve unreachable, colony not on disk,
        playwright missing, browser failed to launch, navigation failed)

Usage:
    scripts/ui_colony_e2e.py ui_e2e_012144
    scripts/ui_colony_e2e.py ui_e2e_012144 --base http://127.0.0.1:8788
    scripts/ui_colony_e2e.py does_not_exist_777777 --allow-missing-colony
                                        # negative control: MUST exit 1
    scripts/ui_colony_e2e.py ui_e2e_012144 --json --json-out /tmp/colony.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

EXIT_PASS = 0
EXIT_FAILED = 1
EXIT_ENVIRONMENT_ERROR = 2

SCHEMA = "hive.ui_colony_e2e.v1"

DEFAULT_BASE = os.environ.get("HIVE_BASE", "http://127.0.0.1:8788")
COLONIES_ROOT = Path(os.path.expanduser("~/.hive-go/colonies"))

# Navigation budget. The live serve can be degraded (e.g. /api/sessions/live is
# slow), so navigation is deliberately generous (>=45s); the sidebar list itself
# loads fast and is awaited on a selector rather than sampled after a bare sleep.
NAV_TIMEOUT_MS = 60000
WAIT_TIMEOUT_MS = 30000
SETTLE_S = 2.5

# Text that means we landed on an error surface, not a colony.
ERROR_PAGE_RE = re.compile(
    r"not found|404|something went wrong|页面不存在|出错了|加载失败|无法加载", re.I)

# The colony panel's chrome. If the colony failed to resolve, this collapses and
# the requirement ("appears on its colony page") is not actually met.
PANEL_MARKERS = ["数据", "计划", "自动化", "工作节点",
                 "Data", "Plan", "Automations", "Workers"]

# Console noise that is benign infrastructure chatter, not a product failure.
# Kept deliberately narrow: anything not matched here fails assertion 8.
BENIGN_CONSOLE_RE = re.compile(
    r"(net::ERR_ABORTED.*(sessions/live|event-stream)|favicon\.ico)", re.I)

# JS helpers. The three below are deliberately scoped queries rather than
# body-wide text scans, because chat message text is user-authored and may
# legitimately contain any substring at all (including "not found" and "Data").
#
# Inner text of the sidebar nav rail: the <aside> that actually holds colony
# links, falling back to the first <aside>.
JS_NAV_TEXT = """
() => {
  const asides = [...document.querySelectorAll('aside')];
  const nav = asides.find(a => a.querySelector("a[href*='/colony/']")) || asides[0];
  return nav ? (nav.innerText || '') : '';
}
"""

# Text of the colony panel chrome: the <aside>s OTHER than the nav rail, plus
# every <button> label (the panel tabs are buttons).
# Colony links as {href: label}, so a name assertion can be scoped to the
# link for the route under test rather than the whole rail.
JS_COLONY_LINKS = """
() => {
  const out = {};
  document.querySelectorAll("a[href*='/colony/']").forEach(a => {
    out[a.getAttribute('href')] = (a.innerText || '').trim();
  });
  return out;
}
"""

JS_PANEL_TEXT = """
() => {
  const asides = [...document.querySelectorAll('aside')];
  const nav = asides.find(a => a.querySelector("a[href*='/colony/']")) || asides[0];
  const parts = asides.filter(a => a !== nav).map(a => a.innerText || '');
  parts.push(...[...document.querySelectorAll('button')].map(b => b.innerText || ''));
  return parts.join(String.fromCharCode(10));
}
"""

# Page text with authored content stripped: conversation markdown, tables,
# pre/code and form fields are removed before scanning for error strings.
JS_CLEAN_TEXT = """
() => {
  const c = document.body.cloneNode(true);
  c.querySelectorAll('.hive-md, table, pre, code, textarea, input, [contenteditable="true"]')
   .forEach(e => e.remove());
  return c.innerText || '';
}
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def slug_to_colony_id(slug: str) -> str:
    """Mirror of frontend src/lib/colony-registry.ts::slugToColonyId.

    The frontend does THREE rewrites, in this order:

        slug.replace(/_/g, "-")
            .replace(/^email-/, "")
            .replace(/-agent$/, "")

    An earlier revision of this gate implemented only the first and documented
    "only '_' -> '-'". That was wrong, and it made the gate false-RED every
    colony whose name hits the other two rules -- reproduced live on
    `newsletter_agent`: the sidebar renders `#/colony/newsletter`, the gate
    hunted for `newsletter-agent`, found nothing, and reported a healthy colony
    as broken. Six colonies on disk diverge under the two mappings
    (collide_agent, email_newsletter_agent, email_probe, newsletter_agent,
    sweep_zz_agent, ui_e2e_ghost_agent).

    Keep this byte-for-byte equivalent to the TypeScript, in the same order:
    the route id is the contract every sidebar assertion keys on.
    """
    colony_id = slug.replace("_", "-")
    if colony_id.startswith("email-"):
        colony_id = colony_id[len("email-"):]
    if colony_id.endswith("-agent"):
        colony_id = colony_id[: -len("-agent")]
    return colony_id


class Checks:
    """Ordered assertion ledger. Every assertion lands here, pass or fail."""

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, name: str, ok: bool, detail: str = "") -> bool:
        self.rows.append({"name": name, "ok": bool(ok), "detail": detail})
        return bool(ok)

    @property
    def failures(self) -> list[str]:
        return ["%s - %s" % (r["name"], r["detail"])
                for r in self.rows if not r["ok"]]

    def passed(self) -> int:
        return sum(1 for r in self.rows if r["ok"])


class Harness(Exception):
    """The rig is broken (serve / browser / playwright), not the feature."""


def backend_display_name(base: str, colony_disk: str) -> tuple:
    """The label the sidebar should render, from the same API the UI reads.

    Cross-checking against /api/discover (rather than a locally title-cased
    guess) is what makes the sidebar-name assertion a UI-vs-API check instead of
    an echo of the gate's own expectation. Returns (name_or_None, note).
    """
    try:
        with urllib.request.urlopen(base + "/api/discover", timeout=10) as r:
            payload = json.load(r)
    except Exception as e:
        return None, "cannot read %s/api/discover (%s)" % (base, e)
    if not isinstance(payload, dict):
        return None, "unexpected /api/discover shape: %s" % type(payload).__name__
    target = "/colonies/" + colony_disk
    for items in payload.values():
        if not isinstance(items, list):
            continue
        for c in items:
            if not isinstance(c, dict):
                continue
            if (c.get("path") or "").rstrip("/").endswith(target):
                name = c.get("name") or ""
                if name:
                    return name, ""
    return None, "colony not listed in /api/discover"


def preflight(colony_disk: str, base: str, allow_missing_colony: bool) -> list:
    """Fail fast, with a plain message, before any browser is launched.

    (i)  something must answer at base/ - otherwise the gate is meaningless;
    (ii) the colony must exist under ~/.hive-go/colonies/ - otherwise a red is a
         guaranteed false alarm about the feature.
    """
    notes = []
    try:
        with urllib.request.urlopen(base + "/", timeout=8) as r:
            status = getattr(r, "status", 200)
            r.read(1)
        if status >= 400:
            raise Harness("base %s/ answered HTTP %d" % (base, status))
    except Harness:
        raise
    except Exception as e:
        raise Harness(
            "nothing answering at %s/ - start the Hive serve first "
            "(e.g. ./dist/hive-embed serve --host 127.0.0.1 --port 8788). "
            "underlying error: %s" % (base, e))

    colony_dir = COLONIES_ROOT / colony_disk
    if not colony_dir.is_dir():
        if allow_missing_colony:
            notes.append("colony dir %s does not exist - allowed by "
                         "--allow-missing-colony (negative control)" % colony_dir)
        else:
            raise Harness(
                "no colony at %s - pass --allow-missing-colony only when running "
                "a deliberate negative control" % colony_dir)
    return notes


def run(colony_disk: str, base: str, out_dir: Path, allow_missing_colony: bool,
        keep_open_sec: float) -> dict:
    started = time.monotonic()
    route_id = slug_to_colony_id(colony_disk)
    suffix = colony_disk.rsplit("_", 1)[-1] if "_" in colony_disk else colony_disk

    # Another on-disk colony that maps to the same route id, if any. Used only
    # to explain a red accurately (see assertion 5), never to soften one.
    collision_slug = None
    try:
        for sibling in sorted(COLONIES_ROOT.iterdir()):
            if sibling.is_dir() and sibling.name != colony_disk \
                    and not sibling.name.startswith(".") \
                    and slug_to_colony_id(sibling.name) == route_id:
                collision_slug = sibling.name
                break
    except OSError:
        pass

    result = {
        "schema": SCHEMA,
        "colony_disk": colony_disk,
        "colony_id": route_id,
        "base": base,
        "generated_at": now_iso(),
        "assertions": [],
        "evidence": {},
        "notes": [],
    }

    # Announce the collision regardless of which assertion ends up failing: the
    # consequence is that one of the two colonies is unreachable through the UI,
    # and whoever reads a red deserves to know that up front.
    if collision_slug:
        result["notes"].append(
            "ROUTE-ID COLLISION: on-disk colonies %r and %r both map to route "
            "id %r, because slugToColonyId strips a trailing '-agent'. Only one "
            "can own the sidebar entry; the other is unreachable via the UI. "
            "This is a product defect, not a gate failure."
            % (colony_disk, collision_slug, route_id))

    def finish(exit_code, failures):
        result["ok"] = exit_code == EXIT_PASS
        result["exit_code"] = exit_code
        result["failures"] = failures
        result["duration_ms"] = round((time.monotonic() - started) * 1000, 1)
        return result

    # ---- Preflight: plain message, no browser launched. ---------------------
    try:
        result["notes"].extend(preflight(colony_disk, base, allow_missing_colony))
    except Harness as e:
        result["notes"].append("PREFLIGHT FAIL: %s" % e)
        return finish(EXIT_ENVIRONMENT_ERROR, ["preflight - %s" % e])

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        result["notes"].append(
            "PLAYWRIGHT MISSING: install it for the python you run "
            "(pip3 install playwright; no `playwright install` needed - the "
            "system Chrome is driven via channel='chrome'). error: %s" % e)
        return finish(EXIT_ENVIRONMENT_ERROR, ["harness - playwright import failed"])

    checks = Checks()
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        with sync_playwright() as p:
            # System Chrome, headless, throwaway context + viewport.
            browser = p.chromium.launch(channel="chrome", headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()

            console = []
            page.on("console",
                    lambda m: console.append({"level": m.type, "text": m.text}))
            page.on("pageerror",
                    lambda e: console.append({"level": "pageerror", "text": str(e)}))

            # ==== Sidebar ===================================================
            page.goto(base + "/", wait_until="load", timeout=NAV_TIMEOUT_MS)
            try:
                page.wait_for_selector("a[href*='%s']" % route_id,
                                       timeout=WAIT_TIMEOUT_MS)
            except Exception:
                pass  # absence is the finding; asserted below
            time.sleep(SETTLE_S)

            # (1) a sidebar <a href> carrying the colony route id.
            hrefs = page.eval_on_selector_all(
                "a[href*='/colony/']",
                "els => els.map(e => e.getAttribute('href'))")
            matched = sorted({h for h in hrefs if h and route_id in h})
            checks.add("sidebar: colony link present in DOM", bool(matched),
                       "route_id=%r matched=%s colony_links_in_dom=%d"
                       % (route_id, matched, len(hrefs)))

            # (2) the display name is visible IN THE NAV RAIL. Scoped on purpose:
            # a body-wide scan would be satisfied by the route id echoed into the
            # page heading on a bogus colony, which is exactly the false pass
            # this gate exists to prevent.
            backend_name, name_note = backend_display_name(base, colony_disk)
            if name_note:
                result["notes"].append("display name: %s" % name_note)
            labels = page.evaluate(JS_COLONY_LINKS)

            def norm(x):
                return " ".join((x or "").split()).strip().lower()

            # The sidebar may hold several links whose href CONTAINS the route
            # id ("demo" is a prefix of "demo2"), so pick the exact one.
            link_label = None
            for href, text in labels.items():
                if href.rstrip("/").endswith("/" + route_id):
                    link_label = text
                    break

            # Equality, not substring: a collision makes the rail render the
            # sibling colony's label, and `"newsletter agent" in "email
            # newsletter agent"` would hide exactly that.
            if backend_name:
                label_ok = norm(link_label) == norm(backend_name)
                label_src = "backend name %r" % backend_name
            else:
                label_ok = norm(suffix) in norm(link_label)
                label_src = "suffix %r" % suffix
            checks.add("sidebar: the link for this route is labelled this colony",
                       label_ok,
                       "link=%r expected=%s (all links=%d)"
                       % (link_label, label_src, len(labels)))

            sidebar_png = out_dir / "sidebar.png"
            page.screenshot(path=str(sidebar_png), full_page=False)
            result["evidence"]["sidebar_png"] = str(sidebar_png)

            # ==== Colony page (deep link; no reliance on a warm cache) =======
            page.goto("%s/#/colony/%s" % (base, route_id),
                      wait_until="load", timeout=NAV_TIMEOUT_MS)
            try:
                page.wait_for_function("() => !!document.querySelector('h1')",
                                       timeout=WAIT_TIMEOUT_MS)
            except Exception:
                pass
            time.sleep(SETTLE_S)

            h1s = [h.strip() for h in page.eval_on_selector_all(
                "h1", "els => els.map(e => e.textContent)") if h.strip()]
            result["evidence"]["h1"] = h1s
            result["evidence"]["final_url"] = page.url

            # (3) we are on the colony route.
            checks.add("route: page.url contains the colony route id",
                       route_id in page.url,
                       "url=%s want=%r" % (page.url, route_id))

            # (4) the h1 names the colony. Compared case-insensitively against
            # the backend's own display name when we have it -- title-casing is
            # the frontend's business, not something to re-derive here. Falls
            # back to the slug suffix (lowercased) when /api/discover is silent.
            #
            # The suffix fallback alone was not enough: for a colony named
            # `newsletter_agent` the suffix is literally "agent", which the
            # case-sensitive test then missed against the title-cased heading
            # "Email Newsletter Agent". Compare what the backend actually says.
            # Equality, not substring (see the sidebar assertion above): a
            # substring test passes `Newsletter Agent` against a heading of
            # `Email Newsletter Agent`, i.e. it green-lights the wrong colony.
            # /api/discover is the oracle when available.
            if backend_name:
                named = any(norm(h) == norm(backend_name) for h in h1s)
                named_src = "backend name %r" % backend_name
            else:
                named = any(norm(suffix) in norm(h) for h in h1s)
                named_src = "suffix %r" % suffix
            checks.add("colony page: h1 names the colony", named,
                       "%s h1=%s" % (named_src, h1s))

            # (5) THE DISCRIMINATOR. A non-existent colony renders its raw route
            # id as the h1 and is otherwise error-free, so this is the assertion
            # that distinguishes "name came from the backend" from "router
            # fallback echoed the URL".
            # Note: a COLLISION is not an echo. When two on-disk colonies map
            # to the same route id the heading equals the route id of the OTHER
            # colony; that is announced once, up front, in `notes`.
            echo = any(h == route_id for h in h1s)
            checks.add("colony page: h1 is not a router echo of the route id",
                       not echo,
                       "h1=%s route_id=%r%s"
                       % (h1s, route_id,
                          " - echoed route id means the heading came from the "
                          "router fallback, not the backend" if echo else ""))

            # (6) not an error surface. Authored chat text is stripped first: a
            # transcript may legitimately quote "not found" (this colony's does),
            # and scanning it would fail a healthy colony.
            clean_text = page.evaluate(JS_CLEAN_TEXT)
            err = ERROR_PAGE_RE.search(clean_text)
            checks.add("colony page: not an error surface", not err,
                       "matched %r" % (err.group(0) if err else ""))

            # (7) colony panel chrome rendered, scoped to panel chrome.
            panel_text = page.evaluate(JS_PANEL_TEXT)
            found = [m for m in PANEL_MARKERS if m in panel_text]
            checks.add("colony page: colony panel chrome rendered", bool(found),
                       "markers=%s" % found)

            page_png = out_dir / "colony-page.png"
            page.screenshot(path=str(page_png), full_page=True)
            result["evidence"]["colony_page_png"] = str(page_png)

            # (8) no console errors / pageerrors.
            result["evidence"]["console"] = console[-40:]
            errors = [c for c in console
                      if c["level"] in ("error", "pageerror")
                      and not BENIGN_CONSOLE_RE.search(c.get("text", ""))]
            checks.add("no console errors / pageerrors", not errors,
                       json.dumps(errors[:5], ensure_ascii=False))

            if keep_open_sec:
                time.sleep(keep_open_sec)
            context.close()
            browser.close()
    except Exception as e:
        # Browser failed to launch, navigation timed out, etc.: the rig, not the
        # feature. Exit 2 so it never reads as a product failure.
        result["assertions"] = checks.rows
        result["notes"].append("HARNESS ERROR: %s" % e)
        return finish(EXIT_ENVIRONMENT_ERROR, ["harness - %s" % e])

    result["assertions"] = checks.rows
    return finish(EXIT_PASS if not checks.failures else EXIT_FAILED,
                  checks.failures)


def render_human(result: dict) -> str:
    lines = ["UI colony gate - colony surfaces in the sidebar AND on its page",
             "  colony : %s  (route id %s)"
             % (result["colony_disk"], result["colony_id"]),
             "  base   : %s" % result["base"],
             ""]
    for r in result["assertions"]:
        lines.append("  %s  %s" % ("PASS" if r["ok"] else "FAIL", r["name"]))
        if r["detail"]:
            lines.append("        %s" % r["detail"])
    if not result["assertions"]:
        lines.append("  (no assertions ran)")
    lines.append("")
    for note in result["notes"]:
        lines.append("  note: %s" % note)
    lines.append("  %d/%d assertions passed in %sms"
                 % (sum(1 for r in result["assertions"] if r["ok"]),
                    len(result["assertions"]), result["duration_ms"]))
    if result["exit_code"] == EXIT_PASS:
        verdict = "PASS"
    elif result["exit_code"] == EXIT_ENVIRONMENT_ERROR:
        verdict = "HARNESS / PREFLIGHT ERROR"
    else:
        verdict = "FAIL"
    lines.append("  result: %s" % verdict)
    lines.append("  exit code: %d" % result["exit_code"])
    return "\n".join(lines)


def parse_args(argv):
    ap = argparse.ArgumentParser(
        description="UI gate: a colony must appear in the Hive sidebar AND on its "
                    "colony page (Playwright, system Chrome, headless).")
    ap.add_argument("colony", help="colony disk name, e.g. ui_e2e_012144")
    ap.add_argument("--base", default=DEFAULT_BASE,
                    help="Hive serve base URL (default: %s)" % DEFAULT_BASE)
    ap.add_argument("--out", default=os.environ.get(
        "HIVE_E2E_OUT", os.path.join(tempfile.gettempdir(), "ui-colony-e2e")),
        help="directory for screenshots + --json-out default")
    ap.add_argument("--keep-open", type=float, default=0.0,
                    help="seconds to hold the page open before closing (debugging)")
    ap.add_argument("--allow-missing-colony", action="store_true",
                    help="skip the 'colony exists on disk' preflight. Use ONLY for "
                         "a deliberate negative control (a bogus colony id).")
    ap.add_argument("--expect-fail", action="store_true",
                    help="invert the verdict: exit 0 if an assertion failed. Lets a "
                         "CI job assert the gate is not vacuous. A harness error "
                         "(exit 2) is still reported as 2.")
    ap.add_argument("--json", action="store_true",
                    help="print the machine-readable result on stdout; the human "
                         "report goes to stderr")
    ap.add_argument("--json-out",
                    help="also write the machine-readable result to this path")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    out_dir = Path(args.out).expanduser()

    try:
        result = run(args.colony, args.base, out_dir,
                     args.allow_missing_colony, args.keep_open)
    except Exception as e:
        print("harness error: %s" % e, file=sys.stderr)
        return EXIT_ENVIRONMENT_ERROR

    exit_code = result["exit_code"]
    if args.expect_fail:
        if exit_code == EXIT_FAILED:
            result["notes"].append(
                "--expect-fail: the gate failed as required (not vacuous)")
            exit_code = EXIT_PASS
        elif exit_code == EXIT_PASS:
            result["notes"].append(
                "--expect-fail: the gate PASSED a case that must fail - the gate "
                "is vacuous and must be fixed")
            exit_code = EXIT_FAILED
        # a harness / preflight error stays exit 2 either way
    result["expect_fail"] = bool(args.expect_fail)
    result["final_exit_code"] = exit_code

    if args.json_out:
        out_path = Path(args.json_out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    human = render_human(result)
    if args.expect_fail:
        human += "\n  --expect-fail: verdict inverted -> exit code %d" % exit_code
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        print(human, file=sys.stderr)
    else:
        print(human)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
