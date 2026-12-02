#!/usr/bin/env python3
"""Small guard tests for the coverage registry generator."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "gen_coverage_registry.py"
ROOT = SCRIPT.parents[2]


def load_generator():
    spec = importlib.util.spec_from_file_location("gen_coverage_registry", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


REGISTRY = load_generator()


class CoverageRegistryTests(unittest.TestCase):
    EMITTER_GAP_EVENTS = {
        "credentials_required",
        "execution_resurrected",
        "goal_achieved",
        "missed_triggers",
        "session_snapshot",
        "state_conflict",
        "stream_started",
        "stream_stopped",
        "task_list_reattach_mismatch",
        "task_list_reset",
        "trigger_available",
    }
    EMITTER_GAP_CATEGORY_COUNTS = {
        "synthetic_sse": 2,
        "graph_era": 3,
        "no_producer": 5,
        "reference_unreachable": 1,
        "true_gap": 0,
    }

    def test_generate_is_deterministic(self):
        first = REGISTRY.generate()
        second = REGISTRY.generate()
        self.assertEqual(REGISTRY.render_json(first), REGISTRY.render_json(second))
        self.assertEqual(REGISTRY.render_markdown(first), REGISTRY.render_markdown(second))

    def test_every_row_has_required_fields(self):
        data = REGISTRY.generate()
        for section in (
            "synthetic_dispatch",
            "events",
            "phase_gates",
            "test_mapping",
            "known_gaps",
        ):
            self.assertTrue(data[section], f"{section} must not be empty")
            for row in data[section]:
                for field in ("id", "upstream_anchor", "go_anchor", "status", "owner"):
                    self.assertIn(field, row, f"{section} row missing {field}: {row}")

    def test_summary_matches_rows(self):
        data = REGISTRY.generate()
        synthetic = data["synthetic_dispatch"]
        self.assertEqual(data["summary"]["synthetic_dispatch"]["total"], len(synthetic))
        self.assertEqual(data["summary"]["known_gaps"]["total"], len(data["known_gaps"]))
        self.assertEqual(
            sum(
                data["summary"]["synthetic_dispatch"][status] for status in ("dispatch_port", "builder_only", "missing")
            ),
            len(synthetic),
        )

    def test_every_emitter_missing_event_has_one_category_and_evidence(self):
        data = REGISTRY.generate()
        missing = [row for row in data["events"] if row["go_const"] and not row["go_emitter"]]
        self.assertEqual({row["name"] for row in missing}, self.EMITTER_GAP_EVENTS)
        self.assertEqual(len(missing), 11)

        classified_events = [entry["event"] for entry in REGISTRY.EVENT_EMITTER_GAP_CLASSIFICATIONS]
        self.assertEqual(
            len(classified_events),
            len(set(classified_events)),
            "classification table must not list an event twice",
        )
        self.assertEqual(set(classified_events), self.EMITTER_GAP_EVENTS)

        for row in missing:
            self.assertIn(row["emitter_gap_category"], REGISTRY.EVENT_GAP_CATEGORIES)
            self.assertTrue(row["emitter_gap_evidence"].strip(), row["name"])
            self.assertTrue(row["emitter_gap_rationale"].strip(), row["name"])
            self.assertEqual(
                row["emitter_gap_product"],
                row["emitter_gap_category"] == "true_gap",
                row["name"],
            )

        summary = data["summary"]["events"]
        self.assertEqual(summary["emitter_gap_categories"], self.EMITTER_GAP_CATEGORY_COUNTS)
        self.assertEqual(sum(summary["emitter_gap_categories"].values()), summary["emitter_missing"])
        self.assertEqual(summary["emitter_missing"], 11)
        self.assertEqual(summary["emitter_missing_classified"], 11)
        self.assertEqual(summary["emitter_missing_product"], 0)
        self.assertEqual(summary["emitter_missing_product_events"], [])

    def test_true_gap_fails_and_classified_non_gap_is_not_a_product_gap(self):
        true_gap = {
            "name": "future_unclassified_event",
            "go_const": True,
            "go_emitter": False,
            "emitter_gap_category": "true_gap",
            "emitter_gap_evidence": "synthetic self-test",
        }
        self.assertEqual(len(REGISTRY.emitter_gap_gate([true_gap])), 1)
        self.assertEqual(REGISTRY.emitter_gap_summary([true_gap])["emitter_missing_product"], 1)

        classified = {
            **true_gap,
            "name": "session_snapshot",
            "emitter_gap_category": "synthetic_sse",
        }
        self.assertEqual(REGISTRY.emitter_gap_gate([classified]), [])
        summary = REGISTRY.emitter_gap_summary([classified])
        self.assertEqual(summary["emitter_missing"], 1)
        self.assertEqual(summary["emitter_missing_classified"], 1)
        self.assertEqual(summary["emitter_missing_product"], 0)
        self.assertEqual(summary["emitter_missing_product_events"], [])

        unclassified = {
            key: value
            for key, value in true_gap.items()
            if key != "emitter_gap_category"
        }
        self.assertEqual(len(REGISTRY.emitter_gap_gate([unclassified])), 1)
        self.assertEqual(REGISTRY.emitter_gap_summary([unclassified])["emitter_missing_product"], 1)

    def test_classification_rejects_duplicates_and_stale_entries(self):
        duplicate = list(REGISTRY.EVENT_EMITTER_GAP_CLASSIFICATIONS)
        duplicate.append(dict(REGISTRY.EVENT_EMITTER_GAP_CLASSIFICATIONS[0]))
        with self.assertRaises(SystemExit):
            REGISTRY.event_gap_classification_index(duplicate)

        index = {
            "session_snapshot": {
                "category": "synthetic_sse",
                "evidence": "test anchor",
                "rationale": "test rationale",
            }
        }
        stale_rows = [
            {"name": "session_snapshot", "go_const": True, "go_emitter": True}
        ]
        errors = REGISTRY.validate_event_gap_classifications(index, stale_rows)
        self.assertTrue(any("stale classification" in error for error in errors))

    def test_markdown_reports_classified_emitter_gaps(self):
        markdown = REGISTRY.render_markdown(REGISTRY.generate())
        self.assertIn("product emitter gap", markdown)
        for category in REGISTRY.EVENT_GAP_CATEGORIES:
            self.assertIn(category, markdown)

    def test_every_frontend_missing_event_has_one_category_and_evidence(self):
        data = REGISTRY.generate()
        missing = [row for row in data["events"] if row["go_const"] and not row["frontend_handler"]]
        expected = {"execution_resurrected", "tool_call_replay_detected"}
        self.assertEqual({row["name"] for row in missing}, expected)

        classified_events = [entry["event"] for entry in REGISTRY.EVENT_FRONTEND_GAP_CLASSIFICATIONS]
        self.assertEqual(
            len(classified_events),
            len(set(classified_events)),
            "frontend classification table must not list an event twice",
        )
        self.assertEqual(set(classified_events), expected)

        for row in missing:
            self.assertIn(row["frontend_gap_category"], REGISTRY.EVENT_FRONTEND_GAP_CATEGORIES)
            self.assertTrue(row["frontend_gap_evidence"].strip(), row["name"])
            self.assertTrue(row["frontend_gap_rationale"].strip(), row["name"])
            self.assertEqual(
                row["frontend_gap_product"],
                row["frontend_gap_category"] == "true_gap",
                row["name"],
            )
            self.assertFalse(row["sse_default_feed"], row["name"])

        summary = data["summary"]["events"]
        self.assertEqual(
            summary["frontend_gap_categories"],
            {"frontend_noop": 1, "out_of_scope": 1, "true_gap": 0},
        )
        self.assertEqual(sum(summary["frontend_gap_categories"].values()), summary["frontend_missing"])
        self.assertEqual(summary["frontend_missing"], 2)
        self.assertEqual(summary["frontend_missing_classified"], 2)
        self.assertEqual(summary["frontend_missing_product"], 0)
        self.assertEqual(summary["frontend_missing_product_events"], [])

    def test_default_sse_feed_excludes_frontend_noops(self):
        """A frontend no-op is only honest for an event the default feed drops."""
        python_text = (ROOT / "core/framework/server/routes_events.py").read_text(encoding="utf-8")
        block = re.search(r"DEFAULT_EVENT_TYPES = \[(.*?)\n\]", python_text, re.S)
        assert block is not None
        constants = re.findall(r"EventType\.([A-Z0-9_]+)", block.group(1))
        bus_text = (ROOT / "core/framework/host/event_bus.py").read_text(encoding="utf-8")
        enum_block = re.search(r"class EventType\(StrEnum\):(.*?)\n\nclass ", bus_text, re.S)
        assert enum_block is not None
        values = dict(re.findall(r'^    ([A-Z0-9_]+) = "([^"]+)"', enum_block.group(1), re.M))
        python_types = {values[name] for name in constants}

        go_types = REGISTRY.parse_go_default_sse_types()
        self.assertEqual(python_types, go_types, "Go default SSE feed drifted from routes_events.py")
        self.assertEqual(len(go_types), 49)
        self.assertNotIn("tool_call_replay_detected", go_types)
        self.assertNotIn("execution_resurrected", go_types)

    def test_frontend_noop_inside_default_feed_is_rejected(self):
        row = {
            "name": "session_snapshot",
            "go_const": True,
            "go_emitter": True,
            "frontend_handler": False,
        }
        index = {
            "session_snapshot": {
                "category": "frontend_noop",
                "evidence": "test anchor",
                "rationale": "test rationale",
            }
        }
        errors = REGISTRY.validate_frontend_gap_classifications(
            index, [row], {"session_snapshot"}
        )
        self.assertTrue(
            any("default session SSE feed" in error for error in errors), errors
        )

        with_emitter = {
            "name": "execution_resurrected",
            "go_const": True,
            "go_emitter": True,
            "frontend_handler": False,
        }
        out_of_scope_index = {
            "execution_resurrected": {
                "category": "out_of_scope",
                "evidence": "test anchor",
                "rationale": "test rationale",
            }
        }
        errors = REGISTRY.validate_frontend_gap_classifications(
            out_of_scope_index, [with_emitter], set()
        )
        self.assertTrue(any("out_of_scope" in error for error in errors), errors)

    def test_frontend_classification_rejects_duplicates_and_stale_entries(self):
        duplicate = list(REGISTRY.EVENT_FRONTEND_GAP_CLASSIFICATIONS)
        duplicate.append(dict(REGISTRY.EVENT_FRONTEND_GAP_CLASSIFICATIONS[0]))
        with self.assertRaises(SystemExit):
            REGISTRY.frontend_gap_classification_index(duplicate)

        index = {
            "tool_call_replay_detected": {
                "category": "frontend_noop",
                "evidence": "test anchor",
                "rationale": "test rationale",
            }
        }
        stale_rows = [
            {
                "name": "tool_call_replay_detected",
                "go_const": True,
                "go_emitter": True,
                "frontend_handler": True,
            }
        ]
        errors = REGISTRY.validate_frontend_gap_classifications(index, stale_rows, set())
        self.assertTrue(any("stale classification" in error for error in errors))

    def test_true_frontend_gap_fails_and_noop_is_not_a_product_gap(self):
        true_gap = {
            "name": "future_unclassified_event",
            "go_const": True,
            "frontend_handler": False,
            "frontend_gap_category": "true_gap",
            "frontend_gap_evidence": "synthetic self-test",
        }
        self.assertEqual(len(REGISTRY.frontend_gap_gate([true_gap])), 1)
        self.assertEqual(REGISTRY.frontend_gap_summary([true_gap])["frontend_missing_product"], 1)

        classified = {**true_gap, "frontend_gap_category": "frontend_noop"}
        self.assertEqual(REGISTRY.frontend_gap_gate([classified]), [])
        summary = REGISTRY.frontend_gap_summary([classified])
        self.assertEqual(summary["frontend_missing"], 1)
        self.assertEqual(summary["frontend_missing_classified"], 1)
        self.assertEqual(summary["frontend_missing_product"], 0)

    def test_markdown_reports_classified_frontend_gaps(self):
        markdown = REGISTRY.render_markdown(REGISTRY.generate())
        self.assertIn("product frontend gap", markdown)
        self.assertIn("Frontend gap classification", markdown)
        for category in REGISTRY.EVENT_FRONTEND_GAP_CATEGORIES:
            self.assertIn(category, markdown)

    def test_every_phase_tool_has_a_reviewed_disposition(self):
        data = REGISTRY.generate()
        tools = [row for row in data["phase_gates"] if row["id"].startswith("phase_tool:")]
        self.assertEqual(len(tools), 25)
        dispositions = [entry["tool"] for entry in REGISTRY.PHASE_GATE_DISPOSITIONS]
        self.assertEqual(len(dispositions), len(set(dispositions)), "disposition table must not list a tool twice")
        self.assertEqual({row["name"] for row in tools}, set(dispositions))

        summary = data["summary"]["phase_gates"]
        self.assertEqual(summary["phase_tools"], len(tools))
        self.assertEqual(
            summary["ported"] + summary["go_extension"] + summary["not_applicable"] + summary["product_decision"],
            len(tools),
        )
        self.assertEqual(summary["ported"], 7)
        self.assertEqual(summary["go_extension"], 17)
        self.assertEqual(summary["not_applicable"], 1)
        self.assertEqual(summary["product_decision"], 0)
        self.assertEqual(summary["port_ungated"], 0)
        self.assertEqual(summary["missing"], 0)
        self.assertEqual(summary["unregistered"], 0)

        for row in tools:
            self.assertIn(row["status"], REGISTRY.PHASE_GATE_CATEGORIES, row["name"])
            self.assertTrue(row["go_anchor"].strip(), row["name"])
            self.assertTrue(row["tests"].strip(), row["name"])
            self.assertTrue(row["notes"].strip(), row["name"])

    def test_phase_gate_gate_blocks_unreviewed_and_open_product_rows(self):
        rows = [
            {"id": "phase_tool:future_missing", "status": "missing"},
            {"id": "phase_tool:future_ungated", "status": "port_ungated"},
            {"id": "phase_tool:open_decision", "status": "product_decision"},
            {"id": "phase_tool:done", "status": "ported"},
        ]
        self.assertEqual(
            REGISTRY.phase_gate_gate(rows),
            ["phase_tool:future_missing", "phase_tool:future_ungated", "phase_tool:open_decision"],
        )

    def test_phase_gate_disposition_rejects_duplicates_bad_categories_and_broken_evidence(self):
        entries = list(REGISTRY.PHASE_GATE_DISPOSITIONS)
        with self.assertRaises(SystemExit):
            REGISTRY.phase_gate_disposition_index(entries + [dict(entries[0])])

        with self.assertRaises(SystemExit):
            REGISTRY.phase_gate_disposition_index([dict(entries[0], category="no_such_category")])

        with self.assertRaises(SystemExit):
            REGISTRY.phase_gate_disposition_index(
                [
                    dict(
                        entries[0],
                        anchors=((REGISTRY.PY_QUEEN_NODES, "definitely-not-in-the-file", "gone"),),
                    )
                ]
            )

        with self.assertRaises(SystemExit):
            REGISTRY.phase_gate_disposition_index(
                [dict(entries[0], tests=("go:TestAProvingTestThatDoesNotExist",))]
            )

    def test_crm_summary_disposition_matches_the_reference_build(self):
        self.assertFalse(REGISTRY.crm_in_this_build(), "this tree is expected to ship no framework.crm")
        row = next(row for row in REGISTRY.generate()["phase_gates"] if row["name"] == "crm_summary")
        self.assertEqual(row["status"], "not_applicable")
        self.assertEqual(row["condition"], "CRM_IN_THIS_BUILD")

    def test_known_gaps_cover_the_registered_findings(self):
        data = REGISTRY.generate()
        ids = {gap["id"] for gap in data["known_gaps"]}
        self.assertEqual(
            ids,
            {
                "gap:suggest_colony_dispatch",
                "gap:task_create_new_colony_pivot",
                "gap:worker_skills_scope",
                "gap:queen_preset_defaults",
                "gap:compaction_long_reflection",
                "gap:memory_cloud_sync_schedule_push",
                "gap:env_ledger_anchor",
                "gap:colony_pivot_lean_handoff",
                "gap:dm_fork_seed_compaction",
                "gap:dm_fork_worker_surface",
                "gap:credentials_aden_client",
            },
        )
        for gap in data["known_gaps"]:
            self.assertIn(gap["status"], {"open", "in_fix", "fixed"})

    def test_diff_detects_an_injected_upstream_row(self):
        old = json.loads(REGISTRY.render_json(REGISTRY.generate()))
        new = copy.deepcopy(old)
        new["synthetic_dispatch"].append(
            {
                "id": "synthetic:fake_probe_tool",
                "tool": "fake_probe_tool",
                "upstream_anchor": "core/framework/agent_loop/agent_loop.py:1",
                "go_anchor": "",
                "status": "missing",
                "owner": "agentloop",
                "notes": "injected by the test",
            }
        )
        new["summary"]["synthetic_dispatch"]["total"] += 1
        new["summary"]["synthetic_dispatch"]["missing"] += 1
        new["summary"]["rows_total"] += 1
        issues = REGISTRY.registry_diff(old, new)
        self.assertTrue(any("synthetic_dispatch: added" in issue for issue in issues))

    def test_check_mode_passes_on_clean_tree(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--check"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            result.returncode,
            0,
            f"--check failed:\nstdout={result.stdout}\nstderr={result.stderr}",
        )

    def test_markdown_has_no_absolute_paths(self):
        markdown = REGISTRY.render_markdown(REGISTRY.generate())
        self.assertNotIn(str(ROOT), markdown)
        self.assertNotIn("/Users/", markdown)


if __name__ == "__main__":
    unittest.main()
