package queenmail

import "strings"

// ConversationPrefix names the conversations of queens run by Claude Code;
// their refs read claude_code:<queen id>:<session id>. It is frozen for
// compatibility with existing data and the Python server.
const ConversationPrefix = "claude_code:"

// conversationPrefixes maps runner kinds to their ref prefix. claude-code's
// prefix is the historical underscore spelling, not "claude-code:".
var conversationPrefixes = map[string]string{
	KindClaudeCode: ConversationPrefix,
	KindACP:        "acp:",
}

// PrefixForKind returns the ref prefix of one runner kind.
func PrefixForKind(kind string) (string, bool) {
	prefix, ok := conversationPrefixes[kind]
	return prefix, ok
}

// KindOfRef names the runner kind behind a conversation ref.
func KindOfRef(ref string) (string, bool) {
	for kind, prefix := range conversationPrefixes {
		if strings.HasPrefix(ref, prefix) {
			return kind, true
		}
	}
	return "", false
}

// IsConversationRef reports whether ref names an external agent's
// conversation rather than a Hive session.
func IsConversationRef(ref string) bool {
	_, ok := KindOfRef(ref)
	return ok
}

// ConversationRefFor names one conversation of a kind's queen.
func ConversationRefFor(kind, queenID, sessionID string) string {
	prefix, ok := PrefixForKind(kind)
	if !ok {
		prefix = kind + ":"
	}
	return prefix + queenID + ":" + sessionID
}

// ConversationRef names one conversation of a Claude Code queen's.
func ConversationRef(queenID, sessionID string) string {
	return ConversationRefFor(KindClaudeCode, queenID, sessionID)
}

// QueenIDOfRef reads the queen id out of a conversation ref, splitting on the
// last colon the way upstream does (queen ids may contain colons).
func QueenIDOfRef(ref string) string {
	_, ok := KindOfRef(ref)
	if !ok {
		return ""
	}
	rest := ref[strings.Index(ref, ":")+1:]
	cut := strings.LastIndex(rest, ":")
	if cut < 0 {
		return rest
	}
	return rest[:cut]
}
