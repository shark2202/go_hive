"""Tests for the P0 differential-case execution evidence.

The catalogue's prose classifications must stay tied to the current tree. These
tests re-derive the static half of every disposition: which event constants have
a Go emitter, which Python branches are reachable, and which frontend handlers
exist. They also pin the runner's coverage of all 34 catalogue cases.

Parity-exempt: the Python reference has no equivalent matrix runner; this is
Go-side governance evidence over the ported event surface.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_p0_cases as runner  # noqa: E402

DEAD_EVENTS = {
    "EVT-016": ("EventGoalAchieved", "GOAL_ACHIEVED", "goal_achieved"),
    "EVT-017": ("EventStateConflict", "STATE_CONFLICT", "state_conflict"),
    "EVT-018": (
        "EventTaskListReattachMismatch",
        "TASK_LIST_REATTACH_MISMATCH",
        "task_list_reattach_mismatch",
    ),
    "EVT-019": ("EventTaskListReset", "TASK_LIST_RESET", "task_list_reset"),
    "EVT-020": ("EventMissedTriggers", "MISSED_TRIGGERS", "missed_triggers"),
}

GRAPH_ERA_EVENTS = {
    "EVT-013": ("EventExecutionResurrected", "EXECUTION_RESURRECTED", "execution_resurrected"),
    "EVT-014": ("EventStreamStarted", "STREAM_STARTED", "stream_started"),
    "EVT-015": ("EventStreamStopped", "STREAM_STOPPED", "stream_stopped"),
}

EMITTED_EVENTS = {
    "EVT-001": "EventContextCompactionStarted",
    "EVT-002": "EventCredentialProviderConnected",
    "EVT-003": "EventCredentialProviderDisconnected",
    "EVT-005": "EventCRMChanged",
    "EVT-006": "EventSessionSnapshot",
    "EVT-007": "EventSkillInstallRequested",
    "EVT-008": "EventToolCatalogRefreshed",
    "EVT-009": "EventToolsConfigChanged",
    "EVT-010": "EventTriggerAvailable",
    "EVT-011": "EventTriggerRemoved",
    "EVT-012": "EventWorkerColonyLoaded",
    "EVT-021": "EventPaymentRequired",
    "EVT-022": "EventToolCallReplayDetected",
}


class P0CaseEvidenceTest(unittest.TestCase):
    def test_catalog_has_34_cases_and_plan_covers_all(self) -> None:
        catalog = runner.load_catalog()
        cases = catalog["cases"]
        self.assertEqual(len(cases), 34)
        groups = {group: sum(1 for case in cases if case["group"] == group) for group in ("events", "env", "config")}
        self.assertEqual(groups, {"events": 22, "env": 6, "config": 6})
        self.assertEqual({case["id"] for case in cases}, set(runner.PLAN))
        self.assertEqual(len({case["id"] for case in cases}), 34)

    def test_already_emitted_events_have_go_emitters(self) -> None:
        for case_id, const in EMITTED_EVENTS.items():
            with self.subTest(case_id=case_id):
                self.assertTrue(runner.go_emitter_hits(const), f"{case_id}: no Go emitter for {const}")

    def test_dead_events_have_no_producer_on_either_side(self) -> None:
        go = runner.go_constants()
        py = runner.python_constants()
        for case_id, (go_const, py_const, event_name) in DEAD_EVENTS.items():
            with self.subTest(case_id=case_id):
                self.assertEqual(go.get(go_const), event_name)
                self.assertEqual(py.get(py_const), event_name)
                self.assertEqual(runner.go_emitter_hits(go_const), [], f"{case_id}: Go emitter appeared")
                self.assertEqual(
                    runner.python_producer_hits(py_const),
                    [],
                    f"{case_id}: Python producer appeared",
                )

    def test_graph_era_events_are_python_only(self) -> None:
        for case_id, (go_const, py_const, event_name) in GRAPH_ERA_EVENTS.items():
            with self.subTest(case_id=case_id):
                self.assertEqual(runner.go_constants().get(go_const), event_name)
                self.assertEqual(runner.python_constants().get(py_const), event_name)
                self.assertEqual(runner.go_emitter_hits(go_const), [], f"{case_id}: Go ported a graph-era emitter")
                self.assertTrue(
                    runner.python_producer_hits(py_const),
                    f"{case_id}: the Python graph-era producer disappeared; revisit the out_of_scope decision",
                )

    def test_credentials_required_reference_unreachable(self) -> None:
        ok, detail = runner.static_credentials_unreachable("EventCredentialsRequired")
        self.assertTrue(ok, detail)
        self.assertIn("unreachable", detail)
        self.assertEqual(runner.go_emitter_hits("EventCredentialsRequired"), [])

    def test_missed_triggers_doc_drift_still_registered(self) -> None:
        ok, detail = runner.static_missed_triggers()
        self.assertTrue(ok, detail)

    def test_frontend_dispositions(self) -> None:
        self.assertTrue(runner.frontend_hits("payment_required"), "payment_required lost its frontend handler")
        self.assertEqual(
            runner.frontend_hits("tool_call_replay_detected"),
            [],
            "tool_call_replay_detected gained a frontend handler; reclassify EVT-022",
        )

    def test_plan_commands_are_executable_go_tests(self) -> None:
        for case_id, plan in runner.PLAN.items():
            for command in plan.get("commands", []):
                with self.subTest(case_id=case_id, command=" ".join(command)):
                    self.assertEqual(command[0], "go")
                    self.assertEqual(command[1], "test")
                    self.assertIn("-run", command)
                    self.assertIn("-count=1", command)


if __name__ == "__main__":
    unittest.main()
