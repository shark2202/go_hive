package ai

// Local type aliases keep the moved provider code reading like the rest of the
// integrations port while this package depends on integrationkit only.

import (
	"net/http"

	"github.com/shark2202/go_hive/go-hive/internal/tools/integrationkit"
)

type (
	Tool         = integrationkit.Tool
	Action       = integrationkit.Action
	Runtime      = integrationkit.Runtime
	Registry     = integrationkit.Registry
	ActionFunc   = integrationkit.ActionFunc
	ModuleConfig = integrationkit.ModuleConfig
	Option       = integrationkit.Option
	httpClient   = integrationkit.HTTPClient
)

func newHTTPClient(client *http.Client) *httpClient { return integrationkit.NewHTTPClient(client) }

func WithHTTPClient(client *http.Client) Option { return integrationkit.WithHTTPClient(client) }

func WithBaseURL(moduleID, baseURL string) Option {
	return integrationkit.WithBaseURL(moduleID, baseURL)
}

func WithGetenv(fn func(string) string) Option { return integrationkit.WithGetenv(fn) }

func WithRoots(roots ...string) Option { return integrationkit.WithRoots(roots...) }
