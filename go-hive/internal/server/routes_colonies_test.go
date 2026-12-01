package server

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
)

func colonyWithMetadata(t *testing.T, home hivehome.Home, name string) {
	t.Helper()
	dir := filepath.Join(home.ColoniesDir(), name)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatal(err)
	}
	data, _ := json.Marshal(map[string]any{"colony_id": name, "queen_name": "queen_technology"})
	if err := os.WriteFile(filepath.Join(dir, "metadata.json"), data, 0o644); err != nil {
		t.Fatal(err)
	}
}

type fakeProfileColony struct {
	bound map[string][]string
}

func (f *fakeProfileColony) StreamID() string { return "colony:acme" }

func (f *fakeProfileColony) SubscribeToEvents([]eventbus.EventType, eventbus.EventHandler, ...eventbus.SubscribeOption) (string, error) {
	return "", nil
}

func (f *fakeProfileColony) InjectInput(string, string) error { return nil }

func (f *fakeProfileColony) BoundWorkersForProfile(profile string) []string {
	return f.bound[profile]
}

// Parity-exempt: 上游 worker_profiles 路由无 Python 测试；此用例钉住默认档、增删改与 404。
func TestWorkerProfilesRoundTrip(t *testing.T) {
	deps, home := colonyTestDeps(t)
	colonyWithMetadata(t, home, "acme")
	mux := colonyMux(deps)

	listRecorder, listBody := serveColonyRequest(mux, httptest.NewRequest(http.MethodGet, "/api/colonies/acme/worker_profiles", nil))
	if listRecorder.Code != http.StatusOK {
		t.Fatalf("list = %d", listRecorder.Code)
	}
	profiles, _ := listBody["worker_profiles"].([]any)
	if len(profiles) != 1 || profiles[0].(map[string]any)["name"] != "default" {
		t.Fatalf("default profiles = %v", profiles)
	}

	upsertRecorder, upsertBody := serveColonyRequest(mux, colonyRequest(t, http.MethodPost, "/api/colonies/acme/worker_profiles", map[string]any{
		"name":             "slack_work",
		"task":             "handle slack",
		"integrations":     map[string]any{"slack": "work"},
		"concurrency_hint": 2,
	}))
	if upsertRecorder.Code != http.StatusCreated {
		t.Fatalf("upsert = %d, body %s", upsertRecorder.Code, upsertRecorder.Body.String())
	}
	upserted, _ := upsertBody["worker_profiles"].([]any)
	if len(upserted) != 2 {
		t.Fatalf("profiles after upsert = %v", upserted)
	}
	meta, _ := readJSONObject(filepath.Join(home.ColoniesDir(), "acme", "metadata.json"))
	if !strings.Contains(string(mustJSON(t, meta["worker_profiles"])), "slack_work") {
		t.Fatalf("metadata worker_profiles = %v", meta["worker_profiles"])
	}

	updateRecorder, updateBody := serveColonyRequest(mux, colonyRequest(t, http.MethodPost, "/api/colonies/acme/worker_profiles", map[string]any{"name": "slack_work", "task": "updated"}))
	if updateRecorder.Code != http.StatusCreated {
		t.Fatalf("update = %d", updateRecorder.Code)
	}
	updated, _ := updateBody["worker_profiles"].([]any)
	if len(updated) != 2 {
		t.Fatalf("upsert duplicated profile: %v", updated)
	}
	if updated[1].(map[string]any)["task"] != "updated" {
		t.Fatalf("task not updated: %v", updated[1])
	}

	invalidRecorder, _ := serveColonyRequest(mux, colonyRequest(t, http.MethodPost, "/api/colonies/acme/worker_profiles", map[string]any{"name": "Bad Name"}))
	if invalidRecorder.Code != http.StatusBadRequest {
		t.Fatalf("invalid name = %d", invalidRecorder.Code)
	}
	nonObjectRecorder, nonObjectBody := serveColonyRequest(mux, colonyRequest(t, http.MethodPost, "/api/colonies/acme/worker_profiles", []int{1}))
	if nonObjectRecorder.Code != http.StatusBadRequest || nonObjectBody["error"] != "body must be a JSON object" {
		t.Fatalf("non-object = %d %v", nonObjectRecorder.Code, nonObjectBody)
	}

	defaultDelete, defaultBody := serveColonyRequest(mux, httptest.NewRequest(http.MethodDelete, "/api/colonies/acme/worker_profiles/default", nil))
	if defaultDelete.Code != http.StatusBadRequest || defaultBody["error"] != "cannot delete the default worker profile" {
		t.Fatalf("default delete = %d %v", defaultDelete.Code, defaultBody)
	}
	deleteRecorder, deleteBody := serveColonyRequest(mux, httptest.NewRequest(http.MethodDelete, "/api/colonies/acme/worker_profiles/slack_work", nil))
	if deleteRecorder.Code != http.StatusOK || deleteBody["deleted"] != true {
		t.Fatalf("delete = %d %v", deleteRecorder.Code, deleteBody)
	}
	missingRecorder, _ := serveColonyRequest(mux, httptest.NewRequest(http.MethodDelete, "/api/colonies/acme/worker_profiles/nope", nil))
	if missingRecorder.Code != http.StatusNotFound {
		t.Fatalf("missing delete = %d", missingRecorder.Code)
	}
	unknownColony, _ := serveColonyRequest(mux, httptest.NewRequest(http.MethodGet, "/api/colonies/ghost/worker_profiles", nil))
	if unknownColony.Code != http.StatusNotFound {
		t.Fatalf("unknown colony = %d", unknownColony.Code)
	}
}

func mustJSON(t *testing.T, value any) []byte {
	t.Helper()
	data, err := json.Marshal(value)
	if err != nil {
		t.Fatalf("marshal: %v", err)
	}
	return data
}

// Parity-exempt: Go 侧装配冒烟；确认三组路由可注册到同一 mux 且互不冲突。
func TestColonyRouteFamiliesCoexistOnOneMux(t *testing.T) {
	mux := http.NewServeMux()
	deps, home := colonyTestDeps(t)
	RegisterColonyRoutes(mux, deps)
	RegisterColonyToolRoutes(mux, ColonyToolsDeps{Home: home})
	RegisterExecutionRoutes(mux, ExecutionRouteDeps{Home: home, Manager: NewSessionManager()})

	probes := []struct {
		method string
		target string
		want   int
	}{
		{http.MethodGet, "/api/colonies/tools-index", http.StatusOK},
		{http.MethodGet, "/api/colony/ghost/tools", http.StatusNotFound},
		{http.MethodPost, "/api/sessions/sid-1/presence", http.StatusNotFound},
		{http.MethodPost, "/api/colonies/ghost/rename", http.StatusBadRequest},
		{http.MethodDelete, "/api/colonies/ghost", http.StatusOK},
	}
	for _, probe := range probes {
		recorder, _ := serveColonyRequest(mux, httptest.NewRequest(probe.method, probe.target, strings.NewReader("{}")))
		if recorder.Code != probe.want {
			t.Fatalf("%s %s = %d, want %d", probe.method, probe.target, recorder.Code, probe.want)
		}
	}
}

// Parity-exempt: 上游 worker_profiles 路由无 Python 测试；此用例钉住绑定中的 worker 拒绝删除。
func TestWorkerProfileDeleteBoundWorkerConflict(t *testing.T) {
	deps, home := colonyTestDeps(t)
	colonyWithMetadata(t, home, "acme")
	profileStore := []WorkerProfile{{Name: defaultWorkerProfileName}, {Name: "slack_work"}}
	if _, err := saveWorkerProfiles(home, "acme", profileStore); err != nil {
		t.Fatal(err)
	}
	manager := NewSessionManager()
	manager.AddSession(&Session{ID: "s1", ColonyID: "acme", Colony: &fakeProfileColony{bound: map[string][]string{"slack_work": {"worker-1"}}}})
	deps.Manager = manager
	recorder, body := serveColonyRequest(colonyMux(deps), httptest.NewRequest(http.MethodDelete, "/api/colonies/acme/worker_profiles/slack_work", nil))
	if recorder.Code != http.StatusConflict {
		t.Fatalf("status = %d, want 409", recorder.Code)
	}
	bound, _ := body["bound_workers"].([]any)
	if len(bound) != 1 || bound[0] != "worker-1" {
		t.Fatalf("bound_workers = %v", body)
	}
}
