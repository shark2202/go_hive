package playbook

import (
	"context"
	"errors"
	"fmt"
	"os"
	"strings"
	"testing"
	"time"
)

// requireNodeBridge skips (rather than fails) on hosts without Node; the real
// run evidence in this repo is recorded with node 24.
func requireNodeBridge(t *testing.T) {
	t.Helper()
	if _, err := ResolveNodeInterpreter(); err != nil {
		t.Skipf("Node interpreter unavailable: %v", err)
	}
}

func startNodeBridge(t *testing.T, colony *bridgeFakeColony, script string) *NodePlaybook {
	t.Helper()
	handle, err := StartNodePlaybook(context.Background(), script, NodeOptions{
		DispatchOne: colony.dispatchOne,
		QueryRows:   colony.queryRows,
		RunID:       "node-test",
	})
	if err != nil {
		t.Fatalf("StartNodePlaybook: %v", err)
	}
	t.Cleanup(handle.Close)
	return handle
}

func nodeBridgeScript(maxRounds, retries, chunk int, withLane bool, laneConcurrency, ratePerMin int) string {
	var b strings.Builder
	b.WriteString("export const meta = { name: \"node-jobs\", description: \"node bridge fixture\", concurrency: 4 };\n\n")
	b.WriteString("export async function run(args) {\n")
	if withLane {
		fmt.Fprintf(&b, "  lane(\"acct-1\", { concurrency: %d, rate_per_min: %d });\n", laneConcurrency, ratePerMin)
	}
	b.WriteString("  await converge({\n")
	b.WriteString("    pending: async () => await tracker_query(\"SELECT slug FROM jobs\"),\n")
	b.WriteString("    dispatch: async (row) => await worker({\n")
	b.WriteString("      task: \"Process \" + row.slug,\n")
	b.WriteString("      data: { slug: row.slug },\n")
	if withLane {
		b.WriteString("      lane: \"acct-1\",\n")
	}
	fmt.Fprintf(&b, "      retries: %d,\n", retries)
	b.WriteString("      backoff: \"none\",\n")
	b.WriteString("      timeout: 60,\n")
	b.WriteString("    }),\n")
	fmt.Fprintf(&b, "    max_rounds: %d,\n", maxRounds)
	if chunk > 0 {
		fmt.Fprintf(&b, "    chunk: %d,\n", chunk)
	}
	b.WriteString("  });\n")
	b.WriteString("  return { remaining: await tracker_count(\"SELECT slug FROM jobs\") };\n")
	b.WriteString("}\n")
	return b.String()
}

func TestResolveNodeInterpreterOverride(t *testing.T) {
	resolved, err := ResolveNodeInterpreter()
	if err != nil {
		t.Skipf("Node interpreter unavailable: %v", err)
	}
	t.Setenv("HIVE_NODE", resolved)
	got, err := ResolveNodeInterpreter()
	if err != nil || got != resolved {
		t.Fatalf("ResolveNodeInterpreter() = (%q, %v), want %q", got, err, resolved)
	}
	t.Setenv("HIVE_NODE", "/definitely/not/node")
	if _, err := ResolveNodeInterpreter(); err == nil {
		t.Fatal("ResolveNodeInterpreter accepted a missing HIVE_NODE")
	} else if !IsPythonUnavailable(err) {
		t.Fatalf("error = %T, want PythonUnavailableError", err)
	}
}

func TestNodeBridgeConvergesAllRows(t *testing.T) {
	requireNodeBridge(t)
	colony := newBridgeFakeColony("alpha", "beta", "gamma")
	handle := startNodeBridge(t, colony, nodeBridgeScript(1, 0, 2, false, 0, 0))
	out, err := handle.Execute(context.Background(), nil, 2)
	if err != nil {
		t.Fatalf("Execute: %v", err)
	}
	if got := bridgeDispatched(t, out); got != 3 {
		t.Fatalf("dispatched = %d, want 3", got)
	}
	result := bridgeResult(t, out)
	if result["remaining"] != float64(0) {
		t.Fatalf("remaining = %v, want 0", result["remaining"])
	}
}

func TestNodeBridgeRetryThenSucceed(t *testing.T) {
	requireNodeBridge(t)
	colony := newBridgeFakeColony("alpha")
	colony.failOnce["alpha"] = true
	handle := startNodeBridge(t, colony, nodeBridgeScript(1, 1, 1, false, 0, 0))
	out, err := handle.Execute(context.Background(), nil, 1)
	if err != nil {
		t.Fatalf("Execute: %v", err)
	}
	if got := bridgeDispatched(t, out); got != 2 {
		t.Fatalf("dispatched = %d, want 2 (one retry)", got)
	}
	if colony.attemptCount("alpha") != 2 {
		t.Fatalf("attempts = %d, want 2", colony.attemptCount("alpha"))
	}
}

func TestNodeBridgePermanentFailureDeadLetteredOnce(t *testing.T) {
	requireNodeBridge(t)
	colony := newBridgeFakeColony("alpha")
	colony.alwaysFail["alpha"] = true
	handle := startNodeBridge(t, colony, nodeBridgeScript(1, 0, 1, false, 0, 0))
	out, err := handle.Execute(context.Background(), nil, 1)
	if err != nil {
		t.Fatalf("Execute: %v", err)
	}
	deadletter, _ := out["deadletter"].([]any)
	if len(deadletter) != 1 {
		t.Fatalf("deadletter = %v, want one item", out["deadletter"])
	}
}

func TestNodeBridgeMissingMeta(t *testing.T) {
	requireNodeBridge(t)
	_, err := StartNodePlaybook(context.Background(), "export async function run(args) { return {}; }\n", NodeOptions{})
	if err == nil {
		t.Fatal("StartNodePlaybook accepted a script without meta")
	}
	var scriptErr *PythonScriptError
	if !errors.As(err, &scriptErr) || scriptErr.Stage != "load" {
		t.Fatalf("error = %T %v, want a load-stage PythonScriptError", err, err)
	}
}

func TestNodeBridgeMissingRun(t *testing.T) {
	requireNodeBridge(t)
	_, err := StartNodePlaybook(context.Background(), "export const meta = { name: \"x\" };\n", NodeOptions{})
	if err == nil {
		t.Fatal("StartNodePlaybook accepted a script without run")
	}
}

func TestNodeBridgeSyntaxError(t *testing.T) {
	requireNodeBridge(t)
	_, err := StartNodePlaybook(context.Background(), "export const meta = { name: \"x\" }; export async function run(args) { return (; }\n", NodeOptions{})
	if err == nil {
		t.Fatal("StartNodePlaybook accepted invalid JavaScript")
	}
	var scriptErr *PythonScriptError
	if !errors.As(err, &scriptErr) || scriptErr.Stage != "load" {
		t.Fatalf("error = %T %v, want a load-stage PythonScriptError", err, err)
	}
}

func TestNodeBridgeRuntimeErrorSurfaces(t *testing.T) {
	requireNodeBridge(t)
	script := "export const meta = { name: \"node-error\" };\n" +
		"export async function run(args) {\n" +
		"  throw new Error(\"boom\");\n" +
		"}\n"
	handle := startNodeBridge(t, newBridgeFakeColony(), script)
	_, err := handle.Execute(context.Background(), nil, 1)
	if err == nil {
		t.Fatal("Execute reported success for a throwing script")
	}
	concise, full := ErrorDetail(err)
	if !strings.Contains(concise, "boom") || !strings.Contains(concise, "playbook line") {
		t.Fatalf("concise = %q, want root cause and playbook line", concise)
	}
	if !strings.Contains(full, "boom") {
		t.Fatalf("full traceback = %q", full)
	}
}

func TestNodeBridgeLaneLimitsConcurrency(t *testing.T) {
	requireNodeBridge(t)
	colony := newBridgeFakeColony("a", "b", "c")
	colony.dispatchDelay = 80 * time.Millisecond
	handle := startNodeBridge(t, colony, nodeBridgeScript(1, 0, 3, true, 1, 0))
	if _, err := handle.Execute(context.Background(), nil, 3); err != nil {
		t.Fatalf("Execute: %v", err)
	}
	if got := colony.maxConcurrent(); got != 1 {
		t.Fatalf("max concurrent = %d, want 1 (lane concurrency)", got)
	}
}

func TestNodeBridgeRateGateSpacesDispatches(t *testing.T) {
	requireNodeBridge(t)
	colony := newBridgeFakeColony("a", "b")
	handle := startNodeBridge(t, colony, nodeBridgeScript(1, 0, 2, true, 2, 600))
	start := time.Now()
	if _, err := handle.Execute(context.Background(), nil, 2); err != nil {
		t.Fatalf("Execute: %v", err)
	}
	elapsed := time.Since(start)
	if elapsed < 80*time.Millisecond {
		t.Fatalf("elapsed = %s, want rate gate to space dispatches", elapsed)
	}
}

func TestNodeBridgeChunkDefaultsToCap(t *testing.T) {
	requireNodeBridge(t)
	colony := newBridgeFakeColony("a", "b", "c")
	colony.dispatchDelay = 60 * time.Millisecond
	handle := startNodeBridge(t, colony, nodeBridgeScript(1, 0, 0, false, 0, 0))
	if _, err := handle.Execute(context.Background(), nil, 2); err != nil {
		t.Fatalf("Execute: %v", err)
	}
	if got := colony.maxConcurrent(); got > 2 {
		t.Fatalf("max concurrent = %d, want <= cap 2", got)
	}
}

func TestNodeBridgeWarnsWhenChunkExceedsCap(t *testing.T) {
	requireNodeBridge(t)
	colony := newBridgeFakeColony("a", "b")
	handle := startNodeBridge(t, colony, nodeBridgeScript(1, 0, 4, false, 0, 0))
	out, err := handle.Execute(context.Background(), nil, 2)
	if err != nil {
		t.Fatalf("Execute: %v", err)
	}
	if !anyLogContains(bridgeLogLines(t, out), "bounds this run") {
		t.Fatalf("logs = %v, want the cap warning", bridgeLogLines(t, out))
	}
}

func TestNodeBridgeCancellationTerminatesProcess(t *testing.T) {
	requireNodeBridge(t)
	script := "export const meta = { name: \"node-cancel\" };\n" +
		"export async function run(args) { await new Promise(() => {}); }\n"
	handle := startNodeBridge(t, newBridgeFakeColony(), script)
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan error, 1)
	go func() {
		_, err := handle.Execute(ctx, nil, 1)
		done <- err
	}()
	time.Sleep(120 * time.Millisecond)
	cancel()
	select {
	case err := <-done:
		if !errors.Is(err, context.Canceled) {
			t.Fatalf("error = %v, want context.Canceled", err)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("cancellation did not terminate the run")
	}
	handle.Close()
	handle.Close()
}

func TestNodeBridgeRunDeadlineStopsStalledChild(t *testing.T) {
	requireNodeBridge(t)
	script := "export const meta = { name: \"node-stall\" };\n" +
		"export async function run(args) { await new Promise(() => {}); }\n"
	stall := 300 * time.Millisecond
	handle, err := StartNodePlaybook(context.Background(), script, NodeOptions{
		RunID:        "node-stall",
		StallTimeout: &stall,
	})
	if err != nil {
		t.Fatalf("StartNodePlaybook: %v", err)
	}
	t.Cleanup(handle.Close)
	_, err = handle.Execute(context.Background(), nil, 1)
	if err == nil {
		t.Fatal("Execute reported success for a silent run")
	}
	var bridgeErr *PythonBridgeError
	if !errors.As(err, &bridgeErr) || !strings.Contains(bridgeErr.Message, "no bridge activity") {
		t.Fatalf("error = %T %v, want a stall PythonBridgeError", err, err)
	}
}

func TestNodePlaybookCloseIsIdempotent(t *testing.T) {
	requireNodeBridge(t)
	handle := startNodeBridge(t, newBridgeFakeColony(), nodeBridgeScript(1, 0, 1, false, 0, 0))
	handle.Close()
	handle.Close()
}

func TestNodeBridgeRejectsGarbageOutput(t *testing.T) {
	requireNodeBridge(t)
	script := "import fs from \"node:fs\";\n" +
		"fs.writeSync(1, \"garbage\\n\");\n" +
		"export const meta = { name: \"node-garbage\" };\n" +
		"export async function run(args) { return {}; }\n"
	_, err := StartNodePlaybook(context.Background(), script, NodeOptions{RunID: "node-garbage"})
	if err == nil {
		t.Fatal("StartNodePlaybook accepted garbage on stdout")
	}
	if !strings.Contains(err.Error(), "cannot parse interpreter output") {
		t.Fatalf("error = %v, want a protocol error", err)
	}
}

func TestNodeBridgeStdlibImports(t *testing.T) {
	requireNodeBridge(t)
	script := "import fs from \"node:fs\";\n" +
		"import path from \"node:path\";\n" +
		"export const meta = { name: \"node-stdlib\" };\n" +
		"export async function run(args) { return { ok: fs.existsSync(path.sep) }; }\n"
	handle := startNodeBridge(t, newBridgeFakeColony(), script)
	out, err := handle.Execute(context.Background(), nil, 1)
	if err != nil {
		t.Fatalf("Execute: %v", err)
	}
	result := bridgeResult(t, out)
	if result["ok"] != true {
		t.Fatalf("result = %v, want ok=true", result)
	}
}

func TestNodeBridgeGoalPassesThrough(t *testing.T) {
	requireNodeBridge(t)
	script := "export const meta = { name: \"node-goal\" };\n" +
		"export async function run(args) {\n" +
		"  await converge({\n" +
		"    pending: async () => await tracker_query(\"SELECT slug FROM jobs\"),\n" +
		"    dispatch: async (row) => await worker({ task: \"Process \" + row.slug, data: { slug: row.slug }, goal: \"Doing \" + row.slug }),\n" +
		"    max_rounds: 1,\n" +
		"  });\n" +
		"  return { remaining: 0 };\n" +
		"}\n"
	colony := newBridgeFakeColony("alpha")
	handle := startNodeBridge(t, colony, script)
	if _, err := handle.Execute(context.Background(), nil, 1); err != nil {
		t.Fatalf("Execute: %v", err)
	}
	if len(colony.goalRecords) != 1 || colony.goalRecords[0].goal == nil || *colony.goalRecords[0].goal != "Doing alpha" {
		t.Fatalf("goal records = %#v, want Doing alpha", colony.goalRecords)
	}
}

func TestNodeBridgeSchemaRidesSpawnSpec(t *testing.T) {
	requireNodeBridge(t)
	schema := `{"type":"object","required":["ok"]}`
	script := "export const meta = { name: \"node-schema\" };\n" +
		"export async function run(args) {\n" +
		"  await converge({\n" +
		"    pending: async () => await tracker_query(\"SELECT slug FROM jobs\"),\n" +
		"    dispatch: async (row) => await worker({ task: \"Process \" + row.slug, data: { slug: row.slug }, schema: " + schema + " }),\n" +
		"    max_rounds: 1,\n" +
		"  });\n" +
		"  return { remaining: 0 };\n" +
		"}\n"
	colony := newBridgeFakeColony("alpha")
	handle := startNodeBridge(t, colony, script)
	if _, err := handle.Execute(context.Background(), nil, 1); err != nil {
		t.Fatalf("Execute: %v", err)
	}
	if colony.schemas["alpha"] == nil || colony.schemas["alpha"]["type"] != "object" {
		t.Fatalf("schema = %#v, want type=object", colony.schemas["alpha"])
	}
}

func TestNodeBridgeImmediateReplies(t *testing.T) {
	requireNodeBridge(t)
	script := "export const meta = { name: \"node-fast\" };\n" +
		"export async function run(args) {\n" +
		"  for (let i = 0; i < 200; i++) { await tracker_count(\"SELECT slug FROM jobs\"); }\n" +
		"  return { ok: true };\n" +
		"}\n"
	handle := startNodeBridge(t, newBridgeFakeColony(), script)
	if _, err := handle.Execute(context.Background(), nil, 1); err != nil {
		t.Fatalf("Execute: %v", err)
	}
}

func TestNodeBridgeInterpreterMissingIsExplicit(t *testing.T) {
	t.Setenv("PATH", "")
	t.Setenv("HIVE_NODE", "")
	_, err := StartNodePlaybook(context.Background(), "export const meta = { name: \"x\" };\n", NodeOptions{})
	if err == nil {
		t.Fatal("StartNodePlaybook accepted a missing interpreter")
	}
	if !IsPythonUnavailable(err) {
		t.Fatalf("error = %T %v, want PythonUnavailableError", err, err)
	}
}

func TestNodeBootstrapSourceEmbedded(t *testing.T) {
	if strings.TrimSpace(nodeBootstrapSource) == "" {
		t.Fatal("node_bootstrap.js is not embedded")
	}
	if _, err := os.Stat("node_bootstrap.js"); err != nil {
		t.Fatalf("node_bootstrap.js: %v", err)
	}
}
