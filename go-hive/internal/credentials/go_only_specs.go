package credentials

// GoOnlyCredentialSpecs are the settings rows for tools this port added and the
// upstream Python registry has no module for.
//
// They live OUTSIDE GeneratedCredentialSpecs on purpose. That table is a
// projection of tools/src/aden_tools/credentials (118 credential ids across 85
// modules, fingerprinted by GeneratedSpecsDigest), and a hand edit inside it is
// destroyed the next time gen_credential_specs.py runs. The
// /api/credentials/specs route appends this slice instead, so a settings row
// and its credential-store → environment binding exist without touching the
// generated table or its parity counters.
//
// This is a deliberate, documented divergence from the Python settings surface:
// anything added here is a row the upstream dashboard does not have. Keep it to
// credentials that belong to a tool only this port ships.
//
// Note the two shapes: MYSQL_DSN carries a password (real key material, which
// is why it belongs in the encrypted store), while SQLITE_DB_PATH is a file
// path. The path is listed here only because there is no generic tool-settings
// surface to put it on — the description says so, so nobody rotates it as if it
// were a secret.
var GoOnlyCredentialSpecs = []GeneratedCredentialSpec{
	{
		Name:         "mysql",
		CredentialID: "mysql",
		EnvVar:       "MYSQL_DSN",
		Description:  "MySQL connection string (user:***@tcp(host:3306)/db)",
		HelpURL:      "https://github.com/go-sql-driver/mysql#dsn-data-source-name",
		APIKeyInstructions: `Provide a MySQL connection string in go-sql-driver form:

user:***@tcp(host:3306)/database

Example:
readonly:***@tcp(localhost:3306)/mydb?parseTime=true

The database user should have read-only permissions. multiStatements,
allowAllFiles and localInfile are rejected: the tool is read-only.`,
		Tools: []string{
			"mysql_query",
			"mysql_list_schemas",
			"mysql_list_tables",
			"mysql_describe_table",
			"mysql_explain",
			"mysql_get_table_stats",
			"mysql_list_indexes",
			"mysql_get_foreign_keys",
		},
		DirectAPIKeySupported: true,
		CredentialKey:         "database_url",
		SourceModule:          "internal/tools/integrations/data/mysql.go",
	},
	{
		Name:         "sqlite",
		CredentialID: "sqlite",
		EnvVar:       "SQLITE_DB_PATH",
		Description:  "SQLite database file path (read-only, not a secret)",
		HelpURL:      "https://www.sqlite.org/uri.html",
		APIKeyInstructions: `Provide the absolute path of a SQLite database file:

/absolute/path/to/database.db

The file must already exist: the tool opens it read-only and never creates one.
A per-call "path" argument overrides this value, so a single session can inspect
several files.`,
		Tools: []string{
			"sqlite_query",
			"sqlite_list_tables",
			"sqlite_describe_table",
			"sqlite_list_indexes",
			"sqlite_explain",
		},
		DirectAPIKeySupported: true,
		CredentialKey:         "db_path",
		SourceModule:          "internal/tools/integrations/data/sqlite.go",
	},
}
