// Package formal is the executable twin of formal/MCPAppsHost.tla: an
// explicit-state model checker for the MCP Apps host-side protocol
// (io.modelcontextprotocol/ui, spec 2026-01-26).
//
// Why a Go checker next to the TLA+ module: this repository's CI has no
// Java runtime, so TLC cannot run there. The checker enumerates the exact
// same state space the TLA+ Spec describes (same actions, same finite
// constants, same invariant IDs) and is machine-checked by go test. The
// TLA+ module remains the human-readable statement; when the two disagree
// the TLA+ module wins and this file is wrong.
//
// Model bounds (documented so a reader knows what was NOT exhaustively
// checked): one View, two servers, three tools, two declared origins plus
// one rogue origin the builder must never emit, two request ids, and an
// execution log capped at three entries (a longer trace only repeats the
// (server, tool) pairs already seen). Timeouts are abstracted away.
package formal

import (
	"fmt"
	"sort"
	"strings"
)

type Phase int

const (
	PhaseMounting Phase = iota
	PhaseProxyReady
	PhaseAwaitingInitialize
	PhaseAwaitingInitialized
	PhaseReady
	PhaseTornDown
)

var phaseNames = map[Phase]string{
	PhaseMounting:            "Mounting",
	PhaseProxyReady:          "ProxyReady",
	PhaseAwaitingInitialize:  "AwaitingInitialize",
	PhaseAwaitingInitialized: "AwaitingInitialized",
	PhaseReady:               "Ready",
	PhaseTornDown:            "TornDown",
}

func (p Phase) String() string { return phaseNames[p] }

// Visibility of a tool: bit 0 = "model", bit 1 = "app".
const (
	visModel = 1 << iota
	visApp
)

type Config struct {
	Name       string
	ViewServer int // index into Servers
	MimeOK     bool
}

var Servers = []string{"s0", "s1"}

// Tools are the three visibility classes the model distinguishes.
var Tools = []string{"t_model_app", "t_app_only", "t_model_only"}

var Vis = map[string]int{
	"t_model_app":  visModel | visApp,
	"t_app_only":   visApp,
	"t_model_only": visModel,
}

const (
	domA     = 1 << iota // https_a
	domB                 // https_b
	domRogue             // an origin no resource ever declares
)

// maxExecLog caps the execution log length. See the package comment.
const maxExecLog = 3

type execEntry struct {
	server int
	tool   string // a tool name, or "resources/read"
}

type state struct {
	phase           Phase
	resourceSent    bool
	declared        int // bitmask over domA|domB
	cspOrigins      int // bitmask over domA|domB|domRogue
	initAnswered    int
	toolInputSent   bool
	toolResultSent  bool
	resultKnown     bool
	serverResult    int
	deliveredResult int
	// requests/responses count, per request id, how many View requests
	// arrived and how many responses the host sent; OneRespPerId is their
	// equality (never answer without a request, never twice per request).
	requests               [2]int
	responses              [2]int
	doubleAnswered         bool // set only by the DoubleRespond mutation
	preInitSends           int
	unmountWithoutTeardown bool
	execLog                [maxExecLog]execEntry
	execLen                int
}

// Configs are the finite configurations the checker exhausts. Together they
// cover both ViewServer choices and both MIME outcomes.
func Configs() []Config {
	return []Config{
		{Name: "s0/mime-ok", ViewServer: 0, MimeOK: true},
		{Name: "s1/mime-ok", ViewServer: 1, MimeOK: true},
		{Name: "s0/mime-bad", ViewServer: 0, MimeOK: false},
		{Name: "s1/mime-bad", ViewServer: 1, MimeOK: false},
	}
}

func init0() state { return state{phase: PhaseMounting} }

func receive(s *state, id int) {
	if s.requests[id-1] < 2 {
		s.requests[id-1]++
	}
}
func respond(s *state, id int) {
	if s.responses[id-1] < 2 {
		s.responses[id-1]++
	}
}

func appSends(s *state, n int) {
	if s.phase != PhaseReady && s.preInitSends == 0 {
		s.preInitSends = n // saturating: any nonzero value is the violation
	}
}

type transition struct {
	label string
	next  state
}

func successors(s state, cfg Config, mut Mutations) []transition {
	var out []transition
	add := func(label string, effect func(*state)) {
		n := s
		effect(&n)
		out = append(out, transition{label: label, next: n})
	}

	// ProxyReady
	if s.phase == PhaseMounting {
		add("ProxyReady", func(n *state) { n.phase = PhaseProxyReady })
	}

	// HostResourceReady(d) for every subset of Domains
	if s.phase == PhaseProxyReady {
		for _, d := range []int{0, domA, domB, domA | domB} {
			d := d
			add(fmt.Sprintf("HostResourceReady(%#b)", d), func(n *state) {
				mimeOK := cfg.MimeOK || mut.AnswersBeforeMimeGate
				if mimeOK {
					n.resourceSent = true
					n.declared = d
					n.cspOrigins = buildCSPOrigins(d)
					if mut.CSPAddsRogue {
						n.cspOrigins |= domRogue
					}
					n.phase = PhaseAwaitingInitialize
				} else {
					n.resourceSent = false
					n.declared = 0
					n.cspOrigins = 0
					n.phase = PhaseTornDown
				}
			})
		}
	}

	// ViewInit / ViewInitDuplicate
	for _, id := range []int{1, 2} {
		id := id
		if s.phase == PhaseAwaitingInitialize && s.initAnswered == 0 {
			add(fmt.Sprintf("ViewInit(%d)", id), func(n *state) {
				n.initAnswered = 1
				n.phase = PhaseAwaitingInitialized
				receive(n, id)
				respond(n, id)
				if mut.DoubleRespond {
					respond(n, id)
					n.doubleAnswered = true
				}
			})
		} else {
			add(fmt.Sprintf("ViewInitDuplicate(%d)", id), func(n *state) {
				receive(n, id)
				respond(n, id)
				if mut.DoubleRespond {
					respond(n, id)
					n.doubleAnswered = true
				}
			})
		}
	}

	// ViewNotification(m)
	for _, m := range []string{"ui/notifications/initialized", "ui/notifications/size-changed", "notifications/message"} {
		m := m
		if m == "ui/notifications/initialized" && s.phase == PhaseAwaitingInitialized {
			add("ViewNotification(initialized)", func(n *state) {
				n.phase = PhaseReady
				n.toolInputSent = true
				n.toolResultSent = s.resultKnown
				if s.resultKnown {
					n.deliveredResult = s.serverResult
				}
				sends := 1
				if s.resultKnown {
					sends = 2
				}
				appSends(n, sends)
			})
		} else {
			add("ViewNotification("+m+")", func(n *state) {})
		}
	}

	// ResultArrives(r)
	if !s.resultKnown {
		for _, r := range []int{0, 1} {
			r := r
			add(fmt.Sprintf("ResultArrives(%d)", r), func(n *state) {
				n.resultKnown = true
				n.serverResult = r
				ready := s.phase == PhaseReady || (mut.ResultBeforeInit && s.phase == PhaseAwaitingInitialized)
				if ready {
					n.toolResultSent = true
					n.deliveredResult = r
					appSends(n, 1)
				}
			})
		}
	}

	// ViewRequest(id, m, srvArg, toolArg)
	for _, id := range []int{1, 2} {
		for _, m := range []string{"tools/call", "resources/read", "ui/message", "ui/open-link", "ui/update-model-context", "ui/request-display-mode", "ping"} {
			for srv := range Servers {
				for _, t := range Tools {
					id, m, srv, t := id, m, srv, t
					label := fmt.Sprintf("ViewRequest(%d,%s,s%d,%s)", id, m, srv, t)
					add(label, func(n *state) {
						receive(n, id)
						respond(n, id)
						if mut.DoubleRespond {
							respond(n, id)
							n.doubleAnswered = true
						}
						target := cfg.ViewServer
						if mut.BindsAttackerServer {
							target = srv
						}
						switch m {
						case "tools/call":
							// The host IGNORES srv and binds to ViewServer.
							appOK := Vis[t]&visApp != 0 || mut.IgnoresVisibility
							if s.phase == PhaseReady && appOK {
								appendExec(n, target, t)
							}
						case "resources/read":
							if s.phase == PhaseReady {
								appendExec(n, target, "resources/read")
							}
						}
					})
				}
			}
		}
	}

	// Teardown
	if s.phase == PhaseReady {
		add("Teardown", func(n *state) { n.phase = PhaseTornDown })
	}

	// Unmount (not enabled from Ready by construction; see INV-MCPAPP-05)
	if s.phase != PhaseReady {
		add("Unmount", func(n *state) {})
	} else if mut.UnmountsReadyView {
		add("Unmount", func(n *state) { n.unmountWithoutTeardown = true })
	}
	return out
}

func appendExec(n *state, server int, tool string) {
	if n.execLen >= maxExecLog {
		return
	}
	n.execLog[n.execLen] = execEntry{server: server, tool: tool}
	n.execLen++
}

func (s state) log() []execEntry { return s.execLog[:s.execLen] }

// buildCSPOrigins transcribes the structure of tools.BuildCSP: every
// directive contributes keywords plus a subset of the declared domains. The
// rogue origin (domRogue) would be reachable only if a directive drew from
// outside the declared set, which is exactly what CSPNonLoosening forbids;
// a correct builder can never produce it.
func buildCSPOrigins(declared int) int {
	out := 0
	out |= declared // script-src / style-src / img-src / font-src / media-src (resourceDomains)
	out |= declared // connect-src (connectDomains)
	out |= declared // frame-src (frameDomains)
	out |= declared // base-uri (baseUriDomains)
	return out & (domA | domB)
}

// Violation names a broken invariant on a reachable state.
type Violation struct {
	Invariant string
	State     state
	Detail    string
}

// Mutations inject deliberate bugs into the host model. They exist only so
// the test suite can prove the checker is not vacuous: each mutation must
// trip the invariant that guards against it. Production code never sets
// them.
type Mutations struct {
	CSPAddsRogue          bool // CSP builder emits an undeclared origin
	DoubleRespond         bool // host answers the same request id twice
	ResultBeforeInit      bool // host sends tool-result before Ready
	BindsAttackerServer   bool // host executes on the server the View named
	IgnoresVisibility     bool // host executes tools/call without the app check
	UnmountsReadyView     bool // host unmounts a Ready View without teardown
	AnswersBeforeMimeGate bool // host delivers the resource despite a bad MIME
}

func Check(cfg Config) ([]Violation, int, int) {
	return check(cfg, Mutations{})
}

func check(cfg Config, mut Mutations) ([]Violation, int, int) {
	var violations []Violation
	seen := map[state]bool{}
	queue := []state{init0()}
	seen[init0()] = true
	edges := 0

	checkState := func(s state) {
		fail := func(inv, detail string) {
			violations = append(violations, Violation{Invariant: inv, State: s, Detail: detail})
		}
		if s.preInitSends != 0 {
			fail("INV-MCPAPP-01 NoPreInitSend", fmt.Sprintf("preInitSends=%d", s.preInitSends))
		}
		if s.initAnswered > 1 {
			fail("INV-MCPAPP-02 SingleInit", fmt.Sprintf("initAnswered=%d", s.initAnswered))
		}
		if s.requests != s.responses || s.doubleAnswered {
			fail("INV-MCPAPP-03 OneRespPerId", fmt.Sprintf("requests=%v responses=%v", s.requests, s.responses))
		}
		if s.toolResultSent && !s.toolInputSent {
			fail("INV-MCPAPP-04 InputBeforeResult", "tool-result without tool-input")
		}
		if s.unmountWithoutTeardown {
			fail("INV-MCPAPP-05 TeardownBeforeUnmount", "unmounted a Ready View without teardown")
		}
		for i, e := range s.log() {
			if e.server != cfg.ViewServer {
				fail("INV-MCPAPP-07 ServerScoping", fmt.Sprintf("execLog[%d].server=s%d", i, e.server))
			}
			if e.tool != "resources/read" && Vis[e.tool]&visApp == 0 {
				fail("INV-MCPAPP-08 AppVisibility", fmt.Sprintf("execLog[%d].tool=%s", i, e.tool))
			}
		}
		if rogue := s.cspOrigins &^ s.declared; rogue != 0 {
			fail("INV-MCPAPP-09 CSPNonLoosening", fmt.Sprintf("cspOrigins %#b ⊄ declared %#b", s.cspOrigins, s.declared))
		}
		if s.resourceSent && !cfg.MimeOK {
			fail("INV-MCPAPP-10 MimeGate", "resource delivered despite a failed MIME check")
		}
		if s.toolResultSent && s.deliveredResult != s.serverResult {
			fail("INV-MCPAPP-15 ResultFidelity", fmt.Sprintf("delivered=%d server=%d", s.deliveredResult, s.serverResult))
		}
		switch s.phase {
		case PhaseAwaitingInitialize, PhaseAwaitingInitialized, PhaseReady:
			if !s.resourceSent {
				fail("ResourceBeforeView", "View present without a delivered resource")
			}
		}
		if !cfg.MimeOK {
			switch s.phase {
			case PhaseAwaitingInitialize, PhaseAwaitingInitialized, PhaseReady:
				fail("INV-MCPAPP-17 GracefulDegradation", "a View exists although the resource read failed")
			}
		}
	}

	for len(queue) > 0 {
		s := queue[0]
		queue = queue[1:]
		checkState(s)
		for _, tr := range successors(s, cfg, mut) {
			edges++
			if s.phase == PhaseReady && tr.label == "Unmount" {
				violations = append(violations, Violation{Invariant: "INV-MCPAPP-05 TeardownBeforeUnmount", State: s, Detail: "Unmount enabled from Ready: " + tr.label})
			}
			if !seen[tr.next] {
				seen[tr.next] = true
				queue = append(queue, tr.next)
			}
		}
	}
	sort.SliceStable(violations, func(i, j int) bool {
		if violations[i].Invariant != violations[j].Invariant {
			return violations[i].Invariant < violations[j].Invariant
		}
		return violations[i].Detail < violations[j].Detail
	})
	return violations, len(seen), edges
}

func Report() string {
	var b strings.Builder
	for _, cfg := range Configs() {
		violations, states, edges := Check(cfg)
		fmt.Fprintf(&b, "config %-12s states=%d edges=%d violations=%d\n", cfg.Name, states, edges, len(violations))
		for _, v := range violations {
			fmt.Fprintf(&b, "  %s: %s (phase=%s)\n", v.Invariant, v.Detail, v.State.phase)
		}
	}
	return b.String()
}
