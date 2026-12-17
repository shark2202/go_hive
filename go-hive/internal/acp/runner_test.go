package acp

// The fake agent is this test binary re-executed with an env flag; it speaks
// ACP v1 over stdin/stdout and records which methods it saw. The runner test
// drives a real queenmail.Mail through it.

import (
	"bufio"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/queenmail"
)

// Parity-exempt: ACP agent runner (gohive extension)
func TestFakeACPAgentProcess(t *testing.T) {
	if os.Getenv("GO_WANT_FAKE_ACP") != "1" {
		return
	}
	runFakeAgent()
	os.Exit(0)
}

func runFakeAgent() {
	record := os.Getenv("FAKE_ACP_RECORD")
	mode := os.Getenv("FAKE_ACP_MODE")
	scanner := bufio.NewScanner(os.Stdin)
	scanner.Buffer(make([]byte, 64*1024), maxLine)
	for scanner.Scan() {
		var message struct {
			JSONRPC string          `json:"jsonrpc"`
			ID      json.RawMessage `json:"id"`
			Method  string          `json:"method"`
			Params  json.RawMessage `json:"params"`
		}
		if err := json.Unmarshal(scanner.Bytes(), &message); err != nil {
			continue
		}
		if record != "" {
			if file, err := os.OpenFile(record, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644); err == nil {
				_, _ = file.WriteString(message.Method + "\n")
				_ = file.Close()
			}
		}
		if paramsPath := os.Getenv("FAKE_ACP_PARAMS"); paramsPath != "" && message.Method == "session/new" {
			_ = os.WriteFile(paramsPath, message.Params, 0o644)
		}
		switch message.Method {
		case "initialize":
			if mode == "init-error" {
				respondError(message.ID, "fake initialize failure")
				continue
			}
			respond(message.ID, map[string]any{
				"protocolVersion": 1,
				"agentCapabilities": map[string]any{
					"loadSession":         true,
					"sessionCapabilities": map[string]any{"resume": true},
				},
			})
		case "session/new":
			if mode == "session-error" {
				respondError(message.ID, "fake session/new failure")
				continue
			}
			respond(message.ID, map[string]any{
				"sessionId": "sess-fake-1",
				"modes": map[string]any{
					"currentModeId":  "read-only",
					"availableModes": []map[string]any{{"id": "read-only"}, {"id": "auto"}, {"id": "full-access"}},
				},
			})
		case "session/resume", "session/load":
			respond(message.ID, map[string]any{})
		case "session/set_mode":
			if mode == "set-mode-error" {
				respondError(message.ID, "fake session/set_mode failure")
				continue
			}
			respond(message.ID, map[string]any{})
		case "session/set_config_option":
			if mode == "set-config-error" {
				respondError(message.ID, "fake session/set_config_option failure")
				continue
			}
			respond(message.ID, map[string]any{})
		case "session/prompt":
			switch mode {
			case "prompt-error":
				respondError(message.ID, "fake prompt failure")
				continue
			case "refusal":
				respond(message.ID, map[string]any{"stopReason": "refusal"})
				continue
			case "cancelled":
				respond(message.ID, map[string]any{"stopReason": "cancelled"})
				continue
			case "exit":
				os.Exit(3)
			case "prompt-hang":
				// Stay alive without answering; the runner's timeout must
				// cancel and kill this process.
				continue
			}
			notify("session/update", map[string]any{
				"sessionId": "sess-fake-1",
				"update": map[string]any{
					"sessionUpdate": "agent_message_chunk",
					"content":       map[string]any{"type": "text", "text": "Fake reply."},
				},
			})
			respond(message.ID, map[string]any{"stopReason": "end_turn"})
		}
	}
}

func respond(id json.RawMessage, result any) {
	body, _ := json.Marshal(map[string]any{"jsonrpc": "2.0", "id": json.RawMessage(id), "result": result})
	_, _ = os.Stdout.Write(append(body, '\n'))
}

func respondError(id json.RawMessage, message string) {
	body, _ := json.Marshal(map[string]any{
		"jsonrpc": "2.0",
		"id":      json.RawMessage(id),
		"error":   map[string]any{"code": -32603, "message": message},
	})
	_, _ = os.Stdout.Write(append(body, '\n'))
}

func notify(method string, params any) {
	body, _ := json.Marshal(map[string]any{"jsonrpc": "2.0", "method": method, "params": params})
	_, _ = os.Stdout.Write(append(body, '\n'))
}

type fakeDeliverer struct {
	mu      sync.Mutex
	replies []string
}

func (f *fakeDeliverer) Deliver(_ context.Context, toQueen, writer, fromRef string, letter queenmail.Letter) (string, error) {
	return "session_" + toQueen, nil
}

func (f *fakeDeliverer) DeliverReply(_ context.Context, replyTo, queenID, writer string, letter queenmail.Letter) (string, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.replies = append(f.replies, letter.Text)
	return replyTo, nil
}

func (f *fakeDeliverer) wait(t *testing.T, count int) []string {
	t.Helper()
	return f.waitWithin(t, count, 15*time.Second)
}

func (f *fakeDeliverer) waitWithin(t *testing.T, count int, timeout time.Duration) []string {
	t.Helper()
	deadline := time.Now().Add(timeout)
	for time.Now().Before(deadline) {
		f.mu.Lock()
		if len(f.replies) >= count {
			out := append([]string(nil), f.replies...)
			f.mu.Unlock()
			return out
		}
		f.mu.Unlock()
		time.Sleep(10 * time.Millisecond)
	}
	t.Fatalf("timed out waiting for %d replies", count)
	return nil
}

const acpQueen = "queen_acp"

func newACPHarness(t *testing.T) (*queenmail.Mail, *Store, *fakeDeliverer, string, *Runner) {
	t.Helper()
	return newACPHarnessWithEnv(t, nil)
}

func newACPHarnessWithEnv(t *testing.T, extraEnv map[string]string) (*queenmail.Mail, *Store, *fakeDeliverer, string, *Runner) {
	t.Helper()
	return newACPHarnessWithQueen(t, func(queen *queenmail.AgentQueen) {
		for key, value := range extraEnv {
			queen.Env[key] = value
		}
	})
}

func newACPHarnessWithQueen(t *testing.T, mutate func(*queenmail.AgentQueen)) (*queenmail.Mail, *Store, *fakeDeliverer, string, *Runner) {
	t.Helper()
	return newACPHarnessConfigured(t, mutate, nil)
}

func newACPHarnessConfigured(t *testing.T, mutate func(*queenmail.AgentQueen), mutateConfig func(*queenmail.Config)) (*queenmail.Mail, *Store, *fakeDeliverer, string, *Runner) {
	t.Helper()
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	record := filepath.Join(t.TempDir(), "methods.log")
	deliverer := &fakeDeliverer{}
	agent := queenmail.AgentQueen{
		Kind:           queenmail.KindACP,
		ID:             acpQueen,
		Name:           "Acp",
		Command:        []string{os.Args[0], "-test.run=TestFakeACPAgentProcess"},
		Cwd:            t.TempDir(),
		TimeoutMinutes: 1,
		Env: map[string]string{
			"GO_WANT_FAKE_ACP": "1",
			"FAKE_ACP_RECORD":  record,
			"FAKE_ACP_PARAMS":  record + ".params",
		},
	}
	if mutate != nil {
		mutate(&agent)
	}
	config := queenmail.Config{
		Enabled:    true,
		Queens:     []string{"queen_ava"},
		DailyLimit: queenmail.DefaultDailyLimit,
		MaxDepth:   queenmail.DefaultMaxDepth,
		Agents:     map[string]queenmail.AgentQueen{acpQueen: agent},
	}
	if mutateConfig != nil {
		mutateConfig(&config)
	}
	writeQueenProfile(t, home.Root, "queen_ava", "Ava")
	mail := queenmail.New(home, config, deliverer)
	store := NewStore(home)
	runner := NewRunner(mail, store)
	mail.SetRuntime(queenmail.Runtime{Kind: queenmail.KindACP, Inboxes: store, Runner: runner})
	mail.SetBaseURL("http://127.0.0.1:9")
	t.Cleanup(runner.Close)
	return mail, store, deliverer, record, runner
}

func writeQueenProfile(t *testing.T, root, queenID, name string) {
	t.Helper()
	dir := filepath.Join(root, "queens", queenID)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dir, "profile.yaml"), []byte("name: "+name+"\ntitle: T\n"), 0o644); err != nil {
		t.Fatal(err)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestAnACPQueenRunsATurnAndReplies(t *testing.T) {
	mail, store, deliverer, _, _ := newACPHarness(t)
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello ACP", nil); err != nil {
		t.Fatal(err)
	}
	replies := deliverer.wait(t, 1)
	if !strings.Contains(replies[0], "Fake reply.") {
		t.Fatalf("reply = %q", replies[0])
	}
	conversations := store.Conversations(acpQueen)
	if len(conversations) != 1 || !conversations[0].Started {
		t.Fatalf("conversations = %+v", conversations)
	}
	entries := ReadTranscript(store.TranscriptFile(acpQueen, conversations[0].ConversationID))
	if len(entries) < 3 {
		t.Fatalf("transcript = %+v", entries)
	}
	if entries[0].Kind != "letter" || entries[len(entries)-1].Kind != "done" {
		t.Fatalf("transcript kinds = %+v", entries)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestACPQueenAppliesConfiguredSessionOptions(t *testing.T) {
	mail, _, deliverer, record, _ := newACPHarnessWithQueen(t, func(queen *queenmail.AgentQueen) {
		queen.ConfigOptions = map[string]string{"model": `["tokenbroad","deepseek-flash-1017"]`}
	})
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello ACP", nil); err != nil {
		t.Fatal(err)
	}
	deliverer.wait(t, 1)
	data, err := os.ReadFile(record)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(data), "session/set_config_option") {
		t.Fatalf("methods = %s", data)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestHerSessionIsResumedAfterRestart(t *testing.T) {
	mail, store, deliverer, record, oldRunner := newACPHarness(t)
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "First", nil); err != nil {
		t.Fatal(err)
	}
	deliverer.wait(t, 1)
	// Stop the runner (but not Mail, whose limiter must stay open), then
	// register a fresh one: a restart.
	oldRunner.Close()
	runner := NewRunner(mail, store)
	mail.SetRuntime(queenmail.Runtime{Kind: queenmail.KindACP, Inboxes: store, Runner: runner})
	t.Cleanup(runner.Close)

	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Second", nil); err != nil {
		t.Fatal(err)
	}
	deliverer.wait(t, 2)
	data, err := os.ReadFile(record)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(data), "session/resume") {
		t.Fatalf("methods = %s", data)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestPermissionDecisionDefaultsToDeny(t *testing.T) {
	request := PermissionRequestParams{
		ToolCall: ToolCallRef{Title: "terminal"},
		Options: []PermissionOption{
			{OptionID: "a", Kind: "allow_once"},
			{OptionID: "r", Kind: "reject_once"},
		},
	}
	option, decision := Decide(&queenmail.PermissionPolicy{Default: "deny"}, request)
	if option != "r" || decision != "denied" {
		t.Fatalf("option = %q, decision = %q", option, decision)
	}
	option, decision = Decide(&queenmail.PermissionPolicy{
		Default: "deny", AllowTools: []string{"terminal"}, AllowOptionKinds: []string{"allow_once"},
	}, request)
	if option != "a" || decision != "allowed" {
		t.Fatalf("option = %q, decision = %q", option, decision)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestFSPathsStayInsideWorkspace(t *testing.T) {
	root := t.TempDir()
	if _, ok := safePath(root, "../escape"); ok {
		t.Fatal("traversal must be rejected")
	}
	if _, ok := safePath(root, "inside.txt"); !ok {
		t.Fatal("an inside path must be accepted")
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestAnAgentThatCantStartTellsTheWriter(t *testing.T) {
	mail, _, deliverer, _, _ := newACPHarnessWithQueen(t, func(queen *queenmail.AgentQueen) {
		queen.Command = []string{filepath.Join(t.TempDir(), "missing-acp-agent")}
	})
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello", nil); err != nil {
		t.Fatal(err)
	}
	reply := deliverer.wait(t, 1)[0]
	if !strings.HasPrefix(reply, "(Her reply failed: ACP agent couldn't start:") {
		t.Fatalf("reply = %q", reply)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestAnAgentThatFailsTheTurnTellsTheWriter(t *testing.T) {
	mail, _, deliverer, _, _ := newACPHarnessWithEnv(t, map[string]string{"FAKE_ACP_MODE": "prompt-error"})
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello", nil); err != nil {
		t.Fatal(err)
	}
	reply := deliverer.wait(t, 1)[0]
	if !strings.Contains(reply, "ACP agent ended with") {
		t.Fatalf("reply = %q", reply)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestAnAgentThatRefusesTellsTheWriter(t *testing.T) {
	mail, _, deliverer, _, _ := newACPHarnessWithEnv(t, map[string]string{"FAKE_ACP_MODE": "refusal"})
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello", nil); err != nil {
		t.Fatal(err)
	}
	reply := deliverer.wait(t, 1)[0]
	if !strings.Contains(reply, "the ACP agent refused") {
		t.Fatalf("reply = %q", reply)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestACancelledTurnTellsTheWriter(t *testing.T) {
	mail, _, deliverer, _, _ := newACPHarnessWithEnv(t, map[string]string{"FAKE_ACP_MODE": "cancelled"})
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello", nil); err != nil {
		t.Fatal(err)
	}
	reply := deliverer.wait(t, 1)[0]
	if !strings.Contains(reply, "her turn was cancelled") {
		t.Fatalf("reply = %q", reply)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestANonZeroExitTellsTheWriter(t *testing.T) {
	mail, _, deliverer, _, _ := newACPHarnessWithEnv(t, map[string]string{"FAKE_ACP_MODE": "exit"})
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello", nil); err != nil {
		t.Fatal(err)
	}
	reply := deliverer.wait(t, 1)[0]
	if !strings.Contains(reply, "ACP agent ended with") {
		t.Fatalf("reply = %q", reply)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestAnUnwritableTranscriptTellsTheWriter(t *testing.T) {
	mail, store, deliverer, _, _ := newACPHarness(t)
	if err := os.MkdirAll(store.Home(acpQueen), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(store.Home(acpQueen), "transcript"), []byte("not a directory"), 0o644); err != nil {
		t.Fatal(err)
	}
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello", nil); err != nil {
		t.Fatal(err)
	}
	reply := deliverer.wait(t, 1)[0]
	if !strings.Contains(reply, "ACP session couldn't start") {
		t.Fatalf("reply = %q", reply)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestATurnThatRunsOutOfTimeTellsTheWriterAndCancels(t *testing.T) {
	old := turnTimeout
	turnTimeout = func(queenmail.AgentQueen) time.Duration { return 300 * time.Millisecond }
	t.Cleanup(func() { turnTimeout = old })

	mail, _, deliverer, record, _ := newACPHarnessWithEnv(t, map[string]string{"FAKE_ACP_MODE": "prompt-hang"})
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello", nil); err != nil {
		t.Fatal(err)
	}
	reply := deliverer.wait(t, 1)[0]
	if !strings.Contains(reply, "her turn ran out of time") {
		t.Fatalf("reply = %q", reply)
	}
	methods, err := os.ReadFile(record)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(methods), "session/cancel") {
		t.Fatalf("methods = %s, want session/cancel before the kill", methods)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestTurnEnvDropsHiveAndProviderSecrets(t *testing.T) {
	t.Setenv("HIVE_CREDENTIAL_KEY", "hive-secret")
	t.Setenv("HIVE_QUEEN_MAIL_TOKEN", "mail-token")
	t.Setenv("ANTHROPIC_API_KEY", "anthropic-secret")
	t.Setenv("ANTHROPIC_AUTH_TOKEN", "anthropic-token")
	t.Setenv("OPENAI_API_KEY", "openai-secret")
	env := turnEnv(queenmail.AgentQueen{ID: acpQueen, Env: map[string]string{"CUSTOM_OK": "yes"}})
	joined := strings.Join(env, "\n")
	for _, secret := range []string{
		"HIVE_CREDENTIAL_KEY", "HIVE_QUEEN_MAIL_TOKEN",
		"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY",
	} {
		if strings.Contains(joined, secret) {
			t.Fatalf("turnEnv leaked %s: %v", secret, env)
		}
	}
	if !strings.Contains(joined, "CUSTOM_OK=yes") {
		t.Fatalf("the configured env must be passed through: %v", env)
	}
	if !strings.Contains(joined, "PATH=") {
		t.Fatalf("PATH must be inherited: %v", env)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestIdentityNoteCarriesNameAndSystemPrompt(t *testing.T) {
	note := identityNote(queenmail.AgentQueen{ID: acpQueen, Name: "Acp", SystemPrompt: "Be brief."})
	if !strings.Contains(note, "Acp") || !strings.Contains(note, "Be brief.") {
		t.Fatalf("identity note = %q", note)
	}
}

// TestHermesRealTurn is the opt-in real-agent smoke: it needs a configured
// Hermes and may spend a model call. Run with HIVE_ACP_REAL=1.
//
// Parity-exempt: ACP agent runner (gohive extension)
func TestHermesRealTurn(t *testing.T) {
	if os.Getenv("HIVE_ACP_REAL") != "1" {
		t.Skip("set HIVE_ACP_REAL=1 to run a real Hermes turn")
	}
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	writeQueenProfile(t, home.Root, "queen_ava", "Ava")
	deliverer := &fakeDeliverer{}
	config := queenmail.Config{
		Enabled:    true,
		Queens:     []string{"queen_ava"},
		DailyLimit: queenmail.DefaultDailyLimit,
		MaxDepth:   queenmail.DefaultMaxDepth,
		Agents: map[string]queenmail.AgentQueen{
			acpQueen: {
				Kind:           queenmail.KindACP,
				ID:             acpQueen,
				Name:           "Hermes",
				Command:        []string{"hermes", "acp"},
				Cwd:            t.TempDir(),
				TimeoutMinutes: 3,
			},
		},
	}
	mail := queenmail.New(home, config, deliverer)
	store := NewStore(home)
	runner := NewRunner(mail, store)
	mail.SetRuntime(queenmail.Runtime{Kind: queenmail.KindACP, Inboxes: store, Runner: runner})
	t.Cleanup(runner.Close)

	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Please reply with exactly: pong.", nil); err != nil {
		t.Fatal(err)
	}
	deadline := time.Now().Add(5 * time.Minute)
	for time.Now().Before(deadline) {
		deliverer.mu.Lock()
		if len(deliverer.replies) > 0 {
			reply := deliverer.replies[0]
			deliverer.mu.Unlock()
			t.Logf("Hermes replied: %q", reply)
			if strings.HasPrefix(reply, "(Her reply failed:") {
				t.Fatalf("real turn failed: %s", reply)
			}
			return
		}
		deliverer.mu.Unlock()
		time.Sleep(200 * time.Millisecond)
	}
	t.Fatal("timed out waiting for Hermes")
}

// TestHermesConfiguredFromJSON is the config-driven acceptance path: the ACP
// queen comes from configuration.json, not a hand-built Config. Opt-in.
// Parity-exempt: ACP agent runner (gohive extension)
func TestHermesConfiguredFromJSON(t *testing.T) {
	if os.Getenv("HIVE_ACP_REAL") != "1" {
		t.Skip("set HIVE_ACP_REAL=1 to run a real Hermes turn")
	}
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	writeQueenProfile(t, home.Root, "queen_ava", "Ava")
	if err := os.WriteFile(home.ConfigurationFile(), []byte(`{
  "queen_mail": {
    "enabled": true,
    "queens": ["queen_ava"],
    "runners": {"acp": {"queen_hermes": {
      "name": "Hermes",
      "command": ["hermes", "acp"],
      "timeout_minutes": 3
    }}}
  }
}`), 0o644); err != nil {
		t.Fatal(err)
	}
	config := queenmail.LoadConfig(home)
	if _, ok := config.Agents["queen_hermes"]; !ok {
		t.Fatalf("configuration.json did not yield the ACP agent: %+v", config.Agents)
	}
	deliverer := &fakeDeliverer{}
	mail := queenmail.New(home, config, deliverer)
	store := NewStore(home)
	runner := NewRunner(mail, store)
	mail.SetRuntime(queenmail.Runtime{Kind: queenmail.KindACP, Inboxes: store, Runner: runner})
	t.Cleanup(runner.Close)

	if _, err := mail.Send("queen_ava", "session_ava", "queen_hermes", "Please reply with exactly: pong.", nil); err != nil {
		t.Fatal(err)
	}
	deadline := time.Now().Add(5 * time.Minute)
	for time.Now().Before(deadline) {
		deliverer.mu.Lock()
		if len(deliverer.replies) > 0 {
			reply := deliverer.replies[0]
			deliverer.mu.Unlock()
			t.Logf("Hermes replied: %q", reply)
			if strings.HasPrefix(reply, "(Her reply failed:") {
				t.Fatalf("real turn failed: %s", reply)
			}
			return
		}
		deliverer.mu.Unlock()
		time.Sleep(200 * time.Millisecond)
	}
	t.Fatal("timed out waiting for Hermes")
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestHermesResumesAfterRunnerRestart(t *testing.T) {
	if os.Getenv("HIVE_ACP_REAL") != "1" {
		t.Skip("set HIVE_ACP_REAL=1 to run a real Hermes restart")
	}
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	writeQueenProfile(t, home.Root, "queen_ava", "Ava")
	deliverer := &fakeDeliverer{}
	config := queenmail.Config{
		Enabled:    true,
		Queens:     []string{"queen_ava"},
		DailyLimit: queenmail.DefaultDailyLimit,
		MaxDepth:   queenmail.DefaultMaxDepth,
		Agents: map[string]queenmail.AgentQueen{
			acpQueen: {
				Kind:           queenmail.KindACP,
				ID:             acpQueen,
				Name:           "Hermes",
				Command:        []string{"hermes", "acp"},
				Cwd:            t.TempDir(),
				TimeoutMinutes: 3,
			},
		},
	}
	mail := queenmail.New(home, config, deliverer)
	store := NewStore(home)
	runner := NewRunner(mail, store)
	mail.SetRuntime(queenmail.Runtime{Kind: queenmail.KindACP, Inboxes: store, Runner: runner})

	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Please reply with exactly: first.", nil); err != nil {
		t.Fatal(err)
	}
	deliverer.waitWithin(t, 1, 5*time.Minute)
	conversations := store.Conversations(acpQueen)
	if len(conversations) != 1 || conversations[0].ProviderSessionID == "" {
		t.Fatalf("conversations = %+v", conversations)
	}
	providerSessionID := conversations[0].ProviderSessionID

	runner.Close()
	restarted := NewRunner(mail, store)
	mail.SetRuntime(queenmail.Runtime{Kind: queenmail.KindACP, Inboxes: store, Runner: restarted})
	t.Cleanup(restarted.Close)

	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Please reply with exactly: second.", nil); err != nil {
		t.Fatal(err)
	}
	deliverer.waitWithin(t, 2, 5*time.Minute)

	conversations = store.Conversations(acpQueen)
	if len(conversations) != 1 {
		t.Fatalf("conversations = %+v", conversations)
	}
	if conversations[0].ProviderSessionID != providerSessionID {
		t.Fatalf("restart replaced the provider session: %q -> %q", providerSessionID, conversations[0].ProviderSessionID)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestSessionNewReceivesTheHiveMCPServer(t *testing.T) {
	mail, _, deliverer, record, _ := newACPHarness(t)
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello", nil); err != nil {
		t.Fatal(err)
	}
	deliverer.wait(t, 1)
	data, err := os.ReadFile(record + ".params")
	if err != nil {
		t.Fatal(err)
	}
	params := string(data)
	for _, want := range []string{
		`"name":"hive"`, `"queen-mail-mcp"`,
		`"HIVE_QUEEN_MAIL_URL"`, `"http://127.0.0.1:9"`,
		`"HIVE_QUEEN_MAIL_TOKEN"`, `"HIVE_QUEEN_MAIL_FROM"`,
	} {
		if !strings.Contains(params, want) {
			t.Fatalf("session/new params missing %s: %s", want, params)
		}
	}
}

// readRecord returns everything the fake agent was asked to do.
func readRecord(t *testing.T, path string) string {
	t.Helper()
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	return string(data)
}

// TestAConfiguredModeIsSetOnANewSession proves a configured mode reaches the
// agent; Hive has no default of its own, so this is the only way one is set.
// Parity-exempt: ACP agent runner (gohive extension)
func TestAConfiguredModeIsSetOnANewSession(t *testing.T) {
	mail, _, deliverer, record, _ := newACPHarnessWithQueen(t, func(queen *queenmail.AgentQueen) {
		queen.Mode = "auto"
	})
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello", nil); err != nil {
		t.Fatal(err)
	}
	deliverer.wait(t, 1)
	if !strings.Contains(readRecord(t, record), "session/set_mode") {
		t.Fatalf("methods = %q; want session/set_mode", readRecord(t, record))
	}
}

// TestNoConfiguredModeLeavesTheAgentAlone: without `mode` the agent keeps the
// default it chose in session/new.
// Parity-exempt: ACP agent runner (gohive extension)
func TestNoConfiguredModeLeavesTheAgentAlone(t *testing.T) {
	mail, _, deliverer, record, _ := newACPHarness(t)
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello", nil); err != nil {
		t.Fatal(err)
	}
	deliverer.wait(t, 1)
	if strings.Contains(readRecord(t, record), "session/set_mode") {
		t.Fatalf("methods = %q; want no session/set_mode", readRecord(t, record))
	}
}

// TestAModeTheAgentDoesNotHaveTellsTheWriter: a typo must not silently leave
// the agent in its own mode.
// Parity-exempt: ACP agent runner (gohive extension)
func TestAModeTheAgentDoesNotHaveTellsTheWriter(t *testing.T) {
	mail, _, deliverer, _, _ := newACPHarnessWithQueen(t, func(queen *queenmail.AgentQueen) {
		queen.Mode = "does-not-exist"
	})
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello", nil); err != nil {
		t.Fatal(err)
	}
	replies := deliverer.wait(t, 1)
	for _, want := range []string{"does-not-exist", "read-only", "auto", "full-access"} {
		if !strings.Contains(replies[0], want) {
			t.Fatalf("reply = %q; want it to name %q", replies[0], want)
		}
	}
}

// TestASetModeFailureTellsTheWriter covers an agent that advertises the mode
// but refuses session/set_mode.
// Parity-exempt: ACP agent runner (gohive extension)
func TestASetModeFailureTellsTheWriter(t *testing.T) {
	mail, _, deliverer, _, _ := newACPHarnessWithQueen(t, func(queen *queenmail.AgentQueen) {
		queen.Mode = "auto"
		queen.Env["FAKE_ACP_MODE"] = "set-mode-error"
	})
	if _, err := mail.Send("queen_ava", "session_ava", acpQueen, "Hello", nil); err != nil {
		t.Fatal(err)
	}
	replies := deliverer.wait(t, 1)
	if !strings.Contains(replies[0], "session/set_mode") {
		t.Fatalf("reply = %q; want it to mention session/set_mode", replies[0])
	}
}

// realMCPTurn runs one real ACP turn against command: the agent is given
// session/new.mcpServers pointing at a built hive binary, must call list_queens
// over it (reaching a live queen-mail HTTP surface) and must reply.
func realMCPTurn(t *testing.T, command []string, label string) {
	t.Helper()
	binary := filepath.Join(t.TempDir(), "hive")
	build := exec.Command("go", "build", "-o", binary, "./cmd/hive")
	build.Dir = "../.."
	if out, err := build.CombinedOutput(); err != nil {
		t.Fatalf("build hive: %v\n%s", err, out)
	}

	var mu sync.Mutex
	var seen []string
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		seen = append(seen, r.URL.Path)
		mu.Unlock()
		if strings.HasPrefix(r.URL.Path, "/api/queen-mail/queens") {
			w.Header().Set("Content-Type", "application/json")
			_, _ = w.Write([]byte(`{"queens":[{"id":"queen_ava","name":"Ava","title":"T"}]}`))
			return
		}
		http.NotFound(w, r)
	}))
	defer server.Close()

	oldCommand := mcpCommand
	mcpCommand = func() string { return binary }
	t.Cleanup(func() { mcpCommand = oldCommand })

	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	writeQueenProfile(t, home.Root, "queen_ava", "Ava")
	deliverer := &fakeDeliverer{}
	config := queenmail.Config{
		Enabled:    true,
		Queens:     []string{"queen_ava"},
		DailyLimit: queenmail.DefaultDailyLimit,
		MaxDepth:   queenmail.DefaultMaxDepth,
		Agents: map[string]queenmail.AgentQueen{
			acpQueen: {
				Kind:           queenmail.KindACP,
				ID:             acpQueen,
				Name:           label,
				Command:        command,
				Cwd:            t.TempDir(),
				TimeoutMinutes: 3,
				Permission:     &queenmail.PermissionPolicy{Default: "allow"},
			},
		},
	}
	mail := queenmail.New(home, config, deliverer)
	store := NewStore(home)
	runner := NewRunner(mail, store)
	mail.SetRuntime(queenmail.Runtime{Kind: queenmail.KindACP, Inboxes: store, Runner: runner})
	mail.SetBaseURL(server.URL)
	t.Cleanup(runner.Close)

	if _, err := mail.Send("queen_ava", "session_ava", acpQueen,
		"Call the hive MCP tool list_queens (do not use a shell) and reply with the queen ids you see.", nil); err != nil {
		t.Fatal(err)
	}
	deadline := time.Now().Add(5 * time.Minute)
	for time.Now().Before(deadline) {
		mu.Lock()
		called := len(seen) > 0
		mu.Unlock()
		deliverer.mu.Lock()
		replied := len(deliverer.replies) > 0
		reply := ""
		if replied {
			reply = deliverer.replies[0]
		}
		deliverer.mu.Unlock()
		if called && replied {
			t.Logf("queen-mail HTTP paths: %v", seen)
			t.Logf("%s replied: %q", label, reply)
			if strings.HasPrefix(reply, "(Her reply failed:") {
				t.Fatalf("real MCP turn failed: %s", reply)
			}
			return
		}
		time.Sleep(200 * time.Millisecond)
	}
	t.Fatalf("timed out; seen=%v replies=%v", seen, deliverer.replies)
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestHermesCallsListQueensOverMCP(t *testing.T) {
	if os.Getenv("HIVE_ACP_REAL") != "1" {
		t.Skip("set HIVE_ACP_REAL=1 to run a real Hermes MCP turn")
	}
	realMCPTurn(t, []string{"hermes", "acp"}, "Hermes")
}

// TestClaudeAgentACPCallsListQueensOverMCP is the same acceptance for Claude
// Code through the agentclientprotocol adapter, which is what an ACP queen
// configured with command ["claude-agent-acp"] runs.
// Parity-exempt: ACP agent runner (gohive extension)
func TestClaudeAgentACPCallsListQueensOverMCP(t *testing.T) {
	if os.Getenv("HIVE_ACP_REAL") != "1" {
		t.Skip("set HIVE_ACP_REAL=1 to run a real claude-agent-acp MCP turn")
	}
	if _, err := exec.LookPath("claude-agent-acp"); err != nil {
		t.Skip("claude-agent-acp is not installed")
	}
	realMCPTurn(t, []string{"claude-agent-acp"}, "claude-agent-acp")
}

// TestCodexACPCallsListQueensOverMCP is the same acceptance for Codex, which
// asks session/request_permission before an MCP tool call: the configured
// permission policy must auto-approve it or the queen never writes.
// Parity-exempt: ACP agent runner (gohive extension)
func TestCodexACPCallsListQueensOverMCP(t *testing.T) {
	if os.Getenv("HIVE_ACP_REAL") != "1" {
		t.Skip("set HIVE_ACP_REAL=1 to run a real codex-acp MCP turn")
	}
	if _, err := exec.LookPath("npx"); err != nil {
		t.Skip("npx is not installed")
	}
	realMCPTurn(t, []string{"npx", "-y", "@zed-industries/codex-acp"}, "Codex")
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestGroupLetterPromptTellsHowToReplyToTheGroup(t *testing.T) {
	grouped := batchPrompt([]queenmail.Letter{{
		Kind:     queenmail.KindMessage,
		FromName: "Ava",
		From:     "queen_ava",
		Group:    "software_team",
		Text:     "hello",
	}})
	for _, want := range []string{"sent to the group", `group:software_team`} {
		if !strings.Contains(grouped, want) {
			t.Fatalf("group prompt missing %q: %s", want, grouped)
		}
	}

	single := batchPrompt([]queenmail.Letter{{
		Kind:     queenmail.KindMessage,
		FromName: "Ava",
		From:     "queen_ava",
		Text:     "hello",
	}})
	if strings.Contains(single, "sent to the group") || strings.Contains(single, "group:") {
		t.Fatalf("single prompt gained a group hint: %s", single)
	}
}

// Parity-exempt: ACP agent runner (gohive extension)
func TestAnACPQueenReceivesAGroupLetterAndReplies(t *testing.T) {
	mail, store, deliverer, _, _ := newACPHarnessConfigured(t, nil, func(config *queenmail.Config) {
		config.Groups = map[string][]string{"team": {acpQueen}}
	})
	result, err := mail.Send("queen_ava", "session_ava", "group:team", "Team update", nil)
	if err != nil {
		t.Fatal(err)
	}
	if result["group"] != "team" {
		t.Fatalf("result = %#v", result)
	}
	delivered, _ := result["delivered"].([]map[string]any)
	if len(delivered) != 1 || delivered[0]["to"] != acpQueen {
		t.Fatalf("delivered = %#v", result["delivered"])
	}
	replies := deliverer.wait(t, 1)
	if !strings.Contains(replies[0], "Fake reply.") {
		t.Fatalf("reply = %q", replies[0])
	}
	conversations := store.Conversations(acpQueen)
	if len(conversations) != 1 {
		t.Fatalf("conversations = %+v", conversations)
	}
	var letter string
	for _, entry := range ReadTranscript(store.TranscriptFile(acpQueen, conversations[0].ConversationID)) {
		if entry.Kind == "letter" {
			letter = entry.Text
		}
	}
	for _, want := range []string{"sent to the group", "group:team"} {
		if !strings.Contains(letter, want) {
			t.Fatalf("group letter prompt missing %q: %q", want, letter)
		}
	}
}
