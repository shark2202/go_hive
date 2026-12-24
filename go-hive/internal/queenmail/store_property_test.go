package queenmail

import (
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-06（qmail 信件 ID 路径穿越）推导——任意信件 ID：
// 合法 ID 的 Save 必须把信件写到 letters 目录内的 <id>.json 并可 Load 回；分隔符、NUL、
// 点段、空值、超长 ID 必须被 Save/Load 拒绝，且不得在 letters 目录内外留下任何文件。
func TestPropertyLetterIDsStayInsideLettersDir(t *testing.T) {
	root := t.TempDir()
	proptest.ForAll(t, func(g *proptest.Gen) {
		id := g.OneOf(g.Path(), g.String(), g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_-", 129))
		run, err := os.MkdirTemp(root, "queens")
		if err != nil {
			g.Fatalf("mkdir: %v", err)
		}
		defer os.RemoveAll(run)
		store := NewStore(run)
		hostile := id == "" || len(id) > 128 || id == "." || id == ".." || strings.ContainsAny(id, "/\\\x00")
		if validLetterID(id) == hostile {
			g.Fatalf("validLetterID(%q) = %v, hostile = %v", id, validLetterID(id), hostile)
		}
		for _, r := range id {
			if r >= 0x80 {
				return
			}
		}
		saveErr := store.Save(Letter{ID: id, Text: "property"})
		if (saveErr == nil) == hostile {
			g.Fatalf("Save(%q) err = %v, hostile = %v", id, saveErr, hostile)
		}
		_, loaded := store.Load(id)
		if (loaded == true) == hostile {
			g.Fatalf("Load(%q) found = %v, hostile = %v", id, loaded, hostile)
		}
		if hostile {
			if snapshot := propFiles(run); len(snapshot) != 0 {
				g.Fatalf("rejected id %q left files behind: %v", id, snapshot)
			}
			return
		}
		data, err := os.ReadFile(filepath.Join(store.LettersDir(), id+".json"))
		if err != nil || !strings.Contains(string(data), "property") {
			g.Fatalf("accepted id %q was not stored inside the letters dir: %q, %v", id, data, err)
		}
	})
}

func propFiles(root string) []string {
	var out []string
	_ = filepath.WalkDir(root, func(path string, entry os.DirEntry, err error) error {
		if err == nil && !entry.IsDir() {
			out = append(out, path)
		}
		return nil
	})
	return out
}
