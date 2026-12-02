"""env_residual_verify.py 的单元测试。

每条 P0 残余的登记前提都必须在当前树上成立；这里另外用最小化副本做反向
样本，证明“前提失效 → 门禁失败”不是空话（DEAD 常量获得消费方、profile
丢掉 max_iterations、逐站点默认值被统一、参考表达式被 try/except 包住）。
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import env_config_contract_data as data  # noqa: E402
import env_residual_verify as rv  # noqa: E402

REPO = Path(__file__).resolve().parents[3]

# The Go-side contract scan includes go_hive/scripts and counts every
# "HIVE_*" literal, including test fixtures. Assemble the names so this file's
# mutation samples do not show up as tool-dev mentions in env-vars.json.
BRIDGE_ENV = "HIVE_" + "BRIDGE_PORT"
DESKTOP_ENV = "HIVE_" + "DESKTOP_MODE"
RECALL_ENV = "HIVE_" + "PAST_RECALL_TIMEOUT"

DESKTOP_FILES = [
    "core/framework/config.py",
    "core/framework/credentials/key_storage.py",
    "go_hive/go-hive/internal/credentials/keys.go",
]

MAX_ITER_FILES = [
    "core/framework/agents/queen/agent.py",
    "core/framework/server/queen_orchestrator.py",
]

BRIDGE_FILES = [
    "core/framework/server/app.py",
    "core/framework/host/worker.py",
    "core/framework/tools/queen_lifecycle_tools.py",
    "tools/src/gcu/bridge_host.py",
    "tools/src/gcu/server.py",
    "go_hive/go-hive/internal/colony/browser_profile.go",
    "go_hive/go-hive/internal/server/queen_lifecycle_workers.go",
    "go_hive/go-hive/internal/server/routesapp/routes_app_extra.go",
    "go_hive/go-hive/internal/server/routesbrowser/routes_browser_panel.go",
]

RECALL_FILES = [
    "core/framework/agent_loop/past_conversations_reminder.py",
    "go_hive/go-hive/internal/agentloop/past_conversations_reminder.go",
    "go_hive/go-hive/internal/memory/past_conversations.go",
]

RESIDUALS = {entry["name"]: entry for entry in data.ENV_RESIDUALS}


def residual(name: str) -> dict:
    """Look a residual up by its suffix, keeping the test free of HIVE_ literals."""
    return RESIDUALS["HIVE_" + name]


def make_root(tmp: str, rels: list[str]) -> Path:
    root = Path(tmp) / "repo"
    for rel in rels:
        destination = root / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / rel, destination)
    return root


def rewrite(path: Path, old: str, new: str, count: int = 1) -> None:
    text = path.read_text(encoding="utf-8")
    if text.count(old) < count:
        raise AssertionError(f"{path} does not contain {old!r} {count} time(s)")
    path.write_text(text.replace(old, new, count), encoding="utf-8")


class RegisteredClaimsTest(unittest.TestCase):
    def test_every_registered_residual_holds_on_the_repo(self):
        for name, entry in RESIDUALS.items():
            with self.subTest(name=name):
                self.assertEqual([], rv.verify(REPO, entry))

    def test_unknown_kind_is_rejected(self):
        entry = dict(residual("DESKTOP_MODE"))
        entry["kind"] = "made_up"
        self.assertTrue(rv.verify(REPO, entry))


class DesktopModeTest(unittest.TestCase):
    def test_new_production_consumer_breaks_the_dead_constant_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp, DESKTOP_FILES)
            config = root / "core/framework/config.py"
            config.write_text(
                config.read_text(encoding="utf-8") + "\nif DESKTOP_MODE:\n    pass\n",
                encoding="utf-8",
            )
            problems = rv.verify(root, residual("DESKTOP_MODE"))
        self.assertTrue(any("production reference" in problem for problem in problems), problems)

    def test_changed_live_gate_breaks_the_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp, DESKTOP_FILES)
            rewrite(
                root / "core/framework/credentials/key_storage.py",
                f'os.environ.get("{DESKTOP_ENV}") == "1"',
                f'os.environ.get("{DESKTOP_ENV}") == "true"',
            )
            problems = rv.verify(root, residual("DESKTOP_MODE"))
        self.assertTrue(any("live gate" in problem for problem in problems), problems)


class MaxIterTest(unittest.TestCase):
    def test_profile_without_max_iterations_breaks_the_shadowing_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp, MAX_ITER_FILES)
            rewrite(
                root / "core/framework/agents/queen/agent.py",
                'queen_colony_loop_config = {\n    "max_iterations": 999_999,',
                "queen_colony_loop_config = {",
            )
            problems = rv.verify(root, residual("MAX_ITER"))
        self.assertTrue(any("max_iterations" in problem for problem in problems), problems)

    def test_mutating_the_merged_profile_breaks_the_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp, MAX_ITER_FILES)
            rewrite(
                root / "core/framework/server/queen_orchestrator.py",
                '    _queen_loop_config = {**(_colony_loop_config if effective_phase == "colony" else _base_loop_config)}',
                '    _queen_loop_config = {**(_colony_loop_config if effective_phase == "colony" else _base_loop_config)}\n'
                '    _queen_loop_config.pop("max_iterations", None)',
            )
            problems = rv.verify(root, residual("MAX_ITER"))
        self.assertTrue(any("mutated after the copy" in problem for problem in problems), problems)


class BridgePortTest(unittest.TestCase):
    def test_unified_python_default_breaks_the_per_site_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp, BRIDGE_FILES)
            rewrite(
                root / "core/framework/server/app.py",
                f'bridge_port = int(os.environ.get("{BRIDGE_ENV}", "9229"))',
                f'bridge_port = int(os.environ.get("{BRIDGE_ENV}", "14829"))',
            )
            problems = rv.verify(root, residual("BRIDGE_PORT"))
        self.assertTrue(any("default set" in problem or "defaults" in problem for problem in problems), problems)

    def test_new_python_read_site_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp, BRIDGE_FILES)
            extra = root / "core/framework/server/extra_bridge.py"
            extra.write_text(
                f'import os\n\nport = int(os.environ.get("{BRIDGE_ENV}", "9229"))\n',
                encoding="utf-8",
            )
            problems = rv.verify(root, residual("BRIDGE_PORT"))
        self.assertTrue(any("new Python" in problem for problem in problems), problems)

    def test_changed_go_default_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp, BRIDGE_FILES)
            rewrite(
                root / "go_hive/go-hive/internal/colony/browser_profile.go",
                "defaultBrowserBridgePort = 14829",
                "defaultBrowserBridgePort = 9229",
            )
            problems = rv.verify(root, residual("BRIDGE_PORT"))
        self.assertTrue(any("defaults" in problem or "default" in problem for problem in problems), problems)


class RecallTimeoutTest(unittest.TestCase):
    def test_changed_default_breaks_the_reference_expression(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp, RECALL_FILES)
            rewrite(
                root / "core/framework/agent_loop/past_conversations_reminder.py",
                f'float(os.environ.get("{RECALL_ENV}", "3"))',
                f'float(os.environ.get("{RECALL_ENV}", "5"))',
            )
            problems = rv.verify(root, residual("PAST_RECALL_TIMEOUT"))
        self.assertTrue(any("expression changed" in problem for problem in problems), problems)

    def test_wrapped_read_breaks_the_import_time_crash_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp, RECALL_FILES)
            rewrite(
                root / "core/framework/agent_loop/past_conversations_reminder.py",
                f'RECALL_TIMEOUT_S = float(os.environ.get("{RECALL_ENV}", "3"))',
                f'try:\n    RECALL_TIMEOUT_S = float(os.environ.get("{RECALL_ENV}", "3"))\n'
                "except ValueError:\n    RECALL_TIMEOUT_S = 3.0",
            )
            problems = rv.verify(root, residual("PAST_RECALL_TIMEOUT"))
        self.assertTrue(any("module-level" in problem for problem in problems), problems)


if __name__ == "__main__":
    unittest.main()
