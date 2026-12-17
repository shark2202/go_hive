package acp

// The ACP queen runner: a per-queen FIFO of pending conversations, at most
// max_sessions live ACP processes per queen, one turn at a time per
// conversation, and a process-wide turn slot from queenmail.Mail.

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/queenmail"
)

const (
	initializeTimeout = 15 * time.Second
	sessionTimeout    = 180 * time.Second // Hermes may fetch its model catalog during session/new
	cancelGrace       = 5 * time.Second
	idleCloseDefault  = 300 * time.Second
	maxSessions       = 4
)

// turnTimeout is the per-turn bound. Tests replace it to exercise the
// timeout path without waiting a full minute.
var turnTimeout = func(queen queenmail.AgentQueen) time.Duration {
	timeout := time.Duration(queen.TimeoutMinutes) * time.Minute
	if timeout <= 0 {
		timeout = 30 * time.Minute
	}
	return timeout
}

// mcpCommand is the program Hermes starts for the hive MCP server: this
// binary, in its queen-mail-mcp mode. Tests may replace it with a built hive.
var mcpCommand = func() string {
	if executable, err := os.Executable(); err == nil && executable != "" {
		return executable
	}
	return "hive"
}

// Runner implements queenmail.AgentRunner for ACP queens.
type Runner struct {
	mail  *queenmail.Mail
	store *Store

	mu             sync.Mutex
	closed         bool
	queues         map[string][]string
	queued         map[string]bool
	running        map[string]bool
	runningByQueen map[string]int
	cancels        map[string]context.CancelFunc
	sessions       map[string]*sessionState
	idleTimers     map[string]*time.Timer
}

type sessionState struct {
	client    *Client
	sessionID string
	queenID   string
	ref       string
	queen     queenmail.AgentQueen
	lastUsed  time.Time

	mu        sync.Mutex
	sinkValue *turnSink
}

type turnSink struct {
	transcript *Transcript
	turn       string
	text       *turnText
}

func (s *turnSink) append(entry Entry) {
	if s == nil || s.transcript == nil {
		return
	}
	entry.Turn = s.turn
	_ = s.transcript.Append(entry)
}

type turnText struct {
	mu    sync.Mutex
	all   strings.Builder
	group strings.Builder
}

func (t *turnText) add(text string) {
	t.mu.Lock()
	defer t.mu.Unlock()
	t.all.WriteString(text)
	t.group.WriteString(text)
}

func (t *turnText) takeGroup() string {
	t.mu.Lock()
	defer t.mu.Unlock()
	text := t.group.String()
	t.group.Reset()
	return text
}

func (t *turnText) final() string {
	t.mu.Lock()
	defer t.mu.Unlock()
	if text := t.group.String(); text != "" {
		return text
	}
	return t.all.String()
}

// NewRunner builds the runner for a mail service and its ACP store.
func NewRunner(mail *queenmail.Mail, store *Store) *Runner {
	return &Runner{
		mail:           mail,
		store:          store,
		queues:         map[string][]string{},
		queued:         map[string]bool{},
		running:        map[string]bool{},
		runningByQueen: map[string]int{},
		cancels:        map[string]context.CancelFunc{},
		sessions:       map[string]*sessionState{},
		idleTimers:     map[string]*time.Timer{},
	}
}

func (r *Runner) Kind() string { return queenmail.KindACP }

// Notify enqueues queenID's waiting conversations and wakes the scheduler.
func (r *Runner) Notify(queenID string) {
	if r == nil || r.mail == nil {
		return
	}
	if queen, ok := r.mail.Config().Agents[queenID]; !ok || queen.Kind != queenmail.KindACP {
		return
	}
	r.mu.Lock()
	if r.closed {
		r.mu.Unlock()
		return
	}
	for _, ref := range r.store.PendingRefs(queenID) {
		if r.queued[ref] || r.running[ref] {
			continue
		}
		r.queues[queenID] = append(r.queues[queenID], ref)
		r.queued[ref] = true
	}
	r.mu.Unlock()
	r.schedule(queenID)
}

// NotifyAll catches up every configured ACP queen.
func (r *Runner) NotifyAll() {
	if r == nil || r.mail == nil {
		return
	}
	for _, queen := range r.mail.Config().AgentQueens() {
		if queen.Kind == queenmail.KindACP {
			r.Notify(queen.ID)
		}
	}
}

func (r *Runner) schedule(queenID string) {
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.closed {
		return
	}
	queen, ok := r.mail.Config().Agents[queenID]
	if !ok || queen.Kind != queenmail.KindACP {
		return
	}
	limit := queen.MaxSessions
	if limit < 1 {
		limit = maxSessions
	}
	for len(r.queues[queenID]) > 0 && r.runningByQueen[queenID] < limit {
		ref := r.queues[queenID][0]
		r.queues[queenID] = r.queues[queenID][1:]
		r.queued[ref] = false
		if r.running[ref] {
			continue
		}
		r.running[ref] = true
		r.runningByQueen[queenID]++
		ctx, cancel := context.WithCancel(context.Background())
		r.cancels[ref] = cancel
		go r.work(ctx, queenID, ref)
	}
}

func (r *Runner) work(ctx context.Context, queenID, ref string) {
	defer func() {
		r.mu.Lock()
		delete(r.running, ref)
		delete(r.cancels, ref)
		r.runningByQueen[queenID]--
		r.mu.Unlock()
		r.schedule(queenID)
	}()
	// Acquire before taking: a queued turn keeps its letters in the inbox.
	if err := r.mail.AcquireTurn(ctx); err != nil {
		return
	}
	defer r.mail.ReleaseTurn()
	batch := r.store.TakePending(ref)
	if len(batch) == 0 {
		return
	}
	conversation, ok := r.store.Find(ref)
	if !ok {
		r.logf("acp queen: no conversation %s; %d letter(s) dropped", ref, len(batch))
		return
	}
	queen, ok := r.mail.Config().Agents[conversation.QueenID]
	if !ok || queen.Kind != queenmail.KindACP {
		r.logf("acp queen %s is no longer configured; letters wait", conversation.QueenID)
		return
	}
	cause := batchCause(batch)
	r.store.SetCause(ref, cause)
	text := r.runTurn(ctx, queen, conversation, batch)
	if text == "" || ctx.Err() != nil {
		return
	}
	route := batchRoute(batch, conversation)
	if err := r.mail.DeliverReply(route, conversation.QueenID, conversation.Peer, ref, text, cause); err != nil {
		r.logf("acp queen: couldn't deliver what %s said: %v", conversation.QueenID, err)
	}
}

func (r *Runner) runTurn(ctx context.Context, queen queenmail.AgentQueen, conversation *Conversation, batch []queenmail.Letter) string {
	timeout := turnTimeout(queen)
	state, err := r.session(ctx, queen, conversation)
	if err != nil {
		return failure("ACP agent couldn't start: " + err.Error())
	}
	transcript, err := OpenTranscript(r.store.TranscriptFile(conversation.QueenID, conversation.ConversationID))
	if err != nil {
		return failure("ACP session couldn't start: " + err.Error())
	}
	defer transcript.Close()
	text := &turnText{}
	sink := &turnSink{transcript: transcript, turn: batch[len(batch)-1].ID, text: text}
	state.setSink(sink)
	defer state.setSink(nil)

	prompt := identityNote(queen) + "\n\n" + batchPrompt(batch)
	sink.append(Entry{Kind: "letter", Text: prompt})
	state.touch()

	turnCtx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()
	raw, err := state.client.Call(turnCtx, "session/prompt", PromptParams{
		SessionID: state.sessionID,
		Prompt:    []ContentBlock{{Type: "text", Text: prompt}},
	})
	if err != nil {
		if errors.Is(err, context.DeadlineExceeded) {
			r.timeoutTurn(state)
			return fmt.Sprintf("(Her reply failed: her turn ran out of time after %d min)", queen.TimeoutMinutes)
		}
		r.closeSession(state.ref)
		return failure("ACP agent ended with " + err.Error())
	}
	if group := text.takeGroup(); group != "" {
		sink.append(Entry{Kind: "text", Text: group})
	}
	var result PromptResult
	_ = json.Unmarshal(raw, &result)
	finalText := text.final()
	switch result.StopReason {
	case "", "end_turn":
		sink.append(Entry{Kind: "done", Text: finalText, StopReason: result.StopReason})
		return finalText
	case "max_tokens", "max_turn_requests":
		sink.append(Entry{Kind: "done", Text: finalText, StopReason: result.StopReason})
		return finalText + "\n\n(Her reply stopped early: " + result.StopReason + ")"
	case "refusal":
		sink.append(Entry{Kind: "error", Text: finalText, StopReason: result.StopReason})
		return failure("the ACP agent refused: " + firstNonEmpty(finalText, result.StopReason))
	case "cancelled":
		sink.append(Entry{Kind: "error", Text: finalText, StopReason: result.StopReason})
		return failure("her turn was cancelled")
	default:
		sink.append(Entry{Kind: "done", Text: finalText, StopReason: result.StopReason})
		return finalText
	}
}

func (r *Runner) timeoutTurn(state *sessionState) {
	_ = state.client.Notify("session/cancel", SessionCancelParams{SessionID: state.sessionID})
	// Give the agent the documented grace period to finish before killing its
	// process tree.
	time.Sleep(cancelGrace)
	r.closeSession(state.ref)
}

// session returns a live session, starting the process and negotiating
// new/resume/load as needed.
func (r *Runner) session(ctx context.Context, queen queenmail.AgentQueen, conversation *Conversation) (*sessionState, error) {
	r.mu.Lock()
	if state := r.sessions[conversation.Ref]; state != nil {
		r.mu.Unlock()
		return state, nil
	}
	r.mu.Unlock()
	command := queen.Command
	if len(command) == 0 {
		return nil, errors.New("no command")
	}
	cwd := queen.Cwd
	if cwd == "" {
		cwd = filepath.Join(r.store.Home(queen.ID), "workspace")
	}
	if err := os.MkdirAll(cwd, 0o755); err != nil {
		return nil, err
	}
	client, err := NewClient(command, cwd, turnEnv(queen))
	if err != nil {
		return nil, err
	}
	initCtx, cancel := context.WithTimeout(ctx, initializeTimeout)
	capabilities, err := client.Initialize(initCtx)
	cancel()
	if err != nil {
		tail := client.StderrTail()
		_ = client.Close()
		if tail != "" {
			return nil, fmt.Errorf("%w (agent stderr: %s)", err, tail)
		}
		return nil, err
	}
	client.RegisterHandler("session/request_permission", func(_ context.Context, params json.RawMessage) (any, *rpcError) {
		var request PermissionRequestParams
		_ = json.Unmarshal(params, &request)
		option, decision := Decide(queen.Permission, request)
		if sink := r.stateSink(client); sink != nil {
			sink.append(Entry{Kind: "permission", Tool: request.ToolCall.Title, OptionID: option, Decision: decision})
		}
		if decision == "cancelled" {
			return PermissionResponse{Outcome: PermissionOutcome{Outcome: "cancelled"}}, nil
		}
		return PermissionResponse{Outcome: PermissionOutcome{Outcome: "selected", OptionID: option}}, nil
	})
	registerFS(client, cwd)
	client.SetNotificationHandler(func(method string, params json.RawMessage) {
		if method != "session/update" {
			return
		}
		var update SessionUpdateParams
		if err := json.Unmarshal(params, &update); err != nil {
			return
		}
		if sink := r.stateSinkFor(conversation.Ref); sink != nil {
			applyUpdate(sink, update.Update)
		}
	})

	mcpServers := r.mcpServers(conversation)
	setupCtx, setupCancel := context.WithTimeout(ctx, sessionTimeout)
	defer setupCancel()
	sessionID := ""
	var modes *SessionModes
	resumed := false
	if conversation.Started && conversation.ProviderSessionID != "" {
		if capabilities.AgentCapabilities.SessionCapabilities.HasResume() {
			if _, err := client.Call(setupCtx, "session/resume", SessionRefParams{
				SessionID: conversation.ProviderSessionID, Cwd: cwd, MCPServers: mcpServers,
			}); err == nil {
				sessionID, resumed = conversation.ProviderSessionID, true
			}
		}
		if !resumed && (capabilities.AgentCapabilities.LoadSession || capabilities.AgentCapabilities.SessionCapabilities.HasLoad()) {
			if _, err := client.Call(setupCtx, "session/load", SessionRefParams{
				SessionID: conversation.ProviderSessionID, Cwd: cwd, MCPServers: mcpServers,
			}); err == nil {
				sessionID, resumed = conversation.ProviderSessionID, true
			}
		}
	}
	if !resumed {
		raw, err := client.Call(setupCtx, "session/new", SessionNewParams{Cwd: cwd, MCPServers: mcpServers})
		if err != nil {
			tail := client.StderrTail()
			_ = client.Close()
			if tail != "" {
				return nil, fmt.Errorf("%w (agent stderr: %s)", err, tail)
			}
			return nil, err
		}
		var result SessionNewResult
		_ = json.Unmarshal(raw, &result)
		modes = result.Modes
		if result.SessionID == "" {
			_ = client.Close()
			return nil, errors.New("session/new returned no sessionId")
		}
		sessionID = result.SessionID
		if conversation.Started {
			r.store.SetFlag(conversation.Ref, "context_reset", true)
		}
		r.store.SetProviderSessionID(conversation.Ref, sessionID)
	}
	if err := applyConfigOptions(setupCtx, client, queen, sessionID); err != nil {
		_ = client.Close()
		return nil, err
	}
	if err := applyMode(setupCtx, client, queen, sessionID, modes); err != nil {
		_ = client.Close()
		return nil, err
	}
	state := &sessionState{
		client:    client,
		sessionID: sessionID,
		queenID:   queen.ID,
		ref:       conversation.Ref,
		queen:     queen,
		lastUsed:  time.Now(),
	}
	r.mu.Lock()
	r.sessions[conversation.Ref] = state
	r.mu.Unlock()
	r.scheduleIdle(state)
	return state, nil
}

func (r *Runner) stateSink(client *Client) *turnSink {
	r.mu.Lock()
	defer r.mu.Unlock()
	for _, state := range r.sessions {
		if state.client == client {
			return state.sink()
		}
	}
	return nil
}

func (r *Runner) stateSinkFor(ref string) *turnSink {
	r.mu.Lock()
	state := r.sessions[ref]
	r.mu.Unlock()
	if state == nil {
		return nil
	}
	return state.sink()
}

func (s *sessionState) sink() *turnSink {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.sinkValue
}

func (s *sessionState) setSink(sink *turnSink) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.sinkValue = sink
}

func (s *sessionState) touch() {
	s.mu.Lock()
	s.lastUsed = time.Now()
	s.mu.Unlock()
}

func (r *Runner) scheduleIdle(state *sessionState) {
	idle := time.Duration(state.queen.IdleSeconds) * time.Second
	if idle <= 0 {
		idle = idleCloseDefault
	}
	r.mu.Lock()
	if timer := r.idleTimers[state.ref]; timer != nil {
		timer.Stop()
	}
	r.idleTimers[state.ref] = time.AfterFunc(idle, func() {
		r.mu.Lock()
		current := r.sessions[state.ref]
		r.mu.Unlock()
		if current != state {
			return
		}
		r.closeSession(state.ref)
	})
	r.mu.Unlock()
}

func (r *Runner) closeSession(ref string) {
	r.mu.Lock()
	state := r.sessions[ref]
	delete(r.sessions, ref)
	if timer := r.idleTimers[ref]; timer != nil {
		timer.Stop()
		delete(r.idleTimers, ref)
	}
	r.mu.Unlock()
	if state != nil {
		_ = state.client.Close()
	}
}

// Running reports whether a turn is running in ref.
func (r *Runner) Running(ref string) bool {
	r.mu.Lock()
	defer r.mu.Unlock()
	return r.running[ref]
}

// Close stops the runner: no new turns, waiting acquisitions are cancelled,
// and every agent process is killed with a bounded wait.
func (r *Runner) Close() {
	if r == nil {
		return
	}
	r.mu.Lock()
	if r.closed {
		r.mu.Unlock()
		return
	}
	r.closed = true
	cancels := make([]context.CancelFunc, 0, len(r.cancels))
	for _, cancel := range r.cancels {
		cancels = append(cancels, cancel)
	}
	sessions := make([]*sessionState, 0, len(r.sessions))
	for _, state := range r.sessions {
		sessions = append(sessions, state)
	}
	r.sessions = map[string]*sessionState{}
	r.idleTimers = map[string]*time.Timer{}
	r.mu.Unlock()
	for _, cancel := range cancels {
		cancel()
	}
	var wg sync.WaitGroup
	for _, state := range sessions {
		wg.Add(1)
		go func(state *sessionState) {
			defer wg.Done()
			_ = state.client.Close()
		}(state)
	}
	done := make(chan struct{})
	go func() { wg.Wait(); close(done) }()
	select {
	case <-done:
	case <-time.After(6 * time.Second):
		log.Printf("acp queen: close timed out waiting for agents")
	}
}

func (r *Runner) mcpServers(conversation *Conversation) []MCPServer {
	baseURL := r.mail.BaseURL()
	if baseURL == "" {
		return []MCPServer{}
	}
	command := mcpCommand()
	return []MCPServer{{
		Name:    "hive",
		Command: command,
		Args:    []string{"queen-mail-mcp"},
		Env: []EnvVar{
			{Name: "HIVE_QUEEN_MAIL_URL", Value: baseURL},
			{Name: "HIVE_QUEEN_MAIL_TOKEN", Value: r.mail.TokenFor(conversation.Ref)},
			{Name: "HIVE_QUEEN_MAIL_FROM", Value: conversation.Ref},
		},
	}}
}

// applyConfigOptions sets the session config options the queen names, in a
// stable order. DeepSeek Harness selects its model this way; an agent without
// configured options is left alone, so agents that do not implement
// session/set_config_option keep working.
func applyConfigOptions(ctx context.Context, client *Client, queen queenmail.AgentQueen, sessionID string) error {
	if len(queen.ConfigOptions) == 0 {
		return nil
	}
	ids := make([]string, 0, len(queen.ConfigOptions))
	for id := range queen.ConfigOptions {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	for _, id := range ids {
		if _, err := client.Call(ctx, "session/set_config_option", SetConfigOptionParams{
			SessionID: sessionID,
			ConfigID:  id,
			Value:     queen.ConfigOptions[id],
		}); err != nil {
			return fmt.Errorf("session/set_config_option %q: %w", id, err)
		}
	}
	return nil
}

// applyMode switches the session to the mode the configuration names. Agents
// pick their own default when nothing is configured, so an empty Mode leaves
// them alone; a configured mode is checked against what session/new advertised
// (only when it advertised anything).
func applyMode(ctx context.Context, client *Client, queen queenmail.AgentQueen, sessionID string, modes *SessionModes) error {
	mode := strings.TrimSpace(queen.Mode)
	if mode == "" {
		return nil
	}
	if modes != nil && len(modes.AvailableModes) > 0 {
		available := make([]string, 0, len(modes.AvailableModes))
		found := false
		for _, candidate := range modes.AvailableModes {
			available = append(available, candidate.ID)
			if candidate.ID == mode {
				found = true
			}
		}
		if !found {
			return fmt.Errorf("agent has no mode %q (available: %s)", mode, strings.Join(available, ", "))
		}
	}
	if _, err := client.Call(ctx, "session/set_mode", SetModeParams{SessionID: sessionID, ModeID: mode}); err != nil {
		return fmt.Errorf("session/set_mode %q: %w", mode, err)
	}
	return nil
}

func identityNote(queen queenmail.AgentQueen) string {
	note := "You are " + queen.Name + ", one of the queens of a Hive: agents who write to each other. Other queens write you " +
		"letters; each arrives as \"[Name(queen_id)]: text\", and so does a reply to a letter of yours. What you end " +
		"your turn with goes back to the queen this conversation is with, so just answer. To write to a queen " +
		"yourself, use list_queens and message_queen (the hive MCP server); her answer comes back later as a new " +
		"message in this conversation."
	if strings.TrimSpace(queen.SystemPrompt) != "" {
		note += "\n\n" + queen.SystemPrompt
	}
	return note
}

func batchPrompt(batch []queenmail.Letter) string {
	parts := make([]string, 0, len(batch))
	for _, letter := range batch {
		if letter.Kind == queenmail.KindReply {
			parts = append(parts, queenmail.ReplyText(letter.FromName, letter.From, letter.Text))
			continue
		}
		parts = append(parts, queenmail.LetterTextFor(letter.FromName, letter.From, letter.Group, letter.Text))
	}
	return strings.Join(parts, "\n\n")
}

func batchCause(batch []queenmail.Letter) *queenmail.Cause {
	deepest := 0
	for _, letter := range batch {
		if letter.Depth > deepest {
			deepest = letter.Depth
		}
	}
	return &queenmail.Cause{Hop: batch[len(batch)-1].ID, Depth: deepest}
}

func batchRoute(batch []queenmail.Letter, conversation *Conversation) string {
	for index := len(batch) - 1; index >= 0; index-- {
		if batch[index].FromSession != "" {
			return batch[index].FromSession
		}
	}
	return conversation.ReplyTo
}

func failure(reason string) string { return "(Her reply failed: " + reason + ")" }

func firstNonEmpty(values ...string) string {
	for _, value := range values {
		if strings.TrimSpace(value) != "" {
			return value
		}
	}
	return ""
}

func (r *Runner) logf(format string, args ...any) {
	log.Printf(format, args...)
}

// applyUpdate normalizes one session/update payload into transcript entries.
func applyUpdate(sink *turnSink, update map[string]any) {
	kind, _ := update["sessionUpdate"].(string)
	switch kind {
	case "agent_message_chunk", "agent_thought_chunk":
		text := textOf(update)
		if text == "" {
			return
		}
		if kind == "agent_thought_chunk" {
			sink.append(Entry{Kind: "thinking", Text: text})
			return
		}
		sink.text.add(text)
	case "tool_call", "tool_call_update":
		if group := sink.text.takeGroup(); group != "" {
			sink.append(Entry{Kind: "text", Text: group})
		}
		name := textOr(update, "title", "toolName", "kind")
		callID := textOr(update, "toolCallId", "callId", "id")
		status := textOr(update, "status")
		if kind == "tool_call_update" {
			// FreeHand reports a failed tool as "failed"; ACP's own vocabulary also uses "error".
			sink.append(Entry{Kind: "tool_result", Tool: name, CallID: callID, Text: textOf(update),
				Status: status, Error: status == "error" || status == "failed"})
			return
		}
		sink.append(Entry{Kind: "tool_call", Tool: name, CallID: callID, Status: status})
	case "plan":
		sink.append(Entry{Kind: "plan", Text: textOf(update)})
	case "usage":
		sink.append(Entry{Kind: "usage", Meta: update})
	}
}

func textOf(update map[string]any) string {
	if content, ok := update["content"].(map[string]any); ok {
		if text, ok := content["text"].(string); ok {
			return text
		}
	}
	// ACP tool updates carry content blocks: [{"type":"content","content":{"type":"text","text":...}}].
	// Some agents also send [{"type":"text","text":...}]. Both collapse to the text they hold.
	if blocks, ok := update["content"].([]any); ok {
		var out strings.Builder
		for _, item := range blocks {
			block, ok := item.(map[string]any)
			if !ok {
				continue
			}
			if inner, ok := block["content"].(map[string]any); ok {
				if text, ok := inner["text"].(string); ok {
					out.WriteString(text)
					continue
				}
			}
			if text, ok := block["text"].(string); ok {
				out.WriteString(text)
			}
		}
		return out.String()
	}
	if text, ok := update["text"].(string); ok {
		return text
	}
	return ""
}

func textOr(update map[string]any, keys ...string) string {
	for _, key := range keys {
		if text, ok := update[key].(string); ok && text != "" {
			return text
		}
	}
	return ""
}

// turnEnv is the inherited allowlist plus the queen's configured env. Hive's
// secrets and provider keys are never inherited.
func turnEnv(queen queenmail.AgentQueen) []string {
	inherited := map[string]bool{
		"PATH": true, "PATHEXT": true, "SYSTEMROOT": true, "SYSTEMDRIVE": true, "WINDIR": true,
		"COMSPEC": true, "OS": true, "TEMP": true, "TMP": true, "TMPDIR": true,
		"HOME": true, "USERPROFILE": true, "HOMEDRIVE": true, "HOMEPATH": true,
		"APPDATA": true, "LOCALAPPDATA": true, "PROGRAMDATA": true,
		"PROGRAMFILES": true, "PROGRAMFILES(X86)": true, "PROGRAMW6432": true,
		"COMMONPROGRAMFILES": true, "COMMONPROGRAMFILES(X86)": true,
		"NUMBER_OF_PROCESSORS": true, "PROCESSOR_ARCHITECTURE": true,
		"USERNAME": true, "USERDOMAIN": true, "USER": true, "LOGNAME": true,
		"SHELL": true, "TERM": true, "LANG": true, "LANGUAGE": true, "TZ": true,
		"HTTP_PROXY": true, "HTTPS_PROXY": true, "NO_PROXY": true, "ALL_PROXY": true,
	}
	values := map[string]string{}
	for _, entry := range os.Environ() {
		key, value, ok := strings.Cut(entry, "=")
		if !ok || key == "" {
			continue
		}
		upper := strings.ToUpper(key)
		if inherited[upper] || strings.HasPrefix(upper, "LC_") || strings.HasPrefix(upper, "XDG_") {
			values[key] = value
		}
	}
	for key, value := range queen.Env {
		values[key] = value
	}
	keys := make([]string, 0, len(values))
	for key := range values {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	env := make([]string, 0, len(keys))
	for _, key := range keys {
		env = append(env, key+"="+values[key])
	}
	return env
}

// registerFS answers fs/read_text_file and fs/write_text_file inside cwd.
func registerFS(client *Client, root string) {
	client.RegisterHandler("fs/read_text_file", func(_ context.Context, params json.RawMessage) (any, *rpcError) {
		var request struct {
			Path string `json:"path"`
		}
		if err := json.Unmarshal(params, &request); err != nil {
			return nil, &rpcError{Code: -32602, Message: "invalid params"}
		}
		path, ok := safePath(root, request.Path)
		if !ok {
			return nil, &rpcError{Code: -32001, Message: "path outside the workspace"}
		}
		data, err := os.ReadFile(path)
		if err != nil {
			return nil, &rpcError{Code: -32002, Message: err.Error()}
		}
		return map[string]any{"content": string(data)}, nil
	})
	client.RegisterHandler("fs/write_text_file", func(_ context.Context, params json.RawMessage) (any, *rpcError) {
		var request struct {
			Path    string `json:"path"`
			Content string `json:"content"`
		}
		if err := json.Unmarshal(params, &request); err != nil {
			return nil, &rpcError{Code: -32602, Message: "invalid params"}
		}
		path, ok := safePath(root, request.Path)
		if !ok {
			return nil, &rpcError{Code: -32001, Message: "path outside the workspace"}
		}
		if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
			return nil, &rpcError{Code: -32002, Message: err.Error()}
		}
		if err := os.WriteFile(path, []byte(request.Content), 0o644); err != nil {
			return nil, &rpcError{Code: -32002, Message: err.Error()}
		}
		return map[string]any{}, nil
	})
}

// safePath confines a client FS request to root, rejecting traversal and
// symlink escapes.
func safePath(root, requested string) (string, bool) {
	if requested == "" {
		return "", false
	}
	rootAbs, err := filepath.Abs(root)
	if err != nil {
		return "", false
	}
	if resolved, err := filepath.EvalSymlinks(rootAbs); err == nil {
		rootAbs = resolved
	}
	path := requested
	if !filepath.IsAbs(path) {
		path = filepath.Join(rootAbs, path)
	}
	path, err = filepath.Abs(path)
	if err != nil {
		return "", false
	}
	// Resolve the target (or its parent, for a new file) before comparing, so
	// a symlink cannot point outside the workspace.
	candidate := path
	if resolved, err := filepath.EvalSymlinks(path); err == nil {
		candidate = resolved
	} else if parent, err := filepath.EvalSymlinks(filepath.Dir(path)); err == nil {
		candidate = filepath.Join(parent, filepath.Base(path))
	}
	if candidate != rootAbs && !strings.HasPrefix(candidate, rootAbs+string(os.PathSeparator)) {
		return "", false
	}
	return candidate, true
}
