package server

// Public session SSE projection: the Go chat runtime publishes per-turn
// execution / node-loop envelopes on the internal bus, but upstream's
// persistent queen loop does not. The public feed (live and replay) hides those
// four frames while leaving worker / mirrored colony lifecycle events and the
// session-start node_loop_started visible.
//
// Parity: framework/agent_loop/agent_loop.py::execute
// (one _publish_loop_started per persistent queen loop, no per-turn execution
// envelope; execution_started/completed come from execution_manager)

import (
	"bufio"
	"context"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
)

func newProjectionSession(t *testing.T, sessionID string) (*Session, *ChatRuntime, *eventbus.EventBus, *chatEventRecorder, *App) {
	t.Helper()
	home := hivehome.Home{Root: t.TempDir()}
	sessionDir := filepath.Join(home.QueensDir(), "default", "sessions", sessionID)
	if err := os.MkdirAll(sessionDir, 0o755); err != nil {
		t.Fatalf("mkdir session dir: %v", err)
	}
	bus := eventbus.NewEventBus()
	runtime, err := NewChatRuntime(ChatRuntimeDeps{
		LLM:       &scriptedChatLLM{},
		Root:      sessionDir,
		Bus:       bus,
		SessionID: sessionID,
	})
	if err != nil {
		t.Fatalf("NewChatRuntime: %v", err)
	}
	t.Cleanup(func() { _ = runtime.Close() })

	session := NewSession(sessionID, bus)
	session.Chat = runtime
	manager := NewSessionManager()
	manager.AddSession(session)

	app := NewApp(AppDeps{
		Manager:      manager,
		LiveSessions: manager.ListSessions,
		Home:         home,
	})
	return session, runtime, bus, recordChatEvents(bus), app
}

func openProjectionStream(t *testing.T, app *App, sessionID, types string) (*http.Response, *bufio.Reader) {
	t.Helper()
	server := httptest.NewServer(app.Handler())
	t.Cleanup(server.Close)
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	t.Cleanup(cancel)
	request, err := http.NewRequestWithContext(ctx, http.MethodGet,
		server.URL+"/api/sessions/"+sessionID+"/events?types="+types, nil)
	if err != nil {
		t.Fatalf("build events request: %v", err)
	}
	response, err := http.DefaultClient.Do(request)
	if err != nil {
		t.Fatalf("GET events stream: %v", err)
	}
	t.Cleanup(func() { response.Body.Close() })
	if response.StatusCode != http.StatusOK {
		t.Fatalf("events stream status = %d, want 200", response.StatusCode)
	}
	return response, bufio.NewReader(response.Body)
}

func expectProjectionSnapshot(t *testing.T, reader *bufio.Reader) {
	t.Helper()
	frame := readSessionEventFrame(t, reader)
	if frame["type"] != "session_snapshot" {
		t.Fatalf("first SSE frame type = %#v, want session_snapshot", frame["type"])
	}
}

func assertInternalTurnLifecycle(t *testing.T, recorder *chatEventRecorder) {
	t.Helper()
	for _, want := range []eventbus.EventType{
		eventbus.EventExecutionStarted,
		eventbus.EventExecutionCompleted,
		eventbus.EventNodeLoopStarted,
		eventbus.EventNodeLoopCompleted,
	} {
		if got := recorder.ofType(want); len(got) == 0 {
			t.Fatalf("internal bus lost %s; frames: %v", want, recorder.types())
		}
	}
}

// TestSessionEventsReplayHidesGoOnlyTurnLifecycle proves a reconnect does not
// replay the Go-only per-turn envelopes even when the client explicitly asks
// for their types. The internal bus (and therefore events.jsonl) still carries
// them; the visible delta and park boundary replay unchanged.
// Parity: framework/server/routes_events.py::handle_events (public replay
// projection; upstream does not replay per-turn execution/node-loop envelopes)
func TestSessionEventsReplayHidesGoOnlyTurnLifecycle(t *testing.T) {
	sessionID := "session_20260101_000000_projrepl"
	session, runtime, _, recorder, app := newProjectionSession(t, sessionID)

	if err := runtime.Deliver("first turn"); err != nil {
		t.Fatalf("Deliver: %v", err)
	}
	waitForChatEvents(t, recorder, eventbus.EventExecutionCompleted, 1)
	assertInternalTurnLifecycle(t, recorder)

	response, reader := openProjectionStream(t, app, session.ID,
		"execution_started,execution_completed,node_loop_started,node_loop_completed,client_output_delta,client_input_requested")
	defer response.Body.Close()
	expectProjectionSnapshot(t, reader)

	for _, want := range []string{"client_output_delta", "client_input_requested"} {
		frame := readSessionEventFrame(t, reader)
		if frame["type"] != want {
			t.Fatalf("replay frame type = %#v, want %s", frame["type"], want)
		}
	}
}

// TestSessionEventsLiveFeedHidesGoOnlyTurnLifecycle proves the live feed carries
// the visible chat frames while the internal bus keeps the four per-turn
// envelopes the public projection removes.
// Parity: framework/server/routes_events.py::handle_events (live public
// projection; upstream's session feed carries no per-turn execution envelope)
func TestSessionEventsLiveFeedHidesGoOnlyTurnLifecycle(t *testing.T) {
	sessionID := "session_20260101_000000_projlive"
	session, runtime, bus, recorder, app := newProjectionSession(t, sessionID)

	_, reader := openProjectionStream(t, app, session.ID,
		"execution_started,execution_completed,node_loop_started,node_loop_completed,client_output_delta,client_input_requested")
	waitForSubscriber(t, bus)
	expectProjectionSnapshot(t, reader)

	if err := runtime.Deliver("hello queen"); err != nil {
		t.Fatalf("Deliver: %v", err)
	}
	waitForChatEvents(t, recorder, eventbus.EventExecutionCompleted, 1)
	assertInternalTurnLifecycle(t, recorder)

	var seen []string
	for {
		frame := readSessionEventFrame(t, reader)
		eventType, _ := frame["type"].(string)
		seen = append(seen, eventType)
		switch eventType {
		case "execution_started", "execution_completed", "node_loop_started", "node_loop_completed":
			t.Fatalf("public SSE leaked Go-only per-turn frame %q; frames: %v", eventType, seen)
		case "client_input_requested":
			if !strings.Contains(strings.Join(seen, ","), "client_output_delta") {
				t.Fatalf("public SSE frame order = %v, want the visible delta before the park boundary", seen)
			}
			return
		}
		if len(seen) > 10 {
			t.Fatalf("public SSE did not reach the park boundary; frames: %v", seen)
		}
	}
}

// TestSessionEventProjectionBoundary pins the boundary of the projection: only
// per-turn queen-stream lifecycle frames are hidden. Session-start, worker and
// mirrored colony lifecycle events stay visible.
// Parity: framework/agent_loop/agent_loop.py::execute and
// framework/server/routes_events.py::handle_events (projection boundary)
func TestSessionEventProjectionBoundary(t *testing.T) {
	const sessionID = "session_20260101_000000_projunit"
	str := func(value string) *string { return &value }
	makeEvent := func(eventType eventbus.EventType, streamID string, executionID *string, data map[string]any) *eventbus.AgentEvent {
		event := eventbus.NewAgentEvent(eventType, streamID)
		event.ExecutionID = executionID
		event.Data = data
		return event
	}

	cases := []struct {
		name  string
		event *eventbus.AgentEvent
		hide  bool
	}{
		{
			name:  "chat turn execution_started",
			event: makeEvent(eventbus.EventExecutionStarted, chatStreamID, str("turn-execution"), nil),
			hide:  true,
		},
		{
			name:  "chat turn node_loop_completed",
			event: makeEvent(eventbus.EventNodeLoopCompleted, chatStreamID, str("turn-execution"), nil),
			hide:  true,
		},
		{
			name:  "session-start node_loop_started",
			event: makeEvent(eventbus.EventNodeLoopStarted, chatStreamID, str(sessionID), nil),
			hide:  false,
		},
		{
			name:  "worker lifecycle",
			event: makeEvent(eventbus.EventExecutionStarted, "worker:worker-1", str("worker-execution"), nil),
			hide:  false,
		},
		{
			name: "mirrored colony lifecycle",
			event: makeEvent(eventbus.EventExecutionCompleted, chatStreamID, str("overseer-execution"),
				map[string]any{"relayed_from": "overseer"}),
			hide: false,
		},
		{
			name:  "non-lifecycle queen event",
			event: makeEvent(eventbus.EventClientOutputDelta, chatStreamID, str("turn-execution"), nil),
			hide:  false,
		},
		{
			name:  "nil event",
			event: nil,
			hide:  false,
		},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			if got := isGoOnlyChatTurnLifecycle(tc.event, sessionID); got != tc.hide {
				t.Fatalf("isGoOnlyChatTurnLifecycle = %v, want %v", got, tc.hide)
			}
		})
	}
}

// TestFailureAndPauseFramesStayPublic pins the other half of the projection
// boundary. execution_failed / execution_paused are per-turn frames of the Go
// chat runtime, but unlike the four lifecycle envelopes they carry user-facing
// text: the failure error and the pause reason, both rendered as dashboard
// system bubbles. Upstream's persistent loop exposes the same outcome through
// its visible-error client_output_delta and the park boundary, and its
// ExecutionManager only emits these two types on graph entry-point streams.
// The Go runtime has no visible-error delta yet, so projection must leave them
// public or the failure text disappears from live SSE and events/history.
//
// Parity: framework/agent_loop/agent_loop.py::_run_turn_loop (visible_error ->
// _await_user_input); framework/host/execution_manager.py (error/reason payload)
func TestFailureAndPauseFramesStayPublic(t *testing.T) {
	const sessionID = "session_20260101_000000_projfail"
	str := func(value string) *string { return &value }
	cases := []struct {
		name      string
		eventType eventbus.EventType
		data      map[string]any
	}{
		{
			name:      "per-turn execution_failed",
			eventType: eventbus.EventExecutionFailed,
			data:      map[string]any{"error": "provider exploded"},
		},
		{
			name:      "per-turn execution_paused",
			eventType: eventbus.EventExecutionPaused,
			data:      map[string]any{"reason": "awaiting credentials"},
		},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			event := eventbus.NewAgentEvent(tc.eventType, chatStreamID)
			event.ExecutionID = str("turn-execution")
			event.Data = tc.data
			if isGoOnlyChatTurnLifecycle(event, sessionID) {
				t.Fatalf("%s on the queen stream is projected out; its user-facing text would disappear", tc.eventType)
			}
		})
	}
}
