package acp

// The replayable ACP conversation history: one append-only JSONL file per
// conversation, with the v1 row shape frozen in the implementation plan
// (§3.9.3). seq is per conversation; Sync at letter/done/error boundaries.

import (
	"bufio"
	"encoding/json"
	"os"
	"path/filepath"
	"sync"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/queenmail"
)

// Entry is one transcript line.
type Entry struct {
	V          int            `json:"v"`
	Seq        int64          `json:"seq"`
	At         string         `json:"at"`
	Turn       string         `json:"turn,omitempty"`
	Kind       string         `json:"kind"`
	Text       string         `json:"text,omitempty"`
	Tool       string         `json:"tool,omitempty"`
	CallID     string         `json:"call_id,omitempty"`
	Status     string         `json:"status,omitempty"`
	Error      bool           `json:"error,omitempty"`
	StopReason string         `json:"stop_reason,omitempty"`
	Truncated  bool           `json:"truncated,omitempty"`
	OptionID   string         `json:"option_id,omitempty"`
	Decision   string         `json:"decision,omitempty"`
	Flags      map[string]any `json:"flags,omitempty"`
	Meta       map[string]any `json:"meta,omitempty"`
}

// Transcript appends entries to one conversation file.
type Transcript struct {
	mu   sync.Mutex
	file *os.File
	seq  int64
}

// OpenTranscript opens (or creates) path and continues its seq.
func OpenTranscript(path string) (*Transcript, error) {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return nil, err
	}
	seq, err := lastSeq(path)
	if err != nil {
		return nil, err
	}
	file, err := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o600)
	if err != nil {
		return nil, err
	}
	return &Transcript{file: file, seq: seq}, nil
}

func lastSeq(path string) (int64, error) {
	file, err := os.Open(path)
	if err != nil {
		if os.IsNotExist(err) {
			return 0, nil
		}
		return 0, err
	}
	defer file.Close()
	var last int64
	scanner := bufio.NewScanner(file)
	scanner.Buffer(make([]byte, 64*1024), maxLine)
	for scanner.Scan() {
		var entry Entry
		if err := json.Unmarshal(scanner.Bytes(), &entry); err == nil && entry.Seq > last {
			last = entry.Seq
		}
	}
	return last, scanner.Err()
}

// Append writes one entry, stamping v/seq/at. It syncs after the turn-ending
// kinds so a crash never leaves a completed turn unsynced.
func (t *Transcript) Append(entry Entry) error {
	t.mu.Lock()
	defer t.mu.Unlock()
	t.seq++
	entry.V = 1
	entry.Seq = t.seq
	if entry.At == "" {
		entry.At = queenmail.Stamp(time.Now())
	}
	data, err := json.Marshal(entry)
	if err != nil {
		return err
	}
	if _, err := t.file.Write(append(data, '\n')); err != nil {
		return err
	}
	switch entry.Kind {
	case "letter", "done", "error":
		return t.file.Sync()
	}
	return nil
}

// Close closes the transcript file.
func (t *Transcript) Close() error {
	t.mu.Lock()
	defer t.mu.Unlock()
	if t.file == nil {
		return nil
	}
	err := t.file.Close()
	t.file = nil
	return err
}

// ReadTranscript reads a conversation's entries in order.
func ReadTranscript(path string) []Entry {
	file, err := os.Open(path)
	if err != nil {
		return nil
	}
	defer file.Close()
	var entries []Entry
	scanner := bufio.NewScanner(file)
	scanner.Buffer(make([]byte, 64*1024), maxLine)
	for scanner.Scan() {
		var entry Entry
		if err := json.Unmarshal(scanner.Bytes(), &entry); err == nil && entry.Kind != "" {
			entries = append(entries, entry)
		}
	}
	return entries
}

// truncateTools bounds tool payloads the way the plan specifies.
func truncateTool(text string, limit int) (string, bool) {
	runes := []rune(text)
	if len(runes) <= limit {
		return text, false
	}
	return string(runes[:limit]), true
}
