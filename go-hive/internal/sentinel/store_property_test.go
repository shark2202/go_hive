package sentinel

import (
	"path/filepath"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-04（Sentinel colony_id 路径穿越）推导——
// 任意 colony_id：合法 slug 的通知配置与升级目录必须恰为 ColoniesDir/<id>/...；
// 非法 ID 一律改道到 colonies/__invalid__ 之内，任何情况下都不得落到 colonies 根之外。
func TestPropertyColonyStorePathsStayInsideColoniesDir(t *testing.T) {
	root := t.TempDir()
	proptest.ForAll(t, func(g *proptest.Gen) {
		id := g.OneOf(g.Path(), g.String(), g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_", 129))
		store := &Store{ColoniesDir: filepath.Join(root, g.StringOf("abcdefghijklmnopqrstuvwxyz", 4), "colonies")}
		valid := id != "" && len(id) <= 128 && id != "." && id != ".." && strings.Trim(id, "abcdefghijklmnopqrstuvwxyz0123456789_") == ""
		if validColonyStoreID(id) != valid {
			g.Fatalf("validColonyStoreID(%q) = %v, want %v", id, validColonyStoreID(id), valid)
		}
		for label, path := range map[string]string{
			"notifications": store.NotificationsConfigPath(id),
			"escalations":   store.EscalationsDir(id),
		} {
			rel, err := filepath.Rel(store.ColoniesDir, path)
			if err != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
				g.Fatalf("%s path for %q escapes the colonies dir: %q", label, id, path)
			}
			if valid {
				if want := filepath.Join(store.ColoniesDir, id); !strings.HasPrefix(path, want+string(filepath.Separator)) {
					g.Fatalf("%s path for valid id %q = %q, want under %q", label, id, path, want)
				}
			} else if !strings.HasPrefix(path, filepath.Join(store.ColoniesDir, "__invalid__")) {
				g.Fatalf("%s path for invalid id %q = %q, want under __invalid__", label, id, path)
			}
		}
	})
}
