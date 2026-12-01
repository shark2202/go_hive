package server

import (
	"encoding/json"
	"net/http"
	"testing"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/triggers"
)

// statsProbeEventTypes seeds the event bus so colony merge tests can assert the
// events_by_type counters survive the overlay.
var statsProbeEventTypes = []string{
	"client_input_committed",
	"client_input_received",
	"client_input_requested",
	"client_output_delta",
	"client_reasoning",
	"context_usage_updated",
	"llm_reasoning_delta",
	"llm_turn_complete",
	"loop_state_changed",
	"node_loop_iteration",
	"node_loop_started",
	"session_snapshot",
	"session_title_updated",
	"worker_completed",
	"worker_started",
}

func seedStatsEventBus(session *Session) {
	bus := eventbus.NewEventBus()
	for _, name := range statsProbeEventTypes {
		bus.Publish(eventbus.NewAgentEvent(eventbus.EventType(name), session.ID))
	}
	bus.Subscribe([]eventbus.EventType{eventbus.EventType(statsProbeEventTypes[0])}, func(*eventbus.AgentEvent) {})
	session.EventBus = bus
}

// Parity: framework/server/tests/test_api.py::TestSessionCRUD::test_session_stats
//
// Python's handler calls session.colony.get_stats(). Every live session has a
// session-scoped ColonyRuntime because _start_queen constructs and assigns one
// even for a queen-only DM, so the "no colony → {}" branch is not what a live
// queen-only session observes. Go has no colony host for that session shape,
// so the handler renders the same field set from the session itself.
func TestSessionStatsQueenOnlyWithoutColonyReturnsBaseline(t *testing.T) {
	session := makeTestSession("queen_only")
	session.ColonyID = ""
	seedStatsEventBus(session)
	// Available triggers live on the Session, not in ColonyRuntime._triggers;
	// upstream's get_stats reports len(self._triggers) == 0.
	session.PutTrigger(triggers.TriggerDefinition{ID: "daily", TriggerType: "timer"})
	session.PutTrigger(triggers.TriggerDefinition{ID: "hook", TriggerType: "webhook"})
	app := newAppWithSession(t, session)

	status, body, _ := getJSON(t, app, "/api/sessions/queen_only/stats")
	if status != 200 {
		t.Fatalf("status = %d, want 200", status)
	}
	if len(body) == 0 {
		t.Fatalf("queen-only stats = %#v, want the colony runtime field set", body)
	}
	if len(body) != 7 {
		t.Fatalf("queen-only stats has %d keys, want Python's 7: %#v", len(body), body)
	}
	if body["colony_id"] != "queen_only" {
		t.Fatalf("colony_id = %#v, want the session id", body["colony_id"])
	}
	if body["running"] != false || body["active_workers"] != float64(0) ||
		body["total_workers"] != float64(0) || body["triggers"] != float64(0) {
		t.Fatalf("baseline counters = %#v", body)
	}
	eventBus, ok := body["event_bus"].(map[string]any)
	if !ok || eventBus["total_events"] != float64(len(statsProbeEventTypes)) ||
		eventBus["subscriptions"] != float64(1) {
		t.Fatalf("event_bus = %#v", body["event_bus"])
	}
	if _, ok := eventBus["events_by_type"].(map[string]any); !ok {
		t.Fatalf("event_bus.events_by_type = %#v, want an object", eventBus["events_by_type"])
	}
	budget, ok := body["adaptive_tool_budget"].(map[string]any)
	if !ok {
		t.Fatalf("adaptive_tool_budget = %#v, want an object", body["adaptive_tool_budget"])
	}
	for _, key := range []string{"enabled", "nominal", "samples"} {
		if _, present := budget[key]; !present {
			t.Fatalf("adaptive_tool_budget.%s missing: %#v", key, budget)
		}
	}
}

// Parity: framework/server/tests/test_api.py::TestSessionCRUD::test_session_stats
func TestSessionStatsQueenOnlyRunningWithChat(t *testing.T) {
	session := makeTestSession("chatty")
	session.ColonyID = ""
	session.Chat, _ = newTestChatRuntime(t, t.TempDir())
	app := newAppWithSession(t, session)

	status, body, _ := getJSON(t, app, "/api/sessions/chatty/stats")
	if status != 200 {
		t.Fatalf("status = %d, want 200", status)
	}
	if len(body) == 0 {
		t.Fatalf("queen-only stats = %#v, want the colony runtime field set", body)
	}
	if body["running"] != true {
		t.Fatalf("running = %#v, want true while the chat runtime is attached", body["running"])
	}
	if body["colony_id"] != "chatty" {
		t.Fatalf("colony_id = %#v, want the session id", body["colony_id"])
	}
}

// Regression: the api parity harness flow — POST /api/sessions (no colony),
// POST /api/sessions/{id}/chat, then GET /api/sessions/{id}/stats. Python has a
// session-scoped ColonyRuntime by then, so stats carries the full field set;
// Go must answer the same non-empty payload for its colony-less queen session.
// Parity: core/framework/server/routes_sessions.py::handle_session_stats
func TestSessionStatsQueenOnlyAfterCreateAndChat(t *testing.T) {
	root := t.TempDir()
	manager := NewSessionManager()
	var runtime *ChatRuntime
	var sessionID string
	server := newChatTestServer(t, manager, func(params CreateSessionParams) (*Session, error) {
		id := "session_20260101_000000_stats01"
		if params.SessionID != nil && *params.SessionID != "" {
			id = *params.SessionID
		}
		created, _ := newTestChatRuntime(t, root)
		runtime = created
		session := NewSession(id, eventbus.NewEventBus())
		session.LoadedAt = float64(time.Now().UnixNano()) / 1e9
		session.Chat = created
		// Queen-only create: the production hook leaves the colony host nil.
		session.Colony = nil
		manager.AddSession(session)
		sessionID = id
		return session, nil
	})

	if status := postCreateSession(t, server.URL, map[string]any{}); status != http.StatusCreated {
		t.Fatalf("POST /api/sessions status = %d, want 201", status)
	}
	status, body := postChat(t, server.URL, sessionID, map[string]any{"message": "Reply with exactly: PARITY_OK"})
	if status != http.StatusOK || body["delivered"] != true {
		t.Fatalf("POST chat status = %d body = %#v, want delivered", status, body)
	}
	waitForAssistantParts(t, runtime, 1)

	response, err := http.Get(server.URL + "/api/sessions/" + sessionID + "/stats")
	if err != nil {
		t.Fatalf("GET stats: %v", err)
	}
	defer response.Body.Close()
	stats := map[string]any{}
	if err := json.NewDecoder(response.Body).Decode(&stats); err != nil {
		t.Fatalf("decode stats: %v", err)
	}
	if response.StatusCode != http.StatusOK {
		t.Fatalf("GET stats status = %d, want 200", response.StatusCode)
	}
	if len(stats) == 0 {
		t.Fatalf("stats after create+chat = %#v, want a non-empty payload", stats)
	}
	if len(stats) != 7 {
		t.Fatalf("stats has %d keys, want Python's 7: %#v", len(stats), stats)
	}
	for _, key := range []string{
		"running", "colony_id", "active_workers", "total_workers",
		"triggers", "event_bus", "adaptive_tool_budget",
	} {
		if _, present := stats[key]; !present {
			t.Fatalf("stats missing %q: %#v", key, stats)
		}
	}
	if stats["running"] != true {
		t.Fatalf("running = %#v, want true", stats["running"])
	}
	if stats["colony_id"] != sessionID {
		t.Fatalf("colony_id = %#v, want %q", stats["colony_id"], sessionID)
	}
}

// Parity: framework/host/colony_runtime.py::ColonyRuntime.get_stats
func TestSessionStatsColonyMergeKeepsSchema(t *testing.T) {
	session := makeTestSession("test_agent")
	seedStatsEventBus(session)
	session.Colony = &fakeColony{streamID: "colony_a", stats: map[string]any{
		"running":        true,
		"active_workers": 3,
		"total_workers":  5,
		"triggers":       4,
		"executions":     2,
		// A partial nested block: the merge must not drop the keys the colony
		// omitted (subscriptions / events_by_type).
		"event_bus": map[string]any{"total_events": 99},
	}}
	app := newAppWithSession(t, session)

	status, body, _ := getJSON(t, app, "/api/sessions/test_agent/stats")
	if status != 200 {
		t.Fatalf("status = %d, want 200", status)
	}

	if body["running"] != true || body["active_workers"] != float64(3) ||
		body["total_workers"] != float64(5) || body["triggers"] != float64(4) {
		t.Fatalf("colony values did not win: %#v", body)
	}
	if body["executions"] != float64(2) {
		t.Fatalf("extra colony key dropped: executions = %#v", body["executions"])
	}

	eventBus, ok := body["event_bus"].(map[string]any)
	if !ok {
		t.Fatalf("event_bus = %#v, want an object", body["event_bus"])
	}
	if eventBus["total_events"] != float64(99) {
		t.Fatalf("colony total_events did not win: %#v", eventBus["total_events"])
	}
	if eventBus["subscriptions"] != float64(1) {
		t.Fatalf("subscriptions lost in merge: %#v", eventBus["subscriptions"])
	}
	if byType, ok := eventBus["events_by_type"].(map[string]any); !ok || len(byType) != len(statsProbeEventTypes) {
		t.Fatalf("events_by_type lost in merge: %#v", eventBus["events_by_type"])
	}

	budget, ok := body["adaptive_tool_budget"].(map[string]any)
	if !ok {
		t.Fatalf("adaptive_tool_budget = %#v, want an object", body["adaptive_tool_budget"])
	}
	for _, key := range []string{"enabled", "nominal", "samples"} {
		if _, present := budget[key]; !present {
			t.Fatalf("adaptive_tool_budget.%s lost in merge: %#v", key, budget)
		}
	}
	if body["colony_id"] != "test_agent" {
		t.Fatalf("colony_id = %#v, want the session ColonyID", body["colony_id"])
	}
}

// Parity: framework/server/tests/test_api.py::TestSessionCRUD::test_session_stats
func TestSessionStatsUnknownSession(t *testing.T) {
	app := newEmptyAppWithHome(t)

	status, body, _ := getJSON(t, app, "/api/sessions/nonexistent/stats")
	if status != 404 {
		t.Fatalf("status = %d, want 404", status)
	}
	if body["error"] != "Session 'nonexistent' not found" {
		t.Fatalf("error = %#v", body["error"])
	}
}
