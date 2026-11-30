package server

// Parity: framework/server/routes_queens.py::register_routes

import (
	"net/http"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
	"github.com/shark2202/go_hive/go-hive/internal/server/routesqueens"
)

// QueenSessionCreateParams is the keyword set routes_queens forwards to
// SessionManager.create_session. Nil pointers mirror Python's None; the
// fields are `any` because the Python handlers pass request-body values
// through without coercing them.
type QueenSessionCreateParams struct {
	ColonyID        *string
	QueenResumeFrom *string
	InitialPrompt   any
	QueenName       *string
	InitialPhase    any
	CRMSetup        bool
}

// QueenRouteDeps wires the queen identity/session routes to the runtime.
// Everything that would start a queen, swap a provider or refresh a system
// prompt lives behind a hook: the route owns body validation and the
// status/JSON contract, the hook owns orchestration — the same split the
// session routes use. The profile/persona/model/overview routes have already
// moved to routesqueens and receive a projection of these seams.
type QueenRouteDeps struct {
	Home    hivehome.Home
	Manager *SessionManager

	CreateSession func(QueenSessionCreateParams) (*Session, error)
	StopSession   func(sessionID string) error

	// SchedulePush mirrors framework.cloud_sync_hooks.schedule_push(kind, key).
	SchedulePush func(kind, key string)
	// ValidateProviderKey mirrors routes_config._validate_provider_key and
	// returns (valid, message).
	ValidateProviderKey func(provider, apiKey, apiBase, model string) (bool, string)
	// ApplyQueenModel mirrors queen_models.apply: reconfigure a live
	// session's provider for the queen's queen_llm section (or back to the
	// main model). Reports whether the session was switched.
	ApplyQueenModel func(session *Session, queenID string, defaultModel string) bool
	// RefreshQueenIdentity re-materializes the identity prompt of every live
	// session of the queen after a profile edit.
	RefreshQueenIdentity func(queenID string, profile map[string]any)
	// MemoryDir overrides the queen memory directory resolver.
	MemoryDir func(queenID string) string
	// DefaultModel is the manager's main model, reported by GET .../llm.
	DefaultModel func() string
	// Now overrides the clock (snapshot names, overview timestamps).
	Now func() time.Time
}

func (deps QueenRouteDeps) queensDir() string {
	return deps.Home.QueensDir()
}

func (deps QueenRouteDeps) schedulePush(kind, key string) {
	if deps.SchedulePush != nil {
		deps.SchedulePush(kind, key)
	}
}

// queenProfileError keeps the package-local helper name for the callers that
// stayed in this package (queen tools and session routes) while the route
// implementation lives in routesqueens.
func queenProfileError(w http.ResponseWriter, err error) {
	routesqueens.ProfileError(w, err)
}

func queenNotFound(w http.ResponseWriter, queenID string) {
	routesqueens.NotFound(w, queenID)
}

func queenLoadProfile(deps QueenRouteDeps, queenID string) (map[string]any, error) {
	return routesqueens.LoadProfile(deps.queensDir(), queenID)
}

func queenAtomicWrite(path, data string) error {
	return routesqueens.AtomicWrite(path, data)
}

func writeQueenProfileYAML(path string, profile map[string]any) error {
	return routesqueens.WriteProfileYAML(path, profile)
}

// queenStr is Python's `str(value or "")` for the JSON shapes these routes
// accept; routesqueens.Str is the same implementation.
func queenStr(value any) string {
	return routesqueens.Str(value)
}

// applyQueenModelSection mirrors queen_models.apply for one live session: her
// own queen_llm section when she has one (the body was just written to
// configuration.json), otherwise the main llm section she returns to. The
// session's provider is rebuilt in place; the running turn keeps its pinned
// provider and the next turn resolves the new one.
//
// Parity: framework/server/queen_models.py::apply
func applyQueenModelSection(home hivehome.Home, session *Session) bool {
	if session == nil || session.LLM == nil {
		return false
	}
	section := QueenLLMSection(home, session.QueenName)
	if section == nil {
		main, _ := HiveConfig(home)["llm"].(map[string]any)
		if main == nil {
			return false
		}
		section = main
	}
	switched := ReconfigureSection(session.LLM, home, section)
	// A colony-bound session executes through its colony's overseer, whose
	// transport is separate in Go. Upstream shares the session's provider
	// object with the colony when no worker_llm is set, so her new model must
	// reach the colony too or the running session keeps the old one.
	if holder, ok := session.Colony.(interface{ LLM() any }); ok {
		if ReconfigureSection(holder.LLM(), home, section) {
			switched = true
		}
	}
	return switched
}

// queenValidateProviderKey adapts llm.ValidateProviderKey's
// {"valid", "message"} map onto the routesqueens (valid, message) pair. The
// upstream route fails the save only when the check says valid is False; an
// absent/nil verdict (the check itself raised) passes, so a validation
// transport failure never blocks storing a key.
//
// Parity: framework/server/routes_config.py::_validate_provider_key
func queenValidateProviderKey(provider, apiKey, apiBase, model string) (bool, string) {
	base, modelID := apiBase, model
	result := llm.ValidateProviderKey(provider, apiKey, &base, &modelID)
	message, _ := result["message"].(string)
	if valid, ok := result["valid"].(bool); ok {
		return valid, message
	}
	return true, message
}

// RegisterQueenRoutes mounts the queen identity, avatar and session routes.
// The profile/persona/model/overview route family lives in routesqueens; this
// wrapper projects the live Session seams onto its narrow Deps.
//
// Parity: framework/server/routes_queens.py::register_routes
func RegisterQueenRoutes(mux *http.ServeMux, deps QueenRouteDeps) {
	routesqueens.RegisterRoutes(mux, routesqueens.Deps{
		Home: deps.Home,
		ListSessions: func() []routesqueens.SessionRef {
			if deps.Manager == nil {
				return nil
			}
			sessions := deps.Manager.ListSessions()
			refs := make([]routesqueens.SessionRef, 0, len(sessions))
			for _, session := range sessions {
				if session == nil {
					continue
				}
				refs = append(refs, routesqueens.SessionRef{
					ID:        session.ID,
					QueenName: session.QueenName,
					Handle:    session,
				})
			}
			return refs
		},
		ApplyQueenModel: func(session routesqueens.SessionRef, queenID string, defaultModel string) bool {
			live, _ := session.Handle.(*Session)
			if live == nil {
				return false
			}
			if deps.ApplyQueenModel != nil {
				return deps.ApplyQueenModel(live, queenID, defaultModel)
			}
			return applyQueenModelSection(deps.Home, live)
		},
		SchedulePush:         deps.SchedulePush,
		ValidateProviderKey:  deps.ValidateProviderKey,
		RefreshQueenIdentity: deps.RefreshQueenIdentity,
		MemoryDir:            deps.MemoryDir,
		DefaultModel:         deps.DefaultModel,
		Now:                  deps.Now,
		WriteConfig:          WriteHiveConfig,
	})
	mux.HandleFunc("POST /api/queen/{queen_id}/session", func(w http.ResponseWriter, r *http.Request) {
		handleQueenSession(w, r, deps)
	})
	mux.HandleFunc("POST /api/queen/{queen_id}/session/select", func(w http.ResponseWriter, r *http.Request) {
		handleQueenSelectSession(w, r, deps)
	})
	mux.HandleFunc("POST /api/queen/{queen_id}/session/new", func(w http.ResponseWriter, r *http.Request) {
		handleQueenNewSession(w, r, deps)
	})
	mux.HandleFunc("POST /api/queen/{queen_id}/avatar", func(w http.ResponseWriter, r *http.Request) {
		handleQueenUploadAvatar(w, r, deps)
	})
	mux.HandleFunc("GET /api/queen/{queen_id}/avatar", func(w http.ResponseWriter, r *http.Request) {
		handleQueenGetAvatar(w, r, deps)
	})
	mux.HandleFunc("DELETE /api/queen/{queen_id}/avatar", func(w http.ResponseWriter, r *http.Request) {
		handleQueenDeleteAvatar(w, r, deps)
	})
}
