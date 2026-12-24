package server

import (
	"bytes"
	"encoding/json"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// Parity-exempt: 属性测试，由历史缺陷 ecab69e3（SSE data 行被 payload 换行拆帧）推导——
// 任意 payload 字符串（含 CR/LF、CRLF 双行、NUL、U+2028、emoji、随机码点）经两种 SSE
// 写入器后必须恰好产生一帧：以空行结尾、仅含一个空行分隔、data 行与 json.Marshal 输出逐字节一致。
func TestPropertySSEPayloadNeverSplitsTheFrame(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		payload := map[string]any{"key": g.String(), "value": g.String(), "extra": g.String()}
		if g.Bool() {
			payload["nested"] = map[string]any{"lines": g.Strings(3)}
		}
		wantJSON, err := json.Marshal(payload)
		if err != nil {
			g.Fatalf("marshal: %v", err)
		}
		named := g.Bool()
		recorder := httptest.NewRecorder()
		if named {
			writeNamedSSEEvent(recorder, recorder, "snapshot", payload)
		} else {
			writeSSEData(recorder, recorder, payload)
		}
		body := recorder.Body.String()
		if !strings.HasSuffix(body, "\n\n") || strings.Count(body, "\n\n") != 1 {
			g.Fatalf("payload split the frame into %d frames: %q", strings.Count(body, "\n\n"), body)
		}
		lines := strings.Split(strings.TrimSuffix(body, "\n\n"), "\n")
		if named && (len(lines) != 2 || lines[0] != "event: snapshot") {
			g.Fatalf("named frame lines = %#v", lines)
		}
		if !named && len(lines) != 1 {
			g.Fatalf("data-only frame lines = %#v", lines)
		}
		data := strings.TrimPrefix(lines[len(lines)-1], "data: ")
		if !bytes.Equal([]byte(data), wantJSON) {
			g.Fatalf("data line = %q, want %q", data, wantJSON)
		}
	})
}
