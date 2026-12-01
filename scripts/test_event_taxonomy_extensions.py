"""Unit tests for the machine-checked event-taxonomy extension registry.

Run:
    cd go_hive && uv run python -m pytest scripts/test_event_taxonomy_extensions.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from event_taxonomy_extensions import (  # noqa: E402 - script dir import
    DEFAULT_REGISTRY,
    RegistryError,
    load_registry,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _entry(event: str = "execution_started", **overrides: object) -> dict:
    entry = {
        "event": event,
        "classification": "required-go-extension",
        "expected_in_chat_flow": True,
        "python_equivalence": "Python marks the same boundary with loop_state_changed.",
        "reason": "The Go bounded turn emits a per-turn envelope.",
        "go_emitters": ["go_hive/go-hive/internal/server/chat_turn_emitter.go:EmitExecutionStarted"],
        "go_consumers": ["go_hive/go-hive/frontend/src/pages/queen-dm.tsx:case \"execution_started\""],
        "parity_surfaces": ["sse", "stats.events_by_type"],
    }
    entry.update(overrides)
    return entry


def _write_registry(tmp_path: Path, extensions: list[dict]) -> Path:
    path = tmp_path / "extensions.json"
    path.write_text(
        json.dumps(
            {
                "schema": "hive-event-taxonomy-extensions/1",
                "extensions": extensions,
            }
        ),
        encoding="utf-8",
    )
    return path


def _make_repo(
    tmp_path: Path,
    *,
    go_events=("execution_started",),
    py_events=("execution_started",),
    frontend_events: tuple[str, ...] | None = None,
    symbol="EmitExecutionStarted",
) -> Path:
    (tmp_path / "go_hive/go-hive/internal/eventbus").mkdir(parents=True)
    (tmp_path / "core/framework/host").mkdir(parents=True)
    (tmp_path / "core/frontend/src/api").mkdir(parents=True)
    (tmp_path / "go_hive/go-hive/internal/server").mkdir(parents=True)
    (tmp_path / "go_hive/go-hive/frontend/src/api").mkdir(parents=True)
    (tmp_path / "go_hive/go-hive/frontend/src/pages").mkdir(parents=True)

    go_decls = "\n".join(f'\tEventX EventType = "{name}"' for name in go_events)
    (tmp_path / "go_hive/go-hive/internal/eventbus/event_type.go").write_text(
        f"package eventbus\n\nconst (\n{go_decls}\n)\n", encoding="utf-8"
    )
    py_decls = "\n".join(f'    {name.upper()} = "{name}"' for name in py_events)
    (tmp_path / "core/framework/host/event_bus.py").write_text(
        f"class EventType(StrEnum):\n{py_decls}\n\n@dataclass\nclass AgentEvent:\n    pass\n",
        encoding="utf-8",
    )
    resolved_frontend_events = go_events if frontend_events is None else frontend_events
    union = "\n".join(f'  | "{name}"' for name in resolved_frontend_events)
    for relative in ("core/frontend/src/api/types.ts", "go_hive/go-hive/frontend/src/api/types.ts"):
        (tmp_path / relative).write_text(
            f"export type EventTypeName =\n{union};\n", encoding="utf-8"
        )
    (tmp_path / "go_hive/go-hive/internal/server/chat_turn_emitter.go").write_text(
        f"func emit() {{ bus.{symbol}(...) }}\n", encoding="utf-8"
    )
    (tmp_path / "go_hive/go-hive/frontend/src/pages/queen-dm.tsx").write_text(
        'switch (event.type) {\n  case "execution_started":\n    break;\n}\n', encoding="utf-8"
    )
    return tmp_path


def test_committed_registry_is_valid_and_covers_the_lifecycle_envelope() -> None:
    registry = load_registry(DEFAULT_REGISTRY, repo_root=REPO_ROOT)
    assert registry.names == {
        "execution_started",
        "execution_completed",
        "node_loop_started",
        "node_loop_completed",
        "execution_failed",
    }
    assert registry.expected_chat_events == {
        "execution_started",
        "execution_completed",
        "node_loop_started",
        "node_loop_completed",
    }
    for name in registry.names:
        extension = registry.get(name)
        assert extension is not None
        assert extension.classification == "required-go-extension"
        assert extension.go_emitters
        assert extension.go_consumers


def test_duplicate_event_is_rejected(tmp_path: Path) -> None:
    path = _write_registry(
        tmp_path,
        [_entry(), _entry(expected_in_chat_flow=False)],
    )
    with pytest.raises(RegistryError, match="duplicate event"):
        load_registry(path)


def test_unknown_classification_is_rejected(tmp_path: Path) -> None:
    path = _write_registry(tmp_path, [_entry(classification="looks-fine-to-me")])
    with pytest.raises(RegistryError, match="classification"):
        load_registry(path)


def test_missing_evidence_symbol_is_rejected(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path, symbol="EmitExecutionStarted")
    path = _write_registry(
        repo,
        [_entry(go_emitters=["go_hive/go-hive/internal/server/chat_turn_emitter.go:NeverDeclared"])],
    )
    with pytest.raises(RegistryError, match="symbol 'NeverDeclared' not found"):
        load_registry(path, repo_root=repo)


def test_missing_python_event_type_is_rejected(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path, go_events=("execution_started",), py_events=())
    path = _write_registry(repo, [_entry()])
    with pytest.raises(RegistryError, match="not a declared Python EventType"):
        load_registry(path, repo_root=repo)


def test_missing_frontend_union_member_is_rejected(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path, frontend_events=())
    path = _write_registry(repo, [_entry()])
    with pytest.raises(RegistryError, match="missing from the Go frontend EventTypeName union"):
        load_registry(path, repo_root=repo)


def test_classify_sse_separates_registered_extras_from_real_gaps() -> None:
    registry = load_registry(DEFAULT_REGISTRY, repo_root=REPO_ROOT)
    diff = registry.classify_sse(
        ["client_output_delta", "node_loop_iteration"],
        [
            "client_output_delta",
            "node_loop_iteration",
            "execution_started",
            "execution_completed",
            "node_loop_started",
            "node_loop_completed",
            "surprise_lifecycle_event",
        ],
    )
    assert diff["missing_in_go"] == []
    assert diff["registered_extras"] == [
        "execution_completed",
        "execution_started",
        "node_loop_completed",
        "node_loop_started",
    ]
    assert diff["unregistered_extras"] == ["surprise_lifecycle_event"]
    assert diff["expected_not_observed"] == []


def test_classify_sse_reports_missing_python_event_and_stale_registry() -> None:
    registry = load_registry(DEFAULT_REGISTRY, repo_root=REPO_ROOT)
    diff = registry.classify_sse(
        ["client_output_delta", "client_reasoning"],
        ["client_output_delta"],
    )
    assert diff["missing_in_go"] == ["client_reasoning"]
    assert diff["registered_extras"] == []
    assert diff["unregistered_extras"] == []
    assert diff["expected_not_observed"] == [
        "execution_completed",
        "execution_started",
        "node_loop_completed",
        "node_loop_started",
    ]


def test_stats_strip_removes_only_registered_go_only_count_keys() -> None:
    registry = load_registry(DEFAULT_REGISTRY, repo_root=REPO_ROOT)
    python_payload = {
        "event_bus": {
            "total_events": 3,
            "events_by_type": {
                "client_output_delta": 2,
                "node_loop_started": 1,
            },
        }
    }
    go_payload = {
        "event_bus": {
            "total_events": 7,
            "events_by_type": {
                "client_output_delta": 2,
                "node_loop_started": 1,
                "execution_started": 1,
                "execution_completed": 1,
                "node_loop_completed": 1,
                "surprise_lifecycle_event": 1,
            },
        }
    }
    filtered, stripped, unregistered = registry.strip_stats_extensions(python_payload, go_payload)
    assert stripped == ["execution_completed", "execution_started", "node_loop_completed"]
    assert unregistered == ["surprise_lifecycle_event"]
    assert filtered["event_bus"]["events_by_type"] == {
        "client_output_delta": 2,
        "node_loop_started": 1,
        "surprise_lifecycle_event": 1,
    }
    # The caller's payload must not be mutated: it still backs the report preview.
    assert "execution_started" in go_payload["event_bus"]["events_by_type"]


def test_stats_strip_is_noop_without_event_bus_counts() -> None:
    registry = load_registry(DEFAULT_REGISTRY, repo_root=REPO_ROOT)
    assert registry.strip_stats_extensions({}, {}) == ({}, [], [])
