package agentloop

import (
	"math"
	"os"
	"strings"
	"testing"
	"time"
)

func pastConversationsContext(provider func(string) string) *ReminderAgentContext {
	return &ReminderAgentContext{IsQueenStream: true, PastConversationRecallProvider: provider}
}

// Parity: core/framework/agent_loop/past_conversations_reminder.py::PastConversationsReminderSource.render
// (ported from core/tests/test_memory_timeline_recall.py::test_reminder_passes_the_user_message_to_the_provider).
func TestPastConversationsReminderPassesTheUserMessageToTheProvider(t *testing.T) {
	seen := []string{}
	ctx := pastConversationsContext(func(text string) string {
		seen = append(seen, text)
		return "Excerpts: commute is 45 minutes"
	})

	body, ok := NewPastConversationsReminderSource().Render(ReminderContext{
		Point:    USER_PROMPT_SUBMIT,
		AgentCtx: ctx,
		UserText: "How long is my commute?",
	})
	if !ok || body != "Excerpts: commute is 45 minutes" {
		t.Fatalf("body = %q, ok = %v, want the provider's excerpts", body, ok)
	}
	if len(seen) != 1 || seen[0] != "How long is my commute?" {
		t.Fatalf("provider saw %v, want the user's message", seen)
	}
}

// TestPastConversationsRecallTimeoutDefaultAndOverride pins the table against
// upstream's `float(os.environ.get("HIVE_PAST_RECALL_TIMEOUT", "3"))`:
// whitespace, a sign, an exponent, underscores and zero/negative values all
// settle to the same number Python's float() returns. Unset keeps 3s and
// empty/malformed values keep 3s as the registered Go fallback; upstream
// raises ValueError at import for those two inputs.
//
// Parity: core/framework/agent_loop/past_conversations_reminder.py::RECALL_TIMEOUT_S
// (ported from core/tests/test_memory_timeline_recall.py::test_reminder_skips_short_messages_non_queens_and_slow_providers).
func TestPastConversationsRecallTimeoutDefaultAndOverride(t *testing.T) {
	cases := []struct {
		name  string
		set   bool
		value string
		want  time.Duration
	}{
		{name: "unset", set: false, want: 3 * time.Second},
		{name: "empty fallback", set: true, value: "", want: 3 * time.Second},
		{name: "decimal", set: true, value: "2.5", want: 2500 * time.Millisecond},
		{name: "padded", set: true, value: " 2.5 ", want: 2500 * time.Millisecond},
		{name: "exponent", set: true, value: "2.5e0", want: 2500 * time.Millisecond},
		{name: "underscore", set: true, value: "1_0", want: 10 * time.Second},
		{name: "zero", set: true, value: "0", want: 0},
		{name: "negative", set: true, value: "-1", want: -time.Second},
		{name: "tiny exponent", set: true, value: "1e-3", want: time.Millisecond},
		// Python's float() accepts signed nan and the infinities; wait_for
		// times out immediately for nan/-inf and waits forever for +inf.
		{name: "nan", set: true, value: "nan", want: 0},
		{name: "signed nan", set: true, value: "+nan", want: 0},
		{name: "positive infinity", set: true, value: "inf", want: time.Duration(math.MaxInt64)},
		{name: "negative infinity", set: true, value: "-inf", want: 0},
		{name: "infinity word", set: true, value: "infinity", want: time.Duration(math.MaxInt64)},
		// Python's float() rejects hexadecimal spellings at import, which is
		// the registered fail-fast difference; Go keeps the 3s fallback.
		{name: "hexadecimal fallback", set: true, value: "0x10", want: 3 * time.Second},
		{name: "malformed fallback", set: true, value: "abc", want: 3 * time.Second},
	}
	for _, testCase := range cases {
		t.Run(testCase.name, func(t *testing.T) {
			if testCase.set {
				t.Setenv("HIVE_PAST_RECALL_TIMEOUT", testCase.value)
			} else {
				t.Setenv("HIVE_PAST_RECALL_TIMEOUT", "3")
				if err := os.Unsetenv("HIVE_PAST_RECALL_TIMEOUT"); err != nil {
					t.Fatalf("unset: %v", err)
				}
			}
			if got := pastConversationsRecallTimeoutFromEnv(); got != testCase.want {
				t.Fatalf("HIVE_PAST_RECALL_TIMEOUT=%q gave %s, want %s", testCase.value, got, testCase.want)
			}
		})
	}
}

// Parity: core/framework/agent_loop/past_conversations_reminder.py::PastConversationsReminderSource.render
// (ported from core/tests/test_memory_timeline_recall.py::test_reminder_skips_short_messages_non_queens_and_slow_providers).
func TestPastConversationsReminderSkipsShortMessagesNonQueensAndSlowProviders(t *testing.T) {
	source := NewPastConversationsReminderSource()
	calls := []string{}
	ctx := pastConversationsContext(func(text string) string {
		calls = append(calls, text)
		return "x"
	})
	if _, ok := source.Render(ReminderContext{Point: USER_PROMPT_SUBMIT, AgentCtx: ctx, UserText: "ok"}); ok {
		t.Fatal("a short message must not recall")
	}
	if len(calls) != 0 {
		t.Fatalf("provider saw %v for a short message", calls)
	}
	if _, ok := source.Render(ReminderContext{Point: USER_PROMPT_SUBMIT, AgentCtx: ctx, UserText: "1234567"}); ok {
		t.Fatal("a 7-character message must not recall")
	}
	if _, ok := source.Render(ReminderContext{Point: USER_PROMPT_SUBMIT, AgentCtx: ctx, UserText: "12345678"}); !ok {
		t.Fatal("an 8-character message must recall")
	}
	if len(calls) != 1 || calls[0] != "12345678" {
		t.Fatalf("provider saw %v, want only the 8-character message", calls)
	}
	if source.AppliesTo(&ReminderAgentContext{IsQueenStream: false, PastConversationRecallProvider: func(string) string { return "x" }}) {
		t.Fatal("a non-queen stream must not apply")
	}
	if source.AppliesTo(&ReminderAgentContext{IsQueenStream: true}) {
		t.Fatal("a queen without a recall provider must not apply")
	}

	release := make(chan struct{})
	slow := pastConversationsContext(func(string) string {
		<-release
		return "late"
	})
	previous := pastConversationsRecallTimeout
	pastConversationsRecallTimeout = 50 * time.Millisecond
	defer func() { pastConversationsRecallTimeout = previous }()

	started := time.Now()
	body, ok := source.Render(ReminderContext{
		Point:    SESSION_START,
		AgentCtx: slow,
		UserText: "What did I buy last week?",
	})
	elapsed := time.Since(started)
	close(release)
	if ok || body != "" {
		t.Fatalf("a slow provider must be dropped, got %q", body)
	}
	if elapsed >= time.Second {
		t.Fatalf("render took %s; the recall wait must be capped", elapsed)
	}
}

// Parity: core/framework/agent_loop/past_conversations_reminder.py::PastConversationsReminderSource.render
// (the Exception branch: a failing provider is a failed recall, never a failed turn).
func TestPastConversationsReminderToleratesProviderFailure(t *testing.T) {
	source := NewPastConversationsReminderSource()
	ctx := pastConversationsContext(func(string) string { panic("recall exploded") })
	body, ok := source.Render(ReminderContext{
		Point:    USER_PROMPT_SUBMIT,
		AgentCtx: ctx,
		UserText: "How long is my commute?",
	})
	if ok || body != "" {
		t.Fatalf("a panicking provider must yield nothing, got %q", body)
	}
}

// Parity: core/framework/agent_loop/past_conversations_reminder.py::PastConversationsReminderSource.points
// (ported from core/tests/test_memory_timeline_recall.py::test_hub_hands_user_text_to_sources).
func TestReminderHubHandsUserTextToPastConversationsSource(t *testing.T) {
	hub := NewReminderHub()
	hub.Register(NewPastConversationsReminderSource())
	ctx := pastConversationsContext(func(text string) string {
		return "related to: " + text
	})

	block := hub.Fire(USER_PROMPT_SUBMIT, ctx, nil, "Where did I meet Sophia?")
	if !strings.Contains(block, "related to: Where did I meet Sophia?") {
		t.Fatalf("block = %q, want the user's message handed to the source", block)
	}
	if !strings.Contains(block, "<system-reminder>") || !strings.Contains(block, "</system-reminder>") {
		t.Fatalf("block = %q, want the shared reminder envelope", block)
	}
}

// Parity: core/framework/agent_loop/types.py AgentContext.past_conversation_recall_provider
func TestNewReminderAgentContextCarriesPastConversationRecallProvider(t *testing.T) {
	provider := func(string) string { return "excerpts" }
	ctx := NewReminderAgentContext(&AgentContext{PastConversationRecallProvider: provider})
	if ctx.PastConversationRecallProvider == nil || ctx.PastConversationRecallProvider("question") != "excerpts" {
		t.Fatal("a callable AgentContext provider must reach the reminder view")
	}

	unreadable := NewReminderAgentContext(&AgentContext{PastConversationRecallProvider: "not a callable"})
	if unreadable.PastConversationRecallProvider != nil {
		t.Fatal("an unreadable provider slot must read as not wired")
	}
}
