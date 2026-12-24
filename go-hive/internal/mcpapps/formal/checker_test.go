package formal

import (
	"strings"
	"testing"
)

func TestMCPAppsHostInvariants(t *testing.T) {
	for _, cfg := range Configs() {
		cfg := cfg
		t.Run(cfg.Name, func(t *testing.T) {
			violations, states, edges := Check(cfg)
			if len(violations) != 0 {
				var b strings.Builder
				for _, v := range violations {
					b.WriteString(v.Invariant)
					b.WriteString(": ")
					b.WriteString(v.Detail)
					b.WriteString(" (phase=")
					b.WriteString(v.State.phase.String())
					b.WriteString(")\n")
				}
				t.Fatalf("%d invariant violation(s) in %d states:\n%s", len(violations), states, b.String())
			}
			// A collapsed model (e.g. an action that is never enabled) would
			// show up as a tiny state space. The bad-MIME runs are small by
			// design (degradation terminates the View), so they get a floor
			// that still covers Mounting/ProxyReady/TornDown and the View's
			// ignored requests.
			floor := 50
			if cfg.MimeOK {
				floor = 1000
			}
			if states < floor {
				t.Fatalf("state space suspiciously small (%d states, %d edges): the model may have collapsed", states, edges)
			}
			t.Logf("states=%d edges=%d", states, edges)
		})
	}
}

// TestMCPAppsHostReachablePhases pins that the exhaustion actually covers
// the lifecycle end to end: a MimeOK run must reach Ready and TornDown, and
// a bad-MIME run must never get past ProxyReady (degradation).
func TestMCPAppsHostReachablePhases(t *testing.T) {
	reached := map[Phase]bool{}
	for _, cfg := range Configs() {
		violations, _, _ := Check(cfg)
		if len(violations) != 0 {
			t.Fatalf("%s: %v", cfg.Name, violations)
		}
		// Re-walk to collect phases (Check does not expose them).
		seen := map[state]bool{init0(): true}
		queue := []state{init0()}
		for len(queue) > 0 {
			s := queue[0]
			queue = queue[1:]
			reached[s.phase] = true
			for _, tr := range successors(s, cfg, Mutations{}) {
				if !seen[tr.next] {
					seen[tr.next] = true
					queue = append(queue, tr.next)
				}
			}
		}
		if cfg.MimeOK {
			for _, p := range []Phase{PhaseAwaitingInitialize, PhaseAwaitingInitialized, PhaseReady, PhaseTornDown} {
				if !reached[p] {
					t.Fatalf("%s: phase %s unreachable; the model does not exercise the lifecycle", cfg.Name, p)
				}
			}
		}
	}
}

// TestMCPAppsHostCheckerDetectsMutations proves the checker is not
// vacuous: each injected bug must trip exactly the invariant that guards
// against it. If a mutation goes undetected the model is missing a state or
// the invariant is tautological — either way the "no violations" result
// above would mean nothing.
func TestMCPAppsHostCheckerDetectsMutations(t *testing.T) {
	cfg := Configs()[0] // s0 / mime-ok
	cases := []struct {
		name      string
		mut       Mutations
		invariant string
	}{
		{"CSP emits an undeclared origin", Mutations{CSPAddsRogue: true}, "INV-MCPAPP-09"},
		{"same request id answered twice", Mutations{DoubleRespond: true}, "INV-MCPAPP-03"},
		{"tool-result sent before initialized", Mutations{ResultBeforeInit: true}, "INV-MCPAPP-01"},
		{"host executes on the server the View named", Mutations{BindsAttackerServer: true}, "INV-MCPAPP-07"},
		{"tools/call skips the app-visibility check", Mutations{IgnoresVisibility: true}, "INV-MCPAPP-08"},
		{"Ready View unmounted without teardown", Mutations{UnmountsReadyView: true}, "INV-MCPAPP-05"},
	}
	for _, tc := range cases {
		tc := tc
		t.Run(tc.name, func(t *testing.T) {
			violations, _, _ := check(cfg, tc.mut)
			found := false
			for _, v := range violations {
				if strings.HasPrefix(v.Invariant, tc.invariant) {
					found = true
					break
				}
			}
			if !found {
				t.Fatalf("mutation %s was not detected as %s (violations: %v)", tc.name, tc.invariant, violations)
			}
		})
	}

	// The MIME-gate mutation is only observable in a bad-MIME configuration.
	bad := Configs()[2] // s0 / mime-bad
	violations, _, _ := check(bad, Mutations{AnswersBeforeMimeGate: true})
	found := false
	for _, v := range violations {
		if strings.HasPrefix(v.Invariant, "INV-MCPAPP-10") {
			found = true
			break
		}
	}
	if !found {
		t.Fatalf("resource delivered despite a failed MIME check was not detected (violations: %v)", violations)
	}
}

// TestMCPAppsHostDegradationNeverReachesReady: with MimeOK=false no View
// can exist, which is the model-level half of INV-MCPAPP-17.
func TestMCPAppsHostDegradationNeverReachesReady(t *testing.T) {
	for _, cfg := range Configs() {
		if cfg.MimeOK {
			continue
		}
		seen := map[state]bool{init0(): true}
		queue := []state{init0()}
		for len(queue) > 0 {
			s := queue[0]
			queue = queue[1:]
			if s.phase == PhaseReady || s.phase == PhaseAwaitingInitialize || s.phase == PhaseAwaitingInitialized {
				t.Fatalf("%s: reached %s although the resource read failed", cfg.Name, s.phase)
			}
			for _, tr := range successors(s, cfg, Mutations{}) {
				if !seen[tr.next] {
					seen[tr.next] = true
					queue = append(queue, tr.next)
				}
			}
		}
	}
}

func TestReportIsStable(t *testing.T) {
	report := Report()
	if !strings.Contains(report, "violations=0") {
		t.Fatalf("unexpected report:\n%s", report)
	}
	t.Log("\n" + report)
}
