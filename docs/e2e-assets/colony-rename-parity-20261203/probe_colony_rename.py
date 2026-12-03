#!/usr/bin/env python3
"""Current-version colony rename disk-state probe.

Runs one rename on a disposable HOME against the Python reference handler and
the Go handler, then records the before/after metadata, session, run, worker
and source-session documents. The Python side is exercised through its real
aiohttp route; the Go side is exercised through the package's httptest mux
inside the focused regression test. No real home, network, or credentials are
used.

Usage:
    uv run --offline python go_hive/docs/e2e-assets/colony-rename-parity-20261203/probe_colony_rename.py

Exit codes: 0 when the accepted A43 difference is exactly reproduced,
1 when either side diverges from the recorded contract or the probe itself
cannot run.
"""

from __future__ import annotations

import asyncio
import copy
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
EVIDENCE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "core"))

from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

import framework.config as framework_config  # noqa: E402
from framework.host import colony_metadata  # noqa: E402
from framework.server import routes_colonies  # noqa: E402
from framework.server.session_manager import SessionManager  # noqa: E402

OLD = "old_colony"
NEW = "renamed_colony"


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def build_fixture(home: Path) -> tuple[Path, Path, dict[str, Path]]:
    colonies = home / "colonies"
    (home / "agents").mkdir(parents=True)
    colonies.mkdir()
    old_dir = colonies / OLD
    new_dir = colonies / NEW
    paths = {
        "metadata": old_dir / "metadata.json",
        "session": old_dir / "queens" / "queen_x" / "sessions" / "session_queen" / "meta.json",
        "worker_meta": old_dir / "workers" / "worker_1" / "meta.json",
        "worker_state": old_dir / "workers" / "worker_1" / "state.json",
        "run": old_dir / "runs" / "run_1.json",
        "source": home / "queens" / "queen_x" / "sessions" / "session_source" / "meta.json",
    }
    write_json(paths["metadata"], {
        "colony_id": OLD,
        "name": OLD,
        "id": "immutable-id",
        "queen_name": "queen_x",
        "queen_session_id": "session_queen",
        "source_session_id": "session_source",
        "created_at": "2026-01-02T03:04:05+00:00",
        "updated_at": "2026-01-02T03:04:06+00:00",
        "worker_profiles": [
            {"name": "default", "task": "", "skill_name": "", "integrations": {}},
        ],
        "custom_field": {"nested": [1, 2, 3], "keep": True},
    })
    write_json(paths["session"], {"agent_path": str(old_dir), "queen_id": "queen_x", "title": "history"})
    write_json(paths["worker_meta"], {
        "worker_id": "worker_1", "colony_id": OLD, "task": "collect",
        "profile": "default", "created_at": "2026-01-02T03:05:00+00:00",
    })
    write_json(paths["worker_state"], {
        "worker_id": "worker_1", "colony_id": OLD, "status": "paused", "resume_count": 2,
    })
    write_json(paths["run"], {"id": "run_1", "colony_id": OLD, "status": "running"})
    write_json(paths["source"], {
        "agent_path": str(old_dir), "spawned_colony_id": OLD,
        "colony_spawned": True, "queen_id": "queen_x",
    })
    write_json(home / "agents" / OLD / "worker.json", {"name": "Old Colony"})
    return old_dir, new_dir, paths


def snapshot(paths: dict[str, Path], *, moved: bool, old_dir: Path, new_dir: Path, home: Path) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for key, path in paths.items():
        after_path = Path(str(path))
        if moved:
            after_path = Path(str(path).replace(str(old_dir), str(new_dir), 1))
        result[key] = read_json(after_path)
    return result


def normalize(value, home: Path):
    if isinstance(value, str):
        return value.replace(str(home), "<home>")
    if isinstance(value, list):
        return [normalize(item, home) for item in value]
    if isinstance(value, dict):
        return {key: normalize(item, home) for key, item in value.items()}
    return value


def diff(before, after, prefix: str = "") -> list[dict]:
    differences: list[dict] = []
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(set(before) | set(after)):
            child = f"{prefix}.{key}" if prefix else key
            if key not in before:
                differences.append({"path": child, "python": "<missing>", "go": after[key]})
            elif key not in after:
                differences.append({"path": child, "python": before[key], "go": "<missing>"})
            else:
                differences.extend(diff(before[key], after[key], child))
        return differences
    if before != after:
        differences.append({"path": prefix, "python": before, "go": after})
    return differences


def apply_expected(before: dict[str, dict], old_dir: str, new_dir: str) -> dict[str, dict]:
    expected = copy.deepcopy(before)
    expected["metadata"]["name"] = NEW
    expected["metadata"]["colony_id"] = NEW
    expected["session"]["agent_path"] = new_dir
    expected["worker_meta"]["colony_id"] = NEW
    expected["worker_state"]["colony_id"] = NEW
    expected["run"]["colony_id"] = NEW
    expected["source"]["agent_path"] = new_dir
    expected["source"]["spawned_colony_id"] = NEW
    return expected


async def run_python_probe() -> dict:
    home = Path(tempfile.mkdtemp(prefix="colony-rename-py-probe."))
    old_dir, new_dir, paths = build_fixture(home)
    before = snapshot(paths, moved=False, old_dir=old_dir, new_dir=new_dir, home=home)

    routes_colonies.COLONIES_DIR = home / "colonies"
    colony_metadata.COLONIES_DIR = home / "colonies"
    framework_config.COLONIES_DIR = home / "colonies"
    app = web.Application()
    routes_colonies.register_routes(app)
    async with TestClient(TestServer(app)) as client:
        response = await client.post(f"/api/colonies/{OLD}/rename", json={"new_name": NEW})
        status = response.status
        body = await response.json()

    after = snapshot(paths, moved=True, old_dir=old_dir, new_dir=new_dir, home=home)
    observable = SessionManager.list_colony_sessions(NEW)
    return {
        "side": "python",
        "status": status,
        "body": body,
        "before": normalize(before, home),
        "after": normalize(after, home),
        "old_exists": old_dir.exists(),
        "new_exists": new_dir.exists(),
        "after_api_list_colony_sessions": normalize(observable, home),
    }


def run_go_probe() -> dict:
    process = subprocess.run(
        [
            "go", "test", "./internal/server/routescolonies",
            "-run", "^TestRenamePersistsNewIdentityAndRepointsReferences$",
            "-count=1", "-v",
        ],
        cwd=str(REPO / "go_hive" / "go-hive"),
        capture_output=True,
        text=True,
        timeout=300,
    )
    output = process.stdout + process.stderr
    if process.returncode != 0:
        raise SystemExit(f"go probe failed (exit {process.returncode}):\n{output}")
    marker = "COLONY_RENAME_PROBE "
    line = next((item for item in output.splitlines() if marker in item), "")
    if not line:
        raise SystemExit(f"go probe did not emit {marker.strip()}:\n{output}")
    probe = json.loads(line.split(marker, 1)[1])
    old_path = probe["before"]["session"]["agent_path"]
    home = Path(old_path.rsplit(f"/colonies/{OLD}", 1)[0])
    return {
        "side": "go",
        "status": probe["status"],
        "body": probe["body"],
        "before": normalize(probe["before"], home),
        "after": normalize(probe["after"], home),
        "old_exists": probe["old_exists"],
        "new_exists": probe["new_exists"],
        "after_api_list_colony_sessions": None,
    }


def fail(message: str) -> None:
    print(f"FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> int:
    python = asyncio.run(run_python_probe())
    go = run_go_probe()

    if python["status"] != 200 or go["status"] != 200:
        fail(f"status mismatch: python={python['status']} go={go['status']}")
    if python["old_exists"] or go["old_exists"]:
        fail("old colony directory survived a rename")
    if not python["new_exists"] or not go["new_exists"]:
        fail("new colony directory missing after a rename")
    if python["before"] != go["before"]:
        fail("the two temp-home fixtures were not identical before rename")

    if python["after"] != python["before"]:
        fail("Python unexpectedly rewrote disk state; the probe's reference assumption is stale")

    differences = diff(python["after"], go["after"])
    expected = {
        "metadata.name": (OLD, NEW),
        "metadata.colony_id": (OLD, NEW),
        "session.agent_path": (f"<home>/colonies/{OLD}", f"<home>/colonies/{NEW}"),
        "worker_meta.colony_id": (OLD, NEW),
        "worker_state.colony_id": (OLD, NEW),
        "run.colony_id": (OLD, NEW),
        "source.agent_path": (f"<home>/colonies/{OLD}", f"<home>/colonies/{NEW}"),
        "source.spawned_colony_id": (OLD, NEW),
    }
    actual = {item["path"]: (item["python"], item["go"]) for item in differences}
    if actual != expected:
        fail(f"unexpected difference surface:\nactual={json.dumps(actual, indent=2, sort_keys=True)}\nexpected={json.dumps(expected, indent=2, sort_keys=True)}")

    go_expected = apply_expected(python["before"], f"<home>/colonies/{OLD}", f"<home>/colonies/{NEW}")
    if go["after"] != go_expected:
        fail("Go rewrite is not the exact expected lossless repoint")

    observable_paths = [entry.get("agent_path") for entry in python["after_api_list_colony_sessions"]]
    if observable_paths != [f"<home>/colonies/{OLD}"]:
        fail(f"Python history view did not expose the stale old agent_path: {observable_paths}")

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": "current-version POST /api/colonies/{colony_id}/rename disk state",
        "fixture": f"disposable HOME; {OLD} -> {NEW}; metadata + queen session + worker meta/state + run + source session",
        "decision": {
            "id": "A43",
            "status": "accepted difference (Go-only consistency repair)",
            "statement": "Python leaves metadata/session/worker/run/source self-references at the old id; Go rewrites them to the new id. Go is kept because its cold-resume/discovery readers consume agent_path and worker colony_id; Python's old values are an incidental directory-identity artifact with no reader or test contract.",
        },
        "python": python,
        "go": go,
        "comparison": {
            "before_equal": True,
            "python_after_equals_before": True,
            "difference_count": len(differences),
            "differences": differences,
            "go_after_matches_lossless_expected": True,
            "python_after_history_view_agent_path": observable_paths[0],
        },
        "source_anchors": [
            "core/framework/server/routes_colonies.py::handle_rename_colony (1300-1404)",
            "core/framework/host/colony_metadata.py::list_colony_ids (85-95)",
            "core/framework/agents/discovery.py (218-239)",
            "core/framework/server/session_manager.py::_summarize_session_dir (2081-2173)",
            "go_hive/go-hive/internal/server/routescolonies/colony_lifecycle.go (70-151)",
            "go_hive/go-hive/internal/server/routescolonies/colony_rename_repoint.go (246-298)",
            "go_hive/go-hive/internal/colony/resume_workers.go (100)",
            "go_hive/go-hive/internal/session/cold.go (85)",
            "go_hive/go-hive/internal/server/routescolonies/colony_rename_identity_contract_test.go::TestRenamePersistsNewIdentityAndRepointsReferences",
        ],
        "verification": {
            "python_probe": "uv run --offline python go_hive/docs/e2e-assets/colony-rename-parity-20261203/probe_colony_rename.py",
            "go_test": "cd go_hive/go-hive && go test ./internal/server/routescolonies -run '^TestRenamePersistsNewIdentityAndRepointsReferences$' -count=1 -v",
        },
    }
    (EVIDENCE_DIR / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "verdict": "PASS",
        "difference_count": len(differences),
        "differences": differences,
        "python_history_agent_path": observable_paths[0],
        "summary": str(EVIDENCE_DIR / "summary.json"),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
