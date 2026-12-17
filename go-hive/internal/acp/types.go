package acp

// ACP v1 wire types. The online specification is unreachable from this build
// environment; these shapes follow the repository's ACP drafts
// (docs/acp-client-design.html, docs/acp-queen-spec.html) and are marked
// "unverified" where the drafts disagree.

import (
	"encoding/json"
	"strings"
)

// ProtocolVersion is the only ACP version this client speaks.
const ProtocolVersion = 1

// rpcError is a JSON-RPC 2.0 error object.
type rpcError struct {
	Code    int             `json:"code"`
	Message string          `json:"message"`
	Data    json.RawMessage `json:"data,omitempty"`
}

// rpcMessage is one JSON-RPC request, response or notification.
type rpcMessage struct {
	JSONRPC string          `json:"jsonrpc"`
	ID      json.RawMessage `json:"id,omitempty"`
	Method  string          `json:"method,omitempty"`
	Params  json.RawMessage `json:"params,omitempty"`
	Result  json.RawMessage `json:"result,omitempty"`
	Error   *rpcError       `json:"error,omitempty"`
}

// ClientInfo identifies Hive to the agent.
type ClientInfo struct {
	Name    string `json:"name"`
	Version string `json:"version"`
}

// ClientCapabilities declares only what this client implements.
type ClientCapabilities struct {
	FS *FSCapabilities `json:"fs,omitempty"`
}

// FSCapabilities declares the file operations Hive answers.
type FSCapabilities struct {
	ReadTextFile  bool `json:"readTextFile,omitempty"`
	WriteTextFile bool `json:"writeTextFile,omitempty"`
}

// InitializeParams is the initialize request.
type InitializeParams struct {
	ProtocolVersion    int                `json:"protocolVersion"`
	ClientCapabilities ClientCapabilities `json:"clientCapabilities"`
	ClientInfo         ClientInfo         `json:"clientInfo"`
}

// SessionCapabilities are the agent's optional session features. Hermes
// reports resume/fork/list as objects ({}), not booleans, so they are kept
// raw and only their presence is tested.
type SessionCapabilities struct {
	Resume json.RawMessage `json:"resume,omitempty"`
	Load   json.RawMessage `json:"load,omitempty"`
	Fork   json.RawMessage `json:"fork,omitempty"`
	List   json.RawMessage `json:"list,omitempty"`
}

// HasResume reports whether the agent advertised session/resume.
func (s SessionCapabilities) HasResume() bool { return capabilitySet(s.Resume) }

// HasLoad reports whether the agent advertised session/load here (the
// top-level loadSession boolean is the baseline flag).
func (s SessionCapabilities) HasLoad() bool { return capabilitySet(s.Load) }

func capabilitySet(raw json.RawMessage) bool {
	text := strings.TrimSpace(string(raw))
	return text != "" && text != "null" && text != "false"
}

// AgentCapabilities are the agent's declared features.
type AgentCapabilities struct {
	LoadSession         bool                `json:"loadSession,omitempty"`
	SessionCapabilities SessionCapabilities `json:"sessionCapabilities,omitempty"`
}

// InitializeResult is the agent's initialize response.
type InitializeResult struct {
	ProtocolVersion   int               `json:"protocolVersion"`
	AgentCapabilities AgentCapabilities `json:"agentCapabilities"`
	AuthMethods       []map[string]any  `json:"authMethods,omitempty"`
	AgentInfo         map[string]any    `json:"agentInfo,omitempty"`
}

// EnvVar is one name/value pair in an MCP server's environment.
type EnvVar struct {
	Name  string `json:"name"`
	Value string `json:"value"`
}

// MCPServer is one stdio MCP server injected through session/new.
type MCPServer struct {
	Name    string   `json:"name"`
	Command string   `json:"command"`
	Args    []string `json:"args,omitempty"`
	Env     []EnvVar `json:"env,omitempty"`
}

// SessionNewParams is the session/new request.
type SessionNewParams struct {
	Cwd                   string      `json:"cwd"`
	MCPServers            []MCPServer `json:"mcpServers"`
	SystemPrompt          string      `json:"systemPrompt,omitempty"`
	AdditionalDirectories []string    `json:"additionalDirectories,omitempty"`
}

// SessionMode is one mode an agent offers in a session/new result.
type SessionMode struct {
	ID          string `json:"id"`
	Name        string `json:"name,omitempty"`
	Description string `json:"description,omitempty"`
}

// SessionModes is the modes block of session/new. Agents without modes leave
// it out, so a configured mode is validated only when this is present.
type SessionModes struct {
	CurrentModeID  string        `json:"currentModeId"`
	AvailableModes []SessionMode `json:"availableModes"`
}

// SetModeParams is the session/set_mode request.
type SetModeParams struct {
	SessionID string `json:"sessionId"`
	ModeID    string `json:"modeId"`
}

// SetConfigOptionParams is the session/set_config_option request. Value is the
// string the agent's config select reports (for a model tuple, its JSON text).
type SetConfigOptionParams struct {
	SessionID string `json:"sessionId"`
	ConfigID  string `json:"configId"`
	Value     string `json:"value"`
}

// SessionNewResult is the session/new response.
type SessionNewResult struct {
	SessionID string        `json:"sessionId"`
	Modes     *SessionModes `json:"modes,omitempty"`
}

// SessionRefParams resumes or loads a session.
type SessionRefParams struct {
	SessionID  string      `json:"sessionId"`
	Cwd        string      `json:"cwd"`
	MCPServers []MCPServer `json:"mcpServers"`
}

// ContentBlock is one prompt block.
type ContentBlock struct {
	Type string `json:"type"`
	Text string `json:"text,omitempty"`
}

// PromptParams is the session/prompt request.
type PromptParams struct {
	SessionID string         `json:"sessionId"`
	Prompt    []ContentBlock `json:"prompt"`
}

// PromptResult is the v1 session/prompt response.
type PromptResult struct {
	StopReason string `json:"stopReason"`
}

// SessionUpdateParams is the session/update notification.
type SessionUpdateParams struct {
	SessionID string         `json:"sessionId"`
	Update    map[string]any `json:"update"`
}

// SessionCancelParams is the session/cancel notification.
type SessionCancelParams struct {
	SessionID string `json:"sessionId"`
}

// PermissionOption is one choice offered to the client.
type PermissionOption struct {
	OptionID string `json:"optionId"`
	Name     string `json:"name"`
	Kind     string `json:"kind"`
}

// ToolCallRef identifies the tool call a permission request is about.
type ToolCallRef struct {
	Title string `json:"title"`
	Kind  string `json:"kind"`
}

// PermissionRequestParams is the session/request_permission request.
type PermissionRequestParams struct {
	SessionID string             `json:"sessionId"`
	ToolCall  ToolCallRef        `json:"toolCall"`
	Options   []PermissionOption `json:"options"`
}

// PermissionOutcome is the client's answer.
type PermissionOutcome struct {
	Outcome  string `json:"outcome"`
	OptionID string `json:"optionId,omitempty"`
}

// PermissionResponse is the response body.
type PermissionResponse struct {
	Outcome PermissionOutcome `json:"outcome"`
}
