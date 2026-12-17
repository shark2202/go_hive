package data

// Shared plumbing for the two driver-backed database modules (mysql, sqlite).
// The postgres module predates them and keeps its own pgwire path; these
// helpers exist so the two new modules cannot drift on the two things that
// matter: what a "read-only SELECT" means, and what a result row looks like.

import (
	"context"
	"database/sql"
	"fmt"
	"regexp"
	"time"
)

// sqlFileSinkPattern catches file I/O hidden inside a SELECT. pgValidateSQL
// already rejects mutation verbs, but it cannot see:
//
//	SELECT ... INTO OUTFILE '/tmp/x'    -- writes a file on the SERVER
//	SELECT LOAD_FILE('/etc/passwd')     -- reads a file on the SERVER
//
// Both start with SELECT and contain no forbidden verb, so a read-only guard
// that stops at verbs would pass them through.
var sqlFileSinkPattern = regexp.MustCompile(
	`(?i)\b(?:into\s+(?:out|dump)file|load_file|load_extension)\b`,
)

// sqlReadOnlyGuard is pgValidateSQL plus the file-sink forms. MySQL and SQLite
// share it so a query accepted by one is accepted by the other; the error text
// matches the postgres module's so a model sees one vocabulary.
func sqlReadOnlyGuard(sqlText string) (string, error) {
	cleaned, err := pgValidateSQL(sqlText)
	if err != nil {
		return "", err
	}
	if sqlFileSinkPattern.MatchString(cleaned) {
		return "", fmt.Errorf("Forbidden SQL keyword detected")
	}
	return cleaned, nil
}

// sqlParamsArg reads positional query parameters. MySQL and SQLite bind with
// '?', so the input is an array; an object is rejected by returning nil rather
// than by silently dropping the placeholders (a dropped parameter list turns a
// safe query into a full-table scan).
func sqlParamsArg(value any) []any {
	list := asSlice(value)
	if len(list) == 0 {
		return nil
	}
	out := make([]any, 0, len(list))
	for _, item := range list {
		out = append(out, item)
	}
	return out
}

// sqlQueryRows runs one statement and returns columns plus up to limit rows.
// limit <= 0 means no cap. truncated reports that the cap was hit, so a caller
// can tell "the table has 1000 rows" from "the table has more".
func sqlQueryRows(ctx context.Context, db *sql.DB, statement string, params []any, limit int) ([]string, [][]any, bool, error) {
	rows, err := db.QueryContext(ctx, statement, params...)
	if err != nil {
		return nil, nil, false, err
	}
	defer rows.Close()

	columns, err := rows.Columns()
	if err != nil {
		return nil, nil, false, err
	}
	types, err := rows.ColumnTypes()
	if err != nil {
		return nil, nil, false, err
	}
	typeNames := make([]string, len(types))
	for index, columnType := range types {
		typeNames[index] = columnType.DatabaseTypeName()
	}

	out := make([][]any, 0, 16)
	truncated := false
	for rows.Next() {
		if limit > 0 && len(out) >= limit {
			// One extra row proves the result was cut; consume nothing more.
			truncated = true
			break
		}
		scan := make([]any, len(columns))
		holders := make([]any, len(columns))
		for index := range scan {
			holders[index] = &scan[index]
		}
		if err := rows.Scan(holders...); err != nil {
			return nil, nil, false, err
		}
		for index := range scan {
			scan[index] = sqlRowValue(scan[index], typeNames[index])
		}
		out = append(out, scan)
	}
	if err := rows.Err(); err != nil {
		return nil, nil, false, err
	}
	return columns, out, truncated, nil
}

// sqlRowValue normalises a scanned cell into something encoding/json can
// render. MySQL's text protocol hands every column back as []byte, so the
// column type decides whether it stays a string or becomes a number.
func sqlRowValue(raw any, typeName string) any {
	switch typed := raw.(type) {
	case nil:
		return nil
	case time.Time:
		return typed.Format(time.RFC3339Nano)
	case []byte:
		text := string(typed)
		switch typeName {
		case "TINYINT", "SMALLINT", "MEDIUMINT", "INT", "INTEGER", "BIGINT", "UNSIGNED BIGINT", "YEAR":
			var number int64
			if _, err := fmt.Sscan(text, &number); err == nil {
				return number
			}
		case "DECIMAL", "NUMERIC", "FLOAT", "DOUBLE", "REAL":
			var number float64
			if _, err := fmt.Sscan(text, &number); err == nil {
				return number
			}
		}
		return text
	default:
		return typed
	}
}
