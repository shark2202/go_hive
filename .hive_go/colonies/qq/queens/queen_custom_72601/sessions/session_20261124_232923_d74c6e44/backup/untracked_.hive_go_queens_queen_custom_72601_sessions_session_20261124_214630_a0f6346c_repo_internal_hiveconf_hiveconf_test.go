package hiveconf

import (
	"encoding/json"
	"strings"
	"testing"
)

// Parity: framework/config.py's numeric readers return the JSON value as-is.
// Python accepts 8192.0 and bool (bool is an int subclass); the Go reader must
// not silently fall back to the catalog/default for those spellings.
func TestJSONIntAcceptsPythonNumberSpellings(t *testing.T) {
	cases := []struct {
		name  string
		input string
		want  int
		ok    bool
	}{
		{"integer", `7`, 7, true},
		{"float with zero fraction", `8192.0`, 8192, true},
		{"exponent", `8.192e3`, 8192, true},
		{"true", `true`, 1, true},
		{"false", `false`, 0, true},
		{"fractional float", `8.5`, 0, false},
		{"string", `"7"`, 0, false},
		{"null", `null`, 0, false},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			var value any
			decoder := json.NewDecoder(strings.NewReader(testCase.input))
			decoder.UseNumber()
			if err := decoder.Decode(&value); err != nil {
				t.Fatalf("decode %s: %v", testCase.input, err)
			}
			got, ok := JSONInt(value)
			if ok != testCase.ok || (ok && got != testCase.want) {
				t.Fatalf("JSONInt(%s) = (%d, %v), want (%d, %v)", testCase.input, got, ok, testCase.want, testCase.ok)
			}
		})
	}
}
