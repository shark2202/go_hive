package pyenv

import (
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"runtime"
	"strconv"
	"testing"
	"time"
)

// Parser tables for the Python-semantics env helpers: the accepted and
// rejected input shapes, the truthiness gate and the deny-list bool.

// Parity-exempt: CPython int() itself (whitespace, sign, single underscores);
// upstream wraps it in _env_int/_env_num, and the fallback rule of the latter
// is pinned by core/tests/test_runtime_resources.py::test_env_num_falls_back_on_garbage.
func TestIntMirrorsPythonInt(t *testing.T) {
	cases := []struct {
		name  string
		value string
		set   bool
		want  int
	}{
		{"unset", "", false, 20},
		{"empty", "", true, 20},
		{"spaces only", "   ", true, 20},
		{"plain", "7", true, 7},
		{"surrounding spaces", "  7  ", true, 7},
		{"plus sign", "+7", true, 7},
		{"negative", "-7", true, -7},
		{"underscore between digits", "1_0", true, 10},
		{"leading underscore rejected", "_10", true, 20},
		{"trailing underscore rejected", "10_", true, 20},
		{"double underscore rejected", "1__0", true, 20},
		{"float text rejected", "7.0", true, 20},
		{"garbage rejected", "abc", true, 20},
		{"hex rejected", "0x10", true, 20},
		{"nd digit", "\u0663", true, 3},
		{"nd digit padded", "  \u0663  ", true, 3},
		{"nd mixed with ascii", "1\u0663", true, 13},
		{"nd underscore between", "\u0663_\u0664", true, 34},
		{"nd signed", "+\u0663", true, 3},
		{"non-breaking space", "\u00a07", true, 7},
		{"zero width space rejected", "\u200b7", true, 20},
		{"superscript digit rejected", "\u00b2", true, 20},
		{"circled digit rejected", "\u2460", true, 20},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			if testCase.set {
				t.Setenv("HIVE_TEST_INT", testCase.value)
			} else {
				t.Setenv("HIVE_TEST_INT", "20")
				if err := os.Unsetenv("HIVE_TEST_INT"); err != nil {
					t.Fatalf("unsetenv: %v", err)
				}
			}
			if got := Int("HIVE_TEST_INT", 20); got != testCase.want {
				t.Fatalf("Int = %d, want %d", got, testCase.want)
			}
		})
	}
}

// Parity-exempt: CPython float() itself (exponents, underscores, whitespace,
// hexadecimal rejection, signed nan); upstream's _env_num wrapper is pinned by
// core/tests/test_runtime_resources.py::test_env_num_falls_back_on_garbage.
func TestFloatMirrorsPythonFloat(t *testing.T) {
	cases := []struct {
		name  string
		value string
		set   bool
		want  float64
	}{
		{"unset", "", false, 1.5},
		{"empty", "", true, 1.5},
		{"plain", "2.5", true, 2.5},
		{"spaces", " 2.5 ", true, 2.5},
		{"exponent", "1e3", true, 1000},
		{"underscore", "1_0.5", true, 10.5},
		{"hexadecimal rejected", "0x1p-2", true, 1.5},
		{"hexadecimal integer rejected", "0x10", true, 1.5},
		{"garbage", "fast", true, 1.5},
		{"nd digit", "\u0663", true, 3},
		{"nd mixed", "\u0661\u0662.5", true, 12.5},
		{"nd exponent", "1e\u0661", true, 10},
		{"nd underscore", "\u0661_\u0662", true, 12},
		{"non-breaking space", "\u00a02.5", true, 2.5},
		{"zero width space rejected", "\u200b2.5", true, 1.5},
		{"non-decimal digit rejected", "\u00b2", true, 1.5},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			if testCase.set {
				t.Setenv("HIVE_TEST_FLOAT", testCase.value)
			} else {
				t.Setenv("HIVE_TEST_FLOAT", "1.5")
				if err := os.Unsetenv("HIVE_TEST_FLOAT"); err != nil {
					t.Fatalf("unsetenv: %v", err)
				}
			}
			if got := Float("HIVE_TEST_FLOAT", 1.5); got != testCase.want {
				t.Fatalf("Float = %v, want %v", got, testCase.want)
			}
		})
	}
}

// TestFloatSpecialValuesMirrorPythonFloat pins the spellings strconv parses
// differently from Python's float(): a sign on nan and the infinities whose
// value must not be confused with a fallback.
//
// Parity-exempt: CPython float() itself; upstream reads these values inline
// (core/framework/agent_loop/past_conversations_reminder.py::RECALL_TIMEOUT_S).
func TestFloatSpecialValuesMirrorPythonFloat(t *testing.T) {
	cases := []struct {
		name  string
		value string
		check func(float64) bool
	}{
		{"nan", "nan", math.IsNaN},
		{"signed nan", "+nan", math.IsNaN},
		{"negative nan", "-nan", math.IsNaN},
		{"inf", "inf", func(v float64) bool { return math.IsInf(v, 1) }},
		{"positive sign inf", "+inf", func(v float64) bool { return math.IsInf(v, 1) }},
		{"infinity", "infinity", func(v float64) bool { return math.IsInf(v, 1) }},
		{"negative infinity", "-infinity", func(v float64) bool { return math.IsInf(v, -1) }},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			t.Setenv("HIVE_TEST_FLOAT", testCase.value)
			if got := Float("HIVE_TEST_FLOAT", 1.5); !testCase.check(got) {
				t.Fatalf("Float(%q) = %v, want the Python float() value", testCase.value, got)
			}
		})
	}
}

// TestDurationFromSecondsMatchesWaitFor pins asyncio.wait_for's timeout
// semantics for every float() result: nan and negative infinity expire
// immediately, positive infinity waits (saturated rather than overflowing to
// an implementation-defined duration), and finite values keep their conversion.
//
// Parity: core/framework/agent_loop/past_conversations_reminder.py::RECALL_TIMEOUT_S
func TestDurationFromSecondsMatchesWaitFor(t *testing.T) {
	cases := []struct {
		name    string
		seconds float64
		want    time.Duration
	}{
		{"finite", 2.5, 2500 * time.Millisecond},
		{"zero", 0, 0},
		{"negative", -1, -time.Second},
		{"nan", math.NaN(), 0},
		{"positive infinity", math.Inf(1), time.Duration(math.MaxInt64)},
		{"negative infinity", math.Inf(-1), 0},
		{"huge positive", 1e300, time.Duration(math.MaxInt64)},
		{"huge negative", -1e300, 0},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			if got := DurationFromSeconds(testCase.seconds); got != testCase.want {
				t.Fatalf("DurationFromSeconds(%v) = %v, want %v", testCase.seconds, got, testCase.want)
			}
		})
	}
}

// Parity-exempt: mirrors inline upstream idioms rather than a helper —
// `if not os.environ.get(...)` (observability/logging.py, sentinel/manager.py)
// and `.strip().lower() in ("1", "true")` (tracker/llm_debug_logger.py);
// Python tests neither seam directly.
func TestGateHelpers(t *testing.T) {
	t.Setenv("HIVE_TEST_GATE", "")
	if NonEmpty("HIVE_TEST_GATE") {
		t.Fatal("NonEmpty(empty) = true, want false (os.environ.get is falsey)")
	}
	if Is1OrTrue("HIVE_TEST_GATE") {
		t.Fatal("Is1OrTrue(empty) = true")
	}
	for _, value := range []string{"1", " TRUE ", "true"} {
		t.Setenv("HIVE_TEST_GATE", value)
		if !Is1OrTrue("HIVE_TEST_GATE") {
			t.Fatalf("Is1OrTrue(%q) = false, want true", value)
		}
	}
	for _, value := range []string{"0", "yes", "on", "false", "2"} {
		t.Setenv("HIVE_TEST_GATE", value)
		if Is1OrTrue("HIVE_TEST_GATE") {
			t.Fatalf("Is1OrTrue(%q) = true, want false", value)
		}
	}
	t.Setenv("HIVE_TEST_GATE", "0")
	if !NonEmpty("HIVE_TEST_GATE") {
		t.Fatal("NonEmpty(\"0\") = false: upstream's `if not os.getenv()` treats any non-empty string as set")
	}
}

// Parity: framework/config.py::get_adaptive_tool_budget_enabled
func TestDenyListBool(t *testing.T) {
	t.Setenv("HIVE_TEST_BOOL", "off")
	if DenyListBool("HIVE_TEST_BOOL", true) {
		t.Fatal("DenyListBool(off) = true")
	}
	t.Setenv("HIVE_TEST_BOOL", "disabled")
	if !DenyListBool("HIVE_TEST_BOOL", false) {
		t.Fatal("DenyListBool(disabled) = false; only the deny words are false")
	}
	t.Setenv("HIVE_TEST_BOOL", "  ")
	if !DenyListBool("HIVE_TEST_BOOL", true) {
		t.Fatal("DenyListBool(blank) should fall through to the default")
	}
}

// unsetEnv clears name for the test and restores it afterwards.
func unsetEnv(t *testing.T, name string) {
	t.Helper()
	t.Setenv(name, "")
	if err := os.Unsetenv(name); err != nil {
		t.Fatalf("unsetenv %s: %v", name, err)
	}
}

// Parity: core/tests/test_python_env.py::test_only_the_launchers_pythonhome_is_dropped
func TestDropsOnlyTheLaunchersPythonHome(t *testing.T) {
	const home = `C:\Python\cpython-3.11`
	cases := []struct {
		name      string
		setHome   bool
		home      string
		setMarker bool
		marker    string
		dropped   bool
	}{
		{name: "launcher pair dropped", setHome: true, home: home, setMarker: true, marker: home, dropped: true},
		{name: "user set without marker kept", setHome: true, home: home},
		{name: "marker for another value kept", setHome: true, home: home, setMarker: true, marker: `C:\other`},
		{name: "unset is a no-op"},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			if testCase.setHome {
				t.Setenv("PYTHONHOME", testCase.home)
			} else {
				unsetEnv(t, "PYTHONHOME")
			}
			if testCase.setMarker {
				t.Setenv("UV_INTERNAL__PYTHONHOME", testCase.marker)
			} else {
				unsetEnv(t, "UV_INTERNAL__PYTHONHOME")
			}

			if got := DropLauncherPythonHome(); got != testCase.dropped {
				t.Fatalf("DropLauncherPythonHome() = %v, want %v", got, testCase.dropped)
			}
			if testCase.dropped {
				if _, ok := os.LookupEnv("PYTHONHOME"); ok {
					t.Fatal("PYTHONHOME still set after the launcher pair was dropped")
				}
				if _, ok := os.LookupEnv("UV_INTERNAL__PYTHONHOME"); ok {
					t.Fatal("UV_INTERNAL__PYTHONHOME still set after the launcher pair was dropped")
				}
				// A second call has nothing left to drop: the cleanup is idempotent.
				if DropLauncherPythonHome() {
					t.Fatal("second DropLauncherPythonHome() = true, want false")
				}
				return
			}
			if testCase.setHome {
				if got := os.Getenv("PYTHONHOME"); got != testCase.home {
					t.Fatalf("PYTHONHOME = %q, want the user's %q", got, testCase.home)
				}
			}
			if testCase.setMarker {
				if got := os.Getenv("UV_INTERNAL__PYTHONHOME"); got != testCase.marker {
					t.Fatalf("UV_INTERNAL__PYTHONHOME = %q, want %q", got, testCase.marker)
				}
			}
		})
	}
}

// TestDigitsIntMirrorsPythonIsdigitGate pins the stricter parser upstream uses
// for HIVE_MAX_ITER: `int(raw) if raw.isdigit() else default`. Unlike Int, a
// surrounding space, a sign, an underscore or a float spelling is NOT a digit
// string, while "0" and leading zeroes are.
//
// Parity: core/framework/server/queen_orchestrator.py::_queen_loop
// (`_default_max_iter = int(_iter_cap) if (_iter_cap and _iter_cap.isdigit()) else 999_999`).
// TestHelpersMatchPythonReferenceVectors asserts pyenv.Int, pyenv.Float and
// pyenv.DigitsInt against go_hive/contracts/env-parse-vectors.json, which
// go_hive/scripts/gen_env_parse_vectors.py generates by running CPython's own
// int()/float()/str.isdigit() on the same raw strings. The fixture covers the
// grammar the tables above sample: Unicode decimal digits, CPython's
// whitespace set, signs, underscores, exponents, non-finite spellings and the
// rejected hex/zero-width/superscript spellings.
//
// Parity: core/framework/server/queen_orchestrator.py::_queen_loop (isdigit
// gate), framework/config.py::_env_int and the inline float(os.environ.get(...))
// reads; the fixture is the reference interpreter's own answer.
func TestHelpersMatchPythonReferenceVectors(t *testing.T) {
	vectors := loadEnvParseVectors(t)

	for _, testCase := range vectors.Int.Cases {
		setVectorInput(t, vectors.Int.Name, testCase.Input)
		if got := Int(vectors.Int.Name, vectors.Int.Fallback); got != testCase.Result {
			t.Fatalf("Int(%q, %d) = %d, want the Python int() result %d",
				derefString(testCase.Input), vectors.Int.Fallback, got, testCase.Result)
		}
	}

	for _, testCase := range vectors.Float.Cases {
		setVectorInput(t, vectors.Float.Name, testCase.Input)
		want := parseFloatToken(t, testCase.Result)
		got := Float(vectors.Float.Name, vectors.Float.Fallback)
		if !floatBitsEqual(got, want) {
			t.Fatalf("Float(%q, %v) = %v, want the Python float() result %q",
				derefString(testCase.Input), vectors.Float.Fallback, got, testCase.Result)
		}
	}

	for _, testCase := range vectors.Digits.Cases {
		setVectorInput(t, vectors.Digits.Name, testCase.Input)
		gotValue, gotOK := DigitsInt(vectors.Digits.Name)
		if gotOK != testCase.OK || gotValue != testCase.Value {
			t.Fatalf("DigitsInt(%q) = (%d, %v), want (%d, %v) (python=%s)",
				derefString(testCase.Input), gotValue, gotOK, testCase.Value, testCase.OK, testCase.Python)
		}
	}
}

type envParseVectors struct {
	Int struct {
		Name     string `json:"name"`
		Fallback int    `json:"fallback"`
		Cases    []struct {
			Input  *string `json:"input"`
			Result int     `json:"result"`
			Python string  `json:"python"`
		} `json:"cases"`
	} `json:"int"`
	Float struct {
		Name     string  `json:"name"`
		Fallback float64 `json:"fallback"`
		Cases    []struct {
			Input  *string `json:"input"`
			Result string  `json:"result"`
			Python string  `json:"python"`
		} `json:"cases"`
	} `json:"float"`
	Digits struct {
		Name  string `json:"name"`
		Cases []struct {
			Input  *string `json:"input"`
			OK     bool    `json:"ok"`
			Value  int     `json:"value"`
			Python string  `json:"python"`
		} `json:"cases"`
	} `json:"digits"`
}

func loadEnvParseVectors(t *testing.T) envParseVectors {
	t.Helper()
	_, src, _, ok := runtime.Caller(0)
	if !ok {
		t.Fatal("cannot locate the test source file")
	}
	// <repo>/go_hive/go-hive/internal/pyenv -> <repo>/go_hive/contracts
	path := filepath.Join(filepath.Dir(src), "..", "..", "..", "contracts", "env-parse-vectors.json")
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatalf("read %s: %v (run go_hive/scripts/gen_env_parse_vectors.py)", path, err)
	}
	var vectors envParseVectors
	if err := json.Unmarshal(raw, &vectors); err != nil {
		t.Fatalf("parse %s: %v", path, err)
	}
	return vectors
}

func setVectorInput(t *testing.T, name string, input *string) {
	t.Helper()
	if input == nil {
		unsetEnv(t, name)
		return
	}
	t.Setenv(name, *input)
}

func derefString(value *string) string {
	if value == nil {
		return "<unset>"
	}
	return *value
}

func parseFloatToken(t *testing.T, token string) float64 {
	t.Helper()
	switch token {
	case "nan":
		return math.NaN()
	case "inf":
		return math.Inf(1)
	case "-inf":
		return math.Inf(-1)
	}
	value, err := strconv.ParseFloat(token, 64)
	if err != nil {
		t.Fatalf("fixture float token %q does not parse: %v", token, err)
	}
	return value
}

func floatBitsEqual(got, want float64) bool {
	if math.IsNaN(want) {
		return math.IsNaN(got)
	}
	return math.Float64bits(got) == math.Float64bits(want)
}

// Parity: core/framework/server/queen_orchestrator.py::_default_max_iter
func TestDigitsIntMirrorsPythonIsdigitGate(t *testing.T) {
	cases := []struct {
		name  string
		value string
		set   bool
		want  int
		ok    bool
	}{
		{"unset", "", false, 0, false},
		{"empty", "", true, 0, false},
		{"zero", "0", true, 0, true},
		{"plain", "7", true, 7, true},
		{"leading zeroes", "007", true, 7, true},
		{"surrounding spaces", " 7 ", true, 0, false},
		{"plus sign", "+7", true, 0, false},
		{"negative", "-7", true, 0, false},
		{"underscore", "1_0", true, 0, false},
		{"float text", "7.0", true, 0, false},
		{"garbage", "abc", true, 0, false},
		{"nd digit", "\u0663", true, 3, true},
		{"nd mixed", "1\u0663", true, 13, true},
		{"nd underscore", "\u0663_\u0664", true, 0, false},
		{"non-breaking space", "\u00a07", true, 0, false},
		{"superscript digit rejected", "\u00b2", true, 0, false},
		{"circled digit rejected", "\u2460", true, 0, false},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			if testCase.set {
				t.Setenv("HIVE_TEST_DIGITS", testCase.value)
			} else {
				unsetEnv(t, "HIVE_TEST_DIGITS")
			}
			got, ok := DigitsInt("HIVE_TEST_DIGITS")
			if got != testCase.want || ok != testCase.ok {
				t.Fatalf("DigitsInt = (%d, %v), want (%d, %v)", got, ok, testCase.want, testCase.ok)
			}
		})
	}
}
