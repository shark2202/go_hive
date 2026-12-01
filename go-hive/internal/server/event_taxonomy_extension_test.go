package server

// Registry-driven contract for the Go-only per-turn chat lifecycle envelope.
//
// Python's queen keeps one permanent AgentLoop per session; this port runs one
// bounded AgentLoop per chat turn. The event *types* exist on both sides, but
// the per-turn envelope is a legitimate Go extension documented in
// go_hive/contracts/event-taxonomy/extensions.json and re-validated offline by
// compat-check C14. These tests keep the registry and the emitter in lockstep:
// a registered "expected in every chat turn" event that stops being emitted
// fails here as well as in api_parity.
//
// Parity: core/framework/agent_loop/agent_loop.py (persistent queen loop)
// Parity: go_hive/scripts/event_taxonomy_extensions.py (registry validator)

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"reflect"
	"runtime"
	"sync"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
)

type taxonomyExtension struct {
	Event              string   `json:"event"`
	Classification     string   `json:"classification"`
	ExpectedInChatFlow bool     `json:"expected_in_chat_flow"`
	GoEmitters         []string `json:"go_emitters"`
	GoConsumers        []string `json:"go_consumers"`
	ParitySurfaces     []string `json:"parity_surfaces"`
}

type taxonomyRegistry struct {
	Schema     string              `json:"schema"`
	Extensions []taxonomyExtension `json:"extensions"`
}

func loadTaxonomyRegistry(t *testing.T) taxonomyRegistry {
	t.Helper()
	_, file, _, ok := runtime.Caller(0)
	if !ok {
		t.Fatal("runtime.Caller failed")
	}
	// go_hive/go-hive/internal/server -> go_hive/contracts/event-taxonomy.
	path := filepath.Join(filepath.Dir(file), "..", "..", "..",
		"contracts", "event-taxonomy", "extensions.json")
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatalf("read extension registry %s: %v", path, err)
	}
	var registry taxonomyRegistry
	if err := json.Unmarshal(raw, &registry); err != nil {
		t.Fatalf("parse extension registry: %v", err)
	}
	if registry.Schema != "hive-event-taxonomy-extensions/1" {
		t.Fatalf("registry schema = %q", registry.Schema)
	}
	if len(registry.Extensions) == 0 {
		t.Fatal("registry has no extensions")
	}
	return registry
}

// TestRegisteredExtensionsAreRealEventTypes pins every registry name to the Go
// event table and to the expected/chat-flow split api_parity relies on.
// Parity-exempt: validates contracts/event-taxonomy/extensions.json (Go per-turn chat envelope), not a Python implementation.
func TestRegisteredExtensionsAreRealEventTypes(t *testing.T) {
	registry := loadTaxonomyRegistry(t)
	wantExpected := map[string]bool{
		"execution_started":   true,
		"execution_completed": true,
		"node_loop_started":   true,
		"node_loop_completed": true,
	}
	seen := map[string]bool{}
	for _, extension := range registry.Extensions {
		if extension.Classification != "required-go-extension" {
			t.Errorf("%s classification = %q, want required-go-extension", extension.Event, extension.Classification)
		}
		if _, ok := eventbus.LookupEventType(extension.Event); !ok {
			t.Errorf("%s is not a declared Go EventType", extension.Event)
		}
		if len(extension.GoEmitters) == 0 || len(extension.GoConsumers) == 0 {
			t.Errorf("%s must carry emitter and consumer evidence", extension.Event)
		}
		if len(extension.ParitySurfaces) == 0 {
			t.Errorf("%s must name at least one parity surface", extension.Event)
		}
		seen[extension.Event] = true
		if wantExpected[extension.Event] != extension.ExpectedInChatFlow {
			t.Errorf("%s expected_in_chat_flow = %v, want %v",
				extension.Event, extension.ExpectedInChatFlow, wantExpected[extension.Event])
		}
	}
	for event := range wantExpected {
		if !seen[event] {
			t.Errorf("registry is missing %s", event)
		}
	}
	if len(seen) != len(wantExpected)+1 {
		t.Errorf("registry has %d extensions, want the four chat-flow frames plus execution_failed: %v", len(seen), seen)
	}
}

type emittedRecorder struct {
	mu     sync.Mutex
	events []*eventbus.AgentEvent
}

func (r *emittedRecorder) add(event *eventbus.AgentEvent) {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.events = append(r.events, event)
}

func (r *emittedRecorder) types() []eventbus.EventType {
	r.mu.Lock()
	defer r.mu.Unlock()
	out := make([]eventbus.EventType, 0, len(r.events))
	for _, event := range r.events {
		out = append(out, event.Type)
	}
	return out
}

// TestChatTurnEmitsEveryExpectedRegistryEvent drives the same emitter methods a
// successful chat turn uses and requires the registry's four expected frames in
// their contract order: execution_started, node_loop_started,
// node_loop_completed, execution_completed.
// Parity-exempt: validates contracts/event-taxonomy/extensions.json (Go per-turn chat envelope), not a Python implementation.
func TestChatTurnEmitsEveryExpectedRegistryEvent(t *testing.T) {
	registry := loadTaxonomyRegistry(t)
	want := make([]eventbus.EventType, 0, len(registry.Extensions))
	want = append(want,
		eventbus.EventExecutionStarted,
		eventbus.EventNodeLoopStarted,
		eventbus.EventNodeLoopCompleted,
		eventbus.EventExecutionCompleted,
	)

	bus := eventbus.NewEventBus()
	var recorder emittedRecorder
	bus.Subscribe(want, recorder.add)
	emitter := &chatTurnEmitter{
		bus:           bus,
		streamID:      chatStreamID,
		nodeID:        chatNodeID,
		executionID:   "exec-taxonomy-1",
		maxIterations: 12,
	}
	emitter.executionStarted("hello")
	emitter.executionCompleted(1, "", nil)

	if got := recorder.types(); !reflect.DeepEqual(got, want) {
		t.Fatalf("per-turn envelope = %v, want %v", got, want)
	}
	// Every frame must be one of the registry's registered names, and every
	// registry name expected in the chat flow must have appeared.
	registered := map[string]bool{}
	for _, extension := range registry.Extensions {
		registered[extension.Event] = true
		if extension.ExpectedInChatFlow {
			found := false
			for _, event := range recorder.types() {
				if string(event) == extension.Event {
					found = true
					break
				}
			}
			if !found {
				t.Errorf("registered expected chat-flow event %q was not emitted", extension.Event)
			}
		}
	}
	for _, event := range recorder.types() {
		if !registered[string(event)] {
			t.Errorf("emitted %q is not registered in extensions.json", event)
		}
	}
}

// TestExecutionFailedEmitsTheRegisteredErrorFrame covers the fifth registry
// entry: registered for the error path, deliberately not expected in the
// successful parity scenario.
// Parity-exempt: validates contracts/event-taxonomy/extensions.json (Go per-turn chat envelope), not a Python implementation.
func TestExecutionFailedEmitsTheRegisteredErrorFrame(t *testing.T) {
	bus := eventbus.NewEventBus()
	var recorder emittedRecorder
	bus.Subscribe([]eventbus.EventType{eventbus.EventExecutionFailed}, recorder.add)
	emitter := &chatTurnEmitter{
		bus:         bus,
		streamID:    chatStreamID,
		nodeID:      chatNodeID,
		executionID: "exec-taxonomy-error",
	}
	emitter.executionFailed(errors.New("provider exploded"), "")
	got := recorder.types()
	if len(got) != 1 || got[0] != eventbus.EventExecutionFailed {
		t.Fatalf("failure envelope = %v, want [execution_failed]", got)
	}
}

// TestQueenChatRuntimeEmitsRegistryEventsOnTheSessionBus is the SSE-consumer
// regression: a real chat runtime turn, not just the emitter, must publish
// every registry event marked expected_in_chat_flow on the session bus that
// route /api/sessions/{id}/events subscribes to.
// Parity-exempt: validates contracts/event-taxonomy/extensions.json (Go per-turn chat envelope), not a Python implementation.
func TestQueenChatRuntimeEmitsRegistryEventsOnTheSessionBus(t *testing.T) {
	model := &queenChatLLM{responses: []llm.Completion{{
		Content:    "hello",
		StopReason: "end_turn",
	}}}
	runtime, recorder, _ := newQueenChatRuntime(t, model, t.TempDir(), "queen_technology")
	if err := runtime.Deliver("hello queen"); err != nil {
		t.Fatalf("Deliver: %v", err)
	}
	waitForChatEvents(t, recorder, eventbus.EventExecutionCompleted, 1)

	seen := map[string]bool{}
	for _, event := range recorder.snapshot() {
		seen[string(event.Type)] = true
	}
	registry := loadTaxonomyRegistry(t)
	for _, extension := range registry.Extensions {
		if extension.ExpectedInChatFlow && !seen[extension.Event] {
			t.Errorf("registered expected chat-flow event %q was not on the session bus; got %v",
				extension.Event, recorder.types())
		}
	}
}
