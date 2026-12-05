package server

import (
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
)

// Parity: core/framework/server/session_manager.py::SessionManager.stop_session
// (queen_task.cancel → AgentLoop._set_activity emits the final
// loop_state_changed(executing) shutdown tail).
func TestEmitStopTailPublishesFinalLoopState(t *testing.T) {
	bus := eventbus.NewEventBus(eventbus.WithMaxHistory(10))
	events := make(chan *eventbus.AgentEvent, 1)
	bus.Subscribe([]eventbus.EventType{eventbus.EventLoopStateChanged}, func(event *eventbus.AgentEvent) {
		select {
		case events <- event:
		default:
		}
	})

	runtime := &ChatRuntime{bus: bus}
	runtime.lastExecutionID.Store("exec_stop_tail")
	runtime.emitStopTail()

	select {
	case event := <-events:
		if event.Type != eventbus.EventLoopStateChanged {
			t.Fatalf("type = %q, want loop_state_changed", event.Type)
		}
		if event.Data["activity"] != "executing" {
			t.Fatalf("activity = %#v, want executing", event.Data["activity"])
		}
		if event.Data["park_reason"] != nil {
			t.Fatalf("park_reason = %#v, want null", event.Data["park_reason"])
		}
		if event.ExecutionID == nil || *event.ExecutionID != "exec_stop_tail" {
			t.Fatalf("execution_id = %#v, want exec_stop_tail", event.ExecutionID)
		}
	default:
		t.Fatal("no stop-tail loop_state_changed event")
	}
}
