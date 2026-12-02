## internal/runtimelogs (Go 侧: 3 生产文件 / 908 行, 3 测试文件)
importer 数: 6
importer 示例: internal/agentloop, internal/server

### 本包内 // Parity: 注解指向的 Python 包 (5 个)
  framework/observability/logging.py, framework/tracker/runtime_log_schemas.py, framework/tracker/runtime_log_store.py, framework/tracker/runtime_logger.py, tests/test_runtime_logger.py

### Go 公开声明: 共 48 个, 前 40
  appendFile:329, AppendNodeDetail:104, AppendStep:91, EndRun:277, EnsureNodeLogged:246, EnsureRunDir:77, EnsureSessionRunDir:84, inferStartedAt:375, itoa:358, legacyRunDir:54, ListRuns:207, LoadDetails:167, LoadSummary:150, LoadToolLogs:186, LogNodeComplete:181, LogStep:136, marshalIndented:360, marshalLine:348, NewRuntimeLogger:92, NewRuntimeLogStore:40, NodeCompleteInput:57, NodeDetail:53, NodeStepLog:30, normalizeDetail:128, normalizeStep:116, normalizeSummary:138, nowISO:339, NowISO:345, randomHex:349, readJSONFile:283, readJSONL:302, ReadNodeDetailsSync:118, RunDetailsLog:101, RunDir:63, RunID:101, RunSummaryLog:80, RuntimeLogger:80, RuntimeLogStore:35, RunToolLogs:109, SaveSummary:128