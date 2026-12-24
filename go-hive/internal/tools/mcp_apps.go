package tools

// MCP Apps host support (io.modelcontextprotocol/ui, spec 2026-01-26);
// invariant IDs refer to docs/2026-12-18-mcp-apps-host-design.md.

import (
	"encoding/json"
	"regexp"
	"sort"
	"strings"
)

const MCPAppsExtensionID = "io.modelcontextprotocol/ui"

const MCPAppMimeType = "text/html;profile=mcp-app"

const MCPAppsProtocolVersion = "2026-01-26"

// Tool visibility kinds under _meta.ui.visibility.
const (
	MCPUIVisibilityModel = "model"
	MCPUIVisibilityApp   = "app"
)

func MCPAppsClientCapabilities() map[string]any {
	return map[string]any{
		MCPAppsExtensionID: map[string]any{
			"mimeTypes": []string{MCPAppMimeType},
		},
	}
}

func mcpClientCapabilities() map[string]any {
	return map[string]any{
		"extensions": MCPAppsClientCapabilities(),
	}
}

func ServerSupportsMCPApps(initResult json.RawMessage) bool {
	if len(initResult) == 0 {
		return false
	}
	var result struct {
		Capabilities struct {
			Extensions map[string]struct {
				MimeTypes []string `json:"mimeTypes"`
			} `json:"extensions"`
		} `json:"capabilities"`
	}
	if err := json.Unmarshal(initResult, &result); err != nil {
		return false
	}
	ext, ok := result.Capabilities.Extensions[MCPAppsExtensionID]
	if !ok {
		return false
	}
	for _, mime := range ext.MimeTypes {
		if IsMCPAppMimeType(mime) {
			return true
		}
	}
	return false
}

type MCPToolUI struct {
	ResourceURI string
	Visibility  []string
}

func (u *MCPToolUI) VisibleTo(kind string) bool {
	if u == nil {
		return kind == MCPUIVisibilityModel || kind == MCPUIVisibilityApp
	}
	for _, v := range u.Visibility {
		if v == kind {
			return true
		}
	}
	return false
}

func ParseMCPToolUI(meta map[string]any) *MCPToolUI {
	if len(meta) == 0 {
		return nil
	}
	uri := ""
	if nested, ok := meta["ui"].(map[string]any); ok {
		if s, ok := nested["resourceUri"].(string); ok {
			uri = s
		}
	}
	if uri == "" {
		if s, ok := meta["ui/resourceUri"].(string); ok {
			uri = s
		}
	}
	if uri == "" {
		return nil
	}
	uri = strings.TrimSpace(uri)
	if !IsUIResourceURI(uri) {
		return nil
	}
	ui := &MCPToolUI{ResourceURI: uri, Visibility: []string{MCPUIVisibilityModel, MCPUIVisibilityApp}}
	if nested, ok := meta["ui"].(map[string]any); ok {
		if raw, ok := nested["visibility"].([]any); ok {
			vis := parseMCPUIVisibility(raw)
			if len(vis) > 0 {
				ui.Visibility = vis
			}
		}
	}
	return ui
}

func parseMCPUIVisibility(raw []any) []string {
	seen := map[string]struct{}{}
	out := []string{}
	for _, item := range raw {
		s, ok := item.(string)
		if !ok {
			continue
		}
		s = strings.TrimSpace(s)
		if s != MCPUIVisibilityModel && s != MCPUIVisibilityApp {
			continue
		}
		if _, dup := seen[s]; dup {
			continue
		}
		seen[s] = struct{}{}
		out = append(out, s)
	}
	return out
}

const mcpUIResourceScheme = "ui://"

func IsUIResourceURI(uri string) bool {
	if !strings.HasPrefix(uri, mcpUIResourceScheme) {
		return false
	}
	rest := uri[len(mcpUIResourceScheme):]
	if rest == "" {
		return false
	}
	for _, r := range rest {
		if r <= 0x20 || r == 0x7f {
			return false
		}
	}
	return true
}

func NormalizeMCPAppsMimeType(mime string) string {
	mime = strings.ToLower(strings.TrimSpace(mime))
	if mime == "" {
		return ""
	}
	parts := strings.Split(mime, ";")
	main := strings.TrimSpace(parts[0])
	params := make([]string, 0, len(parts)-1)
	for _, p := range parts[1:] {
		p = strings.TrimSpace(p)
		if p == "" {
			continue
		}
		if i := strings.Index(p, "="); i >= 0 {
			p = strings.TrimSpace(p[:i]) + "=" + strings.TrimSpace(p[i+1:])
		}
		params = append(params, p)
	}
	sort.Strings(params)
	if len(params) == 0 {
		return main
	}
	return main + ";" + strings.Join(params, ";")
}

func IsMCPAppMimeType(mime string) bool {
	n := NormalizeMCPAppsMimeType(mime)
	if !strings.HasPrefix(n, "text/html;") && n != "text/html" {
		return false
	}
	for _, p := range strings.Split(n, ";")[1:] {
		if p == "profile=mcp-app" {
			return true
		}
	}
	return false
}

type MCPResourceContent struct {
	URI      string
	MimeType string
	Text     string
	Blob     string
	Meta     map[string]any
}

func DecodeUIResource(requestedURI string, raw json.RawMessage) (*MCPResourceContent, error) {
	if !IsUIResourceURI(requestedURI) {
		return nil, &MCPAppsError{Code: "invalid_uri", Message: "not a ui:// resource: " + requestedURI}
	}
	if len(raw) == 0 {
		return nil, &MCPAppsError{Code: "empty_result", Message: "resources/read returned no result"}
	}
	var result struct {
		Contents []struct {
			URI      string         `json:"uri"`
			MimeType string         `json:"mimeType"`
			Text     string         `json:"text"`
			Blob     string         `json:"blob"`
			Meta     map[string]any `json:"_meta"`
		} `json:"contents"`
	}
	if err := json.Unmarshal(raw, &result); err != nil {
		return nil, &MCPAppsError{Code: "invalid_result", Message: "resources/read result is not JSON: " + err.Error()}
	}
	for _, c := range result.Contents {
		if c.URI != requestedURI {
			continue
		}
		if !IsMCPAppMimeType(c.MimeType) {
			return nil, &MCPAppsError{Code: "unsupported_mime_type", Message: "ui:// resource " + requestedURI + " is " + c.MimeType + ", not " + MCPAppMimeType}
		}
		if c.Text == "" && c.Blob == "" {
			return nil, &MCPAppsError{Code: "empty_content", Message: "ui:// resource " + requestedURI + " has neither text nor blob"}
		}
		return &MCPResourceContent{URI: c.URI, MimeType: NormalizeMCPAppsMimeType(c.MimeType), Text: c.Text, Blob: c.Blob, Meta: c.Meta}, nil
	}
	return nil, &MCPAppsError{Code: "resource_not_found", Message: "resources/read returned no content for " + requestedURI}
}

type MCPAppsError struct {
	Code    string
	Message string
}

func (e *MCPAppsError) Error() string { return "mcp apps: " + e.Code + ": " + e.Message }

type MCPCallResult struct {
	Content           []any
	StructuredContent json.RawMessage
	Meta              map[string]any
	IsError           bool
}

func DecodeMCPCallResult(raw json.RawMessage) (*MCPCallResult, error) {
	if len(raw) == 0 {
		return nil, &MCPAppsError{Code: "empty_result", Message: "tools/call returned no result"}
	}
	var result struct {
		Content           []any           `json:"content"`
		StructuredContent json.RawMessage `json:"structuredContent"`
		Meta              map[string]any  `json:"_meta"`
		IsError           bool            `json:"isError"`
	}
	if err := json.Unmarshal(raw, &result); err != nil {
		return nil, &MCPAppsError{Code: "invalid_result", Message: "tools/call result is not JSON: " + err.Error()}
	}
	sc := result.StructuredContent
	if len(sc) > 0 && string(sc) == "null" {
		sc = nil
	}
	return &MCPCallResult{Content: result.Content, StructuredContent: sc, Meta: result.Meta, IsError: result.IsError}, nil
}

func (r *MCPCallResult) ToMap() map[string]any {
	out := map[string]any{"content": r.Content}
	if len(r.StructuredContent) > 0 {
		out["structuredContent"] = r.StructuredContent
	}
	if len(r.Meta) > 0 {
		out["_meta"] = r.Meta
	}
	if r.IsError {
		out["isError"] = true
	}
	return out
}

// ---------------------------------------------------------------- CSP ----

type MCPCSPMeta struct {
	ConnectDomains  []string
	ResourceDomains []string
	FrameDomains    []string
	BaseURIDomains  []string
}

func ParseMCPCSP(resourceMeta map[string]any) MCPCSPMeta {
	var out MCPCSPMeta
	ui, _ := resourceMeta["ui"].(map[string]any)
	if ui == nil {
		return out
	}
	csp, _ := ui["csp"].(map[string]any)
	if csp == nil {
		return out
	}
	out.ConnectDomains = cspDomainList(csp["connectDomains"])
	out.ResourceDomains = cspDomainList(csp["resourceDomains"])
	out.FrameDomains = cspDomainList(csp["frameDomains"])
	out.BaseURIDomains = cspDomainList(csp["baseUriDomains"])
	return out
}

var cspDomainToken = regexp.MustCompile(`^[A-Za-z][A-Za-z0-9+.\-]*://[A-Za-z0-9.\-*_:/\[\]%@!$&()+=~#,]*$`)

func cspDomainList(raw any) []string {
	list, ok := raw.([]any)
	if !ok {
		return nil
	}
	out := make([]string, 0, len(list))
	for _, item := range list {
		s, ok := item.(string)
		if !ok {
			continue
		}
		s = strings.TrimSpace(s)
		if s == "" || len(s) > 512 || !cspDomainToken.MatchString(s) {
			continue
		}
		out = append(out, s)
	}
	return out
}

// cspCleanDomains keeps only well-formed origin tokens from a []string.
func cspCleanDomains(domains []string) []string {
	raw := make([]any, 0, len(domains))
	for _, d := range domains {
		raw = append(raw, d)
	}
	return cspDomainList(raw)
}

func (c MCPCSPMeta) DeclaredOrigins() []string {
	out := []string{}
	out = append(out, c.ConnectDomains...)
	out = append(out, c.ResourceDomains...)
	out = append(out, c.FrameDomains...)
	out = append(out, c.BaseURIDomains...)
	return out
}

var cspKeywords = map[string]struct{}{
	"'self'": {}, "'unsafe-inline'": {}, "'none'": {}, "data:": {},
}

func CSPKeywords() []string {
	out := make([]string, 0, len(cspKeywords))
	for k := range cspKeywords {
		out = append(out, k)
	}
	sort.Strings(out)
	return out
}

func (c MCPCSPMeta) BuildCSP() string {
	join := func(keywords []string, domains []string) string {
		parts := append([]string(nil), keywords...)
		parts = append(parts, cspCleanDomains(domains)...)
		return strings.Join(parts, " ")
	}
	// Every list is filtered again here, not only in ParseMCPCSP, so the
	// non-loosening theorem holds for any MCPCSPMeta value, however it was
	// constructed (INV-MCPAPP-09 is a property of BuildCSP itself).
	resource := cspCleanDomains(c.ResourceDomains)
	directives := []string{
		"default-src 'none'",
		"script-src " + join([]string{"'self'", "'unsafe-inline'"}, resource),
		"style-src " + join([]string{"'self'", "'unsafe-inline'"}, resource),
		"connect-src " + join([]string{"'self'"}, c.ConnectDomains),
		"img-src " + join([]string{"'self'", "data:"}, resource),
		"font-src " + join([]string{"'self'"}, resource),
		"media-src " + join([]string{"'self'", "data:"}, resource),
		"frame-src " + join(nil, c.FrameDomains),
		"object-src 'none'",
		"base-uri " + join(nil, c.BaseURIDomains),
	}
	for i, d := range directives {
		switch {
		case strings.HasPrefix(d, "frame-src ") && strings.TrimSpace(strings.TrimPrefix(d, "frame-src ")) == "":
			directives[i] = "frame-src 'none'"
		case strings.HasPrefix(d, "base-uri ") && strings.TrimSpace(strings.TrimPrefix(d, "base-uri ")) == "":
			directives[i] = "base-uri 'self'"
		}
	}
	return strings.Join(directives, "; ") + ";"
}

func EscapeCSPAttr(csp string) string {
	r := strings.NewReplacer(`&`, `&amp;`, `"`, `&quot;`, `<`, `&lt;`, `>`, `&gt;`)
	return r.Replace(csp)
}

var (
	cspDoctype  = regexp.MustCompile(`(?is)^\s*<!doctype[^>]*>`)
	cspHTMLOpen = regexp.MustCompile(`(?i)<html[^>]*>`)
)

func InjectCSPMeta(html, csp string) string {
	if html == "" {
		return html
	}
	meta := `<meta http-equiv="Content-Security-Policy" content="` + EscapeCSPAttr(csp) + `">`
	wrapped := "<head>" + meta + "</head>"
	if loc := cspDoctype.FindStringIndex(html); loc != nil {
		return html[:loc[1]] + wrapped + html[loc[1]:]
	}
	if loc := cspHTMLOpen.FindStringIndex(html); loc != nil {
		return html[:loc[0]] + wrapped + html[loc[0]:]
	}
	return wrapped + html
}
