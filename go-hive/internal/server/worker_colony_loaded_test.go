package server

// Parity: framework/server/session_manager.py::_emit_colony_loaded
// Parity: framework/server/session_manager.py::SessionManager.load_colony
//
// A successful POST /api/sessions/{id}/colony binds the colony and announces
// WORKER_COLONY_LOADED on the session bus so the frontend flips into colony
// mode. A failed load must not announce anything.

import (
	"net/http"
	"path/filepath"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
)

func subscribeWorkerColonyLoaded(t *testing.T, bus *eventbus.EventBus) chan *eventbus.AgentEvent {
	t.Helper()
	events := make(chan *eventbus.AgentEvent, 4)
	subscriptionID := bus.Subscribe([]eventbus.EventType{eventbus.EventWorkerColonyLoaded}, func(event *eventbus.AgentEvent) {
		events <- event
	})
	t.Cleanup(func() { bus.Unsubscribe(subscriptionID) })
	return events
}

// Parity: framework/server/session_manager.py::_emit_colony_loaded
func TestLoadColonyPublishesWorkerColonyLoaded(t *testing.T) {
	home := colonyTestHome(t)
	writeColonyMetadata(t, home, "acme")
	bus := eventbus.NewEventBus()
	loaded := NewSession("s1", bus)
	loaded.ColonyID = "acme"
	loaded.WorkerPath = filepath.Join(home.ColoniesDir(), "acme")
	events := subscribeWorkerColonyLoaded(t, bus)
	mux := sessionRoutesMux(SessionRouteDeps{Home: home, Colony: &fakeColonyLifecycle{loadSession: loaded}})

	recorder, body := doSessionJSON(t, mux, http.MethodPost, "/api/sessions/s1/colony", `{"colony_id": "acme"}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %#v", recorder.Code, body)
	}

	event := <-events
	if event.Type != eventbus.EventWorkerColonyLoaded {
		t.Fatalf("type = %q, want %q", event.Type, eventbus.EventWorkerColonyLoaded)
	}
	if event.StreamID != "queen" {
		t.Fatalf("stream = %q, want queen", event.StreamID)
	}
	want := map[string]any{
		"colony_id":  "acme",
		"agent_path": filepath.Join(home.ColoniesDir(), "acme"),
		"goal":       "",
		"node_count": 0,
	}
	if len(event.Data) != len(want) {
		t.Fatalf("data = %#v, want %#v", event.Data, want)
	}
	for key, value := range want {
		if event.Data[key] != value {
			t.Fatalf("data[%q] = %#v, want %#v (data %#v)", key, event.Data[key], value, event.Data)
		}
	}
	select {
	case extra := <-events:
		t.Fatalf("duplicate WORKER_COLONY_LOADED: %#v", extra.Data)
	default:
	}
}

// Parity: framework/server/session_manager.py::SessionManager.load_colony
// (the emit sits after the bind; a rejected load returns before it).
func TestLoadColonyFailurePublishesNoWorkerColonyLoaded(t *testing.T) {
	home := colonyTestHome(t)
	writeColonyMetadata(t, home, "acme")
	bus := eventbus.NewEventBus()
	events := subscribeWorkerColonyLoaded(t, bus)
	lifecycle := &fakeColonyLifecycle{loadErr: &ColonyLoadConflictError{Message: "Session 's1' already has colony 'acme'"}}
	mux := sessionRoutesMux(SessionRouteDeps{Home: home, Colony: lifecycle})

	recorder, body := doSessionJSON(t, mux, http.MethodPost, "/api/sessions/s1/colony", `{"colony_id": "acme"}`)
	if recorder.Code != http.StatusConflict {
		t.Fatalf("status = %d, body = %#v", recorder.Code, body)
	}
	select {
	case event := <-events:
		t.Fatalf("failed load published WORKER_COLONY_LOADED: %#v", event.Data)
	default:
	}
}
