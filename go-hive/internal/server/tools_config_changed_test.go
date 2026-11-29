package server

// Parity: framework/server/routes_queen_tools.py::_publish_tools_config_changed
// Parity: framework/server/routes_colony_tools.py::handle_patch_tools
// (TOOLS_CONFIG_CHANGED broadcast)
//
// The Tool Library saves an allowlist through PATCH (or resets it through
// DELETE on the queen routes). Both paths must broadcast TOOLS_CONFIG_CHANGED
// once on the process-global bus so other windows viewing the same scope
// refetch; a rejected save must stay silent.

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
)

// subscribeGlobalToolsConfigChanged listens on the process-global bus, the bus
// publish_global writes to upstream. Events are delivered synchronously by
// Publish, so a request that returned has already enqueued its event.
func subscribeGlobalToolsConfigChanged(t *testing.T) chan *eventbus.AgentEvent {
	t.Helper()
	bus := eventbus.GetGlobalEventBus()
	events := make(chan *eventbus.AgentEvent, 16)
	subscriptionID := bus.Subscribe([]eventbus.EventType{eventbus.EventToolsConfigChanged}, func(event *eventbus.AgentEvent) {
		events <- event
	})
	t.Cleanup(func() { bus.Unsubscribe(subscriptionID) })
	return events
}

func assertToolsConfigChanged(t *testing.T, events chan *eventbus.AgentEvent, scope, scopeID, action string) {
	t.Helper()
	event := <-events
	if event == nil {
		t.Fatal("no TOOLS_CONFIG_CHANGED event published")
	}
	if event.Type != eventbus.EventToolsConfigChanged {
		t.Fatalf("type = %q, want %q", event.Type, eventbus.EventToolsConfigChanged)
	}
	if event.StreamID != "global" {
		t.Fatalf("stream = %q, want global", event.StreamID)
	}
	if event.Data["scope"] != scope || event.Data["scope_id"] != scopeID || event.Data["action"] != action {
		t.Fatalf("data = %#v, want scope=%q scope_id=%q action=%q", event.Data, scope, scopeID, action)
	}
	select {
	case extra := <-events:
		t.Fatalf("duplicate TOOLS_CONFIG_CHANGED: %#v", extra.Data)
	default:
	}
}

func expectNoToolsConfigChanged(t *testing.T, events chan *eventbus.AgentEvent) {
	t.Helper()
	select {
	case event := <-events:
		t.Fatalf("unexpected TOOLS_CONFIG_CHANGED on rejected request: %#v", event.Data)
	default:
	}
}

// Parity: framework/server/routes_queen_tools.py::handle_patch_tools
func TestQueenToolsPatchPublishesToolsConfigChanged(t *testing.T) {
	home := queenTestHome(t)
	queenToolTestProfile(t, home, "queen_technology", "Alexandra", "Head of Technology")
	events := subscribeGlobalToolsConfigChanged(t)
	mux := queenToolTestMux(home, nil, func(deps *QueenToolRouteDeps) {
		deps.PublishToolsConfigChanged = publishToolsConfigChanged
	})

	recorder, body := doSessionJSON(t, mux, http.MethodPatch, "/api/queen/queen_technology/tools", `{"enabled_mcp_tools":null}`)
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	if body["queen_id"] != "queen_technology" {
		t.Fatalf("snapshot = %#v", body)
	}
	assertToolsConfigChanged(t, events, "queen", "queen_technology", "update")
}

// Parity: framework/server/routes_queen_tools.py::handle_delete_tools
// (DELETE resets to the role default and broadcasts action="reset").
func TestQueenToolsDeletePublishesToolsConfigChangedReset(t *testing.T) {
	home := queenTestHome(t)
	queenToolTestProfile(t, home, "queen_technology", "Alexandra", "Head of Technology")
	events := subscribeGlobalToolsConfigChanged(t)
	mux := queenToolTestMux(home, nil, func(deps *QueenToolRouteDeps) {
		deps.PublishToolsConfigChanged = publishToolsConfigChanged
	})

	recorder, _ := doSessionJSON(t, mux, http.MethodDelete, "/api/queen/queen_technology/tools", "")
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	assertToolsConfigChanged(t, events, "queen", "queen_technology", "reset")
}

// Parity: framework/server/routes_queen_tools.py::handle_patch_tools
// (a validation failure returns before the broadcast).
func TestQueenToolsRejectedPatchPublishesNoEvent(t *testing.T) {
	home := queenTestHome(t)
	queenToolTestProfile(t, home, "queen_technology", "Alexandra", "Head of Technology")
	events := subscribeGlobalToolsConfigChanged(t)
	mux := queenToolTestMux(home, nil, func(deps *QueenToolRouteDeps) {
		deps.MCPCatalog = queenToolCatalog(catalogWith("read_file"))
		deps.PublishToolsConfigChanged = publishToolsConfigChanged
	})

	recorder, body := doSessionJSON(t, mux, http.MethodPatch, "/api/queen/queen_technology/tools", `{"enabled_mcp_tools":["not_a_known_tool"]}`)
	if recorder.Code != http.StatusBadRequest {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	if unknown, _ := body["unknown"].([]any); len(unknown) != 1 {
		t.Fatalf("unknown = %#v", body["unknown"])
	}
	expectNoToolsConfigChanged(t, events)
}

// Parity: framework/server/routes_colony_tools.py::handle_patch_tools
func TestColonyToolsPatchPublishesToolsConfigChanged(t *testing.T) {
	deps, home := colonyToolsDeps(t)
	seedToolColony(t, home, "my_colony", map[string]any{"colony_id": "my_colony", "queen_name": "queen_technology"})
	deps.MCPCatalog = func() map[string][]map[string]any { return catalogWith("read_file", "write_file") }
	deps.PublishToolsConfigChanged = publishToolsConfigChanged
	events := subscribeGlobalToolsConfigChanged(t)

	recorder, body := serveColonyRequest(colonyToolsMux(deps), colonyRequest(t, http.MethodPatch, "/api/colony/my_colony/tools", map[string]any{"enabled_mcp_tools": []string{"read_file"}}))
	if recorder.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	if refreshed, _ := body["refreshed_runtimes"].(float64); refreshed != 0 {
		t.Fatalf("refreshed_runtimes = %#v, want 0", body["refreshed_runtimes"])
	}
	assertToolsConfigChanged(t, events, "colony", "my_colony", "update")
}

// Parity: framework/server/routes_colony_tools.py::handle_patch_tools
// (unknown tool names return 400 before persistence, so no broadcast).
func TestColonyToolsRejectedPatchPublishesNoEvent(t *testing.T) {
	deps, home := colonyToolsDeps(t)
	seedToolColony(t, home, "my_colony", map[string]any{"colony_id": "my_colony"})
	deps.MCPCatalog = func() map[string][]map[string]any { return catalogWith("read_file") }
	deps.PublishToolsConfigChanged = publishToolsConfigChanged
	events := subscribeGlobalToolsConfigChanged(t)

	recorder, _ := serveColonyRequest(colonyToolsMux(deps), colonyRequest(t, http.MethodPatch, "/api/colony/my_colony/tools", map[string]any{"enabled_mcp_tools": []string{"not_a_known_tool"}}))
	if recorder.Code != http.StatusBadRequest {
		t.Fatalf("status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	expectNoToolsConfigChanged(t, events)
}

// Parity-exempt: assembly guard. The routes are inert unless app.go hands them
// the global-bus publisher, so exercise both scopes through the wired App.
func TestNewAppWiresToolsConfigChangedBroadcast(t *testing.T) {
	home := hivehome.Home{Root: t.TempDir()}
	queenTestWriteProfile(t, home, "queen_technology", map[string]any{"name": "Alexandra", "title": "Head of Technology"})
	seedToolColony(t, home, "acme", map[string]any{"colony_id": "acme"})
	app := newAppForTest(t, AppDeps{Home: home})
	events := subscribeGlobalToolsConfigChanged(t)

	recorder := httptest.NewRecorder()
	request := httptest.NewRequest(http.MethodPatch, "/api/colony/acme/tools", strings.NewReader(`{"enabled_mcp_tools":null}`))
	request.Header.Set("Content-Type", "application/json")
	app.ServeHTTP(recorder, request)
	if recorder.Code != http.StatusOK {
		t.Fatalf("colony patch status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	assertToolsConfigChanged(t, events, "colony", "acme", "update")

	recorder = httptest.NewRecorder()
	request = httptest.NewRequest(http.MethodPatch, "/api/queen/queen_technology/tools", strings.NewReader(`{"enabled_mcp_tools":null}`))
	request.Header.Set("Content-Type", "application/json")
	app.ServeHTTP(recorder, request)
	if recorder.Code != http.StatusOK {
		t.Fatalf("queen patch status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	assertToolsConfigChanged(t, events, "queen", "queen_technology", "update")
}
