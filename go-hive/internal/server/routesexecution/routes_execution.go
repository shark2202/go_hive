// Package routesexecution serves the session execution routes: queen-context,
// record-message, cancel-queen, presence, mark-colony-spawned and
// compact-and-fork. It depends on routeutil and the Deps callback seams, never
// on the parent server package: the composition root projects its live
// SessionManager, session factory and queen-session directory lookup onto
// narrow values here.
package routesexecution

// Parity: framework/server/routes_execution.py::handle_queen_context
// Parity: framework/server/routes_execution.py::handle_record_user_message
// Parity: framework/server/routes_execution.py::handle_cancel_queen
// Parity: framework/server/routes_execution.py::handle_session_presence
// Parity: framework/server/routes_execution.py::handle_mark_colony_spawned
// Parity: framework/server/routes_execution.py::handle_compact_and_fork

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
	sessionstore "github.com/shark2202/go_hive/go-hive/internal/session"
)

// QueenNode is the narrow queen-node seam the execution routes drive.
type QueenNode interface {
	InjectEvent(text string, isClientInput bool) error
}

// QueenExecutor projects the live session's queen executor. The parent server
// package wraps its *QueenExecutor so its richer QueenNode type collapses onto
// this package's interface.
type QueenExecutor interface {
	QueenNode() QueenNode
}

// SessionRef is the live-session projection the execution routes read. The
// parent server package fills Handle with the real *Session so MarkColonySpawned
// and ReviveQueen can act on it; this package never imports the server type.
type SessionRef struct {
	ID            string
	QueenDir      string
	QueenName     string
	LLM           any
	HasChat       bool
	QueenExecutor QueenExecutor
	Colony        any
	Handle        any

	// MarkColonySpawned mirrors Session.ColonySpawned / SpawnedColonyID: the
	// spawn lock is cached on the live session after it is persisted.
	MarkColonySpawned func(colonyID string)
}

// CreateSessionParams mirrors SessionManager.create_session's keyword
// arguments. Nil means Python's None.
type CreateSessionParams struct {
	ColonyID        *string
	SessionID       *string
	Model           *string
	InitialPrompt   *string
	QueenResumeFrom *string
	QueenName       *string
	InitialPhase    *string
}

// CreatedSession is the projection of the session factory's result: compact
// and fork only reads the id back to verify the summary it wrote is the one
// the factory opened.
type CreatedSession struct {
	ID string
}

// Deps carries the seams the execution routes need. Home and FindSessionDir
// drive the on-disk session lookup; GetSession projects the live registry;
// ReviveQueen and CreateSession let the composition root start a runtime and a
// forked session without this package importing the server assembly package.
type Deps struct {
	Home              hivehome.Home
	GetSession        func(sessionID string) (*SessionRef, bool)
	ReviveQueen       func(*SessionRef) error
	CancelWait        time.Duration
	CreateSession     func(CreateSessionParams) (*CreatedSession, error)
	GenerateSessionID func(time.Time) (string, error)
	FindSessionDir    func(hivehome.Home, string) (string, error)
}

func (deps Deps) findSessionDir(sessionID string) (string, error) {
	if deps.FindSessionDir == nil {
		return "", errors.New("session directory lookup is not wired")
	}
	return deps.FindSessionDir(deps.Home, sessionID)
}

// RegisterRoutes mounts the six execution routes through the extracted
// package.
func RegisterRoutes(mux *http.ServeMux, deps Deps) {
	mux.HandleFunc("POST /api/sessions/{session_id}/queen-context", func(w http.ResponseWriter, r *http.Request) {
		handleQueenContext(w, r, deps)
	})
	mux.HandleFunc("POST /api/sessions/{session_id}/record-message", func(w http.ResponseWriter, r *http.Request) {
		handleRecordUserMessage(w, r, deps)
	})
	mux.HandleFunc("POST /api/sessions/{session_id}/cancel-queen", func(w http.ResponseWriter, r *http.Request) {
		handleCancelQueen(w, r, deps)
	})
	mux.HandleFunc("POST /api/sessions/{session_id}/presence", func(w http.ResponseWriter, r *http.Request) {
		handleSessionPresence(w, r, deps)
	})
	mux.HandleFunc("POST /api/sessions/{session_id}/mark-colony-spawned", func(w http.ResponseWriter, r *http.Request) {
		handleMarkColonySpawned(w, r, deps)
	})
	mux.HandleFunc("POST /api/sessions/{session_id}/compact-and-fork", func(w http.ResponseWriter, r *http.Request) {
		handleCompactAndFork(w, r, deps)
	})
}

func resolveExecutionSession(w http.ResponseWriter, r *http.Request, deps Deps) (*SessionRef, bool) {
	sessionID := r.PathValue("session_id")
	if deps.GetSession != nil {
		if session, ok := deps.GetSession(sessionID); ok && session != nil {
			return session, true
		}
	}
	routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "Session '" + sessionID + "' not found"})
	return nil, false
}

func handleQueenContext(w http.ResponseWriter, r *http.Request, deps Deps) {
	session, ok := resolveExecutionSession(w, r, deps)
	if !ok {
		return
	}
	decoded, err := routeutil.DecodeJSONValue(r)
	if err != nil {
		// Upstream leaves request.json() uncaught here: a malformed body is a
		// 500 from the error middleware, not a 400 validation response.
		routeutil.WriteBodyFailure(w, err, http.StatusInternalServerError, routeutil.InternalServerError)
		return
	}
	body, objectOK := decoded.(map[string]any)
	if !objectOK {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
		return
	}
	rawMessage, present := body["message"]
	if !present || !routeutil.PyTruthy(rawMessage) {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "message is required"})
		return
	}
	message := pythonString(rawMessage)

	if found, injectErr := injectQueenEvent(session, message, false); found {
		if injectErr != nil {
			routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": injectErr.Error()})
			return
		}
		routeutil.WriteJSON(w, http.StatusOK, map[string]any{"status": "queued", "delivered": true})
		return
	}

	if deps.ReviveQueen != nil {
		if reviveErr := deps.ReviveQueen(session); reviveErr == nil {
			if found, injectErr := injectQueenEvent(session, message, false); found && injectErr == nil {
				routeutil.WriteJSON(w, http.StatusOK, map[string]any{"status": "queued_revived", "delivered": true})
				return
			}
		}
	}
	routeutil.WriteJSON(w, http.StatusServiceUnavailable, map[string]any{"error": "Queen not available"})
}

// InjectQueenEvent delivers one event to a queen node. A nil node reports not
// found; otherwise the node's inject result is returned with found=true.
func InjectQueenEvent(node QueenNode, message string, isClientInput bool) (bool, error) {
	if node == nil {
		return false, nil
	}
	return true, node.InjectEvent(message, isClientInput)
}

func injectQueenEvent(session *SessionRef, message string, isClientInput bool) (bool, error) {
	if session == nil || session.QueenExecutor == nil {
		return false, nil
	}
	return InjectQueenEvent(session.QueenExecutor.QueenNode(), message, isClientInput)
}

func handleSessionPresence(w http.ResponseWriter, r *http.Request, deps Deps) {
	if _, ok := resolveExecutionSession(w, r, deps); !ok {
		return
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{"ok": true, "resumed": false})
}

type queenTurnCanceller interface {
	CancelCurrentTurn() []<-chan struct{}
}

type queenUserStopper interface {
	MarkUserStopped()
}

type colonyWorkerStopper interface {
	StopWorkers(blockDispatch bool) (map[string]any, error)
}

func handleCancelQueen(w http.ResponseWriter, r *http.Request, deps Deps) {
	session, ok := resolveExecutionSession(w, r, deps)
	if !ok {
		return
	}
	if session.QueenExecutor == nil {
		routeutil.WriteJSON(w, http.StatusOK, map[string]any{"cancelled": false, "error": "Queen not active"})
		return
	}
	node := session.QueenExecutor.QueenNode()
	if node == nil {
		routeutil.WriteJSON(w, http.StatusOK, map[string]any{"cancelled": false, "error": "Queen node not found"})
		return
	}
	canceller, canCancel := node.(queenTurnCanceller)
	if !canCancel {
		routeutil.WriteJSON(w, http.StatusOK, map[string]any{"cancelled": false, "error": "Queen node not found"})
		return
	}

	// Flag the stop before cancelling: the cancelled stream can park the loop
	// on its next tick, and the idle-nudge gate must already see the stop.
	if stopper, ok := node.(queenUserStopper); ok {
		stopper.MarkUserStopped()
	}
	tasks := canceller.CancelCurrentTurn()
	if len(tasks) > 0 {
		waitBudget := deps.CancelWait
		if waitBudget <= 0 {
			waitBudget = 500 * time.Millisecond
		}
		deadline := time.After(waitBudget)
		for _, task := range tasks {
			if task == nil {
				continue
			}
			select {
			case <-task:
			case <-deadline:
			}
		}
	}

	workers := map[string]any{}
	if session.Colony != nil {
		if stopper, ok := session.Colony.(colonyWorkerStopper); ok {
			result, err := stopper.StopWorkers(true)
			if err != nil {
				workers = map[string]any{"error": err.Error()}
			} else if result != nil {
				workers = result
			}
		}
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{"cancelled": true, "workers": workers})
}

func handleRecordUserMessage(w http.ResponseWriter, r *http.Request, deps Deps) {
	sessionID := r.PathValue("session_id")
	decoded, err := routeutil.DecodeJSONValue(r)
	if err != nil {
		// Upstream leaves request.json() uncaught here: a malformed body is a
		// 500 from the error middleware, not a 400 validation response.
		routeutil.WriteBodyFailure(w, err, http.StatusInternalServerError, routeutil.InternalServerError)
		return
	}
	body, objectOK := decoded.(map[string]any)
	if !objectOK {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
		return
	}
	rawMessage, present := body["message"]
	if !present || !routeutil.PyTruthy(rawMessage) {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "message is required"})
		return
	}
	message := pythonString(rawMessage)

	sessionDir, _ := deps.findSessionDir(sessionID)
	if info, err := os.Stat(sessionDir); err != nil || !info.IsDir() {
		routeutil.WriteJSON(w, http.StatusNotFound, map[string]any{"error": "session not found"})
		return
	}
	conversations := filepath.Join(sessionDir, "conversations")
	if err := os.MkdirAll(conversations, 0o755); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}
	store := agentloop.NewFileConversationStore(conversations)

	cursor, _ := store.ReadCursor()
	if cursor == nil {
		cursor = map[string]any{}
	}
	nextSeq := 0
	if existing := agentloop.GetCursorNextSeq(cursor); existing != nil {
		nextSeq = *existing
	}
	// Never hand out a seq that already has a part: the cursor can be stale
	// (crash before its write landed) or shared with another writer.
	parts, _ := store.ReadParts()
	maxSeq := -1
	for _, part := range parts {
		if seq, ok := routeutil.PyIntLoose(part["seq"]); ok && int(seq) > maxSeq {
			maxSeq = int(seq)
		}
	}
	if maxSeq+1 > nextSeq {
		nextSeq = maxSeq + 1
	}

	msg := agentloop.Message{Seq: nextSeq, Role: agentloop.RoleUser, Content: message, IsClientInput: true}
	if err := store.WritePart(nextSeq, msg.ToStorageDict()); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}
	// The cursor update is one atomic read-modify-write: the live runtime may
	// rewrite the same cursor (a park checkpoint, or a message persist bumping
	// next_seq) while this route runs, and a stale snapshot must not carry the
	// other writer's field away.
	err = mutateConversationCursor(store, func(cursor map[string]any) {
		cursor["next_seq"] = nextSeq + 1
		cursor["pending_input"] = nil
	})
	if err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}

	maxEventSeq := maxEventSequence(filepath.Join(sessionDir, "events.jsonl"))
	event := eventbus.NewAgentEvent(eventbus.EventClientInputReceived, "queen")
	nodeID := "queen"
	executionID := sessionID
	event.NodeID = &nodeID
	event.ExecutionID = &executionID
	event.Data = map[string]any{"content": message, "image_count": 0}
	event.Seq = maxEventSeq + 1
	line, err := marshalJSONLine(event.ToDict())
	if err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}
	eventsPath := filepath.Join(sessionDir, "events.jsonl")
	file, err := os.OpenFile(eventsPath, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644)
	if err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}
	if _, err := file.Write(append(line, '\n')); err != nil {
		file.Close()
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}
	if err := file.Close(); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": err.Error()})
		return
	}

	routeutil.WriteJSON(w, http.StatusOK, map[string]any{"status": "recorded", "seq": nextSeq})
}

// mutateConversationCursor applies fn to the conversation cursor as one atomic
// read-modify-write. The park checkpoint and the conversation's message persist
// race on the same cursor; with separate read and write calls the later writer
// restores the earlier snapshot and drops the other's field.
func mutateConversationCursor(store agentloop.ConversationStore, fn func(cursor map[string]any)) error {
	if mutator, ok := store.(agentloop.CursorMutator); ok {
		return mutator.MutateCursor(fn)
	}
	// A store without the atomic seam (test stubs): keep the old pair.
	cursor, err := store.ReadCursor()
	if err != nil {
		return err
	}
	if cursor == nil {
		cursor = map[string]any{}
	}
	fn(cursor)
	return store.WriteCursor(cursor)
}

func maxEventSequence(eventsPath string) int {
	file, err := os.Open(eventsPath)
	if err != nil {
		return -1
	}
	defer file.Close()
	maxSeq := -1
	reader := bufio.NewReader(file)
	for {
		line, err := reader.ReadString('\n')
		trimmed := strings.Trim(line, " 	\n\r\v\f")
		if trimmed != "" {
			if decoded, decodeErr := routeutil.DecodeJSONBytes([]byte(trimmed)); decodeErr == nil {
				if object, ok := decoded.(map[string]any); ok {
					if seq, ok := eventSequenceValue(object["seq"]); ok && seq > maxSeq {
						maxSeq = seq
					}
				}
			}
		}
		if err != nil {
			break
		}
	}
	return maxSeq
}

// eventSequenceValue mirrors `isinstance(seq, int)`: JSON strings and floats
// are ignored, while json.Number integers and booleans count.
func eventSequenceValue(value any) (int, bool) {
	switch typed := value.(type) {
	case json.Number:
		if parsed, err := strconv.ParseInt(typed.String(), 10, 64); err == nil {
			return int(parsed), true
		}
	case bool:
		if typed {
			return 1, true
		}
		return 0, true
	case float64:
		if typed == float64(int(typed)) {
			return int(typed), true
		}
	}
	return 0, false
}

func marshalJSONLine(value map[string]any) ([]byte, error) {
	buffer := &strings.Builder{}
	encoder := json.NewEncoder(buffer)
	encoder.SetEscapeHTML(false)
	if err := encoder.Encode(value); err != nil {
		return nil, err
	}
	return []byte(strings.TrimSuffix(buffer.String(), "\n")), nil
}

func persistColonySpawnLock(session *SessionRef, colonyID string) error {
	if session == nil {
		return errors.New("session is required")
	}
	queenDir := session.QueenDir
	if queenDir == "" {
		markColonySpawned(session, colonyID)
		return nil
	}
	metaPath := filepath.Join(queenDir, "meta.json")
	meta := map[string]any{}
	if data, err := os.ReadFile(metaPath); err == nil {
		if decoded, decodeErr := routeutil.DecodeJSONBytes(data); decodeErr == nil {
			if object, ok := decoded.(map[string]any); ok {
				meta = object
			}
		}
	}
	meta["colony_spawned"] = true
	meta["spawned_colony_id"] = colonyID
	meta["spawned_colony_at"] = PythonISOFormat(time.Now().UTC())
	if err := os.MkdirAll(filepath.Dir(metaPath), 0o755); err != nil {
		return err
	}
	rendered, err := json.Marshal(meta)
	if err != nil {
		return err
	}
	if err := os.WriteFile(metaPath, rendered, 0o644); err != nil {
		return err
	}
	markColonySpawned(session, colonyID)
	return nil
}

func markColonySpawned(session *SessionRef, colonyID string) {
	if session.MarkColonySpawned != nil {
		session.MarkColonySpawned(colonyID)
	}
}

// PythonISOFormat renders Python's datetime.isoformat(): a UTC timestamp with
// microseconds only when non-zero, ending in +00:00.
func PythonISOFormat(t time.Time) string {
	base := t.Format("2006-01-02T15:04:05")
	if micros := t.Nanosecond() / 1000; micros != 0 {
		base += "." + strconv.Itoa(1000000 + micros)[1:]
	}
	return base + "+00:00"
}

func handleMarkColonySpawned(w http.ResponseWriter, r *http.Request, deps Deps) {
	session, ok := resolveExecutionSession(w, r, deps)
	if !ok {
		return
	}
	body := map[string]any{}
	if r.ContentLength != 0 {
		decoded, err := routeutil.DecodeJSONValue(r)
		if err != nil {
			// Upstream's bare `await request.json()` raises on malformed JSON
			// and the error middleware answers 500; oversize is 413.
			routeutil.WriteBodyFailure(w, err, http.StatusInternalServerError, routeutil.InternalServerError)
			return
		}
		object, ok := decoded.(map[string]any)
		if !ok {
			routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": routeutil.InternalServerError})
			return
		}
		body = object
	}
	colonyID := strings.TrimSpace(pythonString(body["colony_id"]))
	if colonyID == "" {
		routeutil.WriteJSON(w, http.StatusBadRequest, map[string]any{"error": "colony_id is required"})
		return
	}
	if err := persistColonySpawnLock(session, colonyID); err != nil {
		routeutil.WriteJSON(w, http.StatusInternalServerError, map[string]any{"error": "failed to persist: " + err.Error()})
		return
	}
	routeutil.WriteJSON(w, http.StatusOK, map[string]any{
		"session_id":        session.ID,
		"colony_spawned":    true,
		"spawned_colony_id": colonyID,
	})
}

// forkContextTokens is the queen window upstream falls back to when the loop
// config carries no max_context_tokens (_queen_window_tokens). The Go chat
// runtime keeps that value in unexported conversation options, so the fallback
// is the window size reachable from here.
const forkContextTokens = 180_000

// ForkSessionError mirrors routes_execution.ForkSessionError: a fork failure
// carrying the HTTP status the route answers with.
type ForkSessionError struct {
	Message string
	Status  int
}

func (e *ForkSessionError) Error() string { return e.Message }

func handleCompactAndFork(w http.ResponseWriter, r *http.Request, deps Deps) {
	session, ok := resolveExecutionSession(w, r, deps)
	if !ok {
		return
	}
	result, forkErr := forkQueenSessionForSplit(session, deps)
	if forkErr != nil {
		routeutil.WriteJSON(w, forkErr.Status, map[string]any{"error": forkErr.Message})
		return
	}
	routeutil.WriteJSON(w, http.StatusOK, result)
}

// forkQueenSessionForSplit is the HTTP (no tasks) mode of upstream's
// fork_queen_session_for_split: carry the old conversation across as an
// LLM-compacted summary in a fresh session dir, then start a session on it.
// The old session stays alive; the response carries the successor id.
func forkQueenSessionForSplit(session *SessionRef, deps Deps) (map[string]any, *ForkSessionError) {
	queenDir := session.QueenDir
	if queenDir == "" && deps.Home.Root != "" {
		if found, err := deps.findSessionDir(session.ID); err == nil {
			queenDir = found
		}
	}
	if queenDir == "" || !entryIsDir(queenDir) {
		return nil, &ForkSessionError{Message: "queen session directory not found", Status: http.StatusNotFound}
	}
	if deps.Home.Root == "" {
		return nil, &ForkSessionError{Message: "hive home is not configured", Status: http.StatusInternalServerError}
	}

	// Compaction needs a stamped queen context with an LLM. Go keeps that on
	// Session.LLM; a session with no runtime has nothing to compact with.
	if !session.HasChat && session.QueenExecutor == nil {
		return nil, &ForkSessionError{Message: "queen is not running", Status: http.StatusServiceUnavailable}
	}
	completer, _ := session.LLM.(llm.Completer)
	if completer == nil {
		return nil, &ForkSessionError{
			Message: "queen context not yet stamped (no LLM available for compaction). Send a message to the queen and retry.",
			Status:  http.StatusServiceUnavailable,
		}
	}

	queenName := session.QueenName
	if queenName == "" {
		queenName = "default"
	}
	generate := deps.GenerateSessionID
	if generate == nil {
		generate = sessionstore.NewStore("").GenerateID
	}
	newSessionID, err := generate(time.Now())
	if err != nil {
		return nil, &ForkSessionError{
			Message: "failed to generate forked session id: " + err.Error(),
			Status:  http.StatusInternalServerError,
		}
	}
	newDir := deps.Home.QueenSessionDir(queenName, newSessionID)
	if pathExists(newDir) {
		// Same-second collision would clobber another session.
		return nil, &ForkSessionError{
			Message: "new session dir collision: " + newDir,
			Status:  http.StatusInternalServerError,
		}
	}
	if err := os.MkdirAll(filepath.Dir(newDir), 0o755); err != nil {
		return nil, &ForkSessionError{
			Message: "failed to create forked session dir: " + err.Error(),
			Status:  http.StatusInternalServerError,
		}
	}
	// exist_ok=False upstream: the leaf must be created by this request.
	if err := os.Mkdir(newDir, 0o755); err != nil {
		return nil, &ForkSessionError{
			Message: "failed to create forked session dir: " + err.Error(),
			Status:  http.StatusInternalServerError,
		}
	}

	summary, err := compactQueenConversationInto(queenDir, newDir, completer, forkContextTokens)
	if err != nil {
		return nil, &ForkSessionError{
			Message: "compaction failed: " + err.Error(),
			Status:  http.StatusInternalServerError,
		}
	}
	if summary == nil {
		return nil, &ForkSessionError{
			Message: "queen conversation is empty -- nothing to compact",
			Status:  http.StatusBadRequest,
		}
	}

	// Provenance only, no old-session state. A failed write is logged rather
	// than fatal: the summary is already on disk (upstream warns here too).
	newMeta := map[string]any{
		"queen_id":       queenName,
		"compacted_from": session.ID,
		"created_at":     float64(time.Now().UnixNano()) / 1e9,
		"compacted_at":   PythonISOFormat(time.Now().UTC()),
	}
	if rendered, marshalErr := json.Marshal(newMeta); marshalErr == nil {
		if writeErr := os.WriteFile(filepath.Join(newDir, "meta.json"), rendered, 0o644); writeErr != nil {
			log.Printf("fork_queen_session: failed to write new meta.json: %v", writeErr)
		}
	}

	// Upstream delegates this to manager.create_session. Without the factory
	// the fork would leave a compacted directory no session ever resumes, so
	// the route refuses instead of reporting a fork that cannot be used.
	if deps.CreateSession == nil {
		return nil, &ForkSessionError{
			Message: "forked session creation is not wired on this server: no session factory is configured for the new session",
			Status:  http.StatusServiceUnavailable,
		}
	}
	independentPhase := "independent"
	created, err := deps.CreateSession(CreateSessionParams{
		// Upstream passes session_id=None and resumes from the new dir; the Go
		// factory keys the session directory off SessionID, so pin the id the
		// summary was written under.
		SessionID:       &newSessionID,
		QueenResumeFrom: &newSessionID,
		QueenName:       &queenName,
		InitialPhase:    &independentPhase,
	})
	if err != nil {
		return nil, &ForkSessionError{
			Message: "failed to start forked session: " + err.Error(),
			Status:  http.StatusInternalServerError,
		}
	}
	if created == nil {
		return nil, &ForkSessionError{
			Message: "failed to start forked session: session factory returned no session",
			Status:  http.StatusInternalServerError,
		}
	}
	if created.ID != "" && created.ID != newSessionID {
		return nil, &ForkSessionError{
			Message: "failed to start forked session: session factory opened '" + created.ID +
				"', expected '" + newSessionID + "'; the compacted summary would be orphaned",
			Status: http.StatusInternalServerError,
		}
	}

	return map[string]any{
		"new_session_id":     newSessionID,
		"queen_id":           queenName,
		"compacted_from":     session.ID,
		"summary_chars":      summary.Chars,
		"messages_compacted": summary.Messages,
		"task_ids":           []string{},
	}, nil
}

// CompactionSummary is the summary body and its provenance counts.
type CompactionSummary struct {
	Messages int
	Chars    int
	// Text is the summary body. The colony fork carries it into its
	// colony_fork_marker preview; the compact-and-fork route ignores it.
	Text string
}

// ReadCompactionMessages loads a conversations dir as messages for compaction.
// Python's Message.from_storage_dict raises on malformed parts and the caller
// skips them; the Go reader is lenient, so screen the required fields here
// instead of compacting a half-built message.
func ReadCompactionMessages(convsDir string) ([]agentloop.Message, error) {
	parts, err := agentloop.NewFileConversationStore(convsDir).ReadParts()
	if err != nil {
		return nil, err
	}
	messages := make([]agentloop.Message, 0, len(parts))
	for _, part := range parts {
		if _, ok := part["role"].(string); !ok {
			log.Printf("compact_in_place: skipping malformed part %v", part)
			continue
		}
		if _, ok := part["content"].(string); !ok {
			log.Printf("compact_in_place: skipping malformed part %v", part)
			continue
		}
		messages = append(messages, agentloop.MessageFromStorageDict(part))
	}
	return messages, nil
}

// compactQueenConversationInto mirrors _compact_queen_conversation_in_place
// with dest_dir set: the source transcript is left untouched and the fresh
// session gets only the summary. nil, nil means "nothing to compact".
func compactQueenConversationInto(queenDir, destDir string, completer llm.Completer, maxContextTokens int) (*CompactionSummary, error) {
	sourceConvs := filepath.Join(queenDir, "conversations")
	if !entryIsDir(sourceConvs) {
		return nil, nil
	}
	messages, err := ReadCompactionMessages(sourceConvs)
	if err != nil {
		return nil, err
	}
	if len(messages) == 0 {
		return nil, nil
	}

	summary, err := agentloop.LlmCompact(context.Background(), completer, messages, agentloop.LlmCompactOptions{
		MaxContextTokens:     maxContextTokens,
		PreserveUserMessages: true,
	})
	if err != nil {
		return nil, err
	}

	destConvs := filepath.Join(destDir, "conversations")
	if err := os.MkdirAll(destConvs, 0o755); err != nil {
		return nil, err
	}
	destStore := agentloop.NewFileConversationStore(destConvs)
	defer destStore.Close()

	summaryMsg := agentloop.Message{Seq: 0, Role: agentloop.RoleUser, Content: summary}
	if err := destStore.WritePart(0, summaryMsg.ToStorageDict()); err != nil {
		return nil, err
	}
	if err := destStore.WriteCursor(map[string]any{"next_seq": 1}); err != nil {
		return nil, err
	}
	if err := destStore.WriteMeta(map[string]any{
		"system_prompt":      "",
		"max_context_tokens": maxContextTokens,
	}); err != nil {
		return nil, err
	}
	return &CompactionSummary{Messages: len(messages), Chars: utf8.RuneCountInString(summary), Text: summary}, nil
}

// pythonString mirrors Python's str() as these routes consume it: nil is "",
// bools are True/False, json.Number keeps its textual form and everything else
// falls back to %v.
func pythonString(value any) string {
	switch typed := value.(type) {
	case nil:
		return ""
	case string:
		return typed
	case json.Number:
		return typed.String()
	case bool:
		if typed {
			return "True"
		}
		return "False"
	default:
		return fmt.Sprint(typed)
	}
}

func entryIsDir(path string) bool {
	info, err := os.Stat(path)
	return err == nil && info.IsDir()
}

func pathExists(path string) bool {
	_, err := os.Stat(path)
	return err == nil
}
