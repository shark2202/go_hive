package session

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"strconv"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

func propStrictlyInside(root, target string) bool {
	rel, err := filepath.Rel(root, target)
	if err != nil {
		return false
	}
	return rel != "." && rel != ".." && !strings.HasPrefix(rel, ".."+string(filepath.Separator))
}

func propValidIDs(g *proptest.Gen) string {
	return g.OneOf(g.Path(), g.String(), g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_-.", 40), "session_20261125_100000_abc123")
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-01（自定义 session_id 路径穿越）推导——
// 任何被 ValidSegment 接受的 ID 拼进任意根目录后都必须仍是根目录的直接子节点，
// 且 Store.Dir 与之一致；任何带分隔符、NUL、点段或超长的输入都必须被拒绝。
func TestPropertyValidSegmentConfinesAcceptedIDs(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		id := propValidIDs(g)
		root := filepath.Join(g.OneOf("/", "/tmp", "/home/u", "/Users/x/.hive_go"), "sessions")
		if !ValidSegment(id) {
			return
		}
		joined := filepath.Join(root, id)
		if !propStrictlyInside(root, joined) {
			g.Fatalf("accepted id %q escapes %q: %q", id, root, joined)
		}
		if filepath.Base(joined) != id {
			g.Fatalf("accepted id %q was rewritten by Join to %q", id, filepath.Base(joined))
		}
		dir, err := NewStore(root).Dir(id)
		if err != nil || !propStrictlyInside(root, dir) {
			g.Fatalf("Store.Dir(%q) = %q, %v; want a strict child of %q", id, dir, err, root)
		}
	})
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-01 推导——遍历形态的 ID 一律被拒，
// Store.Conversations 对非法 ID 不得落到根目录之外。
func TestPropertyValidSegmentRejectsEveryTraversalShape(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		id := propValidIDs(g)
		hostile := id == "" || len(id) > 255 || id == "." || id == ".." || strings.ContainsAny(id, "/\\\x00")
		if !hostile {
			return
		}
		if ValidSegment(id) {
			g.Fatalf("ValidSegment accepted hostile id %q", id)
		}
		if _, err := NewStore("/sessions").Dir(id); err == nil {
			g.Fatalf("Store.Dir accepted hostile id %q", id)
		}
	})
}

// Parity-exempt: 属性测试，由历史缺陷 55b647ab #5（NextSeq 用 len(parts) 复用已删除
// part 的序号）推导——任意稀疏/带垃圾/经压缩删除的 parts 目录下，NextSeq 必须是
// 磁盘最大序号 +1，且按它写入的新 part 绝不覆盖既有文件。
func TestPropertyNextSeqNeverReusesASequenceOnDisk(t *testing.T) {
	root := t.TempDir()
	proptest.ForAll(t, func(g *proptest.Gen) {
		dir, err := os.MkdirTemp(root, "run")
		if err != nil {
			g.Fatalf("mkdir: %v", err)
		}
		defer os.RemoveAll(dir)
		conv := NewStore(dir).Conversations("s")
		partsDir := filepath.Join(dir, "s", "conversations", "parts")
		for i, n := 0, g.IntRange(0, 10); i < n; i++ {
			seq := g.IntRange(0, 40)
			if err := conv.AddPart(seq, map[string]any{"seq": seq, "content": fmt.Sprintf("m%d", seq)}); err != nil {
				g.Fatalf("AddPart(%d): %v", seq, err)
			}
		}
		for i, n := 0, g.IntRange(0, 4); i < n; i++ {
			name := g.OneOf("0000000007.json", "x.json", "0000000003.json.tmp", "-1.json", "99999999999999999999.json", "0000000012.json")
			if g.Bool() {
				name = fmt.Sprintf("%010d.json", g.Int())
			}
			target := filepath.Join(partsDir, name)
			if g.Bool() {
				_ = os.WriteFile(target, []byte("junk"), 0o644)
			} else {
				_ = os.MkdirAll(target, 0o755)
			}
		}
		before := propSnapshotFiles(t, partsDir)
		for name := range before {
			if g.Bool() && strings.HasSuffix(name, ".json") {
				_ = os.Remove(filepath.Join(partsDir, name))
			}
		}
		before = propSnapshotFiles(t, partsDir)
		maxSeq := -1
		for name := range before {
			if !strings.HasSuffix(name, ".json") {
				continue
			}
			if seq, err := strconv.Atoi(strings.TrimSuffix(name, ".json")); err == nil && seq > maxSeq {
				maxSeq = seq
			}
		}
		got, err := conv.NextSeq()
		if err != nil {
			g.Fatalf("NextSeq: %v", err)
		}
		if got != maxSeq+1 {
			g.Fatalf("NextSeq = %d, want %d (max part on disk %d, %d files)", got, maxSeq+1, maxSeq, len(before))
		}
		if err := conv.AddPart(got, map[string]any{"seq": got}); err != nil {
			info, statErr := os.Lstat(filepath.Join(partsDir, fmt.Sprintf("%010d.json", got)))
			if statErr != nil || !info.IsDir() {
				g.Fatalf("AddPart(NextSeq=%d): %v", got, err)
			}
			return
		}
		for name, content := range before {
			after, err := os.ReadFile(filepath.Join(partsDir, name))
			if err != nil {
				g.Fatalf("part %s vanished after writing seq %d: %v", name, got, err)
			}
			if string(after) != content {
				g.Fatalf("writing seq %d overwrote part %s", got, name)
			}
		}
	})
}

func propSnapshotFiles(t *testing.T, dir string) map[string]string {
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

// Parity-exempt: 属性测试，由历史缺陷 55b647ab #6（坏 cursor.json 让 ReadCursor 报错）
// 推导——任意字节写入派生状态文件后读取都不得报错；能解码的内容必须与直接
// json.Unmarshal 的结果一致，不能解码的按缺失处理。
func TestPropertyCorruptDerivedStateReadsAsAbsent(t *testing.T) {
	root := t.TempDir()
	proptest.ForAll(t, func(g *proptest.Gen) {
		content := g.Bytes(48)
		if g.Bool() {
			content = []byte(g.String())
		}
		path := filepath.Join(root, fmt.Sprintf("cursor-%d.json", g.IntRange(0, 1<<30)))
		if err := os.WriteFile(path, content, 0o644); err != nil {
			g.Fatalf("write: %v", err)
		}
		defer os.Remove(path)
		var got Cursor
		if err := readDerivedJSON(path, &got); err != nil {
			g.Fatalf("readDerivedJSON(%q) returned %v; corrupt derived state must read as absent", content, err)
		}
		var direct Cursor
		if json.Unmarshal(content, &direct) == nil && !reflect.DeepEqual(got, direct) {
			g.Fatalf("decoded cursor %+v, want %+v", got, direct)
		}
	})
}
