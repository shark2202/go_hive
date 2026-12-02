#!/usr/bin/env python3
"""Read back the live dashboard state after the real-LLM E2E run.

Captures the dashboard home, the colony conversation, and the Plan/Workers
panels as structured JSON. Every value is read from the live page; none is
pre-filled from the run's expectations.

Usage:
  ORCA_PAGE_ID=<browserPageId> BASE_URL=http://127.0.0.1:18810 \
    uv run --no-project python collect_dom.py
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

ORCA = os.environ.get("ORCA_BIN", "orca")
PAGE = os.environ["ORCA_PAGE_ID"]
BASE = os.environ.get("BASE_URL", "http://127.0.0.1:18810").rstrip("/")
OUT = Path(__file__).resolve().parent

STATE_JS = r"""
(() => {
  const text = (sel) => {
    const el = document.querySelector(sel);
    return el ? (el.innerText || '').trim() : null;
  };
  const all = [...document.querySelectorAll('*')];
  const leafText = (re, limit) => all
    .filter(e => e.children.length === 0 && re.test(e.innerText || ''))
    .map(e => (e.innerText || '').trim())
    .filter((v, i, a) => v && a.indexOf(v) === i)
    .slice(0, limit);
  return {
    hash: location.hash,
    title: document.title,
    h1: text('h1'),
    h2: text('h2'),
    body: (document.body.innerText || '').trim().slice(0, 4000),
    composers: [...document.querySelectorAll('[contenteditable="true"]')].map(e => ({
      placeholder: e.getAttribute('data-placeholder') || null,
      text: (e.innerText || '').trim().slice(0, 120),
    })),
    message_count: document.querySelectorAll('[data-message-id]').length,
    messages: [...document.querySelectorAll('[data-message-id]')].map(e => ({
      id: e.getAttribute('data-message-id'),
      text: (e.innerText || '').trim().slice(0, 500),
    })),
    buttons: [...document.querySelectorAll('button')]
      .map(b => (b.innerText || '').trim())
      .filter((v, i, a) => v && a.indexOf(v) === i)
      .slice(0, 40),
    task_lines: leafText(/^TASKS|^E2E real-LLM verification$|^Clear done/, 10),
    worker_lines: leafText(/^HISTORY|^Worker A-01$|^completed$|^TRANSCRIPT/, 10),
    overflow: {
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    },
  };
})()
"""


def orca(*args: str, timeout: int = 120) -> dict:
    proc = subprocess.run(
        [ORCA, *args, "--page", PAGE, "--json"],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout).strip()}
    return json.loads(proc.stdout)


def evaluate(expr: str) -> dict:
    result = orca("eval", "--expression", expr)
    if not result.get("ok"):
        raise RuntimeError(result)
    return json.loads(result["result"]["result"])


def count(kind: str) -> int:
    key = "console" if kind == "console" else "network"
    result = orca(key, "--limit", "4000")
    return len(result.get("result", {}).get("entries", [])) if result.get("ok") else -1


def click_text(label: str) -> dict:
    js = (
        "(()=>{const b=[...document.querySelectorAll('button')]"
        f".find(x=>(x.innerText||'').trim()==={json.dumps(label)});"
        "if(!b) return JSON.stringify({result:'missing'}); b.click();"
        "return JSON.stringify({result:'clicked'});})()"
    )
    return evaluate(js)


def snapshot_page(name: str, url: str, steps: list[tuple[str, str]] | None = None) -> dict:
    before_c, before_n = count("console"), count("network")
    orca("goto", "--url", url)
    orca("wait", "--load", "load")
    # Orca returns to the panel's own size after navigation; pin the viewport
    # again so the read-back matches the 1440x900 screenshots.
    orca("viewport", "--width", "1440", "--height", "900", "--scale", "1")
    time.sleep(2.0)
    state = evaluate(STATE_JS)
    record = {
        "name": name,
        "url": url,
        "console_entries_before": before_c,
        "network_entries_before": before_n,
        "initial": state,
        "steps": [],
    }
    for label, step_name in steps or []:
        clicked = click_text(label)
        time.sleep(2.0)
        record["steps"].append({"click": label, "click_result": clicked, "state": evaluate(STATE_JS)})
    record["console_entries_after"] = count("console")
    record["network_entries_after"] = count("network")
    record["console_delta"] = record["console_entries_after"] - before_c
    record["network_delta"] = record["network_entries_after"] - before_n
    return record


def main() -> int:
    pages = [
        snapshot_page("dashboard-home", f"{BASE}/"),
        snapshot_page(
            "colony-ui_llm_e2e",
            f"{BASE}/#/colony/ui-llm-e2e",
            steps=[("Plan", "task-list"), ("Workers", "worker-history")],
        ),
    ]
    OUT.joinpath("dom-assertions.json").write_text(
        json.dumps({"base_url": BASE, "pages": pages}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    for page in pages:
        initial = page["initial"]
        print(page["name"], initial["hash"], "h1=", initial["h1"],
              "messages=", initial["message_count"],
              "console_delta=", page["console_delta"], "network_delta=", page["network_delta"])
        for step in page["steps"]:
            state = step["state"]
            print("  ", step["click"], step["click_result"], "tasks=", state["task_lines"],
                  "workers=", state["worker_lines"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
