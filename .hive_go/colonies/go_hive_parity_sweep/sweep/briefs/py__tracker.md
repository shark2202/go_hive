## tracker (Python 侧: 6 文件 / 1368 行)
Go 对应。parity 链接 36 条。

### 已声明的符号级对应: 共 36 条, 前 45
  decision_tracker.py::DecisionTracker  ->  internal/tracker/decision_tracker.go:11
  llm_debug_logger.py::log_llm_turn  ->  internal/agentloop/env_verbatim_test.go:130
  llm_debug_logger.py::log_llm_turn  ->  internal/agentloop/env_verbatim_test.go:200
  llm_debug_logger.py::(file-level)  ->  internal/agentloop/llm_debug_log.go:3
  runtime_log_store.py::(file-level)  ->  internal/runtimelogs/runtime_log_store.go:3
  runtime_log_store.py::RuntimeLogStore  ->  internal/runtimelogs/runtime_log_store.go:34
  runtime_log_store.py::RuntimeLogStore._get_run_dir  ->  internal/runtimelogs/runtime_log_store.go:62
  runtime_log_store.py::RuntimeLogStore.ensure_run_dir  ->  internal/runtimelogs/runtime_log_store.go:76
  runtime_log_store.py::RuntimeLogStore.ensure_session_run_dir  ->  internal/runtimelogs/runtime_log_store.go:83
  runtime_log_store.py::RuntimeLogStore.append_step  ->  internal/runtimelogs/runtime_log_store.go:90
  runtime_log_store.py::RuntimeLogStore.append_node_detail  ->  internal/runtimelogs/runtime_log_store.go:103
  runtime_log_store.py::RuntimeLogStore.read_node_details_sync  ->  internal/runtimelogs/runtime_log_store.go:117
  runtime_log_store.py::RuntimeLogStore.save_summary  ->  internal/runtimelogs/runtime_log_store.go:127
  runtime_log_store.py::RuntimeLogStore.load_summary  ->  internal/runtimelogs/runtime_log_store.go:149
  runtime_log_store.py::RuntimeLogStore.load_details  ->  internal/runtimelogs/runtime_log_store.go:166
  runtime_log_store.py::RuntimeLogStore.load_tool_logs  ->  internal/runtimelogs/runtime_log_store.go:185
  runtime_log_store.py::RuntimeLogStore.list_runs  ->  internal/runtimelogs/runtime_log_store.go:206
  runtime_log_store.py::_read_jsonl_as_models  ->  internal/runtimelogs/runtime_log_store.go:301
  runtime_log_store.py::_infer_started_at  ->  internal/runtimelogs/runtime_log_store.go:374
  runtime_log_schemas.py::NodeStepLog  ->  internal/runtimelogs/runtime_log_schemas_test.go:84
  runtime_log_schemas.py::NodeDetail  ->  internal/runtimelogs/runtime_log_schemas_test.go:133
  runtime_log_schemas.py::RunSummaryLog  ->  internal/runtimelogs/runtime_log_schemas_test.go:161
  runtime_log_schemas.py::(file-level)  ->  internal/runtimelogs/runtime_log_schemas.go:4
  runtime_log_schemas.py::ToolCallLog  ->  internal/runtimelogs/runtime_log_schemas.go:15
  runtime_log_schemas.py::NodeStepLog  ->  internal/runtimelogs/runtime_log_schemas.go:29
  runtime_log_schemas.py::NodeDetail  ->  internal/runtimelogs/runtime_log_schemas.go:52
  runtime_log_schemas.py::RunSummaryLog  ->  internal/runtimelogs/runtime_log_schemas.go:79
  runtime_log_schemas.py::RunDetailsLog  ->  internal/runtimelogs/runtime_log_schemas.go:100
  runtime_log_schemas.py::RunToolLogs  ->  internal/runtimelogs/runtime_log_schemas.go:108
  runtime_logger.py::(file-level)  ->  internal/runtimelogs/runtime_logger.go:5
  runtime_logger.py::RuntimeLogger  ->  internal/runtimelogs/runtime_logger.go:79
  runtime_logger.py::RuntimeLogger.start_run  ->  internal/runtimelogs/runtime_logger.go:111
  runtime_logger.py::RuntimeLogger.log_step  ->  internal/runtimelogs/runtime_logger.go:135
  runtime_logger.py::RuntimeLogger.log_node_complete  ->  internal/runtimelogs/runtime_logger.go:180
  runtime_logger.py::RuntimeLogger.ensure_node_logged  ->  internal/runtimelogs/runtime_logger.go:245
  runtime_logger.py::RuntimeLogger.end_run  ->  internal/runtimelogs/runtime_logger.go:276

### 无 parity 链接的符号: 共 36 个, 最值得核的前 30 个
  method ensure_session_run_dir:87
  method read_node_details_sync:105
  method decide_and_execute:312
  method append_node_detail:98
  method ensure_node_logged:237
  method log_node_complete:151
  method record_outcome:226
  method report_problem:272
  method quick_decision:372
  method ensure_run_dir:82
  method load_tool_logs:144
  method execution_id:70
  method save_summary:117
  method load_summary:127
  method load_details:132
  method current_run:144
  method append_step:91
  method start_run:75
  method list_runs:156
  method start_run:56
  method set_node:139
  method log_step:81
  method end_run:111
  method end_run:270
  method decide:150
  method _session_logs_dir:50
  def _serialize_tools:63
  method _legacy_run_dir:56
  def _llm_debug_dir:34
  method _scan_run_dirs:202
  其余: llm_debug_logger.py×3, runtime_log_store.py×3