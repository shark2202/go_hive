package colony

import (
	"context"
	"strings"
	"testing"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
	"github.com/shark2202/go_hive/go-hive/internal/schemas"
)

// conversationJudgeCallCount counts Level 2b judge requests: upstream renders
// the ACTION/CONFIDENCE/FEEDBACK protocol into the user prompt, unlike the
// JSON passes/explanation criteria judge.
func (m *scriptedLLM) conversationJudgeCallCount() int {
	m.mu.Lock()
	defer m.mu.Unlock()
	count := 0
	for _, request := range m.calls {
		if len(request.Messages) == 1 &&
			strings.Contains(request.Messages[0].Content, "Respond in exactly this format:\nACTION: ACCEPT or RETRY") {
			count++
		}
	}
	return count
}

func makeOverseerJudgeRuntime(t *testing.T, goal *schemas.Goal, provider *scriptedLLM, bus *eventbus.EventBus) *ColonyRuntime {
	t.Helper()
	runtime := NewColonyRuntime(RuntimeOptions{
		AgentSpec:   testAgentSpec(),
		Goal:        goal,
		StoragePath: t.TempDir(),
		LLM:         provider,
		Tools:       []llm.ToolDef{},
		ToolExecutor: func(agentloop.ToolCallRequest) (agentloop.ToolResult, error) {
			return agentloop.ToolResult{Content: "ok"}, nil
		},
		EventBus: bus,
		StreamID: "overseer_judge_colony",
	})
	if err := runtime.Start(context.Background()); err != nil {
		t.Fatalf("Start: %v", err)
	}
	t.Cleanup(runtime.Stop)
	return runtime
}

// Parity: framework/host/colony_runtime.py::ColonyRuntime.start_overseer
// (queen_spec skip_judge=True, AgentLoop judge=None). A goal with criteria must
// not re-enable judgment through the removed Go-only inheritance seam.
func TestOverseerNaturalStopSkipsJudgeDespiteGoalCriteria(t *testing.T) {
	bus := eventbus.NewEventBus()
	verdicts := collectEvents(bus, eventbus.EventJudgeVerdict)
	provider := newScriptedLLM(textResponse("I will coordinate the hive."))
	runtime := makeOverseerJudgeRuntime(t, goalWithCriteria(), provider, bus)
	overseer, err := runtime.StartOverseer(context.Background(), queenTestCaseSpec(), nil)
	if err != nil {
		t.Fatalf("StartOverseer: %v", err)
	}
	if !eventually(t, 2*time.Second, func() bool { return provider.callCount() >= 1 }) {
		t.Fatal("overseer never called the LLM")
	}
	if !eventually(t, 200*time.Millisecond, func() bool { return verdicts.count() == 0 }) {
		t.Fatalf("judge verdict events = %d, want 0", verdicts.count())
	}
	if provider.callCount() != 1 {
		t.Fatalf("provider calls = %d, want exactly the overseer turn", provider.callCount())
	}
	if got := provider.judgeCallCount(); got != 0 {
		t.Fatalf("judge calls = %d, want 0 on an overseer natural stop", got)
	}
	if overseer == nil || overseer.conversation == nil {
		t.Fatal("overseer conversation = nil")
	}
	assertWorkerConversationHasNoJudgeFeedback(t, overseer)
}

// Parity: framework/host/colony_runtime.py::ColonyRuntime.start_overseer +
// framework/orchestrator/conversation_judge.py::evaluate_phase_completion
//
// The worker/overseer AgentLoop is the production host for Level 2b: when the
// overseer spec declares success criteria (and no custom judge), a text-only
// natural stop reads the recent transcript and the accumulator through the
// ACTION/CONFIDENCE/FEEDBACK protocol; a RETRY injects its feedback and runs
// another model turn, an ACCEPT ends the turn.
func TestOverseerNaturalStopRunsConversationJudge(t *testing.T) {
	bus := eventbus.NewEventBus()
	provider := newScriptedLLM(
		textResponse("draft"),
		textResponse("ACTION: RETRY\nCONFIDENCE: 0.3\nFEEDBACK: add the missing scope"),
		textResponse("final"),
		textResponse("ACTION: ACCEPT\nCONFIDENCE: 0.9\nFEEDBACK: "),
	)
	runtime := makeOverseerJudgeRuntime(t, testGoal(), provider, bus)
	spec := queenTestCaseSpec()
	criteria := "the plan names every risk"
	spec.SuccessCriteria = &criteria
	overseer, err := runtime.StartOverseer(context.Background(), spec, nil)
	if err != nil {
		t.Fatalf("StartOverseer: %v", err)
	}
	if !eventually(t, 5*time.Second, func() bool { return provider.callCount() >= 4 }) {
		t.Fatalf("provider calls = %d, want the overseer turns plus two judge calls", provider.callCount())
	}
	if got := provider.conversationJudgeCallCount(); got != 2 {
		t.Fatalf("Level 2b judge calls = %d, want 2", got)
	}
	var feedback, lastAssistant string
	for _, message := range overseer.conversation.Messages() {
		if message.Role == agentloop.RoleUser && strings.HasPrefix(message.Content, "[Judge feedback]: ") {
			feedback = message.Content
		}
		if message.Role == agentloop.RoleAssistant && strings.TrimSpace(message.Content) != "" {
			lastAssistant = message.Content
		}
	}
	if !strings.Contains(feedback, "add the missing scope") {
		t.Fatalf("judge feedback = %q, want the Level 2b RETRY", feedback)
	}
	if lastAssistant != "final" {
		t.Fatalf("last assistant text = %q, want the post-RETRY turn", lastAssistant)
	}
}

// Parity: framework/host/colony_runtime.py::ColonyRuntime.start_overseer
// (judge=None). No criteria and no goal criteria still costs one model call.
func TestOverseerWithoutCriteriaNeverCallsJudge(t *testing.T) {
	bus := eventbus.NewEventBus()
	verdicts := collectEvents(bus, eventbus.EventJudgeVerdict)
	provider := newScriptedLLM(textResponse("I will coordinate the hive."))
	runtime := makeOverseerJudgeRuntime(t, testGoal(), provider, bus)
	if _, err := runtime.StartOverseer(context.Background(), queenTestCaseSpec(), nil); err != nil {
		t.Fatalf("StartOverseer: %v", err)
	}
	if !eventually(t, time.Second, func() bool { return provider.callCount() >= 1 }) {
		t.Fatal("overseer never called the LLM")
	}
	if !eventually(t, 200*time.Millisecond, func() bool { return verdicts.count() == 0 }) {
		t.Fatalf("judge verdict events = %d, want 0 without criteria", verdicts.count())
	}
	if provider.callCount() != 1 {
		t.Fatalf("provider calls = %d, want exactly the overseer turn", provider.callCount())
	}
}
