package mcpappsandbox

import (
	"net/http"
	"net/http/httptest"
	"regexp"
	"strings"
	"testing"
)

func TestSandboxDocumentHeaders(t *testing.T) {
	rec := httptest.NewRecorder()
	Handler().ServeHTTP(rec, httptest.NewRequest(http.MethodGet, Path, nil))
	if rec.Code != http.StatusOK {
		t.Fatalf("status %d", rec.Code)
	}
	h := rec.Header()
	if !strings.HasPrefix(h.Get("Content-Type"), "text/html") {
		t.Errorf("content-type = %q", h.Get("Content-Type"))
	}
	csp := h.Get("Content-Security-Policy")
	for _, want := range []string{"default-src 'none'", "script-src 'unsafe-inline'", "connect-src 'none'", "frame-ancestors *"} {
		if !strings.Contains(csp, want) {
			t.Errorf("sandbox CSP lacks %q: %s", want, csp)
		}
	}
	if h.Get("X-Content-Type-Options") != "nosniff" || h.Get("Cache-Control") != "no-store" {
		t.Errorf("hardening headers missing: %v", h)
	}
	body := rec.Body.String()
	// INV-MCPAPP-11, proxy side: every sandbox attribute literal in the
	for _, m := range regexp.MustCompile(`setAttribute\('sandbox', '([^']*)'\)`).FindAllStringSubmatch(body, -1) {
		if m[1] != "allow-scripts" {
			t.Errorf("proxy sets sandbox=%q", m[1])
		}
	}
	if !strings.Contains(body, `frame.setAttribute('sandbox', 'allow-scripts')`) {
		t.Error("proxy does not pin the inner sandbox to allow-scripts")
	}
	if strings.Contains(body, "params.sandbox") {
		t.Error("proxy honours a caller-supplied sandbox override")
	}
	// The code (outside block and line comments) never names a wider
	// permission; the comments that document the rule may.
	code := regexp.MustCompile(`(?s)/\*.*?\*/`).ReplaceAllString(body, "")
	code = regexp.MustCompile(`(?m)^\s*//.*$`).ReplaceAllString(code, "")
	for _, forbidden := range []string{"allow-same-origin", "allow-top-navigation", "allow-popups", "allow-forms"} {
		if strings.Contains(code, forbidden) {
			t.Errorf("proxy code mentions %q", forbidden)
		}
	}
	// Source binding: both directions check event.source.
	if !strings.Contains(body, "event.source === host") || !strings.Contains(body, "event.source === inner.contentWindow") {
		t.Error("proxy does not bind messages to their source window (INV-MCPAPP-06)")
	}
	// Reserved proxy messages from the View are dropped, not forwarded.
	if !strings.Contains(body, "indexOf('ui/notifications/sandbox-') === 0") {
		t.Error("proxy does not filter reserved sandbox-* methods")
	}
}

func TestListenAutoPortAndOrigin(t *testing.T) {
	srv, err := Listen("http://127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer srv.Close()
	if !strings.HasPrefix(srv.Origin, "http://127.0.0.1:") || strings.HasSuffix(srv.Origin, ":0") {
		t.Fatalf("origin = %q", srv.Origin)
	}
	if _, err := Listen("ftp://127.0.0.1:0"); err == nil {
		t.Fatal("non-http scheme accepted")
	}
	if _, err := Listen("http://0.0.0.0:0"); err != nil {
		t.Fatalf("all-interfaces origin should be coerced to loopback: %v", err)
	}
}

func TestOriginEqualsHost(t *testing.T) {
	cases := []struct {
		a, b string
		want bool
	}{
		{"http://127.0.0.1:50610", "http://127.0.0.1:50610/", true},
		{"http://localhost:80", "http://localhost", true},
		{"https://x.example", "https://x.example:443", true},
		{"http://127.0.0.1:1", "http://127.0.0.1:2", false},
		{"http://localhost:1", "http://127.0.0.1:1", false},
	}
	for _, c := range cases {
		if got := OriginEqualsHost(c.a, c.b); got != c.want {
			t.Errorf("OriginEqualsHost(%q,%q) = %v", c.a, c.b, got)
		}
	}
}
