package tools

import (
	"encoding/json"
	"regexp"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// cspOriginTokens extracts every token of a CSP that is neither a directive
// name, a semicolon, nor one of the spec keywords. The non-loosening
// theorem (INV-MCPAPP-09) says this set is contained in the declared
// domains.
var cspKeywordSet = map[string]struct{}{
	"'self'": {}, "'unsafe-inline'": {}, "'none'": {}, "data:": {},
}

func cspOriginTokens(csp string) []string {
	var out []string
	for _, directive := range strings.Split(csp, ";") {
		fields := strings.Fields(directive)
		if len(fields) < 2 {
			continue
		}
		for _, tok := range fields[1:] {
			if _, kw := cspKeywordSet[tok]; kw {
				continue
			}
			out = append(out, tok)
		}
	}
	return out
}

func TestBuildCSPDefaultMatchesSpec(t *testing.T) {
	got := MCPCSPMeta{}.BuildCSP()
	want := "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; " +
		"connect-src 'self'; img-src 'self' data:; font-src 'self'; media-src 'self' data:; " +
		"frame-src 'none'; object-src 'none'; base-uri 'self';"
	if got != want {
		t.Fatalf("default CSP\n got: %s\nwant: %s", got, want)
	}
}

func TestBuildCSPDeclaredDomains(t *testing.T) {
	meta := MCPCSPMeta{
		ConnectDomains:  []string{"https://api.weather.com", "wss://realtime.service.com"},
		ResourceDomains: []string{"https://cdn.jsdelivr.net"},
		FrameDomains:    []string{"https://www.youtube.com"},
		BaseURIDomains:  []string{"https://cdn.example.com"},
	}
	csp := meta.BuildCSP()
	for _, want := range []string{
		"connect-src 'self' https://api.weather.com wss://realtime.service.com;",
		"script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net;",
		"frame-src https://www.youtube.com;",
		"base-uri https://cdn.example.com;",
	} {
		if !strings.Contains(csp, want) {
			t.Errorf("CSP lacks %q:\n%s", want, csp)
		}
	}
	// The frame domains must not leak into script-src.
	if strings.Contains(strings.Split(strings.Split(csp, "script-src ")[1], ";")[0], "youtube") {
		t.Error("frame domain leaked into script-src")
	}
}

func TestBuildCSPNonLoosening(t *testing.T) {
	hostile := []string{
		"", " ", "https://ok.example", "https://a.example; script-src *", "https://a.example\"",
		"<script>", "javascript:alert(1)", "data:text/html,x", "'self'", "https://x/" + strings.Repeat("a", 600),
		"https://*.cloudflare.com", "wss://realtime.service.com", "file:///etc/passwd", "https://u:p@h/x",
	}
	proptest.ForAll(t, func(gen *proptest.Gen) {
		pick := func() []string {
			n := gen.IntRange(0, 4)
			out := make([]string, 0, n)
			for i := 0; i < n; i++ {
				out = append(out, hostile[gen.IntRange(0, len(hostile)-1)])
			}
			return out
		}
		meta := MCPCSPMeta{ConnectDomains: pick(), ResourceDomains: pick(), FrameDomains: pick(), BaseURIDomains: pick()}
		csp := meta.BuildCSP()
		declared := map[string]struct{}{}
		for _, d := range meta.DeclaredOrigins() {
			if cspDomainToken.MatchString(d) {
				declared[d] = struct{}{}
			}
		}
		for _, tok := range cspOriginTokens(csp) {
			if _, ok := declared[tok]; !ok {
				t.Fatalf("CSP emits undeclared origin %q\npolicy: %s\nmeta: %+v", tok, csp, meta)
			}
		}
	})
}

func TestParseMCPCSPDropsMalformedTokens(t *testing.T) {
	meta := ParseMCPCSP(map[string]any{"ui": map[string]any{"csp": map[string]any{
		"connectDomains":  []any{"https://api.weather.com", "https://x; script-src *", 42, ""},
		"resourceDomains": "not-a-list",
		"frameDomains":    []any{"https://www.youtube.com"},
	}}})
	if len(meta.ConnectDomains) != 1 || meta.ConnectDomains[0] != "https://api.weather.com" {
		t.Errorf("connectDomains = %v", meta.ConnectDomains)
	}
	if meta.ResourceDomains != nil {
		t.Errorf("resourceDomains = %v, want nil", meta.ResourceDomains)
	}
	if len(meta.FrameDomains) != 1 {
		t.Errorf("frameDomains = %v", meta.FrameDomains)
	}
	if !cspDomainToken.MatchString("https://*.example.com") || !cspDomainToken.MatchString("wss://realtime.service.com") {
		t.Error("spec examples must be accepted")
	}
	for _, bad := range []string{"https://a.example; script-src *", "https://a.example\"", "javascript:alert(1)", "'self'", "https://a b"} {
		if cspDomainToken.MatchString(bad) {
			t.Errorf("hostile token %q accepted", bad)
		}
	}
}

func TestInjectCSPMeta(t *testing.T) {
	csp := "default-src 'none';"
	meta := `<meta http-equiv="Content-Security-Policy" content="default-src 'none';">`
	cases := map[string]string{
		"<!DOCTYPE html><html><head><title>x</title></head><body></body></html>": "<!DOCTYPE html><head>" + meta + "</head><html><head><title>x</title></head><body></body></html>",
		"<html><body>hi</body></html>":                                           "<head>" + meta + "</head><html><body>hi</body></html>",
		"<p>no html tag</p>":                                                     "<head>" + meta + "</head><p>no html tag</p>",
		"":                                                                       "",
	}
	for in, want := range cases {
		if got := InjectCSPMeta(in, csp); got != want {
			t.Errorf("Inject(%q)\n got %q\nwant %q", in, got, want)
		}
	}
	// The policy must be the first thing after an optional doctype, before
	// any View-authored script.
	got := InjectCSPMeta(`<!DOCTYPE html><script>alert(1)</script>`, csp)
	if !strings.HasPrefix(got, `<!DOCTYPE html><head><meta http-equiv="Content-Security-Policy"`) {
		t.Fatalf("policy not leading the document: %q", got)
	}
	// Attribute escaping: a quote in the policy cannot break out.
	escaped := InjectCSPMeta("x", `a"b`)
	if !strings.Contains(escaped, `content="a&quot;b"`) {
		t.Fatalf("quote not escaped: %s", escaped)
	}
	if !regexp.MustCompile(`^<head><meta http-equiv="Content-Security-Policy" content="[^"]*">`).MatchString(escaped) {
		t.Fatalf("meta attribute boundary broken: %s", escaped)
	}
}

func TestCSPMetaJSONRoundTrip(t *testing.T) {
	// The _meta.ui.csp shape the spec documents parses into the meta type.
	raw := `{"ui":{"csp":{"connectDomains":["https://api.openweathermap.org"],"resourceDomains":["https://cdn.jsdelivr.net"]},"prefersBorder":true}}`
	var meta map[string]any
	if err := json.Unmarshal([]byte(raw), &meta); err != nil {
		t.Fatal(err)
	}
	parsed := ParseMCPCSP(meta)
	if len(parsed.ConnectDomains) != 1 || len(parsed.ResourceDomains) != 1 {
		t.Fatalf("parsed = %+v", parsed)
	}
}
