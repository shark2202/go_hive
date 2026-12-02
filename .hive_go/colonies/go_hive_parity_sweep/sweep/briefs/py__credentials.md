## credentials (Python 侧: 29 文件 / 9473 行)
Go 对应。parity 链接 209 条。

### 已声明的符号级对应: 共 209 条, 前 45
  cli.py::main  ->  cmd/hive-cred/main.go:1
  cli.py::(file-level)  ->  internal/cli/cred.go:3
  cli.py::_build_parser  ->  internal/cli/cred.go:321
  validation.py::compute_unavailable_mcp_tools  ->  internal/colony/worker_profile_test.go:292
  validation.py::compute_unavailable_mcp_tools  ->  internal/colony/worker_profile_apply.go:22
  validation.py::validate_agent_credentials  ->  internal/server/routes_credentials_check.go:177
  validation.py::_presync_aden_tokens  ->  internal/credentials/aden_presync.go:3
  validation.py::_presync_aden_tokens  ->  internal/credentials/aden_presync.go:28
  validation.py::(file-level)  ->  internal/credentials/agent_validation.go:3
  validation.py::CredentialStatus  ->  internal/credentials/agent_validation.go:29
  validation.py::CredentialValidationResult  ->  internal/credentials/agent_validation.go:51
  validation.py::validate_agent_credentials  ->  internal/credentials/agent_validation.go:128
  validation.py::validate_agent_credentials  ->  internal/credentials/agent_validation.go:320
  validation.py::CredentialValidationResult.failed  ->  internal/credentials/agent_validation.go:386
  validation.py::CredentialValidationResult.format_error_message  ->  internal/credentials/agent_validation.go:443
  validation.py::compute_unavailable_tools  ->  internal/credentials/agent_validation.go:514
  validation.py::_presync_aden_tokens  ->  internal/credentials/aden_presync_test.go:3
  validation.py::_presync_aden_tokens  ->  internal/credentials/aden_presync_test.go:109
  validation.py::_presync_aden_tokens  ->  internal/credentials/aden_presync_test.go:139
  validation.py::_presync_aden_tokens  ->  internal/credentials/aden_presync_test.go:160
  validation.py::_presync_aden_tokens  ->  internal/credentials/aden_presync_test.go:184
  validation.py::_presync_aden_tokens  ->  internal/credentials/aden_presync_test.go:208
  validation.py::validate_agent_credentials  ->  internal/credentials/aden_presync_test.go:298
  validation.py::validate_agent_credentials  ->  internal/credentials/validate_agent_credentials_test.go:3
  validation.py::validate_agent_credentials  ->  internal/credentials/validate_agent_credentials_test.go:60
  validation.py::validate_agent_credentials  ->  internal/credentials/validate_agent_credentials_test.go:107
  validation.py::validate_agent_credentials  ->  internal/credentials/validate_agent_credentials_test.go:122
  validation.py::validate_agent_credentials  ->  internal/credentials/validate_agent_credentials_test.go:165
  validation.py::validate_agent_credentials  ->  internal/credentials/validate_agent_credentials_test.go:225
  validation.py::compute_unavailable_tools  ->  internal/credentials/validate_agent_credentials_test.go:259
  validation.py::validate_agent_credentials  ->  internal/credentials/validate_agent_credentials_test.go:283
  catalog.py::browse  ->  internal/cli/cred_test.go:382
  catalog.py::(file-level)  ->  internal/credentials/catalog.go:3
  catalog.py::credential_specs  ->  internal/credentials/specs_catalog.go:3
  test_aden_sync.py::TestAdenSyncProvider::test_provider_id  ->  internal/credentials/aden_sync_test.go:86
  test_aden_sync.py::TestAdenSyncProvider::test_can_handle_oauth2  ->  internal/credentials/aden_sync_test.go:98
  test_aden_sync.py::TestAdenSyncProvider::test_sync_all  ->  internal/credentials/aden_sync_test.go:118
  test_aden_sync.py::TestAdenSyncProvider::test_refresh_success  ->  internal/credentials/aden_sync_test.go:150
  test_aden_sync.py::TestAdenSyncProvider::test_refresh_requires_reauth  ->  internal/credentials/aden_sync_test.go:168
  test_aden_sync.py::TestAdenSyncProvider::test_refresh_aden_unavailable_cached_valid  ->  internal/credentials/aden_sync_test.go:190
  test_aden_sync.py::TestAdenSyncProvider::test_validate_fallback_to_local  ->  internal/credentials/aden_sync_test.go:212
  test_aden_sync.py::TestAdenSyncProvider::test_should_refresh_within_buffer  ->  internal/credentials/aden_sync_test.go:241
  test_aden_sync.py::TestAdenSyncProvider::test_sync_all  ->  internal/credentials/aden_sync_test.go:257
  test_aden_sync.py::TestAdenCachedStorage::test_load_from_fresh_cache  ->  internal/credentials/aden_sync_test.go:301
  test_aden_sync.py::TestAdenCachedStorage::test_load_from_aden_when_stale  ->  internal/credentials/aden_sync_test.go:327

### 无 parity 链接的符号: 共 422 个, 最值得核的前 30 个
  method test_load_falls_back_to_stale_when_aden_fails:527
  method test_save_without_integration_type_no_index:753
  method test_refresh_aden_unavailable_cached_valid:297
  method sync_acquire_token_client_credentials:219
  method test_delete_removes_cache_timestamp:551
  method test_validate_for_usage_missing_key:576
  method test_load_by_direct_id_still_works:677
  method test_should_refresh_within_buffer:337
  method test_save_updates_cache_timestamp:456
  method test_fallback_when_not_in_primary:341
  def generate_and_save_credential_key:137
  method acquire_token_client_credentials:144
  method test_create_multi_key_credential:86
  method test_should_refresh_still_valid:355
  method test_validate_fallback_to_local:428
  method test_resolve_missing_credential:453
  method test_oauth2_token_from_response:620
  def build_setup_session_from_error:576
  method test_fetch_from_aden_not_found:384
  method test_load_from_aden_when_stale:496
  method test_cached_storage_with_store:832
  method test_refresh_returns_unchanged:378
  class AccountSelectionRequiredError:359
  method format_credential_for_request:460
  method test_create_simple_credential:75
  method test_can_handle_aden_managed:227
  method test_refresh_requires_reauth:276
  method test_exists_by_provider_name:703
  method test_set_key_with_expiration:106
  method test_default_env_var_pattern:241
  其余: base_provider.py×16, catalog.py×7, cli.py×9, client.py×12, hubspot_provider.py×3, key_storage.py×9, lifecycle.py×12, models.py×32, provider.py×41, registry.py×10, resolve.py×7, setup.py×23, storage.py×61, store.py×36, template.py×8, test_aden_sync.py×33, test_credential_store.py×61, validation.py×7, zoho_provider.py×5