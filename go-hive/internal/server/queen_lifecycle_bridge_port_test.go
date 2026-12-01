package server

import (
	"reflect"
	"testing"
)

// TestQueenBrowserBridgeStatusAddrsHonoursBridgePort pins the list_browser_profiles
// probe list: HIVE_BRIDGE_PORT+1 first, the legacy 9230 status endpoint second.
// Unset, malformed, non-positive and out-of-range values keep the documented
// 14829 base (so the shipped Go bridge listens on 14830). Python's int() raises
// on garbage instead, which is the registered p0 residual.
//
// Parity: core/framework/tools/queen_lifecycle_tools.py::list_browser_profiles
func TestQueenBrowserBridgeStatusAddrsHonoursBridgePort(t *testing.T) {
	original := queenBrowserBridgeStatusAddrs
	t.Cleanup(func() { queenBrowserBridgeStatusAddrs = original })

	cases := []struct {
		name  string
		value string
		want  []string
	}{
		{"default", "", []string{"127.0.0.1:14830", "127.0.0.1:9230"}},
		{"override", "17829", []string{"127.0.0.1:17830", "127.0.0.1:9230"}},
		{"padded override", " 17829 ", []string{"127.0.0.1:17830", "127.0.0.1:9230"}},
		{"signed override", "+17829", []string{"127.0.0.1:17830", "127.0.0.1:9230"}},
		{"underscored override", "1_7829", []string{"127.0.0.1:17830", "127.0.0.1:9230"}},
		{"max valid base", "65534", []string{"127.0.0.1:65535", "127.0.0.1:9230"}},
		{"malformed", "abc", []string{"127.0.0.1:14830", "127.0.0.1:9230"}},
		{"zero", "0", []string{"127.0.0.1:14830", "127.0.0.1:9230"}},
		{"negative", "-1", []string{"127.0.0.1:14830", "127.0.0.1:9230"}},
		{"out of range", "65535", []string{"127.0.0.1:14830", "127.0.0.1:9230"}},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			t.Setenv("HIVE_BRIDGE_PORT", testCase.value)
			if got := queenBrowserBridgeStatusAddrs(); !reflect.DeepEqual(got, testCase.want) {
				t.Fatalf("HIVE_BRIDGE_PORT=%q addrs = %v, want %v", testCase.value, got, testCase.want)
			}
		})
	}
}
