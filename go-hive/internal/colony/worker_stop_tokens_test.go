package colony

// Regression: a worker terminated by stop or forced-stop must carry the live
// loop token total into its terminal WorkerResult, exactly like the completed
// path does. Before this, both stop paths synthesised a result without
// TokensUsed, so result.json and the HTTP worker views reported 0 tokens for
// a worker that had already spent tokens in the loop.

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
)

func attachWorkerLoopTokens(t *testing.T, worker *Worker, inputTokens, outputTokens int) {
	t.Helper()
	loop := agentloop.NewAgentLoop(agentloop.LoopConfig{}, nil)
	loop.AddSessionTokens(inputTokens, outputTokens)
	worker.SetAgentLoop(loop)
}

// Parity: core/framework/host/worker.py::WorkerResult.tokens_used
// Parity: core/framework/agent_loop/types.py::AgentResult.tokens_used
func TestFinishWorkerStoppedCarriesLoopTokens(t *testing.T) {
	runtime := newStopTestColony(t, nil, time.Second)
	worker := NewWorker("worker_stopped_tokens", "task", runtime.streamID)
	worker.SetStatus(WorkerRunning)
	worker.MarkStarted(time.Now())
	attachWorkerLoopTokens(t, worker, 1000, 234)

	runtime.finishWorkerStopped(worker, "Worker was cancelled before completion.")

	result := worker.Result()
	if result.Status != WorkerStopped {
		t.Fatalf("stopped worker status = %s, want stopped", result.Status)
	}
	if result.TokensUsed != 1234 {
		t.Fatalf("stopped worker TokensUsed = %d, want the loop total 1234", result.TokensUsed)
	}

	raw, err := os.ReadFile(filepath.Join(runtime.workerStorage(worker.ID), workerResultFile))
	if err != nil {
		t.Fatalf("read result.json: %v", err)
	}
	var snapshot struct {
		TokensUsed int `json:"tokens_used"`
	}
	if err := json.Unmarshal(raw, &snapshot); err != nil {
		t.Fatalf("decode result.json: %v", err)
	}
	if snapshot.TokensUsed != 1234 {
		t.Fatalf("result.json tokens_used = %d, want 1234", snapshot.TokensUsed)
	}
}

// Parity: core/framework/host/worker.py::Worker.stop (timeout branch)
// Parity: core/framework/host/worker.py::WorkerResult.tokens_used
func TestForceStopWorkerCarriesLoopTokens(t *testing.T) {
	runtime := newStopTestColony(t, nil, 20*time.Millisecond)
	worker, _ := registerStopWorker(runtime, "worker_force_stop_tokens", "")
	attachWorkerLoopTokens(t, worker, 4000, 321)

	summary, err := runtime.StopWorkers(false)
	if err != nil {
		t.Fatalf("StopWorkers: %v", err)
	}
	timedOut, _ := summary["timed_out"].([]string)
	if len(timedOut) != 1 || timedOut[0] != worker.ID {
		t.Fatalf("timed_out = %v, want [%s]", summary["timed_out"], worker.ID)
	}
	if status := worker.Status(); status != WorkerStopped {
		t.Fatalf("force-stopped worker status = %s, want stopped", status)
	}
	if result := worker.Result(); result.TokensUsed != 4321 {
		t.Fatalf("force-stopped worker TokensUsed = %d, want the loop total 4321", result.TokensUsed)
	}
}

// Regression: the overseer's own exit synthesized an empty WorkerResult, so a
// colony stop reported 0 tokens for an overseer that had already run turns —
// even though runOverseer attaches the live AgentLoop to the worker. The stop
// result (and the result.json it persists) must carry the loop total.
//
// Parity: core/framework/host/colony_runtime.py::ColonyRuntime.start_overseer
// Parity: core/framework/host/worker.py::WorkerResult.tokens_used
func TestOverseerStopCarriesLoopTokens(t *testing.T) {
	runtime := newOverseerLoopProfileRuntime(t)
	loop := waitOverseerLoop(t, runtime)
	overseer := runtime.Overseer()
	if overseer == nil {
		t.Fatal("overseer was never registered on the runtime")
	}
	loop.AddSessionTokens(1000, 234)

	runtime.Stop()

	if status := overseer.Status(); status != WorkerStopped {
		t.Fatalf("overseer status after Stop = %s, want stopped", status)
	}
	result := overseer.Result()
	if result.Error != nil {
		// forceStopWorker already carried telemetry; this test must pin the
		// overseer's own exit path (clean cancellation, no force marker).
		t.Fatalf("overseer was force-stopped instead of exiting on cancel: %s", *result.Error)
	}
	if result.TokensUsed != 1234 {
		t.Fatalf("overseer stop TokensUsed = %d, want the loop total 1234", result.TokensUsed)
	}

	raw, err := os.ReadFile(filepath.Join(runtime.workerStorage(overseer.ID), workerResultFile))
	if err != nil {
		t.Fatalf("read overseer result.json: %v", err)
	}
	var snapshot struct {
		TokensUsed *int `json:"tokens_used"`
	}
	if err := json.Unmarshal(raw, &snapshot); err != nil {
		t.Fatalf("decode overseer result.json: %v", err)
	}
	if snapshot.TokensUsed == nil {
		t.Fatalf("overseer result.json tokens_used is null, want 1234: %s", raw)
	}
	if *snapshot.TokensUsed != 1234 {
		t.Fatalf("overseer result.json tokens_used = %d, want 1234", *snapshot.TokensUsed)
	}
}
