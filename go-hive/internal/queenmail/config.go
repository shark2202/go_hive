// Package queenmail carries letters between queens: a durable letter store, a
// pending-delivery queue, delivery to Hive queens (through a port the server
// adapter implements) and the audit log at queens/mail.jsonl.
//
// Parity: framework/server/queen_mail.py
package queenmail

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"math"
	"os"
	"sort"
	"strings"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
)

const (
	// DefaultDailyLimit is how many letters one queen may send a day when the
	// configuration says nothing (queen_mail.daily_limit).
	DefaultDailyLimit = 100
	// DefaultMaxDepth is how many hops one chain of letters may run.
	DefaultMaxDepth = 8
	// DefaultMaxParallelTurns mirrors queen_mail.max_parallel_turns.
	DefaultMaxParallelTurns = 2
	// DefaultClaudeTitle is the title a Claude Code queen shows when her entry
	// names none.
	DefaultClaudeTitle = "Claude Code"
	// DefaultClaudeCommand is the Claude Code program an entry runs when it
	// names none.
	DefaultClaudeCommand = "claude"
	// DefaultClaudePermissionMode refuses, in a headless run, every tool that
	// would ask first.
	DefaultClaudePermissionMode = "default"
	// DefaultClaudeTimeoutMinutes is the longest one turn of hers may run.
	DefaultClaudeTimeoutMinutes = 30
)

const (
	// GroupLimitPerSend counts one group send as one letter against
	// queen_mail.daily_limit.
	GroupLimitPerSend = "per_send"
	// GroupLimitPerRecipient counts one group send as one letter per member.
	GroupLimitPerRecipient = "per_recipient"
)

// KindClaudeCode is the runner kind of a queen run by Claude Code.
const KindClaudeCode = "claude-code"

// KindACP is the runner kind of a queen run through ACP.
const KindACP = "acp"

// PermissionPolicy is an ACP queen's unattended permission policy.
type PermissionPolicy struct {
	Default          string   // "deny" (default) or "allow"
	AllowTools       []string // exact tool names
	AllowOptionKinds []string // default ["allow_once"]; "allow_always" must be listed
}

// AgentQueen is one queen run by an external agent (queen_mail.claude_code or,
// later, queen_mail.runners.<kind>). Claude's fields keep their existing shape
// so the Claude runner and its storage stay byte-for-byte compatible.
//
// Parity: framework/config.py::ClaudeCodeQueenConfig
type AgentQueen struct {
	// Kind selects the adapter: "claude-code" (default) or "acp".
	Kind string

	ID    string
	Name  string
	Title string
	// Command is the program and any arguments to put before Hive's own.
	Command []string

	// Auth is how she pays: Claude "api_key" (the supported way) or
	// "subscription" (a Claude plan signed in in her config folder, at the
	// user's risk); ACP uses "agent" (the agent manages its own login).
	Auth   string
	APIKey string
	// APIBase is ANTHROPIC_BASE_URL for Claude runs: a gateway in front of the
	// API.
	APIBase string
	// ConfigDir is her CLAUDE_CONFIG_DIR; empty uses
	// HIVE_HOME/claude_code/<id>/config.
	ConfigDir string
	// Cwd is the folder she works in; empty uses
	// HIVE_HOME/claude_code/<id>/workspace (or agents/<kind>/<id>/workspace).
	Cwd string
	// PermissionMode is passed to --permission-mode as is (Claude only).
	PermissionMode string
	AllowedTools   []string
	// DisallowedTools and AddDirs are passed to --disallowedTools/--add-dir.
	DisallowedTools []string
	AddDirs         []string
	// Model is passed to --model; empty leaves her own default.
	Model string
	// TimeoutMinutes is the longest one turn of hers may run.
	TimeoutMinutes int
	// SystemPrompt is appended to her system prompt after Hive's note on how
	// letters reach her and where her answers go.
	SystemPrompt string
	// Env holds extra environment variables for her runs.
	Env map[string]string

	// ACP-only knobs; zero values get ACP defaults in normalizeAgent.
	ProtocolVersion int
	Permission      *PermissionPolicy
	// Mode is the ACP session mode to switch to after the session starts
	// (session/set_mode). Empty leaves the agent's own default untouched.
	Mode string
	// ConfigOptions are ACP session config options applied after session/new
	// or resume, keyed by the agent's config id. An agent that selects its
	// model through session config (for example DeepSeek Harness) needs this;
	// agents without config options leave it nil.
	ConfigOptions map[string]string
	MaxSessions   int
	IdleSeconds   int
	// KindConfig is the raw entry of a kind whose fields are not typed here.
	KindConfig map[string]any
}

// ClaudeQueen is the historical name for an AgentQueen. It is a type alias so
// existing Claude code and tests keep compiling during the migration.
type ClaudeQueen = AgentQueen

// String redacts the API key, as upstream's repr=False does, so a logged or
// dumped configuration never prints a secret.
func (q AgentQueen) String() string {
	redacted := q
	if redacted.APIKey != "" {
		redacted.APIKey = "«redacted»"
	}
	// KindConfig may carry credentials for any kind; redact it whole.
	if len(redacted.KindConfig) > 0 {
		redacted.KindConfig = map[string]any{"«redacted»": true}
	}
	// Non-Claude kinds' Env is redacted too; Claude keeps the legacy shape
	// (its Env redaction is a separate change).
	if redacted.Kind != "" && redacted.Kind != KindClaudeCode && len(redacted.Env) > 0 {
		redacted.Env = map[string]string{"«redacted»": "«redacted»"}
	}
	type plain AgentQueen
	return fmt.Sprintf("%+v", plain(redacted))
}

// Config is the queen_mail section, with the defaults upstream applies to
// anything missing or invalid.
type Config struct {
	Enabled          bool
	Queens           []string
	DailyLimit       int
	MaxDepth         int
	MaxParallelTurns int
	// Groups maps a group name to its member queen ids. A letter addressed to
	// "group:<name>" fans out to each member.
	Groups map[string][]string
	// GroupLimitMode is GroupLimitPerSend (default) or GroupLimitPerRecipient.
	GroupLimitMode string

	// Agents is the source of truth: every configured external queen by id.
	// During the Phase 1 migration ClaudeCode is kept as a derived projection
	// of Agents with Kind == "claude-code" so existing call sites keep working.
	Agents map[string]AgentQueen
	// agentOrder is the source order of Agents (JSON insertion order, or
	// sorted ids for a programmatically built Config).
	agentOrder []string
	// UnknownRunners keeps raw entries of kinds this build does not know.
	UnknownRunners map[string]map[string]json.RawMessage

	// Deprecated: derived from Agents; read Agents in new code.
	ClaudeCode map[string]ClaudeQueen
}

// DefaultConfig is queen_mail's "off" configuration.
func DefaultConfig() Config {
	return Config{
		DailyLimit:       DefaultDailyLimit,
		MaxDepth:         DefaultMaxDepth,
		MaxParallelTurns: DefaultMaxParallelTurns,
		Agents:           map[string]AgentQueen{},
		UnknownRunners:   map[string]map[string]json.RawMessage{},
		ClaudeCode:       map[string]ClaudeQueen{},
		Groups:           map[string][]string{},
		GroupLimitMode:   GroupLimitPerSend,
	}
}

// ConfigFromHive reads the queen_mail section out of an already-parsed
// configuration.json. Missing or wrongly typed values keep their defaults, and
// `queens` that is not a list means every queen takes part.
func ConfigFromHive(hive map[string]any) Config {
	config := DefaultConfig()
	section, _ := hive["queen_mail"].(map[string]any)
	if section == nil {
		return config
	}

	// Parity: framework/config.py::get_queen_mail_config (enabled is `is True`)
	config.Enabled = section["enabled"] == true

	if rawQueens, present := section["queens"]; present {
		if list, ok := rawQueens.([]any); ok {
			queens := make([]string, 0, len(list))
			for _, item := range list {
				if text, ok := item.(string); ok && text != "" {
					queens = append(queens, text)
				}
			}
			config.Queens = queens
		}
	}

	config.DailyLimit = positiveInt(section["daily_limit"], config.DailyLimit)
	config.MaxDepth = positiveInt(section["max_depth"], config.MaxDepth)
	config.MaxParallelTurns = positiveInt(section["max_parallel_turns"], config.MaxParallelTurns)

	config.GroupLimitMode = GroupLimitPerSend
	if rawMode, ok := section["group_limit_mode"].(string); ok && rawMode == GroupLimitPerRecipient {
		config.GroupLimitMode = GroupLimitPerRecipient
	}
	if rawGroups, ok := section["groups"].(map[string]any); ok {
		config.Groups = parseGroups(rawGroups)
	}

	// New form: queen_mail.runners.<kind>.<id>. runners wins over the legacy
	// claude_code key on a duplicate id.
	if rawRunners, ok := section["runners"].(map[string]any); ok {
		for kind, rawKind := range rawRunners {
			entries, ok := rawKind.(map[string]any)
			if !ok {
				continue
			}
			for queenID, rawEntry := range entries {
				entry, ok := rawEntry.(map[string]any)
				if !ok || queenID == "" {
					continue
				}
				switch kind {
				case KindClaudeCode:
					config.Agents[queenID] = ClaudeQueenFromEntry(queenID, entry)
				case KindACP:
					config.Agents[queenID] = ACPQueenFromEntry(queenID, entry)
				default:
					if config.UnknownRunners[kind] == nil {
						config.UnknownRunners[kind] = map[string]json.RawMessage{}
					}
					raw, _ := json.Marshal(entry)
					config.UnknownRunners[kind][queenID] = raw
					log.Printf("queen mail: unknown runner kind %q; %s is kept but not run", kind, queenID)
				}
			}
		}
	}
	// Legacy form: queen_mail.claude_code.<id>.
	if rawClaude, ok := section["claude_code"].(map[string]any); ok {
		for queenID, rawEntry := range rawClaude {
			entry, ok := rawEntry.(map[string]any)
			if !ok || queenID == "" {
				continue
			}
			if _, exists := config.Agents[queenID]; exists {
				log.Printf("queen mail: %s is configured in both runners and claude_code; runners wins", queenID)
				continue
			}
			config.Agents[queenID] = ClaudeQueenFromEntry(queenID, entry)
		}
	}
	config = config.normalized()
	// A map has no insertion order: use sorted keys so a caller that only has
	// the decoded section still renders deterministically. LoadConfig replaces
	// this with the source order.
	config.agentOrder = sortedAgentIDs(config.Agents)
	return config
}

// ConfigFromJSON reads configuration.json bytes and preserves the
// queen_mail.claude_code key order, which get_queen_mail_config keeps in its
// ordered dict. It applies the same tolerance as hiveconf.Load: a BOM is
// stripped, a non-object or trailing-data document reads as the default
// configuration.
//
// Parity: framework/config.py::get_queen_mail_config (dict insertion order)
func ConfigFromJSON(raw []byte) Config {
	raw = bytes.TrimPrefix(raw, []byte{0xEF, 0xBB, 0xBF})
	decoder := json.NewDecoder(bytes.NewReader(raw))
	decoder.UseNumber()
	var hive map[string]any
	if err := decoder.Decode(&hive); err != nil || hive == nil {
		return DefaultConfig()
	}
	if err := decoder.Decode(new(any)); !errors.Is(err, io.EOF) {
		return DefaultConfig()
	}
	config := ConfigFromHive(hive)
	config.setAgentOrder(agentOrderAtPath(raw))
	return config
}

// LoadConfig reads <HIVE_HOME>/configuration.json with source order intact.
func LoadConfig(home hivehome.Home) Config {
	data, err := os.ReadFile(home.ConfigurationFile())
	if err != nil {
		return DefaultConfig()
	}
	return ConfigFromJSON(data)
}

// ClaudeQueens returns the Claude Code queens in configuration order. Entries
// the order cannot name (a programmatically built Config) are appended by id
// so no configured queen drops out.
func (c Config) ClaudeQueens() []ClaudeQueen {
	if len(c.Agents) == 0 {
		return nil
	}
	out := make([]ClaudeQueen, 0, len(c.Agents))
	seen := make(map[string]struct{}, len(c.Agents))
	add := func(id string) {
		queen, ok := c.Agents[id]
		if !ok || queen.Kind != KindClaudeCode {
			return
		}
		if _, duplicate := seen[id]; duplicate {
			return
		}
		seen[id] = struct{}{}
		out = append(out, queen)
	}
	for _, id := range c.agentOrder {
		add(id)
	}
	for _, id := range sortedAgentIDs(c.Agents) {
		add(id)
	}
	return out
}

// AgentQueens returns every configured external agent in configuration order.
func (c Config) AgentQueens() []AgentQueen {
	if len(c.Agents) == 0 {
		return nil
	}
	out := make([]AgentQueen, 0, len(c.Agents))
	seen := make(map[string]struct{}, len(c.Agents))
	add := func(id string) {
		queen, ok := c.Agents[id]
		if !ok {
			return
		}
		if _, duplicate := seen[id]; duplicate {
			return
		}
		seen[id] = struct{}{}
		out = append(out, queen)
	}
	for _, id := range c.agentOrder {
		add(id)
	}
	for _, id := range sortedAgentIDs(c.Agents) {
		add(id)
	}
	return out
}

// setAgentOrder installs the source order, keeping only configured ids and
// appending any map entries the source order did not name.
func (c *Config) setAgentOrder(order []string) {
	if c == nil {
		return
	}
	out := make([]string, 0, len(c.Agents))
	seen := make(map[string]struct{}, len(c.Agents))
	for _, id := range order {
		if _, present := c.Agents[id]; !present {
			continue
		}
		if _, duplicate := seen[id]; duplicate {
			continue
		}
		seen[id] = struct{}{}
		out = append(out, id)
	}
	for _, id := range sortedAgentIDs(c.Agents) {
		if _, done := seen[id]; done {
			continue
		}
		out = append(out, id)
	}
	c.agentOrder = out
}

func sortedAgentIDs(configured map[string]AgentQueen) []string {
	ids := make([]string, 0, len(configured))
	for id := range configured {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	return ids
}

// agentOrderAtPath reads the source order of every configured agent: the
// runners' kind keys, the ids inside each kind, then the legacy claude_code
// ids. setAgentOrder filters and appends anything the source did not name.
func agentOrderAtPath(raw []byte) []string {
	var order []string
	for _, kind := range orderedKeysAtPath(raw, "queen_mail", "runners") {
		order = append(order, orderedKeysAtPath(raw, "queen_mail", "runners", kind)...)
	}
	order = append(order, orderedKeysAtPath(raw, "queen_mail", "claude_code")...)
	return order
}

// orderedKeysAtPath walks the raw JSON document down path and returns the
// final object's keys in source order. A missing/malformed path yields nil.
func orderedKeysAtPath(raw []byte, path ...string) []string {
	current := raw
	for _, key := range path {
		current = rawObjectMember(current, key)
		if len(current) == 0 {
			return nil
		}
	}
	return orderedObjectKeys(current)
}

// rawObjectMember returns one JSON object member's raw value without decoding
// the object into a map (which would lose its order).
func rawObjectMember(raw []byte, key string) json.RawMessage {
	decoder := json.NewDecoder(bytes.NewReader(raw))
	token, err := decoder.Token()
	if err != nil {
		return nil
	}
	delim, ok := token.(json.Delim)
	if !ok || delim != '{' {
		return nil
	}
	for decoder.More() {
		keyToken, err := decoder.Token()
		if err != nil {
			return nil
		}
		name, ok := keyToken.(string)
		if !ok {
			return nil
		}
		var value json.RawMessage
		if err := decoder.Decode(&value); err != nil {
			return nil
		}
		if name == key {
			return value
		}
	}
	return nil
}

// orderedObjectKeys lists one JSON object's keys in source order.
func orderedObjectKeys(raw []byte) []string {
	decoder := json.NewDecoder(bytes.NewReader(raw))
	token, err := decoder.Token()
	if err != nil {
		return nil
	}
	delim, ok := token.(json.Delim)
	if !ok || delim != '{' {
		return nil
	}
	keys := []string{}
	for decoder.More() {
		keyToken, err := decoder.Token()
		if err != nil {
			return keys
		}
		key, ok := keyToken.(string)
		if !ok {
			return keys
		}
		var value json.RawMessage
		if err := decoder.Decode(&value); err != nil {
			return keys
		}
		keys = append(keys, key)
	}
	return keys
}

// ClaudeQueenFromEntry reads one queen_mail.claude_code entry, with upstream's
// defaults for anything missing or wrongly typed.
//
// Parity: framework/config.py::_claude_code_queen
func ClaudeQueenFromEntry(queenID string, entry map[string]any) ClaudeQueen {
	queen := ClaudeQueen{
		Kind:            KindClaudeCode,
		ID:              queenID,
		Name:            textOr(entry["name"], queenID),
		Title:           textOr(entry["title"], DefaultClaudeTitle),
		Command:         commandOf(entry["command"]),
		Auth:            authOf(entry["auth"]),
		APIKey:          textOr(entry["api_key"], ""),
		APIBase:         textOr(entry["api_base"], ""),
		ConfigDir:       textOr(entry["config_dir"], ""),
		Cwd:             textOr(entry["cwd"], ""),
		PermissionMode:  textOr(entry["permission_mode"], DefaultClaudePermissionMode),
		AllowedTools:    stringsList(entry["allowed_tools"]),
		DisallowedTools: stringsList(entry["disallowed_tools"]),
		AddDirs:         stringsList(entry["add_dirs"]),
		Model:           textOr(entry["model"], ""),
		TimeoutMinutes:  positiveInt(entry["timeout_minutes"], DefaultClaudeTimeoutMinutes),
		SystemPrompt:    textOr(entry["system_prompt"], ""),
		Env:             envMap(entry["env"]),
	}
	return normalizeClaudeQueen(queen)
}

// normalizeClaudeQueen fills the defaults a programmatically built entry may
// leave out, so the runner reads one shape whichever way the config arrived.
func normalizeClaudeQueen(queen ClaudeQueen) ClaudeQueen {
	if queen.Kind == "" {
		queen.Kind = KindClaudeCode
	}
	if queen.Name == "" {
		queen.Name = queen.ID
	}
	if queen.Title == "" {
		queen.Title = DefaultClaudeTitle
	}
	if len(queen.Command) == 0 {
		queen.Command = []string{DefaultClaudeCommand}
	}
	if queen.Auth != "api_key" && queen.Auth != "subscription" {
		queen.Auth = "api_key"
	}
	if queen.PermissionMode == "" {
		queen.PermissionMode = DefaultClaudePermissionMode
	}
	if queen.TimeoutMinutes < 1 {
		queen.TimeoutMinutes = DefaultClaudeTimeoutMinutes
	}
	return queen
}

// ACPQueenFromEntry reads one queen_mail.runners.acp entry.
func ACPQueenFromEntry(queenID string, entry map[string]any) AgentQueen {
	queen := AgentQueen{
		Kind:            KindACP,
		ID:              queenID,
		Name:            textOr(entry["name"], queenID),
		Title:           textOr(entry["title"], "ACP"),
		Command:         commandOfOptional(entry["command"]),
		Auth:            "agent",
		Cwd:             textOr(entry["cwd"], ""),
		TimeoutMinutes:  positiveInt(entry["timeout_minutes"], DefaultClaudeTimeoutMinutes),
		SystemPrompt:    textOr(entry["system_prompt"], ""),
		Env:             validatedEnv(entry["env"]),
		ProtocolVersion: positiveInt(entry["protocol_version"], 1),
		Permission:      permissionOf(entry["permission"]),
		Mode:            textOr(entry["mode"], ""),
		ConfigOptions:   configOptionsOf(entry["config_options"]),
		MaxSessions:     positiveInt(entry["max_sessions"], 4),
		IdleSeconds:     positiveInt(entry["idle_seconds"], 300),
		KindConfig:      entry,
	}
	return normalizeAgent(queen)
}

// commandOfOptional is commandOf without the "claude" fallback: an ACP entry
// with no command is a configuration error, not a Claude program.
func commandOfOptional(value any) []string {
	if text, ok := value.(string); ok && strings.TrimSpace(text) != "" {
		return []string{text}
	}
	return stringsList(value)
}

// permissionOf reads an ACP permission block, with the unattended defaults.
func permissionOf(value any) *PermissionPolicy {
	entries, ok := value.(map[string]any)
	if !ok {
		return nil
	}
	policy := &PermissionPolicy{Default: "deny", AllowOptionKinds: []string{"allow_once"}}
	if textOr(entries["default"], "") == "allow" {
		policy.Default = "allow"
	}
	if tools := stringsList(entries["allow_tools"]); len(tools) > 0 {
		policy.AllowTools = tools
	}
	if kinds := stringsList(entries["allow_option_kinds"]); len(kinds) > 0 {
		policy.AllowOptionKinds = kinds
	}
	return policy
}

// configOptionsOf reads an ACP queen's session config options. Values are
// strings because ACP's config select reports a string; a JSON tuple such as a
// model selection is stored as its compact JSON text.
func configOptionsOf(value any) map[string]string {
	entries, ok := value.(map[string]any)
	if !ok {
		return nil
	}
	out := make(map[string]string, len(entries))
	for key, raw := range entries {
		if key == "" || len(key) > 128 || strings.ContainsAny(key, "\x00\r\n") {
			continue
		}
		if text, ok := raw.(string); ok {
			out[key] = text
		}
	}
	if len(out) == 0 {
		return nil
	}
	return out
}

// validatedEnv keeps only string-to-string entries with shell-safe names. It
// is used for new runner kinds only; legacy claude_code keeps envMap.
func validatedEnv(value any) map[string]string {
	entries, ok := value.(map[string]any)
	if !ok {
		return nil
	}
	out := make(map[string]string, len(entries))
	for key, raw := range entries {
		if !validEnvName(key) {
			continue
		}
		if text, ok := raw.(string); ok {
			out[key] = text
		}
	}
	if len(out) == 0 {
		return nil
	}
	return out
}

func validEnvName(name string) bool {
	if name == "" {
		return false
	}
	for index, char := range name {
		switch {
		case char == '_':
		case char >= 'A' && char <= 'Z':
		case char >= 'a' && char <= 'z':
		case index > 0 && char >= '0' && char <= '9':
		default:
			return false
		}
	}
	return true
}

// normalizeAgent fills one agent's defaults by kind. Claude's branch is the
// historical normalizer unchanged; other kinds must not inherit Claude's
// command/auth defaults.
func normalizeAgent(queen AgentQueen) AgentQueen {
	if queen.Kind == "" {
		queen.Kind = KindClaudeCode
	}
	switch queen.Kind {
	case KindClaudeCode:
		return normalizeClaudeQueen(queen)
	case KindACP:
		if queen.Name == "" {
			queen.Name = queen.ID
		}
		if queen.Auth == "" {
			queen.Auth = "agent"
		}
		if queen.ProtocolVersion == 0 {
			queen.ProtocolVersion = 1
		}
		if queen.Permission == nil {
			queen.Permission = &PermissionPolicy{Default: "deny", AllowOptionKinds: []string{"allow_once"}}
		}
		if queen.MaxSessions == 0 {
			queen.MaxSessions = 4
		}
		if queen.IdleSeconds == 0 {
			queen.IdleSeconds = 300
		}
		if queen.TimeoutMinutes < 1 {
			queen.TimeoutMinutes = DefaultClaudeTimeoutMinutes
		}
		return queen
	default:
		if queen.Name == "" {
			queen.Name = queen.ID
		}
		if queen.TimeoutMinutes < 1 {
			queen.TimeoutMinutes = DefaultClaudeTimeoutMinutes
		}
		return queen
	}
}

// normalized makes a Config usable whichever way it was built: it seeds Agents
// from the legacy ClaudeCode projection when needed, normalizes every agent by
// kind, and rebuilds the ClaudeCode projection and order.
func (c Config) normalized() Config {
	if c.Agents == nil {
		c.Agents = map[string]AgentQueen{}
	}
	if c.UnknownRunners == nil {
		c.UnknownRunners = map[string]map[string]json.RawMessage{}
	}
	// Legacy/programmatic ClaudeCode entries are never dropped: Agents wins on
	// the same id, and a missing id is seeded from the compatibility map.
	for id, queen := range c.ClaudeCode {
		if _, exists := c.Agents[id]; !exists {
			c.Agents[id] = queen
		}
	}
	for id, queen := range c.Agents {
		queen.ID = id
		if queen.Kind == "" {
			queen.Kind = KindClaudeCode
		}
		c.Agents[id] = normalizeAgent(queen)
	}
	c.ClaudeCode = map[string]ClaudeQueen{}
	for id, queen := range c.Agents {
		if queen.Kind == KindClaudeCode {
			c.ClaudeCode[id] = queen
		}
	}
	if len(c.agentOrder) == 0 {
		c.agentOrder = sortedAgentIDs(c.Agents)
	} else {
		c.setAgentOrder(c.agentOrder)
	}
	return c
}

// commandOf is upstream's command parsing: a non-blank string is the program
// on its own; a list is the program and its arguments; anything else falls
// back to "claude".
func commandOf(value any) []string {
	if text, ok := value.(string); ok && strings.TrimSpace(text) != "" {
		return []string{text}
	}
	if command := stringsList(value); len(command) > 0 {
		return command
	}
	return []string{DefaultClaudeCommand}
}

func authOf(value any) string {
	if auth, ok := value.(string); ok && (auth == "api_key" || auth == "subscription") {
		return auth
	}
	return "api_key"
}

// stringsList keeps the non-empty strings of a JSON list, the way upstream's
// texts() does; a non-list is no list at all.
func stringsList(value any) []string {
	list, ok := value.([]any)
	if !ok {
		return nil
	}
	out := make([]string, 0, len(list))
	for _, item := range list {
		if text, ok := item.(string); ok && text != "" {
			out = append(out, text)
		}
	}
	return out
}

// envMap keeps the string-to-string pairs of a JSON object, as upstream's env
// parsing does.
func envMap(value any) map[string]string {
	entries, ok := value.(map[string]any)
	if !ok {
		return nil
	}
	out := make(map[string]string, len(entries))
	for key, raw := range entries {
		if text, ok := raw.(string); ok && key != "" {
			out[key] = text
		}
	}
	return out
}

// Includes reports whether queenID may write and be written to: the feature is
// on, and `queens` is unset, names her, or lists her among the Claude Code
// queens (who take part whatever `queens` says).
func (c Config) Includes(queenID string) bool {
	if !c.Enabled {
		return false
	}
	if _, agent := c.Agents[queenID]; agent {
		return true
	}
	if _, claude := c.ClaudeCode[queenID]; claude {
		return true
	}
	if c.Queens == nil {
		return true
	}
	for _, listed := range c.Queens {
		if listed == queenID {
			return true
		}
	}
	return false
}

// Claude returns the configured Claude Code queen queenID names.
func (c Config) Claude(queenID string) (ClaudeQueen, bool) {
	if queen, ok := c.Agents[queenID]; ok && queen.Kind == KindClaudeCode {
		return queen, true
	}
	queen, ok := c.ClaudeCode[queenID]
	return queen, ok
}

// positiveInt is Python's `isinstance(value, int) and value >= 1` guard with a
// fallback; json.Number keeps configuration.json's integer spelling.
func positiveInt(value any, fallback int) int {
	switch typed := value.(type) {
	case json.Number:
		if parsed, err := typed.Int64(); err == nil && parsed >= 1 {
			return int(parsed)
		}
	case float64:
		if typed >= 1 && typed == math.Trunc(typed) {
			return int(typed)
		}
	case float32:
		return positiveInt(float64(typed), fallback)
	case int:
		if typed >= 1 {
			return typed
		}
	case int64:
		if typed >= 1 {
			return int(typed)
		}
	}
	return fallback
}

func textOr(value any, fallback string) string {
	text, _ := value.(string)
	if strings.TrimSpace(text) == "" {
		return fallback
	}
	return text
}

// parseGroups keeps the well-formed group entries: a valid name and a list of
// non-empty, de-duplicated queen ids. Anything else is dropped, matching the
// config's tolerant parsing.
func parseGroups(raw map[string]any) map[string][]string {
	out := map[string][]string{}
	for name, value := range raw {
		name = strings.TrimSpace(name)
		if !validGroupName(name) {
			continue
		}
		list, ok := value.([]any)
		if !ok {
			continue
		}
		seen := map[string]bool{}
		members := make([]string, 0, len(list))
		for _, item := range list {
			member, ok := item.(string)
			if !ok || member == "" || seen[member] {
				continue
			}
			seen[member] = true
			members = append(members, member)
		}
		out[name] = members
	}
	return out
}

// validGroupName keeps a group name to [a-z0-9_-]{1,64}: it becomes part of
// the "group:<name>" address and is echoed back in errors.
func validGroupName(name string) bool {
	if name == "" || len(name) > 64 {
		return false
	}
	for _, r := range name {
		switch {
		case r >= 'a' && r <= 'z':
		case r >= '0' && r <= '9':
		case r == '-' || r == '_':
		default:
			return false
		}
	}
	return true
}
