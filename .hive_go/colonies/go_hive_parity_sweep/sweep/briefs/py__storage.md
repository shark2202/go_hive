## storage (Python 侧: 9 文件 / 2279 行)
Go 对应。parity 链接 1 条。

### 已声明的符号级对应: 共 1 条, 前 45
  conversation_store.py::FileConversationStore  ->  internal/colony/worker_transcript.go:19

### 无 parity 链接的符号: 共 91 个, 最值得核的前 30 个
  method delete_parts_before:144
  method generate_session_id:45
  method delete_checkpoint:163
  method prune_checkpoints:199
  method checkpoint_exists:240
  class ConcurrentStorage:36
  method read_all_partials:118
  method list_checkpoints:133
  method invalidate_cache:445
  method get_session_path:56
  def is_client_facing:37
  class CheckpointStore:19
  method save_checkpoint:44
  method load_checkpoint:76
  method get_cache_stats:449
  def needs_migration:40
  def needs_migration:25
  def needs_migration:46
  def rebuild_summary:179
  method get_state_path:74
  method delete_session:181
  method session_exists:205
  def update_summary:127
  method list_all_runs:362
  method save_run_sync:475
  method load_run_sync:486
  method write_partial:106
  method clear_partial:136
  def run_migration:46
  def run_migration:30
  其余: checkpoint_store.py×3, concurrent.py×21, conversation_store.py×13, migrate_colony_sessions.py×3, migrate_v2.py×4, migrate_v3.py×8, session_store.py×4, session_summary.py×5