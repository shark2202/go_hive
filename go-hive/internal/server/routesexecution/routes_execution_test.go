package routesexecution

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
	"unicode/utf8"

	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
)

type executionTestNode struct {
	calls         []string
	stopped       bool
	resumed       bool
	injectCalls   []string
	clientInputs  []bool
	injectErr     error
	userStopCalls int
}

func (n *executionTestNode) InjectEvent(text string, isClientInput bool) error {
	n.injectCalls = append(n.injectCalls, text)
	n.clientInputs = append(n.clientInputs, isClientInput)
	return n.injectErr
}

func (n *executionTestNode) MarkUserStopped() {
	n.calls = append(n.calls, "mark_user_stopped")
	n.stopped = true
	n.userStopCalls++
}

func (n *executionTestNode) CancelCurrentTurn() []<-chan struct{} {
	n.calls = append(n.calls, "cancel_current_turn")
	return nil
}

func (n *executionTestNode) ResumeFromUserStop() {
	n.resumed = true
	n.stopped = false
}

type executionTestExecutor struct {
	node QueenNode
}

func (e *executionTestExecutor) QueenNode() QueenNode { return e.node }

type executionTestColony struct {
	workers map[string]any
	err     error
	calls   []bool
}

func (c *executionTestColony) StreamID() string { return "colony:acme" }

func (c *executionTestColony) SubscribeToEvents([]eventbus.EventType, eventbus.EventHandler, ...eventbus.SubscribeOption) (string, error) {
	return "", nil
}

func (c *executionTestColony) InjectInput(string, string) error { return nil }

func (c *executionTestColony) StopWorkers(blockDispatch bool) (map[string]any, error) {
	c.calls = append(c.calls, blockDispatch)
	return c.workers, c.err
}

// executionTestSessions is the live-session projection used by the moved
// tests: it mirrors SessionManager.GetSession/AddSession/SessionCount over
// SessionRef values.
type executionTestSessions struct {
	sessions map[string]*SessionRef
}

func (m *executionTestSessions) AddSession(session *SessionRef) {
	if m.sessions == nil {
		m.sessions = map[string]*SessionRef{}
	}
	m.sessions[session.ID] = session
}

func (m *executionTestSessions) GetSession(id string) (*SessionRef, bool) {
	session, ok := m.sessions[id]
	return session, ok
}

func (m *executionTestSessions) SessionCount() int {
	return len(m.sessions)
}

type executionEnv struct {
	Deps     Deps
	Home     hivehome.Home
	Sessions *executionTestSessions
}

func newExecutionEnv(t *testing.T) *executionEnv {
	t.Helper()
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatalf("resolve home: %v", err)
	}
	sessions := &executionTestSessions{}
	deps := Deps{
		Home:       home,
		GetSession: sessions.GetSession,
		FindSessionDir: func(home hivehome.Home, sessionID string) (string, error) {
			return findSeededQueenSessionDir(home, sessionID), nil
		},
	}
	return &executionEnv{Deps: deps, Home: home, Sessions: sessions}
}

// findSeededQueenSessionDir mirrors the production queen-session lookup over
// the test home: any queens/<queen>/sessions/<id> that exists wins, otherwise
// the default-queen path is returned.
func findSeededQueenSessionDir(home hivehome.Home, sessionID string) string {
	queens, _ := os.ReadDir(home.QueensDir())
	for _, queen := range queens {
		candidate := filepath.Join(home.QueensDir(), queen.Name(), "sessions", sessionID)
		if info, err := os.Stat(candidate); err == nil && info.IsDir() {
			return candidate
		}
	}
	return home.QueenSessionDir("default", sessionID)
}

func (e *executionEnv) mux() *http.ServeMux {
	mux := http.NewServeMux()
	RegisterRoutes(mux, e.Deps)
	return mux
}

func jsonBody(t *testing.T, value any) *bytes.Reader {
	t.Helper()
	data, err := json.Marshal(value)
	if err != nil {
		t.Fatalf("marshal: %v", err)
	}
	return bytes.NewReader(data)
}

func colonyRequest(t *testing.T, method, target string, body any) *http.Request {
	t.Helper()
	var reader *bytes.Reader
	if body == nil {
		reader = bytes.NewReader(nil)
	} else {
		reader = jsonBody(t, body)
	}
	return httptest.NewRequest(method, target, reader)
}

func serveColonyRequest(mux *http.ServeMux, request *http.Request) (*httptest.ResponseRecorder, map[string]any) {
	recorder := httptest.NewRecorder()
	mux.ServeHTTP(recorder, request)
	decoded := map[string]any{}
	_ = json.Unmarshal(recorder.Body.Bytes(), &decoded)
	return recorder, decoded
}

// fakeExecutionLLM is a Completer that never touches the network: it records
// each request and answers with the last user message it saw, which is what the
// compact-and-fork test needs to prove the LLM compaction path ran.
type fakeExecutionLLM struct {
	mu       sync.Mutex
	requests []llm.CompletionRequest
}

func (f *fakeExecutionLLM) ModelName() string { return "fake-chat-model" }

func (f *fakeExecutionLLM) AComplete(_ context.Context, req llm.CompletionRequest) (llm.Completion, error) {
	f.mu.Lock()
	f.requests = append(f.requests, req)
	count := len(f.requests)
	f.mu.Unlock()

	last := ""
	for _, message := range req.Messages {
		if message.Role == "user" {
			last = message.Content
		}
	}
	return llm.Completion{
		Content:     "echo " + strings.TrimSpace(last),
		Model:       "fake-chat-model",
		StopReason:  "end_turn",
		InputTokens: count,
	}, nil
}

func (f *fakeExecutionLLM) requestCount() int {
	f.mu.Lock()
	defer f.mu.Unlock()
	return len(f.requests)
}

// Parity: tests/test_cancel_user_stop_flow.py::test_cancel_queen_marks_user_stop_before_cancelling
func TestCancelQueenMarksUserStopBeforeCancelling(t *testing.T) {
	env := newExecutionEnv(t)
	node := &executionTestNode{}
	env.Sessions.AddSession(&SessionRef{ID: "sid-1", QueenExecutor: &executionTestExecutor{node: node}})
	recorder, body := serveColonyRequest(env.mux(), httptest.NewRequest(http.MethodPost, "/api/sessions/sid-1/cancel-queen", nil))
	if recorder.Code != http.StatusOK || body["cancelled"] != true {
		t.Fatalf("status = %d, body %v", recorder.Code, body)
	}
	if len(node.calls) != 2 || node.calls[0] != "mark_user_stopped" || node.calls[1] != "cancel_current_turn" {
		t.Fatalf("calls = %v", node.calls)
	}
	if !node.stopped {
		t.Fatalf("node should be marked stopped")
	}
}

// Parity: tests/test_cancel_user_stop_flow.py::test_cancel_queen_returns_200_with_no_queen
func TestCancelQueenReturns200WithNoQueen(t *testing.T) {
	env := newExecutionEnv(t)
	env.Sessions.AddSession(&SessionRef{ID: "sid-1"})
	recorder, body := serveColonyRequest(env.mux(), httptest.NewRequest(http.MethodPost, "/api/sessions/sid-1/cancel-queen", nil))
	if recorder.Code != http.StatusOK || body["cancelled"] != false || body["error"] != "Queen not active" {
		t.Fatalf("status = %d, body %v", recorder.Code, body)
	}
}

// Parity: tests/test_cancel_user_stop_flow.py::test_presence_does_not_resume_user_stopped_agent
func TestPresenceDoesNotResumeUserStoppedAgent(t *testing.T) {
	env := newExecutionEnv(t)
	node := &executionTestNode{stopped: true}
	env.Sessions.AddSession(&SessionRef{ID: "sid-1", QueenExecutor: &executionTestExecutor{node: node}})
	recorder, body := serveColonyRequest(env.mux(), httptest.NewRequest(http.MethodPost, "/api/sessions/sid-1/presence", nil))
	if recorder.Code != http.StatusOK || body["ok"] != true || body["resumed"] != false {
		t.Fatalf("status = %d, body %v", recorder.Code, body)
	}
	if node.resumed || !node.stopped || node.userStopCalls != 0 {
		t.Fatalf("presence mutated user-stop: resumed=%v stopped=%v calls=%d", node.resumed, node.stopped, node.userStopCalls)
	}
}

// Parity: tests/test_cancel_user_stop_flow.py::test_presence_no_queen_returns_200
func TestPresenceNoQueenReturns200(t *testing.T) {
	env := newExecutionEnv(t)
	env.Sessions.AddSession(&SessionRef{ID: "sid-1"})
	recorder, _ := serveColonyRequest(env.mux(), httptest.NewRequest(http.MethodPost, "/api/sessions/sid-1/presence", nil))
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, want 200", recorder.Code)
	}
}

// Parity-exempt: 上游无 cancel-queen 的 colony 级联测试；此用例钉住 StopWorkers(true) 与载荷。
func TestCancelQueenCascadesToColonyWorkers(t *testing.T) {
	env := newExecutionEnv(t)
	node := &executionTestNode{}
	colony := &executionTestColony{workers: map[string]any{"worker-1": "stopped"}}
	env.Sessions.AddSession(&SessionRef{
		ID:            "sid-1",
		QueenExecutor: &executionTestExecutor{node: node},
		Colony:        colony,
	})
	recorder, body := serveColonyRequest(env.mux(), httptest.NewRequest(http.MethodPost, "/api/sessions/sid-1/cancel-queen", nil))
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d", recorder.Code)
	}
	workers, _ := body["workers"].(map[string]any)
	if workers["worker-1"] != "stopped" {
		t.Fatalf("workers = %v", body["workers"])
	}
	if len(colony.calls) != 1 || colony.calls[0] != true {
		t.Fatalf("StopWorkers calls = %v", colony.calls)
	}

	colony.err = errors.New("worker cascade broke")
	_, errorBody := serveColonyRequest(env.mux(), httptest.NewRequest(http.MethodPost, "/api/sessions/sid-1/cancel-queen", nil))
	errorWorkers, _ := errorBody["workers"].(map[string]any)
	if errorWorkers["error"] != "worker cascade broke" {
		t.Fatalf("error workers = %v", errorBody["workers"])
	}
}

// Parity-exempt: /queen-context 无 Python 测试；此用例钉住队列注入（非 client input）与复活分支。
func TestQueenContextQueuesAndRevives(t *testing.T) {
	env := newExecutionEnv(t)
	node := &executionTestNode{}
	env.Sessions.AddSession(&SessionRef{ID: "sid-1", QueenExecutor: &executionTestExecutor{node: node}})
	recorder, body := serveColonyRequest(env.mux(), colonyRequest(t, http.MethodPost, "/api/sessions/sid-1/queen-context", map[string]any{"message": "context"}))
	if recorder.Code != http.StatusOK || body["status"] != "queued" {
		t.Fatalf("status = %d, body %v", recorder.Code, body)
	}
	if len(node.injectCalls) != 1 || node.injectCalls[0] != "context" || node.clientInputs[0] != false {
		t.Fatalf("inject = %v %v", node.injectCalls, node.clientInputs)
	}

	dead := &SessionRef{ID: "sid-2"}
	env.Sessions.AddSession(dead)
	revivedNode := &executionTestNode{}
	env.Deps.ReviveQueen = func(session *SessionRef) error {
		session.QueenExecutor = &executionTestExecutor{node: revivedNode}
		return nil
	}
	reviveRecorder, reviveBody := serveColonyRequest(env.mux(), colonyRequest(t, http.MethodPost, "/api/sessions/sid-2/queen-context", map[string]any{"message": "revive me"}))
	if reviveRecorder.Code != http.StatusOK || reviveBody["status"] != "queued_revived" {
		t.Fatalf("revive = %d %v", reviveRecorder.Code, reviveBody)
	}
	if len(revivedNode.injectCalls) != 1 || revivedNode.injectCalls[0] != "revive me" {
		t.Fatalf("revived inject = %v", revivedNode.injectCalls)
	}

	emptyRecorder, emptyBody := serveColonyRequest(env.mux(), colonyRequest(t, http.MethodPost, "/api/sessions/sid-1/queen-context", map[string]any{"message": ""}))
	if emptyRecorder.Code != http.StatusBadRequest || emptyBody["error"] != "message is required" {
		t.Fatalf("empty = %d %v", emptyRecorder.Code, emptyBody)
	}
}

// Parity-exempt: /queen-context 无 Python 测试；此用例钉住无 executor 且无法复活时 503。
func TestQueenContextUnavailable503(t *testing.T) {
	env := newExecutionEnv(t)
	env.Sessions.AddSession(&SessionRef{ID: "sid-1"})
	recorder, body := serveColonyRequest(env.mux(), colonyRequest(t, http.MethodPost, "/api/sessions/sid-1/queen-context", map[string]any{"message": "hello"}))
	if recorder.Code != http.StatusServiceUnavailable || body["error"] != "Queen not available" {
		t.Fatalf("status = %d, body %v", recorder.Code, body)
	}
}

// Parity-exempt: /queen-context 无 Python 测试；此用例钉住注入失败返回 500。
func TestQueenContextInjectionFailure500(t *testing.T) {
	env := newExecutionEnv(t)
	node := &executionTestNode{injectErr: errors.New("inject boom")}
	env.Sessions.AddSession(&SessionRef{ID: "sid-1", QueenExecutor: &executionTestExecutor{node: node}})
	recorder, body := serveColonyRequest(env.mux(), colonyRequest(t, http.MethodPost, "/api/sessions/sid-1/queen-context", map[string]any{"message": "hello"}))
	if recorder.Code != http.StatusInternalServerError || body["error"] != "inject boom" {
		t.Fatalf("status = %d, body %v", recorder.Code, body)
	}
}

// Parity-exempt: /record-message 无 Python 测试；此用例钉住 part、cursor 与 events.jsonl 三处落盘。
func TestRecordUserMessagePersistsPartCursorAndEvent(t *testing.T) {
	env := newExecutionEnv(t)
	sessionID := "session_20261118_120000_abcd1234"
	sessionDir := env.Home.QueenSessionDir("default", sessionID)
	conversations := filepath.Join(sessionDir, "conversations")
	if err := os.MkdirAll(conversations, 0o755); err != nil {
		t.Fatal(err)
	}
	store := agentloop.NewFileConversationStore(conversations)
	if err := store.WritePart(0, map[string]any{"seq": 0, "role": "assistant", "content": "hi"}); err != nil {
		t.Fatal(err)
	}
	if err := store.WritePart(1, map[string]any{"seq": 1, "role": "assistant", "content": "there"}); err != nil {
		t.Fatal(err)
	}
	eventsPath := filepath.Join(sessionDir, "events.jsonl")
	lines := "{\"seq\": 4, \"type\": \"x\"}\nnot json\n{\"seq\": \"9\", \"type\": \"y\"}\n"
	if err := os.WriteFile(eventsPath, []byte(lines), 0o644); err != nil {
		t.Fatal(err)
	}

	recorder, body := serveColonyRequest(env.mux(), colonyRequest(t, http.MethodPost, "/api/sessions/"+sessionID+"/record-message", map[string]any{"message": "picked option"}))
	if recorder.Code != http.StatusOK || body["status"] != "recorded" || body["seq"] != float64(2) {
		t.Fatalf("status = %d, body %v", recorder.Code, body)
	}
	parts, err := store.ReadParts()
	if err != nil || len(parts) != 3 {
		t.Fatalf("parts = %v, err %v", parts, err)
	}
	last := parts[2]
	if last["role"] != agentloop.RoleUser || last["content"] != "picked option" || last["is_client_input"] != true {
		t.Fatalf("last part = %v", last)
	}
	cursor, _ := store.ReadCursor()
	if cursor["next_seq"] != float64(3) && cursor["next_seq"] != 3 {
		t.Fatalf("cursor next_seq = %v", cursor["next_seq"])
	}
	if value, present := cursor["pending_input"]; !present || value != nil {
		t.Fatalf("pending_input = %v (present %v), want null", value, present)
	}

	eventData, err := os.ReadFile(eventsPath)
	if err != nil {
		t.Fatal(err)
	}
	eventLines := strings.Split(strings.TrimSpace(string(eventData)), "\n")
	if len(eventLines) != 4 {
		t.Fatalf("event lines = %d: %q", len(eventLines), eventData)
	}
	var event map[string]any
	if err := json.Unmarshal([]byte(eventLines[3]), &event); err != nil {
		t.Fatalf("event json: %v", err)
	}
	if event["type"] != "client_input_received" || event["execution_id"] != sessionID || event["seq"] != float64(5) {
		t.Fatalf("event = %v", event)
	}
	data, _ := event["data"].(map[string]any)
	if data["content"] != "picked option" || data["image_count"] != float64(0) {
		t.Fatalf("event data = %v", data)
	}
}

// Parity-exempt: /record-message 无 Python 测试；此用例钉住未知会话 404 与空消息 400。
func TestRecordUserMessageValidation(t *testing.T) {
	env := newExecutionEnv(t)
	missingRecorder, missingBody := serveColonyRequest(env.mux(), colonyRequest(t, http.MethodPost, "/api/sessions/session_20260101_000000_deadbeef/record-message", map[string]any{"message": "hi"}))
	if missingRecorder.Code != http.StatusNotFound || missingBody["error"] != "session not found" {
		t.Fatalf("missing = %d %v", missingRecorder.Code, missingBody)
	}
	env.Sessions.AddSession(&SessionRef{ID: "sid-1"})
	emptyRecorder, emptyBody := serveColonyRequest(env.mux(), colonyRequest(t, http.MethodPost, "/api/sessions/sid-1/record-message", map[string]any{"message": ""}))
	if emptyRecorder.Code != http.StatusBadRequest || emptyBody["error"] != "message is required" {
		t.Fatalf("empty = %d %v", emptyRecorder.Code, emptyBody)
	}
}

// Parity-exempt: /mark-colony-spawned 无 Python 测试；此用例钉住 meta.json 合并与 Session 缓存。
func TestMarkColonySpawnedWritesMeta(t *testing.T) {
	env := newExecutionEnv(t)
	queenDir := t.TempDir()
	if err := os.WriteFile(filepath.Join(queenDir, "meta.json"), []byte(`{"queen_id":"queen_x"}`), 0o644); err != nil {
		t.Fatal(err)
	}
	session := &SessionRef{ID: "sid-1", QueenDir: queenDir}
	spawned := false
	spawnedID := ""
	session.MarkColonySpawned = func(colonyID string) {
		spawned = true
		spawnedID = colonyID
	}
	env.Sessions.AddSession(session)
	recorder, body := serveColonyRequest(env.mux(), colonyRequest(t, http.MethodPost, "/api/sessions/sid-1/mark-colony-spawned", map[string]any{"colony_id": "acme"}))
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body %s", recorder.Code, recorder.Body.String())
	}
	if body["colony_spawned"] != true || body["spawned_colony_id"] != "acme" {
		t.Fatalf("body = %v", body)
	}
	meta, err := routeutil.ReadJSONObject(filepath.Join(queenDir, "meta.json"))
	if err != nil {
		t.Fatal(err)
	}
	if meta["queen_id"] != "queen_x" || meta["colony_spawned"] != true || meta["spawned_colony_id"] != "acme" {
		t.Fatalf("meta = %v", meta)
	}
	if timestamp, _ := meta["spawned_colony_at"].(string); !strings.HasSuffix(timestamp, "+00:00") {
		t.Fatalf("spawned_colony_at = %q", meta["spawned_colony_at"])
	}
	if !spawned || spawnedID != "acme" {
		t.Fatalf("session not mirrored: spawned=%v id=%q", spawned, spawnedID)
	}

	missingRecorder, missingBody := serveColonyRequest(env.mux(), colonyRequest(t, http.MethodPost, "/api/sessions/sid-1/mark-colony-spawned", map[string]any{}))
	if missingRecorder.Code != http.StatusBadRequest || missingBody["error"] != "colony_id is required" {
		t.Fatalf("missing = %d %v", missingRecorder.Code, missingBody)
	}
}

// seedForkQueenSession writes a queen session transcript (and the conversation
// meta.json a restore needs) under <home>/queens/<queen>/sessions/<id>.
func seedForkQueenSession(t *testing.T, home hivehome.Home, queenName, sessionID string, parts ...map[string]any) string {
	t.Helper()
	dir := home.QueenSessionDir(queenName, sessionID)
	store := agentloop.NewFileConversationStore(filepath.Join(dir, "conversations"))
	for _, part := range parts {
		seq, _ := part["seq"].(int)
		if err := store.WritePart(seq, part); err != nil {
			t.Fatalf("seed part %d: %v", seq, err)
		}
	}
	if err := store.WriteCursor(map[string]any{"next_seq": len(parts)}); err != nil {
		t.Fatalf("seed cursor: %v", err)
	}
	if err := store.WriteMeta(map[string]any{"system_prompt": "", "max_context_tokens": 180000}); err != nil {
		t.Fatalf("seed meta: %v", err)
	}
	return dir
}

// Parity: framework/server/routes_execution.py::handle_compact_and_fork
func TestCompactAndForkCompactsIntoFreshSession(t *testing.T) {
	env := newExecutionEnv(t)
	const sourceID = "session_20260101_000000_src00001"
	const forkID = "session_20260101_000000_fork0002"

	sourceDir := seedForkQueenSession(t, env.Home, "queen_test", sourceID,
		map[string]any{"seq": 0, "role": agentloop.RoleUser, "content": "first question"},
		map[string]any{"seq": 1, "role": "assistant", "content": "first answer"},
	)

	model := &fakeExecutionLLM{}
	source := &SessionRef{ID: sourceID, QueenName: "queen_test", LLM: model, QueenExecutor: &executionTestExecutor{}}
	env.Sessions.AddSession(source)
	env.Deps.GenerateSessionID = func(time.Time) (string, error) { return forkID, nil }

	var got CreateSessionParams
	env.Deps.CreateSession = func(params CreateSessionParams) (*CreatedSession, error) {
		got = params
		return &CreatedSession{ID: *params.SessionID}, nil
	}

	recorder, body := serveColonyRequest(env.mux(),
		httptest.NewRequest(http.MethodPost, "/api/sessions/"+sourceID+"/compact-and-fork", nil))
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d body = %s", recorder.Code, recorder.Body.String())
	}
	if body["new_session_id"] != forkID || body["compacted_from"] != sourceID || body["queen_id"] != "queen_test" {
		t.Fatalf("body = %v", body)
	}
	if body["messages_compacted"] != float64(2) {
		t.Fatalf("messages_compacted = %#v, want 2", body["messages_compacted"])
	}
	if _, ok := body["task_ids"].([]any); !ok {
		t.Fatalf("task_ids = %#v, want an empty array", body["task_ids"])
	}

	if got.SessionID == nil || *got.SessionID != forkID {
		t.Fatalf("SessionID = %v, want %q", got.SessionID, forkID)
	}
	if got.QueenResumeFrom == nil || *got.QueenResumeFrom != forkID {
		t.Fatalf("QueenResumeFrom = %v, want %q", got.QueenResumeFrom, forkID)
	}
	if got.QueenName == nil || *got.QueenName != "queen_test" {
		t.Fatalf("QueenName = %v, want queen_test", got.QueenName)
	}
	if got.InitialPhase == nil || *got.InitialPhase != "independent" {
		t.Fatalf("InitialPhase = %v, want independent", got.InitialPhase)
	}
	if got.InitialPrompt != nil {
		t.Fatalf("InitialPrompt = %v, want nil (the HTTP path keeps restore semantics)", *got.InitialPrompt)
	}

	// The fresh dir holds only the summary; the source transcript is untouched.
	destConvs := filepath.Join(env.Home.QueenSessionDir("queen_test", forkID), "conversations")
	destStore := agentloop.NewFileConversationStore(destConvs)
	destParts, err := destStore.ReadParts()
	if err != nil || len(destParts) != 1 {
		t.Fatalf("dest parts = %v, err %v", destParts, err)
	}
	summary, _ := destParts[0]["content"].(string)
	if destParts[0]["role"] != agentloop.RoleUser || destParts[0]["seq"] != float64(0) {
		t.Fatalf("summary part = %v", destParts[0])
	}
	// fakeExecutionLLM echoes the last user message, which for compaction is the
	// summary prompt: proof the LLM path ran rather than a hand-built summary.
	if !strings.Contains(summary, "CONVERSATION MESSAGES:") {
		t.Fatalf("summary = %q, want the compaction prompt echoed back", summary)
	}
	if body["summary_chars"] != float64(utf8.RuneCountInString(summary)) {
		t.Fatalf("summary_chars = %#v, want %d", body["summary_chars"], utf8.RuneCountInString(summary))
	}
	cursor, _ := destStore.ReadCursor()
	if next := agentloop.GetCursorNextSeq(cursor); next == nil || *next != 1 {
		t.Fatalf("cursor = %v, want next_seq 1", cursor)
	}
	storeMeta, _ := destStore.ReadMeta()
	if storeMeta["system_prompt"] != "" || storeMeta["max_context_tokens"] != float64(forkContextTokens) {
		t.Fatalf("conversation meta = %v", storeMeta)
	}
	if model.requestCount() != 1 {
		t.Fatalf("llm requests = %d, want 1", model.requestCount())
	}

	sourceParts, err := agentloop.NewFileConversationStore(filepath.Join(sourceDir, "conversations")).ReadParts()
	if err != nil || len(sourceParts) != 2 {
		t.Fatalf("source parts = %v, err %v (the fork must not rewrite the source)", sourceParts, err)
	}

	meta, err := routeutil.ReadJSONObject(filepath.Join(env.Home.QueenSessionDir("queen_test", forkID), "meta.json"))
	if err != nil {
		t.Fatal(err)
	}
	if meta["queen_id"] != "queen_test" || meta["compacted_from"] != sourceID {
		t.Fatalf("meta = %v", meta)
	}
	numeric := false
	switch value := meta["created_at"].(type) {
	case float64:
		numeric = true
	case json.Number:
		_, err := value.Float64()
		numeric = err == nil
	}
	if !numeric {
		t.Fatalf("created_at = %#v, want an epoch float", meta["created_at"])
	}
	if timestamp, _ := meta["compacted_at"].(string); !strings.HasSuffix(timestamp, "+00:00") {
		t.Fatalf("compacted_at = %q", meta["compacted_at"])
	}
}

// Parity: framework/server/routes_execution.py::handle_compact_and_fork
func TestCompactAndForkMissingQueenDir404(t *testing.T) {
	env := newExecutionEnv(t)
	session := &SessionRef{ID: "session_20260101_000000_nodir001", QueenExecutor: &executionTestExecutor{}}
	env.Sessions.AddSession(session)

	recorder, body := serveColonyRequest(env.mux(),
		httptest.NewRequest(http.MethodPost, "/api/sessions/"+session.ID+"/compact-and-fork", nil))
	if recorder.Code != http.StatusNotFound || body["error"] != "queen session directory not found" {
		t.Fatalf("status = %d body = %v, want 404 queen session directory not found", recorder.Code, body)
	}
}

// Parity: framework/server/routes_execution.py::handle_compact_and_fork
func TestCompactAndForkUnstampedQueen503(t *testing.T) {
	env := newExecutionEnv(t)
	sessionID := "session_20260101_000000_stamp001"
	seedForkQueenSession(t, env.Home, "default", sessionID,
		map[string]any{"seq": 0, "role": agentloop.RoleUser, "content": "hi"},
	)
	env.Sessions.AddSession(&SessionRef{ID: sessionID, QueenExecutor: &executionTestExecutor{}})

	recorder, body := serveColonyRequest(env.mux(),
		httptest.NewRequest(http.MethodPost, "/api/sessions/"+sessionID+"/compact-and-fork", nil))
	if recorder.Code != http.StatusServiceUnavailable {
		t.Fatalf("status = %d body = %v, want 503", recorder.Code, body)
	}
	if message, _ := body["error"].(string); !strings.Contains(message, "queen context not yet stamped") {
		t.Fatalf("error = %q, want the unstamped-context message", message)
	}

	// No runtime at all is the other 503 branch.
	const noRuntimeID = "session_20260101_000000_stamp002"
	seedForkQueenSession(t, env.Home, "default", noRuntimeID,
		map[string]any{"seq": 0, "role": agentloop.RoleUser, "content": "hi"},
	)
	env.Sessions.AddSession(&SessionRef{ID: noRuntimeID})
	notRunningRecorder, notRunningBody := serveColonyRequest(env.mux(),
		httptest.NewRequest(http.MethodPost, "/api/sessions/"+noRuntimeID+"/compact-and-fork", nil))
	if notRunningRecorder.Code != http.StatusServiceUnavailable || notRunningBody["error"] != "queen is not running" {
		t.Fatalf("status = %d body = %v, want 503 queen is not running", notRunningRecorder.Code, notRunningBody)
	}
}

// Parity: framework/server/routes_execution.py::handle_compact_and_fork
func TestCompactAndForkEmptyConversation400(t *testing.T) {
	env := newExecutionEnv(t)
	sessionID := "session_20260101_000000_empty001"
	if err := os.MkdirAll(env.Home.QueenSessionDir("default", sessionID), 0o755); err != nil {
		t.Fatal(err)
	}
	session := &SessionRef{ID: sessionID, LLM: &fakeExecutionLLM{}, QueenExecutor: &executionTestExecutor{}}
	env.Sessions.AddSession(session)

	recorder, body := serveColonyRequest(env.mux(),
		httptest.NewRequest(http.MethodPost, "/api/sessions/"+sessionID+"/compact-and-fork", nil))
	if recorder.Code != http.StatusBadRequest || body["error"] != "queen conversation is empty -- nothing to compact" {
		t.Fatalf("status = %d body = %v, want 400 empty conversation", recorder.Code, body)
	}
}

// Parity: framework/server/routes_execution.py::handle_compact_and_fork
func TestCompactAndForkRefusesWithoutSessionFactory(t *testing.T) {
	env := newExecutionEnv(t)
	sessionID := "session_20260101_000000_nowire01"
	seedForkQueenSession(t, env.Home, "default", sessionID,
		map[string]any{"seq": 0, "role": agentloop.RoleUser, "content": "hi"},
	)
	session := &SessionRef{ID: sessionID, LLM: &fakeExecutionLLM{}, QueenExecutor: &executionTestExecutor{}}
	env.Sessions.AddSession(session)
	env.Deps.GenerateSessionID = func(time.Time) (string, error) { return "session_20260101_000000_nowire02", nil }

	recorder, body := serveColonyRequest(env.mux(),
		httptest.NewRequest(http.MethodPost, "/api/sessions/"+sessionID+"/compact-and-fork", nil))
	// Reporting success here would hand the UI a session nobody can resume.
	if recorder.Code != http.StatusServiceUnavailable {
		t.Fatalf("status = %d body = %v, want 503", recorder.Code, body)
	}
	if message, _ := body["error"].(string); !strings.Contains(message, "not wired") {
		t.Fatalf("error = %q, want the missing-factory explanation", message)
	}
	if env.Sessions.SessionCount() != 1 {
		t.Fatalf("sessions = %d, want only the source session", env.Sessions.SessionCount())
	}
}

// Parity: framework/server/routes_execution.py::handle_compact_and_fork
func TestCompactAndForkRejectsMismatchedFactorySession(t *testing.T) {
	env := newExecutionEnv(t)
	sessionID := "session_20260101_000000_wrong001"
	const forkID = "session_20260101_000000_wrong002"
	seedForkQueenSession(t, env.Home, "default", sessionID,
		map[string]any{"seq": 0, "role": agentloop.RoleUser, "content": "hi"},
	)
	session := &SessionRef{ID: sessionID, LLM: &fakeExecutionLLM{}, QueenExecutor: &executionTestExecutor{}}
	env.Sessions.AddSession(session)
	env.Deps.GenerateSessionID = func(time.Time) (string, error) { return forkID, nil }
	env.Deps.CreateSession = func(CreateSessionParams) (*CreatedSession, error) {
		return &CreatedSession{ID: "session_20260101_000000_wrong003"}, nil
	}

	recorder, body := serveColonyRequest(env.mux(),
		httptest.NewRequest(http.MethodPost, "/api/sessions/"+sessionID+"/compact-and-fork", nil))
	if recorder.Code != http.StatusInternalServerError {
		t.Fatalf("status = %d body = %v, want 500", recorder.Code, body)
	}
	if message, _ := body["error"].(string); !strings.Contains(message, "orphaned") {
		t.Fatalf("error = %q, want the orphaned-summary explanation", message)
	}
}

// Parity: framework/server/routes_execution.py::handle_compact_and_fork
func TestCompactAndForkRejectsDirCollision(t *testing.T) {
	env := newExecutionEnv(t)
	sessionID := "session_20260101_000000_coll0001"
	const forkID = "session_20260101_000000_coll0002"
	seedForkQueenSession(t, env.Home, "default", sessionID,
		map[string]any{"seq": 0, "role": agentloop.RoleUser, "content": "hi"},
	)
	if err := os.MkdirAll(env.Home.QueenSessionDir("default", forkID), 0o755); err != nil {
		t.Fatal(err)
	}
	session := &SessionRef{ID: sessionID, LLM: &fakeExecutionLLM{}, QueenExecutor: &executionTestExecutor{}}
	env.Sessions.AddSession(session)
	env.Deps.GenerateSessionID = func(time.Time) (string, error) { return forkID, nil }

	recorder, body := serveColonyRequest(env.mux(),
		httptest.NewRequest(http.MethodPost, "/api/sessions/"+sessionID+"/compact-and-fork", nil))
	if recorder.Code != http.StatusInternalServerError {
		t.Fatalf("status = %d body = %v, want 500", recorder.Code, body)
	}
	if message, _ := body["error"].(string); !strings.Contains(message, "new session dir collision") {
		t.Fatalf("error = %q, want the collision message", message)
	}
}
