package routescoloniesimport

import (
	"archive/tar"
	"compress/gzip"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

func propTreeSnapshot(t *testing.T, root string) map[string]string {
	t.Helper()
	out := map[string]string{}
	err := filepath.WalkDir(root, func(path string, entry os.DirEntry, err error) error {
		if err != nil {
			if os.IsNotExist(err) {
				return nil
			}
			return err
		}
		rel, _ := filepath.Rel(root, path)
		if entry.Type()&os.ModeSymlink != 0 {
			target, _ := os.Readlink(path)
			out[rel] = "->" + target
			return nil
		}
		if entry.IsDir() {
			out[rel] = "/"
			return nil
		}
		data, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		out[rel] = string(data)
		return nil
	})
	if err != nil {
		t.Fatalf("snapshot %s: %v", root, err)
	}
	return out
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-01 / 既有防护 #1（colony import tar 路径穿越）
// 推导——PathWithin 对任意路径必须恰好在「目标不是根目录也不以 .. 逃出根目录」时为真。
func TestPropertyPathWithinMatchesRelativeSemantics(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		root := filepath.Join(g.OneOf("/", "/tmp", "/Users/x/.hive_go"), g.OneOf("base", "base/colonies"))
		rel := g.OneOf(g.Path(), g.String(), "/../a", "x/../../y", `..\a`)
		depth := 0
		escapes := false
		for _, segment := range strings.FieldsFunc(rel, func(r rune) bool { return r == '/' || r == filepath.Separator }) {
			if segment == "" || segment == "." {
				continue
			}
			if segment == ".." {
				depth--
				if depth < 0 {
					escapes = true
					break
				}
				continue
			}
			depth++
		}
		if got := PathWithin(filepath.Join(root, rel), root); got == escapes {
			g.Fatalf("PathWithin(Join(%q, %q), %q) = %v, escapes = %v", root, rel, root, got, escapes)
		}
		if !PathWithin(root, root) {
			g.Fatalf("PathWithin(%q, %q) = false for identical paths", root, root)
		}
	})
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-01 / W5-SEC-07 / 98fa2b01（符号链接父目录逃逸）
// 推导——secureTarget 对任意成员相对路径：要么拒绝，要么给出的目标及其真实路径
// （解析符号链接后）仍落在解压根目录内；显式 .. 逃逸必须被拒绝。
func TestPropertySecureTargetStaysInsideBase(t *testing.T) {
	root := t.TempDir()
	proptest.ForAll(t, func(g *proptest.Gen) {
		base, err := os.MkdirTemp(root, "base")
		if err != nil {
			g.Fatalf("mkdir base: %v", err)
		}
		defer os.RemoveAll(base)
		outside, err := os.MkdirTemp(root, "outside")
		if err != nil {
			g.Fatalf("mkdir outside: %v", err)
		}
		defer os.RemoveAll(outside)
		if err := os.WriteFile(filepath.Join(outside, "sentinel"), []byte("outside"), 0o644); err != nil {
			g.Fatalf("sentinel: %v", err)
		}
		linkNames := []string{"link", "a/link", "colonies/link", "dangling"}
		for _, name := range linkNames {
			if !g.Bool() {
				continue
			}
			path := filepath.Join(base, name)
			if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
				g.Fatalf("mkdir for link: %v", err)
			}
			_ = os.Symlink(outside, path)
		}
		rel := g.OneOf(g.Path(), g.String(), "link", "link/"+g.Path(), "a/link/"+g.String(), "colonies/link/x", "dangling/y", "colonies/ok/../../../x")
		target, ok := secureTarget(base, filepath.FromSlash(rel))
		joined := filepath.Join(base, filepath.FromSlash(rel))
		joinedEscapes := !PathWithin(joined, base)
		if ok && joinedEscapes {
			g.Fatalf("secureTarget accepted %q which joins to %q outside %q", rel, joined, base)
		}
		if !ok {
			return
		}
		resolvedBase, err := filepath.EvalSymlinks(base)
		if err != nil {
			g.Fatalf("resolve base: %v", err)
		}
		if !PathWithin(target, resolvedBase) {
			g.Fatalf("secureTarget(%q) = %q, outside base %q", rel, target, resolvedBase)
		}
		if resolved, err := filepath.EvalSymlinks(target); err == nil && !PathWithin(resolved, resolvedBase) {
			g.Fatalf("secureTarget(%q) resolves through symlinks to %q, outside base %q", rel, resolved, resolvedBase)
		}
	})
}

type propMember struct {
	name     string
	content  string
	typeflag byte
	linkname string
}

func propBuildTar(t *testing.T, path string, members []propMember, gzipped bool) {
	t.Helper()
	file, err := os.Create(path)
	if err != nil {
		t.Fatalf("create archive: %v", err)
	}
	defer file.Close()
	var sink *gzip.Writer
	var writer io.Writer = file
	if gzipped {
		sink = gzip.NewWriter(file)
		writer = sink
	}
	tw := tar.NewWriter(writer)
	for _, member := range members {
		header := &tar.Header{Name: member.name, Mode: 0o644, Typeflag: member.typeflag, Linkname: member.linkname}
		if member.typeflag == tar.TypeDir {
			header.Size = 0
			if err := tw.WriteHeader(header); err != nil {
				t.Fatalf("write header %q: %v", member.name, err)
			}
			continue
		}
		header.Size = int64(len(member.content))
		if err := tw.WriteHeader(header); err != nil {
			t.Fatalf("write header %q: %v", member.name, err)
		}
		if _, err := tw.Write([]byte(member.content)); err != nil {
			t.Fatalf("write body %q: %v", member.name, err)
		}
	}
	if err := tw.Close(); err != nil {
		t.Fatalf("close tar: %v", err)
	}
	if sink != nil {
		if err := sink.Close(); err != nil {
			t.Fatalf("close gzip: %v", err)
		}
	}
}

var propHostileNames = []string{
	"../evil", "../../evil", "/abs/evil", "colonies/../../../evil", "a/../../evil",
	"./..", "colonies/c1/../../../../evil", "colonies/../../outside/evil",
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-01 既有防护 #1（colony import tar 解压）
// 推导——任意成员组合（安全文件 + 穿越名 / 绝对路径 / 符号链接 / 硬链接成员）解压后，
// 解压目录之外不得出现或改动任何文件；没有恶意成员时必须全部成功落盘且内容一致。
func TestPropertySafeExtractArchiveNeverWritesOutsideDestination(t *testing.T) {
	root := t.TempDir()
	proptest.ForAll(t, func(g *proptest.Gen) {
		run, err := os.MkdirTemp(root, "run")
		if err != nil {
			g.Fatalf("mkdir run: %v", err)
		}
		defer os.RemoveAll(run)
		outside := filepath.Join(run, "outside")
		dest := filepath.Join(run, "dest")
		if err := os.MkdirAll(outside, 0o755); err != nil {
			g.Fatalf("mkdir outside: %v", err)
		}
		if err := os.WriteFile(filepath.Join(outside, "sentinel"), []byte("sentinel"), 0o644); err != nil {
			g.Fatalf("sentinel: %v", err)
		}
		before := propTreeSnapshot(t, run)
		archive := filepath.Join(run, "colony.tar")
		var members []propMember
		safe := map[string]string{}
		for i, n := 0, g.IntRange(0, 5); i < n; i++ {
			name := fmt.Sprintf("colonies/%s/f%d-%s.json", g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_", 6), i, g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_", 6))
			content := g.String()
			members = append(members, propMember{name: name, content: content, typeflag: tar.TypeReg})
			safe[name] = content
		}
		hostile := g.Bool()
		if hostile {
			switch g.IntRange(0, 3) {
			case 0:
				members = append(members, propMember{name: g.OneOf(propHostileNames...), content: "evil", typeflag: tar.TypeReg})
			case 1:
				members = append(members, propMember{name: "colonies/link", typeflag: tar.TypeSymlink, linkname: outside})
			case 2:
				members = append(members, propMember{name: "colonies/hard", typeflag: tar.TypeLink, linkname: filepath.Join(outside, "sentinel")})
			case 3:
				members = append(members, propMember{name: "colonies/fifo", typeflag: tar.TypeFifo})
			}
		}
		if g.Bool() {
			members = append(members, propMember{name: "./colonies/", typeflag: tar.TypeDir})
		}
		g.Shuffle(len(members), func(i, j int) { members[i], members[j] = members[j], members[i] })
		propBuildTar(t, archive, members, g.Bool())
		count, reason := safeExtractArchive(archive, dest, "", nil, g.Bool())
		if hostile && count == 0 && reason == "" {
			g.Fatalf("hostile archive reported success: %d files, %q", count, reason)
		}
		_ = os.Remove(archive)
		for path, want := range before {
			got, err := os.ReadFile(filepath.Join(run, path))
			if want == "/" {
				continue
			}
			if err != nil || string(got) != want {
				g.Fatalf("outside file %s changed: %q -> %q (%v)", path, want, got, err)
			}
		}
		entries, _ := os.ReadDir(outside)
		if len(entries) != 1 {
			g.Fatalf("outside dir gained entries: %v", entries)
		}
		for path := range propTreeSnapshot(t, run) {
			_, existed := before[path]
			if !existed && path != "dest" && !strings.HasPrefix(path, "dest"+string(filepath.Separator)) {
				g.Fatalf("extraction created %s outside the destination", path)
			}
		}
		if !hostile {
			if reason != "" {
				g.Fatalf("benign archive failed: %q", reason)
			}
			if count != len(safe) {
				g.Fatalf("extracted %d files, want %d", count, len(safe))
			}
			for name, content := range safe {
				got, err := os.ReadFile(filepath.Join(dest, filepath.FromSlash(name)))
				if err != nil || string(got) != content {
					g.Fatalf("member %s = %q, %v; want %q", name, got, err, content)
				}
			}
		}
	})
}
