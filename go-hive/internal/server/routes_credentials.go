package server

// Parity: framework/server/routes_credentials.py::register_routes
//
// Composition entry point for the credential route family. The handlers, the
// credential store wiring and the env-sync bridge live in
// internal/server/routescredentials; this wrapper projects the live
// SessionManager onto the subpackage's narrow SessionRef seam and keeps one
// registration entry point plus the package-level exports other server files
// and the CLI already import.

import (
	"net/http"

	"github.com/shark2202/go_hive/go-hive/internal/credentials"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routescredentials"
)

// CredentialRouteDeps carries the seams the credential routes read. Home is
// the resolved hive home; Store overrides the lazily built encrypted store.
// Manager resolves the live session behind a credential-form submission; nil
// leaves that route answering 404 (no session surface).
type CredentialRouteDeps struct {
	Home       hivehome.Home
	Store      routescredentials.CredentialStore
	Manager    *SessionManager
	Specs      func() []routescredentials.CredentialSpecView
	SpecsStore func() routescredentials.CredentialStore
	Accounts   func() map[string][]map[string]any
	// Resync forces a credential resync. Nil installs the production default
	// when the caller supplied Home: force-fetch Aden tokens when ADEN_API_KEY
	// is set, otherwise re-read the local sources.
	Resync func() error
	// AdenClient is the Aden client used by the default resync/store wiring.
	// Nil builds one from ADEN_API_KEY and ADEN_API_URL; tests inject a fake.
	AdenClient             credentials.AdenSyncClient
	ValidateKey            func(providerID, apiKey string) (map[string]any, error)
	PublishCredentialEvent func(connected bool, credentialID, provider string)
	// SyncEnv mirrors saved credentials into the process environment after a
	// write or resync. Nil installs the store-backed default, which is armed
	// only when the caller supplied Home.
	SyncEnv func()
}

// CredentialSpecView is the settings credential row shape the specs route
// serves; the projection lives in routescredentials.
type CredentialSpecView = routescredentials.CredentialSpecView

// credentialRouteStore keeps the historical parent-local name for the
// credential store slice the route tests inject.
type credentialRouteStore = routescredentials.CredentialStore

// RegisterCredentialRoutes mounts the credential routes through the extracted
// subpackage, projecting the live SessionManager onto the credential-form
// session seam.
func RegisterCredentialRoutes(mux *http.ServeMux, deps CredentialRouteDeps) {
	routescredentials.RegisterRoutes(mux, routescredentials.Deps{
		Home:                   deps.Home,
		Store:                  deps.Store,
		Session:                credentialFormSession(deps.Manager),
		Specs:                  deps.Specs,
		SpecsStore:             deps.SpecsStore,
		Accounts:               deps.Accounts,
		Resync:                 deps.Resync,
		AdenClient:             deps.AdenClient,
		ValidateKey:            deps.ValidateKey,
		PublishCredentialEvent: deps.PublishCredentialEvent,
		SyncEnv:                deps.SyncEnv,
	})
}

// SyncCredentialEnv is the serve-startup env bridge: it exports every saved
// credential under the env names the settings page advertises. The
// implementation lives in routescredentials; the CLI keeps this entry point.
func SyncCredentialEnv(home hivehome.Home) credentials.EnvSyncResult {
	return routescredentials.SyncCredentialEnv(home)
}

// specProvider is the historical parent-local name for the credential →
// provider projection the credential events read. The implementation lives in
// routescredentials.
func specProvider(specs []CredentialSpecView, credentialID string) string {
	return routescredentials.SpecProvider(specs, credentialID)
}
