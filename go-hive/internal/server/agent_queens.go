package server

// The dashboard's read-only view of every external agent queen (Claude Code
// today, ACP builds). The legacy /api/claude-code-queens routes keep their old
// envelope; these routes are additive.

import (
	"github.com/shark2202/go_hive/go-hive/internal/acp"
	"github.com/shark2202/go_hive/go-hive/internal/claudecode"
	"github.com/shark2202/go_hive/go-hive/internal/queenmail"
)

// AgentQueenRouteDeps is the read-only view handed to the routes.
type AgentQueenRouteDeps struct {
	Enabled    bool
	Agents     func() []map[string]any
	Transcript func(kind, queenID, conversationID string) ([]map[string]any, bool)
}

// NewAgentQueenRouteDeps builds the view from the process's queen-mail
// service and the per-kind stores/runners. Missing stores simply omit their
// kind; a nil service leaves the list empty.
func NewAgentQueenRouteDeps(
	mail *queenmail.Mail,
	claudeStore *claudecode.Store,
	claudeRunner *claudecode.Runner,
	acpStore *acp.Store,
	acpRunner *acp.Runner,
) AgentQueenRouteDeps {
	if mail == nil {
		return AgentQueenRouteDeps{}
	}
	config := mail.Config()
	return AgentQueenRouteDeps{
		Enabled: config.Enabled,
		Agents: func() []map[string]any {
			out := []map[string]any{}
			for _, queen := range config.AgentQueens() {
				var conversations []map[string]any
				capabilities := map[string]bool{}
				switch queen.Kind {
				case queenmail.KindClaudeCode:
					if claudeStore == nil {
						conversations = []map[string]any{}
					} else {
						conversations = claudeConversations(mail, claudeStore, claudeRunner, queen)
					}
					capabilities = map[string]bool{
						"streaming": false, "resume": true, "mcp": true, "transcript": true,
					}
				case queenmail.KindACP:
					if acpStore == nil {
						conversations = []map[string]any{}
					} else {
						conversations = acpConversations(mail, acpStore, acpRunner, queen)
					}
					capabilities = map[string]bool{
						"streaming": true, "resume": true, "mcp": true, "transcript": true,
					}
				default:
					continue
				}
				var model any
				if queen.Model != "" {
					model = queen.Model
				}
				out = append(out, map[string]any{
					"kind":          queen.Kind,
					"id":            queen.ID,
					"name":          queen.Name,
					"title":         queen.Title,
					"auth":          queen.Auth,
					"model":         model,
					"capabilities":  capabilities,
					"conversations": conversations,
				})
			}
			return out
		},
		Transcript: func(kind, queenID, conversationID string) ([]map[string]any, bool) {
			switch kind {
			case queenmail.KindClaudeCode:
				return claudeAgentTranscript(mail, claudeStore, queenID, conversationID)
			case queenmail.KindACP:
				return acpAgentTranscript(acpStore, queenID, conversationID)
			default:
				return nil, false
			}
		},
	}
}

func acpConversations(mail *queenmail.Mail, store *acp.Store, runner *acp.Runner, queen queenmail.AgentQueen) []map[string]any {
	out := []map[string]any{}
	for _, conversation := range store.Conversations(queen.ID) {
		entries := acp.ReadTranscript(store.TranscriptFile(queen.ID, conversation.ConversationID))
		letters := 0
		lastAt := ""
		interrupted := false
		for _, entry := range entries {
			if entry.Kind == "letter" {
				letters++
			}
			if entry.At != "" {
				lastAt = entry.At
			}
			interrupted = entry.Kind != "done" && entry.Kind != "error"
		}
		var last any
		if lastAt != "" {
			last = lastAt
		}
		flags := map[string]any{}
		for key, value := range conversation.Flags {
			flags[key] = value
		}
		if interrupted {
			flags["interrupted"] = true
		}
		running := runner != nil && runner.Running(conversation.Ref)
		out = append(out, map[string]any{
			"session_id": conversation.ConversationID,
			"peer":       conversation.Peer,
			"peer_name":  mail.NameOf(conversation.Peer),
			"running":    running,
			"letters":    letters,
			"last_at":    last,
			"flags":      flags,
		})
	}
	return out
}

func claudeAgentTranscript(mail *queenmail.Mail, store *claudecode.Store, queenID, sessionID string) ([]map[string]any, bool) {
	if store == nil {
		return nil, false
	}
	queen, configured := mail.Config().Claude(queenID)
	if !configured {
		return nil, false
	}
	if _, known := store.Find(queenmail.ConversationRef(queenID, sessionID)); !known {
		return nil, false
	}
	return claudeTranscriptEntries(claudecode.ReadTranscript(store.SessionFile(queen, sessionID))), true
}

func acpAgentTranscript(store *acp.Store, queenID, conversationID string) ([]map[string]any, bool) {
	if store == nil {
		return nil, false
	}
	ref := queenmail.ConversationRefFor(queenmail.KindACP, queenID, conversationID)
	if _, known := store.Find(ref); !known {
		return nil, false
	}
	entries := acp.ReadTranscript(store.TranscriptFile(queenID, conversationID))
	out := make([]map[string]any, 0, len(entries))
	for _, entry := range entries {
		row := map[string]any{"at": entry.At, "kind": entry.Kind, "text": entry.Text}
		if entry.Tool != "" {
			row["tool"] = entry.Tool
		}
		if entry.Error {
			row["error"] = true
		}
		if len(entry.Flags) > 0 {
			row["flags"] = entry.Flags
		}
		out = append(out, row)
	}
	return out, true
}
