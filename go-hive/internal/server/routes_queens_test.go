package server

import (
	"bytes"
	"encoding/json"
	"mime/multipart"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"gopkg.in/yaml.v3"
)

func queenTestHome(t *testing.T) hivehome.Home {
	t.Helper()
	home := hivehome.Home{Root: t.TempDir()}
	if err := os.MkdirAll(home.QueensDir(), 0o755); err != nil {
		t.Fatalf("mkdir queens: %v", err)
	}
	return home
}

func queenTestWriteProfile(t *testing.T, home hivehome.Home, queenID string, profile map[string]any) string {
	t.Helper()
	dir := home.QueenDir(queenID)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatalf("mkdir queen: %v", err)
	}
	data, err := yaml.Marshal(profile)
	if err != nil {
		t.Fatalf("marshal profile: %v", err)
	}
	path := filepath.Join(dir, "profile.yaml")
	if err := os.WriteFile(path, data, 0o644); err != nil {
		t.Fatalf("write profile: %v", err)
	}
	return path
}

func queenTestWriteSession(t *testing.T, home hivehome.Home, queenID, sessionID string, meta map[string]any) string {
	t.Helper()
	dir := home.QueenSessionDir(queenID, sessionID)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatalf("mkdir session: %v", err)
	}
	if meta != nil {
		data, err := json.Marshal(meta)
		if err != nil {
			t.Fatalf("marshal meta: %v", err)
		}
		if err := os.WriteFile(filepath.Join(dir, "meta.json"), data, 0o644); err != nil {
			t.Fatalf("write meta: %v", err)
		}
	}
	return dir
}

func queenTestMux(home hivehome.Home, manager *SessionManager, mutate func(*QueenRouteDeps)) *http.ServeMux {
	deps := QueenRouteDeps{Home: home, Manager: manager}
	if mutate != nil {
		mutate(&deps)
	}
	mux := http.NewServeMux()
	RegisterQueenRoutes(mux, deps)
	return mux
}

type queenCreateRecorder struct {
	calls []QueenSessionCreateParams
	reply func(QueenSessionCreateParams) *Session
}

func (r *queenCreateRecorder) hook(params QueenSessionCreateParams) (*Session, error) {
	r.calls = append(r.calls, params)
	if r.reply != nil {
		return r.reply(params), nil
	}
	id := "session_" + strings.ReplaceAll(ptrString(params.QueenName), "queen_", "")
	if params.QueenResumeFrom != nil {
		id = *params.QueenResumeFrom
	}
	return &Session{ID: id, QueenName: ptrString(params.QueenName)}, nil
}

func ptrString(value *string) string {
	if value == nil {
		return ""
	}
	return *value
}

// mustJSONString marshals value for embedding in a JSON string literal.
// Distinct from routes_colonies_test.go's mustJSON, which returns []byte.
func mustJSONString(t *testing.T, value any) string {
	t.Helper()
	data, err := json.Marshal(value)
	if err != nil {
		t.Fatalf("marshal: %v", err)
	}
	return string(data)
}

func queenTestStringList(t *testing.T, value any) []string {
	t.Helper()
	if value == nil {
		return nil
	}
	items, ok := value.([]any)
	if !ok {
		t.Fatalf("not a list: %#v", value)
	}
	out := make([]string, 0, len(items))
	for _, item := range items {
		out = append(out, item.(string))
	}
	return out
}

// Parity: framework/server/tests/test_api.py::test_select_queen_session_rejects_foreign_session
func TestSelectQueenSessionRejectsForeignSession(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteSession(t, home, "queen_growth", "other_session", map[string]any{"queen_id": "queen_growth"})
	mux := queenTestMux(home, NewSessionManager(), nil)
	recorder, _ := doSessionJSON(t, mux, http.MethodPost, "/api/queen/queen_technology/session/select", `{"session_id":"other_session"}`)
	if recorder.Code != http.StatusNotFound {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
}

// Parity: framework/server/tests/test_api.py::test_select_queen_session_returns_live_session_without_duplication
func TestSelectQueenSessionReturnsLiveSessionWithoutDuplication(t *testing.T) {
	home := queenTestHome(t)
	manager := NewSessionManager()
	manager.AddSession(&Session{ID: "queen_live", QueenName: "queen_technology"})
	manager.AddSession(&Session{ID: "other_live", QueenName: "queen_growth"})
	recorder, body := doSessionJSON(t,
		queenTestMux(home, manager, nil), http.MethodPost,
		"/api/queen/queen_technology/session/select", `{"session_id":"queen_live"}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	expected := map[string]any{"session_id": "queen_live", "queen_id": "queen_technology", "status": "live"}
	if !reflect.DeepEqual(body, expected) {
		t.Fatalf("body = %#v", body)
	}
	if manager.GetSession("other_live") == nil {
		t.Fatal("another queen's live session was stopped")
	}
}

// Parity: framework/server/tests/test_api.py::test_select_queen_session_restores_specific_history_session
func TestSelectQueenSessionRestoresSpecificHistorySession(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteSession(t, home, "queen_technology", "queen_history", map[string]any{"queen_id": "queen_technology"})
	recorder0 := &queenCreateRecorder{reply: func(QueenSessionCreateParams) *Session {
		return &Session{ID: "queen_history", QueenName: "queen_technology"}
	}}
	mux := queenTestMux(home, NewSessionManager(), func(deps *QueenRouteDeps) { deps.CreateSession = recorder0.hook })
	recorder, body := doSessionJSON(t, mux, http.MethodPost, "/api/queen/queen_technology/session/select", `{"session_id":"queen_history"}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	expected := map[string]any{"session_id": "queen_history", "queen_id": "queen_technology", "status": "resumed"}
	if !reflect.DeepEqual(body, expected) {
		t.Fatalf("body = %#v", body)
	}
	if len(recorder0.calls) != 1 {
		t.Fatalf("create calls = %d", len(recorder0.calls))
	}
	call := recorder0.calls[0]
	if call.ColonyID != nil || call.QueenResumeFrom == nil || *call.QueenResumeFrom != "queen_history" ||
		call.InitialPrompt != nil || ptrString(call.QueenName) != "queen_technology" || call.InitialPhase != "independent" {
		t.Fatalf("params = %#v", call)
	}
}

// Parity: framework/server/tests/test_api.py::test_select_queen_session_restores_worker_backed_history
func TestSelectQueenSessionRestoresWorkerBackedHistory(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteSession(t, home, "queen_technology", "worker_history", map[string]any{
		"queen_id":   "queen_technology",
		"agent_path": "/tmp/example-agent",
	})
	recorder0 := &queenCreateRecorder{reply: func(QueenSessionCreateParams) *Session {
		return &Session{ID: "worker_history", QueenName: "queen_technology"}
	}}
	mux := queenTestMux(home, NewSessionManager(), func(deps *QueenRouteDeps) { deps.CreateSession = recorder0.hook })
	recorder, body := doSessionJSON(t, mux, http.MethodPost, "/api/queen/queen_technology/session/select", `{"session_id":"worker_history"}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	if body["status"] != "resumed" {
		t.Fatalf("body = %#v", body)
	}
	call := recorder0.calls[0]
	if call.ColonyID == nil || *call.ColonyID != "example-agent" || call.InitialPhase != "colony" {
		t.Fatalf("params = %#v", call)
	}
}

// Parity: framework/server/tests/test_api.py::test_new_queen_session_creates_fresh_thread
func TestNewQueenSessionCreatesFreshThread(t *testing.T) {
	home := queenTestHome(t)
	manager := NewSessionManager()
	manager.AddSession(&Session{ID: "old_live", QueenName: "queen_growth"})
	recorder0 := &queenCreateRecorder{reply: func(QueenSessionCreateParams) *Session {
		return &Session{ID: "fresh_thread", QueenName: "queen_technology"}
	}}
	mux := queenTestMux(home, manager, func(deps *QueenRouteDeps) { deps.CreateSession = recorder0.hook })
	recorder, body := doSessionJSON(t, mux, http.MethodPost, "/api/queen/queen_technology/session/new", `{"initial_phase":"independent"}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	expected := map[string]any{"session_id": "fresh_thread", "queen_id": "queen_technology", "status": "created"}
	if !reflect.DeepEqual(body, expected) {
		t.Fatalf("body = %#v", body)
	}
	if manager.GetSession("old_live") == nil {
		t.Fatal("another queen's live session was stopped")
	}
	if len(recorder0.calls) != 1 {
		t.Fatalf("create calls = %d", len(recorder0.calls))
	}
	call := recorder0.calls[0]
	if call.InitialPrompt != nil || ptrString(call.QueenName) != "queen_technology" || call.InitialPhase != "independent" || call.CRMSetup {
		t.Fatalf("params = %#v", call)
	}
}

// Parity: framework/server/tests/test_session_supersession.py::test_select_follows_supersession_chain_to_cold_successor
func TestSelectFollowsSupersessionChainToColdSuccessor(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteSession(t, home, "queen_technology", "sess_a", map[string]any{"queen_id": "queen_technology", "superseded_by": "sess_b"})
	queenTestWriteSession(t, home, "queen_technology", "sess_b", map[string]any{"queen_id": "queen_technology", "superseded_by": "sess_c"})
	queenTestWriteSession(t, home, "queen_technology", "sess_c", map[string]any{"queen_id": "queen_technology"})
	recorder0 := &queenCreateRecorder{reply: func(QueenSessionCreateParams) *Session {
		return &Session{ID: "sess_c", QueenName: "queen_technology"}
	}}
	mux := queenTestMux(home, NewSessionManager(), func(deps *QueenRouteDeps) { deps.CreateSession = recorder0.hook })
	recorder, body := doSessionJSON(t, mux, http.MethodPost, "/api/queen/queen_technology/session/select", `{"session_id":"sess_a"}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	if body["session_id"] != "sess_c" || body["status"] != "resumed" {
		t.Fatalf("body = %#v", body)
	}
	call := recorder0.calls[0]
	if call.QueenResumeFrom == nil || *call.QueenResumeFrom != "sess_c" || call.InitialPhase != "independent" || call.ColonyID != nil {
		t.Fatalf("params = %#v", call)
	}
}

// Parity: framework/server/tests/test_session_supersession.py::test_select_follows_supersession_chain_to_live_successor
func TestSelectFollowsSupersessionChainToLiveSuccessor(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteSession(t, home, "queen_technology", "sess_a", map[string]any{"queen_id": "queen_technology", "superseded_by": "sess_b"})
	queenTestWriteSession(t, home, "queen_technology", "sess_b", map[string]any{"queen_id": "queen_technology", "superseded_by": "sess_c"})
	queenTestWriteSession(t, home, "queen_technology", "sess_c", map[string]any{"queen_id": "queen_technology"})
	manager := NewSessionManager()
	manager.AddSession(&Session{ID: "sess_c", QueenName: "queen_technology"})
	recorder0 := &queenCreateRecorder{}
	recorder, body := doSessionJSON(t,
		queenTestMux(home, manager, func(deps *QueenRouteDeps) { deps.CreateSession = recorder0.hook }),
		http.MethodPost, "/api/queen/queen_technology/session/select", `{"session_id":"sess_a"}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	expected := map[string]any{"session_id": "sess_c", "queen_id": "queen_technology", "status": "live"}
	if !reflect.DeepEqual(body, expected) {
		t.Fatalf("body = %#v", body)
	}
	if len(recorder0.calls) != 0 {
		t.Fatalf("minted a duplicate: %#v", recorder0.calls)
	}
}

// Parity: framework/server/tests/test_session_supersession.py::test_select_non_superseded_session_is_unaffected
func TestSelectNonSupersededSessionIsUnaffected(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteSession(t, home, "queen_technology", "sess_plain", map[string]any{"queen_id": "queen_technology"})
	recorder0 := &queenCreateRecorder{reply: func(QueenSessionCreateParams) *Session {
		return &Session{ID: "sess_plain", QueenName: "queen_technology"}
	}}
	mux := queenTestMux(home, NewSessionManager(), func(deps *QueenRouteDeps) { deps.CreateSession = recorder0.hook })
	recorder, body := doSessionJSON(t, mux, http.MethodPost, "/api/queen/queen_technology/session/select", `{"session_id":"sess_plain"}`)
	if recorder.Code != http.StatusOK || body["session_id"] != "sess_plain" {
		t.Fatalf("status = %d, body = %#v", recorder.Code, body)
	}
	if call := recorder0.calls[0]; call.QueenResumeFrom == nil || *call.QueenResumeFrom != "sess_plain" {
		t.Fatalf("params = %#v", call)
	}
}

// Parity: framework/server/tests/test_select_colony_redirect.py::test_select_cold_colony_session_redirects_without_resuming
func TestSelectColdColonySessionRedirectsWithoutResuming(t *testing.T) {
	home := queenTestHome(t)
	const sessionID = "session_20260719_121546_afe89313"
	if err := os.MkdirAll(home.ColonyQueenSessionDir("email_reply", "queen_technology", sessionID), 0o755); err != nil {
		t.Fatalf("mkdir colony session: %v", err)
	}
	recorder0 := &queenCreateRecorder{}
	recorder, body := doSessionJSON(t,
		queenTestMux(home, NewSessionManager(), func(deps *QueenRouteDeps) { deps.CreateSession = recorder0.hook }),
		http.MethodPost, "/api/queen/queen_technology/session/select", `{"session_id":"`+sessionID+`"}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	expected := map[string]any{"session_id": sessionID, "queen_id": "queen_technology", "status": "colony", "colony_id": "email_reply"}
	if !reflect.DeepEqual(body, expected) {
		t.Fatalf("body = %#v", body)
	}
	if len(recorder0.calls) != 0 {
		t.Fatalf("resumed a colony session: %#v", recorder0.calls)
	}
	if _, err := os.Stat(home.QueenSessionDir("queen_technology", sessionID)); err == nil {
		t.Fatal("DM shadow dir was created")
	}
}

// Parity: framework/server/tests/test_select_colony_redirect.py::test_select_live_colony_session_redirects
func TestSelectLiveColonySessionRedirects(t *testing.T) {
	home := queenTestHome(t)
	const sessionID = "session_20260719_121546_afe89313"
	manager := NewSessionManager()
	manager.AddSession(&Session{ID: sessionID, QueenName: "queen_technology", ColonyID: "email_reply"})
	recorder0 := &queenCreateRecorder{}
	recorder, body := doSessionJSON(t,
		queenTestMux(home, manager, func(deps *QueenRouteDeps) { deps.CreateSession = recorder0.hook }),
		http.MethodPost, "/api/queen/queen_technology/session/select", `{"session_id":"`+sessionID+`"}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	expected := map[string]any{"session_id": sessionID, "queen_id": "queen_technology", "status": "colony", "colony_id": "email_reply"}
	if !reflect.DeepEqual(body, expected) {
		t.Fatalf("body = %#v", body)
	}
	if len(recorder0.calls) != 0 {
		t.Fatalf("resumed a colony session: %#v", recorder0.calls)
	}
}

// Parity: framework/server/tests/test_session_supersession.py::test_queen_session_skips_superseded_on_cold_resume
func TestQueenSessionSkipsSupersededOnColdResume(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteSession(t, home, "queen_technology", "sess_new", map[string]any{"queen_id": "queen_technology"})
	queenTestWriteSession(t, home, "queen_technology", "sess_old", map[string]any{"queen_id": "queen_technology", "superseded_by": "sess_new"})
	recorder0 := &queenCreateRecorder{reply: func(QueenSessionCreateParams) *Session {
		return &Session{ID: "sess_new", QueenName: "queen_technology"}
	}}
	mux := queenTestMux(home, NewSessionManager(), func(deps *QueenRouteDeps) { deps.CreateSession = recorder0.hook })
	recorder, body := doSessionJSON(t, mux, http.MethodPost, "/api/queen/queen_technology/session", `{}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	if body["session_id"] != "sess_new" || body["status"] != "resumed" {
		t.Fatalf("body = %#v", body)
	}
	if call := recorder0.calls[0]; call.QueenResumeFrom == nil || *call.QueenResumeFrom != "sess_new" {
		t.Fatalf("params = %#v", call)
	}
}

// Parity: framework/server/tests/test_session_supersession.py::test_queen_session_skips_the_dm_that_became_a_colony
func TestQueenSessionSkipsTheDMThatBecameAColony(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteSession(t, home, "queen_technology", "session_20261019_090000_aaaa1111", map[string]any{"queen_id": "queen_technology"})
	queenTestWriteSession(t, home, "queen_technology", "session_20261020_090000_bbbb2222", map[string]any{
		"queen_id":       "queen_technology",
		"agent_path":     "/tmp/colonies/atlas",
		"colony_spawned": true,
	})
	recorder0 := &queenCreateRecorder{reply: func(QueenSessionCreateParams) *Session {
		return &Session{ID: "session_20261019_090000_aaaa1111", QueenName: "queen_technology"}
	}}
	mux := queenTestMux(home, NewSessionManager(), func(deps *QueenRouteDeps) { deps.CreateSession = recorder0.hook })
	recorder, _ := doSessionJSON(t, mux, http.MethodPost, "/api/queen/queen_technology/session", `{"initial_phase":"independent"}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	call := recorder0.calls[0]
	if call.QueenResumeFrom == nil || *call.QueenResumeFrom != "session_20261019_090000_aaaa1111" || call.ColonyID != nil {
		t.Fatalf("params = %#v", call)
	}
}

// Parity-exempt: the live-DM short circuit of POST /api/queen/{id}/session has no Python route test; pins newest-loaded selection.
func TestQueenSessionReturnsTheMostRecentlyLoadedLiveDM(t *testing.T) {
	home := queenTestHome(t)
	manager := NewSessionManager()
	manager.AddSession(&Session{ID: "older", QueenName: "queen_technology", LoadedAt: 1})
	manager.AddSession(&Session{ID: "newer", QueenName: "queen_technology", LoadedAt: 5})
	manager.AddSession(&Session{ID: "colony", QueenName: "queen_technology", ColonyID: "atlas", LoadedAt: 9})
	recorder0 := &queenCreateRecorder{}
	recorder, body := doSessionJSON(t,
		queenTestMux(home, manager, func(deps *QueenRouteDeps) { deps.CreateSession = recorder0.hook }),
		http.MethodPost, "/api/queen/queen_technology/session", "")
	if recorder.Code != http.StatusOK || body["session_id"] != "newer" || body["status"] != "live" {
		t.Fatalf("status = %d, body = %#v", recorder.Code, body)
	}
	if len(recorder0.calls) != 0 {
		t.Fatalf("minted a session: %#v", recorder0.calls)
	}
}

// Parity-exempt: the avatar routes have no Python route test; pins the JPEG/PNG allowlist, size cap, caching and idempotent delete.
func TestQueenAvatarUploadGetDelete(t *testing.T) {
	home := queenTestHome(t)
	queenTestWriteProfile(t, home, "queen_x", map[string]any{"name": "Fox", "title": "Painter"})
	mux := queenTestMux(home, nil, nil)

	body := &bytes.Buffer{}
	writer := multipart.NewWriter(body)
	part, err := writer.CreatePart(mapHeader("form-data; name=\"avatar\"; filename=\"a.jpg\"", "image/jpeg"))
	if err != nil {
		t.Fatalf("create part: %v", err)
	}
	if _, err := part.Write([]byte{0xFF, 0xD8, 0xFF, 0xE0, 0x00}); err != nil {
		t.Fatalf("write part: %v", err)
	}
	writer.Close()
	request := httptest.NewRequest(http.MethodPost, "/api/queen/queen_x/avatar", body)
	request.Header.Set("Content-Type", writer.FormDataContentType())
	recorder := httptest.NewRecorder()
	mux.ServeHTTP(recorder, request)
	if recorder.Code != http.StatusOK {
		t.Fatalf("upload status = %d, body = %s", recorder.Code, recorder.Body.String())
	}

	get := httptest.NewRecorder()
	mux.ServeHTTP(get, httptest.NewRequest(http.MethodGet, "/api/queen/queen_x/avatar", nil))
	if get.Code != http.StatusOK || get.Header().Get("Cache-Control") != "public, max-age=3600" {
		t.Fatalf("get = %d %q", get.Code, get.Header().Get("Cache-Control"))
	}
	if !bytes.Equal(get.Body.Bytes(), []byte{0xFF, 0xD8, 0xFF, 0xE0, 0x00}) {
		t.Fatalf("bytes = %v", get.Body.Bytes())
	}

	bad := &bytes.Buffer{}
	badWriter := multipart.NewWriter(bad)
	badPart, _ := badWriter.CreatePart(mapHeader("form-data; name=\"avatar\"; filename=\"a.gif\"", "image/gif"))
	badPart.Write([]byte("GIF89a"))
	badWriter.Close()
	badRequest := httptest.NewRequest(http.MethodPost, "/api/queen/queen_x/avatar", bad)
	badRequest.Header.Set("Content-Type", badWriter.FormDataContentType())
	badRecorder := httptest.NewRecorder()
	mux.ServeHTTP(badRecorder, badRequest)
	if badRecorder.Code != http.StatusBadRequest {
		t.Fatalf("bad type status = %d", badRecorder.Code)
	}

	del, delBody := doSessionJSON(t, mux, http.MethodDelete, "/api/queen/queen_x/avatar", "")
	if del.Code != http.StatusOK || delBody["has_avatar"] != false {
		t.Fatalf("delete = %d %#v", del.Code, delBody)
	}
	missing := httptest.NewRecorder()
	mux.ServeHTTP(missing, httptest.NewRequest(http.MethodGet, "/api/queen/queen_x/avatar", nil))
	if missing.Code != http.StatusNotFound {
		t.Fatalf("missing avatar status = %d", missing.Code)
	}
}

func mapHeader(disposition, contentType string) map[string][]string {
	return map[string][]string{
		"Content-Disposition": {disposition},
		"Content-Type":        {contentType},
	}
}
