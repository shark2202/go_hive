#!/usr/bin/env python3
"""Guard tests for the bounded integration contract parity matrix."""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "gen_integration_contract_parity.py"
LIB = Path(__file__).resolve().parent / "integration_contract_parity_lib.py"
ROOT = SCRIPT.parents[2]

RESIDUAL_DIFFS = {
    "cloudflare_create_firewall_rule",
}
CORRECTED_SCHEMAS = {
    "gmail_batch_get_messages",
    "gmail_create_label",
    "gmail_get_message",
    "maps_directions",
    "maps_distance_matrix",
    "maps_geocode",
    "maps_place_details",
    "maps_place_search",
    "outlook_send_mail",
    "salesforce_soql_query",
    "send_email",
}
SENDERS = {
    "adjust_sender",
    "list_senders",
    "list_suppressed",
    "pick_sender",
    "send_campaign",
    "send_from_sender",
    "sender_history",
    "setup_email_sender",
    "suppress_recipient",
}


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


CONTRACT = load(LIB, "integration_contract_parity_lib")


class ContractParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.surface = json.loads((ROOT / CONTRACT.SURFACE_REL).read_text(encoding="utf-8"))
        cls.surface_providers = [row for row in cls.surface["tools"] if row["kind"] == "tool"]
        cls.payload = CONTRACT.build_artifact(ROOT)
        cls.rows = cls.payload["tools"]
        cls.by_name = {row["name"]: row for row in cls.rows}

    def test_covers_exactly_865_provider_tools(self):
        surface_names = {row["name"] for row in self.surface_providers}
        matrix_names = [row["name"] for row in self.rows]
        self.assertEqual(len(self.surface_providers), 865)
        self.assertEqual(len(self.rows), 865)
        self.assertEqual(len(matrix_names), len(set(matrix_names)))
        self.assertEqual(set(matrix_names), surface_names)
        self.assertEqual(self.payload["counts"]["provider_tools"], 865)
        self.assertEqual(self.payload["counts"]["sentinels_excluded"], 1)

    def test_manifest_sentinel_is_explicit_and_excluded(self):
        sentinels = [row for row in self.surface["tools"] if row["kind"] == "sentinel"]
        self.assertEqual([row["name"] for row in sentinels], [CONTRACT.SENTINEL_NAME])
        self.assertEqual(sentinels[0]["source_function"], "aden_verified_manifest")
        self.assertNotIn(CONTRACT.SENTINEL_NAME, self.by_name)
        self.assertEqual(self.payload["checks"]["surface_sentinels"], 1)

    def test_every_row_has_a_unique_verdict_and_runtime_boundary(self):
        statuses = {row["status"] for row in self.rows}
        self.assertEqual(statuses, set(CONTRACT.STATUSES))
        self.assertEqual(
            sum(self.payload["counts"][status] for status in CONTRACT.STATUSES),
            865,
        )
        for row in self.rows:
            self.assertIn(row["status"], CONTRACT.STATUSES, row["name"])
            self.assertEqual(row["runtime_behavior"], "not_computed", row["name"])
        self.assertEqual(self.payload["checks"]["unclassified_rows"], [])
        self.assertEqual(self.payload["checks"]["runtime_behavior_rows"], 865)

    def test_status_counts_are_exact(self):
        counts = self.payload["counts"]
        self.assertEqual(counts["contract_aligned"], 853)
        self.assertEqual(counts["contract_diff"], 1)
        self.assertEqual(counts["contract_unverifiable"], 9)
        self.assertEqual(counts["out_of_scope"], 2)
        self.assertEqual(counts["go_missing"], 0)
        self.assertEqual(counts["diff_rows"], 1)
        self.assertEqual(counts["context_excluded_rows"], 25)
        self.assertEqual(counts["go_action_mapped"], 854)
        self.assertEqual(self.payload["checks"]["mapped_plus_unverifiable_plus_out_of_scope"], 865)
        self.assertEqual(counts["diff_fields"], {"required_keys": 1})

    def test_aligned_rows_have_matching_compared_fields(self):
        for row in self.rows:
            if row["status"] != "contract_aligned":
                continue
            self.assertEqual(row["diffs"], [], row["name"])
            self.assertIs(row["action_set"]["match"], True, row["name"])
            self.assertIs(row["required_keys"]["match"], True, row["name"])
            self.assertIs(row["optional_keys"]["match"], True, row["name"])

    def test_diff_rows_carry_structured_evidence(self):
        for row in self.rows:
            if row["status"] != "contract_diff":
                continue
            self.assertTrue(row["diffs"], row["name"])
            self.assertTrue(row["reason"], row["name"])
            self.assertTrue(row["evidence"], row["name"])
            fields = {diff["field"] for diff in row["diffs"]}
            self.assertTrue(fields <= {"action_set", "required_keys", "optional_keys", "enums"}, row["name"])
            self.assertTrue(
                any(
                    value is False
                    for value in (
                        row["action_set"]["match"],
                        row["required_keys"]["match"],
                        row["optional_keys"]["match"],
                    )
                )
                or "enums" in fields,
                row["name"],
            )

    def test_known_residual_diffs_are_reported_not_masked(self):
        diff_rows = {row["name"] for row in self.rows if row["status"] == "contract_diff"}
        self.assertEqual(diff_rows, RESIDUAL_DIFFS)

        cloudflare = self.by_name["cloudflare_create_firewall_rule"]
        self.assertEqual(
            cloudflare["diffs"],
            [{"field": "required_keys", "python_only": ["action"], "go_only": ["rule_action"]}],
        )
        self.assertIn("action selector", cloudflare["reason"])
        self.assertIn("rule_action", cloudflare["reason"])
        self.assertTrue(cloudflare["evidence"])

        for name in CORRECTED_SCHEMAS:
            row = self.by_name[name]
            self.assertEqual(row["status"], "contract_aligned", name)
            self.assertEqual(row["diffs"], [], name)
            self.assertIs(row["required_keys"]["match"], True, name)
            self.assertIs(row["optional_keys"]["match"], True, name)
            self.assertTrue(all(item["match"] for item in row["enums"]), name)

    def test_no_enum_or_optional_key_diffs_remain(self):
        for row in self.rows:
            for diff in row["diffs"]:
                self.assertNotIn(diff["field"], {"enums", "optional_keys"}, row["name"])

    def test_structural_residual_requires_the_exact_diff(self):
        exact = [{"field": "required_keys", "python_only": ["action"], "go_only": ["rule_action"]}]
        self.assertIsNotNone(
            CONTRACT._structural_residual("cloudflare_create_firewall_rule", exact)
        )
        changed = [{"field": "required_keys", "python_only": ["action"], "go_only": ["other"]}]
        self.assertIsNone(CONTRACT._structural_residual("cloudflare_create_firewall_rule", changed))
        extra = exact + [{"field": "enums", "param": "x", "kind": "not_published_by_go", "python": ["a"], "go": None}]
        self.assertIsNone(CONTRACT._structural_residual("cloudflare_create_firewall_rule", extra))

    def test_senders_rows_are_unverifiable_not_aligned(self):
        rows = [row for row in self.rows if row["module"] == "senders_tool"]
        self.assertEqual({row["name"] for row in rows}, SENDERS)
        for row in rows:
            self.assertEqual(row["status"], "contract_unverifiable", row["name"])
            self.assertIsNone(row["go_tool"])
            self.assertIsNone(row["action_set"]["go"])
            self.assertIn("internal/senders", row["reason"])
            self.assertTrue(row["go_reference"], row["name"])
            self.assertIsNotNone(row["required_keys"], row["name"])
            self.assertIsNotNone(row["optional_keys"], row["name"])

    def test_go_reference_anchors_resolve(self):
        for row in self.rows:
            reference = row.get("go_reference")
            if not reference:
                continue
            path_text, _, line_text = reference.rpartition(":")
            path = ROOT / path_text
            self.assertTrue(path.is_file(), reference)
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            lineno = int(line_text)
            self.assertLessEqual(lineno, len(lines), reference)
            self.assertIn(f'"{row["name"]}"', lines[lineno - 1], reference)

    def test_out_of_scope_is_explicit_and_evidence_backed(self):
        self.assertEqual(sorted(CONTRACT.OUT_OF_SCOPE), ["csv_sql", "excel_sql"])
        for name, spec in CONTRACT.OUT_OF_SCOPE.items():
            row = self.by_name[name]
            self.assertEqual(row["status"], "out_of_scope")
            self.assertIn("DuckDB", row["reason"])
            self.assertTrue(row["evidence"])
            self.assertIsNone(row["action_set"]["go"])
            for evidence in row["evidence"]:
                path_text, _, line_text = evidence.rpartition(":")
                path = ROOT / path_text
                self.assertTrue(path.is_file(), evidence)
                self.assertLessEqual(int(line_text), len(path.read_text().splitlines()))

    def test_context_parameters_are_excluded_and_recorded(self):
        context_rows = [row for row in self.rows if row["context_params_excluded"]]
        self.assertEqual(len(context_rows), 25)
        for row in context_rows:
            self.assertTrue(set(row["context_params_excluded"]) <= set(CONTRACT.CONTEXT_PARAMS), row["name"])
            self.assertEqual(row["status"], "contract_aligned", row["name"])
            self.assertTrue(set(row["context_params_excluded"]) <= set(row["required_keys"]["python"]) | set(row["optional_keys"]["python"]))

        excel_read = self.by_name["excel_read"]
        self.assertEqual(excel_read["context_params_excluded"], ["agent_id"])
        self.assertEqual(excel_read["required_keys"]["python"], ["agent_id", "path"])
        self.assertEqual(excel_read["required_keys"]["python_compared"], ["path"])
        self.assertEqual(excel_read["required_keys"]["go"], ["path"])
        self.assertIs(excel_read["required_keys"]["match"], True)

        calendar = self.by_name["calendar_list_events"]
        self.assertEqual(
            calendar["context_params_excluded"],
            ["agent_id", "session_id", "workspace_id"],
        )
        self.assertEqual(calendar["optional_keys"]["go"], ["account", "calendar_id", "max_results", "query", "time_max", "time_min"])

    def test_module_action_sets_match_except_out_of_scope(self):
        for row in self.rows:
            if row["status"] in ("out_of_scope", "contract_unverifiable"):
                continue
            self.assertIs(row["action_set"]["match"], True, row["name"])
            self.assertEqual(row["action_set"]["missing_in_go"], [], row["name"])
            self.assertEqual(row["action_set"]["extra_in_go"], [], row["name"])
            self.assertTrue(row["action_set"]["go_tools"], row["name"])
        self.assertEqual(len(self.by_name["csv_read"]["action_set"]["python"]), 4)
        self.assertEqual(len(self.by_name["excel_read"]["action_set"]["python"]), 6)

    def test_python_anchors_resolve_to_the_tool_function(self):
        for row in self.rows:
            if row["status"] == "out_of_scope":
                continue
            self.assertEqual(row["python_function"], row["name"], row["name"])
        self.assertEqual(self.payload["checks"]["python_anchor_problems"], [])
        self.assertEqual(self.payload["checks"]["evidence_problems"], [])

    def test_go_catalog_metadata_sample(self):
        catalog = CONTRACT.load_go_catalog(ROOT)
        bindings, tool_actions, conflicts = CONTRACT.index_go_catalog(catalog)
        self.assertEqual(len(bindings), 854)
        self.assertEqual(len(tool_actions), 102)
        self.assertEqual(conflicts, [])
        airtable = bindings["airtable_create_records"]
        self.assertEqual(airtable["tool"], "airtable")
        self.assertEqual(airtable["action"]["Required"], ["base_id", "table_name", "records"])
        self.assertEqual(
            sorted(airtable["action"]["Params"]),
            ["base_id", "records", "table_name", "typecast"],
        )
        for row in self.rows:
            if row["go_tool"] is None:
                continue
            self.assertIn(row["go_tool"], tool_actions, row["name"])
            self.assertIn(row["go_action"], bindings, row["name"])

    def test_corrected_go_schemas_match_python_contract(self):
        catalog = CONTRACT.load_go_catalog(ROOT)
        bindings, _, _ = CONTRACT.index_go_catalog(catalog)

        enum_cases = {
            "gmail_batch_get_messages": {"format": ["full", "metadata", "minimal"]},
            "gmail_create_label": {
                "label_list_visibility": ["labelShow", "labelShowIfUnread", "labelHide"],
                "message_list_visibility": ["show", "hide"],
            },
            "gmail_get_message": {"format": ["full", "metadata", "minimal"]},
            "maps_directions": {
                "mode": ["driving", "walking", "bicycling", "transit"],
                "units": ["metric", "imperial"],
            },
            "maps_distance_matrix": {
                "mode": ["driving", "walking", "bicycling", "transit"],
                "units": ["metric", "imperial"],
            },
            "maps_place_details": {"reviews_sort": ["most_relevant", "newest"]},
            "send_email": {"provider": ["resend", "gmail"]},
        }
        for name, params in enum_cases.items():
            for param, values in params.items():
                schema = bindings[name]["action"]["Params"][param]
                self.assertEqual(schema.get("enum"), values, f"{name}.{param}")

        required_cases = {
            "maps_geocode": ["address"],
            "maps_place_search": ["query"],
            "outlook_send_mail": ["to", "subject", "body"],
            "salesforce_soql_query": ["query"],
        }
        for name, required in required_cases.items():
            self.assertEqual(bindings[name]["action"]["Required"], required, name)

        for name, param in (
            ("maps_geocode", "address"),
            ("maps_place_search", "query"),
            ("outlook_send_mail", "body"),
            ("salesforce_soql_query", "query"),
        ):
            self.assertNotIn("default", bindings[name]["action"]["Params"][param], f"{name}.{param}")

    def test_contract_labels_and_static_matrix_pointer(self):
        self.assertEqual(self.payload["matrix_kind"], "generated_contract_parity")
        self.assertEqual(self.payload["contract_parity"], "computed_bounded")
        self.assertEqual(self.payload["runtime_behavior"], "not_computed")
        self.assertEqual(self.payload["integration_parity"], "not_computed")
        self.assertEqual(set(self.payload["status_definitions"]), set(CONTRACT.STATUSES))
        self.assertEqual(self.payload["checks"]["compared_fields"], ["tool_name", "action_set", "required_keys", "optional_keys", "enums"])

        matrix = json.loads((ROOT / CONTRACT.STATIC_MATRIX_REL).read_text(encoding="utf-8"))
        evidence = matrix["contract_evidence"]
        self.assertEqual(evidence["artifact"], CONTRACT.ARTIFACT_REL.as_posix())
        self.assertEqual(evidence["report"], CONTRACT.REPORT_REL.as_posix())
        self.assertEqual(evidence["runtime_behavior"], "not_computed")
        self.assertEqual(evidence["generator"], "go_hive/scripts/gen_integration_contract_parity.py")

    def test_artifacts_and_report_are_current(self):
        _, problems = CONTRACT.artifact_problems(ROOT)
        self.assertEqual(problems, [])
        report = (ROOT / CONTRACT.REPORT_REL).read_text(encoding="utf-8")
        self.assertIn("Integration contract parity (bounded, contract-only)", report)
        self.assertIn("| contract_aligned | 853 |", report)
        self.assertIn("| contract_diff | 1 |", report)
        self.assertIn("| contract_unverifiable | 9 |", report)
        self.assertIn("| out_of_scope | 2 |", report)
        self.assertIn("`cloudflare_create_firewall_rule`", report)
        self.assertIn("action selector", report)
        self.assertIn("internal/senders", report)
        self.assertIn("`csv_sql`", report)
        self.assertIn("`excel_sql`", report)

    def test_check_cli_succeeds_and_reports_counts(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--check"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("rows=865", result.stdout)
        self.assertIn("aligned=853", result.stdout)
        self.assertIn("diff=1", result.stdout)
        self.assertIn("unverifiable=9", result.stdout)
        self.assertIn("runtime_behavior=not_computed", result.stdout)

    def test_generator_is_deterministic(self):
        first = CONTRACT.dumps(CONTRACT.build_artifact(ROOT))
        second = CONTRACT.dumps(CONTRACT.build_artifact(ROOT))
        self.assertEqual(first, second)
        self.assertNotIn("generated_at", first)

    def test_check_payload_rejects_unclassified_or_overclaiming_rows(self):
        self.assertEqual(CONTRACT.check_payload(self.payload), [])
        payload = copy.deepcopy(self.payload)
        payload["tools"][0]["status"] = "bogus"
        self.assertTrue(any("unclassified status" in problem for problem in CONTRACT.check_payload(payload)))

        payload = copy.deepcopy(self.payload)
        payload["tools"][0]["runtime_behavior"] = "verified"
        self.assertTrue(any("runtime_behavior must be" in problem for problem in CONTRACT.check_payload(payload)))

        payload = copy.deepcopy(self.payload)
        payload["counts"]["go_missing"] = 1
        self.assertTrue(any("go_missing" in problem for problem in CONTRACT.check_payload(payload)))

        payload = copy.deepcopy(self.payload)
        payload["checks"]["unclassified_rows"] = ["airtable_create_records"]
        self.assertTrue(any("unclassified rows" in problem for problem in CONTRACT.check_payload(payload)))

        payload = copy.deepcopy(self.payload)
        payload["tools"][0]["status"] = "contract_aligned"
        payload["tools"][0]["diffs"] = [{"field": "required_keys", "python_only": ["x"], "go_only": []}]
        self.assertTrue(any("contract_aligned with diffs" in problem for problem in CONTRACT.check_payload(payload)))

        payload = copy.deepcopy(self.payload)
        residual = next(row for row in payload["tools"] if row["status"] == "contract_diff")
        residual["reason"] = None
        self.assertTrue(
            any("documented structural reason" in problem for problem in CONTRACT.check_payload(payload))
        )

    def test_generator_refuses_unclassified_rows(self):
        import contextlib
        import io
        from unittest import mock

        generator = load(SCRIPT, "gen_integration_contract_parity")
        payload = copy.deepcopy(self.payload)
        payload["tools"][0]["status"] = "bogus"
        original_argv = sys.argv
        sys.argv = ["gen_integration_contract_parity.py"]
        try:
            with mock.patch.object(generator, "build_artifact", lambda: payload):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    code = generator.main()
        finally:
            sys.argv = original_argv
        self.assertEqual(code, 1)
        self.assertIn("REFUSED", output.getvalue())
        self.assertIn("unclassified status", output.getvalue())

    def test_go_dump_does_not_write_into_the_checkout(self):
        self.assertFalse((ROOT / CONTRACT.INTEGRATIONS_REL / "contract_parity_dump_test.go").exists())
        self.assertFalse((ROOT / CONTRACT.INTEGRATIONS_REL / "catalog.json").exists())

    def test_compare_contract_unit_cases(self):
        python_params = [
            {"name": "zone_id", "required": True, "enum": None},
            {"name": "action", "required": True, "enum": None},
            {"name": "agent_id", "required": True, "enum": None},
            {"name": "priority", "required": False, "enum": None},
            {"name": "mode", "required": False, "enum": ["driving", "walking"]},
        ]
        go_action = {
            "Required": ["rule_action", "zone_id"],
            "Params": {
                "rule_action": {"type": "string"},
                "zone_id": {"type": "string"},
                "priority": {"type": "integer", "default": 1},
                "mode": {"type": "string"},
            },
        }
        comparison = CONTRACT.compare_contract(python_params, go_action)
        self.assertEqual(comparison["context_params_excluded"], ["agent_id"])
        self.assertEqual(comparison["required_keys"]["python_compared"], ["action", "zone_id"])
        self.assertEqual(comparison["required_keys"]["python_only"], ["action"])
        self.assertEqual(comparison["required_keys"]["go_only"], ["rule_action"])
        self.assertIs(comparison["required_keys"]["match"], False)
        self.assertEqual(comparison["optional_keys"]["python_compared"], ["mode", "priority"])
        self.assertIs(comparison["optional_keys"]["match"], True)
        self.assertEqual([item["param"] for item in comparison["enums"]], ["mode"])
        self.assertEqual([diff["field"] for diff in comparison["diffs"]], ["required_keys", "enums"])


if __name__ == "__main__":
    unittest.main()
