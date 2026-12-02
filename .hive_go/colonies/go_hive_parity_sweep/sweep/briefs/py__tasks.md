## tasks (Python 侧: 20 文件 / 5672 行)
Go 对应。parity 链接 170 条。

### 已声明的符号级对应: 共 170 条, 前 45
  models.py::TaskStatus  ->  internal/tasks/models.go:3
  models.py::(file-level)  ->  internal/agentloop/reminders.go:97
  register.py::(file-level)  ->  internal/tasks/register.go:3
  register.py::register_task_tools  ->  internal/colony/colony_selfhost_test.go:199
  register.py::register_task_tools  ->  internal/colony/overseer_tools.go:15
  register.py::register_task_tools  ->  internal/cli/task_tools.go:3
  colony_tools.py::(file-level)  ->  internal/tasks/colony_tools.go:3
  colony_tools.py::_make_update_executor  ->  internal/tasks/tools_test.go:858
  test_store.py::(file-level)  ->  internal/tasks/store_test.go:3
  test_store.py::test_create_and_get  ->  internal/tasks/store_test.go:41
  test_store.py::test_get_missing_returns_none  ->  internal/tasks/store_test.go:61
  test_store.py::test_list_ascending  ->  internal/tasks/store_test.go:69
  test_store.py::test_list_filters_internal  ->  internal/tasks/store_test.go:92
  test_store.py::test_concurrent_create_distinct_ids  ->  internal/tasks/store_test.go:109
  test_store.py::test_update_returns_changed_fields  ->  internal/tasks/store_test.go:159
  test_store.py::test_update_missing_returns_none  ->  internal/tasks/store_test.go:178
  test_store.py::test_metadata_patch_merges_and_deletes  ->  internal/tasks/store_test.go:191
  test_store.py::test_blocks_bidirectional  ->  internal/tasks/store_test.go:213
  test_store.py::test_blocked_by_bidirectional  ->  internal/tasks/store_test.go:229
  test_store.py::test_delete_increments_highwatermark  ->  internal/tasks/store_test.go:245
  test_store.py::test_delete_cascades_blocks  ->  internal/tasks/store_test.go:261
  test_store.py::test_delete_missing_returns_false  ->  internal/tasks/store_test.go:287
  test_store.py::test_reset_preserves_floor  ->  internal/tasks/store_test.go:302
  test_store.py::test_archiving_stamps_batch_markers  ->  internal/tasks/store_test.go:318
  test_store.py::test_unarchive_restores_prior_status_and_strips_markers  ->  internal/tasks/store_test.go:350
  test_store.py::test_unarchive_ignores_non_archived_ids  ->  internal/tasks/store_test.go:387
  test_store.py::test_archive_completed_archives_only_completed  ->  internal/tasks/store_test.go:401
  test_store.py::test_archive_completed_is_noop_without_completed  ->  internal/tasks/store_test.go:444
  test_store.py::test_archive_completed_missing_list_returns_empty  ->  internal/tasks/store_test.go:463
  test_store.py::test_archive_completed_second_call_is_noop_and_preserves_stamps  ->  internal/tasks/store_test.go:478
  test_store.py::test_archive_completed_then_unarchive_restores_completed  ->  internal/tasks/store_test.go:511
  test_store.py::test_claim_ok  ->  internal/tasks/store_test.go:549
  test_store.py::test_claim_already_owned  ->  internal/tasks/store_test.go:563
  test_store.py::test_claim_not_found  ->  internal/tasks/store_test.go:578
  test_store.py::test_claim_blocked  ->  internal/tasks/store_test.go:587
  test_store.py::test_ensure_task_list_idempotent  ->  internal/tasks/store_test.go:603
  test_store.py::test_fallback_path_for_unknown_session  ->  internal/tasks/store_test.go:613
  test_store.py::test_canonical_queen_session_dir_wins  ->  internal/tasks/store_test.go:623
  test_store.py::test_colony_queen_session_dir_wins  ->  internal/tasks/store_test.go:650
  test_store.py::test_colony_worker_session_dir_wins  ->  internal/tasks/store_test.go:674
  test_store.py::test_session_dir_cache_avoids_rescan  ->  internal/tasks/store_test.go:698
  test_store.py::test_session_dir_cache_skips_negative  ->  internal/tasks/store_test.go:737
  test_store.py::test_session_dir_cache_invalidates_on_delete  ->  internal/tasks/store_test.go:765
  test_store.py::test_set_goal_before_any_tasks  ->  internal/tasks/store_test.go:795
  test_store.py::test_task_create_without_goal_keeps_seeded_goal  ->  internal/tasks/store_test.go:810

### 无 parity 链接的符号: 共 157 个, 最值得核的前 30 个
  def test_rest_clear_completed_emits_task_updated_per_record:210
  def test_rest_clear_completed_then_unarchive_round_trip:245
  def test_rest_clear_completed_archives_and_reports_ids:165
  def test_rest_clear_completed_noop_and_unknown_session:191
  def test_hub_merges_multiple_sources_into_one_block:420
  def test_bind_excludes_non_applicable_sources:476
  def test_wrap_reminder_adds_tags_and_footer:377
  def test_rest_get_task_list_after_create:146
  def test_hub_fires_only_matching_sources:407
  def test_source_applies_to_defaults_true:471
  def test_hub_survives_a_throwing_source:430
  def test_hub_observe_turn_fans_out:447
  def test_rest_get_task_list_404:138
  def registry_with_session_tools:37
  def build_colony_template_tools:199
  method claim_task_with_busy_check:377
  method archive_completed_tasks:243
  def current_usage_agent_id:28
  def set_default_event_bus:37
  class ClaimAlreadyCompleted:128
  def session_task_list_id:23
  def resolve_task_list_id:48
  def fingerprint_for_test:851
  method note_snapshot_shown:222
  def colony_task_list_id:27
  def session_storage_dir:137
  def build_session_tools:724
  def parse_task_list_id:31
  method create_tasks_batch:272
  def current_session_id:24
  其余: _context.py×2, colony_tools.py×7, events.py×6, hooks.py×5, models.py×8, register.py×1, reminders.py×25, session_tools.py×10, store.py×39, test_e2e.py×5, test_integration.py×2, test_reminders.py×9, test_scoping.py×1, test_store.py×2, test_tools.py×5