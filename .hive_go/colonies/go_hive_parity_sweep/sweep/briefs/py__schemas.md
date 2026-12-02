## schemas (Python 侧: 7 文件 / 1281 行)
Go 对应。parity 链接 11 条。

### 已声明的符号级对应: 共 11 条, 前 45
  types.py::(file-level)  ->  internal/schemas/parity_test.go:10
  goal.py::SuccessCriterion  ->  internal/schemas/goal_test.go:25
  goal.py::SuccessCriterion  ->  internal/schemas/goal_test.go:80
  goal.py::Goal/SuccessCriterion/Constraint  ->  internal/schemas/goal_test.go:111
  goal.py::(file-level)  ->  internal/schemas/goal_test.go:169
  goal.py::Goal.to_prompt_context  ->  internal/schemas/goal_test.go:203
  goal.py::SuccessCriterion  ->  internal/schemas/goal.go:53
  goal.py::Goal  ->  hive/goal.go:9
  goal.py::GoalStatus  ->  hive/goal.go:14
  goal.py::SuccessCriterion  ->  hive/goal.go:28
  goal.py::Constraint  ->  hive/goal.go:33

### 无 parity 链接的符号: 共 58 个, 最值得核的前 30 个
  method is_resumable_from_checkpoint:192
  method get_latest_clean_checkpoint:179
  method get_checkpoint_summary:160
  method get_clean_checkpoints:175
  method from_execution_result:199
  method to_session_state_dict:306
  method summary_for_builder:173
  class DecisionEvaluation:80
  class CheckpointSummary:106
  method was_good_decision:167
  method to_prompt_context:88
  class SessionTimestamps:29
  class ToolAccessConfig:18
  class EntryPointConfig:103
  method from_checkpoint:125
  class CheckpointIndex:138
  class SessionProgress:40
  method from_legacy_run:262
  class MetadataConfig:125
  method add_checkpoint:153
  method filter_by_type:167
  method filter_by_node:171
  method was_successful:161
  method record_outcome:120
  class SessionMetrics:72
  method chosen_option:152
  class SessionStatus:19
  class SessionResult:62
  class MCPServerRef:118
  class DecisionType:19
  其余: agent_config.py×5, checkpoint.py×2, decision.py×3, goal.py×1, run.py×12, session_state.py×5