// SQLite integration (5 actions). The local half of the database family: where
// postgres/redis/mysql talk to a server, this opens a FILE.
//
// Three deliberate choices, all on the safety side:
//
//   - Read-only is enforced by construction rather than by a keyword guard
//     alone. The connection uses SQLite's `mode=ro` URI parameter AND issues
//     `PRAGMA query_only = ON`, so INSERT/UPDATE/DELETE, DDL, and any write to
//     a database pulled in through ATTACH all fail in the engine. The shared SQL
//     guard still runs first so the model gets the same error vocabulary as
//     postgres instead of a raw sqlite error.
//   - A missing file is an error, never a new database. os.Stat runs before the
//     open because `sqlite3 <path>` silently creates a 0-byte file; a caller
//     that mistypes a path would otherwise see "0 rows" and believe the table
//     is empty rather than that the path is wrong.
//   - The target resolves from SQLITE_DB_PATH, overridable per call with the
//     `path` argument. No dependency is added: modernc.org/sqlite is already
//     linked for the colony tracker.
package data

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"time"

	_ "modernc.org/sqlite"
)

const (
	sqliteMaxRows   = 1000
	sqliteModuleID  = "sqlite_tool"
	sqliteEnvPath   = "SQLITE_DB_PATH"
	sqliteBusyMS    = 5000
	sqliteSourceRef = "internal/tools/integrations/data/sqlite.go"
)

const sqliteMissingMessage = "Missing required credential: SQLite database file path (SQLITE_DB_PATH or the path argument)"

const sqliteHelpText = `Point the tool at a SQLite file:

SQLITE_DB_PATH=/absolute/path/to/database.db

or pass "path" on the call. The file must already exist and is opened
read-only — this tool cannot create, migrate or write a database.`

func sqliteMissingCredential() map[string]any {
	return map[string]any{
		"error":   sqliteMissingMessage,
		"help":    sqliteHelpText,
		"success": false,
	}
}

// sqliteResolvePath returns the database file to open. The per-call argument
// wins over the environment so one host can inspect several files; a relative
// argument resolves against the process working directory.
func sqliteResolvePath(rt *Runtime, input map[string]any) (string, map[string]any) {
	raw := strings.TrimSpace(stringArg(input, "path"))
	if raw == "" {
		raw = strings.TrimSpace(configuredToken(rt, sqliteModuleID, sqliteEnvPath))
	}
	if raw == "" {
		return "", sqliteMissingCredential()
	}
	if strings.HasPrefix(raw, "~/") {
		if home, err := os.UserHomeDir(); err == nil {
			raw = filepath.Join(home, raw[2:])
		}
	}
	absolute, err := filepath.Abs(raw)
	if err != nil {
		return "", databaseErr("Invalid SQLite path: " + err.Error())
	}
	info, err := os.Stat(absolute)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			// Not created on purpose: see the file header.
			return "", databaseErr(fmt.Sprintf(
				"SQLite database not found: %s (no file was created — check the path)", absolute,
			))
		}
		return "", databaseErr("Cannot stat SQLite database: " + err.Error())
	}
	if info.IsDir() {
		return "", databaseErr("SQLite path is a directory, not a database file: " + absolute)
	}
	return absolute, nil
}

// sqliteOpen opens the file read-only and pins the read-only session.
func sqliteOpen(ctx context.Context, absolute string) (*sql.DB, error) {
	dsn := url.URL{Scheme: "file", Path: absolute}
	query := dsn.Query()
	query.Set("mode", "ro")
	dsn.RawQuery = query.Encode()

	db, err := sql.Open("sqlite", dsn.String())
	if err != nil {
		return nil, err
	}
	// One connection: a read-only session is pointless if a second connection
	// can be opened without the pragma.
	db.SetMaxOpenConns(1)
	if _, err := db.ExecContext(ctx, fmt.Sprintf("PRAGMA busy_timeout = %d", sqliteBusyMS)); err != nil {
		db.Close()
		return nil, err
	}
	if _, err := db.ExecContext(ctx, "PRAGMA query_only = ON"); err != nil {
		db.Close()
		return nil, err
	}
	return db, nil
}

// sqliteRead runs one guarded statement against the resolved file.
func sqliteRead(ctx context.Context, rt *Runtime, input map[string]any, statement string, params []any, limit int) ([]string, [][]any, bool, map[string]any, error) {
	path, response := sqliteResolvePath(rt, input)
	if response != nil {
		return nil, nil, false, response, nil
	}
	db, err := sqliteOpen(ctx, path)
	if err != nil {
		return nil, nil, false, nil, err
	}
	defer db.Close()
	columns, rows, truncated, err := sqlQueryRows(ctx, db, statement, params, limit)
	if err != nil {
		return nil, nil, false, nil, err
	}
	return columns, rows, truncated, nil, nil
}

// ---------------------------------------------------------------- actions ---

// sqliteQuery runs a read-only statement. The SQL guard runs first so a WRITE
// is reported as "Only SELECT queries are allowed" rather than as a sqlite
// "attempt to write a readonly database".
func sqliteQuery(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
	cleaned, err := sqlReadOnlyGuard(stringArg(input, "sql"))
	if err != nil {
		return databaseErr(err.Error()), nil
	}
	start := time.Now()
	columns, rows, truncated, response, readErr := sqliteRead(
		ctx, rt, input, cleaned, sqlParamsArg(input["params"]), sqliteMaxRows,
	)
	if response != nil {
		return response, nil
	}
	if readErr != nil {
		return databaseErr("SQLite error while executing query: " + readErr.Error()), nil
	}
	return map[string]any{
		"columns":     columns,
		"rows":        rows,
		"row_count":   len(rows),
		"truncated":   truncated,
		"max_rows":    sqliteMaxRows,
		"duration_ms": time.Since(start).Milliseconds(),
		"success":     true,
	}, nil
}

func sqliteListTables(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
	const statement = `SELECT name, type
FROM sqlite_master
WHERE type IN ('table', 'view')
  AND name NOT LIKE 'sqlite_%'
ORDER BY name`
	_, rows, _, response, err := sqliteRead(ctx, rt, input, statement, nil, 0)
	if response != nil {
		return response, nil
	}
	if err != nil {
		return databaseErr("Failed to list tables: " + err.Error()), nil
	}
	tables := make([]any, 0, len(rows))
	for _, row := range rows {
		if len(row) < 2 {
			continue
		}
		tables = append(tables, map[string]any{"table": row[0], "type": row[1]})
	}
	return map[string]any{"result": tables, "success": true}, nil
}

func sqliteDescribeTable(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
	table := stringArg(input, "table")
	if table == "" {
		return databaseErr("table is required"), nil
	}
	columns, response, err := sqliteTableInfo(ctx, rt, input, table)
	if response != nil {
		return response, nil
	}
	if err != nil {
		return databaseErr("Failed to describe table: " + err.Error()), nil
	}
	return map[string]any{"table": table, "result": columns, "success": true}, nil
}

// sqliteTableInfo reads PRAGMA table_info, which is the only schema source that
// works without a second dependency on the sqlite_master DDL text.
func sqliteTableInfo(ctx context.Context, rt *Runtime, input map[string]any, table string) ([]any, map[string]any, error) {
	statement := "SELECT cid, name, type, \"notnull\", dflt_value, pk FROM pragma_table_info(?)"
	_, rows, _, response, err := sqliteRead(ctx, rt, input, statement, []any{table}, 0)
	if response != nil || err != nil {
		return nil, response, err
	}
	if len(rows) == 0 {
		return nil, databaseErr(fmt.Sprintf("Table not found: %s", table)), nil
	}
	out := make([]any, 0, len(rows))
	for _, row := range rows {
		if len(row) < 6 {
			continue
		}
		out = append(out, map[string]any{
			"column":      row[1],
			"type":        row[2],
			"nullable":    sqliteNullable(row[3]),
			"default":     row[4],
			"primary_key": sqlitePrimaryKey(row[5]),
			"position":    row[0],
		})
	}
	return out, nil, nil
}

func sqliteNullable(raw any) bool {
	number, ok := int64Value(raw)
	return !ok || number == 0
}

func sqlitePrimaryKey(raw any) bool {
	number, ok := int64Value(raw)
	return ok && number > 0
}

func sqliteListIndexes(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
	table := stringArg(input, "table")
	if table == "" {
		return databaseErr("table is required"), nil
	}
	statement := `SELECT name, "unique", origin, partial
FROM pragma_index_list(?)`
	_, rows, _, response, err := sqliteRead(ctx, rt, input, statement, []any{table}, 0)
	if response != nil {
		return response, nil
	}
	if err != nil {
		return databaseErr("Failed to list indexes: " + err.Error()), nil
	}
	indexes := make([]any, 0, len(rows))
	for _, row := range rows {
		if len(row) < 4 {
			continue
		}
		columns, _, _ := sqliteIndexColumns(ctx, rt, input, scalarString(row[0]))
		indexes = append(indexes, map[string]any{
			"name":    row[0],
			"unique":  row[1],
			"origin":  row[2],
			"partial": row[3],
			"columns": columns,
		})
	}
	return map[string]any{"table": table, "result": indexes, "success": true}, nil
}

// sqliteIndexColumns lists one index's columns in index order.
func sqliteIndexColumns(ctx context.Context, rt *Runtime, input map[string]any, index string) ([]string, map[string]any, error) {
	statement := "SELECT name FROM pragma_index_info(?) ORDER BY seqno"
	_, rows, _, response, err := sqliteRead(ctx, rt, input, statement, []any{index}, 0)
	if response != nil || err != nil {
		return nil, response, err
	}
	out := make([]string, 0, len(rows))
	for _, row := range rows {
		if len(row) > 0 {
			out = append(out, scalarString(row[0]))
		}
	}
	return out, nil, nil
}

func sqliteExplain(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
	cleaned, err := sqlReadOnlyGuard(stringArg(input, "sql"))
	if err != nil {
		return databaseErr(err.Error()), nil
	}
	_, rows, _, response, readErr := sqliteRead(ctx, rt, input, "EXPLAIN QUERY PLAN "+cleaned, nil, 0)
	if response != nil {
		return response, nil
	}
	if readErr != nil {
		return databaseErr("Failed to explain query: " + readErr.Error()), nil
	}
	plan := make([]any, 0, len(rows))
	for _, row := range rows {
		if len(row) > 0 {
			// EXPLAIN QUERY PLAN yields (id, parent, notused, detail).
			plan = append(plan, row[len(row)-1])
		}
	}
	return map[string]any{"result": plan, "success": true}, nil
}

// ---------------------------------------------------------------- catalog ---

var sqliteTool = &Tool{
	ID:          sqliteModuleID,
	Name:        "sqlite",
	DisplayName: "SQLite",
	Summary:     "SQLite read-only file integration (5 actions).",
	Actions: []Action{
		{
			Name:     "sqlite_query",
			Summary:  "Execute a read-only SELECT against a SQLite file.",
			Source:   sqliteSourceRef,
			Required: []string{"sql"},
			Params: map[string]any{
				"sql":    param("string"),
				"params": paramItems("array", "string"),
				"path":   param("string"),
			},
			Requires: []string{sqliteEnvPath},
		},
		{
			Name:     "sqlite_list_tables",
			Summary:  "List tables and views in a SQLite database.",
			Source:   sqliteSourceRef,
			Params:   map[string]any{"path": param("string")},
			Requires: []string{sqliteEnvPath},
		},
		{
			Name:     "sqlite_describe_table",
			Summary:  "Describe the columns of a SQLite table.",
			Source:   sqliteSourceRef,
			Required: []string{"table"},
			Params: map[string]any{
				"table": param("string"),
				"path":  param("string"),
			},
			Requires: []string{sqliteEnvPath},
		},
		{
			Name:     "sqlite_list_indexes",
			Summary:  "List indexes and their columns for a SQLite table.",
			Source:   sqliteSourceRef,
			Required: []string{"table"},
			Params: map[string]any{
				"table": param("string"),
				"path":  param("string"),
			},
			Requires: []string{sqliteEnvPath},
		},
		{
			Name:     "sqlite_explain",
			Summary:  "Explain the access plan of a SELECT.",
			Source:   sqliteSourceRef,
			Required: []string{"sql"},
			Params: map[string]any{
				"sql":  param("string"),
				"path": param("string"),
			},
			Requires: []string{sqliteEnvPath},
		},
	},
}

// sqliteImpls maps action names to handlers.
func sqliteImpls() map[string]ActionFunc {
	return map[string]ActionFunc{
		"sqlite_query":          sqliteQuery,
		"sqlite_list_tables":    sqliteListTables,
		"sqlite_describe_table": sqliteDescribeTable,
		"sqlite_list_indexes":   sqliteListIndexes,
		"sqlite_explain":        sqliteExplain,
	}
}
