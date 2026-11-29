#!/usr/bin/env python3
"""Small guard tests for the coverage registry generator."""

from __future__ import annotations

import copy
import importlib.util
import json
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
