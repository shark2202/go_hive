## sentinel (Python 侧: 9 文件 / 2090 行)
Go 对应。parity 链接 96 条。

### 已声明的符号级对应: 共 96 条, 前 45
  manager.py,::(file-level)  ->  internal/server/sentinel_runtime_test.go:385
  manager.py,::(file-level)  ->  internal/sentinel/manager_test.go:133
  manager.py,::(file-level)  ->  internal/sentinel/manager_test.go:156
  manager.py,::(file-level)  ->  internal/sentinel/manager_test.go:178
  manager.py,::(file-level)  ->  internal/sentinel/manager_test.go:198
  manager.py,::(file-level)  ->  internal/sentinel/manager_test.go:214
  manager.py,::(file-level)  ->  internal/sentinel/manager_test.go:232
  manager.py,::(file-level)  ->  internal/sentinel/manager_test.go:249
  manager.py,::(file-level)  ->  internal/sentinel/manager_test.go:310
  manager.py,::(file-level)  ->  internal/sentinel/manager_test.go:329
  manager.py,::(file-level)  ->  internal/sentinel/manager_test.go:338
  manager.py,::(file-level)  ->  internal/sentinel/manager_test.go:373
  manager.py,::(file-level)  ->  internal/sentinel/manager_test.go:388
  manager.py::get_sentinel_manager  ->  internal/server/sentinel_runtime.go:17
  manager.py::SentinelManager._cold_restore  ->  internal/server/sentinel_runtime.go:89
  manager.py::_install_sentinel_log_file  ->  internal/sentinel/logging.go:3
  manager.py::_install_sentinel_log_file  ->  internal/sentinel/logging_test.go:22
  manager.py::_install_sentinel_log_file  ->  internal/sentinel/logging_test.go:35
  manager.py::_install_sentinel_log_file  ->  internal/sentinel/logging_test.go:58
  manager.py::_install_sentinel_log_file  ->  internal/sentinel/logging_test.go:66
  manager.py::(file-level)  ->  internal/sentinel/manager.go:14
  manager.py::SentinelManager._cold_restore  ->  internal/sentinel/manager.go:47
  manager.py::SentinelManager.refresh_listeners  ->  internal/sentinel/listeners_refresh_test.go:40
  listeners.py::SlackSocketListener  ->  internal/sentinel/socket_dialer.go:12
  listeners.py::(file-level)  ->  internal/sentinel/listeners.go:15
  classifier.py,::(file-level)  ->  internal/sentinel/classifier_test.go:42
  classifier.py,::(file-level)  ->  internal/sentinel/classifier_test.go:51
  classifier.py,::(file-level)  ->  internal/sentinel/classifier_test.go:60
  classifier.py,::(file-level)  ->  internal/sentinel/classifier_test.go:71
  classifier.py,::(file-level)  ->  internal/sentinel/classifier_test.go:79
  classifier.py,::(file-level)  ->  internal/sentinel/classifier_test.go:87
  classifier.py,::(file-level)  ->  internal/sentinel/classifier_test.go:95
  classifier.py,::(file-level)  ->  internal/sentinel/classifier_test.go:113
  classifier.py,::(file-level)  ->  internal/sentinel/classifier_test.go:122
  classifier.py,::(file-level)  ->  internal/sentinel/classifier_test.go:148
  classifier.py,::(file-level)  ->  internal/sentinel/classifier_test.go:172
  classifier.py,::(file-level)  ->  internal/sentinel/classifier_test.go:186
  classifier.py::(file-level)  ->  internal/sentinel/classifier.go:13
  store.py,::(file-level)  ->  internal/sentinel/store_test.go:30
  store.py,::(file-level)  ->  internal/sentinel/store_test.go:44
  store.py,::(file-level)  ->  internal/sentinel/store_test.go:64
  store.py,::(file-level)  ->  internal/sentinel/store_test.go:88
  store.py,::(file-level)  ->  internal/sentinel/store_test.go:126
  store.py,::(file-level)  ->  internal/sentinel/store_test.go:159
  store.py,::(file-level)  ->  internal/sentinel/store_test.go:173

### 无 parity 链接的符号: 共 95 个, 最值得核的前 30 个
  def update_notifications_config:140
  def update_notifications_thread:181
  def max_nudges_before_escalate:63
  def escalate_when_ui_attached:71
  def notifications_config_path:101
  def load_notifications_config:105
  def format_running_workers:75
  def global_sentinel_config:49
  def classify_after_seconds:55
  def set_sentinel_manager:44
  def resolve_hive_session:150
  class NotificationsConfig:81
  method record_recent_chat:151
  method enqueue_escalation:186
  def resolve_escalation:308
  class ClassifierVerdict:98
  class HiveInboxListener:158
  method refresh_listeners:116
  def hive_backend_base:70
  class TelegramListener:31
  def get_runtime_kind:33
  def write_escalation:266
  class SentinelManager:85
  method has_attached_ui:195
  method on_local_resume:199
  def slack_bot_token:61
  def slack_app_token:65
  def escalations_dir:258
  def load_escalation:270
  class NotifierResult:36
  其余: classifier.py×7, escalation_source.py×12, listeners.py×8, manager.py×17, notifier.py×8, runtime_identity.py×1, store.py×6, token.py×6