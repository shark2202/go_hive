package agentloop

import (
	"context"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/llm"
)

// A21: the loop accumulates prompt+completion tokens for every model call so
// the colony worker report can carry upstream's WorkerResult.tokens_used
// (AgentResult.tokens_used = total_input_tokens + total_output_tokens).
//
// Parity: framework/agent_loop/agent_loop.py::_execute_impl (AgentResult
// .tokens_used)
func TestLoopAccumulatesTokenUsage(t *testing.T) {
	completer := &scriptedCompleter{scenarios: []scriptedResponse{
		{
			toolCalls:    []llm.ToolCall{{ID: "t1", Name: "echo", Arguments: `{"value":"x"}`}},
			inputTokens:  100,
			outputTokens: 20,
		},
		{
			content:      "done",
			inputTokens:  50,
			outputTokens: 10,
		},
	}}
	loop := NewAgentLoop(LoopConfig{MaxIterations: 4}, successToolExecutor)
	result, err := loop.ExecuteTurn(
		context.Background(),
		midturnAgentContext(completer, "echo"),
		NewNodeConversation("system"),
		nil,
	)
	if err != nil {
		t.Fatalf("ExecuteTurn: %v", err)
	}
	if !result.Success {
		t.Fatalf("result = %#v, want success", result)
	}
	if got, want := loop.TokensUsed(), 180; got != want {
		t.Fatalf("TokensUsed = %d, want %d", got, want)
	}
	if got := loop.TokensUsed(); got != 180 {
		t.Fatalf("TokensUsed is not cumulative: %d", got)
	}
}
