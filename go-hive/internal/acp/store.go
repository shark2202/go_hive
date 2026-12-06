package acp

// The on-disk side of ACP queens: HIVE_HOME/agents/acp/<id>/ holds
// conversations.json, the inbox and the replayable transcript. The shapes
// follow the implementation plan (§3.9.3); Claude's own storage is untouched.

import (
	"encoding/json"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/queenmail"
)

// Conversation is one ACP queen's conversation with a writer.
type Conversation struct {
	Ref               string
	QueenID           string
	ConversationID    string
	ProviderSessionID string
	Peer              string
	ReplyTo           string
	Started           bool
	Flags             map[string]bool
	FlagsAt           string
	// Cause is what set off the turn now queued here; only in memory.
	Cause *queenmail.Cause
}

type storedConversation struct {
	Peer              *string         `json:"peer"`
	ReplyTo           *string         `json:"reply_to"`
	Started           bool            `json:"started"`
	ProviderSessionID string          `json:"provider_session_id,omitempty"`
	Flags             map[string]bool `json:"flags,omitempty"`
	FlagsAt           string          `json:"flags_at,omitempty"`
}

type storedConversations struct {
	Conversations map[string]storedConversation `json:"conversations"`
}

// Store keeps ACP queens' conversations and waiting letters.
type Store struct {
	home          hivehome.Home
	mu            sync.Mutex
	loaded        map[string]bool
	conversations map[string]*Conversation
}

// NewStore roots the ACP records at a Hive home.
func NewStore(home hivehome.Home) *Store {
	return &Store{
		home:          home,
		loaded:        map[string]bool{},
		conversations: map[string]*Conversation{},
	}
}

func validSegment(id string) bool {
	if id == "" || len(id) > 128 || id == "." || id == ".." {
		return false
	}
	return !strings.ContainsAny(id, "/\\\x00:")
}

// Home is one queen's ACP folder.
func (s *Store) Home(queenID string) string {
	if !validSegment(queenID) {
		return filepath.Join(s.home.Root, "agents", "acp", "__invalid__")
	}
	return filepath.Join(s.home.Root, "agents", "acp", queenID)
}

// Inbox is where letters wait for a turn.
func (s *Store) Inbox(queenID string) string { return filepath.Join(s.Home(queenID), "inbox") }

// InboxFile lists the hop ids waiting for a queen.
func (s *Store) InboxFile(queenID string) string {
	return filepath.Join(s.Home(queenID), "inbox.jsonl")
}

// ConversationsFile is the conversation record.
func (s *Store) ConversationsFile(queenID string) string {
	return filepath.Join(s.Home(queenID), "conversations.json")
}

// TranscriptFile is one conversation's replayable history.
func (s *Store) TranscriptFile(queenID, conversationID string) string {
	if !validSegment(conversationID) {
		return ""
	}
	return filepath.Join(s.Home(queenID), "transcript", conversationID+".jsonl")
}

// Load reads one queen's conversations.json once.
func (s *Store) Load(queenID string) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.loadLocked(queenID)
}

func (s *Store) loadLocked(queenID string) {
	if s.loaded[queenID] {
		return
	}
	s.loaded[queenID] = true
	data, err := os.ReadFile(s.ConversationsFile(queenID))
	if err != nil {
		return
	}
	var stored storedConversations
	if err := json.Unmarshal(data, &stored); err != nil {
		return
	}
	for conversationID, entry := range stored.Conversations {
		if conversationID == "" || entry.Peer == nil || entry.ReplyTo == nil {
			continue
		}
		ref := queenmail.ConversationRefFor(queenmail.KindACP, queenID, conversationID)
		if _, exists := s.conversations[ref]; exists {
			continue
		}
		s.conversations[ref] = &Conversation{
			Ref:               ref,
			QueenID:           queenID,
			ConversationID:    conversationID,
			ProviderSessionID: entry.ProviderSessionID,
			Peer:              *entry.Peer,
			ReplyTo:           *entry.ReplyTo,
			Started:           entry.Started,
			Flags:             entry.Flags,
			FlagsAt:           entry.FlagsAt,
		}
	}
}

// Save writes one queen's conversations.json atomically.
func (s *Store) Save(queenID string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.saveLocked(queenID)
}

func (s *Store) saveLocked(queenID string) error {
	stored := storedConversations{Conversations: map[string]storedConversation{}}
	for _, conversation := range s.conversations {
		if conversation.QueenID != queenID {
			continue
		}
		peer, replyTo := conversation.Peer, conversation.ReplyTo
		stored.Conversations[conversation.ConversationID] = storedConversation{
			Peer:              &peer,
			ReplyTo:           &replyTo,
			Started:           conversation.Started,
			ProviderSessionID: conversation.ProviderSessionID,
			Flags:             conversation.Flags,
			FlagsAt:           conversation.FlagsAt,
		}
	}
	data, err := json.MarshalIndent(stored, "", "  ")
	if err != nil {
		return err
	}
	path := s.ConversationsFile(queenID)
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	return writeFileAtomic(path, append(data, '\n'))
}

// Find resolves a conversation ref.
func (s *Store) Find(ref string) (*Conversation, bool) {
	if !strings.HasPrefix(ref, "acp:") {
		return nil, false
	}
	queenID := queenmail.QueenIDOfRef(ref)
	if queenID == "" {
		return nil, false
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	s.loadLocked(queenID)
	conversation, ok := s.conversations[ref]
	return conversation, ok
}

// CauseOf is what set off the turn queued in ref.
func (s *Store) CauseOf(ref string) *queenmail.Cause {
	s.mu.Lock()
	defer s.mu.Unlock()
	conversation, ok := s.conversations[ref]
	if !ok || conversation.Cause == nil {
		return nil
	}
	cause := *conversation.Cause
	return &cause
}

// QueenOf names the queen behind a ref.
func (s *Store) QueenOf(ref string) (string, bool) {
	conversation, ok := s.Find(ref)
	if !ok {
		return "", false
	}
	return conversation.QueenID, true
}

// Letter queues a letter from writer and returns the conversation.
func (s *Store) Letter(queenID, writer, replyTo string, letter queenmail.Letter) (*Conversation, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.loadLocked(queenID)
	var conversation *Conversation
	for _, candidate := range s.conversations {
		if candidate.QueenID == queenID && candidate.Peer == writer {
			conversation = candidate
			break
		}
	}
	if conversation == nil {
		conversationID := "conv_" + queenmail.NewSessionID()
		conversation = &Conversation{
			Ref:            queenmail.ConversationRefFor(queenmail.KindACP, queenID, conversationID),
			QueenID:        queenID,
			ConversationID: conversationID,
			Peer:           writer,
			ReplyTo:        replyTo,
		}
		s.conversations[conversation.Ref] = conversation
	}
	conversation.ReplyTo = replyTo
	if err := s.saveLocked(queenID); err != nil {
		return nil, err
	}
	letter.ToSession = conversation.Ref
	letter.State = queenmail.StateStored
	if err := s.enqueueLocked(queenID, letter); err != nil {
		return nil, err
	}
	return conversation, nil
}

// DeliverLetter implements queenmail.AgentInboxes.
func (s *Store) DeliverLetter(queenID, writer, replyTo string, letter queenmail.Letter) (string, error) {
	conversation, err := s.Letter(queenID, writer, replyTo, letter)
	if err != nil {
		return "", err
	}
	return conversation.Ref, nil
}

// DeliverReply queues a reply from another queen in ref.
func (s *Store) DeliverReply(ref string, letter queenmail.Letter) bool {
	conversation, ok := s.Find(ref)
	if !ok {
		return false
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	letter.ToSession = ref
	letter.State = queenmail.StateStored
	return s.enqueueLocked(conversation.QueenID, letter) == nil
}

func (s *Store) enqueueLocked(queenID string, letter queenmail.Letter) error {
	inbox := s.Inbox(queenID)
	if err := os.MkdirAll(inbox, 0o755); err != nil {
		return err
	}
	data, err := json.Marshal(letter)
	if err != nil {
		return err
	}
	if err := writeFileAtomic(filepath.Join(inbox, letter.ID+".json"), append(data, '\n')); err != nil {
		return err
	}
	file, err := os.OpenFile(s.InboxFile(queenID), os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644)
	if err != nil {
		return err
	}
	defer file.Close()
	_, err = file.Write([]byte(letter.ID + "\n"))
	return err
}

// Pending lists one queen's waiting letters, oldest first.
func (s *Store) Pending(queenID string) []queenmail.Letter {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.pendingLocked(queenID)
}

func (s *Store) pendingLocked(queenID string) []queenmail.Letter {
	data, err := os.ReadFile(s.InboxFile(queenID))
	if err != nil {
		return nil
	}
	var letters []queenmail.Letter
	seen := map[string]bool{}
	for _, line := range strings.Split(string(data), "\n") {
		line = strings.TrimSuffix(line, "\r")
		if line == "" || seen[line] || !validSegment(line) {
			continue
		}
		seen[line] = true
		raw, err := os.ReadFile(filepath.Join(s.Inbox(queenID), line+".json"))
		if err != nil {
			continue
		}
		var letter queenmail.Letter
		if err := json.Unmarshal(raw, &letter); err != nil {
			continue
		}
		letters = append(letters, letter)
	}
	return letters
}

// TakePending removes and returns the letters waiting in ref.
func (s *Store) TakePending(ref string) []queenmail.Letter {
	queenID := queenmail.QueenIDOfRef(ref)
	if queenID == "" {
		return nil
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	s.loadLocked(queenID)
	var taken, kept []queenmail.Letter
	for _, letter := range s.pendingLocked(queenID) {
		if letter.ToSession == ref {
			taken = append(taken, letter)
			continue
		}
		kept = append(kept, letter)
	}
	if len(taken) == 0 {
		return nil
	}
	for _, letter := range taken {
		_ = os.Remove(filepath.Join(s.Inbox(queenID), letter.ID+".json"))
	}
	var body strings.Builder
	for _, letter := range kept {
		body.WriteString(letter.ID + "\n")
	}
	_ = writeFileAtomic(s.InboxFile(queenID), []byte(body.String()))
	return taken
}

// HasPending reports whether ref has waiting letters.
func (s *Store) HasPending(ref string) bool {
	queenID := queenmail.QueenIDOfRef(ref)
	if queenID == "" {
		return false
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	for _, letter := range s.pendingLocked(queenID) {
		if letter.ToSession == ref {
			return true
		}
	}
	return false
}

// PendingRefs lists the conversations of one queen with waiting letters.
func (s *Store) PendingRefs(queenID string) []string {
	s.mu.Lock()
	defer s.mu.Unlock()
	var refs []string
	seen := map[string]bool{}
	for _, letter := range s.pendingLocked(queenID) {
		if letter.ToSession == "" || seen[letter.ToSession] {
			continue
		}
		seen[letter.ToSession] = true
		refs = append(refs, letter.ToSession)
	}
	return refs
}

// SetCause records what set off the running turn.
func (s *Store) SetCause(ref string, cause *queenmail.Cause) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if conversation, ok := s.conversations[ref]; ok {
		conversation.Cause = cause
	}
}

// SetStarted records whether the provider session exists.
func (s *Store) SetStarted(ref string, started bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	conversation, ok := s.conversations[ref]
	if !ok {
		return
	}
	conversation.Started = started
	_ = s.saveLocked(conversation.QueenID)
}

// SetProviderSessionID records the agent's session id.
func (s *Store) SetProviderSessionID(ref, sessionID string) {
	s.mu.Lock()
	defer s.mu.Unlock()
	conversation, ok := s.conversations[ref]
	if !ok {
		return
	}
	conversation.ProviderSessionID = sessionID
	conversation.Started = sessionID != ""
	_ = s.saveLocked(conversation.QueenID)
}

// SetFlag records a status flag (context_reset, process_lost) and when.
func (s *Store) SetFlag(ref, flag string, value bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	conversation, ok := s.conversations[ref]
	if !ok {
		return
	}
	if conversation.Flags == nil {
		conversation.Flags = map[string]bool{}
	}
	conversation.Flags[flag] = value
	conversation.FlagsAt = queenmail.Stamp(time.Now())
	_ = s.saveLocked(conversation.QueenID)
}

// Conversations lists one queen's conversations, newest first by id.
func (s *Store) Conversations(queenID string) []*Conversation {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.loadLocked(queenID)
	var out []*Conversation
	for _, conversation := range s.conversations {
		if conversation.QueenID == queenID {
			out = append(out, conversation)
		}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].ConversationID > out[j].ConversationID })
	return out
}

func writeFileAtomic(path string, data []byte) error {
	dir := filepath.Dir(path)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return err
	}
	temp, err := os.CreateTemp(dir, "."+filepath.Base(path)+".tmp")
	if err != nil {
		return err
	}
	tempPath := temp.Name()
	if _, err := temp.Write(data); err != nil {
		temp.Close()
		os.Remove(tempPath)
		return err
	}
	if err := temp.Chmod(0o600); err != nil {
		temp.Close()
		os.Remove(tempPath)
		return err
	}
	if err := temp.Close(); err != nil {
		os.Remove(tempPath)
		return err
	}
	return os.Rename(tempPath, path)
}
