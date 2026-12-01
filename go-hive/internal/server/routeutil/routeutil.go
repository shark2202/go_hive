// Package routeutil holds the HTTP/JSON helpers shared by the server package
// and its route subpackages: response writing, Python-compatible value
// conversion, JSON body decoding, SSE frames, and the browser bridge's raw
// HTTP/1.0-over-TCP request framing. Route subpackages import this package
// instead of the server assembly package, so dependencies point downward.
package routeutil

// Parity-exempt: Go-side extraction of internal/server's shared HTTP/JSON
// helpers; upstream has no equivalent package boundary.

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/llm"
)

// MaxJSONBodyBytes is the JSON body cap shared with the server package.
// Upstream aiohttp configures client_max_size=20 MiB for the whole app
// (framework/server/app.py::create_app); a JSON body past it is refused with
// 413 before the handler parses it.
const MaxJSONBodyBytes int64 = 20 << 20 // 20 MiB

// InternalServerError is the generic 500 body message the routes return when
// a handler leaves a failure uncaught upstream.
const InternalServerError = "Internal server error"

// ErrBodyTooLarge reports a request body past MaxJSONBodyBytes. The server
// package aliases this sentinel so errors from its own limited reads and from
// DecodeJSONValue are both recognised by WriteBodyFailure.
var ErrBodyTooLarge = errors.New("request body too large")

// WriteJSON writes status and body as a JSON response, matching the server
// package's historical helper byte-for-byte.
func WriteJSON(w http.ResponseWriter, status int, body any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(body)
}

// WriteBodyFailure maps a JSON body read/decode failure to upstream's
// response: a body past the shared cap is 413 (aiohttp's client_max_size
// guard), while every other failure keeps the handler's own status and
// message. Callers that catch JSONDecodeError-like failures pass 400; the
// routes upstream leaves uncaught pass 500 and InternalServerError.
func WriteBodyFailure(w http.ResponseWriter, err error, status int, message string) {
	if errors.Is(err, ErrBodyTooLarge) {
		WriteJSON(w, http.StatusRequestEntityTooLarge, map[string]any{"error": "Request body too large"})
		return
	}
	WriteJSON(w, status, map[string]any{"error": message})
}

// DecodeJSONValue reads at most MaxJSONBodyBytes from r and decodes one JSON
// value with the same json.loads semantics as DecodeJSONBytes.
func DecodeJSONValue(r *http.Request) (any, error) {
	data, err := readLimitedBody(r, MaxJSONBodyBytes)
	if err != nil {
		return nil, err
	}
	return DecodeJSONBytes(data)
}

// DecodeJSONBytes mirrors Python json.loads: one value, no trailing data.
func DecodeJSONBytes(data []byte) (any, error) {
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.UseNumber()
	var decoded any
	if err := decoder.Decode(&decoded); err != nil {
		return nil, err
	}
	if _, err := decoder.Token(); err != io.EOF {
		return nil, errors.New("trailing data after JSON value")
	}
	return decoded, nil
}

// ReadJSONObject reads one JSON object from path, mirroring the server
// package's historical helper: a non-object document is an error, not an
// empty map.
func ReadJSONObject(path string) (map[string]any, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	decoded, err := DecodeJSONBytes(data)
	if err != nil {
		return nil, err
	}
	object, ok := decoded.(map[string]any)
	if !ok {
		return nil, errors.New("not a JSON object")
	}
	return object, nil
}

// AppVersionFromEnv resolves the app version stamped into the JSON sidecars
// the routes rewrite: explicit HIVE_APP_VERSION wins, otherwise "0.0.0".
func AppVersionFromEnv() string {
	if value := os.Getenv("HIVE_APP_VERSION"); value != "" {
		return value
	}
	return "0.0.0"
}

// WriteJSONObjectAtomic renders data as indented JSON and renames it into
// place, so a reader never observes a partially written document. The temp
// file is created beside the target with prefix so concurrent writers in the
// same directory cannot collide.
func WriteJSONObjectAtomic(path string, data map[string]any, prefix string) error {
	rendered, err := json.MarshalIndent(data, "", "  ")
	if err != nil {
		return err
	}
	dir := filepath.Dir(path)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return err
	}
	tmp, err := os.CreateTemp(dir, prefix+"*.json.tmp")
	if err != nil {
		return err
	}
	tmpName := tmp.Name()
	defer os.Remove(tmpName)
	if _, err := tmp.Write(rendered); err != nil {
		tmp.Close()
		return err
	}
	if err := tmp.Sync(); err != nil {
		tmp.Close()
		return err
	}
	if err := tmp.Close(); err != nil {
		return err
	}
	return os.Rename(tmpName, path)
}

// PyTruthy mirrors Python truthiness over decoded JSON values: nil, false,
// zero numbers, empty strings/arrays/objects are falsy; everything else
// (including unknown types) is truthy.
func PyTruthy(value any) bool {
	switch v := value.(type) {
	case nil:
		return false
	case bool:
		return v
	case string:
		return v != ""
	case json.Number:
		f, err := v.Float64()
		return err != nil || f != 0
	case float64:
		return v != 0
	case float32:
		return v != 0
	case int:
		return v != 0
	case int64:
		return v != 0
	case []any:
		return len(v) > 0
	case map[string]any:
		return len(v) > 0
	}
	return true
}

// PyIntValue mirrors isinstance(value, int) for a JSON-decoded value.
// Python's bool is a subclass of int, so true counts as 1.
func PyIntValue(value any) (int, bool) {
	switch typed := value.(type) {
	case bool:
		if typed {
			return 1, true
		}
		return 0, true
	case int:
		return typed, true
	case int64:
		return int(typed), true
	case json.Number:
		text := typed.String()
		if strings.ContainsAny(text, ".eE") {
			return 0, false
		}
		parsed, err := strconv.ParseInt(text, 10, 64)
		if err != nil {
			return 0, false
		}
		return int(parsed), true
	case float64:
		if typed != float64(int64(typed)) {
			return 0, false
		}
		return int(typed), true
	}
	return 0, false
}

// PyIntLoose mirrors the lenient int() calls the routes apply to decoded JSON
// values: numeric strings (underscores stripped), floats (truncated) and
// booleans are all accepted. PyIntValue keeps the strict isinstance(int)
// semantics; this helper is for the fields upstream coerces with int(value).
func PyIntLoose(value any) (int64, bool) {
	switch typed := value.(type) {
	case nil:
		return 0, false
	case bool:
		if typed {
			return 1, true
		}
		return 0, true
	case json.Number:
		text := typed.String()
		if parsed, err := strconv.ParseInt(text, 10, 64); err == nil {
			return parsed, true
		}
		if parsedFloat, err := strconv.ParseFloat(text, 64); err == nil {
			return int64(parsedFloat), true
		}
		return 0, false
	case float64:
		return int64(typed), true
	case string:
		text := strings.TrimSpace(typed)
		text = strings.ReplaceAll(text, "_", "")
		if parsed, err := strconv.ParseInt(text, 10, 64); err == nil {
			return parsed, true
		}
		return 0, false
	}
	return 0, false
}

// ProviderEnvVars is the provider → API-key env var table the LLM config
// routes and the credential delete cleanup share. Upstream imports
// PROVIDER_ENV_VARS from framework.server.routes_config.
var ProviderEnvVars = []struct{ Provider, EnvVar string }{
	{"anthropic", "ANTHROPIC_API_KEY"},
	{"openai", "OPENAI_API_KEY"},
	{"gemini", "GEMINI_API_KEY"},
	{"google", "GOOGLE_API_KEY"},
	{"minimax", "MINIMAX_API_KEY"},
	{"groq", "GROQ_API_KEY"},
	{"cerebras", "CEREBRAS_API_KEY"},
	{"openrouter", "OPENROUTER_API_KEY"},
	{"mistral", "MISTRAL_API_KEY"},
	{"together", "TOGETHER_API_KEY"},
	{"together_ai", "TOGETHER_API_KEY"},
	{"deepseek", "DEEPSEEK_API_KEY"},
	{"kimi", "KIMI_API_KEY"},
	{"hive", "HIVE_API_KEY"},
}

// ProviderEnvVarFor resolves a provider id (case-insensitive) to the env var
// that carries its API key.
func ProviderEnvVarFor(provider string) (string, bool) {
	lower := strings.ToLower(provider)
	for _, entry := range ProviderEnvVars {
		if entry.Provider == lower {
			return entry.EnvVar, true
		}
	}
	return "", false
}

// ProviderCredentialIDs maps a provider id to the credential-store id its key
// is saved under. The LLM config routes and the models page resolve API keys
// through the same table, so a saved key is never found by one and missed by
// the other.
var ProviderCredentialIDs = map[string]string{
	"anthropic":   "anthropic",
	"openai":      "openai",
	"gemini":      "gemini",
	"google":      "gemini",
	"minimax":     "minimax",
	"groq":        "groq",
	"cerebras":    "cerebras",
	"openrouter":  "openrouter",
	"mistral":     "mistral",
	"together":    "together",
	"together_ai": "together",
	"deepseek":    "deepseek",
	"kimi":        "kimi",
	"hive":        "hive",
}

// SubscriptionDefinition is one subscription row's static description, before
// its preset is looked up.
type SubscriptionDefinition struct {
	ID          string
	Name        string
	Description string
	Flag        string
}

// SubscriptionDefinitions is the subscription table shared by the LLM config
// routes and the models overview. Order matches upstream's route module.
var SubscriptionDefinitions = []SubscriptionDefinition{
	{"claude_code", "Claude Code Subscription", "Use your Claude Max/Pro plan", "use_claude_code_subscription"},
	{"zai_code", "ZAI Code Subscription", "Use your ZAI Code plan", "use_zai_code_subscription"},
	{"codex", "OpenAI Codex Subscription", "Use your Codex/ChatGPT Plus plan", "use_codex_subscription"},
	{"minimax_code", "MiniMax Coding Key", "Use your MiniMax coding key", "use_minimax_code_subscription"},
	{"kimi_code", "Kimi Code Subscription", "Use your Kimi Code plan", "use_kimi_code_subscription"},
	{"hive_llm", "Hive LLM", "Use your Hive API key", "use_hive_llm_subscription"},
	{"antigravity", "Antigravity Subscription", "Use your Google/Gemini plan", "use_antigravity_subscription"},
}

// Subscription is the subscription row the LLM config and models routes
// return.
type Subscription struct {
	ID           string `json:"id"`
	Name         string `json:"name"`
	Description  string `json:"description"`
	Provider     string `json:"provider"`
	Flag         string `json:"flag"`
	DefaultModel string `json:"default_model"`
	APIBase      string `json:"api_base,omitempty"`
}

// BuildSubscriptions renders the subscription rows from their presets.
//
// Parity: framework/server/routes_config.py::_build_subscriptions
func BuildSubscriptions() ([]Subscription, error) {
	out := make([]Subscription, 0, len(SubscriptionDefinitions))
	for _, definition := range SubscriptionDefinitions {
		preset, ok := llm.GetPreset(definition.ID)
		if !ok {
			return nil, errors.New("Missing preset for subscription " + definition.ID)
		}
		row := Subscription{
			ID:           definition.ID,
			Name:         definition.Name,
			Description:  definition.Description,
			Provider:     preset.Provider,
			Flag:         definition.Flag,
			DefaultModel: preset.Model,
		}
		if preset.APIBase != "" {
			row.APIBase = preset.APIBase
		}
		out = append(out, row)
	}
	return out, nil
}

// PyStr mirrors Python's str() over a JSON-decoded value: nil is "", bools are
// True/False, floats keep a Python-style repr (an integral float gains ".0"),
// and anything else falls back to %v.
func PyStr(value any) string {
	switch v := value.(type) {
	case nil:
		return ""
	case string:
		return v
	case bool:
		if v {
			return "True"
		}
		return "False"
	case json.Number:
		return v.String()
	case float64:
		s := strconv.FormatFloat(v, 'g', -1, 64)
		if !strings.ContainsAny(s, ".eE") && !strings.Contains(s, "Inf") && !strings.Contains(s, "NaN") {
			s += ".0"
		}
		return s
	case float32:
		return PyStr(float64(v))
	case int:
		return strconv.Itoa(v)
	case int64:
		return strconv.FormatInt(v, 10)
	}
	return fmt.Sprintf("%v", value)
}

// PyFloat mirrors float(value) over the values the routes read back out of
// decoded JSON: numbers and bools convert, numeric strings are trimmed and
// parsed, and everything else is rejected.
func PyFloat(value any) (float64, bool) {
	switch v := value.(type) {
	case json.Number:
		f, err := v.Float64()
		if err != nil {
			return 0, false
		}
		return f, true
	case float64:
		return v, true
	case float32:
		return float64(v), true
	case int:
		return float64(v), true
	case int64:
		return float64(v), true
	case string:
		f, err := strconv.ParseFloat(strings.TrimSpace(v), 64)
		if err != nil {
			return 0, false
		}
		return f, true
	case bool:
		if v {
			return 1, true
		}
		return 0, true
	}
	return 0, false
}

// WriteNamedSSEEvent renders one SSE frame with an explicit event name, as
// SSEResponse.send_event(event=...) does.
func WriteNamedSSEEvent(w http.ResponseWriter, flusher http.Flusher, eventType string, payload map[string]any) {
	encoded, err := json.Marshal(payload)
	if err != nil {
		return
	}
	_, _ = fmt.Fprintf(w, "event: %s\ndata: %s\n\n", eventType, encoded)
	flusher.Flush()
}

// BridgeProbeTimeout is the short deadline the browser-bridge status probes
// use; a silent local socket must not stall the route.
const BridgeProbeTimeout = 500 * time.Millisecond

// BridgeHTTPRequest speaks the browser bridge's HTTP/1.0-over-TCP contract and
// reads the response to EOF (the bridge closes after replying).
func BridgeHTTPRequest(addr, request string, timeout time.Duration) ([]byte, error) {
	connection, err := net.DialTimeout("tcp", addr, timeout)
	if err != nil {
		return nil, err
	}
	defer func() { _ = connection.Close() }()
	_ = connection.SetDeadline(time.Now().Add(timeout))
	if _, err := io.WriteString(connection, request); err != nil {
		return nil, err
	}
	return io.ReadAll(connection)
}

// BridgeResponseBody splits a raw bridge reply at the header terminator and
// returns the body after it.
func BridgeResponseBody(raw []byte) ([]byte, bool) {
	marker := []byte("\r\n\r\n")
	index := bytes.Index(raw, marker)
	if index < 0 {
		return nil, false
	}
	return raw[index+len(marker):], true
}

// readLimitedBody reads at most limit bytes and reports ErrBodyTooLarge rather
// than truncating silently.
func readLimitedBody(r *http.Request, limit int64) ([]byte, error) {
	if r == nil || r.Body == nil {
		return nil, nil
	}
	data, err := io.ReadAll(io.LimitReader(r.Body, limit+1))
	if err != nil {
		return nil, err
	}
	if int64(len(data)) > limit {
		return nil, ErrBodyTooLarge
	}
	return data, nil
}
