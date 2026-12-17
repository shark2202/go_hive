package quality

// Parity-exempt: 注释棘轮是 Go 侧仓库卫生护栏，上游 Python 无对应物。
//
// 本仓库的治理策略是「注释只减不增」。基线在
// internal/quality/comment_baseline.json，按文件记录注释行数与注释组数。
// 任何文件新增注释都会让本门禁失败，除非先删掉其它注释把该文件的计数降回去。
//
// 为什么不是「禁止所有注释」：`//go:build`、`//go:embed`、`//nolint` 是编译器/
// 检查器指令，`// Parity:` 是 scripts/check_parity.sh 强制的上游契约，
// `// Package <name>` 由 package_doc_test.go 要求不得减少。这些是功能性注释，
// 删除会破坏构建、门禁或可审计性。棘轮只约束**叙述性**注释的增长。
//
// 更新基线：UPDATE_COMMENT_BASELINE=1 go test ./internal/quality -run TestCommentRatchet
// 更新时只允许「降低」，任何文件计数变大都会被拒绝写回（只有新增文件除外，
// 其基线为 0，因此也必须零注释）。

import (
	"encoding/json"
	"fmt"
	"go/parser"
	"go/token"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"testing"
)

const commentBaselinePath = "internal/quality/comment_baseline.json"

// commentBaseline is the frozen per-file comment budget. Files absent from the
// map have a budget of zero.
type commentBaseline struct {
	Note  string                       `json:"note"`
	Files map[string]*commentFileCount `json:"files"`
}

type commentFileCount struct {
	Lines  int `json:"lines"`
	Groups int `json:"groups"`
}

// parityAnnotation matches the two contract forms check_parity.sh requires.
var parityAnnotation = regexp.MustCompile(`^Parity(-exempt)?:`)

// generatedMarkerLine matches the Go convention (https://go.dev/s/generatedcode):
// a line comment of this exact shape before the package clause.
var generatedMarkerLine = regexp.MustCompile(`(?m)^// Code generated .* DO NOT EDIT\.$`)

// hasGeneratedMarker reports whether the file carries the standard marker as a
// real line comment in its header. Matching the phrase anywhere in the file
// would wrongly exempt files that merely *document* the convention.
func hasGeneratedMarker(text string) bool {
	head := text
	if len(head) > 2048 {
		head = head[:2048]
	}
	return generatedMarkerLine.MatchString(head)
}

// countFileComments returns the comment lines and groups in one Go file.
// Generated files and Parity annotations (the contract check_parity.sh
// enforces) are exempt; neither is prose.
func countFileComments(path string) (lines, groups int, generated bool, err error) {
	src, readErr := os.ReadFile(path)
	if readErr != nil {
		return 0, 0, false, readErr
	}
	text := string(src)
	if hasGeneratedMarker(text) {
		return 0, 0, true, nil
	}
	fset := token.NewFileSet()
	file, parseErr := parser.ParseFile(fset, path, src, parser.ParseComments)
	if parseErr != nil {
		return 0, 0, false, parseErr
	}
	for _, cg := range file.Comments {
		if len(cg.List) == 0 {
			continue
		}
		if parityAnnotation.MatchString(cg.Text()) {
			continue
		}
		start := fset.Position(cg.Pos()).Line
		end := fset.Position(cg.End()).Line
		lines += end - start + 1
		groups++
	}
	return lines, groups, false, nil
}

// scanCommentCounts walks the module and returns comment counts keyed by
// module-relative slash path.
func scanCommentCounts(root string) (map[string]*commentFileCount, error) {
	counts := map[string]*commentFileCount{}
	err := filepath.WalkDir(root, func(path string, entry fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if entry.IsDir() {
			name := entry.Name()
			if strings.HasPrefix(name, ".") || name == "node_modules" || name == "dist" || name == "vendor" ||
				filepath.ToSlash(relPath(root, path)) == "tools/cmd" { // dev tooling, not product code
				return fs.SkipDir
			}
			return nil
		}
		if !strings.HasSuffix(entry.Name(), ".go") {
			return nil
		}
		lines, groups, generated, countErr := countFileComments(path)
		if countErr != nil {
			// An unparsable file is not a comment-governance problem; the
			// build catches it.
			return nil
		}
		if generated || (lines == 0 && groups == 0) {
			return nil
		}
		rel, relErr := filepath.Rel(root, path)
		if relErr != nil {
			return nil
		}
		counts[filepath.ToSlash(rel)] = &commentFileCount{Lines: lines, Groups: groups}
		return nil
	})
	return counts, err
}

func loadCommentBaseline(path string) (*commentBaseline, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var baseline commentBaseline
	if err := json.Unmarshal(data, &baseline); err != nil {
		return nil, err
	}
	if baseline.Files == nil {
		baseline.Files = map[string]*commentFileCount{}
	}
	return &baseline, nil
}

// commentRatchetProblems compares the live counts against the baseline and
// returns one message per file whose comment budget grew. Files missing from
// the baseline are treated as budget zero, so a brand-new file may not
// introduce comments.
func commentRatchetProblems(current map[string]*commentFileCount, baseline *commentBaseline) []string {
	var problems []string
	for file, live := range current {
		want := baseline.Files[file]
		wantLines, wantGroups := 0, 0
		if want != nil {
			wantLines, wantGroups = want.Lines, want.Groups
		}
		if live.Lines > wantLines || live.Groups > wantGroups {
			problems = append(problems, fmt.Sprintf(
				"%s: comments grew to %d lines/%d groups (budget %d/%d)",
				file, live.Lines, live.Groups, wantLines, wantGroups))
		}
	}
	sort.Strings(problems)
	return problems
}

func writeCommentBaseline(path string, current map[string]*commentFileCount) error {
	saved := &commentBaseline{
		Note: "Comment ratchet baseline. Only decreases are allowed: see comment_ratchet_test.go. " +
			"Directives (//go:build, //go:embed, //nolint) and // Parity: annotations are functional and must not be removed here arbitrarily.",
		Files: current,
	}
	data, err := json.MarshalIndent(saved, "", "  ")
	if err != nil {
		return err
	}
	data = append(data, '\n')
	return os.WriteFile(path, data, 0o644)
}

// TestCommentRatchet enforces the comment budget: no file may gain comments.
// Parity-exempt: the comment ratchet is a Go-side repository hygiene gate; upstream Python has no equivalent.
func TestCommentRatchet(t *testing.T) {
	root := qualityModuleRoot(t)
	current, err := scanCommentCounts(root)
	if err != nil {
		t.Fatalf("扫描注释失败：%v", err)
	}

	baselineFile := filepath.Join(root, commentBaselinePath)
	if os.Getenv("UPDATE_COMMENT_BASELINE") == "1" {
		previous, loadErr := loadCommentBaseline(baselineFile)
		if loadErr == nil {
			// Monotonic decrease: refuse to record a higher budget.
			for file, live := range current {
				if old := previous.Files[file]; old != nil {
					if live.Lines > old.Lines || live.Groups > old.Groups {
						t.Fatalf("%s 注释变多（%d→%d 行）。棘轮只允许降低；先删掉新增注释再更新基线。",
							file, old.Lines, live.Lines)
					}
				}
			}
		}
		if err := writeCommentBaseline(baselineFile, current); err != nil {
			t.Fatalf("写基线失败：%v", err)
		}
		total := 0
		for _, c := range current {
			total += c.Lines
		}
		t.Logf("已更新 %s：%d 个文件、%d 注释行", commentBaselinePath, len(current), total)
		return
	}

	baseline, err := loadCommentBaseline(baselineFile)
	if err != nil {
		t.Fatalf("%s 不可读（运行 UPDATE_COMMENT_BASELINE=1 go test ./internal/quality -run TestCommentRatchet 生成）：%v",
			commentBaselinePath, err)
	}
	problems := commentRatchetProblems(current, baseline)
	if len(problems) > 0 {
		t.Fatalf("注释棘轮：%d 个文件的注释超出预算；注释只减不增：\n  %s",
			len(problems), strings.Join(problems, "\n  "))
	}
}

func relPath(root, path string) string {
	rel, err := filepath.Rel(root, path)
	if err != nil {
		return path
	}
	return rel
}

// qualityModuleRoot returns the module root (the directory holding go.mod).
func qualityModuleRoot(t *testing.T) string {
	t.Helper()
	dir, err := os.Getwd()
	if err != nil {
		t.Fatalf("getwd: %v", err)
	}
	for {
		if _, statErr := os.Stat(filepath.Join(dir, "go.mod")); statErr == nil {
			return dir
		}
		parent := filepath.Dir(dir)
		if parent == dir {
			t.Fatalf("未找到 go.mod")
		}
		dir = parent
	}
}
