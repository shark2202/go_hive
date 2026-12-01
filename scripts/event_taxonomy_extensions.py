#!/usr/bin/env python3
"""Machine-checked registry of Go chat-lifecycle event-taxonomy extensions.

The Python reference and the Go port share the event *types*, but not every
producer cadence.  Python's queen keeps one permanent ``AgentLoop`` for the
whole session; the Go port runs one bounded ``AgentLoop`` per chat turn.  The
per-turn envelope that follows (``execution_started`` / ``execution_completed``
/ ``node_loop_started`` / ``node_loop_completed``) is therefore a legitimate Go
extension, not a missing or misnamed Python event.

This module is the single source of truth for that decision:

* ``go_hive/contracts/event-taxonomy/extensions.json`` records one entry per
  extension with its classification, the Python behaviour it extends, the Go
  emitters that produce it and the consumers that depend on it.
* ``api_parity.py`` calls :func:`load_registry` and then
  :meth:`ExtensionRegistry.classify_sse` / :meth:`ExtensionRegistry.strip_stats_extensions`.
  An extra SSE or ``events_by_type`` event passes only when its name is in the
  registry; an unregistered extra is a real gap and fails the run.
* ``check_compat_contracts.py`` C14 runs ``--check`` offline, so the registry
  cannot rot silently: every event must still be a real Go *and* Python event
  type, and every ``path:symbol`` evidence anchor must still resolve in the
  checked-out tree.

Run the offline validator directly:

    python3 go_hive/scripts/event_taxonomy_extensions.py --check
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

SCHEMA = "hive-event-taxonomy-extensions/1"
CLASSIFICATIONS = frozenset({"required-go-extension", "misnamed-equivalent", "unnecessary"})
PARITY_SURFACES = frozenset({"sse", "stats.events_by_type"})
EVENT_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
EVIDENCE_RE = re.compile(r"^(?P<path>[^:]+):(?P<symbol>.+)$")
GO_EVENT_DECL_RE = re.compile(
    r"^\s*\w+\s+EventType\s*=\s*\"(?P<name>[a-z][a-z0-9_]*)\"", re.MULTILINE
)
PY_EVENT_DECL_RE = re.compile(
    r"^\s+[A-Z][A-Z0-9_]*\s*=\s*\"(?P<name>[a-z][a-z0-9_]*)\"", re.MULTILINE
)


class RegistryError(ValueError):
    """Raised when the extension registry is malformed or its evidence is stale."""


@dataclass(frozen=True)
class EventExtension:
    event: str
    classification: str
    expected_in_chat_flow: bool
    python_equivalence: str
    reason: str
    go_emitters: tuple[str, ...]
    go_consumers: tuple[str, ...]
    parity_surfaces: tuple[str, ...]

    def applies_to(self, surface: str) -> bool:
        return surface in self.parity_surfaces


class ExtensionRegistry:
    """Validated view over the JSON registry."""

    def __init__(self, path: Path, extensions: list[EventExtension]) -> None:
        self.path = path
        self.extensions = extensions
        self._by_name = {extension.event: extension for extension in extensions}

    @property
    def names(self) -> frozenset[str]:
        return frozenset(self._by_name)

    @property
    def expected_chat_events(self) -> frozenset[str]:
        return frozenset(
            extension.event
            for extension in self.extensions
            if extension.expected_in_chat_flow and extension.applies_to("sse")
        )

    @property
    def sse_extension_names(self) -> frozenset[str]:
        return frozenset(
            extension.event for extension in self.extensions if extension.applies_to("sse")
        )

    @property
    def stats_extension_names(self) -> frozenset[str]:
        return frozenset(
            extension.event
            for extension in self.extensions
            if extension.applies_to("stats.events_by_type")
        )

    def get(self, event: str) -> EventExtension | None:
        return self._by_name.get(event)

    def classify_sse(self, python_types: Iterable[str], go_types: Iterable[str]) -> dict[str, list[str]]:
        """Split the Python/Go SSE type diff into registered and real gaps.

        ``missing_in_go``       — Python emits it, Go does not: always a gap.
        ``registered_extras``  — Go-only and registered: intentional.
        ``unregistered_extras``— Go-only but not registered: always a gap.
        ``expected_not_observed`` — registered as part of every chat turn but
                                    absent from this Go window: the registry is
                                    stale or the emitter regressed.
        """
        python_set = {str(value) for value in python_types}
        go_set = {str(value) for value in go_types}
        extras = go_set - python_set
        return {
            "missing_in_go": sorted(python_set - go_set),
            "registered_extras": sorted(extras & self.names),
            "unregistered_extras": sorted(extras - self.names),
            "expected_not_observed": sorted(self.expected_chat_events - go_set),
        }

    def strip_stats_extensions(
        self,
        python_payload: Any,
        go_payload: Any,
    ) -> tuple[Any, list[str], list[str]]:
        """Drop registered Go-only ``event_bus.events_by_type`` keys for shape compare.

        Values are never compared, but the key set is.  A Go-only lifecycle
        event that Python's chat bus does not publish adds a key and would
        otherwise fail the stats shape check.  Only keys that are absent from
        Python *and* registered here are removed; unregistered extras are
        returned separately so the caller can fail on them explicitly.

        Returns ``(filtered_go_payload, stripped_keys, unregistered_extras)``.
        The input payloads are never mutated.
        """
        python_counts = _events_by_type(python_payload)
        go_counts = _events_by_type(go_payload)
        if python_counts is None or go_counts is None:
            return go_payload, [], []

        extras = set(go_counts) - set(python_counts)
        stripped = sorted(extras & self.stats_extension_names)
        unregistered = sorted(extras - self.stats_extension_names)
        if not stripped:
            return go_payload, [], unregistered

        filtered = copy.deepcopy(go_payload)
        filtered_counts = _events_by_type(filtered)
        assert filtered_counts is not None  # deepcopy preserved the shape we just read
        for key in stripped:
            del filtered_counts[key]
        return filtered, stripped, unregistered


def _events_by_type(payload: Any) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        return None
    event_bus = payload.get("event_bus")
    if not isinstance(event_bus, dict):
        return None
    counts = event_bus.get("events_by_type")
    return counts if isinstance(counts, dict) else None


def _python_event_values(text: str) -> set[str]:
    """Extract the string values of ``class EventType(StrEnum)``."""
    start = text.find("class EventType(StrEnum):")
    if start < 0:
        return set()
    tail = text[start:]
    end = tail.find("\n@dataclass")
    if end < 0:
        end = len(tail)
    return {match.group("name") for match in PY_EVENT_DECL_RE.finditer(tail[:end])}


def _go_event_values(text: str) -> set[str]:
    return {match.group("name") for match in GO_EVENT_DECL_RE.finditer(text)}


def _frontend_event_values(text: str) -> set[str]:
    """Extract the string members of ``export type EventTypeName``."""
    start = text.find("export type EventTypeName =")
    if start < 0:
        return set()
    tail = text[start:]
    end = tail.find(";")
    if end >= 0:
        tail = tail[:end]
    return set(re.findall(r"\"([a-z][a-z0-9_]*)\"", tail))


def _validate_anchor(root: Path, anchor: str, label: str, problems: list[str]) -> None:
    match = EVIDENCE_RE.match(anchor)
    if match is None:
        problems.append(f"{label}: evidence must be 'relative/path:symbol', got {anchor!r}")
        return
    raw_path = match.group("path")
    symbol = match.group("symbol")
    if not symbol.strip():
        problems.append(f"{label}: evidence symbol is empty in {anchor!r}")
        return
    relative = Path(raw_path)
    if relative.is_absolute():
        problems.append(f"{label}: evidence path must be repo-relative, got {raw_path!r}")
        return
    try:
        target = (root / relative).resolve()
        target.relative_to(root.resolve())
    except (OSError, ValueError):
        problems.append(f"{label}: evidence path escapes the repository: {raw_path!r}")
        return
    if not target.is_file():
        problems.append(f"{label}: evidence file does not exist: {raw_path!r}")
        return
    if symbol not in target.read_text(encoding="utf-8", errors="replace"):
        problems.append(f"{label}: symbol {symbol!r} not found in {raw_path!r}")


def _require_string(entry: dict[str, Any], key: str, index: int, problems: list[str]) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        problems.append(f"extension[{index}].{key}: must be a non-empty string")
        return ""
    return value


def _require_string_list(entry: dict[str, Any], key: str, index: int, problems: list[str]) -> tuple[str, ...]:
    value = entry.get(key)
    if not isinstance(value, list) or not value:
        problems.append(f"extension[{index}].{key}: must be a non-empty list")
        return ()
    out: list[str] = []
    for position, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            problems.append(f"extension[{index}].{key}[{position}]: must be a non-empty string")
            continue
        out.append(item)
    return tuple(out)


def load_registry(
    path: Path | str,
    repo_root: Path | str | None = None,
) -> ExtensionRegistry:
    """Load and validate the extension registry.

    ``repo_root`` turns on the tree checks: every registered event must exist
    in both the Go and Python event tables, and every ``path:symbol`` evidence
    anchor in ``go_emitters`` / ``go_consumers`` must resolve.  Passing ``None``
    is for schema-only unit tests.
    """
    registry_path = Path(path)
    try:
        document = json.loads(registry_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RegistryError(f"extension registry not found: {registry_path}") from exc
    except json.JSONDecodeError as exc:
        raise RegistryError(f"{registry_path}: invalid JSON: {exc}") from exc
    if not isinstance(document, dict):
        raise RegistryError(f"{registry_path}: top level must be a JSON object")
    if document.get("schema") != SCHEMA:
        raise RegistryError(f"{registry_path}: schema must be {SCHEMA!r}")

    raw_extensions = document.get("extensions")
    if not isinstance(raw_extensions, list) or not raw_extensions:
        raise RegistryError(f"{registry_path}: extensions must be a non-empty list")

    problems: list[str] = []
    extensions: list[EventExtension] = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_extensions):
        if not isinstance(raw, dict):
            problems.append(f"extension[{index}]: must be an object")
            continue
        event = _require_string(raw, "event", index, problems)
        if event and not EVENT_NAME_RE.match(event):
            problems.append(f"extension[{index}].event: invalid event name {event!r}")
        if event in seen:
            problems.append(f"extension[{index}].event: duplicate event {event!r}")
        seen.add(event)

        classification = _require_string(raw, "classification", index, problems)
        if classification and classification not in CLASSIFICATIONS:
            problems.append(
                f"extension[{index}].classification: {classification!r} not in {sorted(CLASSIFICATIONS)}"
            )

        expected = raw.get("expected_in_chat_flow")
        if not isinstance(expected, bool):
            problems.append(f"extension[{index}].expected_in_chat_flow: must be a boolean")

        surfaces = _require_string_list(raw, "parity_surfaces", index, problems)
        unknown_surfaces = sorted(set(surfaces) - PARITY_SURFACES)
        if unknown_surfaces:
            problems.append(
                f"extension[{index}].parity_surfaces: unknown {unknown_surfaces}; "
                f"allowed {sorted(PARITY_SURFACES)}"
            )

        extensions.append(
            EventExtension(
                event=event,
                classification=classification,
                expected_in_chat_flow=bool(expected),
                python_equivalence=_require_string(raw, "python_equivalence", index, problems),
                reason=_require_string(raw, "reason", index, problems),
                go_emitters=_require_string_list(raw, "go_emitters", index, problems),
                go_consumers=_require_string_list(raw, "go_consumers", index, problems),
                parity_surfaces=surfaces,
            )
        )

    if repo_root is not None:
        root = Path(repo_root)
        go_type_path = root / "go_hive/go-hive/internal/eventbus/event_type.go"
        py_type_path = root / "core/framework/host/event_bus.py"
        try:
            go_events = _go_event_values(go_type_path.read_text(encoding="utf-8"))
        except OSError:
            problems.append(f"cannot read Go event table: {go_type_path}")
            go_events = set()
        try:
            py_events = _python_event_values(py_type_path.read_text(encoding="utf-8"))
        except OSError:
            problems.append(f"cannot read Python event table: {py_type_path}")
            py_events = set()
        frontend_tables: dict[str, set[str]] = {}
        for label, relative in (
            ("Go frontend", "go_hive/go-hive/frontend/src/api/types.ts"),
            ("Python frontend", "core/frontend/src/api/types.ts"),
        ):
            frontend_path = root / relative
            try:
                frontend_tables[label] = _frontend_event_values(
                    frontend_path.read_text(encoding="utf-8")
                )
            except OSError:
                problems.append(f"cannot read {label} event union: {frontend_path}")
                frontend_tables[label] = set()
        for extension in extensions:
            if extension.event not in go_events:
                problems.append(
                    f"extension {extension.event!r} is not a declared Go EventType in {go_type_path}"
                )
            if extension.event not in py_events:
                problems.append(
                    f"extension {extension.event!r} is not a declared Python EventType in {py_type_path}; "
                    "a genuinely new Go-only event needs a taxonomy review, not this registry"
                )
            for label, values in frontend_tables.items():
                if extension.event not in values:
                    problems.append(
                        f"extension {extension.event!r} is missing from the {label} EventTypeName union"
                    )
            for label, anchors in (
                ("go_emitters", extension.go_emitters),
                ("go_consumers", extension.go_consumers),
            ):
                for anchor in anchors:
                    _validate_anchor(root, anchor, f"{extension.event}.{label}", problems)

    if problems:
        header = f"{registry_path}: {len(problems)} problem(s)"
        raise RegistryError(header + "\n  - " + "\n  - ".join(problems))
    return ExtensionRegistry(registry_path, extensions)


DEFAULT_REGISTRY = Path(__file__).resolve().parents[1] / "contracts" / "event-taxonomy" / "extensions.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--registry", default=str(DEFAULT_REGISTRY), help="registry JSON path")
    parser.add_argument(
        "--root",
        default=str(Path(__file__).resolve().parents[2]),
        help="repository root used to resolve evidence anchors",
    )
    parser.add_argument("--check", action="store_true", help="validate and exit non-zero on drift")
    args = parser.parse_args(argv)
    try:
        registry = load_registry(args.registry, repo_root=args.root)
    except RegistryError as exc:
        print(f"[event-taxonomy] FAIL: {exc}", file=sys.stderr)
        return 1
    expected = sorted(registry.expected_chat_events)
    print(
        f"[event-taxonomy] PASS: {len(registry.extensions)} registered extensions "
        f"({len(expected)} expected in every chat turn: {', '.join(expected)})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
