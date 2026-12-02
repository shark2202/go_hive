## loader (Python 侧: 11 文件 / 8878 行)
Go 对应。parity 链接 127 条。

### 已声明的符号级对应: 共 127 条, 前 45
  mcp_registry_cli.py::register_mcp_commands  ->  internal/mcpregistry/usage_shape_test.go:3
  mcp_registry_cli.py::register_mcp_commands  ->  internal/mcpregistry/usage_shape_test.go:43
  mcp_registry_cli.py::register_mcp_commands  ->  internal/mcpregistry/help.go:3
  mcp_registry_cli.py::(file-level)  ->  internal/cli/usage_error_shape_test.go:273
  mcp_registry_cli.py::register_mcp_commands  ->  internal/cli/cli.go:346
  mcp_registry.py::update_index  ->  internal/mcpregistry/registry_test.go:731
  mcp_registry.py::is_index_stale  ->  internal/mcpregistry/registry_test.go:763
  mcp_registry.py::MCPRegistry.list_installed  ->  internal/mcpregistry/registry_test.go:928
  mcp_registry.py::MCPRegistry.cli_servers  ->  internal/mcpregistry/registry_test.go:958
  mcp_registry.py::MCPRegistry.list_available  ->  internal/mcpregistry/registry_test.go:980
  mcp_registry.py::_RETIRED_BUNDLED_SERVERS  ->  internal/cli/browser_tools_gate_test.go:11
  tool_registry.py::ToolRegistry.load_mcp_config  ->  internal/tools/mcp_registry_loader_test.go:133
  tool_registry.py::_wrap_result  ->  internal/tools/mcp_content_order_test.go:3
  tool_registry.py::_wrap_result  ->  internal/tools/mcp_content_order_test.go:43
  tool_registry.py::_wrap_result  ->  internal/tools/mcp_content_order_test.go:59
  tool_registry.py::_wrap_result  ->  internal/tools/mcp_content_order_test.go:82
  tool_registry.py::_wrap_result  ->  internal/tools/mcp_content_order_test.go:96
  tool_registry.py::register_mcp_server  ->  internal/tools/mcp_namespace_parity_test.go:186
  tool_registry.py::register_mcp_server  ->  internal/tools/mcp_namespace_parity_test.go:225
  tool_registry.py::register_mcp_server  ->  internal/tools/mcp_namespace_parity_test.go:259
  tool_registry.py::register_mcp_server  ->  internal/tools/mcp_namespace_parity_test.go:298
  tool_registry.py::register_mcp_server  ->  internal/tools/mcp_namespace_parity_test.go:358
  tool_registry.py::register_mcp_server  ->  internal/tools/mcp_namespace_parity_test.go:388
  tool_registry.py::make_mcp_executor  ->  internal/tools/mcp_namespace_parity_test.go:724
  tool_registry.py::_wrap_result  ->  internal/tools/mcp_namespace_parity_test.go:756
  tool_registry.py::make_mcp_executor  ->  internal/tools/mcp_namespace_parity_test.go:796
  tool_registry.py::_register_mcp_server_with_retry  ->  internal/tools/tool_registry_test.go:1085
  tool_registry.py::ToolRegistry  ->  internal/tools/schema.go:8
  tool_registry.py::(file-level)  ->  internal/colony/tool_liveness_test.go:74
  tool_registry.py::(file-level)  ->  internal/colony/runtime_options.go:30
  tool_registry.py::(file-level)  ->  internal/server/chat_tool_liveness_test.go:56
  tool_registry.py::(file-level)  ->  internal/server/chat_runtime.go:79
  tool_registry.py::(file-level)  ->  internal/cli/tool_liveness_test.go:10
  tool_registry.py::(file-level)  ->  internal/cli/loader_session_runtime.go:45
  tool_registry.py::(file-level)  ->  internal/cli/loader_preloaded_session.go:206
  tool_registry.py::ToolRegistry._compute_mcp_gate_cred_snapshot  ->  internal/cli/loader_gate_snapshot.go:12
  tool_registry.py::register_mcp_server  ->  internal/cli/mcp_loader_test.go:358
  tool_registry.py::(file-level)  ->  internal/cli/colony_worker_definition.go:320
  tool_registry.py::_prepare_call_inputs  ->  internal/cli/session_tools.go:85
  tool_registry.py::(file-level)  ->  internal/cli/loader_colony_host.go:90
  tool_registry.py::(file-level)  ->  hive/tools.go:112
  tool_registry.py::ToolRegistry.register_function  ->  hive/tools.go:117
  tool_registry.py::ToolRegistry  ->  hive/tools.go:122
  tool_registry.py::ToolRegistry  ->  hive/tools.go:129
  tool_registry.py::ToolRegistry.register  ->  hive/tools.go:136

### 无 parity 链接的符号: 共 160 个, 最值得核的前 30 个
  method reload_registry_mcp_servers_after_resync:1493
  method resync_mcp_servers_if_needed:1527
  method get_all_provider_tool_names:1476
  method set_mcp_registry_agent_path:1489
  method consecutive_probe_failures:1122
  method get_tool_names_by_provider:1469
  def credential_errors_to_json:113
  method set_identity_env_provider:246
  class MCPProtocolMismatchError:70
  def validate_graph_structure:38
  method resolve_mcp_stdio_config:585
  class MCPVersionConflictError:80
  method reset_execution_context:580
  class MCPConnectTimeoutError:40
  class PreloadValidationError:20
  def run_preload_validation:158
  def get_antigravity_token:785
  method set_approval_callback:1465
  method get_server_tool_names:541
  method set_execution_context:567
  method load_registry_servers:770
  class MCPToolNotFoundError:30
  def validate_credentials:49
  method discover_from_module:338
  method get_registered_names:533
  method get_full_mcp_catalog:545
  method record_builtin_tools:1207
  method build_provider_index:1439
  def get_kimi_code_token:518
  class MCPHealthCheckError:90
  其余: agent_loader.py×34, cli.py×7, mcp_client.py×28, mcp_errors.py×4, mcp_registry_cli.py×27, preload_validation.py×1, tool_registry.py×29