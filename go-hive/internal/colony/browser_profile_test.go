package colony

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/url"
	"reflect"
	"strconv"
	"testing"
)

// TestConnectedBrowserProfileLabelsHonoursBridgePort pins the spawn pre-flight
// probe: the primary status port is HIVE_BRIDGE_PORT+1, so a bridge listening
// on the documented base+1 is discovered from the environment. Python's int()
// raises on a malformed value at this call site; Go keeps the 14829 default and
// the legacy 9230 fallback, which is the registered p0 residual.
//
// Parity: core/framework/host/worker.py::_connected_browser_labels
func TestConnectedBrowserProfileLabelsHonoursBridgePort(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/profiles" {
			t.Errorf("probe path = %q, want /profiles", r.URL.Path)
			http.NotFound(w, r)
			return
		}
		fmt.Fprint(w, `{"profiles":[{"label":"work"},{"label":"personal"},{"label":""}]}`)
	}))
	defer server.Close()

	parsed, err := url.Parse(server.URL)
	if err != nil {
		t.Fatalf("parse test server URL: %v", err)
	}
	statusPort, err := strconv.Atoi(parsed.Port())
	if err != nil || statusPort < 2 {
		t.Fatalf("test server port = %q, want a usable status port", parsed.Port())
	}

	t.Setenv("HIVE_BRIDGE_PORT", strconv.Itoa(statusPort-1))
	labels, err := connectedBrowserProfileLabels()
	if err != nil {
		t.Fatalf("connectedBrowserProfileLabels: %v", err)
	}
	if want := []string{"personal", "work"}; !reflect.DeepEqual(labels, want) {
		t.Fatalf("labels = %v, want %v", labels, want)
	}
}
