## agent_loop (Python 侧: 32 文件 / 17690 行)
Go 对应。parity 链接 880 条。

### 已声明的符号级对应: 共 880 条, 前 45
  credential_tool.py::render_help  ->  internal/tools/credentials_tool_test.go:14
  credential_tool.py::add_attachment  ->  internal/tools/credentials_tool_test.go:35
  credential_tool.py::retired_action_message  ->  internal/tools/credentials_tool_test.go:97
  credential_tool.py::validate_collect_input  ->  internal/tools/credentials_tool_test.go:120
  credential_tool.py::add_attachment  ->  internal/tools/credentials_tool_test.go:182
  credential_tool.py::attachment_matches  ->  internal/tools/credentials_tool_test.go:222
  credential_tool.py::(file-level)  ->  internal/tools/credentials_tool.go:20
  credential_tool.py::retired_action_message  ->  internal/tools/credentials_tool.go:85
  credential_tool.py::add_attachment  ->  internal/tools/credentials_tool.go:271
  credential_tool.py::remove_attachment  ->  internal/tools/credentials_tool.go:304
  credential_tool.py::attachment_matches  ->  internal/tools/credentials_tool.go:335
  credential_tool.py::validate_collect_input  ->  internal/tools/credentials_tool.go:390
  credential_tool.py::_default_fields_for  ->  internal/tools/credentials_tool.go:492
  credential_tool.py::validate_collect_input  ->  internal/server/chat_credential_park_test.go:50
  credential_tool.py::validate_collect_input  ->  internal/server/chat_credential_park_test.go:107
  credential_tool.py::validate_collect_input  ->  internal/server/chat_credential_park_test.go:175
  credential_tool.py::(file-level)  ->  internal/server/chat_credentials_tool.go:15
  credential_tool.py::validate_collect_input  ->  internal/server/chat_overseer_credential_park_test.go:9
  credential_tool.py::validate_collect_input  ->  internal/server/chat_overseer_credential_park_test.go:72
  credential_tool.py::validate_collect_input  ->  internal/server/chat_credential_park.go:19
  credential_tool.py::validate_collect_input  ->  internal/server/chat_credential_park.go:143
  credential_tool.py::_sanitize_fields  ->  internal/server/chat_credential_park.go:144
  credential_tool.py::validate_collect_input  ->  internal/server/chat_colony_bridge.go:260
  tool_result_handler.py::(file-level)  ->  internal/tools/execute.go:41
  tool_result_handler.py::(file-level)  ->  internal/tools/execute.go:288
  tool_result_handler.py::(file-level)  ->  internal/tools/execute.go:310
  tool_result_handler.py::(file-level)  ->  internal/colony/tool_liveness_test.go:12
  tool_result_handler.py::(file-level)  ->  internal/colony/runtime.go:1192
  tool_result_handler.py::(file-level)  ->  internal/server/chat_tool_liveness_test.go:12
  tool_result_handler.py::(file-level)  ->  internal/server/chat_runtime.go:643
  tool_result_handler.py::(file-level)  ->  internal/cli/tool_liveness_test.go:12
  tool_result_handler.py::(file-level)  ->  internal/agentloop/loop_executor.go:86
  tool_result_handler.py::is_transient_error  ->  internal/agentloop/judge_j2_parity_test.go:242
  tool_result_handler.py::build_json_preview  ->  internal/agentloop/tool_result_json_test.go:36
  tool_result_handler.py::build_json_preview  ->  internal/agentloop/tool_result_json_test.go:60
  tool_result_handler.py::truncate_tool_result  ->  internal/agentloop/tool_result_spillover_test.go:62
  tool_result_handler.py::(file-level)  ->  internal/agentloop/loop.go:176
  tool_result_handler.py::is_transient_error  ->  internal/agentloop/judge.go:371
  tool_result_handler.py::is_transient_error  ->  internal/agentloop/judge.go:394
  tool_result_handler.py::restore_spill_counter  ->  internal/agentloop/tool_result_spillover.go:50
  tool_result_handler.py::extract_json_metadata  ->  internal/agentloop/tool_result_spillover.go:79
  tool_result_handler.py::build_json_preview  ->  internal/agentloop/tool_result_spillover.go:198
  tool_result_handler.py::truncate_tool_result  ->  internal/agentloop/tool_result_spillover.go:313
  agent_loop.py::_run_turn_loop  ->  internal/llm/provider.go:67
  agent_loop.py::(file-level)  ->  internal/llm/stream_errors.go:26

### 无 parity 链接的符号: 共 283 个, 最值得核的前 30 个
  def test_a_silent_energizing_source_does_not_wake_the_loop:61
  def test_one_energizing_source_carries_the_whole_block:51
  def test_default_source_does_not_wake_the_loop:39
  def test_fire_still_returns_just_the_block:68
  def build_system_prompt_parts_for_context:213
  def test_energizing_source_wakes_the_loop:46
  def build_structured_output_instruction:356
  def build_system_prompt_dynamic_suffix:154
  def deprecated_client_facing_warning:104
  def warn_if_deprecated_client_facing:114
  def build_system_prompt_for_context:197
  method conversation_chars_and_images:1190
  class SearchableToolsReminderSource:64
  method system_prompt_dynamic_suffix:563
  method checkpoint_partial_assistant:1703
  class SkillsCatalogReminderSource:153
  def format_messages_for_summary:733
  def build_llm_compaction_prompt:751
  def build_report_to_parent_tool:380
  def build_system_prompt_static:125
  def strip_images_from_messages:519
  def is_context_too_large_error:64
  method apply_lifetime_budget_cap:3656
  class ColonyParallelNudgeSource:83
  def extract_tool_call_history:325
  def build_collect_result_tool:191
  def build_suggest_colony_tool:234
  method find_completed_tool_call:780
  method supports_direct_user_io:100
  method supports_direct_user_io:328
  其余: active_workers_reminder.py×4, agent_loop.py×45, colony_parallel_nudge.py×7, colony_worker_snapshot_reminder.py×4, compaction.py×9, conversation.py×57, credential_tool.py×5, cursor_persistence.py×2, event_publishing.py×4, idle_nudge.py×11, judge_pipeline.py×2, memory_reminders.py×6, past_conversations_reminder.py×3, prompting.py×5, reminders.py×31, sentinel_tool.py×1, stream_stall.py×4, synthetic_tools.py×2, test_reminder_energize.py×4, tool_input_coercer.py×11, tool_result_handler.py×2, tool_skill_reminders.py×7, tracker_snapshot_reminder.py×9, turn_context_reminder.py×3, types.py×15