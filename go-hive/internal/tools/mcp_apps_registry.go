package tools

import (
	"fmt"
	"sort"
)

func (r *ToolRegistry) callMCPAppTool(client MCPClient, toolName, remoteName string, merged, inputs map[string]any, ui *MCPToolUI) (any, bool) {
	apps, ok := client.(MCPAppsClient)
	if !ok {
		r.logWarning(fmt.Sprintf("MCP tool '%s' declares a UI but server '%s' cannot read resources; serving text only", toolName, client.Config().Name))
		return nil, false
	}
	outcome, err := apps.CallToolDual(remoteName, merged)
	if err != nil {
		inputsStr := truncateInputs(inputs)
		r.emit(LogRecord{
			Level:   "error",
			Message: fmt.Sprintf("MCP tool '%s' execution failed: %v\nInputs: %s", toolName, err, inputsStr),
			Err:     err,
		})
		return map[string]any{"error": err.Error()}, true
	}
	if outcome == nil {
		return nil, true
	}
	legacy := MaybeInlineBrowserImage(toolName, outcome.Legacy)
	if len(outcome.Raw) == 0 {
		return legacy, true
	}
	result, derr := DecodeMCPCallResult(outcome.Raw)
	if derr != nil {
		r.logWarning(fmt.Sprintf("MCP tool '%s': UI result dropped, serving text: %v", toolName, derr))
		return legacy, true
	}
	return attachMCPAppUI(legacy, mcpAppDescriptor(ui, client.Config().Name, remoteName, inputs, result)), true
}

func mcpAppDescriptor(ui *MCPToolUI, server, remoteName string, inputs map[string]any, result *MCPCallResult) map[string]any {
	args := map[string]any{}
	for k, v := range inputs {
		args[k] = v
	}
	visibility := append([]string(nil), ui.Visibility...)
	sort.Strings(visibility)
	return map[string]any{
		"resource_uri": ui.ResourceURI,
		"server":       server,
		"tool":         remoteName,
		"visibility":   visibility,
		"arguments":    args,
		"result":       result.ToMap(),
		"mime_types":   []string{MCPAppMimeType},
	}
}

func attachMCPAppUI(legacy any, descriptor map[string]any) any {
	ui := []map[string]any{descriptor}
	if m, ok := legacy.(map[string]any); ok {
		out := make(map[string]any, len(m)+2)
		for k, v := range m {
			out[k] = v
		}
		out["_ui"] = ui
		out["_legacy"] = legacy
		return out
	}
	return map[string]any{"_ui": ui, "_legacy": legacy}
}
