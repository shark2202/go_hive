#!/usr/bin/env python3
"""Collect DOM assertions, console and network evidence from a live Hive dashboard.

Requires a running `hive serve` and an Orca browser tab already open on it.

Usage:
  ORCA_PAGE_ID=<browserPageId> BASE_URL=http://127.0.0.1:18787 \
    uv run --no-project python collect_ui_evidence.py

The page id comes from `ORCA tab create --url ... --json` or
`ORCA tab current --json` (result.tab.browserPageId).  Every value written here
is read back from the live page; no expected value is fabricated.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ORCA = os.environ.get("ORCA_BIN", "orca")
PAGE = os.environ["ORCA_PAGE_ID"]
BASE = os.environ.get("BASE_URL", "http://127.0.0.1:18787").rstrip("/")
OUT = Path(__file__).resolve().parent


def orca(*args: str) -> dict:
    proc = subprocess.run(
        [ORCA, *args, "--page", PAGE, "--json"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        return {"ok": False, "error": proc.stderr.strip() or proc.stdout.strip()}
    return json.loads(proc.stdout)


def evaluate(expression: str) -> object:
    result = orca("eval", "--expression", expression)
    if not result.get("ok"):
        raise RuntimeError(result)
    return json.loads(result["result"]["result"])


def wait_idle(seconds: float = 1.0) -> None:
    time.sleep(seconds)


def console_entries() -> list[dict]:
    result = orca("console", "--limit", "500")
    return result.get("result", {}).get("entries", []) if result.get("ok") else []


def network_entries() -> list[dict]:
    result = orca("network", "--limit", "1000")
    return result.get("result", {}).get("entries", []) if result.get("ok") else []


def nav_and_snapshot(name: str, hash_path: str, viewport: dict | None = None) -> dict:
    if viewport:
        orca(
            "viewport",
            "--width",
            str(viewport["width"]),
            "--height",
            str(viewport["height"]),
            "--scale",
            str(viewport.get("scale", 2)),
            *(["--mobile"] if viewport.get("mobile") else []),
        )
    before_console = len(console_entries())
    before_network = len(network_entries())
    goto = orca("goto", "--url", f"{BASE}/{hash_path}")
    orca("wait", "--load", "load")
    wait_idle(2.0 if not viewport else 1.0)

    dom = evaluate(
        """(() => {
          const text = (el) => (el ? el.innerText : null);
          const main = document.querySelector("main");
          const aside = document.querySelector("aside");
          const links = [...document.querySelectorAll("aside a")].map(a => a.innerText.trim());
          const navButtons = [...document.querySelectorAll("aside button")].map(b => b.innerText.trim()).filter(Boolean);
          const headings = [...document.querySelectorAll("h1,h2,h3")].map(h => h.innerText.trim()).filter(Boolean);
          return JSON.stringify({
            title: document.title,
            hash: location.hash,
            innerWidth: innerWidth,
            innerHeight: innerHeight,
            documentScrollWidth: document.documentElement.scrollWidth,
            documentScrollHeight: document.documentElement.scrollHeight,
            h1: text(document.querySelector("h1")),
            mainText: main ? main.innerText.slice(0, 4000) : null,
            asideText: aside ? aside.innerText.slice(0, 2000) : null,
            sidebarLinks: links,
            sidebarButtons: navButtons,
            headings,
            hasHorizontalOverflow: document.documentElement.scrollWidth > innerWidth,
          });
        })()"""
    )
    console = console_entries()
    network = network_entries()
    return {
        "name": name,
        "requestedUrl": f"{BASE}/{hash_path}",
        "gotoOk": goto.get("ok", False),
        "finalUrl": goto.get("result", {}).get("url"),
        "dom": dom,
        "newConsoleEntries": console[before_console:],
        "consoleErrors": [e for e in console if e.get("level") in ("error", "pageerror")],
        "newNetworkEntries": network[before_network:],
        "failedRequests": [
            e
            for e in network[before_network:]
            if e.get("status") is None or e.get("status") == 0 or int(e.get("status", 0)) >= 400
        ],
    }


def main() -> int:
    pages = [
        ("home", "#/", {"width": 1440, "height": 900}),
        ("colony-main", "#/colony/ui-e2e-main", None),
        ("colony-side", "#/colony/ui-e2e-side", None),
        ("queen-dm", "#/queen/queen_growth", None),
        ("queen-profile", "#/queen/queen_growth/profile", None),
        ("org-chart", "#/org-chart", None),
        ("home-mobile-390", "#/", {"width": 390, "height": 844, "scale": 3, "mobile": True}),
    ]
    report = {
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "baseUrl": BASE,
        "orcaPageId": PAGE,
        "pages": [nav_and_snapshot(*page) for page in pages],
    }
    (OUT / "dom-assertions.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    (OUT / "console.json").write_text(json.dumps(console_entries(), indent=2, ensure_ascii=False) + "\n")
    (OUT / "network.json").write_text(json.dumps(network_entries(), indent=2, ensure_ascii=False) + "\n")

    errors = [e for page in report["pages"] for e in page["consoleErrors"]]
    failures = [e for page in report["pages"] for e in page["failedRequests"]]
    print(f"pages={len(pages)} consoleErrors={len(errors)} failedRequests={len(failures)}")
    for page in report["pages"]:
        dom = page["dom"]
        print(
            f"  {page['name']}: hash={dom['hash']} h1={dom['h1']!r} "
            f"w={dom['innerWidth']} overflow={dom['hasHorizontalOverflow']} "
            f"console={len(page['newConsoleEntries'])} failed={len(page['failedRequests'])}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
