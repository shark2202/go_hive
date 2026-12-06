package playbook

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestNodeBridgeBackoffDelaysRetry(t *testing.T) {
	requireNodeBridge(t)
	colony := newBridgeFakeColony("alpha")
	colony.failOnce["alpha"] = true
	script := `export const meta = { name: "node-backoff" };
export async function run(args) {
  await converge({
    pending: async () => await tracker_query("SELECT slug FROM jobs"),
    dispatch: async (row) => await worker({
      task: "Process " + row.slug,
      data: { slug: row.slug },
      retries: 1,
      backoff: "linear",
      timeout: 60,
    }),
    max_rounds: 1,
  });
  return { remaining: await tracker_count("SELECT slug FROM jobs") };
}
`
	handle := startNodeBridge(t, colony, script)
	start := time.Now()
	out, err := handle.Execute(context.Background(), nil, 1)
	if err != nil {
		t.Fatalf("Execute: %v", err)
	}
	if elapsed := time.Since(start); elapsed < 1500*time.Millisecond {
		t.Fatalf("elapsed = %s, want the linear backoff delay before the retry", elapsed)
	}
	if got := bridgeDispatched(t, out); got != 2 {
		t.Fatalf("dispatched = %d, want 2", got)
	}
}

func TestNodeBridgePendingRequestRegisteredBeforeSend(t *testing.T) {
	requireNodeBridge(t)
	script := `export const meta = { name: "node-fast" };
export async function run(args) {
  for (let i = 0; i < 1000; i++) {
    await tracker_count("SELECT slug FROM jobs");
  }
  return { ok: true };
}
`
	handle := startNodeBridge(t, newBridgeFakeColony(), script)
	if _, err := handle.Execute(context.Background(), nil, 1); err != nil {
		t.Fatalf("Execute: %v", err)
	}
	// The bootstrap prints this diagnostic when a reply arrives before its
	// pending slot exists. 1000 immediate replies must never hit it.
	if strings.Contains(handle.stderr.String(), "response for unknown id") {
		t.Fatalf("stderr = %q, want no dropped replies", handle.stderr.String())
	}
}

func TestNodeProtocolVersionNegotiation(t *testing.T) {
	requireNodeBridge(t)
	interpreter, err := ResolveNodeInterpreter()
	if err != nil {
		t.Fatalf("ResolveNodeInterpreter: %v", err)
	}
	dir := t.TempDir()
	bootstrap := filepath.Join(dir, "bootstrap.js")
	if err := os.WriteFile(bootstrap, []byte(nodeBootstrapSource), 0o600); err != nil {
		t.Fatalf("write bootstrap: %v", err)
	}
	run := func(init map[string]any) map[string]any {
		cmd := exec.Command(interpreter, bootstrap)
		cmd.Env = nodeChildEnv()
		stdin, err := cmd.StdinPipe()
		if err != nil {
			t.Fatalf("stdin: %v", err)
		}
		stdout, err := cmd.StdoutPipe()
		if err != nil {
			t.Fatalf("stdout: %v", err)
		}
		var stderr bytes.Buffer
		cmd.Stderr = &stderr
		if err := cmd.Start(); err != nil {
			t.Fatalf("start: %v", err)
		}
		payload, err := json.Marshal(init)
		if err != nil {
			t.Fatalf("marshal init: %v", err)
		}
		if _, err := stdin.Write(append(payload, '\n')); err != nil {
			t.Fatalf("write init: %v", err)
		}
		line, readErr := bufio.NewReader(stdout).ReadString('\n')
		_ = stdin.Close()
		_ = cmd.Wait()
		if readErr != nil {
			t.Fatalf("read: %v (stderr %s)", readErr, stderr.String())
		}
		var message map[string]any
		if err := json.Unmarshal([]byte(line), &message); err != nil {
			t.Fatalf("decode %q: %v", line, err)
		}
		return message
	}

	script := `export const meta = { name: "proto" };
export async function run(args) { return {}; }
`
	unknown := run(map[string]any{
		"type":            "init",
		"protocol":        "hive-playbook/999",
		"script":          script,
		"run_id":          "proto",
		"default_timeout": 60.0,
	})
	if unknown["type"] != "fatal" {
		t.Fatalf("unknown protocol -> %v, want fatal", unknown["type"])
	}
	wire, _ := unknown["error"].(map[string]any)
	if wire["kind"] != "ProtocolVersionError" {
		t.Fatalf("error = %#v, want ProtocolVersionError", unknown["error"])
	}

	absent := run(map[string]any{
		"type":            "init",
		"script":          script,
		"run_id":          "proto",
		"default_timeout": 60.0,
	})
	if absent["type"] != "loaded" {
		t.Fatalf("absent protocol -> %v, want loaded (v1 default)", absent["type"])
	}
}

func TestNodeVersionErrorMapsToUnsupported(t *testing.T) {
	requireNodeBridge(t)
	fake := `process.stdin.once("data", () => {
  console.log(JSON.stringify({type: "fatal", error: {
    kind: "NodeVersionError",
    message: "fake version",
    concise: "NodeVersionError: fake version",
    traceback: "",
  }}));
});
`
	_, err := startScriptPlaybook(context.Background(), "ignored", ScriptOptions{RunID: "fake"}, runtimeSpec{
		Language:           "node",
		BootstrapSource:    fake,
		ResolveInterpreter: ResolveNodeInterpreter,
		VersionErrorKind:   "NodeVersionError",
		ChildEnv:           nodeChildEnv,
	})
	if err == nil {
		t.Fatal("startScriptPlaybook accepted a fatal version error")
	}
	if !IsPythonUnavailable(err) {
		t.Fatalf("error = %T %v, want PythonUnavailableError (unsupported)", err, err)
	}
}

func TestNodeBridgeNpmDependency(t *testing.T) {
	requireNodeBridge(t)
	root := t.TempDir()
	pkg := filepath.Join(root, "node_modules", "greeting")
	if err := os.MkdirAll(pkg, 0o755); err != nil {
		t.Fatalf("mkdir: %v", err)
	}
	if err := os.WriteFile(filepath.Join(pkg, "package.json"), []byte(`{"name":"greeting","version":"1.0.0","type":"module","main":"index.js"}`), 0o644); err != nil {
		t.Fatalf("package.json: %v", err)
	}
	if err := os.WriteFile(filepath.Join(pkg, "index.js"), []byte(`export default function greeting(name) { return "hello " + name; }`), 0o644); err != nil {
		t.Fatalf("index.js: %v", err)
	}
	script := `import greeting from "greeting";
export const meta = { name: "node-npm" };
export async function run(args) { return { message: greeting("world") }; }
`
	handle, err := StartNodePlaybook(context.Background(), script, NodeOptions{
		RunID:           "node-npm",
		NodeModulesPath: filepath.Join(root, "node_modules"),
	})
	if err != nil {
		t.Fatalf("StartNodePlaybook: %v", err)
	}
	t.Cleanup(handle.Close)
	out, err := handle.Execute(context.Background(), nil, 1)
	if err != nil {
		t.Fatalf("Execute: %v", err)
	}
	result := bridgeResult(t, out)
	if result["message"] != "hello world" {
		t.Fatalf("result = %#v, want message=hello world", result)
	}
}

func TestNodeEnvSurfaceAndDrift(t *testing.T) {
	ledger := filepath.Join("..", "..", "..", "contracts", "env-vars.json")
	raw, err := os.ReadFile(ledger)
	if err != nil {
		t.Fatalf("read %s: %v", ledger, err)
	}
	var doc struct {
		Variables []struct {
			Name            string `json:"name"`
			AuditMembership string `json:"audit_membership"`
		} `json:"variables"`
	}
	if err := json.Unmarshal(raw, &doc); err != nil {
		t.Fatalf("parse %s: %v", ledger, err)
	}
	found := false
	for _, variable := range doc.Variables {
		if variable.Name != "HIVE_NODE" {
			continue
		}
		found = true
		if variable.AuditMembership != "go_only" {
			t.Fatalf("HIVE_NODE audit_membership = %q, want go_only", variable.AuditMembership)
		}
	}
	if !found {
		t.Fatal("HIVE_NODE is missing from contracts/env-vars.json")
	}

	python, err := exec.LookPath("python3")
	if err != nil {
		t.Skip("python3 unavailable; cannot run the design drift check")
	}
	script := filepath.Join("..", "..", "..", "scripts", "gen_playbook_node_design.py")
	out, err := exec.Command(python, script, "--check").CombinedOutput()
	if err != nil {
		t.Fatalf("generator --check: %v\n%s", err, out)
	}
}
