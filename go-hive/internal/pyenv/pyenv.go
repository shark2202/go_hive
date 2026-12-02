// Package pyenv parses environment overrides with the *Python* semantics the
// upstream runtime uses, so a Go reader resolves the same value the reference
// implementation would for the same environment.
//
// Upstream's helpers are thin wrappers around the Python builtins:
//
//	def _env_int(name: str, default: int) -> int:
//	    try:
//	        return int(os.environ.get(name, str(default)))
//	    except ValueError:
//	        return default
//
// Python's int()/float() are more permissive than strconv.Atoi: they strip
// surrounding whitespace, accept a leading sign, allow single underscores
// between digits ("1_000"), value every Unicode decimal digit (Nd) as its
// ASCII equivalent ("٣" == 3), and a float accepts exponents, "inf" and "nan".
// These helpers mirror that accept/settle behaviour exactly:
//
//   - unset            -> def
//   - empty/whitespace -> def (int("") raises ValueError upstream)
//   - unparsable       -> def (the upstream except ValueError branch)
//   - parsed           -> the parsed value
//
// They are deliberately per-call readers (no package-level caching): upstream
// resolves many of these at import, but a live override must be visible to a
// long-running Go process, and the resolved *values* stay identical.
package pyenv

import (
	"fmt"
	"math"
	"os"
	"strconv"
	"strings"
	"unicode"
)

// uvPythonHomeMarker is the variable uv's Windows launcher writes beside
// PYTHONHOME so an interpreter can tell the value its launcher set from one the
// user set (astral-sh/uv#17821, until #19199 stopped writing it).
const uvPythonHomeMarker = "UV_INTERNAL__PYTHONHOME"

// DropLauncherPythonHome removes the PYTHONHOME uv's launcher set for this
// interpreter, and the marker that identifies it. Every process Hive starts
// inherits that value; an MCP server uvx runs on another Python version then
// loads this interpreter's standard library and dies at import
// (AssertionError: SRE module mismatch). A PYTHONHOME the user set is kept.
//
// It is called once before Hive starts any child process, matching upstream's
// framework/cli.py::main call to core/framework/utils/python_env.py.
//
// Returns whether it removed anything.
//
// Parity: framework/utils/python_env.py::drop_launcher_pythonhome
func DropLauncherPythonHome() bool {
	home, ok := os.LookupEnv("PYTHONHOME")
	if !ok || os.Getenv(uvPythonHomeMarker) != home {
		return false
	}
	os.Unsetenv("PYTHONHOME")
	os.Unsetenv(uvPythonHomeMarker)
	return true
}

// Int mirrors Python int(os.environ.get(name, str(def))).
func Int(name string, def int) int {
	raw, ok := os.LookupEnv(name)
	if !ok {
		return def
	}
	value, ok := parseInt(raw)
	if !ok {
		return def
	}
	return value
}

// ParseInt exposes the Python-int accept rule for callers that mirror a raise
// (upstream `int(os.environ[...])` with no except) instead of a fallback.
func ParseInt(raw string) (int, bool) { return parseInt(raw) }

// DigitsInt mirrors the stricter gate upstream uses for HIVE_MAX_ITER:
//
//	_iter_cap = os.environ.get("HIVE_MAX_ITER")
//	_default_max_iter = int(_iter_cap) if (_iter_cap and _iter_cap.isdigit()) else 999_999
//
// Unlike Int, it does not trim surrounding whitespace, accept a sign or
// underscores, or parse a float: only a non-empty run of decimal digits
// settles. Decimal digits include every Unicode Nd code point, exactly as
// CPython's int() does; "٣٤" therefore parses as 34. The parsed value may be
// zero; callers that require a positive cap (the Go loop configs treat <=0 as
// "unset") apply that bound themselves.
//
// Python's str.isdigit() is wider than Nd: it also accepts characters whose
// Numeric_Type is Digit (superscripts such as "²"), which CPython's int()
// then rejects with ValueError. Upstream's import-time int() would abort the
// process there; Go reports the value as absent and the caller keeps its
// default. That residual is registered (contracts/env-vars.json
// p0_residuals) rather than emulated as a crash. An integer too large for Go
// reports absent as well (Python ints are unbounded, but no sane loop cap
// reaches that).
func DigitsInt(name string) (int, bool) {
	raw, ok := os.LookupEnv(name)
	if !ok || raw == "" {
		return 0, false
	}
	if !isDecimalDigitString(raw) {
		return 0, false
	}
	return parseInt(raw)
}

// IntOrError mirrors a bare upstream `int(os.environ.get(name, str(def)))` that
// has no ValueError handler: unset is the default, a present value must parse.
// present reports whether the variable was set at all.
func IntOrError(name string, def int) (value int, present bool, err error) {
	raw, ok := os.LookupEnv(name)
	if !ok {
		return def, false, nil
	}
	parsed, ok := parseInt(raw)
	if !ok {
		return 0, true, fmt.Errorf("invalid %s %q: expected an integer", name, raw)
	}
	return parsed, true, nil
}

// Float mirrors Python float(os.environ.get(name, str(def))).
func Float(name string, def float64) float64 {
	raw, ok := os.LookupEnv(name)
	if !ok {
		return def
	}
	value, ok := parseFloat(raw)
	if !ok {
		return def
	}
	return value
}

// NonEmpty mirrors upstream's `if not os.environ.get(name)` gate: a variable
// counts as set only when its value is not the empty string.
func NonEmpty(name string) bool {
	return os.Getenv(name) != ""
}

// Is1OrTrue mirrors upstream's `.strip().lower() in ("1", "true")` opt-in gate
// (llm_debug_logger). Unset, empty and every other spelling are false.
func Is1OrTrue(name string) bool {
	switch strings.ToLower(strings.TrimSpace(os.Getenv(name))) {
	case "1", "true":
		return true
	}
	return false
}

// DenyListBool mirrors upstream's falsey deny-list
// (`.strip().lower() not in ("0", "false", "no", "off")` for a non-empty
// value): true unless the lower-cased trimmed value is a deny word.
func DenyListBool(name string, def bool) bool {
	raw, ok := os.LookupEnv(name)
	if !ok {
		return def
	}
	if strings.TrimSpace(raw) == "" {
		return def
	}
	switch strings.ToLower(strings.TrimSpace(raw)) {
	case "0", "false", "no", "off":
		return false
	}
	return true
}

// parseInt reproduces the accepted subset of Python int(): optional sign,
// decimal digits (ASCII or any Unicode Nd code point), and single underscores
// between digits. Leading/trailing whitespace is ignored. Anything else is not
// parsable.
func parseInt(raw string) (int, bool) {
	s, ok := decimalDigitsToASCII(strings.TrimSpace(raw))
	if !ok || s == "" {
		return 0, false
	}
	negative := false
	switch s[0] {
	case '+':
		s = s[1:]
	case '-':
		negative = true
		s = s[1:]
	}
	if s == "" {
		return 0, false
	}
	var value int64
	prevUnderscore := false
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c == '_' {
			// Python only allows underscores between digits.
			if prevUnderscore || i == 0 || i == len(s)-1 {
				return 0, false
			}
			prevUnderscore = true
			continue
		}
		if c < '0' || c > '9' {
			return 0, false
		}
		prevUnderscore = false
		digit := int64(c - '0')
		if value > (math.MaxInt64-digit)/10 {
			// Python ints are unbounded; Go's are not. A value this large is
			// never a sane env override, so upstream could only ever see it
			// reach an error path — treat it as unparsable.
			return 0, false
		}
		value = value*10 + digit
	}
	if negative {
		value = -value
	}
	return int(value), true
}

// decimalDigitsToASCII rewrites every Unicode decimal digit (Nd) to its ASCII
// equivalent, the transliteration CPython's int()/float() apply before parsing
// (PyUnicode_TransformDecimalAndSpaceToASCII). Other code points are copied
// unchanged and fail the ASCII grammar downstream, exactly as CPython rejects
// them; only a digit rune with no 0..9 value reports false.
func decimalDigitsToASCII(s string) (string, bool) {
	ascii := true
	for _, r := range s {
		if r > unicode.MaxASCII {
			ascii = false
			break
		}
	}
	if ascii {
		return s, true
	}
	var b strings.Builder
	b.Grow(len(s))
	for _, r := range s {
		if r <= unicode.MaxASCII {
			b.WriteRune(r)
			continue
		}
		if !unicode.IsDigit(r) {
			b.WriteRune(r)
			continue
		}
		value, ok := decimalDigitValue(r)
		if !ok {
			return "", false
		}
		b.WriteRune('0' + value)
	}
	return b.String(), true
}

// decimalDigitValue returns the 0..9 value of a Unicode decimal digit. Nd
// code points occur in contiguous runs of ten starting at zero, so walking
// back to the start of the run yields the value without a duplicate table.
func decimalDigitValue(r rune) (rune, bool) {
	if !unicode.IsDigit(r) {
		return 0, false
	}
	start := r
	for back := 0; back < 9 && unicode.IsDigit(start-1); back++ {
		start--
	}
	value := r - start
	if value < 0 || value > 9 {
		return 0, false
	}
	return value, true
}

// isDecimalDigitString mirrors the decimal-digit part of Python's
// str.isdigit(): a non-empty run of Nd code points.
func isDecimalDigitString(s string) bool {
	if s == "" {
		return false
	}
	for _, r := range s {
		if !unicode.IsDigit(r) {
			return false
		}
	}
	return true
}

// parseFloat reproduces the accepted subset of Python float(): ints, decimals,
// exponents, "inf"/"infinity"/"nan" with an optional sign, and underscores
// between digits. Unicode decimal digits are transliterated first, exactly as
// CPython's float() does. Two strconv differences are screened explicitly:
//
//   - strconv.ParseFloat accepts hexadecimal spellings ("0x1p-2") that
//     Python's float() rejects;
//   - strconv.ParseFloat accepts a sign on infinity but not on "nan", while
//     Python accepts "+nan"/"-nan" (the sign does not change the NaN value).
func parseFloat(raw string) (float64, bool) {
	s, ok := decimalDigitsToASCII(strings.TrimSpace(raw))
	if !ok || s == "" {
		return 0, false
	}
	if strings.Contains(s, "_") {
		if !underscoresBetweenDigits(s) {
			return 0, false
		}
		s = strings.ReplaceAll(s, "_", "")
	}
	unsigned := s
	if unsigned != "" && (unsigned[0] == '+' || unsigned[0] == '-') {
		unsigned = unsigned[1:]
	}
	if len(unsigned) >= 2 && unsigned[0] == '0' && (unsigned[1] == 'x' || unsigned[1] == 'X') {
		return 0, false
	}
	if strings.EqualFold(unsigned, "nan") {
		return math.NaN(), true
	}
	value, err := strconv.ParseFloat(s, 64)
	if err != nil {
		return 0, false
	}
	return value, true
}

// underscoresBetweenDigits reports whether every '_' in s has a digit on both
// sides, matching Python's numeric-literal rule for float("1_0.5").
func underscoresBetweenDigits(s string) bool {
	isDigit := func(c byte) bool { return c >= '0' && c <= '9' }
	for i := 0; i < len(s); i++ {
		if s[i] != '_' {
			continue
		}
		if i == 0 || i == len(s)-1 || !isDigit(s[i-1]) || !isDigit(s[i+1]) {
			return false
		}
	}
	return true
}
