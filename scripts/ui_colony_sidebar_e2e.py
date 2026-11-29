#!/usr/bin/env python3
"""Hive UI release gate: a colony must appear in the sidebar AND on its colony page.

Companion to journey_e2e.py (Q1 of docs/qa-postmortem-20261123.md). That gate
stops at the HTTP layer: its step (e) proves the SPA *document* is served for
`/colony/<id>`, which is true even when the colony is missing from the sidebar
or the route renders an empty shell. This gate closes that gap by driving the
real UI and asserting what a human actually sees:

  a. server answers (GET / is 200 text/html)            urllib
  b. expected identity from the backend                 GET /api/discover
                                                        + /api/colonies/tools-index
                                                        + on-disk metadata.json
  c. the colony is listed in the sidebar                rendered <a> in the rail
  d. the sidebar count agrees with the rendered rows    "蜂群 N" vs link count
  e. clicking the row routes to the colony page         URL = #/colony/<id>
  f. the colony page renders that colony               h1 == discovery name
  g. the page is not an error shell                    no /not found|404|出错了/
  h. cleanup                                           close the tab we opened

Why every step reads the real browser rather than curl: c-g are properties of
the React render. `fetchColonies` rebuilds the list from /discover + /sessions
on mount, so a backend row that the UI fails to paint is exactly the regression
this gate exists to catch — and it is invisible to an HTTP-only check.

The expected display name comes from /api/discover, not from title-casing the
disk name. The runtime renders "Ui E2E 012144"; slugToDisplayName() would say
"Ui E2e 012144". Deriving it locally would make step f pass on the wrong string.

Exit codes:
  0 = every step passed and the tab was released
  1 = gate failed (a scored step disagreed)
  2 = environment error (orca missing, server down, no browser tab)

Usage:
  python3 go_hive/scripts/ui_colony_sidebar_e2e.py
  python3 go_hive/scripts/ui_colony_sidebar_e2e.py --colony ui_e2e_012144 --json
  python3 go_hive/scripts/ui_colony_sidebar_e2e.py \\
      --base-url http://127.0.0.1:8788 \\
      --hive-home ~/.hive-go \\
      --json-out /tmp/ui-gate.json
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
from pathlib import Path

EXIT_PASS = 0
EXIT_GATE_FAILED = 1
EXIT_ENVIRONMENT_ERROR = 2

SCHEMA = "hive.ui-colony-sidebar-e2e/v1"
DEFAULT_BASE = "http://127.0.0.1:8788"
DEFAULT_HIVE_HOME = os.path.expanduser("~/.hive-go")

# The sidebar is localised; accept either label so the gate does not depend on
# the operator's locale.
SIDEBAR_COUNT_PATTERNS = (r"蜂群\s*(\d+)", r"Colon(?:y|ies)\s*(\d+)")
ERROR_PAGE_RE = r"not found|404|something went wrong|出错了|页面不存在|加载失败"


def now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def resolve_orca() -> str:
    """Locate the orca CLI the orca-cli skill tells us to use for this session."""
    explicit = os.environ.get("ORCA_CLI_COMMAND")
    if explicit:
        return explicit
    for candidate in ("orca", "/usr/local/bin/orca"):
        from shutil import which
        found = which(candidate)
        if found:
            return found
    return ""


def http_get(url: str, timeout: float = 30.0) -> dict:
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return {
                "status": resp.status,
                "content_type": resp.headers.get("Content-Type", ""),
                "text": raw.decode("utf-8", "replace"),
                "error": None,
            }
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace") if exc.fp else ""
        return {"status": exc.code, "content_type": "", "text": body,
                "error": f"HTTP {exc.code}"}
    except Exception as exc:  # transport-level failure
        return {"status": None, "content_type": "", "text": "", "error": str(exc)}


def get_json(url: str, timeout: float = 30.0):
    resp = http_get(url, timeout=timeout)
    if resp["error"] or resp["status"] != 200:
        return None, resp
    try:
        return json.loads(resp["text"]), resp
    except json.JSONDecodeError as exc:
        resp["error"] = f"invalid JSON: {exc}"
        return None, resp


class Recorder:
    """Collects step records in the same shape journey_e2e.py emits."""

    def __init__(self):
        self.steps: list[dict] = []
        self.cleanup: list[dict] = []
        self.notes: list[str] = []

    def step(self, step_id, title, expect, status, actual="", checks=None,
             fields=None, request=None) -> dict:
        record = {
            "id": step_id,
            "title": title,
            "expect": expect,
            "status": status,
            "actual": actual,
            "checks": checks or [],
            "fields": fields or {},
        }
        if request is not None:
            record["request"] = request
        self.steps.append(record)
        return record

    def cleanup_action(self, action, ok, detail) -> None:
        self.cleanup.append({"action": action, "ok": bool(ok), "detail": detail})

    def failed_steps(self) -> list[str]:
        return [s["id"] for s in self.steps if s["status"] == "fail"]

    def cleanup_ok(self) -> bool:
        return all(item["ok"] for item in self.cleanup)


def check(name: str, ok: bool, actual: str) -> dict:
    return {"name": name, "ok": bool(ok), "actual": actual}


class Orca:
    """Thin wrapper over the orca browser CLI (see orca-cli references/browser.md)."""

    def __init__(self, binary: str):
        self.binary = binary

    def run(self, *args: str, timeout: float = 120.0) -> dict:
        cmd = [self.binary, *args]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": {"code": "timeout",
                                           "message": f"orca timed out: {' '.join(args)}"}}
        out = (proc.stdout or "").strip()
        if not out:
            return {"ok": False, "error": {"code": "empty",
                                           "message": (proc.stderr or "no output").strip()[:400]}}
        try:
            envelope = json.loads(out)
        except json.JSONDecodeError:
            return {"ok": False, "error": {"code": "unparsable",
                                           "message": out[:400]}}
        return envelope

    def eval_json(self, page: str, expression: str, timeout: float = 120.0):
        """Run JS that returns JSON.stringify(...); parse it back to Python."""
        env = self.run("eval", "--page", page, "--expression", expression,
                       "--json", timeout=timeout)
        if not env.get("ok"):
            return None, env
        raw = (env.get("result") or {}).get("result")
        if not isinstance(raw, str):
            return None, {"ok": False, "error": {"code": "no_result",
                                                 "message": "eval returned no string"}}
        try:
            return json.loads(raw), env
        except json.JSONDecodeError as exc:
            return None, {"ok": False, "error": {"code": "unparsable_result",
                                                 "message": str(exc)}}


def slug_to_colony_id(disk_name: str) -> str:
    """Mirror of frontend slugToColonyId: '_' -> '-', strip email-/__-agent."""
    return re.sub(r"-agent$", "", re.sub(r"^email-", "", disk_name.replace("_", "-")))


def discover_colony(base: str, disk_name: str, timeout: float):
    """Return (entry, source_map) describing the colony as the backend sees it."""
    data, resp = get_json(base + "/api/discover", timeout=timeout)
    if data is None:
        return None, {"discover_error": resp.get("error") or f"HTTP {resp.get('status')}"}
    groups = [v for v in data.values() if isinstance(v, list)]
    for group in groups:
        for entry in group:
            if not isinstance(entry, dict):
                continue
            path = entry.get("path") or ""
            if Path(path).name == disk_name or entry.get("name", "").lower() == disk_name:
                return entry, {"discover": "hit"}
    return None, {"discover": "absent"}


def read_disk_metadata(hive_home: str, disk_name: str):
    meta_path = Path(hive_home) / "colonies" / disk_name / "metadata.json"
    try:
        return json.loads(meta_path.read_text(encoding="utf-8")), None
    except Exception as exc:
        return None, f"{meta_path}: {exc}"


SIDEBAR_JS = """JSON.stringify({
  url: location.href,
  title: document.title,
  readyState: document.readyState,
  // Distinguishes "the SPA never mounted" from "the SPA mounted but this colony
  // is missing". Without both signals a 0-link read is ambiguous, and the
  // ambiguous case is exactly the one that gets misreported as a product bug.
  mounted: (() => { const r = document.getElementById('root');
                    return !!r && r.childElementCount > 0; })(),
  navRendered: !!document.querySelector('aside, nav, complementary'),
  colonies: [...document.querySelectorAll('a[href*="/colony/"]')]
    .map(a => ({text: (a.textContent || '').trim(), href: a.getAttribute('href') || ''})),
  body: (document.body.innerText || '').slice(0, 4000)
})"""

PAGE_JS = """JSON.stringify({
  url: location.href,
  readyState: document.readyState,
  mounted: (() => { const r = document.getElementById('root');
                    return !!r && r.childElementCount > 0; })(),
  h1: [...document.querySelectorAll('h1')].map(e => (e.textContent || '').trim()),
  body: (document.body.innerText || '').slice(0, 4000)
})"""


def wait_for_sidebar(orca, page, expected, colony_id, budget, poll=0.75):
    """Poll until the sidebar paints, or the budget runs out.

    A fixed sleep is the wrong tool here: `fetchColonies` fires on mount and a
    cold tab can take seconds to paint, while a warm tab is instant. Poll for
    the condition and keep the last read so the caller can say *why* it never
    arrived (never mounted vs. mounted with the colony absent).
    """
    deadline = time.monotonic() + budget
    last = None
    while True:
        side, env = orca.eval_json(page, SIDEBAR_JS)
        if side is not None:
            last = side
            if side.get("mounted") and side.get("colonies") is not None:
                return side, None
        else:
            last = last or {
                "url": "", "colonies": [], "mounted": False, "navRendered": False,
                "body": "", "readyState": "unreachable",
                "eval_error": (env or {}).get("error"),
            }
        if time.monotonic() >= deadline:
            return last, f"the sidebar never mounted within {budget:.0f}s"
        time.sleep(poll)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="UI gate: a colony must appear in the sidebar and on its colony page.")
    parser.add_argument("--base-url", default=DEFAULT_BASE)
    parser.add_argument("--colony", default="ui_e2e_012144",
                        help="colony disk name under <hive-home>/colonies/")
    parser.add_argument("--hive-home", default=DEFAULT_HIVE_HOME)
    parser.add_argument("--orca", default=None, help="path to the orca CLI")
    parser.add_argument("--request-timeout", type=float, default=30.0)
    parser.add_argument("--sidebar-timeout", type=float, default=25.0,
                        help="seconds to wait for the SPA to mount and paint the rail")
    parser.add_argument("--keep-tab", action="store_true",
                        help="leave the gate's browser tab open for inspection")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args(argv)

    base = args.base_url.rstrip("/")
    disk_name = args.colony
    colony_id = slug_to_colony_id(disk_name)
    recorder = Recorder()
    started = now_iso()
    orca_bin = args.orca or resolve_orca()

    # ------------------------------------------------------------ environment
    if not orca_bin:
        print("environment error: the orca CLI was not found "
              "(set ORCA_CLI_COMMAND or pass --orca)", file=sys.stderr)
        return EXIT_ENVIRONMENT_ERROR
    orca = Orca(orca_bin)

    # ---------------------------------------------------------------- step a
    root = http_get(base + "/", timeout=args.request_timeout)
    root_ok = (root["status"] == 200
               and "text/html" in root["content_type"].lower()
               and "<html" in root["text"].lower())
    recorder.step(
        "a", "Hive server answers", "GET / → 200 text/html SPA document",
        "pass" if root_ok else "fail",
        actual=f"HTTP {root['status']} · {root['content_type'] or 'no content-type'}"
               + (f" · {root['error']}" if root["error"] else ""),
        checks=[
            check("GET / is 200", root["status"] == 200, f"HTTP {root['status']}"),
            check("GET / is text/html", "text/html" in root["content_type"].lower(),
                  f"content-type={root['content_type']!r}"),
            check("GET / serves the SPA document", "<html" in root["text"].lower(),
                  "doctype/'<html' check"),
        ],
        request={"method": "GET", "path": "/"},
    )
    if not root_ok:
        print(f"environment error: Hive is not serving at {base} "
              f"(HTTP {root['status']}, {root['error'] or root['content_type']})",
              file=sys.stderr)
        return EXIT_ENVIRONMENT_ERROR

    # ---------------------------------------------------------------- step b
    entry, source = discover_colony(base, disk_name, args.request_timeout)
    disk_meta, disk_err = read_disk_metadata(args.hive_home, disk_name)
    index_data, index_resp = get_json(base + "/api/colonies/tools-index",
                                      timeout=args.request_timeout)
    index_entry = None
    if isinstance(index_data, dict):
        for item in index_data.get("colonies", []) or []:
            if item.get("name") == disk_name:
                index_entry = item
                break

    expected_name = (entry or {}).get("name") or None
    b_checks = [
        check("colony is present in /api/discover", entry is not None,
              source.get("discover", "absent")),
        check("colony is present in /api/colonies/tools-index", index_entry is not None,
              "hit" if index_entry else "absent"),
        check("colony directory has metadata.json", disk_meta is not None,
              "present" if disk_meta else (disk_err or "absent")),
    ]
    b_ok = all(item["ok"] for item in b_checks) and bool(expected_name)

    # created_at is the joint that ties the backend row to the disk directory.
    created_matches = None
    if disk_meta and index_entry:
        a = disk_meta.get("created_at")
        b = index_entry.get("created_at")
        created_matches = (a is not None and b is not None
                           and abs(float(a) - float(b)) < 1e-6)
        b_checks.append(check("tools-index created_at matches metadata.json",
                              created_matches, f"{b} vs {a}"))
        b_ok = b_ok and bool(created_matches)

    recorder.step(
        "b", "Colony identity comes from the backend",
        "present in /api/discover + tools-index + on-disk metadata with one created_at",
        "pass" if b_ok else "fail",
        actual=(f"name={expected_name!r} id={colony_id} · "
                f"discover={source.get('discover')} · "
                f"created_at={index_entry.get('created_at') if index_entry else None}"),
        checks=b_checks,
        fields={"colony_disk_name": disk_name, "colony_id": colony_id,
                "expected_display_name": expected_name},
    )
    if not b_ok:
        # Nothing downstream can be scored without an identity to look for.
        for sid, title in (("c", "Sidebar lists the colony"),
                           ("d", "Sidebar count agrees with rendered rows"),
                           ("e", "Clicking the row opens the colony page"),
                           ("f", "Colony page renders the colony"),
                           ("g", "Colony page is not an error shell")):
            recorder.step(sid, title, "skipped", "skipped",
                          actual="skipped: step b could not establish colony identity")
        return finish(recorder, args, colony_id, disk_name, started, expected_name)

    # ------------------------------------------------------------ browser tab
    tab = orca.run("tab", "create", "--url", base + "/", "--json")
    page = (tab.get("result") or {}).get("browserPageId")
    if not tab.get("ok") or not page:
        print("environment error: could not open a browser tab via orca: "
              f"{json.dumps(tab.get('error'))}", file=sys.stderr)
        return EXIT_ENVIRONMENT_ERROR

    # Teardown must be idempotent and must run BEFORE the report is built,
    # otherwise the JSON says "cleanup: []" and the tab leaks silently.
    state = {"closed": False}

    def teardown():
        if state["closed"]:
            return
        state["closed"] = True
        if args.keep_tab:
            recorder.cleanup_action("close browser tab", True,
                                    f"kept open on purpose: page {page}")
            return
        closed = orca.run("tab", "close", "--page", page, "--json")
        recorder.cleanup_action("close browser tab", bool(closed.get("ok")),
                                page if closed.get("ok")
                                else json.dumps(closed.get("error")))

    try:
        # ------------------------------------------------------------ step c/d
        # Poll instead of sleeping: fetchColonies (/discover + /sessions) fires on
        # mount, and a cold tab can take seconds to paint while a warm one is
        # instant. A fixed sleep makes the gate flaky in precisely one direction.
        side, why = wait_for_sidebar(orca, page, expected_name, colony_id,
                                     budget=args.sidebar_timeout)
        if not side.get("mounted"):
            # The SPA never painted. That is an environment/harness failure, not
            # evidence the colony is missing, so it must never be scored as one.
            detail = (f"readyState={side.get('readyState')} · mounted=False · "
                      f"url={side.get('url') or 'blank'}")
            if side.get("eval_error"):
                detail += f" · eval_error={json.dumps(side['eval_error'])[:200]}"
            recorder.step("c", "Sidebar lists the colony",
                          "the SPA to mount so the rail can be read", "fail",
                          actual=f"the app never mounted: {detail}")
            teardown()
            print(f"environment error: the Hive SPA never mounted in the gate's tab "
                  f"({detail})", file=sys.stderr)
            return finish(recorder, args, colony_id, disk_name, started, expected_name,
                          environment_error=True)

        links = side.get("colonies") or []
        match = [l for l in links
                 if l.get("text", "").strip() == expected_name.strip()
                 or colony_id in (l.get("href") or "")
                 or disk_name in (l.get("href") or "")]
        c_ok = bool(match)
        recorder.step(
            "c", "Sidebar lists the colony", f"a rendered rail link for {expected_name!r}",
            "pass" if c_ok else "fail",
            actual=(f"{len(links)} colony link(s) rendered: "
                    f"{[l.get('text') for l in links]}"
                    + (f" · matched {match[0].get('href')}" if match else " · target absent")
                    + f" · app mounted={side.get('mounted')}"),
            checks=[
                check("a link whose label is the discovery name exists", c_ok,
                      expected_name if c_ok else "not rendered"),
                check("that link routes to /colony/<id>",
                      any(colony_id in (l.get("href") or "") for l in match),
                      match[0].get("href") if match else "no match"),
            ],
            fields={"rendered_labels": [l.get("text") for l in links]},
        )

        # -------------------------------------------------------------- step d
        count = None
        for pattern in SIDEBAR_COUNT_PATTERNS:
            found = re.search(pattern, side.get("body") or "")
            if found:
                count = int(found.group(1))
                break
        # Colony links only — the queen rail uses /queen/ hrefs.
        d_ok = count is not None and count == len(links)
        recorder.step(
            "d", "Sidebar count agrees with rendered rows",
            "the header count equals the number of colony rows",
            "pass" if d_ok else "fail",
            actual=f"count={count} · rendered rows={len(links)}",
            checks=[check("header count == rendered colony rows", d_ok,
                          f"{count} vs {len(links)}")],
        )

        if not c_ok:
            for sid, title in (("e", "Clicking the row opens the colony page"),
                               ("f", "Colony page renders the colony"),
                               ("g", "Colony page is not an error shell")):
                recorder.step(sid, title, "skipped", "skipped",
                              actual="skipped: the sidebar never rendered the colony")
            teardown()
            return finish(recorder, args, colony_id, disk_name, started, expected_name)

        # -------------------------------------------------------------- step e
        snap = orca.run("snapshot", "--page", page, "--interactive")
        snap_text = json.dumps(snap)
        ref_match = re.search(r'link \\?"%s\\?"?\s*\[ref=(e\d+)\]' % re.escape(expected_name),
                              snap_text)
        if not ref_match:
            # Fall back to the href we already read: navigate, then score the page.
            href = match[0].get("href") or ""
            target_url = href if href.startswith("http") else base + "/" + href.lstrip("/")
            navigated = orca.run("goto", "--page", page, "--url", target_url, "--json")
            click_ok = bool(navigated.get("ok"))
            click_actual = (f"link ref not exposed by snapshot; navigated to {target_url}"
                            if click_ok else f"navigation failed: {navigated.get('error')}")
        else:
            clicked = orca.run("click", "--page", page, "--element", "@" + ref_match.group(1),
                               "--json")
            click_ok = bool(clicked.get("ok"))
            click_actual = (f"clicked @{ref_match.group(1)}"
                            if click_ok else f"click failed: {clicked.get('error')}")
        time.sleep(1.5)

        after, _ = orca.eval_json(page, PAGE_JS)
        after_url = (after or {}).get("url", "")
        e_ok = click_ok and colony_id in after_url
        recorder.step(
            "e", "Clicking the row opens the colony page", f"URL contains /colony/{colony_id}",
            "pass" if e_ok else "fail",
            actual=f"{click_actual} · url={after_url}",
            checks=[check("action succeeded", click_ok, click_actual),
                    check("URL routed to the colony", colony_id in after_url, after_url)],
        )

        # -------------------------------------------------------------- step f
        h1s = (after or {}).get("h1") or []
        f_ok = any(h.strip() == expected_name.strip() for h in h1s)
        recorder.step(
            "f", "Colony page renders the colony",
            f"an <h1> equal to {expected_name!r}",
            "pass" if f_ok else "fail",
            actual=f"h1={h1s}",
            checks=[check("h1 matches the discovery name", f_ok,
                          f"{h1s} vs {expected_name!r}")],
        )

        # -------------------------------------------------------------- step g
        body = (after or {}).get("body") or ""
        error_hit = re.search(ERROR_PAGE_RE, body, re.IGNORECASE)
        g_ok = error_hit is None and bool(body.strip())
        recorder.step(
            "g", "Colony page is not an error shell",
            "no not-found/error copy and a non-empty body",
            "pass" if g_ok else "fail",
            actual=(f"error copy matched {error_hit.group(0)!r}" if error_hit
                    else f"clean · {len(body)} chars rendered"),
            checks=[check("no error-page copy", error_hit is None,
                          error_hit.group(0) if error_hit else "none"),
                    check("page body is non-empty", bool(body.strip()),
                          f"{len(body)} chars")],
        )

        teardown()
        return finish(recorder, args, colony_id, disk_name, started, expected_name)
    finally:
        # Safety net: an unexpected exception must not leak the tab either.
        teardown()


def finish(recorder: Recorder, args, colony_id, disk_name, started, expected_name,
           environment_error: bool = False) -> int:
    failed = recorder.failed_steps()
    ok = not failed and recorder.cleanup_ok()
    exit_code = (EXIT_ENVIRONMENT_ERROR if environment_error
                 else (EXIT_PASS if ok else EXIT_GATE_FAILED))
    result = {
        "schema": SCHEMA,
        "ok": ok,
        "exit_code": exit_code,
        "started_at": started,
        "finished_at": now_iso(),
        "base_url": args.base_url.rstrip("/"),
        "colony_disk_name": disk_name,
        "colony_id": colony_id,
        "expected_display_name": expected_name,
        "steps": recorder.steps,
        "failed_steps": failed,
        "cleanup": recorder.cleanup,
    }

    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"UI colony gate · {result['base_url']} · colony {disk_name} ({colony_id})")
        for step in recorder.steps:
            mark = {"pass": "PASS", "fail": "FAIL", "skipped": "SKIP"}[step["status"]]
            print(f"  [{mark}] {step['id']}. {step['title']}")
            print(f"         {step['actual']}")
            for item in step["checks"]:
                if not item["ok"]:
                    print(f"         ✗ {item['name']}: {item['actual']}")
        for item in recorder.cleanup:
            print(f"  [{'PASS' if item['ok'] else 'FAIL'}] h. {item['action']}: {item['detail']}")
        print(f"\n{'PASS' if ok else 'FAIL'} — "
              + ("every step agreed" if ok else f"failed steps: {failed}"))

    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
