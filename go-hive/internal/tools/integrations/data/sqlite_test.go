package data

// Parity-exempt: sqlite has no upstream Python module (it is a Go-side
// addition), so these are the definition tests for the module rather than a
// port check. They run against a real file: the module's whole point is that
// the read-only guarantee is enforced by the engine, not only by the guard, so
// a mocked engine would test nothing.

import (
	"context"
	"database/sql"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// sqliteFixture builds a database file the tool can only read.
func sqliteFixture(t *testing.T) string {
	t.Helper()
	path := filepath.Join(t.TempDir(), "fixture.db")
	db, err := sql.Open("sqlite", path)
	if err != nil {
		t.Fatalf("open fixture: %v", err)
	}
	defer db.Close()
	for _, statement := range []string{
		`CREATE TABLE claims (
			id     INTEGER PRIMARY KEY,
			name   TEXT NOT NULL,
			amount REAL,
			note   TEXT
		)`,
		`CREATE INDEX claims_name ON claims (name)`,
		`INSERT INTO claims (name, amount, note) VALUES ('alpha', 1.5, 'first')`,
		`INSERT INTO claims (name, amount, note) VALUES ('beta', NULL, NULL)`,
	} {
		if _, err := db.Exec(statement); err != nil {
			t.Fatalf("fixture %q: %v", statement, err)
		}
	}
	return path
}

func sqliteRegistry(t *testing.T, path string) *Registry {
	t.Helper()
	return NewDatabasesRegistry(WithGetenv(func(name string) string {
		if name == sqliteEnvPath {
			return path
		}
		return ""
	}))
}

// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLiteQueryReturnsRows(t *testing.T) {
	path := sqliteFixture(t)
	registry := sqliteRegistry(t, path)
	result := batch5ExecuteRegistry(t, registry, "sqlite", map[string]any{
		"action": "sqlite_query",
		"sql":    "SELECT id, name, amount FROM claims ORDER BY id",
	})
	batch5AssertNoError(t, result)
	if got := result["row_count"]; got != 2 {
		t.Fatalf("row_count = %v, want 2", got)
	}
	if got := result["truncated"]; got != false {
		t.Fatalf("truncated = %v, want false", got)
	}
	columns, _ := result["columns"].([]string)
	if strings.Join(columns, ",") != "id,name,amount" {
		t.Fatalf("columns = %v", columns)
	}
	rows, _ := result["rows"].([][]any)
	if len(rows) != 2 {
		t.Fatalf("rows = %v", rows)
	}
	if rows[0][1] != "alpha" {
		t.Fatalf("row 0 = %v", rows[0])
	}
	if rows[1][2] != nil {
		t.Fatalf("NULL amount = %v, want nil", rows[1][2])
	}
}

// TestSQLitePathArgumentOverridesEnv pins the "one host, several files" case:
// the per-call path must win over SQLITE_DB_PATH.
// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLitePathArgumentOverridesEnv(t *testing.T) {
	env := sqliteFixture(t)
	override := sqliteFixture(t)
	registry := sqliteRegistry(t, env)
	result := batch5ExecuteRegistry(t, registry, "sqlite", map[string]any{
		"action": "sqlite_query",
		"sql":    "SELECT count(*) FROM claims",
		"path":   override,
	})
	batch5AssertNoError(t, result)
	if got := result["row_count"]; got != 1 {
		t.Fatalf("row_count = %v, want 1", got)
	}
}

// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLiteQueryBindsPositionalParams(t *testing.T) {
	path := sqliteFixture(t)
	registry := sqliteRegistry(t, path)
	result := batch5ExecuteRegistry(t, registry, "sqlite", map[string]any{
		"action": "sqlite_query",
		"sql":    "SELECT name FROM claims WHERE name = ?",
		"params": []any{"beta"},
	})
	batch5AssertNoError(t, result)
	if got := result["row_count"]; got != 1 {
		t.Fatalf("row_count = %v, want 1", got)
	}
}

// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLiteListTables(t *testing.T) {
	registry := sqliteRegistry(t, sqliteFixture(t))
	result := batch5ExecuteRegistry(t, registry, "sqlite", map[string]any{"action": "sqlite_list_tables"})
	batch5AssertNoError(t, result)
	tables, _ := result["result"].([]any)
	if len(tables) != 1 {
		t.Fatalf("tables = %v", tables)
	}
	entry, _ := tables[0].(map[string]any)
	if entry["table"] != "claims" || entry["type"] != "table" {
		t.Fatalf("entry = %v", entry)
	}
}

// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLiteDescribeTable(t *testing.T) {
	registry := sqliteRegistry(t, sqliteFixture(t))
	result := batch5ExecuteRegistry(t, registry, "sqlite", map[string]any{
		"action": "sqlite_describe_table",
		"table":  "claims",
	})
	batch5AssertNoError(t, result)
	columns, _ := result["result"].([]any)
	if len(columns) != 4 {
		t.Fatalf("columns = %v", columns)
	}
	id, _ := columns[0].(map[string]any)
	if id["column"] != "id" || id["primary_key"] != true {
		t.Fatalf("id column = %v", id)
	}
	name, _ := columns[1].(map[string]any)
	if name["nullable"] != false {
		t.Fatalf("name nullable = %v, want false (NOT NULL)", name["nullable"])
	}
}

// TestSQLiteDescribeUnknownTableIsAnError: an empty PRAGMA result must not be
// reported as a table with zero columns.
// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLiteDescribeUnknownTableIsAnError(t *testing.T) {
	registry := sqliteRegistry(t, sqliteFixture(t))
	result := batch5ExecuteRegistry(t, registry, "sqlite", map[string]any{
		"action": "sqlite_describe_table",
		"table":  "nope",
	})
	batch5AssertErrorContains(t, result, "Table not found")
}

// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLiteListIndexes(t *testing.T) {
	registry := sqliteRegistry(t, sqliteFixture(t))
	result := batch5ExecuteRegistry(t, registry, "sqlite", map[string]any{
		"action": "sqlite_list_indexes",
		"table":  "claims",
	})
	batch5AssertNoError(t, result)
	indexes, _ := result["result"].([]any)
	if len(indexes) != 1 {
		t.Fatalf("indexes = %v", indexes)
	}
	index, _ := indexes[0].(map[string]any)
	if index["name"] != "claims_name" {
		t.Fatalf("index name = %v", index["name"])
	}
	columns, _ := index["columns"].([]string)
	if strings.Join(columns, ",") != "name" {
		t.Fatalf("index columns = %v", columns)
	}
}

// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLiteExplain(t *testing.T) {
	registry := sqliteRegistry(t, sqliteFixture(t))
	result := batch5ExecuteRegistry(t, registry, "sqlite", map[string]any{
		"action": "sqlite_explain",
		"sql":    "SELECT * FROM claims WHERE name = 'alpha'",
	})
	batch5AssertNoError(t, result)
	plan, _ := result["result"].([]any)
	if len(plan) == 0 {
		t.Fatalf("plan = %v", plan)
	}
}

// TestSQLiteGuardRejectsWrites: layer one, the shared SQL guard.
// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLiteGuardRejectsWrites(t *testing.T) {
	registry := sqliteRegistry(t, sqliteFixture(t))
	for _, statement := range []string{
		"INSERT INTO claims (name) VALUES ('x')",
		"UPDATE claims SET name = 'x'",
		"DELETE FROM claims",
		"DROP TABLE claims",
		"SELECT * FROM claims; SELECT 1",
	} {
		result := batch5ExecuteRegistry(t, registry, "sqlite", map[string]any{
			"action": "sqlite_query",
			"sql":    statement,
		})
		if _, failed := result["error"]; !failed {
			t.Fatalf("%q was accepted, want an error: %v", statement, result)
		}
	}
}

// TestSQLiteEngineRejectsWrites: layer two. Bypass the guard entirely and go
// through the same connection the tool uses; the engine must refuse.
// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLiteEngineRejectsWrites(t *testing.T) {
	path := sqliteFixture(t)
	db, err := sqliteOpen(context.Background(), path)
	if err != nil {
		t.Fatalf("sqliteOpen: %v", err)
	}
	defer db.Close()
	if _, err := db.Exec("INSERT INTO claims (name) VALUES ('x')"); err == nil {
		t.Fatal("engine accepted an INSERT on a read-only connection")
	}
	if _, err := db.Exec("DELETE FROM claims"); err == nil {
		t.Fatal("engine accepted a DELETE on a read-only connection")
	}
	// The fixture must be untouched.
	db2, err := sql.Open("sqlite", path)
	if err != nil {
		t.Fatalf("reopen: %v", err)
	}
	defer db2.Close()
	var count int
	if err := db2.QueryRow("SELECT count(*) FROM claims").Scan(&count); err != nil {
		t.Fatalf("count: %v", err)
	}
	if count != 2 {
		t.Fatalf("claims count = %d, want 2 (a write leaked through)", count)
	}
}

// TestSQLiteMissingFileIsNotCreated guards the trap that made a wrong path look
// like an empty database: opening a nonexistent file must not create it.
// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLiteMissingFileIsNotCreated(t *testing.T) {
	missing := filepath.Join(t.TempDir(), "absent.db")
	registry := sqliteRegistry(t, missing)
	result := batch5ExecuteRegistry(t, registry, "sqlite", map[string]any{
		"action": "sqlite_list_tables",
	})
	batch5AssertErrorContains(t, result, "not found")
	if _, err := os.Stat(missing); !os.IsNotExist(err) {
		t.Fatalf("the tool created %s (stat err = %v)", missing, err)
	}
}

// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLiteMissingPathCredential(t *testing.T) {
	registry := NewDatabasesRegistry(WithGetenv(func(string) string { return "" }))
	result := batch5ExecuteRegistry(t, registry, "sqlite", map[string]any{"action": "sqlite_list_tables"})
	batch5AssertErrorContains(t, result, "Missing required credential")
}

// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLitePathIsADirectory(t *testing.T) {
	registry := sqliteRegistry(t, t.TempDir())
	result := batch5ExecuteRegistry(t, registry, "sqlite", map[string]any{"action": "sqlite_list_tables"})
	batch5AssertErrorContains(t, result, "is a directory")
}

// TestSQLiteRowCapTruncates fills past the cap and checks the flag, because a
// silent cap would look like a complete answer.
// Parity-exempt: sqlite has no upstream Python module (Go-side addition); these are the module's definition tests against a real file (see the file header).
func TestSQLiteRowCapTruncates(t *testing.T) {
	path := filepath.Join(t.TempDir(), "big.db")
	db, err := sql.Open("sqlite", path)
	if err != nil {
		t.Fatalf("open: %v", err)
	}
	if _, err := db.Exec("CREATE TABLE t (n INTEGER)"); err != nil {
		t.Fatalf("create: %v", err)
	}
	for index := 0; index < sqliteMaxRows+10; index++ {
		if _, err := db.Exec("INSERT INTO t (n) VALUES (?)", index); err != nil {
			t.Fatalf("insert: %v", err)
		}
	}
	db.Close()

	registry := sqliteRegistry(t, path)
	result := batch5ExecuteRegistry(t, registry, "sqlite", map[string]any{
		"action": "sqlite_query",
		"sql":    "SELECT n FROM t",
	})
	batch5AssertNoError(t, result)
	if got := result["row_count"]; got != sqliteMaxRows {
		t.Fatalf("row_count = %v, want %d", got, sqliteMaxRows)
	}
	if got := result["truncated"]; got != true {
		t.Fatalf("truncated = %v, want true", got)
	}
}
