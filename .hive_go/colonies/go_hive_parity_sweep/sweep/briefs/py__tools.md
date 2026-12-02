## tools (Python 侧: 12 文件 / 7213 行)
Go 对应。parity 链接 170 条。

### 已声明的符号级对应: 共 170 条, 前 45
  playbook_tools.py::_fast_result_grace  ->  internal/playbook/grace.go:3
  playbook_tools.py::register_playbook_tools  ->  internal/colony/playbook_tools.go:92
  playbook_tools.py::register_playbook_tools  ->  internal/colony/playbook_tools.go:136
  playbook_tools.py::run_playbook  ->  internal/colony/playbook_tools.go:788
  playbook_tools.py::stop_playbook  ->  internal/colony/playbook_control_test.go:52
  playbook_tools.py::stop_playbook  ->  internal/colony/playbook_control_test.go:85
  playbook_tools.py::stop_playbooks_for_colony  ->  internal/colony/playbook_control_test.go:238
  playbook_tools.py::run_playbook  ->  internal/colony/playbook_verbatim_test.go:58
  playbook_tools.py::_zero_dispatch_hint  ->  internal/colony/playbook_verbatim_test.go:82
  playbook_tools.py::run_playbook  ->  internal/colony/playbook_verbatim_test.go:101
  playbook_tools.py::run_playbook  ->  internal/colony/playbook_verbatim_test.go:122
  playbook_tools.py::run_playbook  ->  internal/colony/playbook_verbatim_test.go:145
  playbook_tools.py::_record_run  ->  internal/colony/playbook_verbatim_test.go:179
  playbook_tools.py::register_playbook_tools  ->  internal/colony/playbook_verbatim_test.go:389
  playbook_tools.py::register_playbook_tools  ->  internal/colony/playbook_verbatim_test.go:419
  playbook_tools.py::register_playbook_tools  ->  internal/colony/playbook_verbatim_test.go:484
  playbook_tools.py::register_playbook_tools  ->  internal/colony/playbook_verbatim_test.go:579
  playbook_tools.py::_fast_result_grace  ->  internal/colony/playbook_grace_test.go:53
  playbook_tools.py::_fast_result_grace  ->  internal/colony/playbook_grace_test.go:93
  playbook_tools.py::_notify_complete  ->  internal/colony/playbook_grace_test.go:112
  playbook_tools.py::_notify_complete  ->  internal/colony/playbook_grace_test.go:159
  playbook_tools.py::run_playbook  ->  internal/colony/playbook_worker_seq_test.go:16
  playbook_tools.py::_notify_complete  ->  internal/colony/playbook_notify.go:5
  playbook_tools.py::register_playbook_tools  ->  internal/colony/playbook_tools_test.go:143
  playbook_tools.py::register_playbook_tools  ->  internal/cli/tool_residual_contract_test.go:119
  playbook_tools.py::run_playbook  ->  hive/playbook.go:17
  playbook_tools.py::(file-level)  ->  hive/playbook.go:31
  playbook_tools.py::_saved_playbook_names  ->  hive/playbook.go:43
  playbook_tools.py::_sanitize_name  ->  hive/playbook.go:50
  playbook_tools.py::run_playbook  ->  hive/colony_test.go:72
  queen_lifecycle_tools.py::run_worker  ->  internal/colony/queen_tools.go:7
  queen_lifecycle_tools.py::_run_parallel_tool  ->  internal/colony/queen_tools.go:82
  queen_lifecycle_tools.py::run_worker  ->  internal/colony/queen_tools.go:382
  queen_lifecycle_tools.py::_compute_hard_timeout  ->  internal/colony/queen_tools.go:443
  queen_lifecycle_tools.py::run_worker  ->  internal/colony/colony_selfhost_test.go:131
  queen_lifecycle_tools.py::run_worker  ->  internal/colony/report_telemetry_parity_test.go:236
  queen_lifecycle_tools.py::run_worker  ->  internal/colony/runtime.go:1154
  queen_lifecycle_tools.py::run_worker  ->  internal/colony/batch_ids.go:12
  queen_lifecycle_tools.py::run_worker  ->  internal/colony/tracker.go:17
  queen_lifecycle_tools.py::run_worker  ->  internal/colony/overseer_tools.go:14
  queen_lifecycle_tools.py::QueenPhaseState.render_recall_block  ->  internal/server/chat_runtime_recall.go:67
  queen_lifecycle_tools.py::QueenPhaseState.get_static_prompt  ->  internal/server/chat_queen_prompt_test.go:56
  queen_lifecycle_tools.py::QueenPhaseState.get_static_prompt  ->  internal/server/chat_queen_prompt_test.go:124
  queen_lifecycle_tools.py::QueenPhaseState.get_static_prompt  ->  internal/server/chat_runtime_turn_boundary.go:58
  queen_lifecycle_tools.py::QueenPhaseState.get_static_prompt  ->  internal/server/chat_identity_rebase_test.go:11

### 无 parity 链接的符号: 共 93 个, 最值得核的前 30 个
  method unregistered_allowlisted_names:332
  method unregistered_allowlisted_names:202
  method rebuild_independent_filter:264
  method promote_searched_tools:356
  method promote_searched_tools:219
  method render_skills_catalog:385
  method switch_to_independent:525
  method restore_loaded_tools:374
  method persist_loaded_tools:512
  method restore_loaded_tools:236
  method persist_loaded_tools:240
  method load_persisted_tools:260
  def build_browser_tools:83
  def build_harness_group:359
  method render_recall_block:447
  def build_harness_tool:160
  method get_current_prompt:466
  method get_current_tools:313
  method get_static_prompt:402
  method persist_crm_setup:516
  method get_current_tools:186
  method switch_to_colony:212
  method passes_allowlist:145
  method searchable_names:198
  class QueenToolContext:18
  method tool_inventory:347
  method tool_inventory:208
  method persist_phase:508
  class HarnessTool:55
  method get_runtime:27
  其余: browser_tools.py×2, context.py×1, harness_tools.py×13, playbook_tools.py×10, queen_lifecycle_tools.py×11, tool_tiers.py×5, tracker_tools.py×21