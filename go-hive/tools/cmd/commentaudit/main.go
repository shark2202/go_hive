// Command commentaudit classifies every comment in a Go tree.
//
// It uses go/ast (not grep) so block comments, trailing comments and doc
// comments are counted exactly, and so directive comments (//go:build,
// //go:embed, //nolint, ...) can be separated from prose.
//
// Usage:
//
//	go run ./cmd/commentaudit -root ../.. -json report.json -md report.md
package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
)

type Category string

const (
	CatDirective Category = "directive" // must keep: build tags, embed, nolint
	CatParity    Category = "parity"    // contract annotation: check_parity.sh enforces
	CatRedundant Category = "redundant"
	CatExcuse    Category = "excuse"
	CatStale     Category = "stale"
	CatDecision  Category = "decision"
	CatProse     Category = "prose" // unclassified narrative; needs human review
)

type Comment struct {
	File     string   `json:"file"`
	Line     int      `json:"line"`
	EndLine  int      `json:"end_line"`
	Lines    int      `json:"lines"`
	Category Category `json:"category"`
	IsDoc    bool     `json:"is_doc"`
	IsTest   bool     `json:"is_test"`
	Decl     string   `json:"decl"`
	Snippet  string   `json:"snippet"`
	Reason   string   `json:"reason,omitempty"`
}

type FileStat struct {
	File       string `json:"file"`
	TotalLines int    `json:"total_lines"`
	CommentLn  int    `json:"comment_lines"`
	Groups     int    `json:"comment_groups"`
}

type Report struct {
	Root           string         `json:"root"`
	Files          int            `json:"files"`
	TotalLines     int            `json:"total_lines"`
	CommentLines   int            `json:"comment_lines"`
	CommentGroups  int            `json:"comment_groups"`
	ByCategory     map[string]int `json:"by_category"`
	ByCategoryLine map[string]int `json:"by_category_lines"`
	Files_         []FileStat     `json:"files_detail"`
	Comments       []Comment      `json:"comments"`
}

var (
	directiveRe = regexp.MustCompile(`^//(go:[a-z]+|line |export |nolint|lint:|extern |sys(nacl|wasm)|cgo )`)
	parityRe    = regexp.MustCompile(`//\s*Parity(-exempt)?:`)

	excuseRe = regexp.MustCompile(`(?i)\b(for now|for the moment|temporarily|temp hack|simplified|simplification|good enough|does not handle|doesn't handle|not handled|we don't|we do not|cannot yet|left as is|shortcut|band-aid|workaround|quick fix|naive|approximation|TODO|FIXME|XXX|HACK)\b`)

	staleRe = regexp.MustCompile(`(?i)(尚未移植|待开始|尚未实现|尚未接线|not yet (ported|implemented|wired)|will be removed in|this will be deleted|临时实现)`)

	decisionRe = regexp.MustCompile(`(?i)\b(because|reason|rationale|why|instead of|intentional|intentionally|deliberately|otherwise|to avoid|so that|in order to|trade-?off|must not|must stay|invariant|upstream|parity|contrary to|on purpose|design)\b`)
)

// names stripped when testing whether a doc comment merely restates its decl
var stopWords = map[string]bool{
	"returns": true, "return": true, "gets": true, "get": true, "sets": true,
	"set": true, "is": true, "the": true, "a": true, "an": true, "of": true,
	"for": true, "and": true, "to": true, "in": true, "on": true, "this": true,
	"that": true, "it": true, "current": true, "has": true, "adds": true,
	"creates": true, "makes": true, "holds": true, "reports": true, "whether": true,
}

func normalizeWords(s string) []string {
	s = strings.TrimPrefix(strings.TrimSpace(s), "//")
	var out []string
	var cur strings.Builder
	for _, r := range strings.ToLower(s) {
		switch {
		case (r >= 'a' && r <= 'z') || (r >= '0' && r <= '9'):
			cur.WriteRune(r)
		default:
			if cur.Len() > 0 {
				out = append(out, cur.String())
				cur.Reset()
			}
		}
	}
	if cur.Len() > 0 {
		out = append(out, cur.String())
	}
	return out
}

// docRestatesDecl reports whether the comment is just the declaration's name
// plus filler words, e.g. "// Status returns the status." for func Status().
func docRestatesDecl(text, name string) bool {
	if name == "" || name == "_" {
		return false
	}
	want := normalizeWords(name)
	got := normalizeWords(text)
	if len(got) == 0 {
		return false
	}
	// drop stop words from the comment
	var kept []string
	for _, w := range got {
		if stopWords[w] {
			continue
		}
		kept = append(kept, w)
	}
	// Also allow the common "<Name> returns ..." shape: compare the first
	// token run against the identifier.
	if len(kept) == 0 {
		return true
	}
	if strings.Join(kept, "") == strings.Join(want, "") {
		return true
	}
	// "FooBar returns the FooBar." -> kept=["foobar","foobar"]
	if len(kept) <= 2 && strings.Join(kept, "") == strings.Join(want, "")+strings.Join(want, "") {
		return true
	}
	return false
}

func declName(n ast.Node) string {
	switch d := n.(type) {
	case *ast.FuncDecl:
		return d.Name.Name
	case *ast.TypeSpec:
		return d.Name.Name
	case *ast.ValueSpec:
		if len(d.Names) > 0 {
			return d.Names[0].Name
		}
	}
	return ""
}

func classify(cg *ast.CommentGroup, isDoc bool, name string, fileOK map[string]bool, root string) (Category, string) {
	text := cg.Text()
	raw := cg.List[0].Text

	// 1. Directives are functional, not prose.
	for _, c := range cg.List {
		if directiveRe.MatchString(strings.TrimSpace(c.Text)) {
			return CatDirective, "compiler/linter directive"
		}
	}
	// 2. Parity annotations are enforced by check_parity.sh.
	if parityRe.MatchString(text) || parityRe.MatchString(raw) {
		return CatParity, "upstream contract annotation"
	}
	// 3. Stale: names a repo-relative Go file that no longer exists. Bare
	// filenames are too ambiguous (CDP methods like Page.goBack, glob patterns
	// like *_gen.go), so only paths containing "/" are judged.
	for _, m := range regexp.MustCompile(`([A-Za-z0-9_][A-Za-z0-9_/.-]*/[A-Za-z0-9_.-]+\.go)`).FindAllString(text, -1) {
		if strings.Contains(m, "/") && !fileOK[m] {
			// references are usually relative to the Go module, which may sit
			// one level below the scan root
			found := false
			for _, base := range []string{root, filepath.Join(root, "go-hive")} {
				if _, err := os.Stat(filepath.Join(base, m)); err == nil { // #nosec G304 -- m is a path literal quoted from a source comment, used only for an existence check
					found = true
					break
				}
			}
			if !found {
				return CatStale, "cites missing file " + m
			}
		}
	}
	if staleRe.MatchString(text) {
		return CatStale, "obsolete phase/deprecation marker"
	}
	// 4. Excuse markers.
	if m := excuseRe.FindString(text); m != "" {
		return CatExcuse, "shortcut marker: " + m
	}
	// 5. Redundant: doc comment that only restates the declaration.
	if isDoc && docRestatesDecl(text, name) {
		return CatRedundant, "restates declaration " + name
	}
	// 6. Decision records: explains why.
	if decisionRe.MatchString(text) {
		return CatDecision, "records a rationale"
	}
	return CatProse, "unclassified"
}

func main() {
	root := flag.String("root", ".", "directory to scan")
	jsonOut := flag.String("json", "", "write JSON report")
	mdOut := flag.String("md", "", "write markdown report")
	flag.Parse()

	rootAbs, aerr := filepath.Abs(*root)
	if aerr != nil {
		rootAbs = *root
	}
	var rep Report
	rep.Root = *root
	rep.ByCategory = map[string]int{}
	rep.ByCategoryLine = map[string]int{}

	// index of .go basenames, for sibling-reference staleness checks
	fileOK := map[string]bool{}
	_ = filepath.WalkDir(*root, func(p string, d fs.DirEntry, err error) error {
		if err == nil && !d.IsDir() && strings.HasSuffix(p, ".go") {
			fileOK[d.Name()] = true
		}
		return nil
	})

	err := filepath.WalkDir(*root, func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		if d.IsDir() {
			base := d.Name()
			if base == ".git" || base == "node_modules" || base == "dist" || base == "vendor" {
				return filepath.SkipDir
			}
			return nil
		}
		if !strings.HasSuffix(path, ".go") {
			return nil
		}
		src, rerr := os.ReadFile(path) // #nosec G304 G122 -- read-only audit of the operator-supplied -root; a symlink swap at worst reads a different .go file
		if rerr != nil {
			return nil
		}
		total := strings.Count(string(src), "\n")
		fset := token.NewFileSet()
		f, perr := parser.ParseFile(fset, path, src, parser.ParseComments)
		if perr != nil {
			return nil
		}
		rep.Files++
		rep.TotalLines += total

		// map doc groups to their declaration name
		docName := map[*ast.CommentGroup]string{}
		ast.Inspect(f, func(n ast.Node) bool {
			switch x := n.(type) {
			case *ast.FuncDecl:
				if x.Doc != nil {
					docName[x.Doc] = x.Name.Name
				}
			case *ast.TypeSpec:
				if x.Doc != nil {
					docName[x.Doc] = x.Name.Name
				}
			case *ast.ValueSpec:
				if x.Doc != nil {
					docName[x.Doc] = declName(x)
				}
			case *ast.Field:
				if x.Doc != nil {
					docName[x.Doc] = ""
				}
			}
			return true
		})

		isTest := strings.HasSuffix(path, "_test.go")
		rel, _ := filepath.Rel(*root, path)
		fs2 := FileStat{File: rel, TotalLines: total}
		for _, cg := range f.Comments {
			if len(cg.List) == 0 {
				continue
			}
			start := fset.Position(cg.Pos()).Line
			end := fset.Position(cg.End()).Line
			n := end - start + 1
			name, isDoc := docName[cg]
			cat, reason := classify(cg, isDoc, name, fileOK, rootAbs)
			snip := strings.TrimSpace(cg.Text())
			snip = truncateRunes(snip, 160)
			rep.Comments = append(rep.Comments, Comment{
				File: rel, Line: start, EndLine: end, Lines: n,
				Category: cat, IsDoc: isDoc, IsTest: isTest, Decl: name, Snippet: snip, Reason: reason,
			})
			rep.CommentLines += n
			rep.CommentGroups++
			fs2.CommentLn += n
			fs2.Groups++
			rep.ByCategory[string(cat)]++
			rep.ByCategoryLine[string(cat)] += n
		}
		rep.Files_ = append(rep.Files_, fs2)
		return nil
	})
	if err != nil {
		fmt.Fprintln(os.Stderr, "walk:", err)
		os.Exit(1)
	}

	sort.Slice(rep.Files_, func(i, j int) bool { return rep.Files_[i].CommentLn > rep.Files_[j].CommentLn })

	// console summary
	fmt.Printf("files            %d\n", rep.Files)
	fmt.Printf("total lines      %d\n", rep.TotalLines)
	fmt.Printf("comment lines    %d  (%.2f%%)\n", rep.CommentLines,
		100*float64(rep.CommentLines)/float64(max(rep.TotalLines, 1)))
	fmt.Printf("comment groups   %d\n\n", rep.CommentGroups)
	for _, k := range []Category{CatDirective, CatParity, CatRedundant, CatExcuse, CatStale, CatDecision, CatProse} {
		fmt.Printf("%-12s groups=%6d lines=%7d\n", k, rep.ByCategory[string(k)], rep.ByCategoryLine[string(k)])
	}

	if *jsonOut != "" {
		b, _ := json.MarshalIndent(rep, "", "  ")
		_ = os.WriteFile(*jsonOut, b, 0o600)
		fmt.Println("\nwrote", *jsonOut)
	}
	if *mdOut != "" {
		var b strings.Builder
		b.WriteString("# Comment audit\n\n")
		fmt.Fprintf(&b, "- root: `%s`\n- files: %d\n- total lines: %d\n- comment lines: %d (%.2f%%)\n- comment groups: %d\n\n",
			rep.Root, rep.Files, rep.TotalLines, rep.CommentLines,
			100*float64(rep.CommentLines)/float64(max(rep.TotalLines, 1)), rep.CommentGroups)
		b.WriteString("| category | groups | lines |\n|---|---:|---:|\n")
		for _, k := range []Category{CatDirective, CatParity, CatRedundant, CatExcuse, CatStale, CatDecision, CatProse} {
			fmt.Fprintf(&b, "| %s | %d | %d |\n", k, rep.ByCategory[string(k)], rep.ByCategoryLine[string(k)])
		}
		b.WriteString("\n## Files by comment volume\n\n| file | lines | comment lines | groups |\n|---|---:|---:|---:|\n")
		for i, f := range rep.Files_ {
			if i >= 60 {
				break
			}
			fmt.Fprintf(&b, "| %s | %d | %d | %d |\n", f.File, f.TotalLines, f.CommentLn, f.Groups)
		}
		_ = os.WriteFile(*mdOut, []byte(b.String()), 0o600)
		fmt.Println("wrote", *mdOut)
	}
}

// truncateRunes cuts s to at most limit runes, appending an ellipsis when it
// had to cut. Converting through a named rune slice keeps the slice bound an
// int (gosec G122), unlike a literal index expression.
func truncateRunes(s string, limit int) string {
	runes := []rune(s)
	if len(runes) <= limit {
		return s
	}
	return string(runes[:limit]) + "…"
}

func max(a, b int) int {
	if a > b {
		return a
	}
	return b
}
