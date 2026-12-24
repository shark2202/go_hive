package agentloop

import (
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

func propPartSnapshot(t *testing.T, dir string) map[string]string {
	t.Helper()
	out := map[string]string{}
	entries, err := os.ReadDir(dir)
	if err != nil {
		if os.IsNotExist(err) {
			return out
		}
		t.Fatalf("readdir %s: %v", dir, err)
	}
	for _, entry := range entries {
		if entry.IsDir() {
			continue
		}
		data, err := os.ReadFile(filepath.Join(dir, entry.Name()))
		if err != nil {
			t.Fatalf("read %s: %v", entry.Name(), err)
		}
		out[entry.Name()] = string(data)
	}
	return out
}

// Parity-exempt: 属性测试，由历史缺陷 55b647ab #7（RestoreConversation 盲信 cursor，
// 陈旧 cursor 覆盖历史）推导——任意 parts / partials / cursor 组合下，恢复后的
// next_seq 必须是 cursor、最大 part 序号 +1 与存活 partial 序号 +1 三者的最大值，
// 且追加一条消息不得覆盖任何既有 part。
func TestPropertyRestoreNeverHandsOutAnExistingSeq(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		store := NewFileConversationStore(t.TempDir())
		if err := store.WriteMeta(map[string]any{"system_prompt": "property"}); err != nil {
			g.Fatalf("write meta: %v", err)
		}
		maxPart := -1
		for i, n := 0, g.IntRange(0, 8); i < n; i++ {
			seq := g.IntRange(0, 20)
			message := Message{Seq: seq, Role: RoleUser, Content: fmt.Sprintf("m%d", seq)}
			if err := store.WritePart(seq, message.ToStorageDict()); err != nil {
				g.Fatalf("write part %d: %v", seq, err)
			}
			if seq > maxPart {
				maxPart = seq
			}
		}
		partials := map[int]bool{}
		for i, n := 0, g.IntRange(0, 3); i < n; i++ {
			seq := g.IntRange(0, 20)
			partials[seq] = true
			if err := store.WritePartial(seq, map[string]any{"seq": seq, "role": "assistant", "content": "p"}); err != nil {
				g.Fatalf("write partial %d: %v", seq, err)
			}
		}
		cursorNext := g.IntRange(-3, 25)
		cursorParsed := true
		cursor := map[string]any{}
		switch g.IntRange(0, 2) {
		case 0:
			cursor["next_seq"] = cursorNext
		case 1:
			cursor["next_seq"] = strconv.Itoa(cursorNext)
			cursorParsed = false
		case 2:
			cursor["iteration"] = cursorNext
			cursorParsed = false
		}
		if err := store.WriteCursor(cursor); err != nil {
			g.Fatalf("write cursor: %v", err)
		}

		conv, err := RestoreConversation(store, nil, nil)
		if err != nil {
			g.Fatalf("restore: %v", err)
		}
		if conv == nil {
			g.Fatalf("restore returned no conversation")
		}
		want := 0
		if cursorParsed && cursorNext > want {
			want = cursorNext
		}
		if maxPart+1 > want {
			want = maxPart + 1
		}
		for seq := range partials {
			if seq >= want && seq+1 > want {
				want = seq + 1
			}
		}
		if conv.NextSeq() != want {
			g.Fatalf("next_seq = %d, want %d (cursor %d parsed=%v, max part %d, partials %v)",
				conv.NextSeq(), want, cursorNext, cursorParsed, maxPart, partials)
		}

		before := propPartSnapshot(t, store.partsDir)
		if _, err := conv.AddUserMessage("appended", UserMessageOptions{}); err != nil {
			g.Fatalf("append: %v", err)
		}
		for name, content := range before {
			after, err := os.ReadFile(filepath.Join(store.partsDir, name))
			if err != nil {
				g.Fatalf("part %s vanished after appending at seq %d: %v", name, want, err)
			}
			if string(after) != content {
				g.Fatalf("appending at seq %d overwrote part %s", want, name)
			}
		}
		if _, err := os.Stat(filepath.Join(store.partsDir, partFileName(want))); err != nil {
			g.Fatalf("appended message was not stored at seq %d: %v", want, err)
		}
	})
}
