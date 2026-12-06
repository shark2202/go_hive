package queenmail

import (
	"os"
	"path/filepath"
	"testing"
)

// Parity-exempt: letter ids are Go-side filenames; a tampered queue/inbox line
// must not read or write outside the letters directory.
func TestStoreRejectsTraversalLetterID(t *testing.T) {
	root := t.TempDir()
	store := NewStore(filepath.Join(root, "queens"))
	if err := store.Save(Letter{ID: "../escape", Text: "x"}); err == nil {
		t.Fatal("Save accepted a traversal letter id")
	}
	if _, ok := store.Load("../../etc/passwd"); ok {
		t.Fatal("Load accepted a traversal letter id")
	}
	if got := validLetterID("hop_0123456789ab"); !got {
		t.Fatal("generated hop id rejected")
	}
}

// Parity-exempt: durable letter storage and queue replay are Go-side
// mechanisms; the Python server keeps letters in queen sessions instead.
func TestStoreRoundTripsAndQueueSurvivesRestart(t *testing.T) {
	root := t.TempDir()
	store := NewStore(filepath.Join(root, "queens"))
	letter := Letter{
		ID:          "hop_0123456789ab",
		At:          "2026-11-19T10:00:00+08:00",
		Kind:        KindMessage,
		From:        "queen_ava",
		To:          "queen_ivy",
		FromSession: "session_ava",
		Depth:       1,
		Chars:       5,
		Text:        "Hello",
		FromName:    "Ava",
		State:       StatePending,
	}
	queue := NewQueue(store)
	if err := queue.Enqueue(letter); err != nil {
		t.Fatal(err)
	}

	restarted := NewQueue(store)
	if restarted.Len() != 1 || restarted.IDs()[0] != letter.ID {
		t.Fatalf("restarted queue = %#v", restarted.IDs())
	}
	loaded, ok := store.Load(letter.ID)
	if !ok || loaded.Text != "Hello" || loaded.FromName != "Ava" {
		t.Fatalf("loaded = %#v, ok = %v", loaded, ok)
	}
	if info, err := os.Stat(filepath.Join(store.LettersDir(), letter.ID+".json")); err != nil {
		t.Fatal(err)
	} else if perm := info.Mode().Perm(); perm != 0o600 {
		t.Fatalf("letter mode = %o, want 600", perm)
	}

	letter.State = StateDelivered
	letter.ToSession = "session_thread"
	if err := store.Save(letter); err != nil {
		t.Fatal(err)
	}
	if err := store.AppendAudit(letter); err != nil {
		t.Fatal(err)
	}
	raw, err := os.ReadFile(store.AuditFile())
	if err != nil {
		t.Fatal(err)
	}
	if string(raw) != `{"id":"hop_0123456789ab","at":"2026-11-19T10:00:00+08:00","kind":"message","from":"queen_ava","to":"queen_ivy","from_session":"session_ava","to_session":"session_thread","caused_by":null,"depth":1,"chars":5}`+"\n" {
		t.Fatalf("audit line = %q", string(raw))
	}
	if counts := store.DailyCounts("2026-11-19", GroupLimitPerSend); counts["queen_ava"] != 1 {
		t.Fatalf("counts = %#v", counts)
	}
	if err := restarted.Ack(letter.ID); err != nil {
		t.Fatal(err)
	}
	if restarted.Len() != 0 {
		t.Fatalf("queue = %#v", restarted.IDs())
	}
	if NewQueue(store).Len() != 0 {
		t.Fatal("an acknowledged letter must not come back after a restart")
	}
}

// Parity-exempt: queen mail groups (gohive extension)
func TestDailyCountsCountsGroupBatchOnceInPerSendMode(t *testing.T) {
	home := newMailHome(t)
	store := NewStore(home.QueensDir())
	day := "2026-12-04T10:00:00+00:00"
	for _, to := range []string{"queen_ivy", "queen_zed"} {
		letter := Letter{
			ID: NewHopID(), At: day, Kind: KindMessage,
			From: "queen_ava", To: to, Batch: "hop_batch", Group: "research",
		}
		if err := store.AppendAudit(letter); err != nil {
			t.Fatal(err)
		}
	}
	single := Letter{ID: NewHopID(), At: day, Kind: KindMessage, From: "queen_ava", To: "queen_ivy"}
	if err := store.AppendAudit(single); err != nil {
		t.Fatal(err)
	}
	if got := store.DailyCounts("2026-12-04", GroupLimitPerSend)["queen_ava"]; got != 2 {
		t.Fatalf("per_send count = %d, want 2 (one batch + one single)", got)
	}
	if got := store.DailyCounts("2026-12-04", GroupLimitPerRecipient)["queen_ava"]; got != 3 {
		t.Fatalf("per_recipient count = %d, want 3", got)
	}
}
