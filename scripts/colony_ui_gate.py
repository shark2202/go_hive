#!/usr/bin/env python3
"""Colony UI gate: a colony must appear in the sidebar AND on its colony page.

Drives the real dashboard through Orca's embedded browser (the tool the UI E2E
report uses) from a **fresh tab**, and asserts end-to-end that a colony is
surfaced in the running UI -- not merely that it exists on disk or in the API.

Why it reads the way it does:

  * Membership, not counts. Several agents share one Hive home; colonies are
    created and deleted underneath us during a run. Asserting an exact sidebar
    count is inherently racy. We assert the target is PRESENT, and separately
    that the sidebar badge agrees with the links drawn in the SAME DOM read
    (self-consistency within one render stays true even while the set churns).
  * Fresh tab, root load. A tab parked on an old colony logs a stale
    `[SSE] error` when the backend restarts; asserting "no console errors" on
    such a tab false-fails. We open our own tab at the root and judge only it.
  * The badge is read from its `.sr-only` span. The visible counter is an
    odometer (components/fx/RollingNumber.tsx) that renders every digit 0-9 and
    hides nine of them with translateY, so `textContent` reads "4 0 1 2 3 ...".
    The accessible span carries the real number.
  * Five surfaces must agree on ONE identity: sidebar link, colony page h1,
    route id, API `created_at`, and disk `metadata.json` `created_at` -- that is
    what separates "it rendered" from "it is real".

Exit codes: 0 PASS | 1 FAIL (real assertion drift) | 3 UNVERIFIED (browser or
dashboard unreachable -- never report green unverified).

Usage:
    go_hive/scripts/colony_ui_gate.py --colony ui_e2e_012144
    go_hive/scripts/colony_ui_gate.py --colony ui_e2e_012144 --keep-tab
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

COLONIES_DIR = Path.home() / ".hive-go" / "colonies"

# Orca reports `runtime_unavailable` while busy/restarting; the guide says wait
# and retry rather than treating it as a browser failure.
RUNTIME_RETRIES = 6
RUNTIME_RETRY_SLEEP = 5.0


def log(msg: str) -> None:
    print(msg, flush=True)


def fail(msg: str) -> None:
    print(f"FAIL: {msg}", file=sys.stderr, flush=True)


def slug_to_colony_id(slug: str) -> str:
    """Mirror the renderer's `slugToColonyId` (src/lib/colony-registry.ts).

    The route id is NOT the on-disk slug: underscores become hyphens, a leading
    `email-` is dropped and a trailing `-agent` is stripped. Getting this wrong
    sends the check to a 404 that looks like a product bug.
    """
    out = slug.replace("_", "-")
    if out.startswith("email-"):
        out = out[len("email-"):]
    if out.endswith("-agent"):
        out = out[: -len("-agent")]
    return out


def _alnum(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def names_colony(candidate: str, slug: str, colony_id: str) -> bool:
    """Does this text name the colony?

    The page h1 is the DISPLAY name ("Ui E2E 012144"), which never literally
    contains the slug "ui_e2e_012144". Compare on an alphanumeric-normalized
    form so separators do not decide the verdict.
    """
    if not candidate:
        return False
    norm = _alnum(candidate)
    return any(norm == _alnum(c) for c in (slug, colony_id) if c) \
        or colony_id in candidate.lower() or slug in candidate.lower()


class Orca:
    """Thin wrapper over the `orca` CLI with transient-error recovery."""

    def __init__(self, exe: str) -> None:
        self.exe = exe

    def run(self, *args: str) -> dict:
        last = "unknown error"
        for _ in range(RUNTIME_RETRIES):
            proc = subprocess.run([self.exe, *args, "--json"],
                                  capture_output=True, text=True, timeout=180)
            try:
                payload = json.loads(proc.stdout)
            except json.JSONDecodeError:
                last = f"non-JSON: {proc.stdout[:200]}{proc.stderr[:200]}"
                time.sleep(RUNTIME_RETRY_SLEEP)
                continue
            err = payload.get("error") or {}
            if err.get("code") == "runtime_unavailable":
                last = err.get("message", "runtime_unavailable")
                time.sleep(RUNTIME_RETRY_SLEEP)
                continue
            return payload
        raise RuntimeError(last)

    def status_ready(self) -> bool:
        try:
            payload = self.run("status")
        except Exception:  # noqa: BLE001
            return False
        return bool((payload.get("result") or {}).get("app", {}).get("running"))

    def eval_json(self, page: str, expression: str) -> dict:
        payload = self.run("eval", "--page", page, "--expression", expression)
        raw = (payload.get("result") or {}).get("result")
        if isinstance(raw, str):
            return json.loads(raw)
        return raw or {}


def http_json(url: str, timeout: float = 15.0):
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--colony", required=True, help="on-disk colony slug, e.g. ui_e2e_012144")
    ap.add_argument("--base", default="http://127.0.0.1:8788", help="dashboard base URL")
    ap.add_argument("--orca", default="orca", help="orca executable")
    ap.add_argument("--keep-tab", action="store_true", help="leave the tab open for inspection")
    args = ap.parse_args()

    slug = args.colony
    colony_id = slug_to_colony_id(slug)
    base = args.base.rstrip("/")
    problems: list[str] = []

    log(f"colony-ui-gate: slug={slug} route_id={colony_id} base={base}")

    # -- Preconditions -------------------------------------------------------
    try:
        http_json(f"{base}/api/colonies/tools-index")
    except Exception as exc:  # noqa: BLE001
        fail(f"dashboard not reachable at {base} ({exc})")
        return 3

    meta_path = COLONIES_DIR / slug / "metadata.json"
    if not meta_path.exists():
        fail(f"colony metadata missing on disk: {meta_path}")
        return 1
    meta = json.loads(meta_path.read_text())
    disk_created = meta.get("created_at")
    log(f"  disk metadata.json: name={meta.get('name')} queen={meta.get('queen_name')} "
        f"created_at={disk_created}")

    orca = Orca(args.orca)
    if not orca.status_ready():
        fail("Orca runtime is not ready; cannot drive the browser")
        return 3

    # -- Drive the UI from a fresh tab at the root ---------------------------
    try:
        created = orca.run("tab", "create", "--url", f"{base}/")
        page = (created.get("result") or {}).get("browserPageId")
        if not page:
            fail(f"could not open a browser tab: {json.dumps(created)[:300]}")
            return 3
        try:
            orca.run("wait", "--page", page, "--selector", "a[href*='#/colony/']")
        except Exception:  # noqa: BLE001 - absence is itself a finding
            pass
        time.sleep(2)

        sidebar = orca.eval_json(page, (
            "JSON.stringify({"
            "hrefs: Array.from(document.querySelectorAll(\"a[href*='#/colony/']\"))"
            ".map(a => a.getAttribute('href')),"
            "badges: Array.from(document.querySelectorAll('button'))"
            ".filter(b => /蜂群|colonies/i.test(b.textContent))"
            ".map(b => {const s = b.querySelector('.sr-only');"
            "return s ? s.textContent.trim() : b.textContent.trim();})"
            "})"
        ))
    except Exception as exc:  # noqa: BLE001
        fail(f"sidebar probe failed: {exc}")
        return 3

    hrefs = [h for h in (sidebar.get("hrefs") or []) if isinstance(h, str)]
    rendered = [h.rstrip("/").rsplit("/", 1)[-1] for h in hrefs]

    # (1) SIDEBAR MEMBERSHIP -- the core assertion.
    if colony_id in rendered:
        log(f"  PASS sidebar: link to '#/colony/{colony_id}' present")
    else:
        problems.append(f"'{colony_id}' is NOT in the sidebar "
                        f"(rendered {len(rendered)} colony links: {rendered})")
        fail(problems[-1])

    # (2) Badge self-consistency within this one render.
    badge_vals = [int(m) for b in (sidebar.get("badges") or [])
                  for m in re.findall(r"\d+", str(b))]
    if badge_vals:
        badge = max(badge_vals)
        if badge == len(rendered):
            log(f"  PASS counter: badge {badge} == {len(rendered)} rendered links")
        else:
            problems.append(f"sidebar badge {badge} != {len(rendered)} rendered links")
            fail(problems[-1])
    else:
        log("  SKIP counter: no numeric colony badge found (label may be localized)")

    # (3) COLONY PAGE
    try:
        orca.run("goto", "--page", page, "--url", f"{base}/#/colony/{colony_id}")
        time.sleep(2)
        page_dom = orca.eval_json(page, (
            "JSON.stringify({url: location.href,"
            "h1: Array.from(document.querySelectorAll('h1')).map(e => e.textContent.trim()),"
            "text: document.body.innerText.slice(0, 4000)})"
        ))
    except Exception as exc:  # noqa: BLE001
        fail(f"colony page navigation failed: {exc}")
        return 3

    h1s = page_dom.get("h1") or []
    text = page_dom.get("text") or ""
    if any(names_colony(h, slug, colony_id) for h in h1s):
        log(f"  PASS colony page: h1={h1s}")
    else:
        problems.append(f"colony page h1 {h1s} does not name '{colony_id}'")
        fail(problems[-1])

    if re.search(r"not found|404|Something went wrong|出错了", text, re.I):
        problems.append("colony page rendered an error state")
        fail(problems[-1])
    else:
        log("  PASS colony page: no error state")

    # (4) API cross-check, including created_at identity with disk.
    try:
        ti = http_json(f"{base}/api/colonies/tools-index")
        row = next((c for c in ti.get("colonies", []) if c.get("name") == slug), None)
        if row is None:
            problems.append(f"API /colonies/tools-index has no entry for '{slug}'")
            fail(problems[-1])
        else:
            api_created = row.get("created_at")
            if disk_created is not None and api_created is not None \
                    and abs(float(api_created) - float(disk_created)) < 1e-6:
                log(f"  PASS API: created_at matches disk ({api_created})")
            else:
                problems.append(f"created_at mismatch: api={api_created} disk={disk_created}")
                fail(problems[-1])
    except Exception as exc:  # noqa: BLE001
        problems.append(f"API cross-check failed: {exc}")
        fail(problems[-1])

    if not args.keep_tab:
        try:
            orca.run("tab", "close", "--page", page)
        except Exception:  # noqa: BLE001
            pass

    if problems:
        log(f"colony-ui-gate: FAIL ({len(problems)} problem(s))")
        for p in problems:
            log(f"  - {p}")
        return 1

    log("colony-ui-gate: PASS -- colony in sidebar and on colony page; "
        "API and disk agree on identity")
    return 0


if __name__ == "__main__":
    sys.exit(main())
