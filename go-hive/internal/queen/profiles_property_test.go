package queen

import (
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-05（Queen 档案/头像路径穿越）推导——任意 queen ID：
// 合法 ID 的档案路径必须恰为 queens/<id>/profile.yaml；非法 ID 必须被 ValidQueenID、
// LoadQueenProfile 与 QueenHasAvatar 一致拒绝，且绝不能读到 queens 根之外的档案。
func TestPropertyQueenIDsStayInsideQueensDir(t *testing.T) {
	root := t.TempDir()
	if err := os.MkdirAll(filepath.Join(root, "outside"), 0o755); err != nil {
		t.Fatalf("outside dir: %v", err)
	}
	if err := os.WriteFile(filepath.Join(root, "outside", "profile.yaml"), []byte("name: OUTSIDE\n"), 0o644); err != nil {
		t.Fatalf("outside profile: %v", err)
	}
	proptest.ForAll(t, func(g *proptest.Gen) {
		id := g.OneOf(g.Path(), g.String(), g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_-", 129), "outside/../outside", "..", "../outside")
		queens := filepath.Join(root, "queens")
		if err := os.MkdirAll(filepath.Join(queens, "outside"), 0o755); err != nil {
			g.Fatalf("queens dir: %v", err)
		}
		if err := os.WriteFile(filepath.Join(queens, "outside", "profile.yaml"), []byte("name: INSIDE\n"), 0o644); err != nil {
			g.Fatalf("inside profile: %v", err)
		}
		hostile := id == "" || len(id) > 128 || id == "." || id == ".." || strings.ContainsAny(id, "/\\\x00")
		if ValidQueenID(id) == hostile {
			g.Fatalf("ValidQueenID(%q) = %v, hostile = %v", id, ValidQueenID(id), hostile)
		}
		profile, err := LoadQueenProfile(queens, id)
		if hostile {
			if err == nil || profile != nil {
				g.Fatalf("LoadQueenProfile accepted hostile id %q: %v, %v", id, profile, err)
			}
			if QueenHasAvatar(queens, id) {
				g.Fatalf("QueenHasAvatar accepted hostile id %q", id)
			}
			return
		}
		if id == "outside" {
			if err != nil || profile["name"] != "INSIDE" {
				g.Fatalf("profile for %q = %v, %v; want the INSIDE profile", id, profile, err)
			}
		}
	})
}
