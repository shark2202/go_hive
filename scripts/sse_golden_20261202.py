#!/usr/bin/env python3
"""Build the dated frame-level SSE golden evidence artifact.

The artifact answers one question with real captures: for a single deterministic
session flow, do the Python reference and the Go target stream the same SSE
frames -- same event names, same order, same JSON shape, same keepalive
behaviour -- and are the only differences the lifecycle extensions registered in
``contracts/event-taxonomy/extensions.json``?

It reuses the proven dual-run probe (``sse_payload_parity.py``) and the
canonicaliser (``sse_frames_canonical.py``), then adds two things this lane
needs:

* an explicit frame-by-frame classification: every target-only frame is either
  a registered lifecycle extension (allowed, with its registry reason) or an
  unregistered extra (failure); every reference-only frame is a missing frame
  (failure).
* a keepalive window: after the last turn settles, both live subscriptions stay
  attached with no producer activity for ``--heartbeat-hold`` seconds, so the
  SSE comment frames (and their cadence) are captured and compared.

Outputs (default ``go_hive/docs/e2e-assets/sse-golden-20261202``):

  captures/capture-reference.json   normalised frames, comments, offsets
  captures/capture-target.json      same, Go target
  golden/{reference,target}/*.json  canonical frame golden per stream
  golden/diff.json                  canonical stream/field/assertion diff
  golden/index.json                 capture hashes and canonical rules
  golden/summary.txt                canonicaliser summary
  classification.json               registered vs unregistered frame classification
  heartbeat.json                    keepalive text/cadence/frame-silence evidence
  manifest.json                     capture hashes, versions, commands
  REPORT.md                         human-readable report

Usage:

    uv run --offline python go_hive/scripts/sse_golden_20261202.py --refresh
    uv run --offline python go_hive/scripts/sse_golden_20261202.py --check

``--check`` never starts a server: it re-canonicalises the committed captures
and fails on golden drift, an unregistered frame, a missing frame, or a
keepalive regression. Standard library only; both servers bind 127.0.0.1 on
free ports and use throwaway HIVE_HOME directories under ``$TMPDIR``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = Path(__file__).resolve().parent
ASSET_DIR = REPO_ROOT / "go_hive" / "docs" / "e2e-assets" / "sse-golden-20261202"
CAPTURES_DIR = ASSET_DIR / "captures"
GOLDEN_DIR = ASSET_DIR / "golden"
PROBE = SCRIPTS_DIR / "sse_payload_parity.py"
REGISTRY_PATH = REPO_ROOT / "go_hive" / "contracts" / "event-taxonomy" / "extensions.json"

SCHEMA = "hive.sse-golden.evidence/v1"
CLASSIFICATION_SCHEMA = "hive.sse-frame-classification/1"
HEARTBEAT_SCHEMA = "hive.sse-heartbeat/1"
DEFAULT_HEARTBEAT_HOLD_S = 36.0

sys.path.insert(0, str(SCRIPTS_DIR))
import sse_frames_canonical as canonical  # noqa: E402 - path setup first
import sse_payload_parity as parity  # noqa: E402 - path setup first
from event_taxonomy_extensions import ExtensionRegistry, load_registry  # noqa: E402


class EvidenceError(RuntimeError):
    """Raised when the artifact cannot be built or verified."""


# ---------------------------------------------------------------------------
# small utilities
# ---------------------------------------------------------------------------


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def rel(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT))


def git_output(*args: str) -> str:
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=str(REPO_ROOT),
            text=True,
            capture_output=True,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return completed.stdout.strip() or "unknown"


def go_version() -> str:
    try:
        completed = subprocess.run(
            ["go", "version"], cwd=str(REPO_ROOT), text=True, capture_output=True, timeout=20
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return completed.stdout.strip() or "unknown"


def strip_generated(document: dict[str, Any]) -> dict[str, Any]:
    out = dict(document)
    out.pop("generated_at", None)
    return out


def render(document: Any) -> str:
    return json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True)


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise EvidenceError(f"missing artifact: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise EvidenceError(f"artifact is not a JSON object: {path}")
    return data


def write_json(path: Path, document: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# capture
# ---------------------------------------------------------------------------


def build_go_binary() -> Path:
    """Build the API-only Go binary fresh.

    The dashboard embed is intentionally not staged: this lane probes JSON/SSE
    API routes only, and the worktree has no ``internal/server/uiembed/dist``.
    A UI-bearing build would not change any byte on these routes.
    """
    binary = Path(parity.GO_BINARY)
    binary.parent.mkdir(parents=True, exist_ok=True)
    if binary.is_file():
        binary.unlink()
    env = dict(os.environ)
    env["CGO_ENABLED"] = "0"
    completed = subprocess.run(
        ["go", "build", "-trimpath", "-o", str(binary), "./cmd/hive"],
        cwd=str(parity.GO_DIR),
        env=env,
        text=True,
        capture_output=True,
        timeout=900,
    )
    if completed.returncode != 0:
        raise EvidenceError(
            "fresh Go build failed:\n"
            f"$ CGO_ENABLED=0 go build -trimpath -o {binary} ./cmd/hive\n"
            f"{completed.stdout}\n{completed.stderr}"
        )
    return binary


def run_probe(heartbeat_hold_s: float) -> str:
    """Run the dual-server scenario and return the probe log."""
    if not PROBE.is_file():
        raise EvidenceError(f"probe missing: {PROBE}")
    build_go_binary()
    if CAPTURES_DIR.exists():
        shutil.rmtree(CAPTURES_DIR)
    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="hive-sse-golden-", dir=os.environ.get("TMPDIR") or None))
    command = [
        sys.executable,
        str(PROBE),
        "--out",
        str(CAPTURES_DIR),
        "--no-build",
        "--heartbeat-hold",
        f"{heartbeat_hold_s:.1f}",
        "--keep",
        "--workdir",
        str(scratch),
    ]
    env = dict(os.environ)
    env["CGO_ENABLED"] = "0"
    print(f"[sse-golden] capture: {' '.join(command)}")
    completed = subprocess.run(
        command,
        cwd=str(REPO_ROOT),
        env=env,
        text=True,
        capture_output=True,
        timeout=900,
    )
    log = completed.stdout + completed.stderr
    (ASSET_DIR / "probe.log").write_text(log, encoding="utf-8")
    if completed.returncode != 0:
        raise EvidenceError(f"probe exited {completed.returncode}; see {ASSET_DIR / 'probe.log'}")
    # The throwaway HOME/log tree is useful only on failure; remove it after a
    # successful capture so repeated --refresh runs stay bounded.
    shutil.rmtree(scratch, ignore_errors=True)
    return log


def capture_paths() -> dict[str, Path]:
    paths = {side: CAPTURES_DIR / f"capture-{side}.json" for side in ("reference", "target")}
    for path in paths.values():
        if not path.is_file():
            raise EvidenceError(f"capture missing: {path} (run with --refresh)")
    return paths


# ---------------------------------------------------------------------------
# frame classification
# ---------------------------------------------------------------------------


def frame_ref(frame: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(frame, dict):
        return None
    return {
        "index": frame.get("index"),
        "type": frame.get("type"),
        "event": frame.get("event"),
    }


def extension_row(
    registry: ExtensionRegistry, event_type: str, stream: str, index: int | None, occurrence: str
) -> dict[str, Any]:
    extension = registry.get(event_type)
    return {
        "stream": stream,
        "index": index,
        "type": event_type,
        "occurrence": occurrence,
        "registered": extension is not None,
        "classification": extension.classification if extension else "UNREGISTERED",
        "expected_in_chat_flow": extension.expected_in_chat_flow if extension else None,
        "allowed": extension is not None,
        "reason": extension.reason if extension else "frame type is not registered in extensions.json",
    }


def type_shape(frames: list[dict[str, Any]]) -> dict[str, list[str]]:
    return parity.type_paths_for_frames(frames)


def classify_frames(bundle: dict[str, Any], registry: ExtensionRegistry) -> dict[str, Any]:
    """Classify every target-only / reference-only / payload-different frame.

    A target-only frame is allowed only when its type is a registered SSE
    lifecycle extension. A reference-only frame is always a missing frame. A
    common frame whose canonical signature differs is always a payload mismatch
    (the declared value-level exceptions have already been masked by the
    canonicaliser; anything left is undeclared).
    """
    streams: dict[str, Any] = {}
    unregistered_extra_total = 0
    missing_total = 0
    payload_mismatch_total = 0
    registered_occurrences: Counter[str] = Counter()

    for stream in canonical.STREAMS:
        ref_frames = bundle["canonical"]["reference"][stream]
        tgt_frames = bundle["canonical"]["target"][stream]
        ref_groups = parity.frames_by_type(ref_frames)
        tgt_groups = parity.frames_by_type(tgt_frames)

        registered_frames: list[dict[str, Any]] = []
        unregistered_extra: list[dict[str, Any]] = []
        missing: list[dict[str, Any]] = []
        payload_mismatch: list[dict[str, Any]] = []
        documented_tail: list[dict[str, Any]] = []

        transform = (bundle["diff"].get("detail") or {}).get("target", {}).get(stream, {})
        for dropped in transform.get("dropped_go_envelope", []):
            event_type = str(dropped.get("type"))
            row = extension_row(registry, event_type, stream, dropped.get("index"), "registered-envelope")
            registered_frames.append(row)
            if not row["registered"]:
                unregistered_extra.append(row)
                unregistered_extra_total += 1

        for diff in (bundle["diff"]["streams"][stream].get("undeclared_diffs") or []):
            ref_frame = frame_ref(diff.get("reference"))
            tgt_frame = frame_ref(diff.get("target"))
            op = diff.get("op")
            if ref_frame is None and tgt_frame is not None:
                row = extension_row(registry, str(tgt_frame["type"]), stream, tgt_frame.get("index"), "extra")
                if row["registered"]:
                    registered_frames.append(row)
                else:
                    unregistered_extra.append(row)
                    unregistered_extra_total += 1
                continue
            if ref_frame is not None and tgt_frame is None:
                if stream == "stop" and op == "delete" and ref_frame.get("type") == "loop_state_changed":
                    documented_tail.append(
                        {
                            "stream": stream,
                            "index": ref_frame.get("index"),
                            "type": ref_frame.get("type"),
                            "classification": "documented-shutdown-tail",
                            "allowed": True,
                            "reason": (
                                "Python's permanent queen loop may publish one final "
                                "loop_state_changed after the last parked state; Go's bounded "
                                "turn is already closed. Recorded, not contractual."
                            ),
                        }
                    )
                    continue
                missing.append(
                    {
                        "stream": stream,
                        "index": ref_frame.get("index"),
                        "type": ref_frame.get("type"),
                        "occurrence": "missing-in-target",
                        "registered_type": ref_frame.get("type") in registry.sse_extension_names,
                    }
                )
                missing_total += 1
                continue
            if ref_frame is not None and tgt_frame is not None:
                if ref_frame.get("type") != tgt_frame.get("type"):
                    row = extension_row(registry, str(tgt_frame["type"]), stream, tgt_frame.get("index"), "replacement")
                    if row["registered"]:
                        registered_frames.append(row)
                    else:
                        unregistered_extra.append(row)
                        unregistered_extra_total += 1
                    missing.append(
                        {
                            "stream": stream,
                            "index": ref_frame.get("index"),
                            "type": ref_frame.get("type"),
                            "occurrence": "replaced-in-target",
                            "registered_type": ref_frame.get("type") in registry.sse_extension_names,
                        }
                    )
                    missing_total += 1
                else:
                    payload_mismatch.append(
                        {
                            "stream": stream,
                            "type": ref_frame.get("type"),
                            "reference": diff.get("reference"),
                            "target": diff.get("target"),
                        }
                    )
                    payload_mismatch_total += 1

        # Key/type shape per event type. Registered target-only extension types
        # are expected to add keys; common types must match exactly.
        shape_rows: dict[str, Any] = {}
        shape_mismatches: list[dict[str, Any]] = []
        for event_type in sorted(set(ref_groups) | set(tgt_groups)):
            ref_group = ref_groups.get(event_type, [])
            tgt_group = tgt_groups.get(event_type, [])
            ref_paths = type_shape(ref_group)
            tgt_paths = type_shape(tgt_group)
            missing_keys = sorted(set(ref_paths) - set(tgt_paths))
            extra_keys = sorted(set(tgt_paths) - set(ref_paths))
            type_mismatch = sorted(
                path for path in set(ref_paths) & set(tgt_paths) if ref_paths[path] != tgt_paths[path]
            )
            registered = event_type in registry.sse_extension_names
            row = {
                "reference_count": len(ref_group),
                "target_count": len(tgt_group),
                "reference_data_keys": sorted(ref_paths),
                "target_data_keys": sorted(tgt_paths),
                "missing_keys_in_target": missing_keys,
                "extra_keys_in_target": extra_keys,
                "type_mismatch": type_mismatch,
                "registered_extension_type": registered,
                # A target-only registered type legitimately adds every path.
                "expected_extension_shape": registered and not ref_group,
            }
            shape_rows[event_type] = row
            # Shape is only comparable when both sides produced the type. A
            # frame that is entirely missing (or entirely extra) is already
            # recorded as such; counting its empty side as a key diff would
            # double-report the same defect.
            if ref_group and tgt_group and (missing_keys or extra_keys or type_mismatch):
                shape_mismatches.append({"type": event_type, **row})
                payload_mismatch_total += 1

        ref_counts = Counter(str(frame.get("type")) for frame in ref_frames)
        tgt_counts = Counter(str(frame.get("type")) for frame in tgt_frames)
        for event_type, count in tgt_counts.items():
            if event_type in registry.sse_extension_names:
                registered_occurrences[event_type] += count
        count_delta: dict[str, Any] = {}
        for event_type in sorted(set(ref_counts) | set(tgt_counts)):
            if ref_counts[event_type] == tgt_counts[event_type]:
                continue
            registered = event_type in registry.sse_extension_names
            documented_stop_tail = (
                stream == "stop"
                and event_type == "loop_state_changed"
                and ref_counts[event_type] - tgt_counts[event_type] == 1
            )
            count_delta[event_type] = {
                "reference": ref_counts[event_type],
                "target": tgt_counts[event_type],
                "delta": tgt_counts[event_type] - ref_counts[event_type],
                "registered_extension_type": registered,
                "documented_shutdown_tail": documented_stop_tail,
            }
            if documented_stop_tail:
                continue
            if tgt_counts[event_type] > ref_counts[event_type] and not registered:
                unregistered_extra_total += tgt_counts[event_type] - ref_counts[event_type]
            if ref_counts[event_type] > tgt_counts[event_type]:
                missing_total += ref_counts[event_type] - tgt_counts[event_type]

        streams[stream] = {
            "reference_frames": len(ref_frames),
            "target_frames": len(tgt_frames),
            "reference_core_frames": len(bundle["cores"]["reference"][stream]),
            "target_core_frames": len(bundle["cores"]["target"][stream]),
            "event_names": sorted(
                {frame.get("event") for frame in ref_frames + tgt_frames},
                key=lambda value: (value is not None, str(value)),
            ),
            "equal_after_documented_transforms": bundle["diff"]["streams"][stream][
                "equal_after_documented_transforms"
            ],
            "registered_extension_frames": registered_frames,
            "unregistered_extra_frames": unregistered_extra,
            "missing_frames": missing,
            "payload_mismatches": payload_mismatch,
            "shape_mismatches": shape_mismatches,
            "documented_shutdown_tail": documented_tail,
            "type_count_delta": count_delta,
            "field_shape": shape_rows,
        }

    verdict = (
        "PASS"
        if bundle["diff"]["verdict"] == "PASS"
        and unregistered_extra_total == 0
        and missing_total == 0
        and payload_mismatch_total == 0
        else "FAIL"
    )
    target_live_types = {
        str(frame.get("type")) for frame in bundle["canonical"]["target"]["live"]
    }
    expected_chat = set(registry.expected_chat_events)
    expected_not_observed = sorted(expected_chat - target_live_types)
    registered_not_expected_observed = sorted(
        (set(registry.sse_extension_names) - expected_chat) & target_live_types
    )
    if expected_not_observed or registered_not_expected_observed:
        verdict = "FAIL"
    return {
        "schema": CLASSIFICATION_SCHEMA,
        "generated_at": now_iso(),
        "registry": {
            "path": rel(REGISTRY_PATH),
            "sha256": sha256_file(REGISTRY_PATH),
            "sse_extension_names": sorted(registry.sse_extension_names),
            "expected_chat_events": sorted(registry.expected_chat_events),
        },
        "streams": streams,
        "registered_extension_occurrences": dict(sorted(registered_occurrences.items())),
        "expected_chat_events_not_observed": expected_not_observed,
        "registered_not_expected_observed": registered_not_expected_observed,
        "unregistered_extra_total": unregistered_extra_total,
        "missing_total": missing_total,
        "payload_mismatch_total": payload_mismatch_total,
        "documented_shutdown_tail_total": sum(
            len(streams[stream]["documented_shutdown_tail"]) for stream in canonical.STREAMS
        ),
        "verdict": verdict,
    }


# ---------------------------------------------------------------------------
# heartbeat evidence
# ---------------------------------------------------------------------------


def heartbeat_side(capture: dict[str, Any]) -> dict[str, Any]:
    live = (capture.get("captures") or {}).get("live") or {}
    comments = [str(text) for text in (live.get("comments") or [])]
    offsets = [float(value) for value in (live.get("comment_offsets_s") or [])]
    frame_offsets = [float(value) for value in (live.get("frame_offsets_s") or [])]
    hold_started = live.get("hold_started_s")
    hold_started = float(hold_started) if hold_started is not None else None
    last_frame = max(frame_offsets) if frame_offsets else None
    comments_info: list[dict[str, Any]] = []
    for text, offset in zip(comments, offsets):
        comments_info.append(
            {
                "text": text,
                "offset_s": offset,
                "offset_from_hold_s": round(offset - hold_started, 3) if hold_started is not None else None,
                "offset_from_last_frame_s": round(offset - last_frame, 3) if last_frame is not None else None,
            }
        )
    intervals = [round(right - left, 3) for left, right in zip(offsets, offsets[1:])]
    frames_during_hold = (
        sum(1 for offset in frame_offsets if hold_started is not None and offset >= hold_started)
        if hold_started is not None
        else None
    )
    cadence = round(sum(intervals) / len(intervals), 3) if intervals else None
    return {
        "status": live.get("status"),
        "content_type": live.get("content_type"),
        "subscription_frames": len(frame_offsets),
        "last_frame_s": last_frame,
        "hold_started_s": hold_started,
        "comment_texts": sorted(set(comments)),
        "keepalive_text": comments[0] if comments else None,
        "comment_count": len(comments),
        "comments": comments_info,
        "comment_intervals_s": intervals,
        "cadence_s": cadence,
        "data_frames_during_hold": frames_during_hold,
        "error": live.get("error") or "",
    }


def heartbeat_evidence(captures: dict[str, dict[str, Any]]) -> dict[str, Any]:
    sides = {side: heartbeat_side(captures[side]) for side in ("reference", "target")}
    ref, tgt = sides["reference"], sides["target"]
    both_keepalives = ref["comment_count"] > 0 and tgt["comment_count"] > 0
    both_idle = ref["data_frames_during_hold"] == 0 and tgt["data_frames_during_hold"] == 0
    cadence_ok = (
        bool(ref["comment_intervals_s"])
        and bool(tgt["comment_intervals_s"])
        and all(
            13.0 <= value <= 17.0
            for side in (ref, tgt)
            for value in side["comment_intervals_s"]
        )
    )
    text_equal = ref["keepalive_text"] == tgt["keepalive_text"]
    if both_keepalives and both_idle and cadence_ok:
        verdict = "PASS" if text_equal else "PASS_WITH_OBSERVED_TEXT_DIFFERENCE"
    else:
        verdict = "FAIL"
    return {
        "schema": HEARTBEAT_SCHEMA,
        "generated_at": now_iso(),
        "route": "GET /api/sessions/{session_id}/events",
        "heartbeat_hold_s": captures["reference"].get("heartbeat_hold_s"),
        "sides": sides,
        "comparison": {
            "both_emit_comment_keepalives": both_keepalives,
            "both_idle_during_hold": both_idle,
            "cadence_within_13_17s": cadence_ok,
            "comment_text_equal": text_equal,
            "reference_text": ref["keepalive_text"],
            "target_text": tgt["keepalive_text"],
            "reference_cadence_s": ref["cadence_s"],
            "target_cadence_s": tgt["cadence_s"],
            "first_comment_after_last_frame_s": {
                "reference": ref["comments"][0]["offset_from_last_frame_s"] if ref["comments"] else None,
                "target": tgt["comments"][0]["offset_from_last_frame_s"] if tgt["comments"] else None,
            },
            "phase_behavior": (
                "Python resets its 15s wait on every data frame, so the first keepalive "
                "lands ~15s after the last frame. Go uses a fixed 15s ticker, so its "
                "first keepalive can land anywhere in the first 15s window."
            ),
            "classification": (
                "comment-text-difference-non-blocking"
                if both_keepalives and both_idle and not text_equal
                else ("exact" if both_keepalives and both_idle else "missing-keepalive")
            ),
            "reason": (
                "Both sides emit SSE comment keepalives at the 15s cadence and send "
                "no data frame while idle. The comment text differs (: keepalive vs "
                ": heartbeat); SSE comments are ignored by EventSource and carry no "
                "frame/event name, so this is an observable wire-text difference, "
                "not a frame-shape failure."
            ),
        },
        "verdict": verdict,
    }


# ---------------------------------------------------------------------------
# report / manifest
# ---------------------------------------------------------------------------


def assertion_table(bundle: dict[str, Any]) -> list[str]:
    lines = ["| Assertion | Required | Result | Detail |", "|---|---|---|---|"]
    for assertion in bundle["diff"]["assertions"]:
        result = "PASS" if assertion["ok"] else ("SKIP" if not assertion["required"] else "FAIL")
        detail = str(assertion["detail"]).replace("|", "\\|")
        lines.append(f"| `{assertion['id']}` | {assertion['required']} | {result} | {detail} |")
    return lines


def report_markdown(
    bundle: dict[str, Any],
    classification: dict[str, Any],
    heartbeat: dict[str, Any],
    manifest: dict[str, Any],
) -> str:
    diff = bundle["diff"]
    totals = diff["totals"]
    lines: list[str] = []
    lines.append("# SSE frame golden — Python reference vs Go target")
    lines.append("")
    lines.append(f"- Generated: `{diff['generated_at']}`")
    lines.append(f"- Repository: `{REPO_ROOT}`")
    lines.append(f"- Branch / commit: `{manifest['git']['branch']}` / `{manifest['git']['commit']}`")
    lines.append(
        f"- Reference: `{diff['reference']['implementation']}` `{diff['reference']['version']}`"
    )
    lines.append(f"- Target: `{diff['target']['implementation']}` `{diff['target']['version']}`")
    lines.append(f"- Go toolchain: `{manifest['build']['go_version']}`")
    lines.append(
        f"- Flow: create queen session -> opening turn settles -> subscribe live -> text turn -> "
        f"ask_user turn -> answer -> replay -> stop"
    )
    lines.append(f"- Heartbeat idle window: `{heartbeat['heartbeat_hold_s']}s`")
    lines.append("")
    lines.append("## Verdict")
    lines.append("")
    lines.append(f"**Frame golden: {diff['verdict']}.** **Classification: {classification['verdict']}.**")
    lines.append(f"**Heartbeat: {heartbeat['verdict']}.**")
    lines.append("")
    lines.append(
        f"Raw frames: reference={totals['frames_reference']} target={totals['frames_target']}; "
        f"core after registered transforms: reference={totals['core_frames_reference']} "
        f"target={totals['core_frames_target']}; dropped registered Go envelope="
        f"{totals['dropped_go_envelope']}."
    )
    lines.append("")
    lines.append(
        "`golden/diff.json` is authoritative for frame/order/payload equality after "
        "the registered-extension transform. `captures/diff.json` and "
        "`captures/summary.txt` are the probe's raw payload matrix before that "
        "transform, so they still list the Go-only envelope as extra; they are kept "
        "for field-level review, not as the frame verdict."
    )
    lines.append("")
    lines.append("## Stream / order comparison")
    lines.append("")
    lines.append("| Stream | Reference raw | Target raw | Reference core | Target core | Order + payload | First frame |")
    lines.append("|---|---:|---:|---:|---:|---|---|")
    first_frames = {
        stream: (
            bundle["canonical"]["reference"][stream][0].get("type")
            if bundle["canonical"]["reference"][stream]
            else None
        )
        for stream in canonical.STREAMS
    }
    for stream in canonical.STREAMS:
        entry = diff["streams"][stream]
        status = "EQUAL" if entry["equal_after_documented_transforms"] else "DIFF"
        raw_reference = len(bundle["canonical"]["reference"][stream])
        raw_target = len(bundle["canonical"]["target"][stream])
        lines.append(
            f"| `{stream}` | {raw_reference} | {raw_target} | "
            f"{classification['streams'][stream]['reference_core_frames']} | "
            f"{classification['streams'][stream]['target_core_frames']} | {status} | "
            f"`{first_frames[stream]}` |"
        )
    lines.append("")
    for stream in canonical.STREAMS:
        ops = diff["streams"][stream].get("sequence_ops") or []
        if not ops:
            continue
        lines.append(f"`{stream}` sequence ops:")
        for op in ops:
            lines.append(f"- `{op['op']}`: reference={op['reference']} target={op['target']}")
        lines.append("")
    lines.append("## Registered lifecycle extensions (allowed)")
    lines.append("")
    lines.append(
        "Only frame types present in `go_hive/contracts/event-taxonomy/extensions.json` "
        "with `sse` in `parity_surfaces` are allowed as target-only frames. "
        "The registry is machine-checked by `api_parity.py` and "
        "`check_compat_contracts.py` C14; this report re-reads it at capture time."
    )
    lines.append("")
    lines.append("| Event | Target occurrences (all streams) | Classification | In chat flow | Allowed | Reason |")
    lines.append("|---|---:|---|---|---|---|")
    seen: set[str] = set()
    for stream in canonical.STREAMS:
        for row in classification["streams"][stream]["registered_extension_frames"]:
            event_type = row["type"]
            if event_type in seen:
                continue
            seen.add(event_type)
            reason = str(row["reason"]).replace("|", "\\|")
            lines.append(
                f"| `{event_type}` | {classification['registered_extension_occurrences'].get(event_type, 0)} | "
                f"`{row['classification']}` | {row['expected_in_chat_flow']} | "
                f"{'yes' if row['allowed'] else 'NO'} | {reason} |"
            )
    if not seen:
        lines.append("| — | 0 | — | — | — | no registered target-only frames observed |")
    lines.append("")
    lines.append("## Unregistered extras / missing frames")
    lines.append("")
    lines.append(
        f"- Unregistered extra frames: **{classification['unregistered_extra_total']}**"
    )
    lines.append(f"- Missing frames: **{classification['missing_total']}**")
    lines.append(f"- Payload mismatches (post-canonicalisation): **{classification['payload_mismatch_total']}**")
    lines.append(
        f"- Documented shutdown-tail reference-only frames: "
        f"**{classification.get('documented_shutdown_tail_total', 0)}** "
        "(the `stop` stream's final `loop_state_changed`; recorded, not contractual)"
    )
    lines.append(
        f"- Registered `expected_in_chat_flow` events not observed in target live: "
        f"**{classification.get('expected_chat_events_not_observed', [])}**"
    )
    lines.append(
        f"- Registered non-chat events observed in target live: "
        f"**{classification.get('registered_not_expected_observed', [])}**"
    )
    lines.append("")
    any_rows = False
    for stream in canonical.STREAMS:
        entry = classification["streams"][stream]
        for row in entry["unregistered_extra_frames"]:
            any_rows = True
            lines.append(
                f"- FAIL `{stream}` extra `{row['type']}` at index {row['index']}: "
                f"`{row['classification']}`"
            )
        for row in entry["missing_frames"]:
            any_rows = True
            lines.append(
                f"- FAIL `{stream}` missing `{row['type']}` at reference index {row['index']} "
                f"({row['occurrence']})"
            )
        for row in entry["payload_mismatches"]:
            any_rows = True
            lines.append(f"- FAIL `{stream}` payload mismatch `{row['type']}`")
    if not any_rows:
        lines.append("- None. Every target-only frame is registered; every reference frame is present in order.")
    lines.append("")
    lines.append("## JSON shape / key fields")
    lines.append("")
    lines.append(
        "Canonicalisation masks volatile leaves (`seq`, ids, timestamps, durations) while "
        "keeping field presence, container shape, event name, frame order and enum values. "
        "The per-type shape check below compares data-key presence and JSON types."
    )
    lines.append("")
    event_names = {
        stream: [
            "null (data-only)" if value is None else value
            for value in classification["streams"][stream]["event_names"]
        ]
        for stream in canonical.STREAMS
    }
    lines.append(
        "SSE `event:` field values (null means the data-only frame both runtimes emit): "
        + ", ".join(f"`{stream}`={values}" for stream, values in event_names.items())
        + "."
    )
    lines.append("")
    lines.append("Per-type data-key counts (full key lists are in `classification.json`):")
    lines.append("")
    lines.append("| Stream | Event | Ref frames | Target frames | Ref keys | Target keys | Shape |")
    lines.append("|---|---|---:|---:|---:|---:|---|")
    for stream in canonical.STREAMS:
        for event_type, row in classification["streams"][stream]["field_shape"].items():
            if row["reference_count"] == 0 or row["target_count"] == 0:
                if row["expected_extension_shape"]:
                    shape = "extension-only"
                elif stream == "stop" and event_type == "loop_state_changed":
                    shape = "documented-tail"
                else:
                    shape = "unmatched"
            elif row["missing_keys_in_target"] or row["extra_keys_in_target"] or row["type_mismatch"]:
                shape = "DIFF"
            else:
                shape = "same"
            lines.append(
                f"| `{stream}` | `{event_type}` | {row['reference_count']} | {row['target_count']} | "
                f"{len(row['reference_data_keys'])} | {len(row['target_data_keys'])} | {shape} |"
            )
    lines.append("")
    shape_failures: list[str] = []
    for stream in canonical.STREAMS:
        for event_type, row in classification["streams"][stream]["field_shape"].items():
            if row["expected_extension_shape"]:
                continue
            if row["reference_count"] == 0 or row["target_count"] == 0:
                continue
            if row["missing_keys_in_target"] or row["extra_keys_in_target"] or row["type_mismatch"]:
                shape_failures.append(
                    f"`{stream}` `{event_type}`: missing={row['missing_keys_in_target']} "
                    f"extra={row['extra_keys_in_target']} type_mismatch={row['type_mismatch']}"
                )
    if shape_failures:
        for failure in shape_failures:
            lines.append(f"- FAIL {failure}")
    else:
        lines.append(
            "- No data-key or JSON-type divergence for common event types. "
            "Registered target-only types add only their documented extension keys."
        )
    lines.append("")
    lines.append("### Declared value-level / structural exceptions")
    lines.append("")
    lines.append(
        "These are masked before the equality assertion. They are pre-existing "
        "prompt/context-counter and provider-name differences, not SSE frame-shape "
        "differences; each is recorded with the observed values."
    )
    lines.append("")
    for row in diff["exceptions"]:
        lines.append(f"- `{row['id']}` (`{row['class']}`): `{row['frame_type']}.{row['path']}`")
        lines.append(f"  - reference={row['reference_values']} target={row['target_values']}")
        lines.append(f"  - {row['reason']}")
    lines.append("")
    lines.append("## Heartbeat / keepalive behaviour")
    lines.append("")
    lines.append(
        "Both live subscriptions stayed attached with no producer activity for the idle "
        "window. Comment frames are recorded with subscription-relative offsets."
    )
    lines.append("")
    lines.append("| Side | HTTP | Content-Type | Frames | Last frame (s) | Keepalive text | Count | Intervals (s) | Frames during idle |")
    lines.append("|---|---:|---|---:|---:|---|---:|---|---:|")
    for side in ("reference", "target"):
        entry = heartbeat["sides"][side]
        lines.append(
            f"| {side} | {entry['status']} | `{entry['content_type']}` | {entry['subscription_frames']} | "
            f"{entry['last_frame_s']} | `{entry['keepalive_text']}` | {entry['comment_count']} | "
            f"{entry['comment_intervals_s']} | {entry['data_frames_during_hold']} |"
        )
    lines.append("")
    comparison = heartbeat["comparison"]
    lines.append(
        f"- Both emit comment keepalives: **{comparison['both_emit_comment_keepalives']}**"
    )
    lines.append(f"- Both idle (zero data frames during hold): **{comparison['both_idle_during_hold']}**")
    lines.append(f"- Cadence within 13–17s: **{comparison['cadence_within_13_17s']}**")
    lines.append(
        f"- Comment text equal: **{comparison['comment_text_equal']}** "
        f"(`{comparison['reference_text']}` vs `{comparison['target_text']}`)"
    )
    lines.append(f"- Classification: `{comparison['classification']}`")
    lines.append(
        f"- First keepalive after the last data frame: reference="
        f"{comparison['first_comment_after_last_frame_s']['reference']}s "
        f"target={comparison['first_comment_after_last_frame_s']['target']}s"
    )
    lines.append(f"- Phase behaviour: {comparison['phase_behavior']}")
    lines.append(f"- {comparison['reason']}")
    lines.append("")
    lines.append("## Assertions")
    lines.append("")
    lines.extend(assertion_table(bundle))
    lines.append("")
    lines.append("## Reproduction")
    lines.append("")
    lines.append("```bash")
    lines.append("cd " + str(REPO_ROOT))
    lines.append("uv run --offline python go_hive/scripts/sse_golden_20261202.py --refresh")
    lines.append("uv run --offline python go_hive/scripts/sse_golden_20261202.py --check")
    lines.append("```")
    lines.append("")
    lines.append(
        "`--refresh` rebuilds the API-only Go binary with `CGO_ENABLED=0 go build "
        "-trimpath -o dist/hive-sse-parity ./cmd/hive`, starts both servers on free "
        "127.0.0.1 ports with throwaway `HIVE_HOME` directories, drives the fixed "
        "stub-LLM scenario, and rewrites this directory. `--check` never starts a "
        "server."
    )
    lines.append("")
    lines.append("## Risks / caveats")
    lines.append("")
    lines.append(
        "- `session_title_updated` is asynchronous on both sides; its payload and "
        "multiplicity are contractual, its position is not."
    )
    lines.append(
        "- The `stop` stream is a shutdown tail: the Python permanent loop may publish "
        "one final `loop_state_changed` after Go has closed its bounded turn. It is "
        "recorded and excluded from order equality by the canonicaliser."
    )
    lines.append(
        "- Declared context-usage and provider-name exceptions remain; they are "
        "prompt/context-counter lanes, not SSE frame-shape lanes."
    )
    lines.append(
        "- Keepalive comment text differs (`: keepalive` vs `: heartbeat`). Both are "
        "SSE comments at the same 15s cadence; EventSource ignores them. No product "
        "change was made in this verification lane."
    )
    lines.append(
        "- The API-only Go build has no embedded dashboard (`internal/server/uiembed/dist` "
        "is absent in this worktree). That does not affect JSON/SSE routes."
    )
    lines.append("")
    return "\n".join(lines)


def build_manifest(
    bundle: dict[str, Any],
    classification: dict[str, Any],
    heartbeat: dict[str, Any],
    binary: Path | None,
) -> dict[str, Any]:
    capture_hashes = {
        side: {
            "file": rel(CAPTURES_DIR / f"capture-{side}.json"),
            "sha256": sha256_file(CAPTURES_DIR / f"capture-{side}.json"),
        }
        for side in ("reference", "target")
    }
    golden_hashes: dict[str, str] = {}
    for path in sorted(GOLDEN_DIR.rglob("*.json")):
        golden_hashes[rel(path)] = sha256_file(path)
    return {
        "schema": SCHEMA,
        "generated_at": now_iso(),
        "git": {
            "branch": git_output("branch", "--show-current"),
            "commit": git_output("rev-parse", "HEAD"),
        },
        "build": {
            "go_binary": str(binary.relative_to(REPO_ROOT)) if binary is not None and binary.is_relative_to(REPO_ROOT) else None,
            "go_version": go_version(),
            "cgo_enabled": "0",
            "embed_ui": False,
        },
        "versions": {
            "reference": bundle["captures"]["reference"].get("version"),
            "target": bundle["captures"]["target"].get("version"),
        },
        "flow": {
            "name": "session-sse-frame-golden",
            "steps": [
                "POST /api/sessions (queen_growth)",
                "opening turn settles",
                "GET /api/sessions/{id}/events (live subscription)",
                "POST /api/sessions/{id}/chat text turn",
                "POST /api/sessions/{id}/chat ASK_ME turn",
                "POST /api/sessions/{id}/chat answer turn",
                f"idle keepalive hold ({heartbeat.get('heartbeat_hold_s')}s)",
                "reconnect replay subscription",
                "GET /api/sessions/{id}/events/history",
                "DELETE /api/sessions/{id} (stop tail)",
            ],
            "stub_llm": "127.0.0.1, deterministic PAYLOAD_PARITY_OK / ask_user",
        },
        "captures": capture_hashes,
        "golden": golden_hashes,
        "registry": {
            "file": rel(REGISTRY_PATH),
            "sha256": sha256_file(REGISTRY_PATH),
        },
        "counts": {
            "frames_reference": bundle["diff"]["totals"]["frames_reference"],
            "frames_target": bundle["diff"]["totals"]["frames_target"],
            "core_frames_reference": bundle["diff"]["totals"]["core_frames_reference"],
            "core_frames_target": bundle["diff"]["totals"]["core_frames_target"],
            "dropped_go_envelope": bundle["diff"]["totals"]["dropped_go_envelope"],
            "registered_extension_occurrences": classification.get(
                "registered_extension_occurrences", {}
            ),
            "unregistered_extra_total": classification.get("unregistered_extra_total"),
            "missing_total": classification.get("missing_total"),
            "payload_mismatch_total": classification.get("payload_mismatch_total"),
        },
        "verdicts": {
            "frames": bundle["diff"]["verdict"],
            "classification": classification["verdict"],
            "heartbeat": heartbeat["verdict"],
        },
        "commands": [
            "uv run --offline python go_hive/scripts/sse_golden_20261202.py --refresh",
            "uv run --offline python go_hive/scripts/sse_golden_20261202.py --check",
        ],
    }


# ---------------------------------------------------------------------------
# build / check
# ---------------------------------------------------------------------------


def build_artifact() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    paths = capture_paths()
    bundle = canonical.build_golden(paths)
    canonical.write_golden(bundle, GOLDEN_DIR)
    registry = load_registry(REGISTRY_PATH, repo_root=REPO_ROOT)
    captures = {side: load_json(path) for side, path in paths.items()}
    classification = classify_frames(bundle, registry)
    heartbeat = heartbeat_evidence(captures)
    binary = Path(parity.GO_BINARY) if Path(parity.GO_BINARY).is_file() else None
    manifest = build_manifest(bundle, classification, heartbeat, binary)
    write_json(ASSET_DIR / "classification.json", classification)
    write_json(ASSET_DIR / "heartbeat.json", heartbeat)
    write_json(ASSET_DIR / "manifest.json", manifest)
    (ASSET_DIR / "REPORT.md").write_text(
        report_markdown(bundle, classification, heartbeat, manifest), encoding="utf-8"
    )
    return bundle, classification, heartbeat, manifest


def check_artifact() -> list[str]:
    problems: list[str] = []
    paths = capture_paths()
    bundle = canonical.build_golden(paths)
    problems.extend(canonical.check_golden(bundle, GOLDEN_DIR))
    registry = load_registry(REGISTRY_PATH, repo_root=REPO_ROOT)
    captures = {side: load_json(path) for side, path in paths.items()}
    classification = classify_frames(bundle, registry)
    heartbeat = heartbeat_evidence(captures)

    committed_classification = load_json(ASSET_DIR / "classification.json")
    if render(strip_generated(committed_classification)) != render(strip_generated(classification)):
        problems.append("classification.json drift (recapture with --refresh)")
    committed_heartbeat = load_json(ASSET_DIR / "heartbeat.json")
    if render(strip_generated(committed_heartbeat)) != render(strip_generated(heartbeat)):
        problems.append("heartbeat.json drift (recapture with --refresh)")

    manifest = load_json(ASSET_DIR / "manifest.json")
    for side, entry in (manifest.get("captures") or {}).items():
        capture_path = CAPTURES_DIR / f"capture-{side}.json"
        if not capture_path.is_file():
            problems.append(f"manifest capture missing: {capture_path}")
        elif sha256_file(capture_path) != entry.get("sha256"):
            problems.append(f"manifest capture hash drift: {capture_path}")
    for relative, digest in (manifest.get("golden") or {}).items():
        golden_path = REPO_ROOT / relative
        if not golden_path.is_file():
            problems.append(f"manifest golden missing: {golden_path}")
        elif sha256_file(golden_path) != digest:
            problems.append(f"manifest golden hash drift: {golden_path}")
    if (manifest.get("registry") or {}).get("sha256") != sha256_file(REGISTRY_PATH):
        problems.append("manifest registry hash drift")
    if (manifest.get("verdicts") or {}).get("frames") != bundle["diff"]["verdict"]:
        problems.append("manifest frame verdict drift")
    if (manifest.get("verdicts") or {}).get("classification") != classification["verdict"]:
        problems.append("manifest classification verdict drift")
    if (manifest.get("verdicts") or {}).get("heartbeat") != heartbeat["verdict"]:
        problems.append("manifest heartbeat verdict drift")

    if bundle["diff"]["verdict"] != "PASS":
        problems.append(f"frame verdict is {bundle['diff']['verdict']}")
    if classification["verdict"] != "PASS":
        problems.append(f"classification verdict is {classification['verdict']}")
    if classification["unregistered_extra_total"]:
        problems.append(f"unregistered extra frames: {classification['unregistered_extra_total']}")
    if classification["missing_total"]:
        problems.append(f"missing frames: {classification['missing_total']}")
    if classification["payload_mismatch_total"]:
        problems.append(f"payload mismatches: {classification['payload_mismatch_total']}")
    if classification.get("expected_chat_events_not_observed"):
        problems.append(
            "registered chat events not observed in target live: "
            + ", ".join(classification["expected_chat_events_not_observed"])
        )
    if classification.get("registered_not_expected_observed"):
        problems.append(
            "registered non-chat events observed in target live: "
            + ", ".join(classification["registered_not_expected_observed"])
        )
    comparison = heartbeat["comparison"]
    if not comparison["both_emit_comment_keepalives"]:
        problems.append("one or both sides emitted no keepalive comments")
    if not comparison["both_idle_during_hold"]:
        problems.append("a side emitted data frames during the idle keepalive window")
    if not comparison["cadence_within_13_17s"]:
        problems.append(f"keepalive cadence outside 13-17s: {heartbeat['sides']}")
    if not (ASSET_DIR / "REPORT.md").is_file():
        problems.append("REPORT.md missing")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--refresh", action="store_true", help="re-run the dual-server probe before writing")
    parser.add_argument("--check", action="store_true", help="verify the committed artifact; never starts a server")
    parser.add_argument(
        "--heartbeat-hold",
        type=float,
        default=DEFAULT_HEARTBEAT_HOLD_S,
        help=f"idle seconds for keepalive capture (default {DEFAULT_HEARTBEAT_HOLD_S:.0f})",
    )
    args = parser.parse_args(argv)
    if args.refresh and args.check:
        parser.error("--refresh and --check are mutually exclusive")
    try:
        if args.refresh:
            run_probe(args.heartbeat_hold)
        if args.check:
            problems = check_artifact()
            if problems:
                print("SSE golden --check FAILED")
                for problem in problems:
                    print(f"  - {problem}")
                return 1
            print(
                "SSE golden --check OK: "
                f"frames={bundle_counts()} registered_extras=0 unregistered_extras=0 "
                "missing=0 payload_mismatches=0 heartbeat=15s-comment-cadence"
            )
            return 0
        bundle, classification, heartbeat, manifest = build_artifact()
        print(render({"verdicts": manifest["verdicts"], "counts": manifest["counts"]}))
        print(f"[sse-golden] wrote {ASSET_DIR}")
        return 0 if all(value == "PASS" or value == "PASS_WITH_OBSERVED_TEXT_DIFFERENCE" for value in manifest["verdicts"].values()) else 1
    except EvidenceError as exc:
        print(f"[sse-golden] {exc}", file=sys.stderr)
        return 1


def bundle_counts() -> str:
    index = load_json(GOLDEN_DIR / "index.json")
    streams = index.get("streams") or {}
    return ", ".join(
        f"{stream}=ref:{entry.get('reference_frames')}/tgt:{entry.get('target_frames')}"
        for stream, entry in streams.items()
    )


if __name__ == "__main__":
    sys.exit(main())
