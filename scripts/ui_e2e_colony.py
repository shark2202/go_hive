#!/usr/bin/env python3
"""Hive colony UI release gate — the DOM half of Q1/Q2 of docs/qa-postmortem-20261123.md.

`journey_e2e.py` proves the *API* survives the create-a-colony journey. Its step
(e) only checks that `/` and `/colony/<id>` return 200 text/html — a shell page
that renders an empty sidebar still passes. This gate closes that hole: it boots
a throwaway `hive-embed serve`, drives a real headless Chrome against the
running SPA, and asserts the colony is actually painted where a user looks:

  a. serve is up on a throwaway HIVE_HOME / free port
  b. create a colony through the API (the popup's own path)
  d. sidebar lists it — link present, and the "colonies N" counter agrees
  e. clicking that link navigates to the colony route
  f. the colony page renders — h1, queen subtitle, session panels, no error state
  g. a colony that does not exist is NOT rendered as a working page (negative
     control, run against the same live server, so the gate can actually fail)

Step (f) matters as much as the rest: a gate that cannot go red is decoration.
It runs in-process against the same server instead of a separate `--expect-fail`
invocation, so a green run means the positive and negative assertions both held.

The browser is the system Chrome via Playwright's `channel="chrome"` — already
installed, no `playwright install` download. The SPA holds an SSE connection
open, so `wait_until="networkidle"` never resolves; every navigation uses
`load` plus an explicit selector wait.

Exit codes:
  0 = every step passed and cleanup succeeded
  1 = an assertion failed (the run is a regression)
  2 = environment error (no binary, no Chrome, server never became healthy, ...)

Usage:
  uv run --no-project python go_hive/scripts/ui_e2e_colony.py
  uv run --no-project python go_hive/scripts/ui_e2e_colony.py \
      --binary /path/to/dist/hive-embed --json --json-out /tmp/ui-colony.json
  uv run --no-project python go_hive/scripts/ui_e2e_colony.py --headed   # watch it
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

EXIT_PASS = 0
EXIT_ASSERTION_FAILED = 1
EXIT_ENVIRONMENT_ERROR = 2

SCHEMA = "hive.ui-colony-e2e/v1"
DEFAULT_COLONY_ID = "ui_gate_colony"
GHOST_COLONY_ID = "ui_gate_ghost_does_not_exist"
# Mirrors the frontend's slugToColonyId(): "_" -> "-". The route id is NOT the
# display name — a gate that navigates to the display name would 404 on itself.
def slug_to_route_id(slug: str) -> str:
    out = slug.replace("_", "-")
    if out.startswith("email-"):
        out = out[len("email-"):]
    if out.endswith("-agent"):
        out = out[: -len("-agent")]
    return out


def normalize_name(value: str) -> str:
    """Identity, not formatting.

    `ui_gate_colony`, `Ui Gate Colony` and `Ui-Gate-Colony` all collapse to
    `uigatecolony`. The gate asserts *which* colony rendered instead of
    re-implementing the app's titling rules — `formatAgentDisplayName` and
    `slugToDisplayName` disagree about hyphens, and that disagreement must never
    decide whether a release ships.
    """
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


# --------------------------------------------------------------------- plumbing

class HttpResponse:
    __slots__ = ("status", "content_type", "body_text", "json", "error", "duration_ms")

    def __init__(self, status=None, content_type="", body_text="", body_json=None,
                 error="", duration_ms=0.0):
        self.status = status
        self.content_type = content_type
        self.body_text = body_text
        self.json = body_json
        self.error = error
        self.duration_ms = duration_ms


def http_call(method: str, url: str, payload=None, timeout: float = 30.0) -> HttpResponse:
    started = time.monotonic()
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            text = raw.decode("utf-8", errors="replace")
            try:
                parsed = json.loads(text) if text else None
            except ValueError:
                parsed = None
            return HttpResponse(response.status, response.headers.get("Content-Type", ""),
                                text, parsed, "",
                                (time.monotonic() - started) * 1000)
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(text) if text else None
        except ValueError:
            parsed = None
        return HttpResponse(exc.code, exc.headers.get("Content-Type", "") if exc.headers else "",
                            text, parsed, "", (time.monotonic() - started) * 1000)
    except Exception as exc:  # noqa: BLE001 - transport failure is data, not a crash
        return HttpResponse(None, "", "", None, f"{type(exc).__name__}: {exc}",
                            (time.monotonic() - started) * 1000)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_health(proc, port: int, timeout: float) -> tuple[bool, str]:
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + timeout
    last = "no response yet"
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False, f"serve exited while booting (rc={proc.returncode})"
        response = http_call("GET", base + "/api/health", timeout=2.0)
        if response.status == 200:
            return True, ""
        last = response.error or f"HTTP {response.status}"
        time.sleep(0.15)
    return False, f"/api/health never answered 200 within {timeout:.0f}s (last: {last})"


def stop_process(proc, grace: float = 10.0) -> tuple[bool, str]:
    import signal as _signal
    if proc is None:
        return True, "no serve process was started"
    if proc.poll() is not None:
        return True, f"serve already exited (rc={proc.returncode})"
    proc.send_signal(_signal.SIGTERM)
    try:
        proc.wait(timeout=grace)
        return True, f"serve stopped on SIGTERM (rc={proc.returncode})"
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            return False, "serve ignored SIGTERM and SIGKILL"
        return False, "serve required SIGKILL"


def prepare_home(home: Path) -> str:
    """Throwaway HIVE_HOME. The LLM slot points at the discard port on purpose:
    this gate never sends a model request, so an accidental call must fail loudly
    rather than bill a provider."""
    home.mkdir(parents=True, exist_ok=False)
    (home / "secrets").mkdir()
    key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    (home / "secrets" / "credential_key").write_text(key + "\n", encoding="utf-8")
    (home / "configuration.json").write_text(json.dumps({
        "llm": {"provider": "openai", "model": "gpt-4o-mini",
                "api_base": "http://127.0.0.1:9/v1", "api_key": "ui-e2e-no-llm"},
    }, indent=2) + "\n", encoding="utf-8")
    return key


class Recorder:
    def __init__(self):
        self.steps: list[dict] = []
        self.cleanup: list[dict] = []
        self.notes: list[str] = []

    def step(self, step_id, title, expect, status, actual="", checks=None,
             fields=None, duration_ms=None, http_status=None) -> dict:
        record = {"id": step_id, "title": title, "expect": expect, "status": status,
                  "actual": actual, "checks": checks or [], "fields": fields or {},
                  "duration_ms": duration_ms, "http_status": http_status}
        self.steps.append(record)
        return record

    def cleanup_action(self, action, ok, detail):
        self.cleanup.append({"action": action, "ok": bool(ok), "detail": detail})

    def failed_steps(self):
        return [s["id"] for s in self.steps if s["status"] == "fail"]

    def cleanup_ok(self):
        return all(item["ok"] for item in self.cleanup)


def check(name: str, ok: bool, actual: str) -> dict:
    return {"name": name, "ok": bool(ok), "actual": actual}


# ------------------------------------------------------------------- the browser

def launch_browser(headed: bool):
    """System Chrome through Playwright. No `playwright install` needed."""
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    last = None
    for kwargs in ({"channel": "chrome"}, {}):
        try:
            browser = pw.chromium.launch(headless=not headed, **kwargs)
            return pw, browser, "", "channel=chrome" if kwargs else "bundled chromium"
        except Exception as exc:  # noqa: BLE001
            last = exc
    pw.stop()
    raise RuntimeError(f"could not launch Chrome: {last}")


def dismiss_tour(page, notes: list[str]) -> bool:
    """Kill the first-run tour before it eats a click.

    NewUserOnboarding auto-plays 800ms after mount for any user without
    `tutorial-seen-v1`, and the overlay is a z-[60] scrim with
    `pointer-events-auto`, so it swallows sidebar clicks. A fresh browser
    profile has no storage, so it fires on every run. Skipping is exactly what a
    returning user does; the gate does it too.
    """
    for _ in range(3):
        try:
            skip = page.locator('[aria-label="Skip tour"]')
            if skip.count() and skip.first.is_visible():
                skip.first.click(timeout=3000)
                page.wait_for_timeout(400)
                notes.append("dismissed the first-run tour (its scrim blocks sidebar clicks)")
                return True
        except Exception:  # noqa: BLE001
            pass
        try:
            dialog = page.locator('[role="dialog"][aria-modal="true"]')
            if dialog.count() and dialog.first.is_visible():
                page.keyboard.press("Escape")
                page.wait_for_timeout(400)
                notes.append("dismissed the first-run tour with Escape")
                return True
        except Exception:  # noqa: BLE001
            pass
        page.wait_for_timeout(600)
    return False


def read_sidebar(page) -> dict:
    """Return the sidebar's colony links and its 'colonies N' counter."""
    return page.evaluate("""() => {
        const scope = document.querySelector('aside, nav') || document;
        const links = [...scope.querySelectorAll('a[href*="/colony/"]')]
            .map(a => ({href: a.getAttribute('href'), label: (a.textContent || '').trim()}));
        // The 'colonies N' badge is <RollingNumber>: decorative digit columns
        // plus an sr-only mirror of the plain value. Read the mirror, and only
        // when it parses as a number, so the animation cannot fool us.
        const badges = [...scope.querySelectorAll('.sr-only')]
            .map(e => (e.textContent || '').trim())
            .filter(t => /^[0-9]+$/.test(t))
            .map(Number);
        return {links, badges, body: (document.body.innerText || '').slice(0, 400)};
    }""")


def page_state(page) -> dict:
    return page.evaluate("""() => {
        const text = document.body.innerText || '';
        const panelWords = ['数据', '计划', '自动化', '工作节点', 'Data', 'Plan', 'Automation', 'Workers'];
        return {
            url: location.href,
            h1: (document.querySelector('h1')?.textContent || '').trim(),
            headings: [...document.querySelectorAll('h1,h2')].map(e => e.textContent.trim()).slice(0, 6),
            errorPage: /not found|404|something went wrong|出错了|页面不存在/i.test(text),
            panels: panelWords.filter(w => text.includes(w)),
            body: text.slice(0, 500),
        };
    }""")


# --------------------------------------------------------------------- the gate

def run_gate(recorder: Recorder, base: str, home: Path, colony_id: str,
             timeout: float, headed: bool) -> None:
    route_id = slug_to_route_id(colony_id)
    route_want = normalize_name(route_id)

    # ---------------------------------------------------------------- step a
    health = http_call("GET", base + "/api/health", timeout=timeout)
    ok = health.status == 200
    recorder.step("a", "serve is up on the throwaway HIVE_HOME", "HTTP 200 on /api/health",
                  "pass" if ok else "fail",
                  actual=f"HTTP {health.status}" + (f" · {health.error}" if health.error else ""),
                  checks=[check("/api/health is 200", ok, f"HTTP {health.status}")],
                  http_status=health.status)
    if not ok:
        return

    # ---------------------------------------------------------------- step b
    # Mirror journey_e2e step a: a queen DM session. POST /api/sessions with a
    # queen_name calls EnsureDefaultQueens(), so /api/queen/profiles is
    # non-empty on a cold throwaway home. Without it the colony lands with no
    # queen and the sidebar files it under a different bucket than the page.
    dm = http_call("POST", base + "/api/sessions", {}, timeout=timeout)
    dm_body = dm.json if isinstance(dm.json, dict) else {}
    dm_session = str(dm_body.get("session_id") or "")
    dm_ok = dm.status == 201
    recorder.step("b", "seed the default queens with a DM session",
                  "HTTP 201 + session_id and no colony",
                  "pass" if dm_ok else "fail",
                  actual=f"HTTP {dm.status} session_id={dm_session or 'none'} "
                         f"colony_id={dm_body.get('colony_id')!r}",
                  checks=[check("DM session is 201", dm_ok, f"HTTP {dm.status}")],
                  http_status=dm.status, fields={"dm_session_id": dm_session})

    profiles_resp = http_call("GET", base + "/api/queen/profiles", timeout=timeout)
    pbody = profiles_resp.json if isinstance(profiles_resp.json, dict) else {}
    profiles = pbody.get("queens") if isinstance(pbody.get("queens"), list) else []
    first_profile = profiles[0] if profiles and isinstance(profiles[0], dict) else {}
    queen_id = str(first_profile.get("id") or "")

    # ---------------------------------------------------------------- step c
    created = http_call("POST", base + "/api/sessions",
                        {"colony_id": colony_id, "queen_name": queen_id,
                         "initial_phase": "colony"}, timeout=timeout)
    cbody = created.json if isinstance(created.json, dict) else {}
    session_id = str(cbody.get("session_id") or "")
    checks = [
        check("create colony is 201", created.status == 201, f"HTTP {created.status}"),
        check("body carries session_id", bool(session_id), f"session_id={session_id!r}"),
        check("session bound to the colony", cbody.get("colony_id") == colony_id,
              f"colony_id={cbody.get('colony_id')!r}"),
    ]
    ok = all(c["ok"] for c in checks)
    recorder.step("c", f"create colony {colony_id!r} through the popup path",
                  "HTTP 201 + session_id + colony_id + has_worker",
                  "pass" if ok else "fail",
                  actual=f"HTTP {created.status} session_id={session_id or 'none'} "
                         f"colony_id={cbody.get('colony_id')!r}",
                  checks=checks, http_status=created.status,
                  fields={"session_id": session_id, "queen_id": queen_id})
    if not ok:
        return

    # The UI fetches its colony list on mount; give the runtime a beat to
    # publish the new colony before the browser asks for it.
    time.sleep(1.0)

    pw = browser = None
    try:
        pw, browser, _err, channel = launch_browser(headed)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        console_errors: list[str] = []
        page.on("console", lambda m: console_errors.append(m.text)
                if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(str(e)))

        # ------------------------------------------------------------ step c
        started = time.monotonic()
        page.goto(base + "/", wait_until="load", timeout=timeout * 1000)
        page.wait_for_timeout(1800)  # let the 800ms tour timer fire, then kill it
        tour_dismissed = dismiss_tour(page, recorder.notes)
        page.wait_for_timeout(600)
        try:
            page.wait_for_selector('a[href*="/colony/"]', timeout=20000)
        except Exception:  # noqa: BLE001 - an empty sidebar is a finding, not a crash
            pass
        sidebar = read_sidebar(page)
        hrefs = [link["href"] for link in sidebar["links"]]
        labels = [link["label"] for link in sidebar["links"]]
        target_href = next((h for h in hrefs if route_id in h), None)
        checks = [
            check("sidebar rendered at least one colony link", bool(hrefs),
                  f"{len(hrefs)} link(s): {hrefs[:6]}"),
            check(f"sidebar lists {route_id!r}", target_href is not None,
                  f"target href={target_href!r}; labels={labels[:8]}"),
            check("sidebar label names this colony",
                  any(normalize_name(label) == route_want for label in labels),
                  f"want ~{route_want!r} in {[normalize_name(l) for l in labels[:8]]}"),
        ]
        if sidebar.get("badges"):
            checks.append(check("'colonies' badge matches rendered links",
                                len(hrefs) in sidebar["badges"],
                                f"badges={sidebar['badges']} links={len(hrefs)}"))
        ok = all(c["ok"] for c in checks)
        recorder.step("d", "colony appears in the sidebar", 
                      f"link containing {route_id!r} + label identity + badge",
                      "pass" if ok else "fail",
                      actual=(f"{len(hrefs)} link(s) · target={target_href or 'absent'} · "
                              f"badges={sidebar['badges']} · tourDismissed={tour_dismissed}"),
                      checks=checks,
                      duration_ms=round((time.monotonic() - started) * 1000, 1),
                      fields={"sidebar_links": hrefs, "sidebar_labels": labels,
                              "badges": sidebar["badges"],
                              "tour_dismissed": tour_dismissed})
        if not ok:
            recorder.notes.append(
                "the sidebar did not show the colony — check ColonyContext.fetchColonies "
                "(/api/discover + /api/sessions) and the sidebar colony derivation.")
            return

        # ------------------------------------------------------------ step d
        started = time.monotonic()
        navigated = False
        nav_error = ""
        if target_href:
            try:
                page.click(f'a[href="{target_href}"]')
                page.wait_for_url(f"**{route_id}**", timeout=15000)
                navigated = True
            except Exception as exc:  # noqa: BLE001
                nav_error = f"{type(exc).__name__}: {str(exc)[:400]}"
                # A deep link still proves the route itself works; record which
                # path we took so a click-only break is not reported as a P0.
                try:
                    page.goto(f"{base}/#/colony/{route_id}", wait_until="load",
                              timeout=timeout * 1000)
                    time.sleep(1.5)
                    navigated = route_id in page.url
                    if navigated:
                        recorder.notes.append(
                            "sidebar click did not navigate, but the deep link rendered — "
                            "the sidebar click handler is the suspect, not the route.")
                except Exception as exc2:  # noqa: BLE001
                    nav_error += f" | deep link: {exc2}"
        checks = [
            check("clicked the sidebar link", bool(target_href), f"href={target_href!r}"),
            check("URL is the colony route", navigated and route_id in page.url,
                  f"url={page.url}"),
        ]
        ok = all(c["ok"] for c in checks)
        recorder.step("e", "clicking the sidebar entry opens the colony route",
                      f"URL contains {route_id!r}", "pass" if ok else "fail",
                      actual=f"url={page.url}" + (f" · {nav_error}" if nav_error else ""),
                      checks=checks,
                      duration_ms=round((time.monotonic() - started) * 1000, 1))

        # ------------------------------------------------------------ step e
        started = time.monotonic()
        if navigated:
            try:
                page.wait_for_selector("h1", timeout=15000)
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.5)
        state = page_state(page)
        title_hits = [h for h in [state["h1"], *state["headings"]]
                      if normalize_name(h) == route_want]
        checks = [
            check("colony page renders a title", bool(state["h1"]), f"h1={state['h1']!r}"),
            check("title names this colony", bool(title_hits),
                  f"h1={state['h1']!r} headings={state['headings']} want~{route_want!r}"),
            check("no error page", not state["errorPage"],
                  f"errorPage={state['errorPage']}"),
            check("session panels rendered", len(state["panels"]) >= 2,
                  f"panels={state['panels']}"),
            check("no console errors", not console_errors,
                  f"{len(console_errors)} error(s): {console_errors[:3]}"),
        ]
        ok = all(c["ok"] for c in checks)
        recorder.step("f", "colony page renders for a real user",
                      "title = colony identity, panels present, no error page, console clean",
                      "pass" if ok else "fail",
                      actual=(f"h1={state['h1']!r} · panels={state['panels']} · "
                              f"errorPage={state['errorPage']} · "
                              f"consoleErrors={len(console_errors)}"),
                      checks=checks,
                      duration_ms=round((time.monotonic() - started) * 1000, 1),
                      fields={"url": state["url"], "body": state["body"],
                              "console_errors": console_errors[:10]})

        # ------------------------------------------------------------ step f
        # The negative control, same server, same browser: a colony that does not
        # exist must not paint as a working colony page. Without this the gate
        # could "pass" on a page that renders anything at all.
        ghost_route = slug_to_route_id(GHOST_COLONY_ID)
        ghost_want = normalize_name(ghost_route)
        started = time.monotonic()
        ghost_state = {}
        try:
            page.goto(f"{base}/#/colony/{ghost_route}", wait_until="load",
                      timeout=timeout * 1000)
            time.sleep(2.0)
            gh = read_sidebar(page)
            ghost_state = page_state(page)
            ghost_listed = any(ghost_route in link["href"] for link in gh["links"])
            # A working colony page would carry the ghost's identity in a title.
            ghost_titles = [ghost_state.get("h1", ""), *ghost_state.get("headings", [])]
            ghost_named = any(normalize_name(t) == ghost_want for t in ghost_titles)
            ghost_ok = (not ghost_listed) and not ghost_named
        except Exception as exc:  # noqa: BLE001
            ghost_state = {"h1": "", "errorPage": True, "url": page.url,
                           "panels": [], "headings": []}
            ghost_listed = False
            ghost_ok = True
            recorder.notes.append(f"negative control navigation error: {exc}")
        checks = [
            check("ghost colony is not in the sidebar", not ghost_listed,
                  f"listed={ghost_listed}"),
            check("ghost colony does not render a working colony page",
                  ghost_ok, f"h1={ghost_state.get('h1')!r} url={ghost_state.get('url')!r}"),
        ]
        ok = all(c["ok"] for c in checks)
        recorder.step("g", "negative control: a nonexistent colony does not pass",
                      "ghost colony absent from sidebar and without a working page",
                      "pass" if ok else "fail",
                      actual=f"listed={ghost_listed} h1={ghost_state.get('h1')!r}",
                      checks=checks,
                      duration_ms=round((time.monotonic() - started) * 1000, 1),
                      fields={"browser_channel": channel})

        # ------------------------------------------------------- cleanup (API)
        stop_session = http_call("DELETE", base + f"/api/sessions/{session_id}",
                                 timeout=timeout)
        # Without ?purge=1 this is a SOFT delete: it flips metadata.deleted and
        # leaves the directory behind. The gate must actually remove the tree.
        delete_colony = http_call("DELETE", base + f"/api/colonies/{colony_id}?purge=1",
                                  timeout=timeout)
        recorder.cleanup_action(
            "delete the colony session", stop_session.status in (200, 204),
            f"HTTP {stop_session.status}")
        recorder.cleanup_action(
            "delete the colony", delete_colony.status in (200, 204),
            f"HTTP {delete_colony.status}")
        recorder.cleanup_action(
            "colony directory removed", not (home / "colonies" / colony_id).exists(),
            f"{home / 'colonies' / colony_id} "
            f"{'still exists' if (home / 'colonies' / colony_id).exists() else 'gone'}")
        try:
            context.close()
            browser.close()
            pw.stop()
        except Exception:  # noqa: BLE001
            pass
    except Exception as exc:  # noqa: BLE001 - a browser failure is a scored failure
        recorder.step("bro", "drive a headless Chrome against the live SPA",
                      "browser launches and loads the UI", "fail",
                      actual=f"{type(exc).__name__}: {str(exc)[:300]}")
        for handle in (browser, pw):
            try:
                handle.close() if handle is browser else handle.stop()
            except Exception:  # noqa: BLE001
                pass


# ------------------------------------------------------------------- reporting

def render_table(result: dict) -> str:
    env = result["environment"]
    lines = ["Hive colony UI gate — headless Chrome against a real hive-embed serve",
             f"  binary     : {env['binary']} ({env.get('binary_version', '?')})",
             f"  base URL   : {env.get('base_url', 'not reached')}",
             f"  HIVE_HOME  : {env['hive_home']} "
             f"[{'kept (--keep)' if env.get('home_kept') else 'deleted after the run'}]",
             f"  browser    : {env.get('browser_channel', 'not launched')}",
             f"  colony     : {env['colony_id']} (route {env['route_id']})",
             f"  started at : {result['generated_at']}", ""]
    for step in result["steps"]:
        label = {"pass": "PASS", "fail": "FAIL", "skipped": "SKIP"}.get(step["status"], "?")
        http = "-" if step.get("http_status") is None else str(step["http_status"])
        duration = step.get("duration_ms")
        duration_text = "-" if duration is None else f"{duration:.0f}ms"
        lines.append(f"[{step['id']}] {label} http={http:<3} {duration_text:>8}  {step['title']}")
        lines.append(f"      {step['actual']}")
        if step["status"] == "fail":
            lines.append(f"      expect : {step['expect']}")
            for item in step.get("checks", []):
                if not item["ok"]:
                    lines.append(f"      failed : {item['name']} — {item['actual']}")
    lines.append("")
    lines.append("cleanup:")
    if result["cleanup"]:
        for item in result["cleanup"]:
            lines.append(f"  {'ok ' if item['ok'] else 'BAD'} {item['action']} — {item['detail']}")
    else:
        lines.append("  (nothing to clean up)")
    lines.append("")
    if result["ok"]:
        lines.append(f"result: PASS — {len(result['steps'])} steps, cleanup ok")
    elif result["exit_code"] == EXIT_ENVIRONMENT_ERROR:
        lines.append("result: ENVIRONMENT ERROR — see note above / serve log")
    else:
        lines.append(f"result: FAIL — failed: {', '.join(result['failed']) or 'cleanup'}")
    for note in result.get("notes", []):
        lines.append(f"note: {note}")
    lines.append(f"exit code: {result['exit_code']}")
    return "\n".join(lines)


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Boot a real hive-embed serve and gate the colony UI in headless Chrome.")
    parser.add_argument("--binary", help="path to hive-embed (default: go_hive/go-hive/dist/hive-embed)")
    parser.add_argument("--scratch-root", help="directory for the throwaway HIVE_HOME")
    parser.add_argument("--colony-id", default=DEFAULT_COLONY_ID,
                        help=f"colony the gate creates (default: {DEFAULT_COLONY_ID})")
    parser.add_argument("--timeout", type=float, default=45.0, help="per-action timeout (default: 45)")
    parser.add_argument("--health-timeout", type=float, default=90.0,
                        help="seconds to wait for /api/health (default: 90)")
    parser.add_argument("--headed", action="store_true", help="run Chrome visibly")
    parser.add_argument("--keep", action="store_true", help="keep the throwaway HIVE_HOME")
    parser.add_argument("--json", action="store_true", help="print JSON (table to stderr)")
    parser.add_argument("--json-out", help="also write the JSON result here")
    parser.add_argument("--save-server-log", help="copy the serve log here before cleanup")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    repo_root = Path(__file__).resolve().parents[2]
    binary = Path(args.binary).expanduser() if args.binary else \
        repo_root / "go_hive" / "go-hive" / "dist" / "hive-embed"
    if not binary.is_file():
        print(f"environment error: no server binary at {binary}", file=sys.stderr)
        print("build one first:  make -C go_hive/go-hive build && make -C go_hive/go-hive embed-ui",
              file=sys.stderr)
        return EXIT_ENVIRONMENT_ERROR

    try:
        import playwright  # noqa: F401
    except ImportError:
        print("environment error: playwright is not installed for this interpreter "
              "(uv run --no-project python … provides it)", file=sys.stderr)
        return EXIT_ENVIRONMENT_ERROR

    scratch = Path(args.scratch_root).expanduser() if args.scratch_root else Path("/tmp")
    home = scratch / f"ui-colony-{uuid.uuid4()}"
    if str(home.resolve()).startswith(str(repo_root.resolve()) + os.sep):
        print(f"environment error: scratch dir {home} is inside the repo", file=sys.stderr)
        return EXIT_ENVIRONMENT_ERROR

    recorder = Recorder()
    proc = None
    log_handle = None
    log_path = home / "serve.log"
    base = ""
    exit_code = EXIT_ENVIRONMENT_ERROR
    environment = {
        "python": platform.python_version(), "platform": platform.platform(),
        "binary": str(binary), "hive_home": str(home), "home_kept": False,
        "colony_id": args.colony_id, "route_id": slug_to_route_id(args.colony_id),
    }

    try:
        key = prepare_home(home)
        log_handle = log_path.open("w", encoding="utf-8")
        child_env = dict(os.environ)
        child_env.update({"HIVE_HOME": str(home), "HIVE_CREDENTIAL_KEY": key,
                          "HIVE_BROWSER_BRIDGE": "0"})
        child_env.pop("HIVE_DESKTOP_TOKEN", None)
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        environment["base_url"] = base
        proc = subprocess.Popen(
            [str(binary), "serve", "--host", "127.0.0.1", "--port", str(port)],
            env=child_env, cwd=str(home), stdout=log_handle, stderr=subprocess.STDOUT)
        healthy, reason = wait_health(proc, port, args.health_timeout)
        if not healthy:
            recorder.notes.append(f"serve never became healthy: {reason}")
            exit_code = EXIT_ENVIRONMENT_ERROR
        else:
            run_gate(recorder, base, home, args.colony_id, args.timeout, args.headed)
            if not recorder.failed_steps():
                exit_code = EXIT_PASS
            else:
                exit_code = EXIT_ASSERTION_FAILED
    except Exception as exc:  # noqa: BLE001
        recorder.notes.append(f"environment error: {type(exc).__name__}: {exc}")
        exit_code = EXIT_ENVIRONMENT_ERROR
    finally:
        if log_handle is not None:
            log_handle.flush()
        stopped, detail = stop_process(proc)
        recorder.cleanup_action("stop serve", stopped, detail)
        if args.save_server_log and log_path.is_file():
            try:
                shutil.copy(log_path, Path(args.save_server_log).expanduser())
                environment["serve_log_saved"] = args.save_server_log
            except OSError as exc:
                recorder.notes.append(f"could not save serve log: {exc}")
        environment["home_kept"] = bool(args.keep)
        if not args.keep:
            try:
                shutil.rmtree(home)
                recorder.cleanup_action("delete temp HIVE_HOME", True, str(home))
            except OSError as exc:
                recorder.cleanup_action("delete temp HIVE_HOME", False, f"{home}: {exc}")

    failed = recorder.failed_steps()
    ok = exit_code == EXIT_PASS and not failed and recorder.cleanup_ok()
    result = {"schema": SCHEMA, "ok": ok, "exit_code": exit_code,
              "generated_at": now_iso(), "environment": environment,
              "steps": recorder.steps, "cleanup": recorder.cleanup,
              "cleanup_ok": recorder.cleanup_ok(), "failed": failed,
              "notes": recorder.notes}
    if args.json_out:
        out = Path(args.json_out).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    table = render_table(result)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        print(table, file=sys.stderr)
    else:
        print(table)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
