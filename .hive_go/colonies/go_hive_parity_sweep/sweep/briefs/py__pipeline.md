## pipeline (Python 侧: 12 文件 / 787 行)
Go 对应。parity 链接 37 条。

### 已声明的符号级对应: 共 37 条, 前 45
  credential_resolver.py::CredentialResolverStage.initialize  ->  internal/pipeline/stage_credential_resolver_test.go:69
  credential_resolver.py::CredentialResolverStage.initialize  ->  internal/pipeline/stage_credential_resolver_test.go:99
  credential_resolver.py::CredentialResolverStage  ->  internal/pipeline/stage_credential_resolver.go:26
  credential_resolver.py::CredentialResolverStage.initialize  ->  internal/pipeline/stage_credential_resolver.go:53
  runner.py::PipelineRunner  ->  internal/pipeline/runner.go:16
  runner.py::PipelineRunner.run  ->  internal/pipeline/runner.go:77
  runner.py::PipelineRunner.run_post  ->  internal/pipeline/runner.go:114
  rate_limit.py::RateLimitStage  ->  internal/pipeline/stage_rate_limit.go:16
  rate_limit.py::RateLimitStage.process  ->  internal/pipeline/stage_rate_limit.go:49
  rate_limit.py::RateLimitStage  ->  internal/ratelimit/call_limiter_test.go:71
  rate_limit.py::RateLimitStage  ->  internal/ratelimit/call_limiter_test.go:145
  rate_limit.py::RateLimitStage  ->  internal/ratelimit/call_limiter.go:22
  skill_registry.py::SkillRegistryStage.initialize  ->  internal/pipeline/stage_skill_registry_test.go:116
  skill_registry.py::SkillRegistryStage  ->  internal/pipeline/stage_skill_registry.go:20
  skill_registry.py::SkillRegistryStage.initialize  ->  internal/pipeline/stage_skill_registry.go:91
  llm_provider.py::LlmProviderStage  ->  internal/pipeline/stage_llm_provider.go:26
  llm_provider.py::LlmProviderStage.initialize  ->  internal/pipeline/stage_llm_provider.go:91
  llm_provider.py::LlmProviderStage.initialize,  ->  internal/pipeline/stage_llm_provider.go:154
  llm_provider.py::LlmProviderStage.initialize,  ->  internal/pipeline/stage_llm_provider.go:169
  llm_provider.py::LlmProviderStage.initialize  ->  internal/pipeline/stage_llm_provider_test.go:196
  llm_provider.py::LlmProviderStage.initialize  ->  internal/pipeline/stage_llm_provider_test.go:227
  cost_guard.py::CostGuardStage  ->  internal/pipeline/stage_cost_guard.go:12
  cost_guard.py::CostGuardStage.process  ->  internal/pipeline/stage_cost_guard.go:40
  registry.py::register  ->  internal/pipeline/registry.go:22
  registry.py::build_stage  ->  internal/pipeline/registry.go:45
  registry.py::build_pipeline_from_config  ->  internal/pipeline/registry.go:87
  registry.py::_ensure_builtins_registered  ->  internal/pipeline/builtins.go:7
  mcp_registry.py::McpRegistryStage  ->  internal/pipeline/stage_mcp_registry.go:37
  mcp_registry.py::McpRegistryStage.initialize  ->  internal/pipeline/stage_mcp_registry.go:85
  input_validation.py::InputValidationStage  ->  internal/pipeline/stage_input_validation.go:14
  input_validation.py::InputValidationStage.process  ->  internal/pipeline/stage_input_validation.go:45
  stage.py::(file-level)  ->  internal/pipeline/stage.go:10
  stage.py::PipelineResult  ->  internal/pipeline/stage.go:30
  stage.py::PipelineContext  ->  internal/pipeline/stage.go:57
  stage.py::PipelineStage  ->  internal/pipeline/stage.go:103
  stage.py::PipelineStage  ->  internal/pipeline/stage.go:124
  stage.py::PipelineRejectedError  ->  internal/pipeline/stage.go:148

### 无 parity 链接的符号: 共 21 个, 最值得核的前 30 个
  def get_registered_stages:50
  method initialize_all:38
  method tool_registry:103
  method post_process:75
  method initialize:67
  method initialize:31
  method initialize:35
  method initialize:37
  method initialize:40
  method add_stage:33
  method run_post:99
  method process:72
  method process:23
  method process:60
  method process:27
  method process:97
  method process:99
  method process:26
  method process:59
  method stages:30
  method run:52