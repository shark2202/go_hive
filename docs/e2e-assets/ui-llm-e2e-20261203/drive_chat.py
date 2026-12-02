#!/usr/bin/env python3
"""Drive one real-LLM chat turn in the Hive dashboard through Orca's browser.

Sends Enter in the focused composer, then samples the rendered transcript every
~400ms so the evidence records incremental (streaming) text growth, tool
activity, task-list appearance and the final completed reply.

Usage:
  ORCA_PAGE_ID=<browserPageId> uv run --no-project python drive_chat.py

Writes chat-turn.jsonl (one sample per line) and prints a summary JSON.
Screenshots are copied into ./screenshots with stable names.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ORCA = os.environ.get("ORCA_BIN", "orca")
PAGE = os.environ["ORCA_PAGE_ID"]
OUT = Path(__file__).resolve().parent
SHOTS = OUT / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)

STATE_JS = r"""
(() => {
  const nodes = [...document.querySelectorAll('[data-message-id]')];
  const messages = nodes.map(el => ({
    id: el.getAttribute('data-message-id'),
    text: (el.innerText || '').trim(),
    len: (el.innerText || '').trim().length,
  }));
  const composer = document.querySelector('[contenteditable="true"]');
  const buttons = [...document.querySelectorAll('button')].map(b => ({
    aria: b.getAttribute('aria-label'),
    title: b.getAttribute('title'),
    text: (b.innerText || '').trim().slice(0, 24),
  }));
  const busy = buttons.some(b =>
    /stop|cancel/i.test((b.aria || '') + ' ' + (b.title || '') + ' ' + b.text));
  const activity = document.querySelector('.hive-activity-head');
  const taskPanel = [...document.querySelectorAll('*')]
    .filter(e => e.children.length === 0 && /task/i.test(e.innerText || ''))
    .slice(0, 6).map(e => (e.innerText || '').trim().slice(0, 120));
  return {
    href: location.hash,
    composerText: composer ? (composer.innerText || '').trim() : null,
    busy,
    messages,
    activity: activity ? (activity.innerText || '').trim() : null,
    taskPanel,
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
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "error": proc.stdout[:400]}


def evaluate(expr: str) -> dict:
    result = orca("eval", "--expression", expr)
    if not result.get("ok"):
        raise RuntimeError(result)
    return json.loads(result["result"]["result"])


def screenshot(name: str) -> str:
    result = orca("screenshot", "--format", "png")
    if not result.get("ok"):
        raise RuntimeError(result)
    src = Path(result["result"]["path"])
    dest = SHOTS / name
    shutil.copyfile(src, dest)
    return str(dest)


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--state":
        print(json.dumps(evaluate(STATE_JS), ensure_ascii=False))
        return 0

    samples: list[dict] = []
    started = time.monotonic()
    key = orca("keypress", "--key", "Enter")
    if not key.get("ok"):
        print(json.dumps({"ok": False, "error": key}, ensure_ascii=False))
        return 1

    baseline_ids: set[str] = set()
    first_growth_at: float | None = None
    shots: list[str] = []
    last_len = -1
    last_change = time.monotonic()
    max_text = ""
    completed = False

    # Poll until the turn has produced text, then gone quiet with no stop control.
    deadline = started + 300
    while time.monotonic() < deadline:
        state = evaluate(STATE_JS)
        now = round(time.monotonic() - started, 3)
        msgs = state.get("messages") or []
        # The newest streamed message for this turn is the last one.
        newest = msgs[-1] if msgs else {"id": None, "text": "", "len": 0}
        if newest.get("len", 0) > last_len:
            last_len = newest.get("len", 0)
            last_change = time.monotonic()
        if first_growth_at is None and last_len > 0:
            first_growth_at = now
        if newest.get("len", 0) > len(max_text):
            max_text = newest.get("text", "")

        samples.append(
            {
                "t": now,
                "busy": state.get("busy"),
                "composer": state.get("composerText"),
                "activity": state.get("activity"),
                "latest_id": newest.get("id"),
                "latest_len": newest.get("len", 0),
                "latest_tail": newest.get("text", "")[-160:],
                "message_count": len(msgs),
                "tasks": state.get("taskPanel"),
            }
        )
        (OUT / "chat-turn.jsonl").write_text(
            "\n".join(json.dumps(s, ensure_ascii=False) for s in samples) + "\n",
            encoding="utf-8",
        )

        if first_growth_at is not None and last_len > 0 and len(shots) == 0:
            shots.append(screenshot("06-queen-reply-streaming-1440.png"))
        if first_growth_at is not None and last_len > 0 and len(shots) == 1 and now - first_growth_at > 2.0:
            shots.append(screenshot("07-queen-reply-midstream-1440.png"))

        quiet_for = time.monotonic() - last_change
        if (
            first_growth_at is not None
            and last_len > 0
            and not state.get("busy")
            and quiet_for > 2.5
        ):
            completed = True
            break
        time.sleep(0.35)

    shots.append(screenshot("08-queen-reply-complete-1440.png"))
    summary = {
        "ok": completed,
        "samples": len(samples),
        "elapsed_s": round(time.monotonic() - started, 2),
        "first_growth_at_s": first_growth_at,
        "final_len": last_len,
        "message_count": samples[-1]["message_count"] if samples else 0,
        "latest_id": samples[-1]["latest_id"] if samples else None,
        "final_text": max_text,
        "screenshots": shots,
        "tasks_seen": sorted(
            {t for s in samples for t in (s.get("tasks") or []) if t}
        )[:20],
    }
    (OUT / "chat-turn-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if completed else 1


if __name__ == "__main__":
    raise SystemExit(main())
