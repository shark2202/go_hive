package acp

import (
	"path/filepath"
	"testing"
)

// FreeHand sends tool output as content blocks, not a plain text field:
// [{"type":"content","content":{"type":"text","text":"..."}}]. The dashboard
// transcript must keep that text, and its "failed" status must count as an error.
// Parity-exempt: FreeHand content-block tool output is a Go-observed ACP client shape, not a Python-tested behaviour.
func TestApplyUpdateReadsFreeHandToolOutput(t *testing.T) {
	path := filepath.Join(t.TempDir(), "transcript.jsonl")
	transcript, err := OpenTranscript(path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = transcript.Close() })

	sink := &turnSink{transcript: transcript, turn: "1", text: &turnText{}}
	applyUpdate(sink, map[string]any{
		"sessionUpdate": "tool_call_update",
		"toolCallId":    "call-1",
		"title":         "Run bash",
		"status":        "completed",
		"content": []any{map[string]any{
			"type":    "content",
			"content": map[string]any{"type": "text", "text": "hello"},
		}},
	})
	applyUpdate(sink, map[string]any{
		"sessionUpdate": "tool_call_update",
		"toolCallId":    "call-2",
		"title":         "Run bash",
		"status":        "failed",
		"content": []any{map[string]any{
			"type":    "content",
			"content": map[string]any{"type": "text", "text": "boom"},
		}},
	})

	entries := ReadTranscript(path)
	if len(entries) != 2 {
		t.Fatalf("entries = %+v", entries)
	}
	if entries[0].Kind != "tool_result" || entries[0].Text != "hello" ||
		entries[0].Status != "completed" || entries[0].Error {
		t.Fatalf("completed entry = %+v", entries[0])
	}
	if entries[1].Text != "boom" || entries[1].Status != "failed" || !entries[1].Error {
		t.Fatalf("failed entry = %+v", entries[1])
	}
}
