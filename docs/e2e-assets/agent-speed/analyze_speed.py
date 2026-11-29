#!/usr/bin/env python3
"""Latency accounting for go_hive vs the pi-agent harness.

Reads only on-disk event logs:
  go_hive  : /Users/mac/hive/go_hive/.hive_go/**/events.jsonl
  pi-agent : /Users/mac/.pi/agent/sessions/*/*.jsonl (last 5 sessions)

Prints per-turn wall time, first visible activity, first LLM completion,
queue wait, per-LLM-call duration/output tokens and the stall-check
(system-reminder) follow-up turns.

Run: uv run python go_hive/docs/e2e-assets/agent-speed/analyze_speed.py
"""
import glob
import json
import os
import statistics as st
from collections import Counter
from datetime import datetime

GO_HOME = "/Users/mac/hive/go_hive/.hive_go"
PI_SESSIONS = "/Users/mac/.pi/agent/sessions"


def ts(value):
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def load(path):
    rows = []
    for line in open(path, errors="replace"):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and row.get("type") and ts(row.get("timestamp")):
            rows.append(row)
    rows.sort(key=lambda r: ts(r["timestamp"]) or 0)
    return rows


def pct(values, p):
    values = sorted(values)
    return values[max(0, min(len(values) - 1, int(round((len(values) - 1) * p))))]


def go_turns():
    turns = []
    for path in glob.glob(GO_HOME + "/**/events.jsonl", recursive=True):
        received = []
        current = None
        for row in load(path):
            t = ts(row["timestamp"])
            kind = row["type"]
            data = row.get("data") or {}
            if kind == "client_input_received":
                received.append((t, data.get("content", "")))
            elif kind == "execution_started":
                msg = (data.get("input") or {}).get("message") or ""
                match = None
                for i, (rt, content) in enumerate(received):
                    if content == msg:
                        match = received.pop(i)
                        break
                if match:
                    current = {
                        "start": t,
                        "recv": match[0],
                        "end": None,
                        "user": True,
                        "reminder": False,
                        "first_activity": None,
                        "first_llm": None,
                        "llm_time": 0.0,
                        "llm_calls": 0,
                        "out_tokens": 0,
                        "tool_time": 0.0,
                    }
                    turns.append(current)
                elif msg.startswith("<system-reminder>"):
                    current = {
                        "start": t,
                        "recv": None,
                        "end": None,
                        "user": False,
                        "reminder": True,
                        "first_activity": None,
                        "first_llm": None,
                        "llm_time": 0.0,
                        "llm_calls": 0,
                        "out_tokens": 0,
                        "tool_time": 0.0,
                    }
                    turns.append(current)
            elif current and kind == "execution_completed":
                current["end"] = t
                current = None
            elif current and kind in ("tool_call_started", "client_output_delta") and current["first_activity"] is None:
                current["first_activity"] = t
            elif current and kind == "llm_turn_complete":
                if current["first_llm"] is None:
                    current["first_llm"] = t
                current["llm_calls"] += 1
                current["out_tokens"] += data.get("output_tokens") or 0
    return turns


def go_calls():
    calls = []
    for path in glob.glob(GO_HOME + "/**/events.jsonl", recursive=True):
        starts = {}
        for row in load(path):
            t = ts(row["timestamp"])
            data = row.get("data") or {}
            if row["type"] == "execution_started":
                starts = {}
            elif row["type"] == "node_loop_iteration":
                starts[(row.get("execution_id"), data.get("iteration"))] = t
            elif row["type"] == "llm_turn_complete":
                started = starts.get((row.get("execution_id"), data.get("iteration")))
                out = data.get("output_tokens") or 0
                if started and 0.2 < t - started < 300 and out > 0:
                    calls.append((t - started, out, data.get("model")))
    return calls


def pi_turns_and_calls():
    turns, calls = [], []
    files = sorted(glob.glob(PI_SESSIONS + "/*/*.jsonl"), key=os.path.getmtime, reverse=True)[:5]
    for path in files:
        model = None
        previous = None
        current = None
        for line in open(path, errors="replace"):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("type") == "model_change":
                model = row.get("modelId")
                continue
            if row.get("type") != "message":
                continue
            t = ts(row.get("timestamp"))
            message = row.get("message") or {}
            if t is None:
                continue
            if message.get("role") == "user":
                if current and current["end"]:
                    turns.append(current)
                current = {"start": t, "end": None, "first": None, "out": 0, "llm_calls": 0}
                previous = t
            elif message.get("role") == "assistant" and current:
                usage = message.get("usage") or {}
                out = usage.get("output") or 0
                if previous and out > 0 and 0.2 < t - previous < 120:
                    calls.append((t - previous, out, model))
                current["llm_calls"] += 1
                current["out"] += out
                if current["first"] is None:
                    current["first"] = t
                if message.get("stopReason") != "toolUse":
                    current["end"] = t
                previous = t
            elif message.get("role") == "toolResult":
                previous = t
        if current and current["end"]:
            turns.append(current)
    return turns, calls


def main():
    turns = go_turns()
    user_turns = [t for t in turns if t["end"] and t["user"]]
    reminders = [t for t in turns if t["end"] and t["reminder"]]
    calls = go_calls()

    print("== go_hive ==")
    print("sessions' user turns:", len(user_turns), "| reminder follow-up turns:", len(reminders))
    walls = [t["end"] - t["start"] for t in user_turns]
    print("turn wall median %.1fs p90 %.1fs" % (st.median(walls), pct(walls, 0.9)))
    activity = [t["first_activity"] - t["start"] for t in user_turns if t["first_activity"]]
    first_llm = [t["first_llm"] - t["start"] for t in user_turns if t["first_llm"]]
    print("first visible activity median %.2fs p90 %.2fs" % (st.median(activity), pct(activity, 0.9)))
    print("first LLM completion median %.2fs p90 %.2fs" % (st.median(first_llm), pct(first_llm, 0.9)))
    waits = [t["start"] - t["recv"] for t in user_turns]
    print("queue wait median %.2fs max %.1fs" % (st.median(waits), max(waits)))
    print("LLM calls/turn median %d | output tokens/turn median %d"
          % (st.median([t["llm_calls"] for t in user_turns]), st.median([t["out_tokens"] for t in user_turns])))
    if reminders:
        rw = [t["end"] - t["start"] for t in reminders]
        print("reminder follow-up total %.0fs (median %.1fs, max %.1fs)"
              % (sum(rw), st.median(rw), max(rw)))
    by_model = {}
    for duration, out, model in calls:
        bucket = by_model.setdefault(model, [0.0, 0])
        bucket[0] += duration
        bucket[1] += out
    print("LLM calls matched:", len(calls), "| median %.2fs p90 %.2fs"
          % (st.median([c[0] for c in calls]), pct([c[0] for c in calls], 0.9)))
    slow = [c for c in calls if c[0] > 20]
    if slow:
        print("calls >20s: %d (%.1f%% of output tokens), max %.1fs"
              % (len(slow), 100 * sum(c[1] for c in slow) / sum(c[1] for c in calls), max(c[0] for c in calls)))
    for model, (duration, out) in sorted(by_model.items(), key=lambda kv: -kv[1][1]):
        print("  %-32s %5.1f tok/s  calls=%d" % (model, out / duration, sum(1 for c in calls if c[2] == model)))

    pi, pi_calls = pi_turns_and_calls()
    print("\n== pi-agent (last 5 sessions) ==")
    print("turns:", len(pi))
    pw = [t["end"] - t["start"] for t in pi]
    pf = [t["first"] - t["start"] for t in pi if t["first"]]
    print("turn wall median %.1fs p90 %.1fs" % (st.median(pw), pct(pw, 0.9)))
    print("first assistant message median %.2fs p90 %.2fs" % (st.median(pf), pct(pf, 0.9)))
    pi_by_model = {}
    for duration, out, model in pi_calls:
        bucket = pi_by_model.setdefault(model, [0.0, 0])
        bucket[0] += duration
        bucket[1] += out
    print("LLM calls matched:", len(pi_calls), "| median %.2fs p90 %.2fs"
          % (st.median([c[0] for c in pi_calls]), pct([c[0] for c in pi_calls], 0.9)))
    for model, (duration, out) in sorted(pi_by_model.items(), key=lambda kv: -kv[1][1]):
        print("  %-32s %5.1f tok/s  calls=%d" % (model, out / duration, sum(1 for c in pi_calls if c[2] == model)))


if __name__ == "__main__":
    main()
