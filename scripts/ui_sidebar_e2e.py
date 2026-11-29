#!/usr/bin/env python3
"""UI-sidebar release gate: a colony must render in the sidebar AND on its page.

Complements `journey_e2e.py`. That gate proves the API accepts a colony; its
step e only asserts `GET /colony/<id>` returns text/html. This is a hash-router
SPA, so the server returns the SAME shell document for /colony/<anything> —
step e therefore passes even for a colony that does not exist. This gate closes
that hole by driving a real browser and asserting what a user actually sees.

Journey:
  a. boot the prebuilt binary on a free port with a throwaway HIVE_HOME
  b. create a fresh colony                      POST /api/sessions
  c. load / and read the sidebar                 real Chrome, no direct nav
  d. the sidebar lists the colony                link href + visible text
  e. clicking that link opens the colony page    URL changes to the colony route
  f. the colony page renders that colony         <h1> + queen, no error page
  g. cross-check API and disk                    tools-index + metadata.json
  h. NEGATIVE CONTROL                            a bogus colony id must NOT
                                                 appear in the sidebar, and its
                                                 page must not render a colony

Step h is why this is a gate and not a rubber stamp: if the sidebar assertion
would pass for any id, h fails.

Exit codes:
  0 = every step passed and cleanup succeeded
  1 = journey failed
  2 = environment error (no browser, binary missing, server never healthy, ...)

Usage:
  uv run --no-project python go_hive/scripts/ui_sidebar_e2e.py
  uv run --no-project python go_hive/scripts/ui_sidebar_e2e.py \\
      --binary /path/to/dist/hive-embed --json --json-out /tmp/ui.json
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from journey_e2e import (  # noqa: E402 - reuse the proven boot/HTTP helpers
    DISABLE_BROWSER_BRIDGE_ENV,
    EXIT_ENVIRONMENT_ERROR,
    EXIT_JOURNEY_FAILED,
    EXIT_PASS,
    Recorder,
    binary_version,
    check,
    default_binary,
    free_port,
    http_call,
    prepare_home,
    resolve_scratch_root,
    sha256_file,
    stop_process,
    wait_health,
)

SCHEMA = "hive.ui-sidebar-e2e/v1"


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def slug_to_route_id(slug: str) -> str:
    """Mirror of the frontend's slugToColonyId (src/lib/colony-registry.ts)."""
    route = slug.replace("_", "-")
    if route.startswith("email-"):
        route = route[len("email-"):]
    if route.endswith("-agent"):
        route = route[:-len("-agent")]
    return route


def require_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print(
            "environment error: playwright is not importable.\n"
            "  install:  pip install playwright   (the browser itself is your installed Chrome;\n"
            "  no `playwright install` download is needed when channel='chrome' works)",
            file=sys.stderr,
        )
        sys.exit(EXIT_ENVIRONMENT_ERROR)
    return sync_playwright


def launch_chrome(playwright, headless: bool):
    """Prefer the user's installed Chrome; fall back to Playwright's bundle.

    channel='chrome' needs no browser download, which is what makes this gate
    runnable on a machine that has Chrome but never ran `playwright install`.
    """
    attempts = [
        ("installed Chrome (channel='chrome')", {"channel": "chrome"}),
        ("playwright chromium bundle", {}),
    ]
    errors = []
    for label, kwargs in attempts:
        try:
            browser = playwright.chromium.launch(headless=headless, **kwargs)
            return browser, label
        except Exception as exc:  # noqa: BLE001 - try the next candidate
            errors.append(f"{label}: {type(exc).__name__}: {str(exc)[:200]}")
    raise RuntimeError("no usable browser:\n  " + "\n  ".join(errors))


def sidebar_colony_hrefs(page, base: str) -> list[str]:
    """Every colony link in the rail, read from a DOM that is fully rendered."""
    page.goto(base + "/", wait_until="domcontentloaded", timeout=45000)
    # The sidebar rebuilds from /discover + /sessions after mount; wait for a
    # colony link rather than sleeping blindly.
    try:
        page.wait_for_selector("a[href*='/colony/']", timeout=20000)
    except Exception:  # noqa: BLE001 - an empty sidebar is a legitimate outcome
        pass
    return page.eval_on_selector_all(
        "a[href*='/colony/']",
        "els => [...new Set(els.map(e => e.getAttribute('href') || ''))]",
    )


def page_state(page) -> dict:
    return page.evaluate(
        """() => {
            const h1 = [...document.querySelectorAll('h1')].map(e => e.textContent.trim());
            const body = document.body ? (document.body.innerText || '') : '';
            return {
                url: location.href,
                h1,
                bodyHead: body.slice(0, 700),
                hasError: /\\b404\\b|not found|something went wrong|出错了|加载失败/i.test(body),
            };
        }"""
    )


def run_journey(recorder: Recorder, base: str, home: Path, colony_slug: str,
                headless: bool) -> dict:
    sync_playwright = require_playwright()
    route_id = slug_to_route_id(colony_slug)
    bogus_slug = f"uigate_bogus_{uuid.uuid4().hex[:8]}"
    bogus_route = slug_to_route_id(bogus_slug)
    context: dict = {"route_id": route_id, "bogus_route": bogus_route}

    # ---------------------------------------------------------------- step a
    health = http_call("GET", base + "/api/health", timeout=10.0)
    ok = health.status == 200
    recorder.step(
        "a", "server is healthy", "HTTP 200 /api/health",
        "pass" if ok else "fail", response=health,
        checks=[check("GET /api/health is 200", ok, f"HTTP {health.status}")],
    )
    if not ok:
        return context

    # ---------------------------------------------------------------- step b
    profiles = http_call("GET", base + "/api/queen/profiles", timeout=20.0)
    body = profiles.json if isinstance(profiles.json, dict) else {}
    queens = body.get("queens") or body.get("profiles") or []
    queen_ids = [q.get("id") for q in queens if isinstance(q, dict) and q.get("id")]
    payload = {"colony_id": colony_slug, "queen_name": queen_ids[0] if queen_ids else "",
               "initial_phase": "colony"}
    created = http_call("POST", base + "/api/sessions", payload, timeout=30.0)
    cbody = created.json if isinstance(created.json, dict) else {}
    ok = (created.status == 201 and bool(cbody.get("session_id"))
          and cbody.get("colony_id") == colony_slug)
    recorder.step(
        "b", f"create colony {colony_slug!r}", "HTTP 201 + session bound to colony",
        "pass" if ok else "fail", response=created,
        actual=f"HTTP {created.status} · colony_id={cbody.get('colony_id')!r} · "
               f"session_id={cbody.get('session_id')!r}",
        checks=[
            check("HTTP status is 201", created.status == 201, f"HTTP {created.status}"),
            check("colony_id echoes the slug", cbody.get("colony_id") == colony_slug,
                  f"colony_id={cbody.get('colony_id')!r}"),
            check("route id derives from the slug", route_id == slug_to_route_id(colony_slug),
                  f"{colony_slug!r} -> {route_id!r}"),
        ],
    )
    if not ok:
        return context
    context["session_id"] = cbody.get("session_id", "")
    time.sleep(1.5)  # let /discover pick the new colony up off disk

    # ---------------------------------------------------------------- steps c-f
    with sync_playwright() as playwright:
        browser, browser_label = launch_chrome(playwright, headless)
        context["browser"] = browser_label
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            # --- c: sidebar, loaded from the root with no direct navigation
            hrefs = sidebar_colony_hrefs(page, base)
            listing = page.inner_text("body") if page.query_selector("body") else ""
            route_hit = [h for h in hrefs if route_id in h]
            text_hit = colony_slug.replace("_", " ") in listing.lower() or route_id in listing
            ok = bool(route_hit)
            recorder.step(
                "c", "sidebar lists the new colony",
                f"a link whose href contains {route_id!r}",
                "pass" if ok else "fail",
                actual=(f"{len(hrefs)} colony link(s); hrefs={hrefs[:8]}"
                        + ("" if route_hit else " · NEW COLONY ABSENT")),
                checks=[
                    check("sidebar rendered colony links", len(hrefs) > 0,
                          f"{len(hrefs)} link(s)"),
                    check("sidebar links to the new colony", bool(route_hit),
                          f"match={route_hit}"),
                    check("colony name is visible in the rail", bool(text_hit),
                          f"route_id {route_id!r} in visible text"),
                ],
                fields={"colony_links": hrefs},
            )
            context["sidebar_ok"] = ok

            # --- d: clicking the sidebar entry navigates to the colony page
            if ok:
                page.click(f"a[href*='{route_id}']")
                page.wait_for_url(f"**{route_id}**", timeout=15000)
                state = page_state(page)
                ok = route_id in state["url"]
                recorder.step(
                    "d", "clicking the sidebar entry opens the colony page",
                    f"URL contains {route_id!r}",
                    "pass" if ok else "fail",
                    actual=f"url={state['url']}",
                    checks=[check("URL is the colony route", ok, state["url"])],
                )
            else:
                recorder.step("d", "clicking the sidebar entry opens the colony page",
                              f"URL contains {route_id!r}", "skipped",
                              actual="skipped: sidebar did not list the colony")

            # --- e: the colony page actually renders this colony
            page.goto(f"{base}/#{'/colony/' + route_id}", wait_until="domcontentloaded",
                      timeout=45000)
            page.wait_for_selector("h1", timeout=20000)
            time.sleep(1.5)
            state = page_state(page)
            h1_text = " ".join(state["h1"]).strip()
            expects = [t for t in (colony_slug.replace("_", " "), route_id) if t]
            ok = bool(h1_text) and not state["hasError"] and any(
                t.lower() in h1_text.lower() for t in expects
            )
            recorder.step(
                "e", "colony page renders the colony",
                "non-empty <h1> naming the colony, no error page",
                "pass" if ok else "fail",
                actual=f"h1={h1_text!r} · errorPage={state['hasError']} · url={state['url']}",
                checks=[
                    check("<h1> is non-empty", bool(h1_text), f"h1={h1_text!r}"),
                    check("<h1> names the colony",
                          any(t.lower() in h1_text.lower() for t in expects),
                          f"h1={h1_text!r} expects one of {expects}"),
                    check("page is not an error page", not state["hasError"],
                          f"errorPage={state['hasError']}"),
                ],
                fields={"h1": h1_text, "body_head": state["bodyHead"]},
            )
            context["page_ok"] = ok

            # --- f: NEGATIVE CONTROL — the assertion must be able to fail
            bogus_hrefs = [h for h in sidebar_colony_hrefs(page, base) if bogus_route in h]
            page.goto(f"{base}/#{'/colony/' + bogus_route}", wait_until="domcontentloaded",
                      timeout=45000)
            time.sleep(2.0)
            bogus_state = page_state(page)
            bogus_h1 = " ".join(bogus_state["h1"]).strip()
            # A nonexistent colony must not be listed, and must not render a
            # page whose <h1> names it.
            ok = (not bogus_hrefs) and not (bogus_route.lower() in bogus_h1.lower()
                                            and bogus_h1)
            recorder.step(
                "f", "NEGATIVE CONTROL: phantom colony stays absent",
                "bogus id is not in the sidebar and not titled on its page",
                "pass" if ok else "fail",
                actual=(f"sidebar hits={bogus_hrefs} · phantom page h1={bogus_h1!r}")
                       + ("" if ok else " · ASSERTION HAS NO TEETH"),
                fields={"bogus_sidebar_hits": bogus_hrefs, "bogus_h1": bogus_h1},
            )
            context["negative_ok"] = ok
            context["page_errors"] = errors[:5]
        finally:
            browser.close()

    # ---------------------------------------------------------------- step g
    index = http_call("GET", base + "/api/colonies/tools-index", timeout=20.0)
    ibody = index.json if isinstance(index.json, dict) else {}
    listed = next((c for c in (ibody.get("colonies") or [])
                   if isinstance(c, dict) and c.get("name") == colony_slug), None)
    meta_path = home / "colonies" / colony_slug / "metadata.json"
    meta = {}
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {}
    ok = listed is not None and meta.get("name") == colony_slug
    recorder.step(
        "g", "API and disk agree with the UI",
        "tools-index lists the colony and metadata.json matches",
        "pass" if ok else "fail", response=index,
        actual=(f"tools-index {'listed' if listed else 'NOT listed'} · "
                f"metadata.json {'present' if meta else 'missing'}"
                + (f" · created_at={meta.get('created_at')}" if meta else "")),
        checks=[
            check("GET /api/colonies/tools-index lists the colony", listed is not None,
                  f"HTTP {index.status}, "
                  f"{'listed' if listed else 'not listed'}"),
            check("metadata.json exists", meta_path.is_file(), str(meta_path)),
            check("metadata.json name matches", meta.get("name") == colony_slug,
                  f"name={meta.get('name')!r}"),
        ],
        fields={"created_at": meta.get("created_at")},
    )
    return context


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="UI sidebar + colony-page gate")
    parser.add_argument("--binary", help="prebuilt hive-embed (default: <repo>/dist/hive-embed)")
    parser.add_argument("--scratch-root", help="parent dir for the throwaway HIVE_HOME")
    parser.add_argument("--colony-id", default=f"uigate_{datetime.now().strftime('%H%M%S')}",
                        help="slug for the colony this run creates")
    parser.add_argument("--health-timeout", type=float, default=90.0)
    parser.add_argument("--headful", action="store_true", help="show the browser window")
    parser.add_argument("--keep", action="store_true", help="keep the throwaway HIVE_HOME")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--json-out", help="also write the machine-readable result here")
    parser.add_argument("--screenshot-dir", help="save sidebar/colony/phantom screenshots here")
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[2]
    binary = Path(args.binary).expanduser() if args.binary else default_binary(repo_root)
    if not binary.is_file():
        print(f"environment error: no server binary at {binary}", file=sys.stderr)
        return EXIT_ENVIRONMENT_ERROR

    try:
        scratch_root = resolve_scratch_root(args)
    except OSError as exc:
        print(f"environment error: cannot prepare scratch root: {exc}", file=sys.stderr)
        return EXIT_ENVIRONMENT_ERROR

    home = scratch_root / f"uigate-{uuid.uuid4()}"
    if str(home.resolve()).startswith(str(repo_root.resolve()) + os.sep):
        print(f"environment error: scratch dir {home} is inside the repo; "
              f"pick --scratch-root outside it", file=sys.stderr)
        return EXIT_ENVIRONMENT_ERROR

    recorder = Recorder()
    proc = None
    log_handle = None
    log_path = home / "serve.log"
    exit_code = EXIT_ENVIRONMENT_ERROR
    base = ""
    result = {
        "schema": SCHEMA, "started_at": now_iso(), "colony_slug": args.colony_id,
        "route_id": slug_to_route_id(args.colony_id),
        "environment": {
            "repo_root": str(repo_root), "binary": str(binary),
            "binary_version": binary_version(binary),
            "binary_sha256": sha256_file(binary), "hive_home": str(home),
            "serve_browser_bridge": "disabled (HIVE_BROWSER_BRIDGE=0)",
        },
    }

    try:
        credential_key = prepare_home(home)
        log_handle = log_path.open("w", encoding="utf-8")
        child_env = dict(os.environ)
        child_env.update({"HIVE_HOME": str(home), "HIVE_CREDENTIAL_KEY": credential_key})
        child_env.update(DISABLE_BROWSER_BRIDGE_ENV)
        child_env.pop("HIVE_DESKTOP_TOKEN", None)

        healthy = False
        reason = ""
        for _ in range(3):
            port = free_port()
            base = f"http://127.0.0.1:{port}"
            result["environment"]["base_url"] = base
            proc = subprocess.Popen(
                [str(binary), "serve", "--host", "127.0.0.1", "--port", str(port)],
                env=child_env, cwd=str(home),
                stdout=log_handle, stderr=subprocess.STDOUT,
            )
            healthy, reason = wait_health(proc, port, args.health_timeout)
            if healthy:
                break
            log_handle.flush()
            stop_process(proc)
            proc = None
            tail = (log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
                    if log_path.is_file() else "")
            if "address already in use" in tail:
                continue
            reason = f"{reason}\n--- serve log tail ---\n{tail}"
            break

        if not healthy:
            print(f"environment error: serve never became healthy: {reason}", file=sys.stderr)
            exit_code = EXIT_ENVIRONMENT_ERROR
        else:
            try:
                context = run_journey(recorder, base, home, args.colony_id, not args.headful)
                result["checks"] = {k: v for k, v in context.items()
                                    if k.endswith("_ok") or k in ("route_id", "browser")}
            except Exception as exc:  # noqa: BLE001
                import traceback
                traceback.print_exc()
                recorder.step("x", "journey completed", "no exception", "fail",
                              actual=f"{type(exc).__name__}: {exc}")
            finally:
                if proc is not None and proc.poll() is None and base:
                    stopped, detail = stop_process(proc)
                    recorder.cleanup_action("stop serve process", stopped, detail)
            exit_code = EXIT_PASS if not recorder.failed_steps() else EXIT_JOURNEY_FAILED
    finally:
        if proc is not None and proc.poll() is None:
            stopped, detail = stop_process(proc)
            recorder.cleanup_action("stop serve process", stopped, detail)
        if log_handle is not None:
            try:
                log_handle.close()
            except OSError:
                pass
        if not args.keep:
            try:
                shutil.rmtree(home, ignore_errors=True)
            except OSError:
                pass

    result.update({
        "finished_at": now_iso(),
        "status": "pass" if exit_code == EXIT_PASS else "fail",
        "steps": recorder.steps,
        "cleanup": recorder.cleanup,
        "notes": recorder.notes,
        "failed_steps": recorder.failed_steps(),
        "exit_code": exit_code,
    })

    if args.json_out:
        Path(args.json_out).expanduser().write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        width = max((len(s["title"]) for s in recorder.steps), default=10)
        print(f"\nUI sidebar + colony-page gate — {result['route_id']}\n")
        print(f"{'id':<3} {'step':<{width}}  {'result':<8} actual")
        print("-" * (width + 52))
        for step in recorder.steps:
            print(f"{step['id']:<3} {step['title']:<{width}}  "
                  f"{step['status'].upper():<8} {step['actual'][:110]}")
        for item in recorder.cleanup:
            print(f"    cleanup: {item['action']} — {'ok' if item['ok'] else 'FAILED'}")
        print(f"\n{result['status'].upper()}  (exit {exit_code})")
        if recorder.notes:
            for note in recorder.notes:
                print(f"note: {note}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
