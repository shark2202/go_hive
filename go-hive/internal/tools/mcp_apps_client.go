package tools

import (
	"encoding/json"
	"fmt"
)

type MCPAppsClient interface {
	// CallToolDual executes tools/call once and returns both the value the
	// legacy CallTool would have returned and the raw result. Deriving both
	// from one response is what makes INV-MCPAPP-17 (graceful degradation)
	// and INV-MCPAPP-18 (non-UI path unchanged) hold by construction.
	CallToolDual(name string, arguments map[string]any) (*MCPCallOutcome, error)
	// ReadResource executes resources/read and returns the raw result.
	ReadResource(uri string) (json.RawMessage, error)
}

type MCPCallOutcome struct {
	Legacy any
	Raw    json.RawMessage
}

func mcpCallResultValue(server, transport, toolName string, raw json.RawMessage) (any, error) {
	var result struct {
		IsError bool  `json:"isError"`
		Content []any `json:"content"`
	}
	if err := json.Unmarshal(raw, &result); err != nil {
		return nil, err
	}
	if result.IsError {
		errorText := ""
		if len(result.Content) > 0 {
			if item, ok := result.Content[0].(map[string]any); ok {
				if text, ok := item["text"].(string); ok {
					errorText = text
				}
			}
		}
		return nil, fmt.Errorf("[Server: %s] [Transport: %s] Tool '%s' failed: %s",
			server, transport, toolName, errorText)
	}

	if len(result.Content) == 0 {
		return nil, nil
	}
	text, imageParts := SplitMCPContent(result.Content)
	if len(imageParts) > 0 {
		return map[string]any{"_text": text, "_images": imageParts}, nil
	}
	if text == "" {
		return nil, nil
	}
	return text, nil
}

func readResourceRPC(rpc func(method string, params map[string]any) (json.RawMessage, error), uri string) (json.RawMessage, error) {
	if uri == "" {
		return nil, &MCPAppsError{Code: "invalid_uri", Message: "empty resource uri"}
	}
	return rpc("resources/read", map[string]any{"uri": uri})
}

type MCPAppsHost interface {
	// AppClient returns the connected client for server, if it can serve
	// MCP Apps.
	AppClient(server string) (MCPAppsClient, bool)
	// AppTool returns the tool metadata for a tool a View shipped by
	// server may call (visibility includes "app").
	AppTool(server, remoteName string) (MCPTool, bool)
	// AppServers lists servers that currently have app-callable tools.
	AppServers() []string
}

func ProcessMCPApps() MCPAppsHost {
	host, _ := ProcessMCP().(MCPAppsHost)
	return host
}
