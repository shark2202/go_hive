package agentloop

// Level 2b conversation-aware judge tests.
//
// The golden pins the rendered prompt against the real Python
// conversation_judge.evaluate_phase_completion; the unit tests pin the
// ACTION/CONFIDENCE/FEEDBACK parser, the recent-10/tool-summary context and the
// accumulator formatter; the loop tests pin the implicit-judge wiring
// (tool-batch silent RETRY, Level 2b RETRY feedback injection, queen opt-out).
//
// Parity: framework/orchestrator/conversation_judge.py::evaluate_phase_completion
// Parity: framework/agent_loop/internals/judge_pipeline.py::judge_turn

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/llm"
)

type conversationJudgeGolden struct {
	System             string `json:"system"`
	User               string `json:"user"`
	MaxTokens          int    `json:"max_tokens"`
	MaxRetries         int    `json:"max_retries"`
	RecentConversation string `json:"recent_conversation"`
	OutputsSet         string `json:"outputs_set"`
	ParsedVerdict      struct {
		Action     string  `json:"action"`
		Confidence float64 `json:"confidence"`
		Feedback   string  `json:"feedback"`
	} `json:"parsed_verdict"`
}

type conversationJudgeCaptureCompleter struct {
	mu       sync.Mutex
	requests []llm.CompletionRequest
	response string
	err      error
}

func (c *conversationJudgeCaptureCompleter) AComplete(_ context.Context, req llm.CompletionRequest) (llm.Completion, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.requests = append(c.requests, req)
	if c.err != nil {
		return llm.Completion{}, c.err
	}
	return llm.Completion{Content: c.response}, nil
}

func (c *conversationJudgeCaptureCompleter) requestCount() int {
	c.mu.Lock()
	defer c.mu.Unlock()
	return len(c.requests)
}

func (c *conversationJudgeCaptureCompleter) request(index int) llm.CompletionRequest {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.requests[index]
}

// conversationJudgeFixtureConversation mirrors the message list in
// go_hive/scripts/conversation_judge_prompt_golden.py (12 messages, so the
// first two fall outside the recent-10 window).
func conversationJudgeFixtureConversation() *NodeConversation {
	return &NodeConversation{messages: []Message{
		{Role: RoleUser, Content: "old message 1"},
		{Role: RoleAssistant, Content: "old message 2"},
		{Role: RoleUser, Content: "Start the task."},
		{Role: RoleAssistant, Content: "", ToolCalls: []map[string]any{
			{"function": map[string]any{
				"name":      "set_output",
				"arguments": `{"key": "brief", "value": "A concise brief"}`,
			}},
			{"function": map[string]any{"name": "web_search", "arguments": `{"q": "x"}`}},
		}},
		{Role: RoleTool, Content: strings.Repeat("T", 600)},
		{Role: RoleAssistant, Content: "working on it"},
		{Role: RoleTool, Content: "short result"},
		{Role: RoleUser, Content: "continue"},
		{Role: RoleAssistant, Content: "", ToolCalls: []map[string]any{
			{"function": map[string]any{
				"name":      "set_output",
				"arguments": `{"key": "items", "value": ["one"]}`,
			}},
		}},
		{Role: RoleAssistant, Content: "next"},
		{Role: RoleTool, Content: "another result"},
		{Role: RoleAssistant, Content: "final answer"},
	}}
}

func conversationJudgeFixtureAccumulator() map[string]any {
	return map[string]any{
		"brief": "A concise brief",
		"items": []any{
			"one",
			strings.Repeat("x", 160),
			3,
			true,
			nil,
			"five",
			"six",
			"seven",
			"eight",
			"nine",
			"ten",
		},
		"meta":  map[string]any{"alpha": 1, "beta": true},
		"notes": strings.Repeat("N", 2100),
	}
}

var conversationJudgeFixtureOrder = []string{"brief", "items", "meta", "notes"}

// Parity: framework/orchestrator/conversation_judge.py::evaluate_phase_completion
// Parity: framework/orchestrator/conversation_judge.py::_extract_recent_context
// Parity: framework/orchestrator/conversation_judge.py::_format_outputs
func TestConversationJudgePromptMatchesPythonGolden(t *testing.T) {
	path := filepath.Join("testdata", "prompt-parity", "conversation_judge.json")
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatalf("read golden: %v", err)
	}
	var golden conversationJudgeGolden
	if err := json.Unmarshal(raw, &golden); err != nil {
		t.Fatalf("decode golden: %v", err)
	}
	// Upstream passes max_retries=1; llm.Completer exposes no per-call retry
	// budget, so the golden keeps the Python contract on record.
	if golden.MaxRetries != 1 {
		t.Fatalf("golden max_retries = %d, want the upstream 1", golden.MaxRetries)
	}

	conversation := conversationJudgeFixtureConversation()
	accumulator := conversationJudgeFixtureAccumulator()
	if got := extractRecentContext(conversation, conversationJudgeRecentMessages); got != golden.RecentConversation {
		t.Fatalf("recent context mismatch:\n got: %q\nwant: %q", got, golden.RecentConversation)
	}
	if got := formatOutputs(accumulator, conversationJudgeFixtureOrder); got != golden.OutputsSet {
		t.Fatalf("outputs mismatch:\n got: %q\nwant: %q", got, golden.OutputsSet)
	}

	completer := &conversationJudgeCaptureCompleter{response: "ACTION: ACCEPT\nCONFIDENCE: 0.9\nFEEDBACK: "}
	judge := &ConversationJudge{Completer: completer}
	verdict, err := judge.EvaluatePhaseCompletion(
		context.Background(),
		conversation,
		"Research",
		"Research the market",
		"Cover scope, questions, and deliverables.",
		accumulator,
		conversationJudgeFixtureOrder,
		8_196,
	)
	if err != nil {
		t.Fatalf("EvaluatePhaseCompletion: %v", err)
	}
	if verdict.Action != JudgeAccept || verdict.Confidence != 0.9 || verdict.Feedback != "" {
		t.Fatalf("verdict = %#v, want the golden ACCEPT/0.9", verdict)
	}
	if golden.ParsedVerdict.Action != string(verdict.Action) ||
		golden.ParsedVerdict.Confidence != verdict.Confidence ||
		golden.ParsedVerdict.Feedback != verdict.Feedback {
		t.Fatalf("golden verdict = %#v, parsed = %#v", golden.ParsedVerdict, verdict)
	}
	if completer.requestCount() != 1 {
		t.Fatalf("judge requests = %d, want 1", completer.requestCount())
	}
	request := completer.request(0)
	if request.System != golden.System {
		t.Fatalf("system prompt mismatch:\n got: %q\nwant: %q", request.System, golden.System)
	}
	if len(request.Messages) != 1 || request.Messages[0].Role != RoleUser {
		t.Fatalf("judge messages = %#v, want one user message", request.Messages)
	}
	if request.Messages[0].Content != golden.User {
		t.Fatalf("user prompt mismatch:\n got: %q\nwant: %q", request.Messages[0].Content, golden.User)
	}
	if request.MaxTokens != golden.MaxTokens {
		t.Fatalf("max tokens = %d, want %d", request.MaxTokens, golden.MaxTokens)
	}
}

// Parity: framework/orchestrator/conversation_judge.py::_parse_verdict
func TestConversationJudgeParsesActionConfidenceFeedback(t *testing.T) {
	cases := []struct {
		name     string
		response string
		want     PhaseVerdict
	}{
		{
			name:     "accept",
			response: "ACTION: ACCEPT\nCONFIDENCE: 0.92\nFEEDBACK: ",
			want:     PhaseVerdict{Action: JudgeAccept, Confidence: 0.92},
		},
		{
			name:     "retry with feedback",
			response: "ACTION: RETRY\nCONFIDENCE: 0.3\nFEEDBACK: add the missing scope",
			want:     PhaseVerdict{Action: JudgeRetry, Confidence: 0.3, Feedback: "add the missing scope"},
		},
		{
			name:     "feedback keeps its colons",
			response: "ACTION: RETRY\nCONFIDENCE: 0.4\nFEEDBACK: scope: missing a: b",
			want:     PhaseVerdict{Action: JudgeRetry, Confidence: 0.4, Feedback: "scope: missing a: b"},
		},
		{
			name:     "lowercase action is ignored",
			response: "action: retry\nconfidence: 0.4\nfeedback: low",
			want:     PhaseVerdict{Action: JudgeAccept, Confidence: 0.8},
		},
		{
			name:     "unknown action is ignored",
			response: "ACTION: MAYBE\nCONFIDENCE: 0.6\nFEEDBACK: hmm",
			want:     PhaseVerdict{Action: JudgeAccept, Confidence: 0.6, Feedback: "hmm"},
		},
		{
			name:     "unparseable confidence keeps the default",
			response: "ACTION: ACCEPT\nCONFIDENCE: nope\nFEEDBACK: ",
			want:     PhaseVerdict{Action: JudgeAccept, Confidence: 0.8},
		},
		{
			name:     "missing fields keep the defaults",
			response: "no protocol here",
			want:     PhaseVerdict{Action: JudgeAccept, Confidence: 0.8},
		},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			if got := parsePhaseVerdict(tc.response); got != tc.want {
				t.Fatalf("parsePhaseVerdict(%q) = %#v, want %#v", tc.response, got, tc.want)
			}
		})
	}
}

// Parity: framework/orchestrator/conversation_judge.py::evaluate_phase_completion
// (empty response and judge-call failure both ACCEPT with confidence 0.5).
func TestConversationJudgeFailurePolicyAcceptsByDefault(t *testing.T) {
	cases := []struct {
		name      string
		completer *conversationJudgeCaptureCompleter
	}{
		{name: "empty response", completer: &conversationJudgeCaptureCompleter{response: "   \n"}},
		{name: "judge error", completer: &conversationJudgeCaptureCompleter{err: errors.New("rate limit")}},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			judge := &ConversationJudge{Completer: tc.completer}
			verdict, err := judge.EvaluatePhaseCompletion(
				context.Background(),
				NewNodeConversation("system"),
				"Phase",
				"description",
				"criteria",
				nil,
				nil,
				8_196,
			)
			if err != nil {
				t.Fatalf("EvaluatePhaseCompletion: %v", err)
			}
			if verdict != (PhaseVerdict{Action: JudgeAccept, Confidence: 0.5}) {
				t.Fatalf("verdict = %#v, want ACCEPT/0.5", verdict)
			}
		})
	}

	// A nil completer also accepts instead of panicking.
	verdict, err := (&ConversationJudge{}).EvaluatePhaseCompletion(context.Background(), nil, "p", "d", "c", nil, nil, 0)
	if err != nil || verdict != (PhaseVerdict{Action: JudgeAccept, Confidence: 0.5}) {
		t.Fatalf("nil completer verdict = %#v / %v, want ACCEPT/0.5", verdict, err)
	}

	// A cancelled context propagates like upstream's asyncio.CancelledError
	// (which `except Exception` does not catch).
	cancelled, cancel := context.WithCancel(context.Background())
	cancel()
	_, err = (&ConversationJudge{Completer: &conversationJudgeCaptureCompleter{err: context.Canceled}}).
		EvaluatePhaseCompletion(cancelled, nil, "p", "d", "c", nil, nil, 0)
	if !errors.Is(err, context.Canceled) {
		t.Fatalf("cancelled judge error = %v, want context.Canceled", err)
	}
}

// Parity: framework/orchestrator/conversation_judge.py::evaluate_phase_completion
// (judge budget max(1024, max_context_tokens // 5)).
func TestConversationJudgeTokenBudget(t *testing.T) {
	cases := []struct {
		contextTokens int
		want          int
	}{
		{contextTokens: 0, want: 1024},
		{contextTokens: 4_000, want: 1024},
		{contextTokens: 8_196, want: 1_639},
		{contextTokens: 180_000, want: 36_000},
	}
	for _, tc := range cases {
		if got := conversationJudgeMaxTokens(tc.contextTokens); got != tc.want {
			t.Fatalf("conversationJudgeMaxTokens(%d) = %d, want %d", tc.contextTokens, got, tc.want)
		}
	}
}

// Parity: framework/orchestrator/conversation_judge.py::_extract_recent_context
// Parity: framework/orchestrator/conversation_judge.py::_format_outputs
func TestConversationJudgeContextFormattingLimits(t *testing.T) {
	if got := extractRecentContext(nil, 10); got != "(no messages)" {
		t.Fatalf("nil conversation = %q, want (no messages)", got)
	}
	if got := extractRecentContext(NewNodeConversation("system"), 10); got != "(no messages)" {
		t.Fatalf("empty conversation = %q, want (no messages)", got)
	}
	if got := formatOutputs(nil, nil); got != "(none)" {
		t.Fatalf("empty accumulator = %q, want (none)", got)
	}

	// Recent-10 window: the two oldest of twelve messages are dropped.
	conversation := conversationJudgeFixtureConversation()
	recent := extractRecentContext(conversation, 10)
	if strings.Contains(recent, "old message 1") || strings.Contains(recent, "old message 2") {
		t.Fatalf("recent context kept messages outside the 10-message window: %q", recent)
	}
	if !strings.HasPrefix(recent, "[USER]: Start the task.") {
		t.Fatalf("recent context = %q, want the window to start at message 3", recent)
	}

	// Tool results are cut at 500 chars plus "...".
	long := strings.Repeat("T", 600)
	got := extractRecentContext(&NodeConversation{messages: []Message{{Role: RoleTool, Content: long}}}, 10)
	if !strings.HasSuffix(got, "...") || len([]rune(got)) != len("[TOOL]: ")+503 {
		t.Fatalf("tool preview = %d runes, want 500 chars + '...'", len([]rune(got)))
	}

	// Lists show 8 items then "... and N more"; each item is cut at 150.
	items := make([]any, 10)
	for i := range items {
		items[i] = strings.Repeat("i", 200)
	}
	outputs := formatOutputs(map[string]any{"items": items}, []string{"items"})
	if !strings.Contains(outputs, "list (10 items):") || !strings.Contains(outputs, "\n    ... and 2 more") {
		t.Fatalf("list preview = %q, want 8 items plus the remainder line", outputs)
	}
	if !strings.Contains(outputs, "    [0]: "+strings.Repeat("i", 150)+"...\n") {
		t.Fatalf("list item preview did not cut at 150 chars: %q", outputs)
	}

	// Scalar values are cut at 2000 chars.
	scalar := formatOutputs(map[string]any{"notes": strings.Repeat("N", 2100)}, []string{"notes"})
	if !strings.HasSuffix(scalar, "...") || len([]rune(scalar)) != len("  notes: ")+2003 {
		t.Fatalf("scalar preview = %d runes, want 2000 chars + '...'", len([]rune(scalar)))
	}
}

// Parity: framework/agent_loop/internals/judge_pipeline.py::judge_turn
// (Level 2b RETRY injects its feedback and the next turn is judged again).
func TestConversationJudgeRetriesNaturalStop(t *testing.T) {
	criteria := "the report covers every risk"
	completer := &scriptedCompleter{scenarios: []scriptedResponse{
		{content: "draft"},
		{content: "ACTION: RETRY\nCONFIDENCE: 0.3\nFEEDBACK: add the missing scope"},
		{content: "final"},
		{content: "ACTION: ACCEPT\nCONFIDENCE: 0.9\nFEEDBACK: "},
	}}
	events := &recordingJudgeEvents{}
	loop := NewAgentLoop(LoopConfig{MaxIterations: 4, JudgeEveryNTurns: 1}, nil)
	loop.JudgeEvents = events
	conv := NewNodeConversation("system")

	result, err := loop.ExecuteTurn(context.Background(), judgeTestContext(completer, &criteria), conv, nil)
	if err != nil {
		t.Fatalf("ExecuteTurn: %v", err)
	}
	if !result.Success || result.FinalText != "final" || result.InnerTurns != 2 {
		t.Fatalf("result = %#v, want success after the judge retry", result)
	}
	if completer.callCount() != 4 {
		t.Fatalf("LLM calls = %d, want two turns plus two judge calls", completer.callCount())
	}
	if feedback := judgeFeedbackMessages(conv); len(feedback) != 1 || !strings.Contains(feedback[0], "add the missing scope") {
		t.Fatalf("judge feedback = %#v, want one injected RETRY", feedback)
	}

	judgeRequests := conversationJudgeRequests(completer)
	if len(judgeRequests) != 2 {
		t.Fatalf("judge requests = %d, want 2", len(judgeRequests))
	}
	first := judgeRequests[0].Messages[0].Content
	if !strings.Contains(first, "PHASE: Agent") ||
		!strings.Contains(first, "DESCRIPTION: deliver the task") ||
		!strings.Contains(first, "SUCCESS CRITERIA:\nthe report covers every risk") ||
		!strings.Contains(first, "RECENT CONVERSATION:\n[USER]:") {
		t.Fatalf("first judge prompt is missing upstream fields: %q", first)
	}
	second := judgeRequests[1].Messages[0].Content
	if !strings.Contains(second, "[Judge feedback]: add the missing scope") {
		t.Fatalf("second judge prompt did not carry the injected feedback: %q", second)
	}

	if events.count() != 2 {
		t.Fatalf("judge events = %d, want 2", events.count())
	}
	if event := events.events[0]; event.action != string(JudgeRetry) || event.judgeType != "implicit" || event.feedback != "add the missing scope" {
		t.Fatalf("first event = %#v, want the implicit RETRY", event)
	}
	if event := events.events[1]; event.action != string(JudgeAccept) || event.judgeType != "implicit" {
		t.Fatalf("second event = %#v, want the implicit ACCEPT", event)
	}
	if loop.Counter("judge_retry") != 1 || loop.Counter("judge_accept") != 1 {
		t.Fatalf("judge counters = %#v", loop.Stats())
	}
}

// Parity: framework/agent_loop/internals/judge_pipeline.py::judge_turn
// (Level 2 tool_results -> silent RETRY even without declared output keys; the
// criteria quality gate only sees the following text-only turn).
func TestConversationJudgeSilentRetryAfterToolBatch(t *testing.T) {
	criteria := "the report covers every risk"
	completer := &scriptedCompleter{scenarios: []scriptedResponse{
		{toolCalls: []llm.ToolCall{{ID: "c1", Name: "work", Arguments: "{}"}}},
		{content: "done"},
		{content: "ACTION: ACCEPT\nCONFIDENCE: 0.9\nFEEDBACK: "},
	}}
	events := &recordingJudgeEvents{}
	loop := NewAgentLoop(LoopConfig{MaxIterations: 3, JudgeEveryNTurns: 1}, successToolExecutor)
	loop.JudgeEvents = events
	conv := NewNodeConversation("system")

	result, err := loop.ExecuteTurn(context.Background(), judgeTestContext(completer, &criteria, "work"), conv, nil)
	if err != nil {
		t.Fatalf("ExecuteTurn: %v", err)
	}
	if !result.Success || result.FinalText != "done" || result.InnerTurns != 2 {
		t.Fatalf("result = %#v", result)
	}
	if completer.callCount() != 3 {
		t.Fatalf("LLM calls = %d, want two turns plus one judge call", completer.callCount())
	}
	if judgeRequests := conversationJudgeRequests(completer); len(judgeRequests) != 1 {
		t.Fatalf("judge requests = %d, want 1 (the tool batch is silent)", len(judgeRequests))
	}
	if feedback := judgeFeedbackMessages(conv); len(feedback) != 0 {
		t.Fatalf("judge feedback = %#v, want none for the silent tool-batch retry", feedback)
	}
	if events.count() != 2 {
		t.Fatalf("judge events = %d, want 2", events.count())
	}
	if event := events.events[0]; event.action != string(JudgeRetry) || event.feedback != "" {
		t.Fatalf("first event = %#v, want the silent RETRY", event)
	}
}

// Parity: framework/agent_loop/internals/judge_pipeline.py::judge_turn
// (Level 0: skip_judge bypasses the implicit judge entirely — the queen's
// static path must not spend an LLM call even with criteria configured).
func TestConversationJudgeQueenSkipJudgeStaysOff(t *testing.T) {
	criteria := "anything"
	completer := &scriptedCompleter{scenarios: []scriptedResponse{{content: "done"}}}
	events := &recordingJudgeEvents{}
	loop := NewAgentLoop(LoopConfig{MaxIterations: 3}, nil)
	loop.JudgeEvents = events
	agentCtx := judgeTestContext(completer, &criteria)
	agentCtx.AgentSpec.ID = "queen"
	agentCtx.AgentSpec.Name = "Queen"
	agentCtx.AgentSpec.SkipJudge = true
	agentCtx.AgentID = "queen"
	agentCtx.StreamID = "queen"

	result, err := loop.ExecuteTurn(context.Background(), agentCtx, NewNodeConversation("system"), nil)
	if err != nil {
		t.Fatalf("ExecuteTurn: %v", err)
	}
	if !result.Success || result.FinalText != "done" {
		t.Fatalf("result = %#v", result)
	}
	if completer.callCount() != 1 {
		t.Fatalf("LLM calls = %d, want only the queen turn", completer.callCount())
	}
	if events.count() != 0 {
		t.Fatalf("judge events = %d, want 0 for the queen static path", events.count())
	}
}

// Parity: framework/agent_loop/internals/types.py::OutputAccumulator
// (Python dict insertion order = first successful set_output per key; the
// Level 2b formatter relies on it).
func TestOutputAccumulatorStateKeepsSetOutputOrder(t *testing.T) {
	conv := NewNodeConversation("system")
	mustAddAssistant := func(calls ...map[string]any) {
		t.Helper()
		if _, err := conv.AddAssistantMessage("", calls, AssistantMessageOptions{}); err != nil {
			t.Fatalf("AddAssistantMessage: %v", err)
		}
	}
	mustAddResult := func(id, content string) {
		t.Helper()
		if _, err := conv.AddToolResult(id, content, ToolResultOptions{}); err != nil {
			t.Fatalf("AddToolResult: %v", err)
		}
	}

	mustAddAssistant(
		map[string]any{"id": "so1", "function": map[string]any{
			"name":      "set_output",
			"arguments": `{"key":"beta","value":"first beta"}`,
		}},
		map[string]any{"id": "so2", "function": map[string]any{
			"name":      "set_output",
			"arguments": `{"key":"alpha","value":"only alpha"}`,
		}},
	)
	mustAddResult("so1", "Output 'beta' set successfully.")
	mustAddResult("so2", "Output 'alpha' set successfully.")
	mustAddAssistant(map[string]any{"id": "so3", "function": map[string]any{
		"name":      "set_output",
		"arguments": `{"key":"beta","value":"second beta"}`,
	}})
	mustAddResult("so3", "Output 'beta' set successfully.")

	accumulator, order := conv.OutputAccumulatorState([]string{"alpha", "beta"})
	if len(order) != 2 || order[0] != "beta" || order[1] != "alpha" {
		t.Fatalf("accumulator order = %#v, want [beta alpha] (first-set order)", order)
	}
	if accumulator["beta"] != "second beta" {
		t.Fatalf("beta = %#v, want the later value to win", accumulator["beta"])
	}
}

// conversationJudgeRequests filters the requests whose system prompt is the
// Level 2b judge prompt.
func conversationJudgeRequests(completer *scriptedCompleter) []llm.CompletionRequest {
	var out []llm.CompletionRequest
	for i := 0; i < completer.callCount(); i++ {
		request := completer.request(i)
		if request.System == conversationJudgeSystemPrompt {
			out = append(out, request)
		}
	}
	return out
}
