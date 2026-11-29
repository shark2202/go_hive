#!/usr/bin/env python3
"""Hive UI colony journey gate (Q2 of docs/qa-postmortem-20261123.md).

Q1 (`journey_e2e.py`) proves the *API* path: it asserts `GET /colony/<id>`
answers 200. It cannot tell you whether the colony is *rendered* — the sidebar
link, the page heading, the queen attribution, the session panel. That gap is
what shipped the silent-404 bug: the SPA answered every route happily while the
user saw nothing. This gate closes it by driving the real UI in a real browser.

Journey (every step asserted, fail-fast):

  1. baseline      GET /, remember sidebar count + colony link set
  2. create        click 创建蜂群 → pick queen → type name → 创建
  3. sidebar       the new colony appears as a sidebar link, count +1
  4. colony page   clicking that link lands on #/colony/<slug> with the
                   colony name as the page heading and the queen's title
  5. not-an-error  no error-page markers, no unexpected console errors
  6. cross-check   /api/colonies/tools-index + on-disk metadata.json agree
                   with what the UI shows (same name, queen, created_at)
  7. teardown      DELETE ?purge=true, then re-assert the sidebar is back to
                   baseline — a gate that leaves residue is a gate that
                   poisons the next run

Why the cross-check matters: a sidebar entry alone proves nothing. The frontend
could be optimistically painting the name you just typed. Step 6 forces the
rendered UI to agree with the backend's own record of what exists.

Browser: uses Orca's embedded browser via the `orca` CLI (same tool the manual
01:18/01:21/01:27 runs used). Orca owns the tab, so unlike a hand-rolled
Chromium this reuses a real session and survives the bridge/extension being
absent. Pass --page to pin an existing tab.

Exit codes:
  0 = every assertion passed and teardown restored the baseline
  1 = an assertion failed
  2 = environment error (serve down, orca missing, no browser tab)
  3 = teardown failed (colony may be left behind — reported loudly)

Usage:
  python3 go_hive/scripts/ui_colony_journey_e2e.py
  python3 go_hive/scripts/ui_colony_journey_e2e.py --json-out /tmp/ui-q2.json
  python3 go_hive/scripts/ui_colony_journey_e2e.py --keep   # leave colony for inspection
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

EXIT_PASS = 0
EXIT_ASSERT_FAILED = 1
EXIT_ENVIRONMENT_ERROR = 2
EXIT_TEARDOWN_FAILED = 3

SCHEMA = "hive.ui-colony-journey/v1"
DEFAULT_BASE = "http://127.0.0.1:8788"
DEFAULT_QUEEN_LABEL = "Steve Jobs"   # persona owned by queen_growth
DEFAULT_QUEEN_ID = "queen_growth"

# Error-page markers. If any appear on the colony page, the route fell through
# to a boundary instead of rendering the colony — exactly the failure mode this
# gate exists to catch.
ERROR_MARKERS = re.compile(
    r"not found|404|something went wrong|cannot read|is not a function|"
    r"出错了|加载失败|页面不存在",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------
# small HTTP helper (same shape as journey_e2e.py so the two read alike)
# --------------------------------------------------------------------------


def http_call(method: str, url: str, payload=None, timeout: float = 20.0):
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            try:
                parsed = json.loads(body)
            except json.JSONDecodeError:
                parsed = None
            return resp.status, parsed, body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = None
        return exc.code, parsed, body
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return None, None, f"transport error: {exc}"


def slug_to_colony_id(slug: str) -> str:
    """Mirror of src/lib/colony-registry.ts::slugToColonyId.

    Underscores become dashes; the email-/agent affixes are stripped. The
    sidebar routes on this id, NOT on the on-disk slug, so a mismatch here is a
    real bug — which is why the gate re-derives it instead of assuming.
    """
    out = slug.replace("_", "-")
    out = re.sub(r"^email-", "", out)
    out = re.sub(r"-agent$", "", out)
    return out


# --------------------------------------------------------------------------
# Orca browser driver
# --------------------------------------------------------------------------


class Orca:
    """Thin wrapper over the `orca` CLI browser surface."""

    def __init__(self, exe: str = "orca", page: str | None = None, debug: bool = False):
        self.exe = exe
        self.page = page
        self.debug = debug

    # Orca reports runtime_unavailable while it is busy or restarting. The
    # guide's guidance is "wait a few seconds and retry" — a release gate that
    # fails on a transient daemon hiccup is a gate people learn to ignore, so
    # we bake the retry in. Only read-only-ish commands are retried blind;
    # mutations pass retry=False and are retried by their caller after a check.
    RETRYABLE = "runtime_unavailable"

    def _run(self, args: list[str], timeout: float = 120.0,
             retries: int = 4, backoff: float = 3.0) -> dict:
        cmd = [self.exe] + args + ["--json"]
        if self.page and args[0] not in ("tab", "status"):
            cmd += ["--page", self.page]
        last = None
        for attempt in range(retries + 1):
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            if self.debug:
                print(f"    $ {' '.join(cmd)}", file=sys.stderr)
            if not proc.stdout.strip():
                last = RuntimeError(
                    f"orca {args[0]} produced no output (rc={proc.returncode}): "
                    f"{proc.stderr.strip()[:400]}"
                )
            else:
                try:
                    parsed = json.loads(proc.stdout)
                except json.JSONDecodeError as exc:
                    raise RuntimeError(
                        f"orca {args[0]} returned non-JSON: {proc.stdout[:400]}"
                    ) from exc
                err = (parsed.get("error") or {})
                if parsed.get("ok") is False and err.get("code") == self.RETRYABLE:
                    last = RuntimeError(f"orca {args[0]}: {err.get('message')}")
                else:
                    return parsed
            if attempt < retries:
                time.sleep(backoff * (attempt + 1))
        raise last

    def ensure_page(self) -> str:
        """Find a usable tab, creating one if needed. Returns its browserPageId."""
        listing = self._run(["tab", "list"])
        tabs = listing.get("result", {}).get("tabs", []) or []
        for tab in tabs:
            if tab.get("browserPageId") and not tab.get("loadError"):
                self.page = tab["browserPageId"]
                return self.page
        created = self._run(["tab", "create", "--url", DEFAULT_BASE])
        self.page = created.get("result", {}).get("browserPageId")
        if not self.page:
            raise RuntimeError(f"could not create a browser tab: {created}")
        return self.page

    def goto(self, url: str) -> dict:
        return self._run(["goto", "--url", url])

    def reload(self) -> dict:
        return self._run(["reload"])

    def eval(self, expression: str) -> object:
        """Evaluate JS in the page and unwrap the double-encoded result."""
        res = self._run(["eval", "--expression", expression])
        raw = res.get("result", {}).get("result")
        if isinstance(raw, str):
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return raw
        return raw

    def refs(self) -> dict:
        """Snapshot interactive elements → {name: ref}, refs stripped of '@'."""
        res = self._run(["snapshot", "--interactive"])
        out = {}
        for ref, meta in (res.get("result", {}).get("refs") or {}).items():
            name = (meta or {}).get("name") or ""
            if name:
                out.setdefault(name, ref)
        return out

    def click(self, ref: str) -> dict:
        return self._run(["click", "--element", ref])

    def fill(self, ref: str, value: str) -> dict:
        return self._run(["fill", "--element", ref, "--value", value])

    def wait_text(self, text: str, timeout_ms: int = 20000) -> dict:
        return self._run(["wait", "--text", text, "--timeout", str(timeout_ms)])

    def wait_url(self, pattern: str, timeout_ms: int = 20000) -> dict:
        return self._run(["wait", "--url", pattern, "--timeout", str(timeout_ms)])

    def wait_fn(self, js: str, timeout_ms: int = 20000) -> dict:
        return self._run(["wait", "--fn", js, "--timeout", str(timeout_ms)])

    def console(self, limit: int = 60) -> list:
        res = self._run(["console", "--limit", str(limit)])
        return res.get("result", {}).get("messages", []) or []

    def screenshot(self, path: Path) -> str | None:
        res = self._run(["screenshot"])
        saved = res.get("result", {}).get("savedTo") or ""
        if saved and Path(saved).exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            Path(saved).replace(path)
            return str(path)
        return None

    def full_screenshot(self, path: Path) -> str | None:
        res = self._run(["full-screenshot"])
        saved = res.get("result", {}).get("savedTo") or ""
        if saved and Path(saved).exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            Path(saved).replace(path)
            return str(path)
        return None


# --------------------------------------------------------------------------
# report
# --------------------------------------------------------------------------


class Report:
    def __init__(self):
        self.steps = []
        self.started = datetime.now().astimezone()

    def step(self, step_id, title, ok, detail, data=None):
        self.steps.append(
            {
                "step": step_id,
                "title": title,
                "ok": bool(ok),
                "detail": str(detail),
                "data": data or {},
            }
        )
        mark = "PASS" if ok else "FAIL"
        print(f"  [{mark}] {step_id} {title}\n         {detail}")
        return ok

    def failed(self):
        return [s["step"] for s in self.steps if not s["ok"]]

    def payload(self, **extra):
        return {
            "schema": SCHEMA,
            "started_at": self.started.isoformat(timespec="seconds"),
            "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "ok": not self.failed(),
            "failed_steps": self.failed(),
            "steps": self.steps,
            **extra,
        }


# --------------------------------------------------------------------------
# journey
# --------------------------------------------------------------------------


def sidebar_state(orc: Orca, base: str) -> dict:
    """Read the sidebar through the DOM: count label, colony links, heading."""
    orc.goto(base)
    orc.wait_fn("!!document.querySelector('aside, [role=complementary]')", 25000)
    # Poll briefly — fetchColonies is async on mount.
    deadline = time.time() + 25
    last = None
    while time.time() < deadline:
        last = orc.eval(
            """(() => {
                 const links = [...document.querySelectorAll("a[href*='/colony/']")]
                   .map(a => ({ name: (a.textContent||'').trim(), href: a.getAttribute('href') }));
                 const countBtn = [...document.querySelectorAll('button')]
                   .map(b => (b.textContent||'').trim())
                   .find(t => /^蜂群\\s*\\d+$/.test(t) || /^Colon(y|ies)\\s*\\d+$/i.test(t)) || null;
                 const m = countBtn && countBtn.match(/(\\d+)/);
                 return { links, countLabel: countBtn, count: m ? parseInt(m[1],10) : null };
               })()"""
        )
        if last and last.get("links"):
            break
        time.sleep(0.5)
    return last or {"links": [], "countLabel": None, "count": None}


def run(args) -> int:
    rep = Report()
    orc = Orca(exe=args.orca, page=args.page, debug=args.debug)

    print(f"\nHive UI colony journey gate · {args.base}\n")

    # ---- 0. environment -------------------------------------------------
    status, _, body = http_call("GET", args.base + "/api/health", timeout=5)
    if status is None:
        rep.step("E0", "serve is reachable", False, f"{args.base} unreachable — {body[:200]}")
        return finish(rep, args, EXIT_ENVIRONMENT_ERROR)
    rep.step("E0", "serve is reachable", status == 200, f"GET /api/health → {status}")
    if status != 200:
        return finish(rep, args, EXIT_ENVIRONMENT_ERROR)

    try:
        page_id = orc.ensure_page()
    except Exception as exc:  # noqa: BLE001
        rep.step("E1", "browser tab available", False, f"{exc}")
        return finish(rep, args, EXIT_ENVIRONMENT_ERROR)
    rep.step("E1", "browser tab available", True, f"browserPageId={page_id}")

    # ---- 1. baseline ----------------------------------------------------
    try:
        before = sidebar_state(orc, args.base)
    except Exception as exc:  # noqa: BLE001
        rep.step("1", "read sidebar baseline", False, f"{exc}")
        return finish(rep, args, EXIT_ENVIRONMENT_ERROR)

    base_names = [l["name"] for l in before["links"]]
    rep.step(
        "1",
        "read sidebar baseline",
        True,
        f"count={before['count']} links={base_names}",
        before,
    )

    # Unique name, sanitized exactly as the input handler will sanitize it:
    # /[^a-z0-9_]+/ → "_"  (lowercased).
    raw_name = f"ui-gate-{datetime.now().strftime('%H%M%S')}"
    want_slug = re.sub(r"[^a-z0-9_]+", "_", raw_name.lower())
    want_id = slug_to_colony_id(want_slug)

    teardown_needed = False
    try:
        # ---- 2. create via the real UI ---------------------------------
        refs = orc.refs()
        create_ref = refs.get("创建蜂群") or refs.get("Create Colony") or refs.get("New Colony")
        if not create_ref:
            rep.step("2", "open create-colony modal", False,
                     f"no create button in snapshot; saw: {sorted(refs)[:25]}")
            return finish(rep, args, EXIT_ASSERT_FAILED)

        orc.click("@" + create_ref.lstrip("@"))
        orc.wait_text("Colony Name", 15000)
        refs = orc.refs()

        # Queen picker: button named "<queen name>\n<title>" — match the name.
        queen_ref = None
        for name, ref in refs.items():
            if name.splitlines() and name.splitlines()[0].strip() == args.queen_label:
                queen_ref = ref
                break
        if not queen_ref:
            for name, ref in refs.items():
                if name.startswith(args.queen_label):
                    queen_ref = ref
                    break
        if not queen_ref:
            rep.step("2", "select queen in modal", False,
                     f"queen '{args.queen_label}' not offered; saw: {sorted(refs)[:25]}")
            return finish(rep, args, EXIT_ASSERT_FAILED)
        orc.click("@" + queen_ref.lstrip("@"))
        rep.step("2a", "select queen in modal", True, f"clicked {args.queen_label}")

        # Name + goal. The name field is the only text input before the
        # textarea; find it via the ref snapshot by role/order.
        refs = orc.refs()
        name_ref = None
        goal_ref = None
        for name, ref in refs.items():
            low = name.lower()
            if "research team" in low or "e.g." in low:
                name_ref = ref
            elif "describe what this colony" in low:
                goal_ref = ref
        if not name_ref:
            # Fall back to focusing by CSS through eval+type is unreliable;
            # report instead of guessing.
            rep.step("2", "locate colony name field", False,
                     f"name input not in refs; saw: {sorted(refs)[:25]}")
            return finish(rep, args, EXIT_ASSERT_FAILED)

        orc.fill("@" + name_ref.lstrip("@"), raw_name)
        if goal_ref:
            orc.fill("@" + goal_ref.lstrip("@"), "Gate: verify colony surfaces in sidebar and page.")
        rep.step("2b", "fill name + goal", True, f"typed {raw_name!r} → sanitized {want_slug!r}")

        # Create button: exact "创建"/"Create", enabled once name+queen are set.
        refs = orc.refs()
        submit_ref = refs.get("创建") or refs.get("Create")
        if not submit_ref:
            rep.step("2", "submit create", False,
                     f"create button not found; saw: {sorted(refs)[:25]}")
            return finish(rep, args, EXIT_ASSERT_FAILED)

        teardown_needed = True  # from here the colony may exist
        orc.click("@" + submit_ref.lstrip("@"))
        rep.step("2c", "submit create", True, "clicked 创建")

        # ---- 3. sidebar shows it ---------------------------------------
        try:
            orc.wait_url(want_id, 30000)
        except Exception:  # noqa: BLE001
            pass
        after = sidebar_state(orc, args.base)
        # sidebar_state navigates to "/" — re-assert on a fresh read
        names_after = [l["name"] for l in after["links"]]
        present = any(want_slug.replace("_", " ").lower() in n.lower()
                      or want_slug.lower() in n.lower()
                      or n.lower().replace(" ", "_") == want_slug
                      for n in names_after)
        rep.step(
            "3",
            "colony appears in sidebar",
            present,
            f"looked for {want_slug!r}; sidebar now {names_after} (count={after['count']})",
            {"sidebar": after, "want_slug": want_slug},
        )
        if not present:
            return finish(rep, args, EXIT_ASSERT_FAILED)

        count_ok = (after["count"] is None or before["count"] is None
                    or after["count"] == before["count"] + 1)
        rep.step("3b", "sidebar count incremented by 1", count_ok,
                 f"{before['count']} → {after['count']}")

        # ---- 4. click through to the colony page ------------------------
        href = next((l["href"] for l in after["links"] if want_slug in l["href"]
                     or want_id in l["href"]), None)
        rep.step("4a", "sidebar link points at the colony route", bool(href),
                 f"href={href!r} (expected to contain {want_id!r})")
        if not href:
            return finish(rep, args, EXIT_ASSERT_FAILED)

        orc.goto(args.base.rstrip("/") + "/" + href.lstrip("/"))
        orc.wait_fn("!!document.querySelector('h1')", 25000)
        page = orc.eval(
            """(() => ({
                 url: location.href,
                 h1: (document.querySelector('h1')||{}).textContent || '',
                 text: (document.body.innerText||'').slice(0, 4000),
               }))()"""
        )
        h1 = (page.get("h1") or "").strip()
        expected_h1 = want_slug.replace("_", " ").title()
        h1_ok = h1.lower() == expected_h1.lower() or want_slug.lower() in h1.lower().replace(" ", "_")
        rep.step("4b", "colony page heading is the colony name", h1_ok,
                 f"h1={h1!r} expected≈{expected_h1!r} url={page.get('url')}")

        queen_ok = args.queen_label in (page.get("text") or "")
        rep.step("4c", "queen attribution rendered", queen_ok,
                 f"'{args.queen_label}' in page text: {queen_ok}")

        # ---- 5. not an error page --------------------------------------
        text = page.get("text") or ""
        m = ERROR_MARKERS.search(text)
        rep.step("5a", "colony page is not an error boundary", m is None,
                 f"matched {m.group(0)!r}" if m else "no error markers")
        rep.step("5b", "colony URL is the expected route",
                 want_id in (page.get("url") or ""),
                 f"url={page.get('url')}")

        errors = [c for c in orc.console(80)
                  if str(c.get("level", "")).lower() in ("error", "assert")]
        rep.step("5c", "no console errors", not errors,
                 f"{len(errors)} error(s): {[str(e.get('text'))[:120] for e in errors][:4]}")

        # ---- 6. cross-check API + disk ---------------------------------
        status, data, body = http_call(
            "GET", args.base + "/api/colonies/tools-index")
        rows = (data or {}).get("colonies", []) if status == 200 else []
        row = next((r for r in rows if r.get("name") == want_slug), None)
        rep.step("6a", "backend lists the colony", row is not None,
                 f"GET /api/colonies/tools-index → {status}; "
                 + (f"found {want_slug!r}" if row else f"{want_slug!r} absent"))
        if row:
            rep.step("6b", "backend queen attribution matches",
                     row.get("queen_name") == args.queen_id,
                     f"queen_name={row.get('queen_name')!r} expected {args.queen_id!r}")

        home = Path(os.environ.get("HIVE_HOME") or Path.home() / ".hive-go")
        meta_path = home / "colonies" / want_slug / "metadata.json"
        exists = meta_path.exists()
        rep.step("6c", "colony exists on disk", exists, f"{meta_path}")
        if exists:
            meta = json.loads(meta_path.read_text())
            agrees = (meta.get("name") == want_slug
                      and meta.get("queen_name") == args.queen_id)
            rep.step("6d", "disk metadata agrees with the UI", agrees,
                     f"name={meta.get('name')!r} queen={meta.get('queen_name')!r} "
                     f"created_at={meta.get('created_at')}")
            if row:
                rep.step("6e", "API created_at agrees with disk",
                         row.get("created_at") == meta.get("created_at"),
                         f"api={row.get('created_at')} disk={meta.get('created_at')}")

        # ---- evidence ---------------------------------------------------
        if args.evidence_dir:
            ev = Path(args.evidence_dir)
            ev.mkdir(parents=True, exist_ok=True)
            side = orc.full_screenshot(ev / f"gate-{want_slug}-colony-page.png")
            orc.goto(args.base)
            orc.wait_fn("!!document.querySelector('aside, [role=complementary]')", 15000)
            rail = orc.screenshot(ev / f"gate-{want_slug}-sidebar.png")
            rep.step("6f", "evidence screenshots saved", bool(side or rail),
                     f"colony_page={side} sidebar={rail}")

    finally:
        # ---- 7. teardown -------------------------------------------------
        if teardown_needed and not args.keep:
            status, data, body = http_call(
                "DELETE",
                f"{args.base}/api/colonies/{want_slug}?purge=true",
                timeout=30,
            )
            ok = status in (200, 204)
            rep.step("7a", "teardown deletes the colony", ok,
                     f"DELETE ?purge=true → {status} {str(body)[:160]}")
            try:
                final = sidebar_state(orc, args.base)
                gone = not any(want_slug in (n or "").lower().replace(" ", "_")
                               or want_slug.replace("_", " ") in (n or "").lower()
                               for n in [l["name"] for l in final["links"]])
                restored = (final["count"] == before["count"]) if final["count"] is not None else gone
                rep.step("7b", "sidebar restored to baseline", bool(gone and restored),
                         f"count {before['count']} → {final['count']}; "
                         f"colony gone={gone}")
                disk_gone = not (Path(os.environ.get("HIVE_HOME") or Path.home() / ".hive-go")
                                 / "colonies" / want_slug).exists()
                rep.step("7c", "no disk residue", disk_gone,
                         f"colonies/{want_slug} removed={disk_gone}")
            except Exception as exc:  # noqa: BLE001
                rep.step("7b", "sidebar restored to baseline", False, f"{exc}")
        elif args.keep:
            rep.step("7", "teardown skipped (--keep)", True,
                     f"colony {want_slug!r} left in place for inspection")

    failed = rep.failed()
    code = EXIT_PASS
    if any(s.startswith("7") for s in failed):
        code = EXIT_TEARDOWN_FAILED
    elif failed:
        code = EXIT_ASSERT_FAILED
    return finish(rep, args, code)


def finish(rep: Report, args, code: int) -> int:
    payload = rep.payload(exit_code=code, base=args.base)
    print()
    if code == EXIT_PASS:
        print("PASS — colony surfaced in sidebar and on the colony page; "
              "backend + disk agree; no residue left behind.")
    else:
        print(f"FAIL (exit {code}) — steps {rep.failed()}")
    if args.json_out:
        Path(args.json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json_out).write_text(json.dumps(payload, indent=2))
        print(f"result → {args.json_out}")
    return code


def main() -> int:
    ap = argparse.ArgumentParser(
        description="UI colony journey gate: create a colony in the real UI and "
                    "prove it appears in the sidebar and on its page.")
    ap.add_argument("--base", default=DEFAULT_BASE,
                    help=f"Hive serve base URL (default {DEFAULT_BASE})")
    ap.add_argument("--page", default=None,
                    help="Orca browserPageId to pin (default: first usable tab)")
    ap.add_argument("--orca", default=os.environ.get("ORCA_CLI_COMMAND", "orca"),
                    help="orca CLI executable (default: orca)")
    ap.add_argument("--queen-label", default=DEFAULT_QUEEN_LABEL,
                    help=f"queen name to pick in the modal (default {DEFAULT_QUEEN_LABEL})")
    ap.add_argument("--queen-id", default=DEFAULT_QUEEN_ID,
                    help=f"expected backend queen id (default {DEFAULT_QUEEN_ID})")
    ap.add_argument("--evidence-dir", default=None,
                    help="directory to save screenshots into")
    ap.add_argument("--json-out", default=None, help="write the JSON result here")
    ap.add_argument("--keep", action="store_true",
                    help="do not delete the test colony (for debugging)")
    ap.add_argument("--debug", action="store_true", help="echo every orca command")
    args = ap.parse_args()

    try:
        return run(args)
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        return EXIT_ENVIRONMENT_ERROR


if __name__ == "__main__":
    sys.exit(main())
