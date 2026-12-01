package server

// Parity: framework/server/routes_execution.py::handle_queen_context
// Parity: framework/server/routes_execution.py::handle_record_user_message
// Parity: framework/server/routes_execution.py::handle_cancel_queen
// Parity: framework/server/routes_execution.py::handle_session_presence
// Parity: framework/server/routes_execution.py::handle_mark_colony_spawned
// Parity: framework/server/routes_execution.py::handle_compact_and_fork
//
// Composition entry point for the execution route family. The handlers, the
// conversation/event persistence, the colony spawn lock and the compact-and-fork
// path live in internal/server/routesexecution; this wrapper projects the live
// SessionManager, the session factory, the revive hook and the queen-session
// directory lookup onto the subpackage's narrow Deps seams, so the subpackage
// never imports the server assembly package.

import (
	"errors"
	"net/http"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routesexecution"
)

// The production queen node is the chat runtime; the execution subpackage
// declares the same structural interfaces for its route-side assertions, and
// these keep chat_turn_cancel.go's compile-time checks in the root package.
type queenTurnCanceller interface {
	CancelCurrentTurn() []<-chan struct{}
}

type queenUserStopper interface {
	MarkUserStopped()
}

// ExecutionRouteDeps carries the live seams the execution routes need. Manager
// projects the live session registry; Home drives the on-disk session layout;
// ReviveQueen starts a runnable queen for a parked session; CreateSession is the
// same session factory the session-create routes use.
type ExecutionRouteDeps struct {
	Manager     *SessionManager
	Home        hivehome.Home
	ReviveQueen func(*Session) error
	CancelWait  time.Duration

	// CreateSession starts the live session a compact-and-fork lands in. Nil
	// means this build has no factory wired, and the route answers 503 instead
	// of reporting a fork nobody can resume.
	CreateSession func(CreateSessionParams) (*Session, error)

	// GenerateSessionID mints the fork target's id; tests pin it.
	GenerateSessionID func(time.Time) (string, error)
}

// RegisterExecutionRoutes mounts the execution routes through the extracted
// subpackage.
func RegisterExecutionRoutes(mux *http.ServeMux, deps ExecutionRouteDeps) {
	routesexecution.RegisterRoutes(mux, routesexecution.Deps{
		Home:              deps.Home,
		GetSession:        executionSessionLookup(deps.Manager),
		ReviveQueen:       executionReviveAdapter(deps.ReviveQueen),
		CancelWait:        deps.CancelWait,
		CreateSession:     executionCreateSessionAdapter(deps.CreateSession),
		GenerateSessionID: deps.GenerateSessionID,
		FindSessionDir:    FindQueenSessionDir,
	})
}

func executionSessionLookup(manager *SessionManager) func(string) (*routesexecution.SessionRef, bool) {
	if manager == nil {
		return nil
	}
	return func(sessionID string) (*routesexecution.SessionRef, bool) {
		return executionSessionRef(manager.GetSession(sessionID))
	}
}

func executionSessionRef(session *Session) (*routesexecution.SessionRef, bool) {
	if session == nil {
		return nil, false
	}
	ref := &routesexecution.SessionRef{
		ID:            session.ID,
		QueenDir:      session.QueenDir,
		QueenName:     session.QueenName,
		LLM:           session.LLM,
		HasChat:       session.Chat != nil,
		QueenExecutor: executionQueenExecutorFor(session.QueenExecutor),
		Colony:        session.Colony,
		Handle:        session,
	}
	// The spawn lock is cached on the live session after it is persisted.
	ref.MarkColonySpawned = func(colonyID string) {
		session.ColonySpawned = true
		session.SpawnedColonyID = colonyID
	}
	return ref, true
}

// executionQueenExecutor collapses *QueenExecutor's QueenNode return type onto
// the subpackage's narrow QueenNode interface.
type executionQueenExecutor struct {
	executor *QueenExecutor
}

func (e executionQueenExecutor) QueenNode() routesexecution.QueenNode {
	node := e.executor.QueenNode()
	if node == nil {
		return nil
	}
	return node
}

func executionQueenExecutorFor(executor *QueenExecutor) routesexecution.QueenExecutor {
	if executor == nil {
		return nil
	}
	return executionQueenExecutor{executor: executor}
}

func executionReviveAdapter(revive func(*Session) error) func(*routesexecution.SessionRef) error {
	if revive == nil {
		return nil
	}
	return func(ref *routesexecution.SessionRef) error {
		if ref == nil {
			return errors.New("session is required")
		}
		session, _ := ref.Handle.(*Session)
		if session == nil {
			return errors.New("session handle is not available")
		}
		if err := revive(session); err != nil {
			return err
		}
		refreshExecutionSessionRef(ref, session)
		return nil
	}
}

// refreshExecutionSessionRef re-projects a live session after a revive, so the
// handler's second inject sees the runtime the revive just installed.
func refreshExecutionSessionRef(ref *routesexecution.SessionRef, session *Session) {
	ref.ID = session.ID
	ref.QueenDir = session.QueenDir
	ref.QueenName = session.QueenName
	ref.LLM = session.LLM
	ref.HasChat = session.Chat != nil
	ref.QueenExecutor = executionQueenExecutorFor(session.QueenExecutor)
	ref.Colony = session.Colony
	ref.Handle = session
}

func executionCreateSessionAdapter(create func(CreateSessionParams) (*Session, error)) func(routesexecution.CreateSessionParams) (*routesexecution.CreatedSession, error) {
	if create == nil {
		return nil
	}
	return func(params routesexecution.CreateSessionParams) (*routesexecution.CreatedSession, error) {
		session, err := create(CreateSessionParams{
			ColonyID:        params.ColonyID,
			SessionID:       params.SessionID,
			Model:           params.Model,
			InitialPrompt:   params.InitialPrompt,
			QueenResumeFrom: params.QueenResumeFrom,
			QueenName:       params.QueenName,
			InitialPhase:    params.InitialPhase,
		})
		if err != nil {
			return nil, err
		}
		if session == nil {
			return nil, nil
		}
		return &routesexecution.CreatedSession{ID: session.ID}, nil
	}
}

// injectQueenEvent delivers one queen event. The qmail adapter still calls it
// with a live session; the execution handlers drive the subpackage's version.
func injectQueenEvent(session *Session, message string, isClientInput bool) (bool, error) {
	if session == nil || session.QueenExecutor == nil {
		return false, nil
	}
	return routesexecution.InjectQueenEvent(session.QueenExecutor.QueenNode(), message, isClientInput)
}

// pythonISOFormat is the historical root name for routeexecution's Python
// datetime.isoformat() renderer; the fork handoff still calls it.
func pythonISOFormat(t time.Time) string {
	return routesexecution.PythonISOFormat(t)
}

// compactionSummary keeps the in-place compaction path's historical type name.
type compactionSummary = routesexecution.CompactionSummary

// readCompactionMessages keeps the in-place compaction path's historical
// helper name; routesexecution owns the implementation.
func readCompactionMessages(convsDir string) ([]agentloop.Message, error) {
	return routesexecution.ReadCompactionMessages(convsDir)
}

// ForkSessionError mirrors routes_execution.ForkSessionError; the fork handoff
// still returns it.
type ForkSessionError = routesexecution.ForkSessionError
