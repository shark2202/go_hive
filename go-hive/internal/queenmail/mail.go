package queenmail

import (
	"context"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"log"
	"sort"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/queen"
)

// LettersKept is how many return addresses are remembered (a reply goes back
// where the letter it answers came from).
const LettersKept = 2000

// DrainGrace bounds one drain of the queue: a queen that never comes back (or
// a deliverer that ignores its context) must not hold the process open. The
// durable queue is what makes a short bound safe — letters that still fail are
// retried by the next start (SetBaseURL kicks that drain).
const DrainGrace = 2 * time.Second

// HiveDeliverer is the port the server adapter fills: it hands a letter to a
// queen run by Hive, in her session with the writer.
type HiveDeliverer interface {
	// Deliver returns the id of the session the letter landed in.
	Deliver(ctx context.Context, toQueen, writer, fromRef string, letter Letter) (string, error)
	// DeliverReply returns the writer's session the reply landed in, or
	// "replyTo" when no live session could be found.
	DeliverReply(ctx context.Context, replyTo, queenID, writer string, letter Letter) (string, error)
}

// Mail is the queen-mail service behind the routes and, later, the
// message_queen tools. One per server.
type Mail struct {
	home      hivehome.Home
	config    Config
	store     *Store
	queue     *Queue
	claude    ClaudeInboxes
	deliverer HiveDeliverer
	secret    []byte

	// baseURL is where a Claude Code queen's runs reach this server; the serve
	// entry point sets it once it listens (upstream QueenMail.base_url).
	baseURL string
	// claudeRunner turns the letters waiting for a Claude Code queen into
	// `claude -p` turns. Nil leaves those letters waiting.
	claudeRunner ClaudeRunner
	// runtimes holds every kind's inboxes and runner (registry); Claude's
	// historical fields above are merged in as the compatibility path.
	runtimes map[string]Runtime
	// limiter bounds concurrent turns across every runner kind.
	limiter *TurnLimiter

	mu          sync.Mutex
	day         string
	sent        map[string]int
	letters     map[string]string
	letterOrder []string
	routes      map[string]string
	causes      map[string]*Cause
	// inFlight holds the letters a caller is delivering right now. A
	// concurrent drain skips them: the sender acks its own letter, and handing
	// it over twice would put the same text in the target's conversation twice.
	inFlight map[string]bool

	// flushMu makes one drain of the queue run at a time. Two passes would
	// read the same queued letters and hand each of them to its target twice;
	// the per-thread locks in the server adapter serialize one thread, not the
	// queue file.
	flushMu sync.Mutex
	// draining marks the background drain KickDrain started, so a second kick
	// is a no-op rather than a second goroutine over the same queue.
	draining atomic.Bool

	now   func() time.Time
	newID func() string
}

// New builds the service. A nil deliverer leaves delivery to Hive queens
// unavailable ("X can't take letters now"), which is what a build without a
// queen runtime reports rather than pretending the letter landed.
func New(home hivehome.Home, config Config, deliverer HiveDeliverer) *Mail {
	if config.DailyLimit < 1 {
		config.DailyLimit = DefaultDailyLimit
	}
	if config.MaxDepth < 1 {
		config.MaxDepth = DefaultMaxDepth
	}
	if config.MaxParallelTurns < 1 {
		config.MaxParallelTurns = DefaultMaxParallelTurns
	}
	if config.Groups == nil {
		config.Groups = map[string][]string{}
	}
	if config.GroupLimitMode != GroupLimitPerRecipient {
		config.GroupLimitMode = GroupLimitPerSend
	}
	config = config.normalized()
	store := NewStore(home.QueensDir())
	return &Mail{
		home:      home,
		config:    config,
		store:     store,
		queue:     NewQueue(store),
		deliverer: deliverer,
		secret:    newSecret(),
		runtimes:  map[string]Runtime{},
		limiter:   NewTurnLimiter(config.MaxParallelTurns),
		sent:      map[string]int{},
		letters:   map[string]string{},
		routes:    map[string]string{},
		causes:    map[string]*Cause{},
		inFlight:  map[string]bool{},
		now:       time.Now,
		newID:     NewHopID,
	}
}

// Config is the configuration the service runs with.
func (m *Mail) Config() Config { return m.config }

// Store is the letter store the service writes through.
func (m *Mail) Store() *Store { return m.store }

// Queue is the pending-delivery queue.
func (m *Mail) Queue() *Queue { return m.queue }

// AcquireTurn takes one global turn slot, shared by every runner kind.
func (m *Mail) AcquireTurn(ctx context.Context) error {
	if m == nil || m.limiter == nil {
		return nil
	}
	return m.limiter.Acquire(ctx)
}

// ReleaseTurn returns one global turn slot; safe after Close.
func (m *Mail) ReleaseTurn() {
	if m == nil {
		return
	}
	m.limiter.Release()
}

// CloseLimiter wakes every AcquireTurn waiter and makes later ones fail with
// ErrMailClosed. It is idempotent.
func (m *Mail) CloseLimiter() {
	if m == nil {
		return
	}
	m.limiter.Close()
}

// Claude is the conversations and inboxes of the Claude Code queens.
func (m *Mail) Claude() ClaudeInboxes { return m.claude }

// SetClaudeInboxes attaches the conversations and inboxes of the queens run
// by Claude Code: a letter to one of them lands in her conversation with the
// writer. Without it such a letter waits, as with a missing deliverer.
func (m *Mail) SetClaudeInboxes(inboxes ClaudeInboxes) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.claude = inboxes
}

// SetBaseURL records where a Claude Code queen's runs reach this server, and
// catches up on letters already waiting for her. The serve entry point calls
// it once it listens; before that, a turn runs without the hive MCP server.
func (m *Mail) SetBaseURL(url string) {
	m.mu.Lock()
	m.baseURL = url
	m.mu.Unlock()
	for _, runtime := range m.Runtimes() {
		runtime.Runner.NotifyAll()
	}
	// The server can serve turns now: this is the moment letters left in the
	// durable queue by the previous run (or by a queen that was away) can
	// land. Non-blocking, so a listen never waits on delivery.
	m.KickDrain()
}

// BaseURL is where a Claude Code queen's runs reach this server, or "" while
// there is no address.
func (m *Mail) BaseURL() string {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.baseURL
}

// SetClaudeRunner attaches the runner that turns the letters waiting for a
// Claude Code queen into `claude -p` turns.
func (m *Mail) SetClaudeRunner(runner ClaudeRunner) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.claudeRunner = runner
}

// ClaudeRunner is the runner of the Claude Code queens, or nil when none is
// attached (letters then simply wait in her inbox).
func (m *Mail) ClaudeRunner() ClaudeRunner {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.claudeRunner
}

// Close makes one last bounded attempt to land the letters still queued, then
// stops the Claude Code queen runner. The drain runs first so a letter that
// just landed can still start its `claude -p` turn. The returned error is the
// drain's first failure: letters that still fail stay in the durable queue and
// the next start retries them. Safe on a nil Mail.
func (m *Mail) Close() error {
	if m == nil {
		return nil
	}
	var drainErr error
	if m.config.Enabled && m.queue != nil && m.queue.Len() > 0 {
		ctx, cancel := context.WithTimeout(context.Background(), DrainGrace)
		_, drainErr = m.Flush(ctx)
		cancel()
	}
	// Drain first: a letter that just landed may still start a turn. Then wake
	// blocked turn acquisitions and stop the runners in parallel (Claude
	// first, since it may hold a turn slot).
	m.CloseLimiter()
	runtimes := m.Runtimes()
	sort.SliceStable(runtimes, func(i, j int) bool {
		return runtimes[i].Kind == KindClaudeCode && runtimes[j].Kind != KindClaudeCode
	})
	var wg sync.WaitGroup
	for _, runtime := range runtimes {
		if runtime.Runner == nil {
			continue
		}
		wg.Add(1)
		go func(runner AgentRunner) {
			defer wg.Done()
			runner.Close()
		}(runtime.Runner)
	}
	done := make(chan struct{})
	go func() {
		wg.Wait()
		close(done)
	}()
	select {
	case <-done:
	case <-time.After(6 * time.Second):
		log.Printf("queen mail: close timed out waiting for runners")
		if drainErr == nil {
			drainErr = errors.New("queen mail: close timed out waiting for runners")
		}
	}
	return drainErr
}

// notifyAgent tells the target queen's runner that a letter has landed.
func (m *Mail) notifyAgent(queenID string) {
	if runtime, ok := m.RuntimeFor(queenID); ok && runtime.Runner != nil {
		runtime.Runner.Notify(queenID)
	}
}

// TokenFor is the token that lets a Claude Code run write from conversation
// ref, and from it alone.
func (m *Mail) TokenFor(ref string) string {
	mac := hmac.New(sha256.New, m.secret)
	mac.Write([]byte(ref))
	return hex.EncodeToString(mac.Sum(nil))
}

// Authorizes reports whether token is good for conversation ref.
func (m *Mail) Authorizes(ref, token string) bool {
	if ref == "" || token == "" {
		return false
	}
	return hmac.Equal([]byte(token), []byte(m.TokenFor(ref)))
}

// Correspondents lists the queens queenID may write to: every queen taking
// part but her.
func (m *Mail) Correspondents(queenID string) []map[string]any {
	out := []map[string]any{}
	if !m.config.Enabled {
		return out
	}
	for _, entry := range queen.ListQueens(m.home.QueensDir()) {
		id, _ := entry["id"].(string)
		if id == "" || id == queenID {
			continue
		}
		if _, agent := m.config.Agents[id]; agent {
			continue
		}
		if !m.config.Includes(id) {
			continue
		}
		name, _ := entry["name"].(string)
		if name == "" {
			name = id
		}
		title, _ := entry["title"].(string)
		out = append(out, map[string]any{"id": id, "name": name, "title": title})
	}
	// External agents take part whatever `queens` says. Upstream renders
	// config.claude_code.values() in the order the configuration lists them;
	// Config preserves that order (sorted ids when only the decoded map is
	// available). ACP agents join the same list once configured.
	for _, entry := range m.config.AgentQueens() {
		if entry.ID == queenID {
			continue
		}
		out = append(out, map[string]any{"id": entry.ID, "name": entry.Name, "title": entry.Title})
	}
	return out
}

// Groups lists the groups queenID may send to, sorted by name. Each group's
// members are filtered to the queens taking part and exclude queenID itself.
func (m *Mail) Groups(queenID string) []map[string]any {
	out := []map[string]any{}
	if !m.config.Enabled {
		return out
	}
	takingPart := m.takingPart()
	names := make([]string, 0, len(m.config.Groups))
	for name := range m.config.Groups {
		names = append(names, name)
	}
	sort.Strings(names)
	for _, name := range names {
		members := make([]string, 0, len(m.config.Groups[name]))
		// De-duplicate while keeping the configured order; a group is still
		// listed when filtering leaves it with no reachable members.
		seen := make(map[string]bool, len(m.config.Groups[name]))
		for _, member := range m.config.Groups[name] {
			if member == "" || member == queenID || !takingPart[member] || seen[member] {
				continue
			}
			seen[member] = true
			members = append(members, member)
		}
		out = append(out, map[string]any{"name": name, "members": members})
	}
	return out
}

// NameOf is queenID's name, as letters and replies show it.
func (m *Mail) NameOf(queenID string) string {
	if entry, ok := m.config.Agents[queenID]; ok {
		return entry.Name
	}
	if entry, ok := m.config.Claude(queenID); ok {
		return entry.Name
	}
	profile, err := queen.LoadQueenProfile(m.home.QueensDir(), queenID)
	if err != nil {
		return queenID
	}
	if name, ok := profile["name"].(string); ok && name != "" {
		return name
	}
	return queenID
}

// QueenOf names the queen behind a conversation ref, while she is configured.
func (m *Mail) QueenOf(ref string) (string, bool) {
	queenID := QueenIDOfRef(ref)
	if queenID == "" {
		return "", false
	}
	if _, configured := m.config.Agents[queenID]; !configured {
		if _, configured := m.config.Claude(queenID); !configured {
			return "", false
		}
	}
	runtime, ok := m.RuntimeForRef(ref)
	if !ok || runtime.Inboxes == nil {
		return "", false
	}
	return runtime.Inboxes.QueenOf(ref)
}

// CauseOf is what set off the turn now queued in a conversation ref.
func (m *Mail) CauseOf(ref string) *Cause {
	queenID := QueenIDOfRef(ref)
	if queenID == "" {
		return nil
	}
	if _, configured := m.config.Agents[queenID]; !configured {
		if _, configured := m.config.Claude(queenID); !configured {
			return nil
		}
	}
	runtime, ok := m.RuntimeForRef(ref)
	if !ok || runtime.Inboxes == nil {
		return nil
	}
	return runtime.Inboxes.CauseOf(ref)
}

// SendFromConversation hands a letter from a Claude Code queen's conversation
// ref to toQueen.
func (m *Mail) SendFromConversation(ref, toQueen, message string) (map[string]any, error) {
	writer, ok := m.QueenOf(ref)
	if !ok {
		return nil, &Error{Message: "This conversation isn't known to Hive"}
	}
	cause := m.CauseOf(ref)
	return m.Send(writer, ref, toQueen, message, cause)
}

// Send hands text from the queen of writer (whose latest input came from
// fromRef) to toQueen, which is a queen id or "group:<name>".
func (m *Mail) Send(writer, fromRef, toQueen, text string, cause *Cause) (map[string]any, error) {
	text = strings.TrimSpace(text)
	// A model may pad the address (" group:research"); the prefix check and the
	// queen-id lookup both want the trimmed form.
	toQueen = strings.TrimSpace(toQueen)
	takingPart := m.takingPart()
	if writer == "" || !takingPart[writer] {
		return nil, &Error{Message: "You don't take part in queen mail (queen_mail in configuration.json)"}
	}
	if text == "" {
		return nil, &Error{Message: "The message is empty"}
	}
	if name, ok := groupTarget(toQueen); ok {
		return m.sendGroup(writer, fromRef, name, text, cause, takingPart)
	}
	return m.sendOne(writer, fromRef, toQueen, text, cause, takingPart)
}

const groupTargetPrefix = "group:"

// groupTarget reports whether to addresses a group and, if so, its name.
func groupTarget(to string) (string, bool) {
	if !strings.HasPrefix(to, groupTargetPrefix) {
		return "", false
	}
	return strings.TrimSpace(strings.TrimPrefix(to, groupTargetPrefix)), true
}

// maxDepthError is the refusal a send gets when its letter chain is already at
// the configured limit. sendOne and sendGroup share it so the text stays
// identical.
func (m *Mail) maxDepthError() *Error {
	return &Error{Message: "This chain of letters already has " + strconv.Itoa(m.config.MaxDepth) +
		" hops, the most queen_mail.max_depth allows. It starts again when someone else writes to you."}
}

// dailyLimitError is the refusal a send gets when it would exceed the day's
// allowance. sendOne and sendGroup share it so the text stays identical.
func (m *Mail) dailyLimitError() *Error {
	return &Error{Message: "You've sent " + strconv.Itoa(m.config.DailyLimit) +
		" letters today, the most queen_mail.daily_limit allows"}
}

// sendOne is the single-recipient send: the checks, one letter, its delivery
// and audit.
func (m *Mail) sendOne(writer, fromRef, toQueen, text string, cause *Cause, takingPart map[string]bool) (map[string]any, error) {
	if toQueen == writer {
		return nil, &Error{Message: "That's your own id"}
	}
	if !takingPart[toQueen] {
		return nil, &Error{Message: "There's no queen " + pyReprString(toQueen) + " to write to; list_queens names them"}
	}
	causedBy, depth := causeHop(cause)
	if depth > m.config.MaxDepth {
		return nil, m.maxDepthError()
	}
	if !m.reserve(writer) {
		return nil, m.dailyLimitError()
	}

	name := m.NameOf(writer)
	hop := m.newID()
	m.rememberLetter(hop, fromRef)
	m.rememberRoute(toQueen, writer, fromRef)
	letter := Letter{
		ID:          hop,
		At:          Stamp(m.now()),
		Kind:        KindMessage,
		From:        writer,
		To:          toQueen,
		FromSession: fromRef,
		CausedBy:    causedBy,
		Depth:       depth,
		Chars:       Chars(text),
		Text:        text,
		FromName:    name,
		State:       StatePending,
	}
	// The letter is in the queue before delivery (a crash mid-delivery still
	// leaves it to retry), so mark it as being handed over: a drain another
	// caller kicked must not deliver the same letter while this Send does.
	m.markInFlight(hop)
	defer m.clearInFlight(hop)
	if err := m.queue.Enqueue(letter); err != nil {
		m.release(writer)
		return nil, err
	}

	toRef, err := m.deliver(context.Background(), letter)
	if err != nil {
		m.release(writer)
		return nil, err
	}
	letter.ToSession = toRef
	letter.State = StateDelivered
	_ = m.store.Save(letter)
	_ = m.queue.Ack(hop)
	if err := m.store.AppendAudit(letter); err != nil {
		return nil, err
	}
	m.rememberCause(toRef, hop, depth)
	// The route works right now: retry what earlier failures left waiting,
	// off this call's path so a slow target never delays the letter that
	// just landed.
	m.KickDrain()
	return map[string]any{"sent": hop, "to": toQueen, "depth": depth}, nil
}

// sendGroup fans text out to every reachable member of group name, one
// independent letter each. Delivery is best-effort: a member that fails stays
// in the durable queue and is retried by the next drain.
func (m *Mail) sendGroup(writer, fromRef, name, text string, cause *Cause, takingPart map[string]bool) (map[string]any, error) {
	configured, ok := m.config.Groups[name]
	if !ok {
		return nil, &Error{Message: "There's no group " + pyReprString(name) + "; list_queens names them"}
	}
	members := make([]string, 0, len(configured))
	seen := make(map[string]bool, len(configured))
	for _, member := range configured {
		if member == "" || member == writer || !takingPart[member] || seen[member] {
			continue
		}
		seen[member] = true
		members = append(members, member)
	}
	if len(members) == 0 {
		return nil, &Error{Message: "group " + pyReprString(name) + " has no reachable members"}
	}
	causedBy, depth := causeHop(cause)
	if depth > m.config.MaxDepth {
		return nil, m.maxDepthError()
	}
	charge := 1
	if m.config.GroupLimitMode == GroupLimitPerRecipient {
		charge = len(members)
	}
	if !m.reserveN(writer, charge) {
		return nil, m.dailyLimitError()
	}

	fromName := m.NameOf(writer)
	batch := m.newID()
	delivered := make([]map[string]any, 0, len(members))
	failed := make([]map[string]any, 0)
	for _, member := range members {
		hop := m.newID()
		m.rememberLetter(hop, fromRef)
		m.rememberRoute(member, writer, fromRef)
		letter := Letter{
			ID:          hop,
			At:          Stamp(m.now()),
			Kind:        KindMessage,
			From:        writer,
			To:          member,
			FromSession: fromRef,
			CausedBy:    causedBy,
			Depth:       depth,
			Chars:       Chars(text),
			Text:        text,
			FromName:    fromName,
			State:       StatePending,
			Group:       name,
			Batch:       batch,
		}
		m.markInFlight(hop)
		if err := m.queue.Enqueue(letter); err != nil {
			// Nothing was queued: release the mark at once.
			m.clearInFlight(hop)
			failed = append(failed, map[string]any{"to": member, "error": err.Error()})
			continue
		}
		toRef, err := m.deliver(context.Background(), letter)
		if err != nil {
			// The letter stays queued for the next drain, so this call is no
			// longer handing it over.
			m.clearInFlight(hop)
			failed = append(failed, map[string]any{"to": member, "error": err.Error()})
			continue
		}
		letter.ToSession = toRef
		letter.State = StateDelivered
		_ = m.store.Save(letter)
		if err := m.queue.Ack(hop); err != nil {
			// The queued copy may still be pending; leave the mark so a
			// concurrent drain cannot deliver it a second time.
			failed = append(failed, map[string]any{"to": member, "error": err.Error()})
			continue
		}
		// The queued copy is gone, so a concurrent drain can no longer deliver
		// it anew. Clearing here (rather than right after deliver) mirrors
		// sendOne's `defer m.clearInFlight(hop)` invariant: the letter stays
		// in flight through delivery, Save and Ack.
		m.clearInFlight(hop)
		if err := m.store.AppendAudit(letter); err != nil {
			failed = append(failed, map[string]any{"to": member, "error": err.Error()})
			continue
		}
		m.rememberCause(toRef, hop, depth)
		delivered = append(delivered, map[string]any{"to": member, "sent": hop})
	}
	m.KickDrain()
	return map[string]any{"group": name, "depth": depth, "delivered": delivered, "failed": failed}, nil
}

// deliver routes one letter: a configured Claude Code queen gets it in her
// conversation (and inbox), a Hive queen through the deliverer. ctx bounds the
// Hive delivery, so a drain can give up on a target that never answers.
func (m *Mail) deliver(ctx context.Context, letter Letter) (string, error) {
	if runtime, ok := m.RuntimeFor(letter.To); ok {
		if runtime.Inboxes == nil {
			return "", &Error{Message: letter.To + " can't take letters now"}
		}
		ref, err := runtime.Inboxes.DeliverLetter(letter.To, letter.From, letter.FromSession, letter)
		if err != nil {
			return "", err
		}
		runtime.Inboxes.SetCause(ref, &Cause{Hop: letter.ID, Depth: letter.Depth})
		if runtime.Runner != nil {
			runtime.Runner.Notify(letter.To)
		}
		return ref, nil
	}
	if _, configured := m.config.Agents[letter.To]; configured {
		return "", &Error{Message: letter.To + " can't take letters now"}
	}
	if m.deliverer == nil {
		return "", &Error{Message: letter.To + " can't take letters now"}
	}
	toRef, err := m.deliverer.Deliver(ctx, letter.To, letter.From, letter.FromSession, letter)
	if err != nil {
		return "", err
	}
	return toRef, nil
}

// DeliverReply takes text, what queenID said in her conversation/session
// fromRef with writer, to replyTo. cause is the hop that set off what she said.
func (m *Mail) DeliverReply(replyTo, queenID, writer, fromRef, text string, cause *Cause) error {
	causedBy, depth := causeHop(cause)
	if depth > m.config.MaxDepth {
		m.logDropped(KindReply, queenID, writer, fromRef, replyTo, causedBy, depth, Chars(text), "max_depth")
		return nil
	}
	if !(m.config.Includes(queenID) && m.config.Includes(writer)) {
		m.logDropped(KindReply, queenID, writer, fromRef, replyTo, causedBy, depth, Chars(text), "off")
		return nil
	}
	if replyTo == "" {
		m.logDropped(KindReply, queenID, writer, fromRef, "", causedBy, depth, Chars(text), "unreachable")
		return nil
	}
	name := m.NameOf(queenID)
	hop := m.newID()
	letter := Letter{
		ID:          hop,
		At:          Stamp(m.now()),
		Kind:        KindReply,
		From:        queenID,
		To:          writer,
		FromSession: fromRef,
		ToSession:   replyTo,
		CausedBy:    causedBy,
		Depth:       depth,
		Chars:       Chars(text),
		Text:        text,
		FromName:    name,
	}
	if IsConversationRef(replyTo) {
		runtime, ok := m.RuntimeForRef(replyTo)
		if !ok || runtime.Inboxes == nil || !runtime.Inboxes.DeliverReply(replyTo, letter) {
			m.logDropped(KindReply, queenID, writer, fromRef, replyTo, causedBy, depth, Chars(text), "unreachable")
			return nil
		}
		_ = m.store.AppendAudit(letter)
		m.notifyAgent(QueenIDOfRef(replyTo))
		return nil
	}
	if m.deliverer == nil {
		m.logDropped(KindReply, queenID, writer, fromRef, replyTo, causedBy, depth, Chars(text), "unavailable")
		return nil
	}
	toRef, err := m.deliverer.DeliverReply(context.Background(), replyTo, queenID, writer, letter)
	if err != nil {
		m.logDropped(KindReply, queenID, writer, fromRef, replyTo, causedBy, depth, Chars(text), "unavailable")
		return nil
	}
	letter.ToSession = toRef
	_ = m.store.AppendAudit(letter)
	m.rememberCause(toRef, hop, depth)
	return nil
}

// Flush retries the letters still waiting for delivery. A letter stays queued
// when its queen is still unavailable or today's limit has no room; the
// returned count is what landed now, and the error is the first failure, so a
// shutdown or a caller can report that mail is still waiting.
//
// One pass runs at a time (flushMu): a second caller waits for the running pass
// and then makes its own, so two drains never hand the same queued letter to
// its target twice. ctx is checked before each letter and bounds the Hive
// delivery, so a drain gives up instead of hanging on a queen that never
// answers.
func (m *Mail) Flush(ctx context.Context) (int, error) {
	if m == nil {
		return 0, nil
	}
	if ctx == nil {
		ctx = context.Background()
	}
	m.flushMu.Lock()
	defer m.flushMu.Unlock()
	delivered := 0
	var firstErr error
	for _, letter := range m.queue.Letters() {
		if err := ctx.Err(); err != nil {
			if firstErr == nil {
				firstErr = err
			}
			break
		}
		if letter.Kind != KindMessage {
			continue
		}
		// The letter landed but the queue acknowledgement did not; repair the
		// bookkeeping instead of handing the target the same letter twice.
		if letter.State == StateDelivered {
			_ = m.queue.Ack(letter.ID)
			continue
		}
		// A Send is handing this letter over right now; its own ack follows, so
		// delivering here would put the text in the target twice.
		if m.inFlightLetter(letter.ID) {
			continue
		}
		// A group letter was charged as a batch when it was sent; retrying it
		// must not charge again.
		if letter.Batch == "" && !m.reserve(letter.From) {
			if firstErr == nil {
				firstErr = m.dailyLimitError()
			}
			continue
		}
		toRef, err := m.deliver(ctx, letter)
		if err != nil {
			if letter.Batch == "" {
				m.release(letter.From)
			}
			if firstErr == nil {
				firstErr = err
			}
			continue
		}
		letter.ToSession = toRef
		letter.State = StateDelivered
		_ = m.store.Save(letter)
		_ = m.queue.Ack(letter.ID)
		if err := m.store.AppendAudit(letter); err != nil {
			if firstErr == nil {
				firstErr = err
			}
			continue
		}
		if letter.Batch != "" {
			m.refreshDailyCount(letter.From)
		}
		m.rememberCause(toRef, letter.ID, letter.Depth)
		delivered++
	}
	return delivered, firstErr
}

// KickDrain retries the queue in the background, once: a kick while a drain
// runs is a no-op, because that pass covers what was queued when it started
// and a letter sent since then was just attempted inline. Send and SetBaseURL
// call it — a route that just worked, or a server that just started listening,
// is the moment letters queued while their queen was away can land. It never
// blocks the caller, so no HTTP request or `hive serve` startup waits on a
// delivery; a failure is logged and the letter stays in the durable queue.
func (m *Mail) KickDrain() {
	if m == nil || m.queue == nil || !m.config.Enabled || m.queue.Len() == 0 {
		return
	}
	if !m.draining.CompareAndSwap(false, true) {
		return
	}
	go func() {
		defer m.draining.Store(false)
		ctx, cancel := context.WithTimeout(context.Background(), DrainGrace)
		defer cancel()
		if delivered, err := m.Flush(ctx); err != nil {
			log.Printf("queen mail: %d letters still waiting (%d landed): %v", m.queue.Len(), delivered, err)
		}
	}()
}

// takingPart is the set of queens who may write and be written to.
func (m *Mail) takingPart() map[string]bool {
	out := map[string]bool{}
	for _, entry := range m.Correspondents("") {
		if id, ok := entry["id"].(string); ok {
			out[id] = true
		}
	}
	return out
}

func (m *Mail) reserve(queenID string) bool {
	return m.reserveN(queenID, 1)
}

// reserveN charges count letters against queenID's daily limit. A group send
// charges once in per_send mode and once per member in per_recipient mode.
func (m *Mail) reserveN(queenID string, count int) bool {
	if count < 1 {
		count = 1
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	today := m.now().Format("2006-01-02")
	if today != m.day {
		m.day = today
		m.sent = m.store.DailyCounts(today, m.config.GroupLimitMode)
	}
	if m.sent[queenID]+count > m.config.DailyLimit {
		return false
	}
	m.sent[queenID] += count
	return true
}

// refreshDailyCount raises queenID's in-memory count to the durable one. It
// never lowers it, so a reservation held by an in-flight send (reserved but
// not yet audited) is not lost. Flush calls it after landing a batch letter,
// whose audit is written at delivery time.
func (m *Mail) refreshDailyCount(queenID string) {
	m.mu.Lock()
	defer m.mu.Unlock()
	today := m.now().Format("2006-01-02")
	durable := m.store.DailyCounts(today, m.config.GroupLimitMode)
	if today != m.day {
		m.day = today
		m.sent = durable
		return
	}
	if durable[queenID] > m.sent[queenID] {
		m.sent[queenID] = durable[queenID]
	}
}

func (m *Mail) release(queenID string) {
	m.mu.Lock()
	defer m.mu.Unlock()
	if m.sent[queenID] > 0 {
		m.sent[queenID]--
	}
}

// markInFlight records that hop is being handed to its target by a caller.
func (m *Mail) markInFlight(hop string) {
	m.mu.Lock()
	m.inFlight[hop] = true
	m.mu.Unlock()
}

// clearInFlight forgets hop, delivered or not.
func (m *Mail) clearInFlight(hop string) {
	m.mu.Lock()
	delete(m.inFlight, hop)
	m.mu.Unlock()
}

// inFlightLetter reports whether a caller is delivering hop right now.
func (m *Mail) inFlightLetter(hop string) bool {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.inFlight[hop]
}

func (m *Mail) rememberRoute(queenID, writer, fromRef string) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.routes[threadKey(queenID, writer)] = fromRef
}

func (m *Mail) rememberLetter(hop, fromRef string) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.letters[hop] = fromRef
	m.letterOrder = append(m.letterOrder, hop)
	for len(m.letterOrder) > LettersKept {
		oldest := m.letterOrder[0]
		m.letterOrder = m.letterOrder[1:]
		delete(m.letters, oldest)
	}
}

func (m *Mail) rememberCause(ref, hop string, depth int) {
	if ref == "" {
		return
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	m.causes[ref] = &Cause{Hop: hop, Depth: depth}
}

func (m *Mail) logDropped(kind, sender, recipient, fromRef, toRef string, causedBy *string, depth, chars int, reason string) {
	letter := Letter{
		ID:          m.newID(),
		At:          Stamp(m.now()),
		Kind:        kind,
		From:        sender,
		To:          recipient,
		FromSession: fromRef,
		ToSession:   toRef,
		CausedBy:    causedBy,
		Depth:       depth,
		Chars:       chars,
		Dropped:     reason,
	}
	_ = m.store.AppendAudit(letter)
}

// Error is a letter that can't be sent; the message says why, to the queen who
// tried. The server route maps it to a 400.
type Error struct{ Message string }

func (e *Error) Error() string { return e.Message }

func newSecret() []byte {
	secret := make([]byte, 32)
	if _, err := rand.Read(secret); err != nil {
		// A clock-derived secret still authenticates within one process; it is
		// weaker but never silently empty.
		sum := sha256.Sum256([]byte(time.Now().Format(time.RFC3339Nano)))
		return sum[:]
	}
	return secret
}

func causeHop(cause *Cause) (*string, int) {
	if cause == nil || cause.Hop == "" {
		return nil, 1
	}
	hop := cause.Hop
	return &hop, cause.Depth + 1
}

func threadKey(queenID, writer string) string { return queenID + "\x00" + writer }

// CauseFor is the hop that set off what was last delivered into ref, if any.
func (m *Mail) CauseFor(ref string) *Cause {
	m.mu.Lock()
	defer m.mu.Unlock()
	cause := m.causes[ref]
	if cause == nil {
		return nil
	}
	copied := *cause
	return &copied
}

// ForgetCause starts a new chain in ref: a person, a timer or a worker report
// spoke there, so the next letter sent from it is hop 1 again.
//
// Parity: framework/server/queen_mail.py::QueenMail._watch (the else branch)
func (m *Mail) ForgetCause(ref string) {
	if m == nil || ref == "" {
		return
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	delete(m.causes, ref)
}

// RouteOf is where what queenID says in her thread with writer goes when no
// newer letter says otherwise.
func (m *Mail) RouteOf(queenID, writer string) string {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.routes[threadKey(queenID, writer)]
}

// ReplyTarget is where what queenID says in sessionID goes: the session the
// letter or reply her words answer came from, else the latest return address of
// her thread with writer. "" means there is no known way back.
//
// Parity: framework/server/queen_mail.py::QueenMail._reply (reply_to lookup)
func (m *Mail) ReplyTarget(queenID, writer, sessionID string) string {
	m.mu.Lock()
	defer m.mu.Unlock()
	if cause := m.causes[sessionID]; cause != nil {
		if from := m.letters[cause.Hop]; from != "" {
			return from
		}
	}
	return m.routes[threadKey(queenID, writer)]
}
