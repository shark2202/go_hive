## observability (Python 侧: 2 文件 / 432 行)
Go 对应。parity 链接 8 条。

### 已声明的符号级对应: 共 8 条, 前 45
  logging.py::configure_logging  ->  internal/cli/env_verbatim_test.go:28
  logging.py::configure_logging  ->  internal/cli/env_verbatim_test.go:59
  logging.py::get_trace_context  ->  internal/runtimelogs/runtime_logger.go:22
  logging.py::(file-level)  ->  internal/logging/logging.go:3
  logging.py::configure_logging  ->  internal/logging/logging_test.go:22
  logging.py::configure_logging  ->  internal/logging/logging_test.go:43
  logging.py::configure_logging  ->  internal/logging/logging_test.go:63
  logging.py::HumanReadableFormatter  ->  internal/logging/logging_test.go:71

### 无 parity 链接的符号: 共 10 个, 最值得核的前 30 个
  class StructuredFormatter:47
  def clear_trace_context:397
  def set_trace_context:353
  def strip_ansi_codes:42
  class RecentLogs:164
  method format:57
  method format:134
  method since:191
  method emit:180
  def _disable_third_party_colors:336