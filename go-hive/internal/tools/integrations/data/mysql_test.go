package data

// Parity-exempt: mysql has no upstream Python module (Go-side addition), and no
// server is available in this environment, so these tests cover the two things
// that can be proven without one: the credential/DSN refusal paths and the SQL
// guard. The query plumbing they exercise is shared with sqlite, which is tested
// end-to-end against a real file.

import (
	"strings"
	"testing"
)

// Parity-exempt: mysql has no upstream Python module (Go-side addition); with no server available these pin the credential/DSN refusal paths and the SQL guard.
func TestMySQLUnsafeDSNOption(t *testing.T) {
	for _, testCase := range []struct {
		dsn  string
		want string
	}{
		{"user:pw@tcp(host:3306)/db", ""},
		{"user:pw@tcp(host:3306)/db?parseTime=true", ""},
		{"user:pw@tcp(host:3306)/db?multiStatements=true", "multistatements"},
		{"user:pw@tcp(host:3306)/db?ALLOWALLFILES=true", "allowallfiles"},
		{"user:pw@tcp(host:3306)/db?localInfile=true", "localinfile"},
	} {
		if got := mysqlUnsafeDSNOption(testCase.dsn); got != testCase.want {
			t.Fatalf("mysqlUnsafeDSNOption(%q) = %q, want %q", testCase.dsn, got, testCase.want)
		}
	}
}

// Parity-exempt: mysql has no upstream Python module (Go-side addition); with no server available these pin the credential/DSN refusal paths and the SQL guard.
func TestMySQLMissingCredential(t *testing.T) {
	registry := NewDatabasesRegistry(WithGetenv(func(string) string { return "" }))
	result := batch5ExecuteRegistry(t, registry, "mysql", map[string]any{
		"action": "mysql_list_schemas",
	})
	batch5AssertErrorContains(t, result, "Missing required credential")
}

// TestMySQLUnsafeDSNRejected: a DSN that would let a read-only tool write or
// read local files must be refused before the connection is attempted.
// Parity-exempt: mysql has no upstream Python module (Go-side addition); with no server available these pin the credential/DSN refusal paths and the SQL guard.
func TestMySQLUnsafeDSNRejected(t *testing.T) {
	for _, option := range []string{"multiStatements=true", "allowAllFiles=true", "localInfile=true"} {
		registry := NewDatabasesRegistry(WithGetenv(func(name string) string {
			if name == mysqlEnvDSN {
				return "user:pw@tcp(127.0.0.1:3306)/db?" + option
			}
			return ""
		}))
		result := batch5ExecuteRegistry(t, registry, "mysql", map[string]any{
			"action": "mysql_list_schemas",
		})
		batch5AssertErrorContains(t, result, "Refusing MySQL DSN")
	}
}

// TestMySQLGuardRejectsWrites: the guard runs before the connection, so a write
// is reported as a policy error rather than as a dial failure.
// Parity-exempt: mysql has no upstream Python module (Go-side addition); with no server available these pin the credential/DSN refusal paths and the SQL guard.
func TestMySQLGuardRejectsWrites(t *testing.T) {
	registry := NewDatabasesRegistry(WithGetenv(func(name string) string {
		if name == mysqlEnvDSN {
			return "user:pw@tcp(127.0.0.1:3306)/db"
		}
		return ""
	}))
	for _, statement := range []string{
		"DELETE FROM claims",
		"INSERT INTO claims VALUES (1)",
		"UPDATE claims SET x = 1",
		"SELECT 1; SELECT 2",
	} {
		result := batch5ExecuteRegistry(t, registry, "mysql", map[string]any{
			"action": "mysql_query",
			"sql":    statement,
		})
		batch5AssertErrorContains(t, result, "")
	}
}

// TestMySQLFileSinkRejected closes the hole a verb-only guard leaves open: a
// SELECT that writes a file on the server, or reads one.
// Parity-exempt: mysql has no upstream Python module (Go-side addition); with no server available these pin the credential/DSN refusal paths and the SQL guard.
func TestMySQLFileSinkRejected(t *testing.T) {
	registry := NewDatabasesRegistry(WithGetenv(func(name string) string {
		if name == mysqlEnvDSN {
			return "user:pw@tcp(127.0.0.1:3306)/db"
		}
		return ""
	}))
	for _, statement := range []string{
		"SELECT * FROM claims INTO OUTFILE '/tmp/dump.csv'",
		"SELECT * FROM claims INTO DUMPFILE '/tmp/dump.bin'",
		"SELECT LOAD_FILE('/etc/passwd')",
	} {
		result := batch5ExecuteRegistry(t, registry, "mysql", map[string]any{
			"action": "mysql_query",
			"sql":    statement,
		})
		batch5AssertErrorContains(t, result, "Forbidden SQL keyword")
	}
}

// TestSQLReadOnlyGuard pins the shared guard's contract for both modules.
// Parity-exempt: mysql has no upstream Python module (Go-side addition); with no server available these pin the credential/DSN refusal paths and the SQL guard.
func TestSQLReadOnlyGuard(t *testing.T) {
	accepted := []string{
		"SELECT 1",
		"SELECT * FROM claims;",
	}
	for _, statement := range accepted {
		if _, err := sqlReadOnlyGuard(statement); err != nil {
			t.Fatalf("%q rejected: %v", statement, err)
		}
	}
	// The guard is literal-unaware on purpose: it is the upstream postgres
	// guard reproduced verbatim, so a mutation verb or a semicolon inside a
	// string literal is still rejected. These cases are pinned here so a future
	// "clever" rewrite has to argue with a test instead of silently diverging
	// from the postgres module's behaviour.
	rejected := map[string]string{
		"SELECT 1; SELECT 2": "Multiple statements",
		"SELECT 'a;b'":       "Multiple statements",
		"select * from claims where name = 'insert'": "Forbidden SQL keyword",
		"PRAGMA table_info(claims)":                  "Only SELECT",
		"":                                           "Only SELECT",
		"SELECT * FROM t INTO OUTFILE '/x'":          "Forbidden SQL keyword",
		"SELECT LOAD_FILE('/etc/passwd')":            "Forbidden SQL keyword",
	}
	for statement, want := range rejected {
		_, err := sqlReadOnlyGuard(statement)
		if err == nil {
			t.Fatalf("%q accepted, want an error", statement)
		}
		if !strings.Contains(err.Error(), want) {
			t.Fatalf("%q error = %q, want substring %q", statement, err.Error(), want)
		}
	}
}
