// Package routescredentials serves the credential routes: /api/credentials
// CRUD, the settings spec rows, OAuth status, resync and validate-key, plus
// the session credential-form submission. It depends on routeutil, hivehome,
// credentials and llm, never on the parent server package; the parent projects
// the live SessionManager onto the narrow SessionRef seam.
package routescredentials

// Parity: framework/server/routes_credentials.py::register_routes

import (
	"errors"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/credentials"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
)

// CredentialStore is the slice of the credential store these routes read.
type CredentialStore interface {
	ListCredentials() ([]string, error)
	GetCredential(string, bool) (*credentials.CredentialObject, error)
	SaveCredential(*credentials.CredentialObject) error
	DeleteCredential(string) (bool, error)
}

type CredentialSpecView struct {
	Name                  string
	CredentialID          string
	EnvVar                string
	Description           string
	HelpURL               string
	APIKeyInstructions    string
	Tools                 []string
	AdenSupported         bool
	DirectAPIKeySupported bool
	CredentialKey         string
	CredentialGroup       string
	AdenProviderName      string
}

// Deps carries the seams the credential routes read. Home is the resolved hive
// home; when it is empty the routes resolve it on registration. Session
// projects the live session behind a credential-form submission; nil leaves
// the credential-form route answering 404 (no session surface).
type Deps struct {
	Home  hivehome.Home
	Store CredentialStore
	// Session resolves the live session behind a credential-form submission.
	// Nil leaves the credential-form route answering 404 (no session surface).
	Session    func(sessionID string) (SessionRef, bool)
	Specs      func() []CredentialSpecView
	SpecsStore func() CredentialStore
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

// SessionRef is the live-session projection the credential-form route reads.
// Chat stays untyped on purpose so the route keeps its historical interface
// assertions instead of widening the seam.
type SessionRef struct {
	Chat any
}

// Routes holds the credential route state: the deps, whether the caller
// supplied Home, and the lazily built default store.
type Routes struct {
	deps      Deps
	homeGiven bool
	storeOnce sync.Once
	store     CredentialStore
	storeErr  error
}

// RegisterRoutes mounts the credential routes: specs, oauth status, resync,
// validate-key, CRUD, and the session credential-form submission.
func RegisterRoutes(mux *http.ServeMux, deps Deps) {
	homeGiven := deps.Home.Root != ""
	if deps.Home.Root == "" {
		if home, err := hivehome.Resolve(); err == nil {
			deps.Home = home
		}
	}
	routes := &Routes{deps: deps, homeGiven: homeGiven}
	if routes.deps.Resync == nil && homeGiven {
		// Production default: force-fetch Aden OAuth tokens when ADEN_API_KEY
		// is configured; without a key, re-read the local credential sources
		// and mirror them into the process environment — a key written by
		// another process becomes visible without a restart.
		routes.deps.Resync = routes.resyncCredentials
	}
	mux.HandleFunc("GET /api/credentials/specs", routes.handleListSpecs)
	mux.HandleFunc("GET /api/credentials/oauth-status", routes.handleOAuthStatus)
	mux.HandleFunc("POST /api/credentials/resync", routes.handleResync)
	mux.HandleFunc("POST /api/credentials/validate-key", routes.handleValidateKey)
	mux.HandleFunc("GET /api/credentials", routes.handleListCredentials)
	mux.HandleFunc("POST /api/credentials", routes.handleSaveCredential)
	// The secure form the agent opened (pending_input reason credential_form)
	// is answered on the session it belongs to; the handler stores the values
	// and resumes the parked loop with a non-secret confirmation.
	mux.HandleFunc("POST /api/sessions/{session_id}/credential-form", routes.handleCredentialForm)
	mux.HandleFunc("GET /api/credentials/{credential_id}", routes.handleGetCredential)
	mux.HandleFunc("DELETE /api/credentials/{credential_id}", routes.handleDeleteCredential)
}

func (rt *Routes) credentialStore() (CredentialStore, error) {
	if rt.deps.Store != nil {
		return rt.deps.Store, nil
	}
	rt.storeOnce.Do(func() {
		// Pick up a persisted key file before the encrypted storage resolves its
		// Fernet key; otherwise a fresh process generates a throwaway key and the
		// credential it just wrote becomes unreadable on the next request.
		//
		// Parity: framework/server/routes_credentials.py::handle_list_specs
		_, _ = credentials.LoadCredentialKey()
		store, err := credentials.WithAdenSync(rt.deps.Home.CredentialsDir(), rt.deps.AdenClient, 0, false)
		rt.store, rt.storeErr = store, err
	})
	return rt.store, rt.storeErr
}

func (rt *Routes) specViews() []CredentialSpecView {
	if rt.deps.Specs == nil {
		return nil
	}
	return rt.deps.Specs()
}

// CredentialEnvBindings projects the settings spec rows onto the credential
// store → environment mapping used by the process-wide env sync.
func CredentialEnvBindings(specs []CredentialSpecView) []credentials.EnvBinding {
	bindings := make([]credentials.EnvBinding, 0, len(specs))
	seen := map[string]bool{}
	for _, spec := range specs {
		envVar := strings.TrimSpace(spec.EnvVar)
		credentialID := strings.TrimSpace(spec.CredentialID)
		if credentialID == "" {
			credentialID = strings.TrimSpace(spec.Name)
		}
		if envVar == "" || credentialID == "" || seen[envVar] {
			continue
		}
		seen[envVar] = true
		bindings = append(bindings, credentials.EnvBinding{
			CredentialID:  credentialID,
			EnvVar:        envVar,
			CredentialKey: spec.CredentialKey,
		})
	}
	return bindings
}

// allCredentialEnvBindings is the full mapping the process-wide sync uses: the
// catalog bindings plus the OAuth2 refresh material for the providers whose
// upstream credential is an OAuth2 token.
func allCredentialEnvBindings(specs []CredentialSpecView) []credentials.EnvBinding {
	return append(CredentialEnvBindings(specs), credentials.OAuthRefreshEnvBindings()...)
}

// SyncCredentialEnv exports every saved credential into the process
// environment under the env names the settings page advertises. Serve calls
// it once at startup; the credential routes call it again after a successful
// save or resync so a new key takes effect without a restart.
func SyncCredentialEnv(home hivehome.Home) credentials.EnvSyncResult {
	if home.Root == "" {
		return credentials.EnvSyncResult{}
	}
	return credentials.SyncEnvFromStore(
		home.CredentialsDir(),
		allCredentialEnvBindings(CredentialSpecsFromCatalog()),
	)
}

// CredentialSpecsFromCatalog derives the settings credential rows from the
// embedded model catalog: one row per provider that ships an API-key env var.
// The catalogue is the same source /api/models/overview reads, so a provider
// listed there always has a matching credential row.
func CredentialSpecsFromCatalog() []CredentialSpecView {
	catalog, err := llm.LoadModelCatalog()
	if err != nil {
		return nil
	}
	envByProvider := map[string]string{}
	for _, presetID := range catalog.PresetOrder {
		preset := catalog.Presets[presetID]
		if preset == nil || preset.Provider == "" || !preset.HasAPIKeyEnvVar || preset.APIKeyEnvVar == "" {
			continue
		}
		if _, present := envByProvider[preset.Provider]; !present {
			envByProvider[preset.Provider] = preset.APIKeyEnvVar
		}
	}
	specs := make([]CredentialSpecView, 0, len(envByProvider))
	for _, provider := range catalog.ProviderOrder {
		envVar := envByProvider[provider]
		if envVar == "" {
			continue
		}
		specs = append(specs, CredentialSpecView{
			Name:                  provider,
			CredentialID:          provider,
			EnvVar:                envVar,
			Description:           "API key for " + provider,
			DirectAPIKeySupported: true,
			CredentialKey:         "api_key",
			AdenProviderName:      provider,
		})
	}
	return specs
}

// syncEnv runs the post-write env refresh. Tests and alternate callers can
// replace it through Deps.SyncEnv; the default only runs when
// the caller supplied Home, so route tests that use in-memory stores never
// touch a real credential directory.
func (rt *Routes) syncEnv() {
	if rt.deps.SyncEnv != nil {
		rt.deps.SyncEnv()
		return
	}
	if !rt.homeGiven {
		return
	}
	specs := rt.specViews()
	if len(specs) == 0 {
		return
	}
	credentials.SyncEnvFromStore(rt.deps.Home.CredentialsDir(), allCredentialEnvBindings(specs))
}

// resyncCredentials is the production Resync default. With ADEN_API_KEY set it
// mirrors the reference: force-fetch every aden_supported token from Aden
// (overwriting env vars that were already set), converge the live credential
// store through enable_aden_sync, and re-run the store → environment bridge.
// Without a key it falls back to the local reread.
func (rt *Routes) resyncCredentials() error {
	if !rt.adenKeyPresent() {
		return rt.resyncLocalCredentials()
	}
	return rt.resyncAdenCredentials()
}

// resyncAdenCredentials force-fetches Aden tokens into the process environment
// and upgrades the live store. Aden being unreachable is logged, not surfaced:
// the reference route returns 200 after a failed sync.
//
// Parity: framework/server/routes_credentials.py::handle_resync_credentials
func (rt *Routes) resyncAdenCredentials() error {
	client := rt.deps.AdenClient
	credentials.PresyncAdenTokens(credentials.GeneratedCredentialSpecs, true, client)

	if store, err := rt.credentialStore(); err == nil {
		if enabler, ok := store.(interface {
			EnableAdenSync(credentials.AdenSyncClient, int) (int, error)
		}); ok {
			if _, enableErr := enabler.EnableAdenSync(client, 0); enableErr != nil {
				credentials.LogWarning("framework.server.routes_credentials",
					"resync: enable Aden sync failed: %v", enableErr)
			}
		} else if clearer, ok := store.(interface{ ClearCache() }); ok {
			clearer.ClearCache()
		}
	}
	rt.syncEnv()
	return nil
}

// resyncLocalCredentials is the no-key fallback: re-read the bootstrap keys
// from their local sources (secrets file, shell config), drop the credential
// store's in-memory cache, and re-run the store → environment bridge — a
// credential written by another process becomes visible without a restart.
func (rt *Routes) resyncLocalCredentials() error {
	_, _ = credentials.LoadCredentialKey()
	_, _ = credentials.LoadAdenAPIKey()
	if store, err := rt.credentialStore(); err == nil {
		if clearer, ok := store.(interface{ ClearCache() }); ok {
			clearer.ClearCache()
		}
	}
	rt.syncEnv()
	return nil
}

func (rt *Routes) adenKeyPresent() bool {
	key, _ := credentials.LoadAdenAPIKey()
	return key != ""
}

func (rt *Routes) specsStore(specs []CredentialSpecView) CredentialStore {
	if rt.deps.SpecsStore != nil {
		return rt.deps.SpecsStore()
	}
	// The reference handler calls ensure_credential_key_env() before building
	// the store, so a key persisted on disk is visible to availability. Without
	// this the encrypted fallback below is skipped whenever the caller did not
	// export HIVE_CREDENTIAL_KEY itself.
	//
	// Parity: framework/server/routes_credentials.py::handle_list_specs
	_, _ = credentials.LoadCredentialKey()
	envMapping := map[string]string{}
	for _, spec := range specs {
		credID := spec.CredentialID
		if credID == "" {
			credID = spec.Name
		}
		envMapping[credID] = spec.EnvVar
	}
	envStorage := credentials.NewEnvVarStorage(envMapping)
	if os.Getenv(credentials.CredentialKeyEnvVar) == "" {
		return credentials.NewCredentialStore(credentials.WithStorage(envStorage))
	}
	encrypted, err := credentials.NewEncryptedFileStorage(rt.deps.Home.CredentialsDir(), "")
	if err != nil {
		return credentials.NewCredentialStore(credentials.WithStorage(envStorage))
	}
	return credentials.NewCredentialStore(
		credentials.WithStorage(credentials.NewCompositeStorage(envStorage, encrypted)),
	)
}

func (rt *Routes) accountsByProvider() map[string][]map[string]any {
	if rt.deps.Accounts != nil {
		return rt.deps.Accounts()
	}
	specs := rt.specViews()
	named := make([]credentials.NamedSpec, 0, len(specs))
	for _, spec := range specs {
		named = append(named, credentials.NamedSpec{
			Name: spec.Name,
			Spec: credentials.CredentialSpec{
				CredentialID:     spec.CredentialID,
				AdenProviderName: spec.AdenProviderName,
				Description:      spec.Description,
			},
			EnvVar: spec.EnvVar,
		})
	}
	adapter, err := credentials.DefaultAdapterAt(rt.deps.Home.CredentialsDir(), named)
	if err != nil {
		return map[string][]map[string]any{}
	}
	return groupAccountsByProvider(adapter.GetAllAccountInfo())
}

func groupAccountsByProvider(accounts []map[string]any) map[string][]map[string]any {
	grouped := map[string][]map[string]any{}
	for _, acct := range accounts {
		provider := accountField(acct, "provider")
		if provider == "" {
			continue
		}
		identity := acct["identity"]
		if !routeutil.PyTruthy(identity) {
			identity = map[string]any{}
		}
		source := any("aden")
		if value, present := acct["source"]; present {
			source = value
		}
		credentialID := provider
		if value, present := acct["credential_id"]; present {
			credentialID = routeutil.PyStr(value)
		}
		grouped[provider] = append(grouped[provider], map[string]any{
			"provider":      provider,
			"alias":         accountField(acct, "alias"),
			"identity":      identity,
			"source":        source,
			"credential_id": credentialID,
		})
	}
	return grouped
}

func accountField(acct map[string]any, key string) string {
	value, present := acct[key]
	if !present || !routeutil.PyTruthy(value) {
		return ""
	}
	return strings.TrimSpace(routeutil.PyStr(value))
}

func credentialMetadata(cred *credentials.CredentialObject) map[string]any {
	var created any
	if cred.CreatedAt != nil {
		created = credentialTime(*cred.CreatedAt)
	}
	var updated any
	if cred.UpdatedAt != nil {
		updated = credentialTime(*cred.UpdatedAt)
	}
	keyNames := cred.Keys.Names()
	if keyNames == nil {
		keyNames = []string{}
	}
	return map[string]any{
		"credential_id":   cred.ID,
		"credential_type": string(cred.CredentialType),
		"key_names":       keyNames,
		"created_at":      created,
		"updated_at":      updated,
	}
}

func credentialTime(value time.Time) string {
	return value.UTC().Format(time.RFC3339Nano)
}

func isAvailableForSpecs(store CredentialStore, credentialID string) bool {
	if store == nil {
		return false
	}
	credential, err := store.GetCredential(credentialID, false)
	if err != nil {
		return false
	}
	return credential != nil
}

func (rt *Routes) publishCredential(connected bool, credentialID string) {
	if rt.deps.PublishCredentialEvent == nil {
		return
	}
	rt.deps.PublishCredentialEvent(connected, credentialID, rt.providerForCredential(credentialID))
}

func (rt *Routes) providerForCredential(credentialID string) string {
	return SpecProvider(rt.specViews(), credentialID)
}

// SpecProvider resolves a credential id to its Aden provider name for the
// event payload. Unknown / non-OAuth credentials resolve to "" (null in the
// event), exactly like upstream's best-effort spec scan.
func SpecProvider(specs []CredentialSpecView, credentialID string) string {
	for _, spec := range specs {
		id := spec.CredentialID
		if id == "" {
			id = spec.Name
		}
		if id == credentialID {
			return spec.AdenProviderName
		}
	}
	return ""
}

// Parity: framework/server/routes_credentials.py::handle_list_credentials
func (rt *Routes) handleListCredentials(w http.ResponseWriter, r *http.Request) {
	store, err := rt.credentialStore()
	if err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
		return
	}
	ids, err := store.ListCredentials()
	if err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
		return
	}
	list := make([]any, 0, len(ids))
	unreadable := make([]string, 0)
	for _, id := range ids {
		credential, err := store.GetCredential(id, false)
		if err != nil {
			var decryption *credentials.CredentialDecryptionError
			if errors.As(err, &decryption) {
				unreadable = append(unreadable, id)
				continue
			}
			routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
			return
		}
		if credential != nil {
			list = append(list, credentialMetadata(credential))
		}
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{
		"credentials":            list,
		"unreadable_credentials": unreadable,
	})
}

// Parity: framework/server/routes_credentials.py::handle_get_credential
func (rt *Routes) handleGetCredential(w http.ResponseWriter, r *http.Request) {
	credentialID := r.PathValue("credential_id")
	store, err := rt.credentialStore()
	if err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
		return
	}
	credential, err := store.GetCredential(credentialID, false)
	if err != nil {
		var decryption *credentials.CredentialDecryptionError
		if errors.As(err, &decryption) {
			routeutil.WriteJSON(w, http.StatusConflict, map[string]any{
				"error":         "Credential '" + credentialID + "' could not be decrypted",
				"credential_id": credentialID,
				"recoverable":   true,
			})
			return
		}
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
		return
	}
	if credential == nil {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "Credential '" + credentialID + "' not found"})
		return
	}
	routeutil.WriteJSON(w, http.StatusOK, credentialMetadata(credential))
}

// Parity: framework/server/routes_credentials.py::handle_save_credential
func (rt *Routes) handleSaveCredential(w http.ResponseWriter, r *http.Request) {
	value, err := routeutil.DecodeJSONValue(r)
	if err != nil {
		// Upstream's bare `await request.json()` lets malformed JSON reach the
		// error middleware as 500; oversize is 413.
		routeutil.WriteBodyFailure(w, err, http.StatusInternalServerError, routeutil.InternalServerError)
		return
	}
	body, ok := value.(map[string]any)
	if !ok {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
		return
	}
	credentialID, hasID := body["credential_id"].(string)
	keys, hasKeys := body["keys"].(map[string]any)
	if !hasID || credentialID == "" || !hasKeys || len(keys) == 0 {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "credential_id and keys are required"})
		return
	}

	if credentialID == credentials.AdenCredentialID {
		apiKey := ""
		if value, ok := keys["api_key"].(string); ok {
			apiKey = strings.TrimSpace(value)
		}
		if apiKey == "" {
			routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "api_key is required"})
			return
		}
		if err := credentials.SaveAdenAPIKey(apiKey); err != nil {
			routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
			return
		}
		rt.publishCredential(true, credentials.AdenCredentialID)
		rt.syncEnv()
		routeutil.WriteJSON(w, http.StatusCreated, map[string]any{"saved": credentials.AdenCredentialID})
		return
	}

	store, err := rt.credentialStore()
	if err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
		return
	}
	credential := credentials.NewCredentialObject(credentialID)
	for name, value := range keys {
		credential.Keys.Set(credentials.NewCredentialKey(name, routeutil.PyStr(value)))
	}
	if err := store.SaveCredential(credential); err != nil {
		if errors.Is(err, credentials.ErrEnvStorageReadOnlySave) {
			routeutil.WriteJSON(w, http.StatusServiceUnavailable, map[string]any{
				"error":  "credentials_store_locked",
				"detail": "Credential store is read-only (HIVE_CREDENTIAL_KEY missing). Restart hive serve to trigger the self-heal recovery.",
			})
			return
		}
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
		return
	}
	rt.publishCredential(true, credentialID)
	rt.syncEnv()
	routeutil.WriteJSON(w, http.StatusCreated, map[string]any{"saved": credentialID})
}

// Parity: framework/server/routes_credentials.py::handle_delete_credential
func (rt *Routes) handleDeleteCredential(w http.ResponseWriter, r *http.Request) {
	credentialID := r.PathValue("credential_id")

	if credentialID == credentials.AdenCredentialID {
		if !credentials.DeleteAdenAPIKey() {
			routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "Credential '" + credentials.AdenCredentialID + "' not found"})
			return
		}
		rt.publishCredential(false, credentials.AdenCredentialID)
		routeutil.WriteJSON(w, http.StatusOK, map[string]any{"deleted": true})
		return
	}

	store, err := rt.credentialStore()
	if err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
		return
	}
	deletedFromStore, err := store.DeleteCredential(credentialID)
	if err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
		return
	}
	deletedFromEnv := false
	if envVar, ok := routeutil.ProviderEnvVarFor(credentialID); ok {
		if _, present := os.LookupEnv(envVar); present {
			_ = os.Unsetenv(envVar)
			deletedFromEnv = true
		}
	}
	if !deletedFromStore && !deletedFromEnv {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "Credential '" + credentialID + "' not found"})
		return
	}
	rt.publishCredential(false, credentialID)
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{"deleted": true})
}

// Parity: framework/server/routes_credentials.py::handle_list_specs
func (rt *Routes) handleListSpecs(w http.ResponseWriter, r *http.Request) {
	specs := rt.specViews()
	hasAdenKey := rt.adenKeyPresent()
	accountsByProvider := rt.accountsByProvider()
	store := rt.specsStore(specs)
	rows := make([]any, 0, len(specs)+1)
	anyAden := false
	for _, spec := range specs {
		credentialID := spec.CredentialID
		if credentialID == "" {
			credentialID = spec.Name
		}
		if spec.AdenSupported {
			anyAden = true
		}
		providerKey := spec.AdenProviderName
		if providerKey == "" {
			providerKey = credentialID
		}
		accounts := accountsByProvider[providerKey]
		if accounts == nil {
			accounts = []map[string]any{}
		}
		available := len(accounts) > 0
		if !spec.AdenSupported || spec.DirectAPIKeySupported {
			available = available || isAvailableForSpecs(store, credentialID)
		}
		tools := spec.Tools
		if tools == nil {
			tools = []string{}
		}
		rows = append(rows, map[string]any{
			"credential_name":          spec.Name,
			"credential_id":            credentialID,
			"env_var":                  spec.EnvVar,
			"description":              spec.Description,
			"help_url":                 spec.HelpURL,
			"api_key_instructions":     spec.APIKeyInstructions,
			"tools":                    tools,
			"aden_supported":           spec.AdenSupported,
			"direct_api_key_supported": spec.DirectAPIKeySupported,
			"credential_key":           spec.CredentialKey,
			"credential_group":         spec.CredentialGroup,
			"available":                available,
			"accounts":                 accounts,
		})
	}
	if anyAden {
		// The synthetic row mirrors upstream's dict exactly
		// (routes_credentials.py::handle_list_specs inserts it with no
		// "accounts" key), so the two spec lists stay shape-identical.
		synthetic := map[string]any{
			"credential_name":          "Aden Platform",
			"credential_id":            credentials.AdenCredentialID,
			"env_var":                  "ADEN_API_KEY",
			"description":              "API key from the Developers tab in Settings",
			"help_url":                 "https://hive.adenhq.com/",
			"api_key_instructions":     "1. Go to hive.adenhq.com\n2. Open Settings > Developers\n3. Copy your API key",
			"tools":                    []string{},
			"aden_supported":           true,
			"direct_api_key_supported": true,
			"credential_key":           "api_key",
			"credential_group":         "",
			"available":                hasAdenKey,
		}
		rows = append([]any{synthetic}, rows...)
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{
		"specs":                rows,
		"has_aden_key":         hasAdenKey,
		"accounts_by_provider": accountsByProvider,
	})
}

// Parity: framework/server/routes_credentials.py::handle_oauth_status
func (rt *Routes) handleOAuthStatus(w http.ResponseWriter, r *http.Request) {
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{
		"accounts_by_provider": rt.accountsByProvider(),
		"has_aden_key":         rt.adenKeyPresent(),
		"fetched_at":           time.Now().UnixMilli(),
	})
}

// Parity: framework/server/routes_credentials.py::handle_resync_credentials
func (rt *Routes) handleResync(w http.ResponseWriter, r *http.Request) {
	if !rt.adenKeyPresent() {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{
			"error":                "Aden API key not configured",
			"accounts_by_provider": map[string][]map[string]any{},
		})
		return
	}
	if rt.deps.Resync == nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": "Internal server error during resync"})
		return
	}
	if err := rt.deps.Resync(); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": "Internal server error during resync"})
		return
	}
	rt.publishCredential(true, "<aden_resync>")
	rt.syncEnv()
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{
		"synced":               true,
		"accounts_by_provider": rt.accountsByProvider(),
	})
}

// Parity: framework/server/routes_credentials.py::handle_validate_key
func (rt *Routes) handleValidateKey(w http.ResponseWriter, r *http.Request) {
	value, err := routeutil.DecodeJSONValue(r)
	if err != nil {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "Invalid JSON body"})
		return
	}
	body, ok := value.(map[string]any)
	if !ok {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "Invalid JSON body"})
		return
	}
	providerID := ""
	if value, ok := body["provider_id"].(string); ok {
		providerID = strings.TrimSpace(value)
	}
	apiKey := ""
	if value, ok := body["api_key"].(string); ok {
		apiKey = strings.TrimSpace(value)
	}
	if providerID == "" || apiKey == "" {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "provider_id and api_key are required"})
		return
	}
	checker := rt.deps.ValidateKey
	if checker == nil {
		checker = func(providerID, apiKey string) (map[string]any, error) {
			return llm.CheckKey(providerID, apiKey, nil, nil)
		}
	}
	result, err := checker(providerID, apiKey)
	if err != nil {
		routeutil.WriteJSON(w, http.StatusOK, map[string]any{
			"valid":   nil,
			"message": "Validation error: " + err.Error(),
		})
		return
	}
	routeutil.WriteJSON(w, http.StatusOK, result)
}
