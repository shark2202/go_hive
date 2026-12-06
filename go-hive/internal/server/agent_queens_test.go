package server

import (
	"os"
	"path/filepath"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/acp"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/queenmail"
)

// Parity-exempt: agent-queens dashboard (gohive extension)
func TestAgentQueenViewListsACPAndItsTranscript(t *testing.T) {
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	writeServerQueenProfile(t, home.Root, "queen_ava", "Ava")
	config := queenmail.Config{
		Enabled:    true,
		Queens:     []string{"queen_ava"},
		DailyLimit: queenmail.DefaultDailyLimit,
		MaxDepth:   queenmail.DefaultMaxDepth,
		Agents: map[string]queenmail.AgentQueen{
			"queen_acp": {Kind: queenmail.KindACP, ID: "queen_acp", Name: "Acp", Title: "ACP"},
		},
	}
	mail := queenmail.New(home, config, nil)
	store := acp.NewStore(home)
	ref, err := store.DeliverLetter("queen_acp", "queen_ava", "session_ava", queenmail.Letter{
		ID: "hop_1", Kind: queenmail.KindMessage, From: "queen_ava", To: "queen_acp",
		FromSession: "session_ava", FromName: "Ava",
	})
	if err != nil {
		t.Fatal(err)
	}
	conversation, ok := store.Find(ref)
	if !ok {
		t.Fatal("conversation missing")
	}
	transcript, err := acp.OpenTranscript(store.TranscriptFile("queen_acp", conversation.ConversationID))
	if err != nil {
		t.Fatal(err)
	}
	for _, entry := range []acp.Entry{
		{Kind: "letter", Text: "Hello"},
		{Kind: "text", Text: "Hi"},
		{Kind: "done", Text: "Hi"},
	} {
		if err := transcript.Append(entry); err != nil {
			t.Fatal(err)
		}
	}
	_ = transcript.Close()

	deps := NewAgentQueenRouteDeps(mail, nil, nil, store, nil)
	agents := deps.Agents()
	if len(agents) != 1 {
		t.Fatalf("agents = %+v", agents)
	}
	agent := agents[0]
	if agent["kind"] != queenmail.KindACP || agent["id"] != "queen_acp" {
		t.Fatalf("agent = %+v", agent)
	}
	conversations, _ := agent["conversations"].([]map[string]any)
	if len(conversations) != 1 {
		t.Fatalf("conversations = %+v", conversations)
	}
	if conversations[0]["session_id"] != conversation.ConversationID || conversations[0]["letters"] != 1 {
		t.Fatalf("conversation = %+v", conversations[0])
	}
	entries, known := deps.Transcript(queenmail.KindACP, "queen_acp", conversation.ConversationID)
	if !known || len(entries) != 3 {
		t.Fatalf("entries = %+v, known = %v", entries, known)
	}
	if _, known := deps.Transcript(queenmail.KindACP, "queen_acp", "missing"); known {
		t.Fatal("an unknown conversation must be 404")
	}
}

func writeServerQueenProfile(t *testing.T, root, queenID, name string) {
	t.Helper()
	dir := filepath.Join(root, "queens", queenID)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dir, "profile.yaml"), []byte("name: "+name+"\ntitle: T\n"), 0o644); err != nil {
		t.Fatal(err)
	}
}
