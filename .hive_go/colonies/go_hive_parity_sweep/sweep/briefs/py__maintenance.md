## maintenance (Python 侧: 5 文件 / 1834 行)
Go 对应。parity 链接 66 条。

### 已声明的符号级对应: 共 66 条, 前 45
  retention.py::SafetyContext.from_manager  ->  internal/server/routes_maintenance.go:93
  retention.py::SafetyContext.from_manager  ->  internal/server/routes_maintenance_test.go:198
  retention.py::SafetyContext.refresh  ->  internal/server/routes_maintenance_test.go:228
  retention.py::(file-level)  ->  internal/maintenance/retention.go:3
  retention.py::KEEP_ALWAYS  ->  internal/maintenance/retention.go:23
  retention.py::KNOWN_ENTRIES  ->  internal/maintenance/retention.go:41
  retention.py::parse_session_dir_ts  ->  internal/maintenance/retention.go:79
  retention.py::_read_json  ->  internal/maintenance/retention.go:96
  retention.py::_safe_stat_mtime  ->  internal/maintenance/retention.go:109
  retention.py::_dir_size  ->  internal/maintenance/retention.go:118
  retention.py::assert_safe_target  ->  internal/maintenance/retention.go:165
  retention.py::PruneItem  ->  internal/maintenance/retention.go:182
  retention.py::TargetReport  ->  internal/maintenance/retention.go:206
  retention.py::TargetReport.to_dict  ->  internal/maintenance/retention.go:217
  retention.py::Manifest  ->  internal/maintenance/retention.go:238
  retention.py::Disposer  ->  internal/maintenance/retention.go:250
  retention.py::DryRunDisposer  ->  internal/maintenance/retention.go:265
  retention.py::DeleteDisposer  ->  internal/maintenance/retention.go:283
  retention.py::SafetyContext  ->  internal/maintenance/retention.go:317
  retention.py::SafetyContext.refresh  ->  internal/maintenance/retention.go:334
  retention.py::SafetyContext.for_offline  ->  internal/maintenance/retention.go:353
  retention.py::SafetyContext.last_activity  ->  internal/maintenance/retention.go:364
  retention.py::SafetyContext.is_safe_to_prune  ->  internal/maintenance/retention.go:390
  retention.py::_fresh_lock_exists  ->  internal/maintenance/retention.go:489
  retention.py::acquire_session_lock  ->  internal/maintenance/retention.go:494
  retention.py::release_session_lock  ->  internal/maintenance/retention.go:511
  retention.py::_tier1_file_ts  ->  internal/maintenance/retention.go:516
  retention.py::prune_aged_dir  ->  internal/maintenance/retention.go:546
  retention.py::iter_worker_sessions  ->  internal/maintenance/retention.go:632
  retention.py::_extract_worker_summary  ->  internal/maintenance/retention.go:683
  retention.py::_delete_message_index_subtrees  ->  internal/maintenance/retention.go:730
  retention.py::deep_clean_worker  ->  internal/maintenance/retention.go:783
  retention.py::iter_queen_sessions  ->  internal/maintenance/retention.go:906
  retention.py::_spillover_reference_corpus  ->  internal/maintenance/retention.go:979
  retention.py::find_orphan_spillovers  ->  internal/maintenance/retention.go:1014
  retention.py::rewrite_events_jsonl  ->  internal/maintenance/retention.go:1059
  retention.py::_reset_message_index_for_session  ->  internal/maintenance/retention.go:1180
  retention.py::prune_queen_session  ->  internal/maintenance/retention.go:1214
  retention.py::sweep_janitor_leftovers  ->  internal/maintenance/retention.go:1285
  retention.py::sweep_orphan_message_index  ->  internal/maintenance/retention.go:1337
  retention.py::iter_legacy_queen_sessions  ->  internal/maintenance/retention.go:1406
  retention.py::find_junk_entries  ->  internal/maintenance/retention.go:1420
  retention.py::prune_queen_session  ->  internal/maintenance/permissions_test.go:5
  retention.py::deep_clean_worker  ->  internal/maintenance/permissions_test.go:58
  cli.py::(file-level)  ->  internal/cli/janitor.go:3

### 无 parity 链接的符号: 共 30 个, 最值得核的前 30 个
  def server_marker_path:60
  method is_safe_to_prune:384
  def maintenance_dir:132
  method last_activity:365
  method archive_path:50
  method dispose_file:71
  method dispose_file:240
  method dispose_file:254
  method dispose_file:267
  method from_manager:323
  method dispose_dir:76
  method total_bytes:110
  method total_files:113
  method dispose_dir:244
  method dispose_dir:260
  method dispose_dir:276
  method for_offline:355
  method to_dict:116
  method to_dict:185
  method to_dict:210
  method refresh:311
  method close:81
  method add:228
  def _release_global_lock:158
  def _global_lock_path:136
  def _build_disposer:191
  def _server_is_up:48
  def _parse_iso_ts:422
  method _archive_one:53
  def _human:69