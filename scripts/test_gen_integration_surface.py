#!/usr/bin/env python3
"""Guard tests for the aden_tools MCP surface inventory."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "gen_integration_surface.py"
LIB = Path(__file__).resolve().parent / "integration_surface_lib.py"
ROOT = SCRIPT.parents[2]


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


SURFACE = load(LIB, "integration_surface_lib")


class IntegrationSurfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = SURFACE.build_artifact(ROOT)
        cls.rows = cls.payload["tools"]

    def test_counts_come_from_the_source_tree(self):
        counts = self.payload["counts"]
        self.assertEqual(counts["mcp_tool_definitions"], len(self.rows))
        self.assertEqual(
            counts["mcp_tool_definitions"],
            counts["provider_tools"] + counts["sentinels"],
        )
        self.assertEqual(self.payload["checks"]["anchors_ok"], counts["mcp_tool_definitions"])
        self.assertEqual(self.payload["checks"]["missing_anchors"], [])

    def test_names_are_unique_and_anchored(self):
        names = [row["name"] for row in self.rows]
        self.assertEqual(len(names), len(set(names)))
        for row in self.rows:
            path_text, _, line_text = row["anchor"].rpartition(":")
            path = ROOT / path_text
            self.assertTrue(path.is_file(), row["anchor"])
            line = path.read_text(encoding="utf-8").splitlines()[int(line_text) - 1]
            self.assertIn("@mcp.tool", line, row["anchor"])

    def test_manifest_sentinel_is_identified(self):
        sentinels = [row for row in self.rows if row["kind"] == "sentinel"]
        self.assertEqual([row["name"] for row in sentinels], [SURFACE.SENTINEL_NAME])
        self.assertEqual(sentinels[0]["source_function"], "aden_verified_manifest")

    def test_artifact_and_coverage_are_current(self):
        _, problems = SURFACE.artifact_problems(ROOT)
        self.assertEqual(problems, [])
        coverage = json.loads((ROOT / "go_hive/docs/integration-coverage.json").read_text())
        surface = coverage["machine_check"]["surface"]
        self.assertEqual(coverage["status"], "surface_enumerated")
        self.assertEqual(coverage["matrix"][0]["coverage"], "surface_enumerated")
        self.assertEqual(surface["artifact"], SURFACE.ARTIFACT_REL.as_posix())
        self.assertEqual(surface["count"], len(self.rows))
        self.assertEqual(surface["anchors_ok"], len(self.rows))
        self.assertEqual(surface["missing_anchors"], 0)
        self.assertEqual(surface["duplicate_names"], 0)
        self.assertEqual(surface["digest"], self.payload["digest"])

    def test_check_cli_succeeds_and_reports_the_count(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--check"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"tools={len(self.rows)}", result.stdout)
        self.assertIn("missing_anchors=0", result.stdout)

    def test_scan_detects_missing_anchor_and_duplicate_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            tool_root = repo / "tools/src/aden_tools/tools"
            (tool_root / "a_tool").mkdir(parents=True)
            (tool_root / "b_tool").mkdir(parents=True)
            (tool_root / "a_tool/a.py").write_text(
                "class MCP:\n"
                "    def tool(self, *args, **kwargs):\n"
                "        return lambda fn: fn\n"
                "mcp = MCP()\n"
                "@mcp.tool(name='renamed_tool')\n"
                "def source_name():\n"
                "    pass\n"
                "@mcp.tool()\n"
                "def duplicate_tool():\n"
                "    pass\n"
                "@mcp.tool()\n"
                "class NotAFunction:\n"
                "    pass\n",
                encoding="utf-8",
            )
            (tool_root / "b_tool/b.py").write_text(
                "mcp = object()\n"
                "@mcp.tool()\n"
                "def duplicate_tool():\n"
                "    pass\n",
                encoding="utf-8",
            )
            data = SURFACE.collect(repo)
            self.assertEqual(data["counts"]["mcp_tool_definitions"], 3)
            self.assertEqual(data["checks"]["decorator_occurrences"], 4)
            self.assertEqual(len(data["checks"]["missing_anchors"]), 1)
            self.assertEqual(data["checks"]["duplicate_names"], ["duplicate_tool"])
            renamed = next(row for row in data["tools"] if row["name"] == "renamed_tool")
            self.assertEqual(renamed["source_function"], "source_name")

    def test_alignment_status_row_is_not_stale(self):
        text = (ROOT / "go_hive/docs/alignment-status-20261129.md").read_text(encoding="utf-8")
        self.assertIn("integration（866）", text)
        self.assertNotIn("| integration（866） | `tools/src/aden_tools` 未计算", text)


if __name__ == "__main__":
    unittest.main()
