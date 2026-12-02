## internal/maintenance (Go 侧: 8 生产文件 / 2434 行, 7 测试文件)
importer 数: 3
importer 示例: internal/cli, internal/server

### 本包内 // Parity: 注解指向的 Python 包 (9 个)
  framework/config.py, framework/maintenance/archive.py, framework/maintenance/janitor.py, framework/maintenance/retention.py, tests/test_janitor_queen_hygiene.py, tests/test_janitor_review_fixes.py, tests/test_janitor_safety.py, tests/test_janitor_tier1.py, tests/test_janitor_worker_deepclean.py

### Go 公开声明: 共 125 个, 前 40
  AcquireGlobalLock:173, AcquireSessionLock:495, Add:243, ArchiveDisposer:20, archiveOne:76, archiveOneFunc:28, ArchivePath:50, Archives:54, Archives:257, AssertSafeTarget:166, BuildDisposer:244, ClearServerMarker:116, Close:102, closeDisposer:512, CompactionStaleSeconds:60, DeepCleanWorker:784, DefaultRetentionConfig:31, DeleteDisposer:284, DeleteMessageIndexSubtrees:731, DirSize:119, DisposeDir:66, DisposeDir:278, DisposeDir:304, DisposeFile:56, DisposeFile:270, DisposeFile:290, Disposer:251, DryRun:52, DryRun:268, DryRun:288, DryRunDisposer:266, EventsTmpSuffix:62, expandUser:520, ExtractWorkerSummary:684, fields:57, FindJunkEntries:1421, FindOrphanSpillovers:1015, formatG:628, ForOffline:354, FreshLockExists:490