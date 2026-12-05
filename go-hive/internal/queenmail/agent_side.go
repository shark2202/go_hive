package queenmail

// The queens run by external agents (Claude Code today, ACP later) live in
// their own packages. The mail engine must not import those packages (they
// import this one for Letter, Cause and the ref helpers), so these interfaces
// are the boundary; the server adapter wires a store and a runner in with
// SetRuntime (or, for Claude's compatibility path, SetClaudeInboxes /
// SetClaudeRunner).

import "sort"

// AgentInboxes is the conversation-and-inbox side of an external agent.
type AgentInboxes interface {
	// DeliverLetter queues letter in queenID's conversation with writer
	// (opening one if this is their first letter) and returns the ref of that
	// conversation.
	DeliverLetter(queenID, writer, replyTo string, letter Letter) (string, error)
	// DeliverReply queues a reply in conversation ref; false when ref names
	// no open conversation.
	DeliverReply(ref string, letter Letter) bool
	// QueenOf names the queen behind a conversation ref.
	QueenOf(ref string) (string, bool)
	// CauseOf is what set off the turn now queued in ref.
	CauseOf(ref string) *Cause
	// SetCause records what set off the turn now running in ref.
	SetCause(ref string, cause *Cause)
}

// AgentRunner wakes and stops an external agent's turns.
type AgentRunner interface {
	// Kind is the runner kind ("claude-code", "acp", ...).
	Kind() string
	// Notify starts turns for the letters waiting for queenID.
	Notify(queenID string)
	// NotifyAll catches up on the waiting letters of every configured queen.
	NotifyAll()
	// Running reports whether a turn is running in conversation ref (the
	// dashboard's running mark).
	Running(ref string) bool
	// Close stops the runner and kills the running turns' process trees.
	Close()
}

// Runtime couples one kind's inboxes and runner.
type Runtime struct {
	Kind    string
	Inboxes AgentInboxes
	Runner  AgentRunner
}

// SetRuntime registers one kind's runtime. The same kind replaces its earlier
// entry.
func (m *Mail) SetRuntime(runtime Runtime) {
	if m == nil || runtime.Kind == "" {
		return
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	if m.runtimes == nil {
		m.runtimes = map[string]Runtime{}
	}
	m.runtimes[runtime.Kind] = runtime
}

// RuntimeFor is the runtime for queenID: registry first, then the Claude
// compatibility fields. It returns false when no inboxes exist for her kind.
func (m *Mail) RuntimeFor(queenID string) (Runtime, bool) {
	if m == nil {
		return Runtime{}, false
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.runtimeForLocked(queenID)
}

func (m *Mail) runtimeForLocked(queenID string) (Runtime, bool) {
	queen, ok := m.config.Agents[queenID]
	if !ok {
		queen, ok = m.config.ClaudeCode[queenID]
	}
	if !ok {
		return Runtime{}, false
	}
	kind := queen.Kind
	if kind == "" {
		kind = KindClaudeCode
	}
	merged := m.mergeRuntimeLocked(kind)
	if merged.Inboxes == nil {
		return Runtime{}, false
	}
	return merged, true
}

// RuntimeForRef is the runtime behind a conversation ref, by its prefix.
func (m *Mail) RuntimeForRef(ref string) (Runtime, bool) {
	if m == nil {
		return Runtime{}, false
	}
	kind, ok := KindOfRef(ref)
	if !ok {
		return Runtime{}, false
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	if kind == KindClaudeCode {
		if queenID := QueenIDOfRef(ref); queenID != "" {
			if queen, ok := m.config.Agents[queenID]; ok {
				if queen.Kind == "" || queen.Kind == KindClaudeCode {
					if runtime, ok := m.runtimeForLocked(queenID); ok {
						return runtime, true
					}
				}
			}
		}
	}
	merged := m.mergeRuntimeLocked(kind)
	if merged.Inboxes == nil && merged.Runner == nil {
		return Runtime{}, false
	}
	return merged, true
}

// Runtimes lists every runtime that has a runner, Claude's compatibility
// fields included, once per kind. SetBaseURL and Close use it to broadcast.
func (m *Mail) Runtimes() []Runtime {
	if m == nil {
		return nil
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	kinds := make([]string, 0, len(m.runtimes)+1)
	for kind := range m.runtimes {
		kinds = append(kinds, kind)
	}
	if _, ok := m.runtimes[KindClaudeCode]; !ok {
		if compat, ok := m.compatRuntimeLocked(KindClaudeCode); ok && compat.Runner != nil {
			kinds = append(kinds, KindClaudeCode)
		}
	}
	sort.Strings(kinds)
	out := make([]Runtime, 0, len(kinds))
	seen := map[string]bool{}
	for _, kind := range kinds {
		if seen[kind] {
			continue
		}
		seen[kind] = true
		merged := m.mergeRuntimeLocked(kind)
		if merged.Runner == nil {
			continue
		}
		out = append(out, merged)
	}
	return out
}

// mergeRuntimeLocked merges one kind's registry entry with the Claude
// compatibility fields: registry fields win, a missing half falls back.
func (m *Mail) mergeRuntimeLocked(kind string) Runtime {
	registered := m.runtimes[kind]
	compat, _ := m.compatRuntimeLocked(kind)
	merged := Runtime{Kind: kind}
	merged.Inboxes = registered.Inboxes
	if merged.Inboxes == nil {
		merged.Inboxes = compat.Inboxes
	}
	merged.Runner = registered.Runner
	if merged.Runner == nil {
		merged.Runner = compat.Runner
	}
	return merged
}

// compatRuntimeLocked is the Claude runtime synthesized from the historical
// ClaudeInboxes/ClaudeRunner fields.
func (m *Mail) compatRuntimeLocked(kind string) (Runtime, bool) {
	if kind != KindClaudeCode {
		return Runtime{}, false
	}
	if m.claude == nil && m.claudeRunner == nil {
		return Runtime{}, false
	}
	return Runtime{Kind: kind, Inboxes: m.claude, Runner: m.claudeRunner}, true
}
