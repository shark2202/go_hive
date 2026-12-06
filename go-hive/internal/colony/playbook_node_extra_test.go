package colony

import (
	"context"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"sync"
	"testing"
	"time"
)

type nodeNoticeRuntime struct {
	*fakePlaybookRuntime
	mu      sync.Mutex
	notices []map[string]any
}

func (r *nodeNoticeRuntime) NotifyPlaybookComplete(notice map[string]any) {
	r.mu.Lock()
	r.notices = append(r.notices, notice)
	r.mu.Unlock()
}

func (r *nodeNoticeRuntime) firstNotice() map[string]any {
	r.mu.Lock()
	defer r.mu.Unlock()
	if len(r.notices) == 0 {
		return nil
	}
	return r.notices[0]
}

func TestResolveNodeModulesPathOrder(t *testing.T) {
	colonyDir := t.TempDir()
	if got := resolveNodeModulesPath(colonyDir); got != "" {
		t.Fatalf("missing node_modules -> %q, want empty (fail closed)", got)
	}

	playbooksModules := filepath.Join(colonyDir, "playbooks", "node_modules")
	if err := os.MkdirAll(playbooksModules, 0o755); err != nil {
		t.Fatalf("mkdir playbooks node_modules: %v", err)
	}
	if got := resolveNodeModulesPath(colonyDir); got != playbooksModules {
		t.Fatalf("playbooks node_modules -> %q, want %q", got, playbooksModules)
	}

	colonyModules := filepath.Join(colonyDir, "node_modules")
	if err := os.MkdirAll(colonyModules, 0o755); err != nil {
		t.Fatalf("mkdir colony node_modules: %v", err)
	}
	if got := resolveNodeModulesPath(colonyDir); got != colonyModules {
		t.Fatalf("colony node_modules -> %q, want %q (colony wins)", got, colonyModules)
	}
}

func TestNodePlaybookPayloadMatchesPython(t *testing.T) {
	requirePlaybookPython(t)
	requirePlaybookNode(t)
	pythonRuntime := playbookTestRuntime(t, 2)
	nodeRuntime := playbookTestRuntime(t, 2)

	pythonContent, pythonError := RunPlaybook(context.Background(), pythonRuntime, map[string]any{
		"playbook": pythonJobsScript("parity"),
	})
	if pythonError {
		t.Fatalf("Python playbook failed: %s", pythonContent)
	}
	nodeContent, nodeError := RunPlaybook(context.Background(), nodeRuntime, map[string]any{
		"playbook": nodeJobsScript("parity"),
	})
	if nodeError {
		t.Fatalf("Node playbook failed: %s", nodeContent)
	}

	pythonPayload := playbookPayload(t, pythonContent)
	nodePayload := playbookPayload(t, nodeContent)
	requireKeys(t, pythonPayload,
		"status", "run_id", "concurrency", "dispatched", "dead_lettered",
		"result", "log_db", "playbook_name", "playbook_path")
	requireKeys(t, nodePayload,
		"status", "run_id", "concurrency", "dispatched", "dead_lettered",
		"result", "log_db", "playbook_name", "playbook_path")

	for _, key := range []string{"status", "concurrency", "dispatched", "dead_lettered", "result", "playbook_name"} {
		if !reflect.DeepEqual(pythonPayload[key], nodePayload[key]) {
			t.Fatalf("%s: python=%#v node=%#v", key, pythonPayload[key], nodePayload[key])
		}
	}
}

func TestNodePlaybookRecordsRunRow(t *testing.T) {
	requirePlaybookNode(t)
	runtime := playbookTestRuntime(t, 1)
	content, isError := RunPlaybook(context.Background(), runtime, map[string]any{
		"playbook": nodeJobsScript("node-row"),
	})
	if isError {
		t.Fatalf("Node playbook failed: %s", content)
	}
	runs, err := ListPlaybookRuns(filepath.Join(runtime.binding.Dir, "colony.db"), 10)
	if err != nil {
		t.Fatalf("ListPlaybookRuns: %v", err)
	}
	if len(runs) != 1 {
		t.Fatalf("runs = %d, want 1", len(runs))
	}
	row := runs[0]
	if row.Status != "done" {
		t.Fatalf("status = %q, want done", row.Status)
	}
	if row.Name == nil || *row.Name != "node-row" {
		t.Fatalf("name = %v, want node-row", row.Name)
	}
	if row.Dispatched != 1 {
		t.Fatalf("dispatched = %d, want 1", row.Dispatched)
	}
}

func TestNodePlaybookCompleteNotice(t *testing.T) {
	requirePlaybookNode(t)
	t.Setenv("HIVE_PLAYBOOK_FAST_GRACE", "0")
	runtime := &nodeNoticeRuntime{fakePlaybookRuntime: playbookTestRuntime(t, 1)}
	script := `export const meta = { name: "node-notice", concurrency: 1 };
export async function run(args) {
  await new Promise((resolve) => setTimeout(resolve, 150));
  return { ok: true };
}
`
	content, isError := RunPlaybook(context.Background(), runtime, map[string]any{
		"playbook": script,
	})
	if isError {
		t.Fatalf("Node playbook failed: %s", content)
	}
	payload := playbookPayload(t, content)
	if payload["status"] != "started" {
		t.Fatalf("status = %v, want started (grace=0)", payload["status"])
	}

	deadline := time.Now().Add(3 * time.Second)
	for time.Now().Before(deadline) {
		if notice := runtime.firstNotice(); notice != nil {
			if status, _ := notice["status"].(string); status != "done" {
				t.Fatalf("notice status = %v, want done", notice["status"])
			}
			if name, _ := notice["playbook_name"].(string); name != "node-notice" {
				t.Fatalf("notice name = %v, want node-notice", notice["playbook_name"])
			}
			summary, _ := notice["summary"].(string)
			if !strings.Contains(summary, "[PLAYBOOK_COMPLETE]") {
				t.Fatalf("summary = %q, want [PLAYBOOK_COMPLETE]", summary)
			}
			return
		}
		time.Sleep(10 * time.Millisecond)
	}
	t.Fatal("background run did not publish a [PLAYBOOK_COMPLETE] notice")
}

func TestNodePlaybookInlineScriptPersists(t *testing.T) {
	requirePlaybookNode(t)
	runtime := playbookTestRuntime(t, 1)
	content, isError := RunPlaybook(context.Background(), runtime, map[string]any{
		"playbook": nodeJobsScript("inline-node"),
	})
	if isError {
		t.Fatalf("inline Node playbook failed: %s", content)
	}
	payload := playbookPayload(t, content)
	if payload["status"] != "completed" || payload["dispatched"] != float64(1) {
		t.Fatalf("payload = %#v", payload)
	}
	saved := filepath.Join(runtime.binding.Dir, "playbooks", "inline-node.play.js")
	if _, err := os.Stat(saved); err != nil {
		t.Fatalf("inline Node script was not persisted to %s: %v", saved, err)
	}

	content, isError = RunPlaybook(context.Background(), runtime, map[string]any{
		"playbook_name": "inline-node",
	})
	if isError {
		t.Fatalf("saved Node playbook failed: %s", content)
	}
	resumed := playbookPayload(t, content)
	if resumed["status"] != "completed" || resumed["dispatched"] != float64(0) {
		t.Fatalf("resume payload = %#v, want completed/0", resumed)
	}
}
