package proptest

import (
	"fmt"
	"regexp"
	"strings"
	"testing"
)

type fakeT struct{ msg string }

func (f *fakeT) Helper() {}

func (f *fakeT) Fatalf(format string, args ...any) { f.msg = fmt.Sprintf(format, args...) }

// Parity-exempt: 自测——属性引擎对恒真属性必须静默通过（Go 侧独有的属性测试框架）。
func TestForAllAcceptsUniversalProperty(t *testing.T) {
	t.Setenv(SeedEnv, "11")
	rec := &fakeT{}
	ForAll(rec, func(g *Gen) {
		n := g.IntRange(-50, 50)
		if n < -50 || n > 50 {
			g.Fatalf("IntRange drew %d", n)
		}
		if n*2-n != n {
			g.Fatalf("arithmetic broke at %d", n)
		}
	})
	if rec.msg != "" {
		t.Fatalf("universal property reported: %s", rec.msg)
	}
}

// Parity-exempt: 自测——失败必须收缩到最小反例并给出可复现种子。
func TestForAllShrinksIntToMinimalCounterexample(t *testing.T) {
	t.Setenv(SeedEnv, "11")
	rec := &fakeT{}
	ForAll(rec, func(g *Gen) {
		if n := g.IntRange(0, 1000); n >= 5 {
			g.Fatalf("n = %d, want < 5", n)
		}
	})
	if !strings.Contains(rec.msg, "    #0 (int) = 5\n") {
		t.Fatalf("counterexample was not shrunk to 5:\n%s", rec.msg)
	}
	if !strings.Contains(rec.msg, "reproduce: "+SeedEnv+"=") {
		t.Fatalf("report lacks the reproduce hint:\n%s", rec.msg)
	}
	if !strings.Contains(rec.msg, "violation: n = 5") {
		t.Fatalf("report lacks the violation:\n%s", rec.msg)
	}
}

// Parity-exempt: 自测——字符串反例必须收缩到刚好触发属性的最短片段。
func TestForAllShrinksStringToMinimalToken(t *testing.T) {
	t.Setenv(SeedEnv, "11")
	t.Setenv(IterationsEnv, "2000")
	rec := &fakeT{}
	ForAll(rec, func(g *Gen) {
		if s := g.String(); strings.Contains(s, "..") {
			g.Fatalf("s = %q contains ..", s)
		}
	})
	if !strings.Contains(rec.msg, "    #0 (string) = \"..\"\n") {
		t.Fatalf("counterexample was not shrunk to \"..\":\n%s", rec.msg)
	}
}

// Parity-exempt: 自测——同一种子必须生成同一输入序列。
func TestForAllIsDeterministicForSeed(t *testing.T) {
	t.Setenv(SeedEnv, "23")
	t.Setenv(IterationsEnv, "50")
	collect := func() []string {
		var seen []string
		ForAll(&fakeT{}, func(g *Gen) {
			seen = append(seen, fmt.Sprintf("%q|%d|%v", g.String(), g.IntRange(0, 99), g.Bool()))
		})
		return seen
	}
	first := collect()
	second := collect()
	if len(first) != 50 {
		t.Fatalf("iterations = %d, want 50", len(first))
	}
	for i := range first {
		if first[i] != second[i] {
			t.Fatalf("iteration %d differs between runs: %s vs %s", i, first[i], second[i])
		}
	}
}

// Parity-exempt: 自测——按报告里的种子重跑必须在第 0 次迭代复现失败。
func TestForAllSeededRerunReproducesOnIterationZero(t *testing.T) {
	t.Setenv(SeedEnv, "5")
	rec := &fakeT{}
	ForAll(rec, func(g *Gen) {
		if n := g.IntRange(0, 1000); n > 900 {
			g.Fatalf("n = %d", n)
		}
	})
	seedLine := regexp.MustCompile(`reproduce: ` + SeedEnv + `=(\d+)`).FindStringSubmatch(rec.msg)
	if seedLine == nil {
		t.Fatalf("first run did not fail with a seed:\n%s", rec.msg)
	}
	t.Setenv(SeedEnv, seedLine[1])
	rerun := &fakeT{}
	ForAll(rerun, func(g *Gen) {
		if n := g.IntRange(0, 1000); n > 900 {
			g.Fatalf("n = %d", n)
		}
	})
	if !strings.Contains(rerun.msg, "property failed on iteration 0\n") {
		t.Fatalf("seeded rerun did not fail on iteration 0:\n%s", rerun.msg)
	}
}

// Parity-exempt: 自测——Errorf 记录违规但让属性体继续执行到末尾。
func TestErrorfFailsAfterLettingTheBodyFinish(t *testing.T) {
	t.Setenv(SeedEnv, "3")
	t.Setenv(IterationsEnv, "1")
	rec := &fakeT{}
	finished := false
	ForAll(rec, func(g *Gen) {
		g.Errorf("first violation")
		finished = true
	})
	if !finished {
		t.Fatal("Errorf stopped the property body")
	}
	if !strings.Contains(rec.msg, "violation: first violation") {
		t.Fatalf("report lacks the Errorf message:\n%s", rec.msg)
	}
}

// Parity-exempt: 自测——属性体内的 panic 也必须作为失败报告并参与收缩。
func TestPanicInsidePropertyIsReported(t *testing.T) {
	t.Setenv(SeedEnv, "3")
	t.Setenv(IterationsEnv, "1")
	rec := &fakeT{}
	ForAll(rec, func(g *Gen) {
		if n := g.IntRange(0, 1); n == 1 {
			panic("boom")
		}
	})
	if !strings.Contains(rec.msg, "violation: panic: boom") {
		t.Fatalf("report lacks the panic:\n%s", rec.msg)
	}
	if !strings.Contains(rec.msg, "    #0 (int) = 1\n") {
		t.Fatalf("report lacks the generated input:\n%s", rec.msg)
	}
}

// Parity-exempt: 自测——IntRange 反转边界是调用方错误，必须显式 panic。
func TestIntRangeRejectsInvertedBounds(t *testing.T) {
	t.Setenv(IterationsEnv, "1")
	rec := &fakeT{}
	ForAll(rec, func(g *Gen) { g.IntRange(2, 1) })
	if !strings.Contains(rec.msg, "violation: panic: proptest: IntRange lo 2 > hi 1") {
		t.Fatalf("IntRange(2, 1) did not report the inverted bounds:\n%s", rec.msg)
	}
}

// Parity-exempt: 自测——生成器必须覆盖对抗性形态（NUL、非 ASCII、遍历段、绝对路径）。
func TestGeneratorsCoverAdversarialShapes(t *testing.T) {
	t.Setenv(SeedEnv, "99")
	t.Setenv(IterationsEnv, "1500")
	var drawn, paths, byteLens, perms []string
	oneOf := map[string]bool{}
	stringOfOK := true
	bools := map[bool]bool{}
	signs := map[bool]bool{}
	ForAll(&fakeT{}, func(g *Gen) {
		signs[g.Int() < 0] = true
		s := g.String()
		drawn = append(drawn, s)
		p := g.Path()
		paths = append(paths, p)
		byteLens = append(byteLens, fmt.Sprint(len(g.Bytes(4))))
		oneOf[g.OneOf("x", "y")] = true
		if cs := g.StringOf("abc", 3); strings.ContainsFunc(cs, func(r rune) bool { return r != 'a' && r != 'b' && r != 'c' }) {
			stringOfOK = false
		}
		bools[g.Bool()] = true
		items := []string{"a", "b", "c"}
		g.Shuffle(3, func(i, j int) { items[i], items[j] = items[j], items[i] })
		perms = append(perms, strings.Join(items, ""))
		if many := g.Strings(3); len(many) > 3 {
			t.Fatalf("Strings(3) returned %d values", len(many))
		}
	})
	joined := strings.Join(drawn, "\x01")
	for _, want := range []string{"\x00", "中", "/", "'"} {
		if !strings.Contains(joined, want) {
			t.Fatalf("String() never produced %q in 1500 draws", want)
		}
	}
	joinedPaths := strings.Join(paths, "\x01")
	if !strings.Contains(joinedPaths, "\x01/") && !strings.HasPrefix(joinedPaths, "/") {
		t.Fatalf("Path() never produced an absolute path")
	}
	if !strings.Contains(joinedPaths, "..") {
		t.Fatalf("Path() never produced a dot-dot segment")
	}
	for _, want := range []string{"0", "1", "2", "3", "4"} {
		if !contains(byteLens, want) {
			t.Fatalf("Bytes(4) never produced length %s", want)
		}
	}
	if !oneOf["x"] || !oneOf["y"] {
		t.Fatalf("OneOf missed a value: %v", oneOf)
	}
	if !stringOfOK {
		t.Fatal("StringOf drew a rune outside its charset")
	}
	if !bools[true] || !bools[false] {
		t.Fatalf("Bool never produced both values: %v", bools)
	}
	if !signs[true] || !signs[false] {
		t.Fatalf("Int never produced both signs: %v", signs)
	}
	if got := len(uniq(perms)); got != 6 {
		t.Fatalf("Shuffle(3) produced %d permutations, want 6: %v", got, uniq(perms))
	}
}

func contains(values []string, want string) bool {
	for _, v := range values {
		if v == want {
			return true
		}
	}
	return false
}

func uniq(values []string) []string {
	seen := map[string]bool{}
	var out []string
	for _, v := range values {
		if !seen[v] {
			seen[v] = true
			out = append(out, v)
		}
	}
	return out
}
