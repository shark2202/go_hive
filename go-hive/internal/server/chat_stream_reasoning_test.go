package server

// Reasoning frames on the chat session SSE surface.
//
// A thinking model streams its hidden reasoning as `delta.reasoning_content`
// before any visible text. The reference agent loop publishes that stream as
// throttled llm_reasoning_delta frames and flushes the consolidated block once
// as client_reasoning; the Go chat path used to drop both between the provider
// seam and the session bus, so a long native think rendered as a dead page.
//
// Parity: framework/agent_loop/agent_loop.py::_run_turn_loop
// (_stream_reasoning_delta / _flush_reasoning)
// Parity: framework/host/event_bus.py::emit_llm_reasoning_delta
// Parity: framework/host/event_bus.py::emit_client_reasoning

import (
	"bufio"
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
)

// reasoningStreamLLM is a Completer + StreamCompleter double whose stream has
// the shape an OpenAI-compatible thinking model produces: one reasoning chunk,
// then the visible answer, then the terminal frame. The completion repeats the
// reasoning so the loop can persist the assistant turn exactly like the real
// transport.
type reasoningStreamLLM struct {
	reasoning string
	answer    string
}

func (reasoningStreamLLM) ModelName() string { return "reasoning-fake-model" }

func (f reasoningStreamLLM) AComplete(context.Context, llm.CompletionRequest) (llm.Completion, error) {
	return llm.Completion{
		Content:          f.answer,
		Model:            "reasoning-fake-model",
		StopReason:       "stop",
		ReasoningContent: f.reasoning,
	}, nil
}

func (f reasoningStreamLLM) ACompleteStream(_ context.Context, _ llm.CompletionRequest, emit func(llm.StreamEvent)) (llm.Completion, error) {
	if f.reasoning != "" {
		emit(llm.ReasoningDeltaEvent{Content: f.reasoning})
	}
	if f.answer != "" {
		emit(llm.TextDeltaEvent{Content: f.answer, Snapshot: f.answer})
	}
	completion := llm.Completion{
		Content:          f.answer,
		Model:            "reasoning-fake-model",
		StopReason:       "stop",
		ReasoningContent: f.reasoning,
	}
	emit(llm.FinishEvent{
		StopReason:       completion.StopReason,
		Model:            completion.Model,
		ReasoningContent: f.reasoning,
	})
	return completion, nil
}

type sseFrame struct {
	Type string
	Data map[string]any
}

// readSSEFramesUntil drains data-only SSE frames until stopType arrives. The
// request carries a deadline so a regression that drops the terminal frame
// fails the test instead of hanging it.
func readSSEFramesUntil(t *testing.T, reader *bufio.Reader, stopType string) []sseFrame {
	t.Helper()
	var frames []sseFrame
	for {
		_, data := readEventFrame(t, reader)
		var envelope map[string]any
		if err := json.Unmarshal([]byte(data), &envelope); err != nil {
			t.Fatalf("decode SSE frame: %v (data %q)", err, data)
		}
		eventType, _ := envelope["type"].(string)
		payload, _ := envelope["data"].(map[string]any)
		frames = append(frames, sseFrame{Type: eventType, Data: payload})
		if eventType == stopType {
			return frames
		}
	}
}

func frameIndex(frames []sseFrame, want string) int {
	for index, frame := range frames {
		if frame.Type == want {
			return index
		}
	}
	return -1
}

func framesOfType(frames []sseFrame, want string) []sseFrame {
	var out []sseFrame
	for _, frame := range frames {
		if frame.Type == want {
			out = append(out, frame)
		}
	}
	return out
}

// reasoningUpstream serves one OpenAI-compatible SSE turn whose first frame
// carries delta.reasoning_content, the wire shape the real gateway produced for
// this model. The provider parser, the chat adapter, the bus and the session
// SSE route are all exercised end to end.
func reasoningUpstream(t *testing.T) *httptest.Server {
	t.Helper()
	return httptest.NewServer(http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		writer.Header().Set("Content-Type", "text/event-stream")
		writer.WriteHeader(http.StatusOK)
		flusher := writer.(http.Flusher)
		for _, frame := range []string{
			`data: {"id":"c1","model":"reasoning-fake-model","choices":[{"index":0,"delta":{"role":"assistant","content":"","reasoning_content":"Think twice."},"finish_reason":null}]}`,
			`data: {"id":"c1","choices":[{"index":0,"delta":{"content":"PARITY_OK"},"finish_reason":null}]}`,
			`data: {"id":"c1","choices":[{"index":0,"delta":{"content":""},"finish_reason":"stop"}]}`,
			`data: {"id":"c1","choices":[],"usage":{"prompt_tokens":5,"completion_tokens":2}}`,
			`data: [DONE]`,
		} {
			if _, err := io.WriteString(writer, frame+"\n\n"); err != nil {
				t.Errorf("write SSE frame: %v", err)
			}
			flusher.Flush()
		}
	}))
}

// TestChatSessionSSEForwardsReasoningEvents drives one chat turn through the
// real HTTP SSE route with a mock stream carrying reasoning_content. The
// session feed must publish the live llm_reasoning_delta frame and the
// consolidated client_reasoning block ahead of the visible text, the ordering
// the reference loop guarantees.
// Parity: core/framework/agent_loop/agent_loop.py::_run_turn_loop
func TestChatSessionSSEForwardsReasoningEvents(t *testing.T) {
	upstream := reasoningUpstream(t)
	defer upstream.Close()
	provider := llm.NewHTTPProvider(llm.ProviderOptions{
		Model:   "reasoning-fake-model",
		APIKey:  "test-key",
		APIBase: upstream.URL,
	})

	home := hivehome.Home{Root: t.TempDir()}
	sessionID := "session_20260101_000000_abcdef12"
	sessionDir := filepath.Join(home.QueensDir(), "default", "sessions", sessionID)
	if err := os.MkdirAll(sessionDir, 0o755); err != nil {
		t.Fatalf("mkdir session dir: %v", err)
	}

	manager := NewSessionManager()
	bus := eventbus.NewEventBus()
	runtime, err := NewChatRuntime(ChatRuntimeDeps{
		LLM:       provider,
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
	manager.AddSession(session)

	app := NewApp(AppDeps{
		Manager:      manager,
		LiveSessions: manager.ListSessions,
		Home:         home,
	})
	server := httptest.NewServer(app.Handler())
	defer server.Close()

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	request, err := http.NewRequestWithContext(ctx, http.MethodGet,
		server.URL+"/api/sessions/"+sessionID+"/events?types=llm_reasoning_delta,client_reasoning,client_output_delta,client_input_requested", nil)
	if err != nil {
		t.Fatalf("build events request: %v", err)
	}
	response, err := http.DefaultClient.Do(request)
	if err != nil {
		t.Fatalf("GET events stream: %v", err)
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK {
		t.Fatalf("events stream status = %d, want 200", response.StatusCode)
	}
	waitForSubscriber(t, bus)
	if got := session.SSEClientCount.Load(); got != 1 {
		t.Fatalf("SSEClientCount = %d while streaming, want 1", got)
	}
	reader := bufio.NewReader(response.Body)

	status, body := postChat(t, server.URL, sessionID, map[string]any{"message": "think before answering"})
	if status != http.StatusOK || body["delivered"] != true {
		t.Fatalf("chat status = %d body = %#v, want delivered", status, body)
	}

	frames := readSSEFramesUntil(t, reader, "client_input_requested")

	reasoningDeltas := framesOfType(frames, "llm_reasoning_delta")
	if len(reasoningDeltas) != 1 {
		t.Fatalf("llm_reasoning_delta frames = %d (%v), want 1", len(reasoningDeltas), frameTypes(frames))
	}
	if got := reasoningDeltas[0].Data["content"]; got != "Think twice." {
		t.Fatalf("llm_reasoning_delta content = %#v, want the reasoning chunk", got)
	}
	if got := reasoningDeltas[0].Data["snapshot"]; got != "Think twice." {
		t.Fatalf("llm_reasoning_delta snapshot = %#v, want the accumulated reasoning", got)
	}
	if got := reasoningDeltas[0].Data["iteration"]; got != float64(1) {
		t.Fatalf("llm_reasoning_delta iteration = %#v, want 1", got)
	}

	clientReasoning := framesOfType(frames, "client_reasoning")
	if len(clientReasoning) != 1 {
		t.Fatalf("client_reasoning frames = %d (%v), want 1", len(clientReasoning), frameTypes(frames))
	}
	if got := clientReasoning[0].Data["reasoning"]; got != "Think twice." {
		t.Fatalf("client_reasoning reasoning = %#v, want the full reasoning", got)
	}

	outputDeltas := framesOfType(frames, "client_output_delta")
	if len(outputDeltas) != 1 {
		t.Fatalf("client_output_delta frames = %d (%v), want 1", len(outputDeltas), frameTypes(frames))
	}
	if got := outputDeltas[0].Data["content"]; got != "PARITY_OK" {
		t.Fatalf("client_output_delta content = %#v, want the visible answer", got)
	}

	reasoningAt := frameIndex(frames, "llm_reasoning_delta")
	clientReasoningAt := frameIndex(frames, "client_reasoning")
	textAt := frameIndex(frames, "client_output_delta")
	if !(reasoningAt < clientReasoningAt && clientReasoningAt < textAt) {
		t.Fatalf("frame order = %v, want reasoning before the consolidated block before text", frameTypes(frames))
	}
}

// TestChatStreamFlushesReasoningOnFinish covers a stream that reasons and then
// stops without visible text (the shape a tool-only turn can take): the
// consolidated client_reasoning must still be flushed from the terminal frame,
// the same point upstream's _flush_reasoning runs for FinishEvent.
// Parity: core/framework/agent_loop/agent_loop.py::_run_turn_loop
func TestChatStreamFlushesReasoningOnFinish(t *testing.T) {
	adapters := newChatStreamingCompleter(reasoningStreamLLM{reasoning: "Check the ledger.", answer: ""})
	var llmReasoning []string
	var clientReasoning []string
	adapters.beginTurn("sys", chatStreamSinks{
		Text:            func(string, string, int) {},
		ReasoningDelta:  func(content, _ string, _ int) { llmReasoning = append(llmReasoning, content) },
		ClientReasoning: func(reasoning string, _ int) { clientReasoning = append(clientReasoning, reasoning) },
	})
	defer adapters.endTurn()

	if _, err := adapters.AComplete(context.Background(), llm.CompletionRequest{System: "sys"}); err != nil {
		t.Fatalf("AComplete: %v", err)
	}
	if len(llmReasoning) != 1 || llmReasoning[0] != "Check the ledger." {
		t.Fatalf("llm reasoning frames = %#v, want the live chunk", llmReasoning)
	}
	if len(clientReasoning) != 1 || clientReasoning[0] != "Check the ledger." {
		t.Fatalf("client reasoning frames = %#v, want one consolidated block", clientReasoning)
	}
}

func frameTypes(frames []sseFrame) string {
	types := make([]string, 0, len(frames))
	for _, frame := range frames {
		types = append(types, frame.Type)
	}
	return strings.Join(types, ",")
}
