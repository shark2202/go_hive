// MySQL integration (8 actions). Same shape as the postgres module — read-only
// query plus schema introspection — with one structural difference: the
// transport is a driver, not a hand-written protocol.
//
// Why a driver here when postgres speaks pgwire directly: PostgreSQL auth in
// this port covers trust / cleartext / MD5 / SCRAM-SHA-256, all of which fit in
// a few hundred lines. MySQL needs mysql_native_password plus
// caching_sha2_password (RSA key exchange over a plain socket, TLS upgrade),
// auth-switch mid-handshake and multi-result handling. A bug there is not a
// wrong answer, it is an authentication bypass, so this module uses
// database/sql with github.com/go-sql-driver/mysql. This is the only dependency
// the database family adds.
//
// Read-only is enforced twice, matching postgres:
//
//  1. the shared SQL guard rejects mutation verbs, multiple statements and
//     non-SELECT verbs;
//  2. every connection issues SET SESSION TRANSACTION READ ONLY (best effort:
//     some managed proxies reject it, and the guard stays the primary control).
//
// The guard additionally rejects SELECT-level file sinks, because a "read-only"
// SELECT can still write a file on the server:
//
//	SELECT ... INTO OUTFILE '/tmp/x'
//	SELECT LOAD_FILE('/etc/passwd')
package data

import (
	"context"
	"database/sql"
	"fmt"
	"strings"
	"time"

	_ "github.com/go-sql-driver/mysql"
)

const (
	mysqlMaxRows   = 1000
	mysqlModuleID  = "mysql_tool"
	mysqlEnvDSN    = "MYSQL_DSN"
	mysqlSourceRef = "internal/tools/integrations/data/mysql.go"
)

const mysqlMissingMessage = "Missing required credential: MySQL DSN (mysql://user:***@host:port/database)"

const mysqlHelpText = `Provide a MySQL connection string in go-sql-driver form:

MYSQL_DSN=user:***@tcp(host:3306)/database

Example:
MYSQL_DSN=readonly:***@tcp(localhost:3306)/mydb?parseTime=true

The database user should have read-only permissions. The DSN must not enable
multiStatements, allowAllFiles or localInfile — this module rejects those.`

func mysqlMissingCredential() map[string]any {
	return map[string]any{
		"error":   mysqlMissingMessage,
		"help":    mysqlHelpText,
		"success": false,
	}
}

// mysqlUnsafeDSNOption names the driver option that would let a read-only DSN
// write (multiStatements) or read local files (allowAllFiles, localInfile).
// The DSN is the trust boundary for this module, so it is checked rather than
// trusted: a tool advertised as read-only must not become a file reader because
// of a copied connection string.
func mysqlUnsafeDSNOption(dsn string) string {
	lowered := strings.ToLower(dsn)
	for _, option := range []string{"multistatements=true", "allowallfiles=true", "localinfile=true"} {
		if strings.Contains(lowered, option) {
			return strings.SplitN(option, "=", 2)[0]
		}
	}
	return ""
}

// mysqlOpen resolves the DSN and returns a live read-only session.
func mysqlOpen(ctx context.Context, rt *Runtime) (*sql.DB, map[string]any, error) {
	dsn := strings.TrimSpace(configuredToken(rt, mysqlModuleID, mysqlEnvDSN))
	if dsn == "" {
		return nil, mysqlMissingCredential(), nil
	}
	if unsafe := mysqlUnsafeDSNOption(dsn); unsafe != "" {
		return nil, databaseErr(fmt.Sprintf(
			"Refusing MySQL DSN: %s would break the read-only guarantee of this tool", unsafe,
		)), nil
	}
	db, err := sql.Open("mysql", dsn)
	if err != nil {
		return nil, nil, err
	}
	// One connection so the SESSION-level read-only below is the one the query
	// runs on; database/sql would otherwise be free to pick another.
	db.SetMaxOpenConns(1)
	if err := db.PingContext(ctx); err != nil {
		db.Close()
		return nil, nil, err
	}
	// Best effort: MariaDB and several managed proxies accept this, older
	// servers may not. The SQL guard above stays the primary control.
	_, _ = db.ExecContext(ctx, "SET SESSION TRANSACTION READ ONLY")
	return db, nil, nil
}

// mysqlRead runs one statement and closes the session.
func mysqlRead(ctx context.Context, rt *Runtime, statement string, params []any, limit int) ([]string, [][]any, bool, map[string]any, error) {
	db, response, err := mysqlOpen(ctx, rt)
	if response != nil || err != nil {
		return nil, nil, false, response, err
	}
	defer db.Close()
	columns, rows, truncated, err := sqlQueryRows(ctx, db, statement, params, limit)
	if err != nil {
		return nil, nil, false, nil, err
	}
	return columns, rows, truncated, nil, nil
}

// mysqlSchemaOr returns the input schema, defaulting the way postgres does.
func mysqlSchemaOr(input map[string]any, fallback string) string {
	if schema := stringArg(input, "schema"); schema != "" {
		return schema
	}
	return fallback
}

// ---------------------------------------------------------------- actions ---

func mysqlQuery(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
	cleaned, err := sqlReadOnlyGuard(stringArg(input, "sql"))
	if err != nil {
		return databaseErr(err.Error()), nil
	}
	start := time.Now()
	columns, rows, truncated, response, readErr := mysqlRead(
		ctx, rt, cleaned, sqlParamsArg(input["params"]), mysqlMaxRows,
	)
	if response != nil {
		return response, nil
	}
	if readErr != nil {
		if isTimeout(ctx, readErr) {
			return databaseErr("Query timed out"), nil
		}
		return databaseErr("Database error while executing query: " + readErr.Error()), nil
	}
	return map[string]any{
		"columns":     columns,
		"rows":        rows,
		"row_count":   len(rows),
		"truncated":   truncated,
		"max_rows":    mysqlMaxRows,
		"duration_ms": time.Since(start).Milliseconds(),
		"success":     true,
	}, nil
}

func mysqlListSchemas(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
	const statement = `SELECT schema_name FROM information_schema.SCHEMATA ORDER BY schema_name`
	_, rows, _, response, err := mysqlRead(ctx, rt, statement, nil, 0)
	if response != nil {
		return response, nil
	}
	if err != nil {
		return databaseErr("Failed to list schemas: " + err.Error()), nil
	}
	schemas := make([]any, 0, len(rows))
	for _, row := range rows {
		if len(row) > 0 {
			schemas = append(schemas, row[0])
		}
	}
	return map[string]any{"result": schemas, "success": true}, nil
}

func mysqlListTables(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
	statement := `SELECT table_schema, table_name
FROM information_schema.TABLES
WHERE table_type = 'BASE TABLE'`
	var params []any
	if schema := stringArg(input, "schema"); schema != "" {
		statement += " AND table_schema = ?"
		params = []any{schema}
	}
	statement += " ORDER BY table_schema, table_name"
	_, rows, _, response, err := mysqlRead(ctx, rt, statement, params, 0)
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
		tables = append(tables, map[string]any{"schema": row[0], "table": row[1]})
	}
	return map[string]any{"result": tables, "success": true}, nil
}

func mysqlDescribeTable(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
	schema, table := stringArg(input, "schema"), stringArg(input, "table")
	if schema == "" || table == "" {
		return databaseErr("schema and table are required"), nil
	}
	const statement = `SELECT
    column_name,
    column_type,
    is_nullable,
    column_default
FROM information_schema.COLUMNS
WHERE table_schema = ?
  AND table_name = ?
ORDER BY ordinal_position`
	_, rows, _, response, err := mysqlRead(ctx, rt, statement, []any{schema, table}, 0)
	if response != nil {
		return response, nil
	}
	if err != nil {
		return databaseErr("Failed to describe table: " + err.Error()), nil
	}
	columns := make([]any, 0, len(rows))
	for _, row := range rows {
		if len(row) < 4 {
			continue
		}
		columns = append(columns, map[string]any{
			"column":   row[0],
			"type":     row[1],
			"nullable": row[2],
			"default":  row[3],
		})
	}
	return map[string]any{"schema": schema, "table": table, "result": columns, "success": true}, nil
}

func mysqlExplain(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
	cleaned, err := sqlReadOnlyGuard(stringArg(input, "sql"))
	if err != nil {
		return databaseErr(err.Error()), nil
	}
	_, rows, _, response, readErr := mysqlRead(ctx, rt, "EXPLAIN "+cleaned, nil, 0)
	if response != nil {
		return response, nil
	}
	if readErr != nil {
		return databaseErr("Failed to explain query: " + readErr.Error()), nil
	}
	// EXPLAIN yields structured rows, not a text plan; return them as-is.
	return map[string]any{"result": rows, "success": true}, nil
}

func mysqlGetTableStats(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
	schema := mysqlSchemaOr(input, "")
	if schema == "" {
		return databaseErr("schema is required"), nil
	}
	const statement = `SELECT
    table_name,
    table_rows,
    ROUND(data_length / 1024 / 1024, 2) AS data_mb,
    ROUND(index_length / 1024 / 1024, 2) AS index_mb,
    data_length + index_length AS total_bytes
FROM information_schema.TABLES
WHERE table_schema = ?
  AND table_type = 'BASE TABLE'
ORDER BY data_length + index_length DESC`
	_, rows, _, response, err := mysqlRead(ctx, rt, statement, []any{schema}, 0)
	if response != nil {
		return response, nil
	}
	if err != nil {
		return databaseErr("Failed to get table stats: " + err.Error()), nil
	}
	stats := make([]any, 0, len(rows))
	for _, row := range rows {
		if len(row) < 5 {
			continue
		}
		stats = append(stats, map[string]any{
			"table":          row[0],
			"estimated_rows": row[1],
			"data_mb":        row[2],
			"index_mb":       row[3],
			"total_bytes":    row[4],
		})
	}
	return map[string]any{"schema": schema, "result": stats, "success": true}, nil
}

func mysqlListIndexes(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
	schema, table := stringArg(input, "schema"), stringArg(input, "table")
	if schema == "" || table == "" {
		return databaseErr("schema and table are required"), nil
	}
	const statement = `SELECT
    index_name,
    GROUP_CONCAT(column_name ORDER BY seq_in_index) AS columns,
    IF(non_unique = 0, 'YES', 'NO') AS is_unique,
    IF(index_name = 'PRIMARY', 'YES', 'NO') AS is_primary,
    index_type,
    MAX(cardinality) AS cardinality
FROM information_schema.STATISTICS
WHERE table_schema = ?
  AND table_name = ?
GROUP BY index_name, non_unique, index_type
ORDER BY index_name`
	_, rows, _, response, err := mysqlRead(ctx, rt, statement, []any{schema, table}, 0)
	if response != nil {
		return response, nil
	}
	if err != nil {
		return databaseErr("Failed to list indexes: " + err.Error()), nil
	}
	indexes := make([]any, 0, len(rows))
	for _, row := range rows {
		if len(row) < 6 {
			continue
		}
		indexes = append(indexes, map[string]any{
			"name":        row[0],
			"columns":     row[1],
			"unique":      row[2],
			"primary":     row[3],
			"type":        row[4],
			"cardinality": row[5],
		})
	}
	return map[string]any{"schema": schema, "table": table, "result": indexes, "success": true}, nil
}

func mysqlGetForeignKeys(ctx context.Context, rt *Runtime, input map[string]any) (any, error) {
	schema, table := stringArg(input, "schema"), stringArg(input, "table")
	if schema == "" || table == "" {
		return databaseErr("schema and table are required"), nil
	}
	const outgoingSQL = `SELECT
    constraint_name,
    column_name,
    referenced_table_schema,
    referenced_table_name,
    referenced_column_name
FROM information_schema.KEY_COLUMN_USAGE
WHERE table_schema = ?
  AND table_name = ?
  AND referenced_table_name IS NOT NULL
ORDER BY constraint_name`
	const incomingSQL = `SELECT
    constraint_name,
    table_schema,
    table_name,
    column_name,
    referenced_column_name
FROM information_schema.KEY_COLUMN_USAGE
WHERE referenced_table_schema = ?
  AND referenced_table_name = ?
ORDER BY constraint_name`
	_, outRows, _, outResponse, outErr := mysqlRead(ctx, rt, outgoingSQL, []any{schema, table}, 0)
	if outResponse != nil {
		return outResponse, nil
	}
	if outErr != nil {
		return databaseErr("Failed to get foreign keys: " + outErr.Error()), nil
	}
	_, inRows, _, inResponse, inErr := mysqlRead(ctx, rt, incomingSQL, []any{schema, table}, 0)
	if inResponse != nil {
		return inResponse, nil
	}
	if inErr != nil {
		return databaseErr("Failed to get foreign keys: " + inErr.Error()), nil
	}

	out := make([]any, 0, len(outRows))
	for _, row := range outRows {
		if len(row) < 5 {
			continue
		}
		out = append(out, map[string]any{
			"constraint":        row[0],
			"column":            row[1],
			"references_schema": row[2],
			"references_table":  row[3],
			"references_column": row[4],
		})
	}
	in := make([]any, 0, len(inRows))
	for _, row := range inRows {
		if len(row) < 5 {
			continue
		}
		in = append(in, map[string]any{
			"constraint":        row[0],
			"source_schema":     row[1],
			"source_table":      row[2],
			"source_column":     row[3],
			"referenced_column": row[4],
		})
	}
	return map[string]any{
		"schema":   schema,
		"table":    table,
		"outgoing": out,
		"incoming": in,
		"success":  true,
	}, nil
}

// ---------------------------------------------------------------- catalog ---

var mysqlTool = &Tool{
	ID:          mysqlModuleID,
	Name:        "mysql",
	DisplayName: "MySQL",
	Summary:     "MySQL read-only integration (8 actions).",
	Actions: []Action{
		{
			Name:     "mysql_query",
			Summary:  "Execute a read-only SELECT query.",
			Source:   mysqlSourceRef,
			Required: []string{"sql"},
			Params: map[string]any{
				"sql":    param("string"),
				"params": paramItems("array", "string"),
			},
			Requires: []string{mysqlEnvDSN},
		},
		{
			Name:     "mysql_list_schemas",
			Summary:  "List all schemas (databases) on the server.",
			Source:   mysqlSourceRef,
			Params:   map[string]any{},
			Requires: []string{mysqlEnvDSN},
		},
		{
			Name:     "mysql_list_tables",
			Summary:  "List tables, optionally filtered by schema.",
			Source:   mysqlSourceRef,
			Params:   map[string]any{"schema": paramDefault("string", "")},
			Requires: []string{mysqlEnvDSN},
		},
		{
			Name:     "mysql_describe_table",
			Summary:  "Describe the columns of a table.",
			Source:   mysqlSourceRef,
			Required: []string{"schema", "table"},
			Params: map[string]any{
				"schema": param("string"),
				"table":  param("string"),
			},
			Requires: []string{mysqlEnvDSN},
		},
		{
			Name:     "mysql_explain",
			Summary:  "Explain the execution plan of a query.",
			Source:   mysqlSourceRef,
			Required: []string{"sql"},
			Params:   map[string]any{"sql": param("string")},
			Requires: []string{mysqlEnvDSN},
		},
		{
			Name:     "mysql_get_table_stats",
			Summary:  "Get estimated row counts and sizes for tables in a schema.",
			Source:   mysqlSourceRef,
			Required: []string{"schema"},
			Params:   map[string]any{"schema": paramDefault("string", "")},
			Requires: []string{mysqlEnvDSN},
		},
		{
			Name:     "mysql_list_indexes",
			Summary:  "List indexes on a table.",
			Source:   mysqlSourceRef,
			Required: []string{"schema", "table"},
			Params: map[string]any{
				"schema": param("string"),
				"table":  param("string"),
			},
			Requires: []string{mysqlEnvDSN},
		},
		{
			Name:     "mysql_get_foreign_keys",
			Summary:  "Get outgoing and incoming foreign keys for a table.",
			Source:   mysqlSourceRef,
			Required: []string{"schema", "table"},
			Params: map[string]any{
				"schema": param("string"),
				"table":  param("string"),
			},
			Requires: []string{mysqlEnvDSN},
		},
	},
}

// mysqlImpls maps the action names to handlers.
func mysqlImpls() map[string]ActionFunc {
	return map[string]ActionFunc{
		"mysql_query":            mysqlQuery,
		"mysql_list_schemas":     mysqlListSchemas,
		"mysql_list_tables":      mysqlListTables,
		"mysql_describe_table":   mysqlDescribeTable,
		"mysql_explain":          mysqlExplain,
		"mysql_get_table_stats":  mysqlGetTableStats,
		"mysql_list_indexes":     mysqlListIndexes,
		"mysql_get_foreign_keys": mysqlGetForeignKeys,
	}
}
