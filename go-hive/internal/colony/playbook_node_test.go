package colony

import (
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/playbook"
)

func requirePlaybookNode(t *testing.T) {
	t.Helper()
	if _, err := playbook.ResolveNodeInterpreter(); err != nil {
		t.Skipf("Node interpreter unavailable: %v", err)
	}
}

func requirePlaybookNodeTypeScript(t *testing.T) {
	t.Helper()
	interpreter, err := playbook.ResolveNodeInterpreter()
	if err != nil {
		t.Skipf("Node interpreter unavailable: %v", err)
	}
	out, err := exec.Command(interpreter, "--version").Output()
	if err != nil {
		t.Skipf("node --version: %v", err)
	}
	version := strings.TrimPrefix(strings.TrimSpace(string(out)), "v")
	parts := strings.SplitN(version, ".", 3)
	if len(parts) < 2 {
		t.Skipf("unparseable Node version %q", version)
	}
	major, majorErr := strconv.Atoi(parts[0])
	minor, minorErr := strconv.Atoi(parts[1])
	if majorErr != nil || minorErr != nil || major < 22 || (major == 22 && minor < 6) {
		t.Skipf("TypeScript needs Node 22.6+, got %s", version)
	}
}

func nodeJobsScript(name string) string {
	return strings.Join([]string{
		`export const meta = { name: "` + name + `", description: "one worker per pending job", concurrency: 2 };`,
		"",
		"export async function run(args) {",
		"  await converge({",
		`    pending: async () => await tracker_query("SELECT id, name FROM jobs WHERE done=0"),`,
		"    dispatch: async (row) => await worker({",
		"      task: `Process job ${row.name} (id ${row.id})`,",
		"      data: { id: row.id, name: row.name },",
		"      goal: `Processing ${row.name}`,",
		"    }),",
		"    max_rounds: 1,",
		"  });",
		`  const remaining = await tracker_count("SELECT id FROM jobs WHERE done=0");`,
		"  log(`remaining=${remaining}`);",
		"  return { remaining };",
		"}",
	}, "\n") + "\n"
}

func writeNodeScript(t *testing.T, dir, name, script string) string {
	t.Helper()
	path := filepath.Join(dir, name)
	if err := os.WriteFile(path, []byte(script), 0o644); err != nil {
		t.Fatalf("write %s: %v", path, err)
	}
	return path
}

func TestRunPlaybookNodeScriptConverges(t *testing.T) {
	requirePlaybookNode(t)
	runtime := playbookTestRuntime(t, 2)
	path := writeNodeScript(t, t.TempDir(), "jobs.play.js", nodeJobsScript("node-jobs"))
	content, isError := RunPlaybook(context.Background(), runtime, map[string]any{
		"playbook_path": path,
	})
	if isError {
		t.Fatalf("Node playbook failed: %s", content)
	}
	payload := playbookPayload(t, content)
	if payload["status"] != "completed" {
		t.Fatalf("status = %v, want completed", payload["status"])
	}
	if payload["dispatched"] != float64(2) {
		t.Fatalf("dispatched = %v, want 2", payload["dispatched"])
	}
	if payload["dead_lettered"] != float64(0) {
		t.Fatalf("dead_lettered = %v, want 0", payload["dead_lettered"])
	}
	if len(runtime.spawned) != 2 {
		t.Fatalf("spawned = %d, want 2", len(runtime.spawned))
	}
	if !strings.Contains(runtime.spawned[0].Task, "Process job job-") {
		t.Fatalf("task = %q, want the rendered template", runtime.spawned[0].Task)
	}
}

func TestRunPlaybookSavedNodeNameResumes(t *testing.T) {
	requirePlaybookNode(t)
	runtime := playbookTestRuntime(t, 2)
	playbooksDir := filepath.Join(runtime.binding.Dir, "playbooks")
	writeNodeScript(t, playbooksDir, "node-resume.play.js", nodeJobsScript("node-resume"))

	content, isError := RunPlaybook(context.Background(), runtime, map[string]any{
		"playbook_name": "node-resume",
	})
	if isError {
		t.Fatalf("first Node run failed: %s", content)
	}
	first := playbookPayload(t, content)
	if first["status"] != "completed" || first["dispatched"] != float64(2) {
		t.Fatalf("first payload = %#v", first)
	}

	content, isError = RunPlaybook(context.Background(), runtime, map[string]any{
		"playbook_name": "node-resume",
	})
	if isError {
		t.Fatalf("resume Node run failed: %s", content)
	}
	resumed := playbookPayload(t, content)
	if resumed["status"] != "completed" {
		t.Fatalf("resume status = %v, want completed", resumed["status"])
	}
	if resumed["dispatched"] != float64(0) {
		t.Fatalf("resume dispatched = %v, want 0 (already done)", resumed["dispatched"])
	}
}

func TestRunPlaybookNodeWithoutInterpreterIsUnsupported(t *testing.T) {
	t.Setenv("PATH", "")
	t.Setenv("HIVE_NODE", "")
	runtime := playbookTestRuntime(t, 1)
	path := writeNodeScript(t, t.TempDir(), "jobs.play.js", nodeJobsScript("node-unsupported"))
	content, isError := RunPlaybook(context.Background(), runtime, map[string]any{
		"playbook_path": path,
	})
	if !isError {
		t.Fatalf("Node playbook without an interpreter reported success: %s", content)
	}
	payload := playbookPayload(t, content)
	if payload["status"] != "unsupported" {
		t.Fatalf("status = %v, want unsupported", payload["status"])
	}
	if payload["dispatched"] != float64(0) {
		t.Fatalf("dispatched = %v, want 0", payload["dispatched"])
	}
	message, _ := payload["error"].(string)
	if !strings.Contains(message, "Node") || !strings.Contains(message, "HIVE_NODE") {
		t.Fatalf("error = %q, want the Node lookup detail", message)
	}
	if len(runtime.spawned) != 0 {
		t.Fatal("missing-interpreter run dispatched workers")
	}
}

func TestRunPlaybookNodeTypeScriptPath(t *testing.T) {
	requirePlaybookNodeTypeScript(t)
	runtime := playbookTestRuntime(t, 1)
	script := strings.Join([]string{
		`export const meta: { name: string; description: string; concurrency: number } = {`,
		`  name: "ts-jobs",`,
		`  description: "typescript playbook",`,
		`  concurrency: 2,`,
		`};`,
		"",
		`export async function run(args: unknown): Promise<{ remaining: number }> {`,
		"  await converge({",
		`    pending: async () => await tracker_query("SELECT id, name FROM jobs WHERE done=0"),`,
		"    dispatch: async (row: any) => await worker({",
		"      task: `Process job ${row.name} (id ${row.id})`,",
		"      data: { id: row.id, name: row.name },",
		"    }),",
		"    max_rounds: 1,",
		"  });",
		`  return { remaining: await tracker_count("SELECT id FROM jobs WHERE done=0") };`,
		"}",
	}, "\n") + "\n"
	path := writeNodeScript(t, t.TempDir(), "jobs.play.ts", script)
	content, isError := RunPlaybook(context.Background(), runtime, map[string]any{
		"playbook_path": path,
	})
	if isError {
		t.Fatalf("TypeScript playbook failed: %s", content)
	}
	payload := playbookPayload(t, content)
	if payload["status"] != "completed" || payload["dispatched"] != float64(1) {
		t.Fatalf("payload = %#v", payload)
	}
}

func TestRunPlaybookNodeLoadErrorDoesNotDispatch(t *testing.T) {
	requirePlaybookNode(t)
	runtime := playbookTestRuntime(t, 1)
	path := writeNodeScript(t, t.TempDir(), "broken.play.js", "export async function run(args) { return {}; }\n")
	content, isError := RunPlaybook(context.Background(), runtime, map[string]any{
		"playbook_path": path,
	})
	if !isError {
		t.Fatalf("load failure reported success: %s", content)
	}
	payload := playbookPayload(t, content)
	if payload["status"] != "failed" {
		t.Fatalf("status = %v, want failed", payload["status"])
	}
	if !strings.Contains(stringValue(payload["error"]), "playbook did not start") {
		t.Fatalf("error = %v, want the did-not-start payload", payload["error"])
	}
	if len(runtime.spawned) != 0 {
		t.Fatal("load failure dispatched workers")
	}
}
