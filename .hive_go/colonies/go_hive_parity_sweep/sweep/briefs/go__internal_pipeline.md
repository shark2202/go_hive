## internal/pipeline (Go 侧: 15 生产文件 / 1768 行, 12 测试文件)
importer 数: 4
importer 示例: internal/cli, internal/colony

### 本包内 // Parity: 注解指向的 Python 包 (17 个)
  framework/config.py, framework/host/colony_runtime.py, framework/llm/endpoints.py, framework/orchestrator/files.py, framework/orchestrator/prompting.py, framework/pipeline/registry.py, framework/pipeline/runner.py, framework/pipeline/stage.py, framework/pipeline/stages/cost_guard.py, framework/pipeline/stages/credential_resolver.py, framework/pipeline/stages/input_validation.py, framework/pipeline/stages/llm_provider.py, framework/pipeline/stages/mcp_registry.py, framework/pipeline/stages/rate_limit.py, framework/pipeline/stages/skill_registry.py, framework/server/tests/test_models_page.py, framework/skills/manager.py

### Go 公开声明: 共 96 个, 前 40
  Action:17, AddStage:50, BaseStage:125, BuildAccountsPrompt:17, buildAccountsPrompt:35, BuildFromConfig:88, BuildStage:46, Clone:86, configMap:117, Context:58, ContinueResult:43, copyStringMap:220, CostGuardStage:13, CredentialAdapter:11, CredentialResolverStage:27, DefaultLLMResolver:156, DefaultLLMResolverWith:171, defaultPreferredModel:16, endpointKey:60, Error:154, Error:166, Factory:12, filesMCPServerName:18, init:8, Initialize:140, Initialize:54, Initialize:92, Initialize:86, Initialize:92, InitializeAll:60, InputValidationStage:15, Len:42, LLMKeySources:51, LLMProviderStage:27, llmSectionAPIKeys:236, MCPRegistryStage:38, MCPServerResolver:22, Name:131, NewContext:76, NewCostGuardStage:21