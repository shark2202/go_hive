package sessionreport

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-02 / W5-SEC-11（report bundle 归档前缀穿越、
// 符号链接把外部文件打进包）推导——任意会话 ID：合法 ID 可作归档前缀，分隔符、NUL、点段、
// 空值、超长必须拒绝；任意目录树（普通文件、目录、指向外部的符号链接、悬空链接、指向
// 外部目录的链接）：collectSessionFiles 只收会话目录内的普通文件，绝不收符号链接。
func TestPropertyCollectedFilesAreRegularAndInsideTheSessionDir(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		id := g.OneOf(g.Path(), g.String(), g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_-", 256))
		hostile := id == "" || len(id) > 255 || id == "." || id == ".." || strings.ContainsAny(id, "/\\\x00")
		if validArchiveSessionID(id) == hostile {
			g.Fatalf("validArchiveSessionID(%q) = %v, hostile = %v", id, validArchiveSessionID(id), hostile)
		}

		root := t.TempDir()
		sessionDir := filepath.Join(root, "session")
		outside := filepath.Join(root, "outside")
		for _, dir := range []string{filepath.Join(sessionDir, "a", "b"), filepath.Join(sessionDir, "data", "reports"), outside} {
			if err := os.MkdirAll(dir, 0o755); err != nil {
				g.Fatalf("mkdir: %v", err)
			}
		}
		if err := os.WriteFile(filepath.Join(outside, "secret.txt"), []byte("outside"), 0o644); err != nil {
			g.Fatalf("outside file: %v", err)
		}
		regular := map[string]string{}
		for i, n := 0, g.IntRange(0, 5); i < n; i++ {
			dir := g.OneOf(sessionDir, filepath.Join(sessionDir, "a"), filepath.Join(sessionDir, "a", "b"), filepath.Join(sessionDir, "data", "reports"))
			name := fmt.Sprintf("f%d-%s.txt", i, g.StringOf("abcdefghijklmnopqrstuvwxyz", 4))
			path := filepath.Join(dir, name)
			if err := os.WriteFile(path, []byte(name), 0o644); err != nil {
				g.Fatalf("write %s: %v", path, err)
			}
			rel, _ := filepath.Rel(sessionDir, path)
			regular[filepath.ToSlash(rel)] = name
		}
		links := []struct{ name, target string }{
			{"link-file", filepath.Join(outside, "secret.txt")},
			{"a/link-file", filepath.Join(outside, "secret.txt")},
			{"link-dir", outside},
			{"a/b/link-dir", outside},
			{"dangling", filepath.Join(outside, "missing")},
		}
		for _, link := range links {
			if !g.Bool() {
				continue
			}
			_ = os.Symlink(link.target, filepath.Join(sessionDir, link.name))
		}
		files, err := collectSessionFiles(sessionDir)
		if err != nil {
			g.Fatalf("collect: %v", err)
		}
		seen := map[string]bool{}
		for _, file := range files {
			if seen[file] {
				g.Fatalf("file %s listed twice", file)
			}
			seen[file] = true
			info, err := os.Lstat(filepath.Join(sessionDir, filepath.FromSlash(file)))
			if err != nil || !info.Mode().IsRegular() {
				g.Fatalf("collected %s is not a regular file (lstat: %v)", file, err)
			}
			data, err := os.ReadFile(filepath.Join(sessionDir, filepath.FromSlash(file)))
			if err != nil || strings.Contains(string(data), "outside") {
				g.Fatalf("collected %s carries outside content", file)
			}
		}
		for rel := range regular {
			if strings.HasPrefix(rel, "data/reports/") {
				if seen[rel] {
					g.Fatalf("report cache file %s was bundled", rel)
				}
				continue
			}
			if !seen[rel] {
				g.Fatalf("regular file %s missing from the bundle list %v", rel, files)
			}
		}
	})
}
