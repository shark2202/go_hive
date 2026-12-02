package memory

import (
	"math"
	"os"
	"testing"
	"time"
)

// TestPastRecallTimeoutFromEnv pins the memory recall timeout against
// upstream's import-time `float(os.environ.get("HIVE_PAST_RECALL_TIMEOUT",
// "3"))` plus asyncio.wait_for's timeout behaviour. Valid Python float()
// spellings settle to the same number (underscores included); nan and negative
// infinity expire immediately, positive infinity waits effectively forever,
// and empty/malformed values keep the 3s fallback instead of aborting the
// process like the reference's import-time ValueError.
//
// Parity: core/framework/agent_loop/past_conversations_reminder.py::RECALL_TIMEOUT_S
func TestPastRecallTimeoutFromEnv(t *testing.T) {
	cases := []struct {
		name  string
		set   bool
		value string
		want  time.Duration
	}{
		{name: "unset", set: false, want: 3 * time.Second},
		{name: "empty fallback", set: true, value: "", want: 3 * time.Second},
		{name: "decimal", set: true, value: "2.5", want: 2500 * time.Millisecond},
		{name: "padded", set: true, value: " 2.5 ", want: 2500 * time.Millisecond},
		{name: "exponent", set: true, value: "2.5e0", want: 2500 * time.Millisecond},
		{name: "underscore", set: true, value: "1_0", want: 10 * time.Second},
		{name: "zero", set: true, value: "0", want: 0},
		{name: "negative", set: true, value: "-1", want: -time.Second},
		{name: "signed nan", set: true, value: "+nan", want: 0},
		{name: "positive infinity", set: true, value: "inf", want: time.Duration(math.MaxInt64)},
		{name: "negative infinity", set: true, value: "-inf", want: 0},
		{name: "hexadecimal fallback", set: true, value: "0x10", want: 3 * time.Second},
		{name: "malformed fallback", set: true, value: "abc", want: 3 * time.Second},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			if testCase.set {
				t.Setenv("HIVE_PAST_RECALL_TIMEOUT", testCase.value)
			} else {
				t.Setenv("HIVE_PAST_RECALL_TIMEOUT", "3")
				if err := os.Unsetenv("HIVE_PAST_RECALL_TIMEOUT"); err != nil {
					t.Fatalf("unset HIVE_PAST_RECALL_TIMEOUT: %v", err)
				}
			}
			if got := pastRecallTimeoutFromEnv(); got != testCase.want {
				t.Fatalf("HIVE_PAST_RECALL_TIMEOUT=%q gave %s, want %s", testCase.value, got, testCase.want)
			}
		})
	}
}

// TestEnvFloatMirrorsPythonFloatGrammar covers the shared HIVE_TIMELINE_COOLDOWN
// reader: the old local strconv.ParseFloat wrapper and pyenv.Float now agree
// with Python's float() on underscores and non-finite spellings.
//
// Parity: core/framework/agents/queen/timeline.py::LIVE_COOLDOWN_S
func TestEnvFloatMirrorsPythonFloatGrammar(t *testing.T) {
	cases := []struct {
		name  string
		value string
		want  float64
	}{
		{name: "plain", value: "300", want: 300},
		{name: "padded", value: " 300 ", want: 300},
		{name: "underscore", value: "1_0", want: 10},
		{name: "negative", value: "-2.5", want: -2.5},
		{name: "hexadecimal rejected", value: "0x10", want: 100},
		{name: "malformed", value: "abc", want: 100},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			t.Setenv("HIVE_TEST_MEMORY_FLOAT", testCase.value)
			if got := envFloat("HIVE_TEST_MEMORY_FLOAT", 100); got != testCase.want {
				t.Fatalf("envFloat(%q) = %v, want %v", testCase.value, got, testCase.want)
			}
		})
	}
}
