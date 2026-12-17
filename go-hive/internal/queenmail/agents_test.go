package queenmail

// Phase 1: the generic agent model and mail routing. These tests drive a
// second kind ("acp") through the same Mail service, proving the engine no
// longer assumes Claude Code.

import (
	"context"
	"errors"
	"sync"
	"testing"
)

// Parity-exempt: multi-agent runner config (gohive extension)
func TestLegacyClaudeCodeBecomesAnAgent(t *testing.T) {
	config := ConfigFromHive(decodeSection(t, `{"queen_mail": {
		"enabled": true,
		"queens": ["queen_ava"],
		"claude_code": {"queen_claude": {"name": "Claude"}}
	}}`))
	queen, ok := config.Agents["queen_claude"]
	if !ok || queen.Kind != KindClaudeCode {
		t.Fatalf("agent = %+v, ok = %v", queen, ok)
	}
	if _, ok := config.Claude("queen_claude"); !ok {
		t.Fatal("the Claude projection must still find her")
	}
	if got := config.ClaudeQueens(); len(got) != 1 || got[0].ID != "queen_claude" {
		t.Fatalf("claude queens = %+v", got)
	}
}

// Parity-exempt: multi-agent runner config (gohive extension)
func TestRefPrefixesAreKindSpecificAndCompatible(t *testing.T) {
	if got := ConversationRef("q", "s"); got != "claude_code:q:s" {
		t.Fatalf("claude ref = %q", got)
	}
	if got := ConversationRefFor(KindACP, "q", "s"); got != "acp:q:s" {
		t.Fatalf("acp ref = %q", got)
	}
	for _, ref := range []string{"claude_code:q:s", "acp:q:s"} {
		if !IsConversationRef(ref) {
			t.Fatalf("%q must be a conversation ref", ref)
		}
		if got := QueenIDOfRef(ref); got != "q" {
			t.Fatalf("QueenIDOfRef(%q) = %q", ref, got)
		}
	}
	if IsConversationRef("session_ava") {
		t.Fatal("a Hive session is not a conversation ref")
	}
}

type fakeAgentInboxes struct {
	mu        sync.Mutex
	kind      string
	queenID   string
	ref       string
	letters   []Letter
	replies   []Letter
	cause     *Cause
	delivered int
}

func (f *fakeAgentInboxes) DeliverLetter(queenID, writer, replyTo string, letter Letter) (string, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.queenID = queenID
	kind := f.kind
	if kind == "" {
		kind = KindACP
	}
	f.ref = ConversationRefFor(kind, queenID, "conv1")
	f.letters = append(f.letters, letter)
	return f.ref, nil
}

func (f *fakeAgentInboxes) DeliverReply(ref string, letter Letter) bool {
	f.mu.Lock()
	defer f.mu.Unlock()
	if f.ref != ref {
		return false
	}
	f.replies = append(f.replies, letter)
	return true
}

func (f *fakeAgentInboxes) QueenOf(ref string) (string, bool) {
	f.mu.Lock()
	defer f.mu.Unlock()
	if ref != f.ref || f.queenID == "" {
		return "", false
	}
	return f.queenID, true
}

func (f *fakeAgentInboxes) CauseOf(string) *Cause {
	f.mu.Lock()
	defer f.mu.Unlock()
	return f.cause
}

func (f *fakeAgentInboxes) SetCause(_ string, cause *Cause) {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.cause = cause
}

type fakeAgentRunner struct {
	mu       sync.Mutex
	kind     string
	notified []string
	closed   bool
}

func (r *fakeAgentRunner) Kind() string { return r.kind }
func (r *fakeAgentRunner) Notify(queenID string) {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.notified = append(r.notified, queenID)
}
func (r *fakeAgentRunner) NotifyAll()          { r.Notify("") }
func (r *fakeAgentRunner) Running(string) bool { return false }
func (r *fakeAgentRunner) Close()              { r.mu.Lock(); r.closed = true; r.mu.Unlock() }

// Parity-exempt: multi-agent runner config (gohive extension)
func TestASecondKindTakesPartInMail(t *testing.T) {
	const acpQueen = "queen_acp"
	home := newMailHome(t)
	deliverer := &fakeDeliverer{}
	config := testConfig()
	config.Agents = map[string]AgentQueen{
		acpQueen: {Kind: KindACP, ID: acpQueen, Name: "Acp", Title: "Cartographer"},
	}
	config.ClaudeCode = nil
	mail := New(home, config, deliverer)
	inboxes := &fakeAgentInboxes{}
	runner := &fakeAgentRunner{kind: KindACP}
	mail.SetRuntime(Runtime{Kind: KindACP, Inboxes: inboxes, Runner: runner})

	// A Hive queen can write to the ACP queen, and its runner is woken.
	if _, err := mail.Send(ava, "session_ava", acpQueen, "Hello ACP", nil); err != nil {
		t.Fatal(err)
	}
	if len(inboxes.letters) != 1 || inboxes.letters[0].To != acpQueen {
		t.Fatalf("letters = %+v", inboxes.letters)
	}
	if len(runner.notified) == 0 || runner.notified[0] != acpQueen {
		t.Fatalf("notified = %#v", runner.notified)
	}
	if got, ok := mail.QueenOf(inboxes.ref); !ok || got != acpQueen {
		t.Fatalf("QueenOf = %q, %v", got, ok)
	}

	// The ACP queen can write back to a Hive queen through the deliverer.
	if _, err := mail.Send(acpQueen, inboxes.ref, ava, "Hello Ava", nil); err != nil {
		t.Fatal(err)
	}
	if got := deliverer.injected(); len(got) == 0 || got[len(got)-1].To != ava {
		t.Fatalf("delivered = %+v", got)
	}

	// A reply to an acp: ref lands in the ACP inboxes, not Claude's.
	replyTo := ConversationRefFor(KindACP, acpQueen, "conv1")
	if err := mail.DeliverReply(replyTo, ava, acpQueen, "session_ava", "A reply", nil); err != nil {
		t.Fatal(err)
	}
	if len(inboxes.replies) != 1 || inboxes.replies[0].Text != "A reply" {
		t.Fatalf("replies = %+v", inboxes.replies)
	}

	// Correspondents includes the second kind.
	found := false
	for _, entry := range mail.Correspondents(ava) {
		if entry["id"] == acpQueen {
			found = true
		}
	}
	if !found {
		t.Fatalf("correspondents = %+v", mail.Correspondents(ava))
	}
}

// Parity-exempt: multi-agent runner config (gohive extension)
func TestRuntimeForSynthesizesInboxesOnlyClaude(t *testing.T) {
	home := newMailHome(t)
	mail := New(home, testConfig(), &fakeDeliverer{})
	inboxes := &fakeAgentInboxes{}
	mail.SetClaudeInboxes(inboxes)

	runtime, ok := mail.RuntimeFor(claude)
	if !ok || runtime.Inboxes == nil {
		t.Fatalf("RuntimeFor = %+v, %v", runtime, ok)
	}
	if runtime.Runner != nil {
		t.Fatalf("runner = %#v, want nil", runtime.Runner)
	}
	ref := ConversationRef(claude, "s1")
	if runtime, ok := mail.RuntimeForRef(ref); !ok || runtime.Inboxes == nil {
		t.Fatalf("RuntimeForRef = %+v, %v", runtime, ok)
	}
	if got := mail.Runtimes(); len(got) != 0 {
		t.Fatalf("Runtimes with no runner = %+v, want none", got)
	}

	mail.SetClaudeRunner(&fakeClaudeRunner{})
	if got := mail.Runtimes(); len(got) != 1 || got[0].Kind != KindClaudeCode {
		t.Fatalf("Runtimes = %+v", got)
	}
}

// Parity-exempt: multi-agent runner config (gohive extension)
func TestTurnLimiterClosesSafely(t *testing.T) {
	limiter := NewTurnLimiter(1)
	if err := limiter.Acquire(context.Background()); err != nil {
		t.Fatal(err)
	}
	limiter.Release()
	limiter.Close()
	limiter.Close()   // idempotent
	limiter.Release() // no panic after close
	if err := limiter.Acquire(context.Background()); !errors.Is(err, ErrMailClosed) {
		t.Fatalf("Acquire after Close = %v", err)
	}
	if limiter.Running() != 0 {
		t.Fatalf("running = %d", limiter.Running())
	}
}

// Parity-exempt: multi-agent runner config (gohive extension)
func TestRuntimeForRefRejectsUnknownPrefixes(t *testing.T) {
	home := newMailHome(t)
	mail := New(home, testConfig(), &fakeDeliverer{})
	if _, ok := mail.RuntimeForRef("session_ava"); ok {
		t.Fatal("a Hive session must not resolve to an agent runtime")
	}
	if _, ok := KindOfRef("nope:q:s"); ok {
		t.Fatal("an unknown prefix must not resolve")
	}
}

// Parity-exempt: multi-agent runner config (gohive extension)
func TestRunnersSectionParsesACPAgent(t *testing.T) {
	config := ConfigFromHive(decodeSection(t, `{"queen_mail": {
		"enabled": true,
		"runners": {"acp": {"queen_acp": {
			"name": "Hermes",
			"command": ["hermes", "acp"],
			"permission": {"default": "allow", "allow_tools": ["read_file"]},
			"max_sessions": 2,
			"mode": "full-access",
			"config_options": {"model": "[\"tokenbroad\",\"deepseek-flash-1017\"]"},
			"env": {"BAD-NAME": "dropped", "GOOD": "kept"}
		}}}
	}}`))
	queen, ok := config.Agents["queen_acp"]
	if !ok || queen.Kind != KindACP {
		t.Fatalf("agent = %+v, ok = %v", queen, ok)
	}
	if len(queen.Command) != 2 || queen.Command[0] != "hermes" || queen.Command[1] != "acp" {
		t.Fatalf("command = %#v", queen.Command)
	}
	if queen.ProtocolVersion != 1 || queen.MaxSessions != 2 || queen.IdleSeconds != 300 {
		t.Fatalf("acp defaults = %+v", queen)
	}
	if queen.Mode != "full-access" {
		t.Fatalf("mode = %q", queen.Mode)
	}
	if got := queen.ConfigOptions["model"]; got != `["tokenbroad","deepseek-flash-1017"]` {
		t.Fatalf("config options = %#v", queen.ConfigOptions)
	}
	if queen.Permission == nil || queen.Permission.Default != "allow" ||
		len(queen.Permission.AllowTools) != 1 || queen.Permission.AllowTools[0] != "read_file" {
		t.Fatalf("permission = %+v", queen.Permission)
	}
	if _, bad := queen.Env["BAD-NAME"]; bad || queen.Env["GOOD"] != "kept" {
		t.Fatalf("env = %#v", queen.Env)
	}
	if !config.Includes("queen_acp") {
		t.Fatal("an ACP queen takes part whatever `queens` says")
	}
}

// Parity-exempt: multi-agent runner config (gohive extension)
func TestRunnersOverrideLegacyClaudeCode(t *testing.T) {
	config := ConfigFromHive(decodeSection(t, `{"queen_mail": {
		"enabled": true,
		"runners": {"claude-code": {"queen_claude": {"name": "Runner wins"}}},
		"claude_code": {"queen_claude": {"name": "Legacy loses"}}
	}}`))
	queen := config.Agents["queen_claude"]
	if queen.Name != "Runner wins" || queen.Kind != KindClaudeCode {
		t.Fatalf("agent = %+v", queen)
	}
}

// Parity-exempt: multi-agent runner config (gohive extension)
func TestUnknownRunnerKindIsPreserved(t *testing.T) {
	config := ConfigFromHive(decodeSection(t, `{"queen_mail": {
		"enabled": true,
		"runners": {"weird": {"queen_x": {"name": "X"}}}
	}}`))
	if _, ok := config.Agents["queen_x"]; ok {
		t.Fatal("an unknown kind must not be registered")
	}
	if _, ok := config.UnknownRunners["weird"]["queen_x"]; !ok {
		t.Fatalf("unknown runners = %#v", config.UnknownRunners)
	}
}

// Parity-exempt: multi-agent runner config (gohive extension)
func TestTwoAgentKindsExchangeLetters(t *testing.T) {
	const acpQueen = "queen_acp"
	const claudeQueen = "queen_claude"
	home := newMailHome(t)
	deliverer := &fakeDeliverer{}
	config := testConfig()
	config.Agents = map[string]AgentQueen{
		acpQueen: {Kind: KindACP, ID: acpQueen, Name: "Acp"},
	}
	mail := New(home, config, deliverer)

	acpInboxes := &fakeAgentInboxes{kind: KindACP}
	acpInboxes.queenID, acpInboxes.ref = acpQueen, ConversationRefFor(KindACP, acpQueen, "conv1")
	mail.SetRuntime(Runtime{Kind: KindACP, Inboxes: acpInboxes, Runner: &fakeAgentRunner{kind: KindACP}})
	claudeInboxes := &fakeAgentInboxes{kind: KindClaudeCode}
	claudeInboxes.queenID, claudeInboxes.ref = claudeQueen, ConversationRef(claudeQueen, "conv1")
	mail.SetClaudeInboxes(claudeInboxes)
	mail.SetClaudeRunner(&fakeClaudeRunner{})

	// ACP -> Claude.
	if _, err := mail.Send(acpQueen, acpInboxes.ref, claudeQueen, "From ACP", nil); err != nil {
		t.Fatal(err)
	}
	if len(claudeInboxes.letters) != 1 || claudeInboxes.letters[0].To != claudeQueen {
		t.Fatalf("claude letters = %#v", claudeInboxes.letters)
	}

	// Claude -> ACP, in the same chain.
	if _, err := mail.Send(claudeQueen, claudeInboxes.ref, acpQueen, "From Claude", nil); err != nil {
		t.Fatal(err)
	}
	if len(acpInboxes.letters) != 1 || acpInboxes.letters[0].To != acpQueen {
		t.Fatalf("acp letters = %#v", acpInboxes.letters)
	}

	// Each kind resolves the other's conversation ref.
	if got, ok := mail.QueenOf(acpInboxes.ref); !ok || got != acpQueen {
		t.Fatalf("QueenOf(acp) = %q, %v", got, ok)
	}
	if got, ok := mail.QueenOf(claudeInboxes.ref); !ok || got != claudeQueen {
		t.Fatalf("QueenOf(claude) = %q, %v", got, ok)
	}
}
