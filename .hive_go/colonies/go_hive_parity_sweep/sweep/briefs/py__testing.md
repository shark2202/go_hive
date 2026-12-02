## testing (Python 侧: 9 文件 / 1677 行)
Go 对应。parity 链接 10 条。

### 已声明的符号级对应: 共 10 条, 前 45
  llm_judge.py::LLMJudge.evaluate  ->  internal/llmjudge/prompt_parity_golden_test.go:32
  llm_judge.py::LLMJudge.evaluate  ->  internal/llmjudge/prompt_parity_golden_test.go:51
  llm_judge.py::LLMJudge  ->  internal/llmjudge/judge.go:3
  llm_judge.py::LLMJudge.__init__  ->  internal/llmjudge/judge.go:37
  llm_judge.py::LLMJudge._get_client  ->  internal/llmjudge/judge.go:44
  llm_judge.py::LLMJudge._get_fallback_provider  ->  internal/llmjudge/judge.go:65
  llm_judge.py::LLMJudge.evaluate  ->  internal/llmjudge/judge.go:110
  llm_judge.py::LLMJudge._parse_json_result  ->  internal/llmjudge/judge.go:159
  llm_judge.py::LLMJudge.evaluate  ->  internal/agentloop/llm_judge.go:21
  llm_judge.py::LLMJudge.evaluate  ->  internal/agentloop/llm_judge.go:66

### 无 parity 链接的符号: 共 73 个, 最值得核的前 30 个
  method get_tests_by_approval_status:141
  method categorize_with_confidence:122
  method get_results_by_category:133
  method get_iteration_guidance:199
  method get_tests_by_criteria:149
  def interactive_approval:24
  class BatchApprovalRequest:84
  class BatchApprovalResult:102
  method get_failure_summary:198
  method get_fix_suggestion:177
  method get_failed_results:129
  method get_approved_tests:158
  method get_result_history:194
  method get_tests_by_goal:131
  method get_tests_by_type:145
  method get_pending_tests:153
  method get_latest_result:186
  class ErrorCategorizer:16
  class ApprovalRequest:24
  method validate_action:37
  class TestSuiteResult:78
  def batch_approval:68
  class ApprovalAction:15
  class ApprovalResult:51
  method success_result:64
  method analyze_result:149
  class ApprovalStatus:15
  method list_all_goals:163
  method record_result:103
  class ErrorCategory:15
  其余: approval_cli.py×5, approval_types.py×3, categorizer.py×2, debug_tool.py×6, llm_judge.py×4, test_case.py×7, test_result.py×5, test_storage.py×11