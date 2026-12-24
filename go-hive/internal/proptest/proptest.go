package proptest

import (
	"fmt"
	"os"
	"strconv"
	"strings"
	"time"
)

// TestingT is the slice of *testing.T that ForAll reports through.
type TestingT interface {
	Helper()
	Fatalf(format string, args ...any)
}

const (
	// SeedEnv pins the base seed so a reported failure reproduces first.
	SeedEnv = "HIVE_PROPTEST_SEED"
	// IterationsEnv overrides the generated inputs per property (default 100).
	IterationsEnv = "HIVE_PROPTEST_ITERS"

	defaultIterations = 100
	maxShrinkAttempts = 4000
)

// failure is the control-flow sentinel raised by (*Gen).Fatalf.
type failure struct{}

type node struct {
	kind   string
	val    any
	shrink func(any) []any
}

type rng struct{ state uint64 }

func (r *rng) next() uint64 {
	r.state += 0x9E3779B97F4A7C15
	z := r.state
	z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9
	z = (z ^ (z >> 27)) * 0x94D049BB133111EB
	return z ^ (z >> 31)
}

func (r *rng) intn(n int) int {
	if n <= 0 {
		return 0
	}
	return int(uint32((r.next() % uint64(n)) & 0xFFFFFFFF))
}

// Gen draws the generated values of one property run and records them so a
// failing run can be replayed and shrunk. Generated values are immutable:
// mutate copies only.
type Gen struct {
	rng    *rng
	nodes  []*node
	replay []*node
	errs   []string
}

func newGen(seed uint64, replay []*node) *Gen {
	return &Gen{rng: &rng{state: seed}, replay: replay}
}

// record returns the replayed value when the property drew the same kind of
// value at this position; a changed shape (a shrunken count, a different
// branch) exhausts the replay and the rest is drawn freshly from the seed.
func (g *Gen) record(kind string, v any, shrink func(any) []any) any {
	if len(g.nodes) < len(g.replay) {
		n := g.replay[len(g.nodes)]
		if n.kind == kind {
			g.nodes = append(g.nodes, n)
			return n.val
		}
		g.replay = g.replay[:0]
	}
	g.nodes = append(g.nodes, &node{kind: kind, val: v, shrink: shrink})
	return v
}

// Fatalf records a property violation for the current generated input and
// stops the property body. Use it instead of t.Fatalf so the run can be
// replayed for shrinking.
func (g *Gen) Fatalf(format string, args ...any) {
	g.errs = append(g.errs, fmt.Sprintf(format, args...))
	panic(failure{})
}

// Errorf records a property violation and lets the property body keep running.
func (g *Gen) Errorf(format string, args ...any) {
	g.errs = append(g.errs, fmt.Sprintf(format, args...))
}

// ForAll runs property over iterations generated inputs. A failing input is
// shrunk to a minimal counterexample and reported with its seed; set
// HIVE_PROPTEST_SEED to that value to reproduce it on the first iteration.
func ForAll(t TestingT, property func(g *Gen)) {
	t.Helper()
	base := seed()
	for i := 0; i < iterations(); i++ {
		iterSeed := base + uint64(i)
		g := newGen(iterSeed, nil)
		if msg, failed := runProperty(property, g); failed {
			nodes, msg := shrinkProperty(property, iterSeed, g.nodes, msg)
			t.Fatalf("property failed on iteration %d\n  reproduce: %s=%d\n  minimal input:\n%s\n  violation: %s",
				i, SeedEnv, iterSeed, describe(nodes), msg)
			return
		}
	}
}

func runProperty(property func(*Gen), g *Gen) (string, bool) {
	failed := false
	func() {
		defer func() {
			if r := recover(); r != nil {
				failed = true
				if _, ok := r.(failure); !ok {
					g.errs = append(g.errs, fmt.Sprintf("panic: %v", r))
				}
			}
		}()
		property(g)
	}()
	if len(g.errs) > 0 {
		failed = true
	}
	return strings.Join(g.errs, "\n  "), failed
}

func shrinkProperty(property func(*Gen), seed uint64, nodes []*node, msg string) ([]*node, string) {
	for attempts := 0; attempts < maxShrinkAttempts; {
		progressed := false
		for _, n := range nodes {
			if n.shrink == nil {
				continue
			}
			for {
				kept := false
				for _, candidate := range n.shrink(n.val) {
					attempts++
					saved := n.val
					n.val = candidate
					trial := newGen(seed, nodes)
					if m, failed := runProperty(property, trial); failed {
						msg, kept, nodes = m, true, trial.nodes
						break
					}
					n.val = saved
					if attempts >= maxShrinkAttempts {
						return nodes, msg
					}
				}
				if !kept {
					break
				}
				progressed = true
			}
		}
		if !progressed {
			break
		}
	}
	return nodes, msg
}

func describe(nodes []*node) string {
	if len(nodes) == 0 {
		return "    (the property drew no values)"
	}
	var b strings.Builder
	for i, n := range nodes {
		fmt.Fprintf(&b, "    #%d (%T) = %#v\n", i, n.val, n.val)
	}
	return strings.TrimRight(b.String(), "\n")
}

func iterations() int {
	if n, err := strconv.Atoi(os.Getenv(IterationsEnv)); err == nil && n > 0 {
		return n
	}
	return defaultIterations
}

func seed() uint64 {
	if n, err := strconv.ParseUint(os.Getenv(SeedEnv), 10, 64); err == nil {
		return n
	}
	return uint64(time.Now().UnixNano()) ^ uint64(os.Getpid()&0x7FFFFFFF)<<32
}
