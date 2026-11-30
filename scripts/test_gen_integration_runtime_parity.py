#!/usr/bin/env python3
"""Guard tests for the bounded integration runtime-parity harness.

The tests pin the properties that make the report evidence rather than a
description: exactly seven unique cases, both sides executed against loopback
fixtures, observable request/outcome fields compared, explicit
``runtime_behavior=not_computed`` outside the slice, and rejection of
unclassified/duplicate/blocked rows.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

import integration_runtime_parity_lib as lib

SCRIPT = Path(__file__).resolve().parent / "gen_integration_runtime_parity.py"


class RuntimeParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.payload = lib.build_artifact()
        cls.cases = cls.payload["cases"]

    def test_registry_has_exactly_seven_unique_cases(self) -> None:
        self.assertEqual(lib.validate_cases(), [])
        self.assertEqual(len(self.cases), 7)
        ids = [case["id"] for case in self.cases]
        keys = [(case["provider"], case["action"]) for case in self.cases]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(self.payload["checks"]["unique_case_ids"], 7)
        self.assertEqual(self.payload["checks"]["unique_provider_actions"], 7)

    def test_every_case_is_classified_and_has_runtime_evidence(self) -> None:
        for case in self.cases:
            self.assertIn(case["status"], lib.CASE_STATUSES, case["id"])
            self.assertEqual(case["runtime_behavior"], lib.SLICE_RUNTIME_BEHAVIOR)
            self.assertNotIn(case["status"], ("blocked", "not_attempted"), case["id"])
            self.assertTrue(case["python"]["requests"], case["id"])
            self.assertTrue(case["go"]["requests"], case["id"])
            self.assertEqual(len(case["python"]["requests"]), 1, case["id"])
            self.assertEqual(len(case["go"]["requests"]), 1, case["id"])
            self.assertIsNotNone(case["python"]["result"], case["id"])
            self.assertIsNotNone(case["go"]["result"], case["id"])

    def test_requests_are_loopback_only(self) -> None:
        for case in self.cases:
            transport = case["fixture_transport"]
            self.assertEqual(transport["host"], "127.0.0.1", case["id"])
            self.assertEqual(transport["network"], "loopback", case["id"])
            self.assertEqual(transport["scheme"], "http", case["id"])
            self.assertTrue(transport["shared"], case["id"])

    def test_credentials_are_synthetic(self) -> None:
        for case in lib.CASES:
            self.assertIn("parity", case.credential, case.case_id)
            for key, value in case.python_env:
                self.assertIn("parity", value, (case.case_id, key))

    def test_slice_covers_both_success_and_error_paths(self) -> None:
        fixture_statuses = {case["fixture"]["status"] for case in self.cases}
        self.assertTrue(any(200 <= status < 300 for status in fixture_statuses), fixture_statuses)
        self.assertTrue(any(status >= 400 for status in fixture_statuses), fixture_statuses)

    def test_observable_request_fields_are_compared(self) -> None:
        required = {"method", "path", "query", "headers", "body"}
        for case in self.cases:
            checks = case["comparisons"]["request"]["checks"]
            self.assertIn("request_count", checks, case["id"])
            for index in range(len(case["python"]["requests"])):
                for field in required:
                    self.assertIn(f"request[{index}].{field}", checks, (case["id"], field))

    def test_observable_outcome_fields_are_compared(self) -> None:
        for case in self.cases:
            checks = case["comparisons"]["outcome"]["checks"]
            self.assertEqual(set(checks), {"http_status", "result", "error"}, case["id"])

    def test_aligned_and_diff_verdicts_match_recorded_diffs(self) -> None:
        for case in self.cases:
            if case["status"] == "aligned":
                self.assertEqual(case["diffs"], [], case["id"])
                self.assertEqual(case["comparisons"]["request"]["status"], "aligned", case["id"])
                self.assertEqual(case["comparisons"]["outcome"]["status"], "aligned", case["id"])
            elif case["status"] == "diff":
                self.assertTrue(case["diffs"], case["id"])
                self.assertTrue(
                    case["comparisons"]["request"]["diffs"] or case["comparisons"]["outcome"]["diffs"],
                    case["id"],
                )

    def test_expected_method_and_path_match_observed_request(self) -> None:
        for case in self.cases:
            for side in ("python", "go"):
                first = case[side]["requests"][0]
                self.assertEqual(first["method"], case["expected"]["method"], (case["id"], side))
                self.assertEqual(first["path"], case["expected"]["path"], (case["id"], side))

    def test_each_case_is_anchored_to_a_not_computed_contract_row(self) -> None:
        for case in self.cases:
            row = case["contract_row"]
            self.assertIsNotNone(row, case["id"])
            self.assertEqual(row["module"], case["provider"], case["id"])
            self.assertEqual(row["name"], case["action"], case["id"])
            self.assertEqual(row["runtime_behavior"], lib.OUTSIDE_RUNTIME_BEHAVIOR, case["id"])
            self.assertEqual(row["status"], "contract_aligned", case["id"])

    def test_outside_slice_is_explicitly_not_computed(self) -> None:
        outside = self.payload["outside_slice"]
        self.assertEqual(outside["runtime_behavior"], lib.OUTSIDE_RUNTIME_BEHAVIOR)
        self.assertEqual(outside["provider_tools_total"], 865)
        self.assertEqual(outside["computed_provider_tools"], 7)
        self.assertEqual(outside["not_computed_provider_tools"], 858)
        self.assertEqual(len(outside["computed_actions"]), 7)
        for row in self.payload["provider_coverage"]:
            self.assertEqual(row["not_computed_runtime_behavior"], lib.OUTSIDE_RUNTIME_BEHAVIOR)
            self.assertEqual(row["computed_count"], len(row["computed_actions"]))
            self.assertEqual(
                row["provider_tools"],
                row["computed_count"] + row["not_computed_count"],
                row["module"],
            )

    def test_check_payload_accepts_the_generated_report(self) -> None:
        self.assertEqual(lib.check_payload(self.payload), [])

    def test_check_payload_rejects_duplicate_cases(self) -> None:
        payload = copy.deepcopy(self.payload)
        payload["cases"].append(copy.deepcopy(payload["cases"][0]))
        payload["counts"]["cases"] += 1
        problems = lib.check_payload(payload)
        self.assertTrue(any("duplicate case ids" in problem for problem in problems), problems)
        self.assertTrue(any("duplicate provider/action" in problem for problem in problems), problems)

    def test_check_payload_rejects_missing_or_extra_cases(self) -> None:
        missing = copy.deepcopy(self.payload)
        missing["cases"] = missing["cases"][:-1]
        missing["counts"]["cases"] = len(missing["cases"])
        self.assertTrue(any("case count" in problem for problem in lib.check_payload(missing)))

        extra = copy.deepcopy(self.payload)
        extra["cases"].append(copy.deepcopy(extra["cases"][0]))
        extra["counts"]["cases"] += 1
        self.assertTrue(any("case count" in problem for problem in lib.check_payload(extra)))

    def test_check_payload_rejects_unclassified_case(self) -> None:
        payload = copy.deepcopy(self.payload)
        payload["cases"][0]["status"] = "mystery"
        self.assertTrue(
            any("unclassified status" in problem for problem in lib.check_payload(payload))
        )

    def test_check_payload_rejects_blocked_and_not_attempted_cases(self) -> None:
        blocked = copy.deepcopy(self.payload)
        blocked["cases"][0]["status"] = "blocked"
        blocked["cases"][0]["blocked_reason"] = "boom"
        self.assertTrue(any("blocked" in problem for problem in lib.check_payload(blocked)))

        skipped = copy.deepcopy(self.payload)
        skipped["cases"][0]["status"] = "not_attempted"
        self.assertTrue(any("not_attempted" in problem for problem in lib.check_payload(skipped)))

    def test_check_payload_rejects_inconsistent_verdicts(self) -> None:
        aligned_with_diffs = copy.deepcopy(self.payload)
        aligned_with_diffs["cases"][0]["status"] = "aligned"
        aligned_with_diffs["cases"][0]["diffs"] = [{"field": "x", "python": 1, "go": 2}]
        self.assertTrue(
            any("aligned case carries diffs" in problem for problem in lib.check_payload(aligned_with_diffs))
        )

        diff_without_diffs = copy.deepcopy(self.payload)
        diff_without_diffs["cases"][0]["status"] = "diff"
        diff_without_diffs["cases"][0]["diffs"] = []
        self.assertTrue(
            any("diff case has no diffs" in problem for problem in lib.check_payload(diff_without_diffs))
        )

    def test_check_payload_rejects_wrong_scope_boundary(self) -> None:
        payload = copy.deepcopy(self.payload)
        payload["outside_slice"]["runtime_behavior"] = "computed"
        self.assertTrue(
            any("outside_slice.runtime_behavior" in problem for problem in lib.check_payload(payload))
        )

        payload = copy.deepcopy(self.payload)
        payload["outside_slice"]["not_computed_provider_tools"] = 0
        self.assertTrue(
            any("not_computed count mismatch" in problem for problem in lib.check_payload(payload))
        )

    def test_tracked_artifacts_match_the_generated_payload(self) -> None:
        json_path = lib.REPO_ROOT / lib.REPORT_JSON_REL
        md_path = lib.REPO_ROOT / lib.REPORT_MD_REL
        self.assertTrue(json_path.is_file(), json_path)
        self.assertTrue(md_path.is_file(), md_path)
        self.assertEqual(json_path.read_text(encoding="utf-8"), lib.dumps(self.payload))
        self.assertEqual(md_path.read_text(encoding="utf-8"), lib.render_report(self.payload))

    def test_check_cli_succeeds_and_reports_counts(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--check"],
            cwd=lib.REPO_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("cases=7", result.stdout)
        self.assertIn("aligned=7", result.stdout)
        self.assertIn("diff=0", result.stdout)
        self.assertIn("outside=not_computed", result.stdout)

    def test_generator_is_idempotent(self) -> None:
        second = lib.build_artifact()
        self.assertEqual(lib.dumps(second), lib.dumps(self.payload))

    def test_canonical_form_is_type_aware_and_numeric_stable(self) -> None:
        self.assertNotEqual(lib.canonical(True), lib.canonical(1))
        self.assertEqual(lib.canonical(2), lib.canonical(2.0))
        self.assertNotEqual(lib.canonical({"a": 1}), lib.canonical({"a": 1, "b": 2}))

    def test_diff_notes_are_signature_scoped(self) -> None:
        slack = lib.diff_notes(
            "slack-send-message",
            [{"field": "request[0].headers.content-type"}],
        )
        self.assertEqual(len(slack), 1)
        self.assertIn("charset", slack[0])
        self.assertEqual(lib.diff_notes("unknown", [{"field": "request[0].headers.content-type"}]), [])
        self.assertEqual(lib.diff_notes("slack-send-message", [{"field": "other"}]), [])

    def test_transport_headers_are_not_compared(self) -> None:
        for case in lib.CASES:
            self.assertFalse(set(case.header_allowlist) & lib.TRANSPORT_HEADERS, case.case_id)


if __name__ == "__main__":
    unittest.main()
