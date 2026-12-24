package storage

import (
	"path/filepath"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// Parity-exempt: 属性测试，由既有防护 #3（run/summary 存储 key 穿越）与 W5-SEC-01 推导——
// 任意 key：被 ValidateKey 接受的 key 拼进任意根目录后仍是根目录的直接子节点，且不含
// 分隔符、NUL、shell 元字符、前导点或 .. 片段；带这些形态的 key 必须被拒绝。
func TestPropertyValidateKeyAcceptsOnlyConfinedKeys(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		key := g.OneOf(g.Path(), g.String(), g.StringOf("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_- ", 24))
		err := ValidateKey(key)
		hostile := strings.TrimSpace(key) == "" || strings.ContainsAny(key, "/\\") || strings.Contains(key, "..") ||
			strings.HasPrefix(key, ".") || (len(key) > 1 && key[1] == ':') || strings.ContainsRune(key, 0) ||
			strings.ContainsAny(key, "<>|&$`'\"")
		if (err == nil) == hostile {
			g.Fatalf("ValidateKey(%q) err = %v, hostile = %v", key, err, hostile)
		}
		if err != nil {
			return
		}
		base := filepath.Join(g.OneOf("/", "/tmp", "/Users/x/.hive_go"), "storage")
		joined := filepath.Join(base, key)
		rel, relErr := filepath.Rel(base, joined)
		if relErr != nil || rel == "." || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
			g.Fatalf("accepted key %q escapes %q: %q", key, base, joined)
		}
	})
}
