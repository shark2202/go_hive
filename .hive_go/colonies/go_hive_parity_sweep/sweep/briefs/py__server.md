## server (Python 侧: 74 文件 / 34672 行)
Go 对应。parity 链接 1254 条。

### 已声明的符号级对应: 共 1254 条, 前 45
  test_models_page.py::test_every_slot_kind_takes_an_endpoints_key_not_an_ambient_one  ->  internal/pipeline/stage_llm_provider_keys_test.go:80
  test_models_page.py::test_magpie_is_there_unconfigured_and_its_models_are_listed_live  ->  internal/server/routes_models_test.go:165
  test_models_page.py::test_an_endpoint_that_isnt_running_says_so  ->  internal/server/routes_models_test.go:228
  test_models_page.py::test_the_main_model_moved_to_an_endpoint_leaves_the_old_key_behind  ->  internal/server/routes_models_test.go:255
  test_models_page.py::test_a_model_change_within_one_endpoint_keeps_its_extra_body  ->  internal/server/routes_models_test.go:319
  test_models_page.py::test_a_slot_refuses_what_it_cant_use  ->  internal/server/routes_models_test.go:346
  test_models_page.py::test_every_slot_kind_takes_an_endpoints_key_not_an_ambient_one  ->  internal/server/routes_models_test.go:381
  test_models_page.py::test_a_catalog_model_is_written_clean  ->  internal/server/routes_models_test.go:464
  test_models_page.py::test_endpoints_are_added_moved_and_removed  ->  internal/server/routes_models_test.go:517
  test_models_page.py::test_magpie_at_its_own_address_needs_no_entry  ->  internal/server/routes_models_test.go:582
  test_models_page.py::test_an_endpoint_needs_a_plain_name_and_a_web_address  ->  internal/server/routes_models_test.go:598
  queen_mail.py::(file-level)  ->  internal/queenmail/config.go:5
  queen_mail.py::QueenMail._watch  ->  internal/queenmail/mail.go:708
  queen_mail.py::QueenMail._reply  ->  internal/queenmail/mail.go:730
  queen_mail.py::QueenMail  ->  internal/server/adapters_qmail.go:3
  queen_mail.py::QueenMail._send_to_hive_queen  ->  internal/server/adapters_qmail.go:222
  queen_mail.py::QueenMail._reachable  ->  internal/server/adapters_qmail.go:272
  queen_mail.py::QueenMail._thread_of  ->  internal/server/adapters_qmail.go:315
  queen_mail.py::QueenMail._subscribe  ->  internal/server/adapters_qmail.go:441
  queen_mail.py::QueenMail._reply  ->  internal/server/adapters_qmail.go:442
  queen_mail.py::_reply_text  ->  internal/server/adapters_qmail.go:565
  queen_mail.py::register_routes  ->  internal/server/routes_queens_mail.go:3
  queen_mail.py::handle_queens  ->  internal/server/routes_queens_mail.go:45
  queen_mail.py::handle_letter  ->  internal/server/routes_queens_mail.go:64
  queen_mail.py::register_routes  ->  internal/server/routes_queens_mail.go:95
  queen_mail.py::QueenMail._send_to_hive_queen  ->  internal/server/chat_runtime_delivery.go:76
  test_claude_code_queens.py::test_the_mcp_server_writes_through_hive_with_the_token  ->  internal/queenmail/mcp_stdio_test.go:78
  test_claude_code_queens.py::test_the_mcp_server_passes_hives_refusal_on  ->  internal/queenmail/mcp_stdio_test.go:157
  test_claude_code_queens.py::test_message_queen_names_who_she_can_write_to  ->  internal/queenmail/mail_test.go:84
  test_claude_code_queens.py::test_a_claude_code_queen_takes_part_whatever_queens_says  ->  internal/queenmail/claude_config_test.go:8
  test_claude_code_queens.py::test_a_claude_code_queen_takes_part_whatever_queens_says  ->  internal/queenmail/config_test.go:86
  test_claude_code_queens.py::test_her_runs_use_her_api_key_and_get_the_hive_mcp_server  ->  internal/claudecode/claude_runner_env_test.go:15
  test_claude_code_queens.py::test_with_full_permissions_the_mcp_tools_need_no_allowlist  ->  internal/claudecode/claude_runner_env_test.go:97
  test_claude_code_queens.py::test_a_gateway_in_front_of_the_api_is_her_base_url  ->  internal/claudecode/claude_runner_env_test.go:118
  test_claude_code_queens.py::test_without_an_api_key_she_doesnt_run_and_the_writer_is_told_why  ->  internal/claudecode/claude_runner_env_test.go:136
  test_claude_code_queens.py::test_a_subscription_is_used_only_when_chosen_and_the_risk_is_logged_once  ->  internal/claudecode/claude_runner_env_test.go:155
  test_claude_code_queens.py::test_her_api_key_stays_out_of_her_configs_repr  ->  internal/claudecode/claude_runner_env_test.go:211
  test_claude_code_queens.py::test_a_wrong_record_of_her_session_is_corrected_and_the_turn_tried_again  ->  internal/claudecode/claude_runner_env_test.go:228
  test_claude_code_queens.py::test_her_runs_get_none_of_hives_secrets  ->  internal/claudecode/claude_runner_env_test.go:281
  test_claude_code_queens.py::test_an_answer_that_happens_to_say_already_in_use_is_kept  ->  internal/claudecode/claude_runner_env_test.go:304
  test_claude_code_queens.py::test_closing_kills_a_running_turn  ->  internal/claudecode/claude_runner_env_test.go:321
  test_claude_code_queens.py::test_a_letter_to_her_runs_a_turn_and_her_answer_goes_back  ->  internal/claudecode/claude_runner_test.go:338
  test_claude_code_queens.py::test_her_conversation_with_a_writer_is_resumed_next_time  ->  internal/claudecode/claude_runner_test.go:374
  test_claude_code_queens.py::test_letters_that_arrive_during_a_turn_go_in_together  ->  internal/claudecode/claude_runner_test.go:399
  test_claude_code_queens.py::test_she_writes_to_a_hive_queen_and_her_answer_comes_back_to_the_conversation  ->  internal/claudecode/claude_runner_test.go:431

### 无 parity 链接的符号: 共 599 个, 最值得核的前 30 个
  def test_a_failed_call_a_gateway_returned_as_a_reply_is_heard_as_an_error:227
  def test_a_writer_has_one_session_with_her_that_her_letters_keep_using:105
  def test_a_resume_redirected_into_a_colony_keeps_the_colonys_own_phase:208
  def test_send_hands_text_and_images_to_the_queen_like_the_dashboard:88
  method test_specs_availability_treats_decryption_error_as_unavailable:816
  method test_get_llm_config_exposes_subscription_defaults_from_presets:924
  def test_what_she_says_before_a_tool_is_heard_before_the_tool_runs:126
  def test_create_queen_keeps_configurable_mcp_tools_in_colony_phase:67
  def test_get_tools_live_session_preserves_server_scoped_defaults:411
  method test_get_credential_unreadable_returns_recoverable_conflict:798
  def test_a_handler_that_raises_does_not_silence_the_next_output:262
  def test_her_section_decides_her_model_key_endpoint_and_window:46
  def test_a_reply_goes_to_the_session_of_the_letter_it_answers:371
  def test_resolve_queen_default_tools_expands_server_shorthand:457
  method test_classify_returns_queen_id_without_touching_sessions:551
  def test_replies_that_arrive_together_keep_the_deepest_chain:351
  method test_list_credentials_skips_unreadable_encrypted_entry:768
  def test_a_message_waits_for_a_queen_who_is_still_starting:344
  def test_create_queen_injects_identity_into_initial_prompt:21
  method test_a_key_written_in_the_config_counts_as_configured:940
  def test_routing_neither_offers_nor_picks_a_removed_queen:75
  def test_text_before_a_question_is_not_said_on_top_of_it:155
  def test_a_keyless_endpoint_counts_as_a_configured_model:299
  def test_switching_her_model_switches_the_extra_body_too:85
  method test_create_session_with_colony_forwards_session_id:378
  method test_update_trigger_cron_rejects_invalid_expression:525
  def test_a_new_conversation_is_a_titled_channel_session:76
  method test_allowlist_applies_to_mcp_tools_in_every_phase:69
  method test_memo_returns_stable_identity_for_prompt_cache:82
  def test_shutdown_work_gets_a_grace_then_is_cancelled:13
  其余: _session_report.py×7, app.py×19, boot_status.py×3, channels.py×24, claude_code_queens.py×27, compaction_status.py×7, queen_mail.py×31, queen_mail_mcp.py×3, queen_models.py×1, queen_orchestrator.py×4, routes_claude_code_queens.py×1, routes_colonies.py×21, routes_colony_tools.py×5, routes_colony_workers.py×23, routes_config.py×10, routes_credentials.py×7, routes_events.py×1, routes_execution.py×5, routes_mcp.py×3, routes_memories.py×11, routes_messages.py×2, routes_models.py×1, routes_prompts.py×7, routes_queen_tools.py×9, routes_queens.py×5, routes_sentinel.py×3, routes_sessions.py×8, routes_skills.py×19, routes_soul.py×3, routes_tasks.py×1, routes_workers.py×1, session_fork.py×4, session_manager.py×35, session_titles.py×1, sse.py×5, streamtoken_refresh.py×1, test_api.py×70, test_channel_session_fork.py×1, test_channels.py×15, test_claude_code_queens.py×12, test_colonies_import.py×9, test_colony_data_timeout.py×1, test_colony_delete.py×4, test_colony_rename_soft_deleted.py×3, test_colony_tools.py×11, test_colony_worker_routes.py×8, test_global_data_routes.py×5, test_judge.py×3, test_mcp_routes.py×18, test_models_page.py×13, test_optional_crm_imports.py×3, test_queen_catalog.py×5, test_queen_mail.py×16, test_queen_models.py×7, test_queen_persona.py×2, test_queen_tools.py×20, test_runtime_logs.py×2, test_select_colony_redirect.py×1, test_session_dir_resolution.py×3, test_session_supersession.py×1, test_soul_routes.py×2, test_stall_check.py×4, test_turn_context.py×8, turn_context.py×4