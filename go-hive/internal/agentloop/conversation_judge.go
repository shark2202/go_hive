package agentloop

// Level 2b conversation-aware judge.
//
// Upstream upgrades the implicit judge to a conversation-aware quality gate
// when an AgentSpec declares success criteria: after Level 0/Level 2 pass (all
// output keys set, no tool calls in the turn), a fast LLM call reads the recent
// conversation and the output accumulator and decides whether the phase really
// met its criteria. The protocol is a three-line text response
// (ACTION/CONFIDENCE/FEEDBACK), not the JSON `passes/explanation` contract of
// framework/testing/llm_judge.py; the two judges serve different levels.
//
// Failure policy mirrors upstream: an empty response or a judge-call exception
// ACCEPTs the turn with confidence 0.5 — Level 0 already passed, so a judge
// outage must not stall the loop.
//
// Parity: framework/orchestrator/conversation_judge.py::evaluate_phase_completion

import (
	"context"
	"errors"
	"fmt"
	"log"
	"math"
	"sort"
	"strconv"
	"strings"

	"github.com/shark2202/go_hive/go-hive/internal/llm"
)

const (
	// conversationJudgeSystemPrompt is upstream's system prompt, verbatim.
	conversationJudgeSystemPrompt = "You are a quality judge evaluating whether a phase of work is complete. Be concise. Evaluate based on the success criteria, not on style."

	// conversationJudgeUserTemplate is upstream's f-string, with the five
	// interpolated fields as %s. It has no trailing newline.
	conversationJudgeUserTemplate = `Evaluate this phase:

PHASE: %s
DESCRIPTION: %s

SUCCESS CRITERIA:
%s

OUTPUTS SET:
%s

RECENT CONVERSATION:
%s

Has this phase accomplished its goal based on the success criteria?

Respond in exactly this format:
ACTION: ACCEPT or RETRY
CONFIDENCE: 0.X
FEEDBACK: (reason if RETRY, empty if ACCEPT)`

	// conversationJudgeRecentMessages is upstream's max_messages default.
	conversationJudgeRecentMessages = 10
	// conversationJudgeMinMaxTokens is upstream's max(1024, max_context_tokens // 5).
	conversationJudgeMinMaxTokens = 1024
	// conversationJudgeToolResultPreview is upstream's 500-char tool-result cap.
	conversationJudgeToolResultPreview = 500
	// conversationJudgeSetOutputArgPreview is upstream's 1000-char set_output
	// argument cap (the judge must see the value, not just the tool name).
	conversationJudgeSetOutputArgPreview = 1000
	// conversationJudgeListPreviewItems is upstream's value[:8] list preview.
	conversationJudgeListPreviewItems = 8
	// conversationJudgeListItemPreview is upstream's 150-char per-item cap.
	conversationJudgeListItemPreview = 150
	// conversationJudgeValuePreview is upstream's 2000-char scalar/dict cap.
	conversationJudgeValuePreview = 2000
)

// PhaseVerdict is the parsed Level 2b judge response.
//
// Parity: framework/orchestrator/conversation_judge.py::PhaseVerdict
type PhaseVerdict struct {
	Action     JudgeAction
	Confidence float64
	Feedback   string
}

// ConversationJudge runs upstream's Level 2b conversation-aware evaluation
// against a loop completer.
type ConversationJudge struct {
	Completer llm.Completer
}

// EvaluatePhaseCompletion builds the Level 2b prompt, asks the model, and
// parses the ACTION/CONFIDENCE/FEEDBACK verdict. Errors and empty responses
// ACCEPT with confidence 0.5, like upstream; a cancelled context propagates
// (upstream's `except Exception` does not catch asyncio.CancelledError).
//
// accumulator is the already-computed OutputAccumulator; order is the key
// order its successful set_output calls first produced (Python dict insertion
// order). A nil/partial order falls back to sorted remaining keys so the prompt
// stays deterministic.
//
// Parity: framework/orchestrator/conversation_judge.py::evaluate_phase_completion
func (j *ConversationJudge) EvaluatePhaseCompletion(
	ctx context.Context,
	conversation *NodeConversation,
	phaseName string,
	phaseDescription string,
	successCriteria string,
	accumulator map[string]any,
	order []string,
	maxContextTokens int,
) (PhaseVerdict, error) {
	if j == nil || j.Completer == nil {
		return PhaseVerdict{Action: JudgeAccept, Confidence: 0.5}, nil
	}
	recent := extractRecentContext(conversation, conversationJudgeRecentMessages)
	outputs := formatOutputs(accumulator, order)
	prompt := fmt.Sprintf(
		conversationJudgeUserTemplate,
		phaseName,
		phaseDescription,
		successCriteria,
		outputs,
		recent,
	)
	// Parity-exempt: llm.Completer exposes no per-call retry budget; upstream
	// passes max_retries=1 to llm.acomplete. The provider's own rate-limit /
	// empty-response retries still apply. Anchor:
	// core/framework/orchestrator/conversation_judge.py:87-93.
	completion, err := j.Completer.AComplete(ctx, llm.CompletionRequest{
		Messages:  []llm.ChatMessage{{Role: RoleUser, Content: prompt}},
		System:    conversationJudgeSystemPrompt,
		MaxTokens: conversationJudgeMaxTokens(maxContextTokens),
	})
	if err != nil {
		if errors.Is(err, context.Canceled) || errors.Is(ctx.Err(), context.Canceled) {
			return PhaseVerdict{}, context.Canceled
		}
		log.Printf("Level 2 judge failed, accepting by default: %v", err)
		return PhaseVerdict{Action: JudgeAccept, Confidence: 0.5}, nil
	}
	if strings.TrimSpace(completion.Content) == "" {
		log.Printf("Level 2 judge: empty response, accepting by default")
		return PhaseVerdict{Action: JudgeAccept, Confidence: 0.5}, nil
	}
	return parsePhaseVerdict(completion.Content), nil
}

// conversationJudgeMaxTokens mirrors upstream's max(1024, max_context_tokens // 5).
func conversationJudgeMaxTokens(maxContextTokens int) int {
	tokens := maxContextTokens / 5
	if tokens < conversationJudgeMinMaxTokens {
		return conversationJudgeMinMaxTokens
	}
	return tokens
}

// extractRecentContext renders the last maxMessages conversation messages for
// the judge. Tool results are truncated to 500 chars; an assistant message with
// empty content but tool calls is summarized so the judge can see set_output
// values even when the assistant body is empty.
//
// Parity: framework/orchestrator/conversation_judge.py::_extract_recent_context
func extractRecentContext(conversation *NodeConversation, maxMessages int) string {
	if conversation == nil {
		return "(no messages)"
	}
	messages := conversation.Messages()
	if len(messages) > maxMessages {
		messages = messages[len(messages)-maxMessages:]
	}
	parts := make([]string, 0, len(messages))
	for _, msg := range messages {
		role := strings.ToUpper(msg.Role)
		content := msg.Content
		if msg.Role == RoleTool && len([]rune(content)) > conversationJudgeToolResultPreview {
			content = truncateRunes(content, conversationJudgeToolResultPreview) + "..."
		}
		if msg.Role == RoleAssistant && strings.TrimSpace(content) == "" && len(msg.ToolCalls) > 0 {
			tcParts := make([]string, 0, len(msg.ToolCalls))
			for _, tc := range msg.ToolCalls {
				fn, _ := tc["function"].(map[string]any)
				name, _ := fn["name"].(string)
				args, _ := fn["arguments"].(string)
				if name == "set_output" {
					// Show the value so the judge can evaluate content quality.
					tcParts = append(tcParts, fmt.Sprintf("  called %s(%s)", name, truncateRunes(args, conversationJudgeSetOutputArgPreview)))
				} else {
					tcParts = append(tcParts, fmt.Sprintf("  called %s(...)", name))
				}
			}
			content = "Tool calls:\n" + strings.Join(tcParts, "\n")
		}
		if stripped := strings.TrimSpace(content); stripped != "" {
			parts = append(parts, fmt.Sprintf("[%s]: %s", role, stripped))
		}
	}
	if len(parts) == 0 {
		return "(no messages)"
	}
	return strings.Join(parts, "\n")
}

// formatOutputs renders accumulator values structurally: lists show their count
// and first eight items (150 chars each), while dicts and scalars get a
// 2000-char cap. Key order follows the accumulator's set_output insertion
// order; any key missing from order is appended sorted.
//
// Parity: framework/orchestrator/conversation_judge.py::_format_outputs
func formatOutputs(accumulator map[string]any, order []string) string {
	if len(accumulator) == 0 {
		return "(none)"
	}
	parts := make([]string, 0, len(accumulator))
	for _, key := range orderedAccumulatorKeys(accumulator, order) {
		value := accumulator[key]
		var valStr string
		switch list := value.(type) {
		case []any:
			valStr = formatOutputList(list)
		case []string:
			items := make([]any, len(list))
			for i, item := range list {
				items[i] = item
			}
			valStr = formatOutputList(items)
		default:
			valStr = truncatedPythonStr(value, conversationJudgeValuePreview)
		}
		parts = append(parts, fmt.Sprintf("  %s: %s", key, valStr))
	}
	return strings.Join(parts, "\n")
}

// formatOutputList renders upstream's list preview: `list (N items):` plus the
// first eight `    [i]: value` lines, then `    ... and N more`.
func formatOutputList(list []any) string {
	preview := list
	if len(preview) > conversationJudgeListPreviewItems {
		preview = preview[:conversationJudgeListPreviewItems]
	}
	items := make([]string, 0, len(preview))
	for i, item := range preview {
		itemStr := pythonStr(item)
		if len([]rune(itemStr)) > conversationJudgeListItemPreview {
			itemStr = truncateRunes(itemStr, conversationJudgeListItemPreview) + "..."
		}
		items = append(items, fmt.Sprintf("    [%d]: %s", i, itemStr))
	}
	valStr := fmt.Sprintf("list (%d items):\n%s", len(list), strings.Join(items, "\n"))
	if len(list) > conversationJudgeListPreviewItems {
		valStr += fmt.Sprintf("\n    ... and %d more", len(list)-conversationJudgeListPreviewItems)
	}
	return valStr
}

// orderedAccumulatorKeys returns the accumulated keys in the set_output order
// supplied by the caller, then any remaining keys sorted. Sorting is a
// determinism fallback only (Go maps have no insertion order).
func orderedAccumulatorKeys(accumulator map[string]any, order []string) []string {
	keys := make([]string, 0, len(accumulator))
	seen := make(map[string]struct{}, len(accumulator))
	for _, key := range order {
		if _, ok := accumulator[key]; !ok {
			continue
		}
		if _, dup := seen[key]; dup {
			continue
		}
		seen[key] = struct{}{}
		keys = append(keys, key)
	}
	rest := make([]string, 0, len(accumulator)-len(keys))
	for key := range accumulator {
		if _, ok := seen[key]; !ok {
			rest = append(rest, key)
		}
	}
	sort.Strings(rest)
	return append(keys, rest...)
}

// parsePhaseVerdict parses upstream's three-line response. Only the uppercase
// `ACTION:` / `CONFIDENCE:` / `FEEDBACK:` prefixes count; an unrecognized
// action or unparseable confidence keeps the default. Defaults: ACCEPT, 0.8.
//
// Parity: framework/orchestrator/conversation_judge.py::_parse_verdict
func parsePhaseVerdict(response string) PhaseVerdict {
	verdict := PhaseVerdict{Action: JudgeAccept, Confidence: 0.8}
	for _, line := range strings.Split(strings.TrimSpace(response), "\n") {
		line = strings.TrimSpace(line)
		switch {
		case strings.HasPrefix(line, "ACTION:"):
			action := strings.ToUpper(strings.TrimSpace(strings.SplitN(line, ":", 2)[1]))
			if action == string(JudgeAccept) || action == string(JudgeRetry) {
				verdict.Action = JudgeAction(action)
			}
		case strings.HasPrefix(line, "CONFIDENCE:"):
			if value, err := strconv.ParseFloat(strings.TrimSpace(strings.SplitN(line, ":", 2)[1]), 64); err == nil {
				verdict.Confidence = value
			}
		case strings.HasPrefix(line, "FEEDBACK:"):
			verdict.Feedback = strings.TrimSpace(strings.SplitN(line, ":", 2)[1])
		}
	}
	return verdict
}

// truncatedPythonStr renders a scalar/container with upstream's 2000-char cap
// and an ellipsis when it was cut.
func truncatedPythonStr(value any, limit int) string {
	rendered := pythonStr(value)
	if len([]rune(rendered)) > limit {
		return truncateRunes(rendered, limit) + "..."
	}
	return rendered
}

// pythonStr renders a value like Python's str(): strings verbatim, containers
// and scalars via Python repr. It only needs to cover the JSON-decoded value
// shapes an output accumulator can hold.
func pythonStr(value any) string {
	if text, ok := value.(string); ok {
		return text
	}
	return pythonRepr(value)
}

// pythonRepr renders a value like Python's repr(): single-quoted strings,
// True/False/None, and bracketed containers.
//
// Parity-exempt: two representational edges cannot be reproduced from Go's
// JSON-decoded `any`: (1) numeric formatting cannot distinguish a JSON int from
// a JSON float (both are float64), so integral values render without the
// trailing ".0" Python prints for a float; (2) nested dict keys render sorted
// because Go maps have no insertion order. Anchor:
// core/framework/orchestrator/conversation_judge.py:143-178 (str(value)).
func pythonRepr(value any) string {
	switch typed := value.(type) {
	case nil:
		return "None"
	case string:
		return pythonStringRepr(typed)
	case bool:
		if typed {
			return "True"
		}
		return "False"
	case float64:
		return pythonFloatRepr(typed)
	case float32:
		return pythonFloatRepr(float64(typed))
	case int:
		return strconv.Itoa(typed)
	case int64:
		return strconv.FormatInt(typed, 10)
	case []any:
		items := make([]string, 0, len(typed))
		for _, item := range typed {
			items = append(items, pythonRepr(item))
		}
		return "[" + strings.Join(items, ", ") + "]"
	case []string:
		items := make([]string, 0, len(typed))
		for _, item := range typed {
			items = append(items, pythonStringRepr(item))
		}
		return "[" + strings.Join(items, ", ") + "]"
	case map[string]any:
		keys := make([]string, 0, len(typed))
		for key := range typed {
			keys = append(keys, key)
		}
		sort.Strings(keys)
		items := make([]string, 0, len(keys))
		for _, key := range keys {
			items = append(items, pythonStringRepr(key)+": "+pythonRepr(typed[key]))
		}
		return "{" + strings.Join(items, ", ") + "}"
	default:
		return fmt.Sprint(value)
	}
}

// pythonStringRepr single-quotes and escapes a string like repr().
func pythonStringRepr(value string) string {
	escaped := strings.ReplaceAll(value, `\`, `\\`)
	escaped = strings.ReplaceAll(escaped, `'`, `\'`)
	escaped = strings.ReplaceAll(escaped, "\n", `\n`)
	escaped = strings.ReplaceAll(escaped, "\r", `\r`)
	escaped = strings.ReplaceAll(escaped, "\t", `\t`)
	return "'" + escaped + "'"
}

// pythonFloatRepr renders a float with Python's shortest round-trip form.
func pythonFloatRepr(value float64) string {
	if math.IsInf(value, 1) {
		return "inf"
	}
	if math.IsInf(value, -1) {
		return "-inf"
	}
	if math.IsNaN(value) {
		return "nan"
	}
	return strconv.FormatFloat(value, 'g', -1, 64)
}
