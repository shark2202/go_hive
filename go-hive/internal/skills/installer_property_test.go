package skills

import (
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

func propInside(root, target string) bool {
	rel, err := filepath.Rel(root, target)
	if err != nil {
		return false
	}
	return rel != "." && rel != ".." && !strings.HasPrefix(rel, ".."+string(filepath.Separator))
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-03（skills 安装/删除/分叉的路径穿越与 git
// 参数注入）推导——任意技能名：合法名字拼进 skills 根后仍是直接子节点，分隔符、NUL、
// 点段、空值、超长一律拒绝；任意 URL/分支：以 - 开头或含 NUL 必须被拒绝，其余情况 argv
// 必须含 -- 分隔且 URL 与目标目录各占一个独立参数。
func TestPropertySkillNamesAndGitArgvStaySafe(t *testing.T) {
	proptest.ForAll(t, func(g *proptest.Gen) {
		name := g.OneOf(g.Path(), g.String(), g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_-", 129))
		hostile := name == "" || len(name) > 128 || name == "." || name == ".." || strings.ContainsAny(name, "/\\\x00")
		if ValidSkillName(name) == hostile {
			g.Fatalf("ValidSkillName(%q) = %v, hostile = %v", name, ValidSkillName(name), hostile)
		}
		if !hostile && !propInside("/skills", filepath.Join("/skills", name)) {
			g.Fatalf("accepted skill name %q escapes the skills root", name)
		}

		gitURL := g.OneOf(g.String(), "https://github.com/"+g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_/-.", 20), "-u"+g.StringOf("x", 3), "--upload-pack=evil", " "+g.String())
		version := g.OneOf("", g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789_/-.", 12), "-"+g.StringOf("x", 3), " "+g.String())
		target := g.OneOf("dst", g.String())
		argv, err := gitCloneArgv(gitURL, target, version)
		urlBad := gitURL == "" || strings.HasPrefix(strings.TrimSpace(gitURL), "-") || strings.ContainsRune(gitURL, 0)
		versionBad := strings.HasPrefix(strings.TrimSpace(version), "-") || strings.ContainsRune(version, 0)
		if (err == nil) == (urlBad || versionBad) {
			g.Fatalf("gitCloneArgv(%q, %q) err = %v, want rejected=%v", gitURL, version, err, urlBad || versionBad)
		}
		if err != nil {
			return
		}
		sep := -1
		for i, arg := range argv {
			if arg == "--" {
				sep = i
			}
		}
		if sep < 0 || sep != len(argv)-3 || argv[sep+1] != gitURL || argv[sep+2] != target {
			g.Fatalf("argv %v must end with -- <url> <target> for url %q target %q", argv, gitURL, target)
		}
		for _, arg := range argv[:sep] {
			if strings.HasPrefix(arg, "-") && arg != "clone" && arg != "--depth=1" && arg != "--branch" {
				g.Fatalf("argv %v lets %q be parsed as a git option before --", argv, arg)
			}
		}
		if version == "" {
			for _, arg := range argv {
				if arg == "--branch" {
					g.Fatalf("argv %v passes --branch for an empty version", argv)
				}
			}
		} else if argv[sep-2] != "--branch" || argv[sep-1] != version {
			g.Fatalf("argv %v does not carry the version %q right before --", argv, version)
		}
	})
}

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-03（--subdir 越界与符号链接逃逸）推导——
// 任意子目录串配合随机放置的符号链接：resolveInstallSource 要么报错，要么返回的源目录
// 解析后仍落在 clone 根内；显式 .. 逃逸与绝对路径必须被拒绝。
func TestPropertyInstallSubdirectoryStaysInsideClone(t *testing.T) {
	root := t.TempDir()
	proptest.ForAll(t, func(g *proptest.Gen) {
		run, err := os.MkdirTemp(root, "run")
		if err != nil {
			g.Fatalf("mkdir: %v", err)
		}
		defer os.RemoveAll(run)
		clone := filepath.Join(run, "clone")
		outside := filepath.Join(run, "outside")
		for _, dir := range []string{filepath.Join(clone, "a", "b"), outside} {
			if err := os.MkdirAll(dir, 0o755); err != nil {
				g.Fatalf("mkdir %s: %v", dir, err)
			}
		}
		for _, name := range []string{"link", "a/link", "a/b/link", "dangling"} {
			if !g.Bool() {
				continue
			}
			_ = os.Symlink(outside, filepath.Join(clone, name))
		}
		subdir := g.OneOf(g.Path(), g.String(), "link", "link/"+g.Path(), "a/link/x", "a/b/link", "dangling/y", "a/b", "a/../a/b")
		source, err := resolveInstallSource(clone, subdir)
		trimmed := strings.TrimSpace(subdir)
		cleaned := filepath.Clean(filepath.FromSlash(trimmed))
		escapes := trimmed != "" && (filepath.IsAbs(trimmed) || cleaned == ".." || strings.HasPrefix(cleaned, ".."+string(filepath.Separator)))
		if escapes && err == nil {
			g.Fatalf("subdirectory %q escapes the clone but was accepted as %q", subdir, source)
		}
		if err != nil {
			return
		}
		resolvedRoot, err := filepath.EvalSymlinks(clone)
		if err != nil {
			g.Fatalf("resolve clone: %v", err)
		}
		if trimmed == "" {
			if source != clone {
				g.Fatalf("empty subdirectory resolved to %q, want the clone %q", source, clone)
			}
			return
		}
		resolved, resolveErr := filepath.EvalSymlinks(source)
		if resolveErr != nil {
			resolvedRoot = clone
			resolved = source
		}
		if !propInside(resolvedRoot, resolved) && resolved != resolvedRoot {
			g.Fatalf("subdirectory %q resolved to %q, outside the clone %q", subdir, resolved, resolvedRoot)
		}
	})
}
