## orchestrator (Python 侧: 13 文件 / 5751 行)
Go 对应。parity 链接 12 条。

### 已声明的符号级对应: 共 12 条, 前 45
  prompting.py::build_accounts_prompt  ->  internal/pipeline/stage_credential_resolver_test.go:14
  prompting.py::build_accounts_prompt  ->  internal/pipeline/stage_credential_resolver_test.go:43
  prompting.py::build_accounts_prompt  ->  internal/pipeline/stage_credential_resolver_test.go:61
  prompting.py::build_accounts_prompt  ->  internal/pipeline/accounts_prompt.go:16
  prompting.py::build_accounts_prompt  ->  internal/pipeline/accounts_prompt.go:34
  prompting.py::build_credentials_summary  ->  internal/server/chat_queen_prompt_test.go:186
  prompting.py::build_credentials_summary  ->  internal/queen/static_prompt.go:141
  prompting.py::build_credentials_summary  ->  internal/queen/static_prompt_test.go:176
  files.py::FILES_MCP_SERVER_NAME  ->  internal/pipeline/stage_mcp_registry.go:17
  context.py::_resolve_available_tools  ->  internal/colony/worker_tool_selection.go:24
  orchestrator.py::execute  ->  internal/server/chat_runtime.go:775
  orchestrator.py::execute  ->  internal/server/chat_runtime_logs.go:8

### 无 parity 链接的符号: 共 153 个, 最值得核的前 30 个
  def build_system_prompt_parts_for_node_context:369
  def build_node_context_from_graph_context:282
  def build_system_prompt_for_node_context:352
  def build_prompt_spec_from_node_context:215
  def build_system_prompt_dynamic_suffix:306
  def deprecated_client_facing_warning:206
  def warn_if_deprecated_client_facing:217
  method should_checkpoint_node_complete:39
  method should_checkpoint_node_start:35
  def build_node_accounts_prompt:112
  def build_system_prompt_static:263
  def evaluate_phase_completion:33
  method validate_no_hallucination:138
  method should_prune_checkpoints:43
  def build_transition_message:425
  method supports_direct_user_io:201
  method supports_direct_user_io:562
  class ParallelExecutionConfig:100
  def stamp_prompt_datetime:62
  method detect_fan_out_nodes:415
  class DataBufferWriteError:224
  def build_binding_prompt:80
  method validate_output_keys:98
  def build_scoped_buffer:87
  method detect_fan_in_nodes:434
  method is_degraded_success:81
  def build_system_prompt:332
  def build_node_context:189
  method get_outgoing_edges:406
  method get_incoming_edges:411
  其余: checkpoint_config.py×1, context.py×2, conversation_judge.py×4, edge.py×11, goal.py×6, node.py×21, node_worker.py×27, orchestrator.py×19, prompting.py×3, safe_eval.py×23, validator.py×6