package server

// Parity: framework/server/queen_mail.py::QueenMail (server backend)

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

	"github.com/shark2202/go_hive/go-hive/internal/acp"
	"github.com/shark2202/go_hive/go-hive/internal/atomicfs"
	"github.com/shark2202/go_hive/go-hive/internal/claudecode"
	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/queenmail"
)

// queenMailChannel is the channel name marking a queen's threads with her
// correspondents (upstream queen_mail.CHANNEL). Those sessions are channel
// sessions, so the tasks reminder source treats them as a chat app (no panel
// drift nudge).
const queenMailChannel = "queens"

// QueenMailAdapterOptions wires the queen-mail service to the server. Home and
// Manager are required; CreateSession is the same hook the session routes use,
// and nil leaves letters to stopped Hive queens undelivered rather than
// starting a session the build can't run. SessionDir is where a live session's
// meta.json lives when Session.QueenDir does not say (tests and alternate
// loaders); nil falls back to the queens directory scan.
type QueenMailAdapterOptions struct {
	Home          hivehome.Home
	Manager       *SessionManager
	CreateSession func(CreateSessionParams) (*Session, error)
	SessionDir    func(*Session) string
}

// QueenMailAdapter is the server's queen mail: the QueenMailBackend the routes
// call, backed by a queenmail.Mail and by Hive session injection.
type QueenMailAdapter struct {
	home          hivehome.Home
	manager       *SessionManager
	createSession func(CreateSessionParams) (*Session, error)
	sessionDir    func(*Session) string
	mail          *queenmail.Mail
	// claude is the conversations and inboxes of the queens run by Claude
	// Code, and claudeRunner the runner of their `claude -p` turns. The mail
	// service holds them as interfaces (queenmail must not import
	// claudecode); the adapter keeps the concrete values for the dashboard.
	claude       *claudecode.Store
	claudeRunner *claudecode.Runner
	// acp is the conversations/inboxes and runner of ACP queens, when any are
	// configured. Both are nil otherwise.
	acpStore  *acp.Store
	acpRunner *acp.Runner

	// replySubs marks the thread sessions whose words are taken back to their
	// writers: one subscription per live conversation, however many letters
	// arrive. The bus is part of the key because a resumed session gets a new
	// one. replyMu guards it.
	replyMu   sync.Mutex
	replySubs map[string]*eventbus.EventBus

	// locks serializes a thread's deliveries: one writer's letters to one
	// queen go in one at a time, so two first letters open one session, and a
	// stopped session is resumed once. Keyed like upstream's QueenMail._locks
	// ("thread:<queen>:<writer>" for a letter, the session id for a reply).
	locks keyedLocks
}

// keyedLocks hands out one mutex per key, created on first use. Upstream keeps
// the same dict of asyncio.Lock (QueenMail._locks) and never prunes it: the
// keys are thread pairs and session ids, so the map stays as small as the
// conversations the process has seen.
type keyedLocks struct {
	mu    sync.Mutex
	locks map[string]*sync.Mutex
}

// lock takes the mutex for key and returns its unlock function.
func (k *keyedLocks) lock(key string) func() {
	k.mu.Lock()
	if k.locks == nil {
		k.locks = map[string]*sync.Mutex{}
	}
	held, ok := k.locks[key]
	if !ok {
		held = &sync.Mutex{}
		k.locks[key] = held
	}
	k.mu.Unlock()
	held.Lock()
	return held.Unlock
}

func queenMailThreadKey(toQueen, writer string) string {
	return "thread:" + toQueen + ":" + writer
}

var _ QueenMailBackend = (*QueenMailAdapter)(nil)

// NewQueenMailAdapter builds the backend the queen-mail routes should be
// registered with. It never returns nil: with queen_mail off the same
// contract answers (authorized conversations get an empty list, letters are
// refused), which is what upstream does.
func NewQueenMailAdapter(options QueenMailAdapterOptions) *QueenMailAdapter {
	home := options.Home
	if home.Root == "" {
		if resolved, err := hivehome.Resolve(); err == nil {
			home = resolved
		}
	}
	adapter := &QueenMailAdapter{
		home:          home,
		manager:       options.Manager,
		createSession: options.CreateSession,
		sessionDir:    options.SessionDir,
		replySubs:     map[string]*eventbus.EventBus{},
	}
	adapter.mail = queenmail.New(home, queenmail.LoadConfig(home), adapter)
	adapter.claude = claudecode.NewStore(home)
	adapter.claudeRunner = claudecode.NewRunner(adapter.mail, adapter.claude)
	adapter.mail.SetRuntime(queenmail.Runtime{
		Kind:    queenmail.KindClaudeCode,
		Inboxes: adapter.claude,
		Runner:  adapter.claudeRunner,
	})
	if hasACPAgents(adapter.mail.Config()) {
		adapter.acpStore = acp.NewStore(home)
		adapter.acpRunner = acp.NewRunner(adapter.mail, adapter.acpStore)
		adapter.mail.SetRuntime(queenmail.Runtime{
			Kind:    queenmail.KindACP,
			Inboxes: adapter.acpStore,
			Runner:  adapter.acpRunner,
		})
	}
	return adapter
}

// Close stops the process's Claude Code queen runner: no more turns start, and
// the process trees of the running ones are killed. Queued letters get one
// bounded last delivery attempt first; the returned error says why mail is
// still waiting (the durable queue retries it on the next start).
func (a *QueenMailAdapter) Close() error {
	if a == nil || a.mail == nil {
		return nil
	}
	err := a.mail.Close()
	if err != nil {
		log.Printf("queen mail: closing with letters still queued: %v", err)
	}
	return err
}

// Mail is the service behind the adapter (tokens, inboxes, queue).
func (a *QueenMailAdapter) Mail() *queenmail.Mail {
	if a == nil {
		return nil
	}
	return a.mail
}

// ClaudeStore is the conversations and inboxes of the queens run by Claude
// Code: the dashboard reads them through the adapter.
func (a *QueenMailAdapter) ClaudeStore() *claudecode.Store {
	if a == nil {
		return nil
	}
	return a.claude
}

// ClaudeRunner runs the `claude -p` turns of the configured Claude Code
// queens; the dashboard reads its "running" marks.
func (a *QueenMailAdapter) ClaudeRunner() *claudecode.Runner {
	if a == nil {
		return nil
	}
	return a.claudeRunner
}

// ACPStore is the conversations and inboxes of the configured ACP queens.
func (a *QueenMailAdapter) ACPStore() *acp.Store {
	if a == nil {
		return nil
	}
	return a.acpStore
}

// ACPRunner runs the ACP queens' turns.
func (a *QueenMailAdapter) ACPRunner() *acp.Runner {
	if a == nil {
		return nil
	}
	return a.acpRunner
}

// TokenFor is the token a Claude Code run writes from conversation ref with.
func (a *QueenMailAdapter) TokenFor(ref string) string {
	if a == nil || a.mail == nil {
		return ""
	}
	return a.mail.TokenFor(ref)
}

// Authorizes reports whether token is good for conversation ref.
func (a *QueenMailAdapter) Authorizes(ref, token string) bool {
	if a == nil || a.mail == nil {
		return false
	}
	return a.mail.Authorizes(ref, token)
}

// QueenOf names the queen behind a conversation ref.
func (a *QueenMailAdapter) QueenOf(ref string) (string, bool) {
	if a == nil || a.mail == nil {
		return "", false
	}
	return a.mail.QueenOf(ref)
}

// Correspondents lists the queens queenID may write to.
func (a *QueenMailAdapter) Correspondents(queenID string) []map[string]any {
	if a == nil || a.mail == nil {
		return []map[string]any{}
	}
	return a.mail.Correspondents(queenID)
}

// Groups lists the groups queenID may send to.
func (a *QueenMailAdapter) Groups(queenID string) []map[string]any {
	if a == nil || a.mail == nil {
		return []map[string]any{}
	}
	return a.mail.Groups(queenID)
}

// SendFromConversation hands a letter from a Claude Code queen's conversation
// to another queen. Refusals come back as the routes' QueenMailError (400).
func (a *QueenMailAdapter) SendFromConversation(ref, toQueen, message string) (map[string]any, error) {
	if a == nil || a.mail == nil {
		return nil, &QueenMailError{Message: "This conversation isn't known to Hive"}
	}
	sent, err := a.mail.SendFromConversation(ref, toQueen, message)
	if err != nil {
		var refusal *queenmail.Error
		if errors.As(err, &refusal) {
			return nil, &QueenMailError{Message: refusal.Message}
		}
		return nil, err
	}
	return sent, nil
}

// Deliver hands a letter to a Hive queen's session with writer, opening or
// resuming that thread when it isn't live.
//
// Parity: framework/server/queen_mail.py::QueenMail._send_to_hive_queen
func (a *QueenMailAdapter) Deliver(ctx context.Context, toQueen, writer, fromRef string, letter queenmail.Letter) (string, error) {
	if a == nil || a.manager == nil {
		return "", queenMailError(toQueen + " can't take letters now")
	}
	// One writer's letters to one queen go in one at a time: two first letters
	// racing would both miss the thread and open two sessions with her.
	unlock := a.locks.lock(queenMailThreadKey(toQueen, writer))
	defer unlock()
	threadID, threadExists := a.threadOf(toQueen, writer)
	var session *Session
	if threadID != "" {
		session = a.manager.GetSession(threadID)
	}
	if session == nil {
		if a.createSession == nil {
			return "", queenMailError(toQueen + " can't take letters now")
		}
		params := CreateSessionParams{QueenName: &toQueen}
		if threadExists {
			params.QueenResumeFrom = &threadID
		}
		created, err := a.createSession(params)
		if err != nil {
			return "", queenMailError(toQueen + " can't take letters now: " + err.Error())
		}
		session = created
	}
	if session == nil {
		return "", queenMailError(toQueen + " can't take letters now")
	}
	if session.QueenName != "" && session.QueenName != toQueen {
		return "", queenMailError(toQueen + " can't take letters now")
	}
	if queenMailLocked(session) {
		return "", queenMailError(toQueen + " can't take letters now: the conversation is in a colony")
	}
	a.markThread(session, toQueen, writer, fromRef, letter.FromName)
	// Subscribe before the letter enters the turn: a fast answer must not miss
	// the events that carry it back.
	a.subscribeReplies(session, toQueen, writer)
	if err := queenMailInject(session, queenmail.LetterTextFor(letter.FromName, letter.From, letter.Group, letter.Text)); err != nil {
		return "", queenMailError(toQueen + " can't take letters now: " + err.Error())
	}
	return session.ID, nil
}

// DeliverReply hands a reply into the writer's session (resuming it when it
// stopped), so the queen whose letter is answered wakes with it.
//
// Parity: framework/server/queen_mail.py::QueenMail._reachable
func (a *QueenMailAdapter) DeliverReply(ctx context.Context, replyTo, queenID, writer string, letter queenmail.Letter) (string, error) {
	if a == nil || a.manager == nil || replyTo == "" {
		return "", queenMailError("the conversation is unreachable")
	}
	// Two replies that arrive together must resume one stopped session, not
	// open two; upstream locks the session id for the same reason.
	unlock := a.locks.lock(replyTo)
	defer unlock()
	session := a.manager.GetSession(replyTo)
	if session == nil {
		if a.createSession == nil {
			return "", queenMailError("the conversation is unreachable")
		}
		params := CreateSessionParams{QueenName: &writer, QueenResumeFrom: &replyTo}
		created, err := a.createSession(params)
		if err != nil {
			return "", queenMailError("the conversation is unreachable: " + err.Error())
		}
		session = created
	}
	if session == nil {
		return "", queenMailError("the conversation is unreachable")
	}
	if session.QueenName != "" && session.QueenName != writer {
		return "", queenMailError("the conversation is unreachable")
	}
	if queenMailLocked(session) {
		return "", queenMailError("the conversation is unreachable")
	}
	// A delivery claims the session for the channel, as upstream's
	// _host.send → _resume → _claim does; a resumed thread keeps the claim
	// from meta.json either way.
	session.SetChannel(queenMailChannel)
	if err := queenMailInject(session, queenmail.ReplyText(letter.FromName, letter.From, letter.Text)); err != nil {
		return "", queenMailError("the conversation is unreachable: " + err.Error())
	}
	return session.ID, nil
}

// threadOf finds the session writer already has with toQueen: channel
// "queens", peer writer, the newest id first.
//
// Parity: framework/server/queen_mail.py::QueenMail._thread_of
func (a *QueenMailAdapter) threadOf(toQueen, writer string) (string, bool) {
	for _, sessionsDir := range a.threadDirs(toQueen) {
		entries, err := os.ReadDir(sessionsDir)
		if err != nil {
			continue
		}
		names := make([]string, 0, len(entries))
		for _, entry := range entries {
			if entry.IsDir() {
				names = append(names, entry.Name())
			}
		}
		sort.Sort(sort.Reverse(sort.StringSlice(names)))
		for _, name := range names {
			meta := readJSONObjectOr(filepath.Join(sessionsDir, name, "meta.json"), map[string]any{})
			if queenStr(meta["channel"]) != queenMailChannel || queenStr(meta["peer"]) != writer {
				continue
			}
			if queenID := queenStr(meta["queen_id"]); queenID != "" && queenID != toQueen {
				continue
			}
			return name, true
		}
	}
	return "", false
}

func (a *QueenMailAdapter) threadDirs(toQueen string) []string {
	dirs := []string{a.home.QueenSessionsDir(toQueen)}
	// Older Go session factories wrote some queen sessions under
	// queens/default; thread meta records queen_id so those can still be
	// recognised.
	if toQueen != "default" {
		dirs = append(dirs, a.home.QueenSessionsDir("default"))
	}
	return dirs
}

// markThread records on disk what the thread is, so a restart finds it again.
// It also claims the live session for the channel, as ChannelHost._claim does
// upstream: a letter's session is a channel session while it runs, not only
// after the next resume.
//
// Parity: framework/server/channels.py::_merge_meta; ChannelHost._claim
func (a *QueenMailAdapter) markThread(session *Session, queenID, writer, fromRef, title string) {
	session.SetChannel(queenMailChannel)
	dir := a.sessionDirOf(session)
	if dir == "" {
		return
	}
	meta := readJSONObjectOr(filepath.Join(dir, "meta.json"), map[string]any{})
	meta["channel"] = queenMailChannel
	meta["peer"] = writer
	meta["reply_to"] = fromRef
	meta["queen_id"] = queenID
	if strings.TrimSpace(title) != "" {
		meta["title"] = title
		meta["title_source"] = "user"
	}
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return
	}
	_ = atomicfs.WriteJSON(filepath.Join(dir, "meta.json"), meta, 0o644)
}

func (a *QueenMailAdapter) sessionDirOf(session *Session) string {
	if session == nil {
		return ""
	}
	if session.QueenDir != "" {
		return session.QueenDir
	}
	if a.sessionDir != nil {
		if dir := a.sessionDir(session); dir != "" {
			return dir
		}
	}
	dir, err := FindQueenSessionDir(a.home, session.ID)
	if err != nil || dir == "" {
		return ""
	}
	if info, err := os.Stat(dir); err == nil && info.IsDir() {
		return dir
	}
	// The session's transcript store is created lazily; the thread record must
	// exist from the first letter or the next one opens a second session.
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return ""
	}
	return dir
}

// queenMailLocked mirrors the colony-spawned lock: the conversation went on in
// the colony, so letters can't be put back into it.
func queenMailLocked(session *Session) bool {
	if session == nil {
		return true
	}
	return session.ColonySpawned || session.SpawnedColonyID != "" || session.ColonyID != ""
}

// queenMailInject puts one message into a live session: through the chat
// runtime when that is the queen, otherwise through her queen node.
func queenMailInject(session *Session, text string) error {
	if session == nil {
		return errors.New("no session")
	}
	if session.Chat != nil {
		if err := session.Chat.InjectQueenMail(text); err != nil {
			return err
		}
		publishClientInputReceived(session, text, 0, nil)
		return nil
	}
	if found, err := injectQueenEvent(session, text, true); found {
		if err == nil {
			publishClientInputReceived(session, text, 0, nil)
		}
		return err
	}
	return errors.New("the queen isn't running")
}

func queenMailError(message string) *queenmail.Error {
	return &queenmail.Error{Message: message}
}

// subscribeReplies takes what the queen says in her thread session with writer
// back to the writer, however many letters arrive in that conversation. One
// watcher and one delivery worker per live session keeps her words in order;
// delivering inside the event handler would hold the session bus while a
// stopped writer's session starts.
//
// Parity: framework/server/queen_mail.py::QueenMail._subscribe
// Parity: framework/server/queen_mail.py::QueenMail._reply
func (a *QueenMailAdapter) subscribeReplies(session *Session, queenID, writer string) {
	if a == nil || a.mail == nil || session == nil || session.EventBus == nil {
		return
	}
	a.replyMu.Lock()
	if a.replySubs == nil {
		a.replySubs = map[string]*eventbus.EventBus{}
	}
	if a.replySubs[session.ID] == session.EventBus {
		a.replyMu.Unlock()
		return
	}
	a.replySubs[session.ID] = session.EventBus
	a.replyMu.Unlock()

	replies := make(chan string, 16)
	go func() {
		for text := range replies {
			a.deliverQueenReply(session, queenID, writer, text)
		}
	}()
	var pendingMu sync.Mutex
	pending := ""

	put := func(text string) {
		if strings.TrimSpace(text) == "" {
			return
		}
		replies <- text
	}
	flush := func() {
		pendingMu.Lock()
		text := pending
		pending = ""
		pendingMu.Unlock()
		text = strings.TrimSpace(text)
		if text == "" {
			return
		}
		if isQueenMailVisibleError(text) {
			put("(Her reply failed: " + text + ")")
			return
		}
		put(text)
	}

	session.EventBus.Subscribe(
		[]eventbus.EventType{
			eventbus.EventClientOutputDelta,
			eventbus.EventToolCallStarted,
			eventbus.EventToolCallCompleted,
			eventbus.EventLLMTurnComplete,
			eventbus.EventClientInputRequested,
			eventbus.EventExecutionFailed,
		},
		func(event *eventbus.AgentEvent) {
			data := event.Data
			switch event.Type {
			case eventbus.EventClientOutputDelta:
				if snapshot := queenStr(data["snapshot"]); snapshot != "" {
					pendingMu.Lock()
					pending = snapshot
					pendingMu.Unlock()
				}
			case eventbus.EventToolCallStarted:
				// What she wrote before a tool call is finished; an ask_user
				// question carries its own text and is not said twice.
				if queenStr(data["tool_name"]) != "ask_user" {
					flush()
				}
			case eventbus.EventToolCallCompleted:
				if queenStr(data["tool_name"]) == "attach_file" && !queenMailBool(data["is_error"]) {
					if files := queenMailAttachedFiles(queenStr(data["result"])); len(files) > 0 {
						put("(She attached: " + strings.Join(files, ", ") + ")")
					}
				}
			case eventbus.EventLLMTurnComplete:
				flush()
			case eventbus.EventClientInputRequested:
				questions, _ := data["questions"].([]map[string]any)
				if queenStr(data["park_reason"]) == "ask_user" && len(questions) > 0 {
					put(queenMailQuestionsText(questions))
				} else {
					flush()
				}
			case eventbus.EventExecutionFailed:
				flush()
				if message := queenStr(data["error"]); message != "" {
					put("(Her reply failed: " + message + ")")
				}
			}
		},
		eventbus.WithFilterStream(chatStreamID),
	)
}

// deliverQueenReply takes one thing the queen said back to the writer's
// session. A refused or unreachable delivery is logged by the mail service as a
// dropped reply, so it never disappears silently.
func (a *QueenMailAdapter) deliverQueenReply(session *Session, queenID, writer, text string) {
	replyTo := a.mail.ReplyTarget(queenID, writer, session.ID)
	if replyTo == "" {
		replyTo = queenStr(a.threadMeta(session)["reply_to"])
	}
	if err := a.mail.DeliverReply(replyTo, queenID, writer, session.ID, text, a.mail.CauseFor(session.ID)); err != nil {
		log.Printf("queen mail: %s's reply to %s not delivered: %v", queenID, writer, err)
	}
}

// threadMeta is the thread's meta.json, or an empty map when the session has no
// directory yet.
func (a *QueenMailAdapter) threadMeta(session *Session) map[string]any {
	dir := a.sessionDirOf(session)
	if dir == "" {
		return map[string]any{}
	}
	return readJSONObjectOr(filepath.Join(dir, "meta.json"), map[string]any{})
}

// queenMailQuestionsText is what the writer is told of what her correspondent
// asked, with the options a structured question carries.
//
// Parity: framework/server/queen_mail.py::_reply_text (question)
func queenMailQuestionsText(questions []map[string]any) string {
	asked := make([]string, 0, len(questions))
	for _, question := range questions {
		prompt := queenStr(question["prompt"])
		choices := ""
		if options, ok := question["options"].([]any); ok && len(options) > 0 {
			texts := make([]string, 0, len(options))
			for _, option := range options {
				texts = append(texts, fmt.Sprint(option))
			}
			choices = " (" + strings.Join(texts, " / ") + ")"
		}
		asked = append(asked, prompt+choices)
	}
	return "(She asks:) " + strings.Join(asked, "\n")
}

// queenMailAttachedFiles is the files an attach_file result published into the
// session, per the JSON summary the tool returns.
//
// Parity: framework/server/channels.py::_attached_files
func queenMailAttachedFiles(result string) []string {
	decoder := json.NewDecoder(strings.NewReader(strings.TrimSpace(result)))
	var summary map[string]any
	if err := decoder.Decode(&summary); err != nil {
		return nil
	}
	entries, _ := summary["attached"].([]any)
	files := make([]string, 0, len(entries))
	for _, entry := range entries {
		row, _ := entry.(map[string]any)
		resolved := queenStr(row["resolved"])
		if resolved == "" {
			continue
		}
		if info, err := os.Stat(resolved); err == nil && !info.IsDir() {
			files = append(files, resolved)
		}
	}
	return files
}

func hasACPAgents(config queenmail.Config) bool {
	for _, queen := range config.AgentQueens() {
		if queen.Kind == queenmail.KindACP {
			return true
		}
	}
	return false
}

func isQueenMailVisibleError(text string) bool {
	return strings.HasPrefix(strings.TrimLeft(text, " 	\r\n"), "[Error: LLM call failed: ")
}

func queenMailBool(value any) bool {
	flag, _ := value.(bool)
	return flag
}
