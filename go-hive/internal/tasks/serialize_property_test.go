package tasks

import (
	"encoding/json"
	"reflect"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// Parity-exempt: 属性测试，由历史缺陷 7ecd0a24（blocks/blocked_by 空值被序列化为 null）
// 推导——任意任务记录经 SerializeRecord 再 json.Marshal：blocks 与 blocked_by 永远是
// JSON 数组（nil 也序列化为 []），非空时元素逐一相同；metadata 深拷贝且可完整往返。
func TestPropertySerializeRecordNeverEmitsNullSlices(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		record := &TaskRecord{
			ID:          g.IntRange(0, 1<<20),
			Subject:     g.String(),
			Description: g.String(),
			Status:      TaskStatus(g.StringOf("abcdefghijklmnopqrstuvwxyz_", 10)),
		}
		if g.Bool() {
			record.Blocks = propIntSlice(g)
		}
		if g.Bool() {
			record.BlockedBy = propIntSlice(g)
		}
		if g.Bool() {
			record.Metadata = map[string]any{}
			for i, n := 0, g.IntRange(0, 3); i < n; i++ {
				record.Metadata[g.StringOf("abcdefghijklmnopqrstuvwxyz_", 8)] = g.OneOf("x", "y")
			}
		}
		serialized := SerializeRecord(record)
		if serialized == nil {
			g.Fatalf("SerializeRecord returned nil for %+v", record)
		}
		encoded, err := json.Marshal(serialized)
		if err != nil {
			g.Fatalf("marshal: %v", err)
		}
		var fields map[string]json.RawMessage
		if err := json.Unmarshal(encoded, &fields); err != nil {
			g.Fatalf("decode: %v", err)
		}
		for _, field := range []string{"blocks", "blocked_by"} {
			if string(fields[field]) == "null" || len(fields[field]) == 0 {
				g.Fatalf("%s serialized as %s for %+v", field, fields[field], record)
			}
			var got []int
			if err := json.Unmarshal(fields[field], &got); err != nil {
				g.Fatalf("%s = %s is not an int array: %v", field, fields[field], err)
			}
			var want []int
			switch field {
			case "blocks":
				want = record.Blocks
			default:
				want = record.BlockedBy
			}
			if len(got) != len(want) {
				g.Fatalf("%s = %v, want %v", field, got, want)
			}
			for i := range want {
				if got[i] != want[i] {
					g.Fatalf("%s[%d] = %d, want %d", field, i, got[i], want[i])
				}
			}
		}
		if record.Metadata != nil && !reflect.DeepEqual(serialized["metadata"], record.Metadata) {
			g.Fatalf("metadata = %#v, want %#v", serialized["metadata"], record.Metadata)
		}
		if record.Metadata != nil {
			serialized["metadata"].(map[string]any)["mutated"] = true
			if _, leaked := record.Metadata["mutated"]; leaked {
				g.Fatalf("serialized metadata aliases the record's map")
			}
		}
		if SerializeRecord(nil) != nil {
			g.Fatalf("SerializeRecord(nil) must stay nil")
		}
	})
}

func propIntSlice(g *proptest.Gen) []int {
	n := g.IntRange(0, 4)
	out := make([]int, 0, n)
	for i := 0; i < n; i++ {
		out = append(out, g.IntRange(0, 1<<20))
	}
	return out
}
