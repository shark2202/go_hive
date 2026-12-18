package integrations

// Module-side OAuth2 refresh declarations.
//
// Upstream keeps the OAuth2 refresh material in the credential store
// (client_id / client_secret / refresh_token keys) and refreshes it in
// core/framework/credentials before the tool sees an expired token. The Go
// port resolves module credentials from the environment, so the same three
// fields are read from environment variables here and the grant itself runs
// through integrationkit's TokenRefresher.
//
// Only modules whose upstream credential is OAuth2 declare this:
//
//	google    calendar/gmail/docs/sheets  (credentials/email.py: "Google OAuth2 access token")
//	hubspot   hubspot_tool                (credentials/hubspot.py: "Private App or OAuth2")
//	zoho_crm  zoho_crm_tool               (credentials/zoho.py: client_id/client_secret/refresh_token)
//
// Every other module keeps a static API key and is unaffected.

import (
	"context"
	"errors"
	"os"
	"strings"

	"github.com/shark2202/go_hive/go-hive/internal/tools/integrationkit"
)

// oauthEnv names the environment variables describing one module's OAuth2
// refresh-token credential. The token endpoint is <tokenURLVar> when set, then
// defaultTokenURL (Zoho derives both from its accounts domain).
type oauthEnv struct {
	module          string
	defaultTokenURL string
	clientIDVar     string
	clientSecretVar string
	refreshTokenVar string
	accessTokenVar  string
	tokenURLVar     string
	expiryVar       string
}

// oauthRefreshFromEnv resolves one module's refresh settings. Nil is returned
// when the operator configured no OAuth material at all, so a plain static
// token keeps its historical behaviour (including the provider's own 401
// message); once any OAuth variable is present the refresh path owns the
// credential and its failures are reported explicitly.
func oauthRefreshFromEnv(getenv func(string) string, spec oauthEnv) *integrationkit.OAuth2Refresh {
	if getenv == nil {
		getenv = os.Getenv
	}
	settings := &integrationkit.OAuth2Refresh{
		Module:       spec.module,
		TokenURL:     strings.TrimSpace(getenv(spec.tokenURLVar)),
		ClientID:     strings.TrimSpace(getenv(spec.clientIDVar)),
		ClientSecret: strings.TrimSpace(getenv(spec.clientSecretVar)),
		RefreshToken: strings.TrimSpace(getenv(spec.refreshTokenVar)),
		AccessToken:  strings.TrimSpace(getenv(spec.accessTokenVar)),
		ExpiresAt:    integrationkit.ParseTokenExpiry(getenv(spec.expiryVar)),
		TokenEnv:     spec.accessTokenVar,
		RefreshEnv:   spec.refreshTokenVar,
	}
	if settings.TokenURL == "" {
		settings.TokenURL = spec.defaultTokenURL
	}
	if settings.ClientID == "" && settings.ClientSecret == "" && settings.RefreshToken == "" && settings.ExpiresAt == nil {
		return nil
	}
	return settings
}

// batch5Lane3OAuth is the shared `google` credential used by calendar, gmail,
// docs and sheets.
func batch5Lane3OAuth(getenv func(string) string) *integrationkit.OAuth2Refresh {
	return oauthRefreshFromEnv(getenv, oauthEnv{
		module:          "google",
		defaultTokenURL: "https://oauth2.googleapis.com/token",
		clientIDVar:     "GOOGLE_CLIENT_ID",
		clientSecretVar: "GOOGLE_CLIENT_SECRET",
		refreshTokenVar: "GOOGLE_REFRESH_TOKEN",
		accessTokenVar:  "GOOGLE_ACCESS_TOKEN",
		tokenURLVar:     "GOOGLE_TOKEN_URL",
		expiryVar:       "GOOGLE_ACCESS_TOKEN_EXPIRES_AT",
	})
}

// oauthValueError renders a refresh failure as the tool's value payload.
func oauthValueError(err error) map[string]any {
	var refreshErr *integrationkit.OAuthRefreshError
	if errors.As(err, &refreshErr) {
		return refreshErr.ValueError()
	}
	if err == nil {
		return nil
	}
	return map[string]any{"error": err.Error()}
}

// oauthModuleToken resolves a module credential through the refresh-aware
// path and reports whether a 401 can be retried with a freshly minted token.
func oauthModuleToken(ctx context.Context, rt *Runtime, moduleID string) (string, bool, map[string]any) {
	cfg := moduleConfig(rt, moduleID)
	token, _, err := rt.ModuleToken(ctx, cfg)
	if err != nil {
		return "", false, oauthValueError(err)
	}
	return token, rt.OAuthRefreshable(moduleID), nil
}

// moduleConfig returns one module's config from the runtime.
func moduleConfig(rt *Runtime, moduleID string) *ModuleConfig {
	if rt == nil || rt.Modules == nil {
		return nil
	}
	return rt.Modules[moduleID]
}

// moduleToken resolves the module's own credential from WithCredential or the
// runtime environment lookup.
func moduleToken(rt *Runtime, moduleID string) string {
	if rt == nil || rt.Modules == nil {
		return ""
	}
	cfg := rt.Modules[moduleID]
	if cfg == nil {
		return ""
	}
	getenv := rt.Getenv
	if getenv == nil {
		getenv = os.Getenv
	}
	token, _ := cfg.ResolvedToken(getenv)
	return strings.TrimSpace(token)
}
