package schedchat

// Local type aliases keep the moved provider code reading like the rest of the
// integrations port while this package depends on integrationkit only. The
// option helpers forward to the kit so tests and embedders keep the historical
// spelling.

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

func WithHTTPClient(client *http.Client) Option { return integrationkit.WithHTTPClient(client) }

func WithBaseURL(moduleID, baseURL string) Option {
	return integrationkit.WithBaseURL(moduleID, baseURL)
}

func WithCredential(moduleID, value string) Option {
	return integrationkit.WithCredential(moduleID, value)
}

func WithGetenv(fn func(string) string) Option { return integrationkit.WithGetenv(fn) }
