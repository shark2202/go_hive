## internal/eventbus (Go 侧: 9 生产文件 / 2302 行, 7 测试文件)
importer 数: 52
importer 示例: internal/cli, internal/colony, internal/host, internal/server, internal/tasks

### 本包内 // Parity: 注解指向的 Python 包 (8 个)
  framework/host/event_bus.py, framework/host/event_log.py, framework/server/routes_events.py, tests/test_event_bus.py, tests/test_event_type_extension.py, tests/test_events_history_page.py, tests/test_events_history_tail.py, tests/test_events_policy.py

### Go 公开声明: 共 160 个, 前 40
  AgentEvent:8, AllEventTypes:145, allLogsLocked:640, asMap:36, BoolPtr:128, Broken:30, buildEventTypesByName:91, buildEventTypeValues:99, callResolver:462, Clone:39, CloneWithTimestamp:44, Close:107, CloseSessionLog:500, closeWorkerLogLocked:493, CollectResolvedRequestSeqs:228, ComputeSessionSnapshot:46, debugEventsEnabled:716, diskStrippedDataFields:90, EmitClientInputCommitted:323, EmitClientInputRequested:296, EmitClientOutputDelta:272, EmitClientReasoning:284, EmitColonySuggestionRequested:332, EmitConstraintViolation:125, EmitCredentialFormRequested:311, EmitEscalationRequested:551, EmitExecutionCompleted:76, EmitExecutionFailed:85, EmitExecutionPaused:523, EmitExecutionResumed:531, EmitExecutionStarted:67, EmitGoalProgress:116, EmitJudgeVerdict:397, EmitLLMReasoningDelta:187, EmitLLMTextDelta:175, EmitLLMTurnComplete:202, EmitLoopStateChanged:444, EmitNodeInputBlocked:389, EmitNodeInternalOutput:365, EmitNodeLoopCompleted:167