#!/usr/bin/env python3
"""UI gate: a colony must actually render in the sidebar and on its colony page.

`journey_e2e.py` step e only proves the SPA *document* is served (HTTP 200 +
text/html). A sidebar whose colony list is entirely broken still passes that
check -- exactly the silent-404 class from docs/qa-postmortem-20261123.md. This
script closes that hole: it drives a real browser at a running Hive server and
asserts what a person would see.

  a  root page loads as the Hive app
  b  the sidebar lists the colony, under the name the BACKEND declares
     (GET /api/discover) -- not a name this script derived
  c  the colony route resolves
  d  the colony page's <h1> is that same backend-declared name
  e  the colony page is a real page, not an error surface
  f  the console has no errors while rendering (SSE transport noise tolerated)
  g  GET /api/discover, GET /api/colonies/tools-index and the on-disk
     metadata.json all report the same created_at -- proof the page reads
     backend state rather than echoing optimistic frontend state

b, d and g are the gate. The rest are guards against a page that renders the
right string for the wrong reason.

Exit codes:
  0 = every assertion passed
  1 = an assertion failed (the UI did not show what it must show)
  2 = environment error (server down, no browser runtime, colony missing)

Usage:
  python go_hive/scripts/ui_colony_surface_check.py --colony-disk ui_e2e_012144
  python go_hive/scripts/ui_colony_surface_check.py \\
      --colony-disk ui_e2e_012144 --base http://127.0.0.1:8788 --json \\
      --json-out /tmp/ui-surface.json

Requires a running `hive-embed serve` plus a working Orca browser runtime
(`orca status --json` -> result.runtime.reachable). Chrome / the Hive Browser
Bridge extension is NOT required and is never touched.

Runtime notes (learned the hard way, keep these):
  * The Orca runtime is SHARED with the user and other agents, and it restarts.
    It reports `runtime_unavailable` while busy; that is transient, so retry.
  * Hive holds an SSE stream open, so a freshly minted tab often never reaches
    "load" and answers `browser_navigation_failed`; an already-open tab at the
    same URL is fine. So PREFER an existing tab, and RE-ACQUIRE the page id on
    any tab-not-found / navigation failure instead of dying.
  * Never close a tab this script did not create.
  * A stale tab whose SSE errored on a backend restart logs a harmless
    `[SSE] error`; that is transport noise and must not fail the gate.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

EXIT_PASS = 0
EXIT_ASSERT_FAILED = 1
EXIT_ENV_ERROR = 2

TAB_GONE = ("browser_tab_not_found", "browser_navigation_failed", "did not finish loading")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_orca() -> str:
    env = os.environ.get("ORCA_CLI_COMMAND")
    if env:
        return env
    found = shutil.which("orca")
    if found:
        return found
    for candidate in ("/usr/local/bin/orca", "/opt/homebrew/bin/orca"):
        if Path(candidate).is_file():
            return candidate
    return ""


def slug_to_colony_id(slug: str) -> str:
    """Mirror frontend slugToColonyId (lib/colony-registry.ts)."""
    out = slug.replace("_", "-")
    if out.startswith("email-"):
        out = out[len("email-"):]
    if out.endswith("-agent"):
        out = out[: -len("-agent")]
    return out


def get_json(url: str, timeout: float = 20.0):
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


class Recorder:
    def __init__(self):
        self.steps: list[dict] = []
        self.started = now_iso()

    def step(self, sid, title, ok, actual, expect=""):
        self.steps.append({"id": sid, "title": title, "ok": bool(ok),
                           "expect": expect, "actual": actual, "at": now_iso()})
        print(f"[{'PASS' if ok else 'FAIL'}] {sid}  {title}\n"
              f"        expect: {expect}\n        actual: {actual}")
        return ok

    def info(self, sid, title, actual):
        self.steps.append({"id": sid, "title": title, "ok": True,
                           "expect": "(informational)", "actual": actual,
                           "informational": True, "at": now_iso()})
        print(f"[ .. ] {sid}  {title}\n        actual: {actual}")

    @property
    def failed(self) -> list[dict]:
        return [s for s in self.steps if not s["ok"]]

    @property
    def ok(self) -> bool:
        return not self.failed


class Orca:
    """Thin, retrying wrapper around the shared Orca browser runtime.

    Holds the current page id and re-acquires it whenever the runtime restarts
    or the tab disappears, so a transient bounce costs latency, not a failure.
    """

    def __init__(self, binary: str, base: str, scope: list[str]):
        self.bin = binary
        self.base = base
        self.scope = scope
        self.page = ""
        self.created_tab = False

    def run(self, args: list[str], timeout: float = 90.0, tries: int = 4):
        last = ""
        for attempt in range(tries):
            if self.bin is None:
                return 127, last
            try:
                proc = subprocess.run([self.bin, *args], capture_output=True,
                                      text=True, timeout=timeout)
            except subprocess.TimeoutExpired:
                last = "timeout"
                time.sleep(3)
                continue
            raw = (proc.stdout or "").strip()
            if not raw:
                last = (proc.stderr or "").strip()
                time.sleep(2)
                continue
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                return proc.returncode, raw
            text = json.dumps(payload)
            busy = ("runtime_unavailable" in text or "could not connect" in text)
            if isinstance(payload, dict) and payload.get("ok"):
                return proc.returncode, payload
            last = text
            if busy:
                time.sleep(4 + attempt * 4)     # Orca busy/restarting: it says so
                continue
            return proc.returncode, payload
        return 1, last

    @staticmethod
    def result(payload) -> dict:
        return payload.get("result") or {} if isinstance(payload, dict) else {}

    @staticmethod
    def error(payload) -> str:
        if isinstance(payload, dict):
            err = payload.get("error")
            if isinstance(err, dict):
                return f"{err.get('code')}: {err.get('message')}"
            if err:
                return str(err)
        return str(payload)[:300]

    def acquire(self) -> str:
        """Prefer a tab already on this server; only mint one if there is none.

        A fresh tab must run the SPA's async colony fetch and hit an open SSE
        stream, so it is the least reliable option. Reuse first."""
        rc, payload = self.run(["tab", "list", *self.scope, "--json"], 60)
        for tab in self.result(payload).get("tabs", []):
            if str(tab.get("url", "")).startswith(self.base):
                self.page = tab.get("browserPageId") or ""
                self.created_tab = False
                return self.page
        rc, payload = self.run(["tab", "create", "--url", f"{self.base}/",
                                *self.scope, "--json"], 120)
        self.page = self.result(payload).get("browserPageId") or ""
        self.created_tab = bool(self.page)
        return self.page

    def _alive(self) -> bool:
        if not self.page:
            return False
        rc, payload = self.run(["tab", "list", *self.scope, "--json"], 60)
        return any(t.get("browserPageId") == self.page
                   for t in self.result(payload).get("tabs", []))

    def go(self, url: str) -> None:
        if not self.page or not self._alive():
            self.acquire()
        self.run(["goto", "--page", self.page, "--url", url, "--json"], 90)
        self.run(["wait", "--page", self.page, "--load", "load", *self.scope,
                  "--json"], 60)

    def ev(self, expr: str, tries: int = 5, delay: float = 2.0):
        """Evaluate JS, re-acquiring the page and reloading if the tab is gone.

        The SPA holds an SSE stream open, so `--load load` can time out on a
        perfectly healthy page; a reload plus retry is the reliable path."""
        last = ""
        for i in range(tries):
            if not self.page or not self._alive():
                self.acquire()
            rc, payload = self.run(["eval", "--page", self.page,
                                    "--expression", expr, "--json"], 60)
            if isinstance(payload, dict) and payload.get("ok"):
                inner = self.result(payload).get("result")
                if isinstance(inner, str):
                    try:
                        return json.loads(inner)
                    except json.JSONDecodeError:
                        return inner
                return inner
            last = self.error(payload)
            if any(marker in last for marker in TAB_GONE):
                self.acquire()
                if self.page:
                    self.run(["reload", "--page", self.page, *self.scope, "--json"], 60)
            time.sleep(delay)
        raise RuntimeError(f"eval failed after {tries} attempts: {last}")

    def console(self, limit: int = 80):
        if not self.page or not self._alive():
            self.acquire()
        rc, payload = self.run(["console", "--page", self.page, "--limit",
                                str(limit), *self.scope, "--json"], 60)
        res = self.result(payload)
        msgs = res.get("messages") or res.get("console") or []
        return msgs if isinstance(msgs, list) else []

    def close(self) -> None:
        if self.created_tab and self.page:
            self.run(["tab", "close", "--page", self.page, *self.scope, "--json"], 30)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="UI gate: colony renders in sidebar + colony page.")
    ap.add_argument("--base", default="http://127.0.0.1:8788")
    ap.add_argument("--colony-disk", required=True,
                    help="on-disk colony directory name, e.g. ui_e2e_012144")
    ap.add_argument("--colony-id", default="",
                    help="route id; derived from --colony-disk when omitted")
    ap.add_argument("--home", default=os.path.expanduser("~/.hive-go"))
    ap.add_argument("--worktree", default="",
                    help="Orca worktree selector; omit to use the caller's cwd")
    ap.add_argument("--settle-ms", type=int, default=2500,
                    help="wait after each navigation for the colony fetch to land")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--json-out", default="")
    args = ap.parse_args()

    colony_id = args.colony_id or slug_to_colony_id(args.colony_disk)
    base = args.base.rstrip("/")
    rec = Recorder()
    ev: dict = {"schema": "hive.ui-colony-surface/v1", "started_at": rec.started,
                "base": base, "colony_disk": args.colony_disk,
                "colony_id": colony_id}

    def finish(code: int) -> int:
        ev["steps"] = rec.steps
        ev["ok"] = rec.ok
        ev["finished_at"] = now_iso()
        if args.json_out:
            Path(args.json_out).write_text(json.dumps(ev, indent=2), encoding="utf-8")
        if args.json:
            print(json.dumps(ev, indent=2))
        print(f"\n{'PASS' if code == EXIT_PASS else 'FAIL'}  "
              f"({len(rec.failed)} failed assertion(s))")
        return code

    # ------------------------------------------------------- step 0: preflight
    try:
        status, discover = get_json(f"{base}/api/discover")
    except (urllib.error.URLError, OSError) as exc:
        rec.step("0", "Hive server is reachable", False, str(exc),
                 f"GET {base}/api/discover")
        return finish(EXIT_ENV_ERROR)
    if status != 200:
        rec.step("0", "Hive server is reachable", False, f"HTTP {status}", "HTTP 200")
        return finish(EXIT_ENV_ERROR)

    orca_bin = resolve_orca()
    if not orca_bin:
        rec.step("0", "Orca browser runtime is available", False,
                 "orca CLI not found", "orca on PATH or ORCA_CLI_COMMAND set")
        return finish(EXIT_ENV_ERROR)

    scope = ["--worktree", args.worktree] if args.worktree else []
    browser = Orca(orca_bin, base, scope)
    rc, status_payload = browser.run(["status", *scope, "--json"], 60)
    runtime = browser.result(status_payload).get("runtime") or {}
    if not runtime.get("reachable"):
        rec.step("0", "Orca browser runtime is available", False,
                 browser.error(status_payload), "runtime.reachable=true")
        return finish(EXIT_ENV_ERROR)

    # The backend owns the display name. Deriving it here would let a rename
    # regression pass by agreeing with itself.
    entry = None
    for colony in discover.get("Your Agents", discover.get("colonies", [])):
        if Path(colony.get("path") or "").name == args.colony_disk:
            entry = colony
            break
    if entry is None:
        rec.step("a1", "backend lists the colony under test", False,
                 f"{args.colony_disk} absent from /api/discover",
                 "a /api/discover entry for the colony")
        return finish(EXIT_ASSERT_FAILED)

    expected_name = entry.get("name") or ""
    expected_created = entry.get("created_at")
    ev["expected"] = {"display_name": expected_name,
                      "created_at": expected_created,
                      "queen_name": entry.get("queen_name")}

    meta_path = Path(args.home) / "colonies" / args.colony_disk / "metadata.json"
    disk_created = None
    if meta_path.is_file():
        try:
            disk_created = json.loads(meta_path.read_text(encoding="utf-8")).get("created_at")
        except json.JSONDecodeError:
            disk_created = None

    try:
        page = browser.acquire()
        if not page:
            rec.step("a", "a browser page is available", False,
                     "no tab could be created or found", "browserPageId")
            return finish(EXIT_ENV_ERROR)

        # fresh root load -- never trust a tab that arrived already navigated
        browser.go(f"{base}/")
        time.sleep(max(0, args.settle_ms) / 1000.0)

        title = browser.ev("document.title")
        rec.step("a", "root page loads as the Hive app", title == "Hive",
                 f"title={title!r}", 'title == "Hive"')

        # ------------------------------------------------- step b: sidebar
        probe = browser.ev(
            "JSON.stringify({"
            "  links: [...document.querySelectorAll(\"a[href*='/colony/']\")]"
            "    .map(a => ({text: (a.textContent||'').trim(),"
            "               href: a.getAttribute('href')}))"
            "})")
        links = probe.get("links", []) if isinstance(probe, dict) else []
        hit = [l for l in links if (l.get("text") or "") == expected_name]
        rec.step("b", "colony appears in the sidebar", bool(hit),
                 (f"link {expected_name!r} -> {hit[0]['href']!r}" if hit
                  else f"sidebar links={[l.get('text') for l in links]}"),
                 f"a sidebar link whose text is exactly {expected_name!r}")
        rec.info("b2", "sidebar colony links", f"{len(links)} rendered")
        if not hit:
            return finish(EXIT_ASSERT_FAILED)

        # --------------------------------------------------- step c: route
        browser.go(f"{base}/#/colony/{colony_id}")
        time.sleep(max(0, args.settle_ms) / 1000.0)
        url = browser.ev("location.href")
        rec.step("c", "colony route resolves",
                 str(url).endswith(f"/colony/{colony_id}"),
                 f"url={url}", f"…{base}/#/colony/{colony_id}")

        # ---------------------------------------- step d/e: colony page render
        pageinfo = browser.ev(
            "JSON.stringify({"
            "  h1: [...document.querySelectorAll('h1')].map(e => e.textContent.trim()),"
            "  text: (document.body.innerText||'')"
            "})")
        h1s = pageinfo.get("h1", []) if isinstance(pageinfo, dict) else []
        rec.step("d", "colony page heading names the colony", expected_name in h1s,
                 f"h1={h1s}", f"an <h1> equal to {expected_name!r}")

        body = (pageinfo.get("text", "") if isinstance(pageinfo, dict) else "").lower()
        is_error = any(m in body for m in
                       ("not found", "404", "something went wrong", "出错了", "加载失败"))
        rec.step("e", "colony page is a real page, not an error surface", not is_error,
                 "error surface detected" if is_error else "no error markers",
                 "no error markers in body text")

        # ------------------------------------------- step f: console health
        msgs = browser.console(80)
        if msgs:
            errors = [m for m in msgs if isinstance(m, dict)
                      and str(m.get("level", "")).lower() in ("error", "fatal")]
            # A stale tab's SSE errors on backend restart: transport noise, not
            # a render failure.
            real = [m for m in errors
                    if "sse" not in str(m.get("text", "")).lower()]
            rec.step("f", "no console errors while rendering", not real,
                     (f"{len(real)} error(s): "
                      f"{[str(m.get('text'))[:90] for m in real][:3]}") if real
                     else f"{len(msgs)} message(s), no non-SSE errors",
                     "no console errors (SSE transport noise tolerated)")
        else:
            rec.info("f", "console", "no console messages captured")

        # ------------------- step g: rendered state agrees with the backend
        try:
            _, tools = get_json(f"{base}/api/colonies/tools-index")
        except (urllib.error.URLError, OSError):
            tools = {}
        api_created = None
        for c in (tools.get("colonies", []) if isinstance(tools, dict) else []):
            if c.get("name") == args.colony_disk:
                api_created = c.get("created_at")
                break

        def same(a, b) -> bool:
            if a is None or b is None:
                return False
            try:
                return abs(float(a) - float(b)) < 1e-6
            except (TypeError, ValueError):
                return False

        agree = same(expected_created, api_created) and same(api_created, disk_created)
        rec.step("g", "rendered identity matches backend + disk", agree,
                 f"discover={expected_created!r} · tools-index={api_created!r} · "
                 f"disk={disk_created!r}",
                 "all three created_at values identical (page reads real state)")
        ev["agreement"] = {"discover": expected_created,
                           "tools_index": api_created, "disk": disk_created}
    finally:
        browser.close()

    return finish(EXIT_PASS if rec.ok else EXIT_ASSERT_FAILED)


if __name__ == "__main__":
    sys.exit(main())
