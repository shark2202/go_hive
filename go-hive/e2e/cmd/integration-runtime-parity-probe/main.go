// Command integration-runtime-parity-probe is the Go half of the bounded
// integration runtime-parity harness in go_hive/scripts/gen_integration_runtime_parity.py.
//
// It reads one job from stdin, points one integration registry at a local
// fixture server, executes exactly one provider action and prints the result
// as JSON. It is harness-only: no product code path imports it, and it never
// touches the network unless the caller supplies a non-loopback base URL.
//
// Job shape:
//
//	{"registry":"root|notion|maps","tool":"github","action":"github_get_repo",
//	 "base_url":"http://127.0.0.1:PORT","credential":"ghp_fake",
//	 "input":{"owner":"acme","repo":"widgets"}}
//
// Output shape:
//
//	{"result":..., "go_error":"", "http_status":200}
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/tools/integrationkit"
	"github.com/shark2202/go_hive/go-hive/internal/tools/integrations"
	"github.com/shark2202/go_hive/go-hive/internal/tools/integrations/collab"
	"github.com/shark2202/go_hive/go-hive/internal/tools/integrations/webintel"
)

type job struct {
	Registry   string         `json:"registry"`
	Tool       string         `json:"tool"`
	Module     string         `json:"module"`
	Action     string         `json:"action"`
	BaseURL    string         `json:"base_url"`
	Credential string         `json:"credential"`
	Input      map[string]any `json:"input"`
}

type output struct {
	Result     any    `json:"result"`
	GoError    string `json:"go_error,omitempty"`
	HTTPStatus int    `json:"http_status"`
}

// statusRecorder remembers the last response status so the harness can compare
// the HTTP layer even when the action projects a provider payload.
type statusRecorder struct {
	base   http.RoundTripper
	status int
}

func (r *statusRecorder) RoundTrip(req *http.Request) (*http.Response, error) {
	resp, err := r.base.RoundTrip(req)
	if resp != nil {
		r.status = resp.StatusCode
	}
	return resp, err
}

// directTransport returns a clone of the default transport with proxy use
// disabled, so a stray HTTP_PROXY cannot route fixture traffic off loopback.
func directTransport() *http.Transport {
	base, _ := http.DefaultTransport.(*http.Transport)
	if base == nil {
		return &http.Transport{Proxy: nil}
	}
	clone := base.Clone()
	clone.Proxy = nil
	return clone
}

func main() {
	var spec job
	if err := json.NewDecoder(os.Stdin).Decode(&spec); err != nil {
		fail(fmt.Errorf("decode job: %w", err))
	}
	if spec.Action == "" {
		fail(fmt.Errorf("action is required"))
	}
	if spec.Tool == "" || spec.Module == "" {
		fail(fmt.Errorf("tool and module are required"))
	}
	if spec.Input == nil {
		spec.Input = map[string]any{}
	}
	spec.Input["action"] = spec.Action

	recorder := &statusRecorder{base: directTransport()}
	client := &http.Client{Transport: recorder, Timeout: 30 * time.Second}
	options := []integrationkit.Option{
		integrationkit.WithBaseURL(spec.Module, spec.BaseURL),
		integrationkit.WithCredential(spec.Module, spec.Credential),
		integrationkit.WithHTTPClient(client),
	}

	var registry *integrationkit.Registry
	switch spec.Registry {
	case "root":
		registry = integrations.New(options...)
	case "notion":
		registry = collab.NewNotionRegistry(
			collab.WithBaseURL(spec.Module, spec.BaseURL),
			collab.WithCredential(spec.Module, spec.Credential),
			collab.WithHTTPClient(client),
		)
	case "maps":
		registry = webintel.NewRegistry(
			webintel.WithBaseURL(spec.Module, spec.BaseURL),
			webintel.WithCredential(spec.Module, spec.Credential),
			webintel.WithHTTPClient(client),
		)
	default:
		fail(fmt.Errorf("unknown registry %q", spec.Registry))
	}

	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	result, err := registry.Execute(ctx, spec.Tool, spec.Input)
	out := output{Result: result, HTTPStatus: recorder.status}
	if err != nil {
		out.GoError = err.Error()
	}
	if err := json.NewEncoder(os.Stdout).Encode(out); err != nil {
		fail(fmt.Errorf("encode output: %w", err))
	}
}

func fail(err error) {
	fmt.Fprintln(os.Stderr, err)
	os.Exit(1)
}
