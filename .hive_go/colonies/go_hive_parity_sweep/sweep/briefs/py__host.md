## host (Python 侧: 24 文件 / 13272 行)
Go 对应。parity 链接 280 条。

### 已声明的符号级对应: 共 280 条, 前 45
  colony_runtime.py::ColonyRuntime._apply_pipeline_results  ->  internal/pipeline/stage_mcp_registry.go:160
  colony_runtime.py::ColonyRuntime._apply_pipeline_results  ->  internal/pipeline/stage_mcp_registry_test.go:133
  colony_runtime.py::ColonyRuntime.start_overseer  ->  internal/host/overseer_inject_test.go:3
  colony_runtime.py::ColonyRuntime.start_overseer  ->  internal/host/overseer_inject_test.go:52
  colony_runtime.py::ColonyRuntime.start_overseer  ->  internal/host/host.go:184
  colony_runtime.py::ColonyRuntime.start_overseer  ->  internal/colony/overseer_runtime_loop_test.go:60
  colony_runtime.py::ColonyRuntime.watch_batch_timeouts  ->  internal/colony/queen_tools.go:9
  colony_runtime.py::ColonyRuntime.spawn_batch  ->  internal/colony/queen_tools.go:384
  colony_runtime.py::ColonyRuntime.watch_batch_timeouts  ->  internal/colony/queen_tools.go:631
  colony_runtime.py::_build_default_skills_config  ->  internal/colony/skills_surface_test.go:152
  colony_runtime.py::_build_default_skills_config  ->  internal/colony/skills_surface_test.go:258
  colony_runtime.py::ColonyRuntime.reload_skills  ->  internal/colony/skills_surface_test.go:288
  colony_runtime.py::_build_default_skills_config  ->  internal/colony/skills_surface_test.go:389
  colony_runtime.py::_build_default_skills_config  ->  internal/colony/skills_surface_test.go:462
  colony_runtime.py::ColonyRuntime.start_overseer  ->  internal/colony/skills_surface_test.go:558
  colony_runtime.py::ColonyRuntime._maybe_adapt_colony_budget  ->  internal/colony/adaptive_budget.go:3
  colony_runtime.py::ColonyRuntime._apply_adaptive_budget  ->  internal/colony/adaptive_budget.go:4
  colony_runtime.py::ColonyRuntime.get_stats  ->  internal/colony/adaptive_budget.go:11
  colony_runtime.py::ColonyRuntime._maybe_adapt_colony_budget  ->  internal/colony/adaptive_budget.go:55
  colony_runtime.py::ColonyRuntime._apply_adaptive_budget  ->  internal/colony/adaptive_budget.go:131
  colony_runtime.py::ColonyRuntime._maybe_adapt_colony_budget  ->  internal/colony/adaptive_budget.go:151
  colony_runtime.py::ColonyRuntime.start_overseer  ->  internal/colony/tool_liveness_test.go:94
  colony_runtime.py::ColonyRuntime.start_overseer  ->  internal/colony/colony_selfhost_test.go:99
  colony_runtime.py::ColonyRuntime.start_overseer  ->  internal/colony/colony_selfhost_test.go:170
  colony_runtime.py::ColonyRuntime._build_worker  ->  internal/colony/colony_selfhost_test.go:231
  colony_runtime.py::ColonyRuntime.resume_worker  ->  internal/colony/colony_selfhost_test.go:302
  colony_runtime.py::ColonyRuntime.resume_worker  ->  internal/colony/colony_selfhost_test.go:361
  colony_runtime.py::ColonyRuntime.start_overseer  ->  internal/colony/overseer_emitter.go:4
  colony_runtime.py::ColonyRuntime.wait_for_worker_reports  ->  internal/colony/report_telemetry_parity_test.go:115
  colony_runtime.py::_tail_last_assistant_message  ->  internal/colony/report_telemetry_parity_test.go:153
  colony_runtime.py::ColonyRuntime.resume_worker  ->  internal/colony/report_telemetry_parity_test.go:183
  colony_runtime.py::ColonyRuntime._make_runtime_adapter  ->  internal/colony/decision_runtime.go:11
  colony_runtime.py::ColonyRuntime._build_worker  ->  internal/colony/decision_runtime.go:88
  colony_runtime.py::ColonyRuntime._build_worker  ->  internal/colony/decision_runtime.go:101
  colony_runtime.py::ColonyRuntime.spawn  ->  internal/colony/worker_surface_test.go:290
  colony_runtime.py::ColonyRuntime.resume_worker  ->  internal/colony/worker_state_test.go:93
  colony_runtime.py::ColonyRuntime.resume_worker  ->  internal/colony/worker_state_test.go:173
  colony_runtime.py::(file-level)  ->  internal/colony/runtime.go:3
  colony_runtime.py::ColonyRuntime.wait_for_worker_reports  ->  internal/colony/runtime.go:31
  colony_runtime.py::(file-level)  ->  internal/colony/runtime.go:34
  colony_runtime.py::ColonyRuntime.spawn_batch  ->  internal/colony/runtime.go:76
  colony_runtime.py::ColonyRuntime  ->  internal/colony/runtime.go:122
  colony_runtime.py::ColonyRuntime._queen_id  ->  internal/colony/runtime.go:151
  colony_runtime.py::ColonyRuntime.goal  ->  internal/colony/runtime.go:359
  colony_runtime.py::ColonyRuntime.get_stats  ->  internal/colony/runtime.go:380

### 无 parity 链接的符号: 共 401 个, 最值得核的前 30 个
  method emit_colony_suggestion_requested:1499
  def collect_resolved_request_seqs:2244
  def ensure_all_colony_tracker_dbs:443
  class ExecutionAlreadyRunningError:37
  method emit_client_input_requested:1405
  method emit_client_input_committed:1470
  method emit_constraint_violation:1047
  method emit_node_internal_output:1561
  method emit_stream_ttft_exceeded:1685
  method emit_escalation_requested:1942
  method emit_execution_completed:960
  method emit_node_loop_iteration:1111
  method emit_node_loop_completed:1133
  method emit_llm_reasoning_delta:1173
  method emit_tool_call_completed:1325
  method emit_client_output_delta:1353
  def compute_session_snapshot:2103
  method get_worker_registration:1402
  method unsubscribe_from_events:1781
  method wait_for_worker_reports:2114
  method unsubscribe_from_events:2818
  method set_worker_log_resolver:499
  method emit_node_input_blocked:1615
  method emit_loop_state_changed:1729
  def is_fanout_worker_stream:79
  def install_change_triggers:146
  method unregister_entry_point:311
  method get_graph_registration:1458
  method cancel_all_tasks_async:1480
  method get_timer_next_fire_in:1698
  其余: agent_host.py×50, colony_binding.py×5, colony_db.py×4, colony_metadata.py×1, colony_runtime.py×83, colony_tools_config.py×5, event_bus.py×44, event_log.py×7, events_policy.py×2, execution_manager.py×34, isolation.py×1, outcome_aggregator.py×5, runner.py×24, runtime_resources.py×11, shared_state.py×8, stream_runtime.py×21, tracker_db.py×23, triggers.py×7, webhook_server.py×7, worker.py×23, worker_profiles.py×6