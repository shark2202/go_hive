package server

// End-to-end acceptance for group mail through the real surface: HTTP route ->
// QueenMailAdapter -> Mail.Send -> deliverer -> each member's live session.
// The package-level queenmail tests exercise sendGroup against a fake
// deliverer; this one proves the wiring the feature actually ships on.
//
// Parity-exempt: queen mail groups (gohive extension)

import (
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
)

// Parity-exempt: queen mail groups (gohive extension)
func TestGroupLetterFansOutThroughTheRoutesToEveryMember(t *testing.T) {
	home, err := hivehome.ResolveAt(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	for id, name := range map[string]string{"queen_ava": "Ava", "queen_ivy": "Ivy"} {
		writeQueenMailRouteFile(t, filepath.Join(home.QueensDir(), id, "profile.yaml"), "name: "+name+"\ntitle: Cartographer\n")
	}
	writeQueenMailRouteFile(t, home.ConfigurationFile(), `{"queen_mail": {
		"enabled": true,
		"queens": ["queen_ava", "queen_ivy"],
		"groups": {"research": ["queen_ava", "queen_ivy"]},
		"claude_code": {"queen_claude": {"name": "Claude", "title": "Engineer"}}
	}}`)
	writeQueenMailRouteFile(t, filepath.Join(home.Root, "claude_code", "queen_claude", "conversations.json"),
		`{"conversations": {"abc": {"peer": "queen_ava", "reply_to": "session_ava", "started": true}}}`)

	manager := NewSessionManager()
	nodes := map[string]*queenMailRouteNode{
		"queen_ava": {},
		"queen_ivy": {},
	}
	adapter := NewQueenMailAdapter(QueenMailAdapterOptions{
		Home:    home,
		Manager: manager,
		CreateSession: func(params CreateSessionParams) (*Session, error) {
			name := ""
			if params.QueenName != nil {
				name = *params.QueenName
			}
			node, ok := nodes[name]
			if !ok {
				t.Fatalf("unexpected member session %q", name)
			}
			sessionID := "session_" + name
			if err := os.MkdirAll(filepath.Join(home.QueenSessionsDir(name), sessionID), 0o755); err != nil {
				t.Fatal(err)
			}
			session := NewSession(sessionID, eventbus.NewEventBus())
			session.QueenName = name
			session.QueenExecutor = &QueenExecutor{NodeRegistry: map[string]QueenNode{"queen": node}}
			manager.AddSession(session)
			return session, nil
		},
	})
	mux := http.NewServeMux()
	RegisterQueenMailRoutes(mux, QueenMailRouteDeps{QueenMail: adapter})

	ref := "claude_code:queen_claude:abc"
	token := adapter.TokenFor(ref)
	body := `{"from":"` + ref + `","to":"group:research","message":"Team update"}`
	recorder := doQueenMailRequest(t, mux, http.MethodPost, "/api/queen-mail/letters", body, ref, token)
	if recorder.Code != http.StatusOK {
		t.Fatalf("group letter status = %d, body = %s", recorder.Code, recorder.Body.String())
	}
	response := queenDecodeResponse(t, recorder)
	if response["group"] != "research" {
		t.Fatalf("response = %#v", response)
	}
	delivered, _ := response["delivered"].([]any)
	if len(delivered) != 2 {
		t.Fatalf("delivered = %#v", response["delivered"])
	}
	got := map[string]bool{}
	for _, entry := range delivered {
		item, _ := entry.(map[string]any)
		if to, ok := item["to"].(string); ok {
			got[to] = true
		}
	}
	for _, member := range []string{"queen_ava", "queen_ivy"} {
		if !got[member] {
			t.Fatalf("member %q not delivered: %#v", member, delivered)
		}
		texts := nodes[member].injected()
		if len(texts) != 1 {
			t.Fatalf("%s injected = %#v", member, texts)
		}
		if !strings.Contains(texts[0], "Team update") {
			t.Fatalf("%s letter missing body: %q", member, texts[0])
		}
		if !strings.Contains(texts[0], `group:research`) {
			t.Fatalf("%s letter missing reply-all hint: %q", member, texts[0])
		}
	}
}
