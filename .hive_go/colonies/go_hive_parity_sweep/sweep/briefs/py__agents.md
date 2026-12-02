## agents (Python 侧: 23 文件 / 7230 行)
Go 对应。parity 链接 204 条。

### 已声明的符号级对应: 共 204 条, 前 45
  queen_tools_defaults.py::_CATEGORY_ADDITIONS  ->  internal/tools/category_additions_test.go:12
  queen_tools_defaults.py::_parse_version  ->  internal/tools/category_additions_test.go:41
  queen_tools_defaults.py::_category_fully_resolvable  ->  internal/tools/category_additions_test.go:76
  queen_tools_defaults.py::infer_category_additions  ->  internal/tools/category_additions_test.go:96
  queen_tools_defaults.py::infer_category_additions  ->  internal/tools/category_additions_test.go:126
  queen_tools_defaults.py::grant_role_default_additions  ->  internal/tools/category_additions_test.go:143
  queen_tools_defaults.py::_parse_version  ->  internal/tools/category_additions_test.go:182
  queen_tools_defaults.py::_CATEGORY_ADDITIONS  ->  internal/tools/category_additions.go:5
  queen_tools_defaults.py::_parse_version  ->  internal/tools/category_additions.go:6
  queen_tools_defaults.py::_category_fully_resolvable  ->  internal/tools/category_additions.go:7
  queen_tools_defaults.py::infer_category_additions  ->  internal/tools/category_additions.go:8
  queen_tools_defaults.py::grant_role_default_additions  ->  internal/tools/category_additions.go:9
  queen_tools_defaults.py::always_enabled_tool_names  ->  internal/server/chat_runtime.go:140
  queen_tools_defaults.py::configured_worker_always_enabled_categories  ->  internal/server/config_slots.go:497
  queen_tools_defaults.py::worker_always_enabled_tool_names  ->  internal/server/config_slots.go:526
  queen_tools_defaults.py::(file-level)  ->  internal/server/routes_queens_tools.go:5
  queen_tools_defaults.py::infer_category_additions  ->  internal/server/routes_queens_tools_test.go:450
  queen_tools_defaults.py::always_enabled_tool_names  ->  internal/server/chat_tool_tiers_lazy_test.go:15
  queen_tools_defaults.py::always_enabled_tool_names  ->  internal/cli/tool_surface_flat_test.go:468
  queen_tools_defaults.py::resolve_queen_default_tools  ->  internal/cli/tool_surface_manifest_test.go:11
  queen_tools_defaults.py::resolve_queen_default_tools  ->  internal/cli/tool_surface_manifest_test.go:53
  queen_tools_defaults.py::resolve_queen_default_tools  ->  internal/cli/tool_surface_manifest_test.go:143
  queen_tools_defaults.py::always_enabled_tool_names  ->  internal/cli/tool_surface_flat.go:62
  queen_tools_defaults.py::CREDENTIAL_SPECS  ->  internal/credentials/provider_map_test.go:10
  recall_selector.py::_format_relative_age  ->  internal/memory/recall.go:133
  recall_selector.py::build_scoped_recall_blocks  ->  internal/memory/recall.go:214
  recall_selector.py::memory_index  ->  internal/memory/notes.go:33
  recall_selector.py::build_scoped_recall_blocks  ->  internal/memory/memory_test.go:411
  recall_selector.py::memory_index  ->  internal/memory/notes_test.go:46
  recall_selector.py::build_scoped_recall_blocks  ->  internal/server/chat_reminders.go:156
  reflection_agent.py::_build_unified_short_reflect_system,  ->  internal/memory/reflection_test.go:760
  reflection_agent.py::reflect_on_messages  ->  internal/memory/reflection_test.go:1007
  reflection_agent.py::_build_unified_short_reflect_system,  ->  internal/memory/reflection_test.go:1073
  reflection_agent.py::_REFLECTION_TOOLS  ->  internal/memory/reflection_tools_contract_test.go:11
  reflection_agent.py::_REFLECTION_TOOLS  ->  internal/memory/reflection_tools_contract_test.go:45
  reflection_agent.py::_execute_tool  ->  internal/memory/reflection.go:249
  reflection_agent.py::reflect_on_messages  ->  internal/memory/reflection.go:488
  reflection_agent.py::subscribe_reflection_triggers  ->  internal/memory/reflection.go:977
  reflection_agent.py::_on_compaction  ->  internal/memory/reflection_compaction_test.go:10
  reflection_agent.py::_on_compaction  ->  internal/memory/reflection_compaction_test.go:33
  reflection_agent.py::_on_compaction  ->  internal/memory/reflection_compaction_test.go:52
  reflection_agent.py::subscribe_reflection_triggers  ->  internal/server/chat_context_compacted.go:30
  reflection_agent.py::_on_compaction  ->  internal/server/chat_context_compacted.go:90
  reflection_agent.py::subscribe_reflection_triggers  ->  internal/server/chat_runtime.go:1061
  reflection_agent.py::_on_compaction  ->  internal/server/context_compacted_wiring_test.go:125

### 无 parity 链接的符号: 共 148 个, 最值得核的前 30 个
  def test_always_enabled_tiers_ship_their_redeemers:56
  def test_terminal_exec_is_dispatched_in_background:76
  def test_emitter_categories_ship_their_redeemers:42
  def configured_always_enabled_categories:384
  def parse_global_memory_category:90
  def run_unified_short_reflection:666
  def run_unified_long_reflection:831
  def run_queen_short_reflection:648
  def delete_queen_tools_config:150
  def update_queen_tools_config:297
  def allocate_memory_filename:182
  def default_profile_persona:146
  def select_queen_and_colony:826
  def format_recall_injection:190
  def run_shutdown_reflection:861
  def format_memory_manifest:214
  class ColonySessionSelection:42
  def resolve_category_tools:316
  def list_framework_agents:8
  def build_memory_document:198
  def ensure_default_queens:105
  def queen_role_categories:307
  def finalize_queen_prompt:18
  def run_short_reflection:630
  def slugify_memory_name:176
  def list_removed_queens:201
  def tools_config_exists:140
  def list_category_names:302
  def run_long_reflection:789
  def session_started_at:93
  其余: config.py×3, conftest.py×2, discovery.py×3, memory_log.py×4, queen_memory_v2.py×4, queen_profiles.py×21, queen_tools_config.py×5, queen_tools_defaults.py×3, recall_selector.py×1, reflection_agent.py×13, soul.py×26, soul_probes.py×2, soul_reflection.py×14, test_deferred_handle_redeemers.py×1, timeline.py×15, tools_ga_migration.py×1