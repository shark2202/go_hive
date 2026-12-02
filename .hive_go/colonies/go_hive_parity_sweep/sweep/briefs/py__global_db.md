## global_db (Python 侧: 7 文件 / 902 行)
Go 对应。parity 链接 44 条。

### 已声明的符号级对应: 共 44 条, 前 45
  cli.py::(file-level)  ->  internal/cli/globaldb.go:3
  cli.py::cmd_tables  ->  internal/cli/globaldb.go:134
  cli.py::cmd_query  ->  internal/cli/globaldb.go:141
  cli.py::cmd_sql  ->  internal/cli/globaldb.go:148
  cli.py::cmd_upsert  ->  internal/cli/globaldb.go:166
  cli.py::cmd_import  ->  internal/cli/globaldb.go:183
  cli.py::_read_rows  ->  internal/cli/globaldb.go:235
  cli.py::cmd_export  ->  internal/cli/globaldb.go:304
  cli.py::main  ->  internal/cli/globaldb_test.go:91
  cli.py::main  ->  internal/cli/globaldb_test.go:167
  cli.py::cmd_tables  ->  internal/cli/globaldb_test.go:228
  cli.py::cmd_query  ->  internal/cli/globaldb_test.go:257
  cli.py::cmd_sql  ->  internal/cli/globaldb_test.go:319
  cli.py::cmd_upsert  ->  internal/cli/globaldb_test.go:350
  cli.py::cmd_import  ->  internal/cli/globaldb_test.go:382
  cli.py::_read_rows  ->  internal/cli/globaldb_test.go:463
  cli.py::cmd_export  ->  internal/cli/globaldb_test.go:508
  cli.py::cmd_export  ->  internal/cli/globaldb_test.go:549
  cli.py::_run  ->  internal/cli/globaldb_test.go:572
  cli.py::main  ->  internal/cli/globaldb_test.go:631
  cli.py::main  ->  internal/cli/globaldb_test.go:716
  test_grid_query.py::test_quote_ident_allows_known_column  ->  internal/globaldb/grid_query_test.go:21
  test_grid_query.py::test_quote_ident_rejects_malicious  ->  internal/globaldb/grid_query_test.go:32
  test_grid_query.py::test_quote_ident_rejects_unknown_column  ->  internal/globaldb/grid_query_test.go:48
  test_grid_query.py::test_sql_literal_escapes_quote_breakout  ->  internal/globaldb/grid_query_test.go:54
  test_grid_query.py::test_sql_literal_types  ->  internal/globaldb/grid_query_test.go:66
  test_grid_query.py::test_sql_literal_rejects_non_finite  ->  internal/globaldb/grid_query_test.go:89
  test_grid_query.py::test_comparison_filter  ->  internal/globaldb/grid_query_test.go:103
  test_grid_query.py::test_contains_filter_escapes_like_metachars  ->  internal/globaldb/grid_query_test.go:114
  test_grid_query.py::test_is_empty_filter  ->  internal/globaldb/grid_query_test.go:126
  test_grid_query.py::test_unknown_op_rejected  ->  internal/globaldb/grid_query_test.go:138
  test_grid_query.py::test_filter_on_unknown_column_rejected  ->  internal/globaldb/grid_query_test.go:144
  test_grid_query.py::test_multiple_filters_anded  ->  internal/globaldb/grid_query_test.go:150
  test_grid_query.py::test_search_spans_all_columns  ->  internal/globaldb/grid_query_test.go:165
  test_grid_query.py::test_blank_search_is_empty  ->  internal/globaldb/grid_query_test.go:184
  test_grid_query.py::test_build_select_full  ->  internal/globaldb/grid_query_test.go:202
  test_grid_query.py::test_build_select_no_filters  ->  internal/globaldb/grid_query_test.go:220
  test_grid_query.py::test_build_select_clamps_order_dir_to_known_keyword  ->  internal/globaldb/grid_query_test.go:231
  test_grid_query.py::test_build_count_with_search  ->  internal/globaldb/grid_query_test.go:242
  test_grid_query.py::test_build_group_counts_basic  ->  internal/globaldb/grid_query_test.go:253
  test_grid_query.py::test_build_group_counts_with_filters_and_limit  ->  internal/globaldb/grid_query_test.go:265
  test_grid_query.py::test_build_group_counts_rejects_unknown_column  ->  internal/globaldb/grid_query_test.go:287
  test_grid_query.py::test_build_delete  ->  internal/globaldb/grid_query_test.go:293
  test_grid_query.py::test_build_delete_composite_pk  ->  internal/globaldb/grid_query_test.go:305

### 无 parity 链接的符号: 共 38 个, 最值得核的前 30 个
  def record_global_tables:141
  def build_filter_clause:120
  def build_search_clause:128
  def build_group_counts:187
  class NotSignedInError:28
  def note_global_used:131
  class TableCountCache:45
  def global_was_used:137
  class GlobalDbError:32
  class CountSnapshot:37
  class SqlBuildError:50
  def list_changes:138
  def build_select:148
  def build_delete:213
  def import_rows:127
  def list_tables:134
  def quote_ident:54
  def sql_literal:68
  def build_count:172
  def update_row:149
  method mark_dirty:57
  def list_rows:145
  method snapshot:74
  def request:63
  def upsert:109
  method record:61
  def query:102
  def sql:95
  def _fetch_global_counts:109
  def _extract_error:49
  其余: cli.py×1, client.py×1, count_cache.py×2, grid_query.py×4