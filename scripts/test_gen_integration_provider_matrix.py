#!/usr/bin/env python3
"""Guard tests for the static provider-to-Go presence matrix."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "gen_integration_provider_matrix.py"
LIB = Path(__file__).resolve().parent / "integration_provider_matrix_lib.py"
ROOT = SCRIPT.parents[2]


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


MATRIX = load(LIB, "integration_provider_matrix_lib")


class ProviderMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.surface = json.loads((ROOT / MATRIX.SURFACE_REL).read_text(encoding="utf-8"))
        cls.surface_providers = [row for row in cls.surface["tools"] if row["kind"] == "tool"]
        cls.payload = MATRIX.build_artifact(ROOT)
        cls.rows = cls.payload["tools"]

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
        self.assertEqual([row["name"] for row in sentinels], [MATRIX.SENTINEL_NAME])
        self.assertEqual(sentinels[0]["source_function"], "aden_verified_manifest")
        self.assertNotIn(MATRIX.SENTINEL_NAME, {row["name"] for row in self.rows})
        self.assertEqual(self.payload["checks"]["sentinel_rows_excluded"], [MATRIX.SENTINEL_NAME])

    def test_status_partition_and_reasons(self):
        counts = self.payload["counts"]
        self.assertEqual(
            counts["go_present"] + counts["go_missing"] + counts["out_of_scope"],
            counts["provider_tools"],
        )
        self.assertEqual(
            counts["go_present"],
            counts["go_present_integration_package"] + counts["go_present_other_production_path"],
        )
        for row in self.rows:
            self.assertIn(row["status"], MATRIX.STATUSES)
            if row["status"] == "go_present":
                self.assertTrue(row["go_anchors"], row["name"])
                self.assertIsNone(row["reason"])
                self.assertIn(row["presence"], (MATRIX.PRESENCE_INTEGRATION, MATRIX.PRESENCE_OTHER))
            else:
                self.assertFalse(row["go_anchors"], row["name"])
                self.assertTrue(row["reason"], row["name"])

    def test_every_anchor_resolves_to_the_exact_name(self):
        checked = 0
        for row in self.rows:
            for entry in row["go_anchors"]:
                path_text, _, line_text = entry["anchor"].rpartition(":")
                path = ROOT / path_text
                self.assertTrue(path.is_file(), entry["anchor"])
                self.assertTrue(path_text.startswith("go_hive/go-hive/"), entry["anchor"])
                self.assertFalse(path.name.endswith("_test.go"), entry["anchor"])
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
                lineno = int(line_text)
                self.assertLessEqual(lineno, len(lines), entry["anchor"])
                self.assertIn(f'"{row["name"]}"', lines[lineno - 1], entry["anchor"])

                decl_path, _, decl_text = entry["decl_anchor"].rpartition(":")
                self.assertEqual(decl_path, path_text)
                decl_line = lines[int(decl_text) - 1]
                symbol = entry["symbol"]
                self.assertTrue(symbol, entry["anchor"])
                if entry["symbol_kind"] in ("func", "method"):
                    self.assertTrue(decl_line.startswith("func "), entry["decl_anchor"])
                    self.assertIn(symbol.rsplit(".", 1)[-1], decl_line, entry["decl_anchor"])
                elif entry["symbol_kind"] == "type":
                    self.assertRegex(decl_line, rf"^type\s+{re.escape(symbol)}\b")
                elif entry["symbol_kind"] in ("var", "const"):
                    self.assertTrue(
                        re.match(rf"^\s*{re.escape(symbol)}\s*=", decl_line)
                        or re.match(rf"^{entry['symbol_kind']}\s+{re.escape(symbol)}\b", decl_line),
                        entry["decl_anchor"],
                    )
                checked += 1
        self.assertEqual(checked, self.payload["counts"]["anchors_total"])
        self.assertEqual(self.payload["checks"]["anchors_invalid"], [])

    def test_global_and_per_provider_counts_agree(self):
        counts = self.payload["counts"]
        providers = self.payload["providers"]
        self.assertEqual(self.payload["digest"], MATRIX.payload_digest(self.rows))
        self.assertEqual(len(providers), 103)
        self.assertEqual(sum(p["provider_tools"] for p in providers), 865)
        self.assertEqual(sum(p["go_present"] for p in providers), counts["go_present"])
        self.assertEqual(sum(p["go_missing"] for p in providers), counts["go_missing"])
        self.assertEqual(sum(p["out_of_scope"] for p in providers), counts["out_of_scope"])
        self.assertEqual(
            sum(p["go_present_integration_package"] for p in providers),
            counts["go_present_integration_package"],
        )
        self.assertEqual(
            sum(p["go_present_other_production_path"] for p in providers),
            counts["go_present_other_production_path"],
        )
        for provider in providers:
            self.assertEqual(
                provider["go_present"],
                provider["go_present_integration_package"]
                + provider["go_present_other_production_path"],
            )
            self.assertEqual(
                provider["provider_tools"],
                provider["go_present"] + provider["go_missing"] + provider["out_of_scope"],
            )

    def test_out_of_scope_is_explicit_and_evidence_backed(self):
        rows = {row["name"]: row for row in self.rows}
        self.assertEqual(sorted(MATRIX.OUT_OF_SCOPE), ["csv_sql", "excel_sql"])
        for name, spec in MATRIX.OUT_OF_SCOPE.items():
            self.assertIn(name, rows)
            self.assertEqual(rows[name]["status"], "out_of_scope")
            self.assertIn("DuckDB", rows[name]["reason"])
            self.assertTrue(rows[name]["evidence"])
            for evidence in rows[name]["evidence"]:
                path_text, _, line_text = evidence.rpartition(":")
                self.assertTrue((ROOT / path_text).is_file(), evidence)
                self.assertLessEqual(int(line_text), len((ROOT / path_text).read_text().splitlines()))

    def test_other_production_path_bucket_is_the_senders_suite(self):
        other = [row for row in self.rows if row["presence"] == MATRIX.PRESENCE_OTHER]
        self.assertEqual(len(other), 9)
        for row in other:
            self.assertEqual(row["module"], "senders_tool")
            self.assertTrue(
                all(entry["origin"] == "senders_package" for entry in row["go_anchors"]),
                row["name"],
            )

    def test_matrix_is_labeled_as_static_presence_only(self):
        self.assertEqual(self.payload["matrix_kind"], "static_presence_only")
        self.assertEqual(self.payload["integration_parity"], "not_computed")
        self.assertEqual(self.payload["go_only"]["status"], "not_computed")
        self.assertEqual(set(self.payload["status_definitions"]), set(MATRIX.STATUSES))
        self.assertIn("not evidence of behavioral", " ".join(MATRIX.render_report(self.payload).split()))
        evidence = self.payload["contract_evidence"]
        self.assertEqual(evidence["artifact"], MATRIX.CONTRACT_ARTIFACT_REL.as_posix())
        self.assertEqual(evidence["report"], MATRIX.CONTRACT_REPORT_REL.as_posix())
        self.assertEqual(evidence["runtime_behavior"], "not_computed")
        self.assertIn("contract-only", evidence["note"])

    def test_artifacts_and_report_are_current(self):
        _, problems = MATRIX.artifact_problems(ROOT)
        self.assertEqual(problems, [])
        report = (ROOT / MATRIX.REPORT_REL).read_text(encoding="utf-8")
        self.assertIn("static presence only", report)
        self.assertIn("| provider tools | 865 |", report)
        self.assertIn("`csv_sql`", report)
        self.assertIn("`excel_sql`", report)
        self.assertIn(MATRIX.CONTRACT_REPORT_REL.as_posix(), report)
        self.assertIn("runtime_behavior=not_computed", report)

    def test_check_cli_succeeds_and_reports_the_count(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--check"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("rows=865", result.stdout)
        self.assertIn("anchors=1804/1804", result.stdout)

    def test_generator_is_deterministic(self):
        first = MATRIX.dumps(MATRIX.build_artifact(ROOT))
        second = MATRIX.dumps(MATRIX.build_artifact(ROOT))
        self.assertEqual(first, second)
        self.assertNotIn("generated_at", first)

    def test_scanner_ignores_comments_and_test_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            tool_dir = repo / "go_hive/go-hive/internal/tools/integrations"
            tool_dir.mkdir(parents=True)
            (tool_dir / "real.go").write_text(
                "package integrations\n"
                "// \"commented_tool\" must not count\n"
                "/* \"blocked_tool\" must not count */\n"
                "var spec = map[string]string{\n"
                '\t"real_tool": "ok",\n'
                "}\n",
                encoding="utf-8",
            )
            (tool_dir / "real_test.go").write_text(
                'package integrations\nvar t = "test_only_tool"\n',
                encoding="utf-8",
            )
            names = {"commented_tool", "blocked_tool", "real_tool", "test_only_tool"}
            scanned = MATRIX.scan_go(repo, names)
            self.assertTrue(scanned["real_tool"])
            self.assertEqual(scanned["real_tool"][0]["symbol"], "spec")
            self.assertEqual(scanned["commented_tool"], [])
            self.assertEqual(scanned["blocked_tool"], [])
            self.assertEqual(scanned["test_only_tool"], [])


if __name__ == "__main__":
    unittest.main()
