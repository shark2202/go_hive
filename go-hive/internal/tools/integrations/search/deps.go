package search

// Dependency seams: the HTTP client, environment lookup, clock and retry sleep
// the web_search tool reads through. Tests inject every seam so no assertion
// depends on a developer's HIVE_* exports or on real backoff waits.

import (
	"context"
	"errors"
	"net"
	"net/http"
	"os"
	"strings"
	"time"
)

// Deps carries the injectable side effects of the web_search tool. Register
// fills nil fields with the process defaults, so the zero value is usable.
type Deps struct {
	// HTTP is the transport every provider request runs on.
	HTTP *http.Client
	// Getenv resolves BRAVE_SEARCH_API_KEY / GOOGLE_API_KEY / GOOGLE_CSE_ID.
	Getenv func(string) string
	// Clock supplies Runtime.Now; the search actions do not read it directly.
	Clock func() time.Time
	// Sleep backs the 429 retry ladder; tests replace it with a no-op.
	Sleep func(context.Context, time.Duration) error
	// BaseURL points every search module at one fake upstream (tests).
	BaseURL string
}

func (deps Deps) withDefaults() Deps {
	if deps.Getenv == nil {
		deps.Getenv = os.Getenv
	}
	if deps.Clock == nil {
		deps.Clock = time.Now
	}
	if deps.Sleep == nil {
		deps.Sleep = sleepContext
	}
	deps.BaseURL = strings.TrimRight(strings.TrimSpace(deps.BaseURL), "/")
	return deps
}

// DefaultDeps returns the process defaults for the standalone registry.
func DefaultDeps() Deps { return Deps{}.withDefaults() }

// Option mutates the standalone registry dependency bundle.
type Option func(*Deps)

// WithHTTPClient swaps the transport used by both providers.
func WithHTTPClient(client *http.Client) Option {
	return func(deps *Deps) { deps.HTTP = client }
}

// WithGetenv overrides environment lookup (credential tests).
func WithGetenv(fn func(string) string) Option {
	return func(deps *Deps) { deps.Getenv = fn }
}

// WithClock overrides Runtime.Now.
func WithClock(now func() time.Time) Option {
	return func(deps *Deps) { deps.Clock = now }
}

// WithSleep swaps the retry backoff.
func WithSleep(sleep func(context.Context, time.Duration) error) Option {
	return func(deps *Deps) { deps.Sleep = sleep }
}

// WithBaseURL points every search module at one fake upstream.
func WithBaseURL(base string) Option {
	return func(deps *Deps) { deps.BaseURL = strings.TrimRight(base, "/") }
}

// sleepContext waits for d unless the context ends first.
func sleepContext(ctx context.Context, d time.Duration) error {
	timer := time.NewTimer(d)
	defer timer.Stop()
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-timer.C:
		return nil
	}
}

// envValue reads one environment value through the runtime seam.
func envValue(rt *Runtime, name string) string {
	if rt == nil || rt.Getenv == nil {
		return os.Getenv(name)
	}
	return rt.Getenv(name)
}

// httpClient returns a client bounded by timeout, keeping a stricter timeout
// already configured on the injected client.
func httpClient(rt *Runtime, timeout time.Duration) *http.Client {
	base := http.DefaultClient
	if rt != nil && rt.HTTP != nil && rt.HTTP.Inner != nil {
		base = rt.HTTP.Inner
	}
	if base.Timeout > 0 && base.Timeout <= timeout {
		return base
	}
	clone := *base
	clone.Timeout = timeout
	return &clone
}

// isTimeout reports whether err is a deadline/timeout failure.
func isTimeout(err error) bool {
	if err == nil {
		return false
	}
	if errors.Is(err, context.DeadlineExceeded) {
		return true
	}
	var netErr net.Error
	if errors.As(err, &netErr) && netErr.Timeout() {
		return true
	}
	return os.IsTimeout(err)
}
