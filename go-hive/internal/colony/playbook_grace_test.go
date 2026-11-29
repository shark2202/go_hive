package colony

import (
	"context"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
)

// Evidence for HIVE_PLAYBOOK_FAST_GRACE and the [PLAYBOOK_COMPLETE] notice.
// Upstream has no test for the grace window; these drive the production
// run_playbook path (real Python bridge) and the bus notification.

// playbookAsyncWaitBound bounds one background synchronization step. After the
// test releases the fixture, the fake runtime finishes in milliseconds, so
// this is orders of magnitude of slack; it stays below the bridge's
// DefaultStallTimeout and go test's package timeout, so a wedged run fails as
// a test failure instead of hanging the suite.
const playbookAsyncWaitBound = 2 * time.Minute

// playbookFixture is the file handshake between a test and the playbook's
// run(): run() writes started, then blocks until the test writes release, and
// writes finished just before returning. The test writes release only after
// RunPlaybook has returned, so a "started" acknowledgement provably comes back
// while the run is still in flight — no wall-clock threshold needed.
type playbookFixture struct {
	started  string
	release  string
	finished string
}

// gatedPythonPlaybook is the async fixture the grace-window tests share. Its
// own bound keeps a regression that awaits the run (instead of acknowledging
// it) a loud test failure rather than a deadlocked test binary.
func gatedPythonPlaybook(name, controlDir string) (string, playbookFixture) {
	fixture := playbookFixture{
		started:  filepath.Join(controlDir, name+".started"),
		release:  filepath.Join(controlDir, name+".release"),
		finished: filepath.Join(controlDir, name+".finished"),
	}
	script := strings.Join([]string{
		"import asyncio",
		"import pathlib",
		"import time",
		`meta = {"name": "` + name + `", "description": "slow converge", "concurrency": 2}`,
		"",
		"STARTED = pathlib.Path(" + strconv.Quote(fixture.started) + ")",
		"RELEASE = pathlib.Path(" + strconv.Quote(fixture.release) + ")",
		"FINISHED = pathlib.Path(" + strconv.Quote(fixture.finished) + ")",
		"",
		"async def run(args):",
		"    STARTED.write_text('started')",
		"    deadline = time.monotonic() + 90.0",
		"    while not RELEASE.exists():",
		"        if time.monotonic() > deadline:",
		"            raise TimeoutError('the fixture was never released; was run_playbook awaited with grace=0?')",
		"        await asyncio.sleep(0.01)",
		"    await converge(",
		`        pending=lambda: tracker_query("SELECT id, name FROM jobs WHERE done=0"),`,
		"        dispatch=lambda row, i: worker(",
		`            task=f"Process job {row['name']} (id {row['id']})",`,
		`            goal=f"Processing {row['name']}"),`,
		"        max_rounds=1)",
		`    result = {"remaining": tracker_count("SELECT id FROM jobs WHERE done=0")}`,
		"    FINISHED.write_text('finished')",
		"    return result",
	}, "\n") + "\n"
	return script, fixture
}

func newPlaybookFixture(t *testing.T, name string) (string, playbookFixture) {
	t.Helper()
	script, fixture := gatedPythonPlaybook(name, t.TempDir())
	// A failed assertion must never leave the interpreter parked on RELEASE;
	// t.Cleanup runs before t.TempDir removes the control directory.
	t.Cleanup(func() { _ = os.WriteFile(fixture.release, []byte("release"), 0o644) })
	return script, fixture
}

// playbookRunIsRegistered reports whether the in-process registry still holds
// runID. It is the slow-writer/hang discriminator: a registered run is still
// making (or able to make) progress; a run that unregistered without its
// marker or row is a real failure, not something more waiting can fix.
func playbookRunIsRegistered(runID string) bool {
	for _, row := range runningPlaybookRows("", time.Now()) {
		if row["run_id"] == runID {
			return true
		}
	}
	return false
}

// waitForPlaybookFile waits for one fixture marker with the package's
// eventually discipline. A registered run is a slow async writer and keeps the
// wait alive; a run that leaves the registry without writing the marker is a
// real failure, reported without waiting out the bound.
func waitForPlaybookFile(t *testing.T, path, runID, label string, bound time.Duration) {
	t.Helper()
	eventually(t, bound, func() bool {
		if _, err := os.Stat(path); err == nil {
			return true
		}
		return !playbookRunIsRegistered(runID)
	})
	if _, err := os.Stat(path); err == nil {
		return
	}
	if !playbookRunIsRegistered(runID) {
		t.Fatalf("background run %s exited without writing its %s marker: the run failed before completing (a real failure, not a slow writer)", runID, label)
	}
	t.Fatalf("background run %s is still registered after %s without writing its %s marker: treat that as a real hang, not a slow async writer", runID, bound, label)
}

// waitForPlaybookRunFinished waits for the background finisher to record runID
// and return. It waits for the run to leave the in-process registry BEFORE
// reading colony.db, so the test never contends with the finisher's only
// insert attempt (a lost insert would leave a finished run permanently
// unrecorded). A run still registered at the bound is a slow writer; an
// unregistered run with no row lost its write and is a real failure.
func waitForPlaybookRunFinished(t *testing.T, dbPath, runID string, bound time.Duration) PlaybookRun {
	t.Helper()
	if !eventually(t, bound, func() bool { return !playbookRunIsRegistered(runID) }) {
		t.Fatalf("background run %s is still registered after %s: the finisher never completed (slow writer or hang)", runID, bound)
	}
	runs, err := ListPlaybookRuns(dbPath, 10)
	if err != nil {
		t.Fatalf("read playbook_runs after run %s finished: %v", runID, err)
	}
	for _, run := range runs {
		if run.RunID == runID {
			return run
		}
	}
	t.Fatalf("background finisher for %s returned without recording a playbook_runs row (the DB write was lost)", runID)
	return PlaybookRun{}
}

// Parity: framework/tools/playbook_tools.py::_fast_result_grace
func TestPlaybookFastGraceZeroReturnsStartedAndRecordsInBackground(t *testing.T) {
	requirePlaybookPython(t)
	t.Setenv("HIVE_PLAYBOOK_FAST_GRACE", "0")
	runtime := playbookTestRuntime(t, 2)
	script, fixture := newPlaybookFixture(t, "slow-jobs")

	content, isError := RunPlaybook(context.Background(), runtime, map[string]any{
		"playbook": script,
	})
	if isError {
		t.Fatalf("started payload reported an error: %s", content)
	}
	payload := playbookPayload(t, content)
	if payload["status"] != "started" {
		t.Fatalf("status = %v, want started (grace 0 is pure async)", payload["status"])
	}
	runID, _ := payload["run_id"].(string)
	if runID == "" || payload["playbook_name"] != "slow-jobs" {
		t.Fatalf("payload = %#v", payload)
	}
	if payload["log_db"] != filepath.Join(runtime.binding.Dir, "colony.db") {
		t.Fatalf("log_db = %v, want the colony.db path", payload["log_db"])
	}

	// Non-await proof, without a wall-clock threshold: run() cannot leave its
	// release loop until this test writes fixture.release, and that write
	// happens only after STARTED exists and FINISHED is still absent. So
	// RunPlaybook returned while the background run was provably in flight.
	waitForPlaybookFile(t, fixture.started, runID, "started", playbookAsyncWaitBound)
	if !playbookRunIsRegistered(runID) {
		t.Fatalf("run %s already left the registry when its started marker appeared", runID)
	}
	if _, err := os.Stat(fixture.finished); !os.IsNotExist(err) {
		t.Fatalf("background run finished before the test released it: grace=0 awaited the run (stat err=%v)", err)
	}
	if err := os.WriteFile(fixture.release, []byte("release"), 0o644); err != nil {
		t.Fatalf("release fixture: %v", err)
	}

	waitForPlaybookFile(t, fixture.finished, runID, "finished", playbookAsyncWaitBound)
	run := waitForPlaybookRunFinished(t, filepath.Join(runtime.binding.Dir, "colony.db"), runID, playbookAsyncWaitBound)
	if run.Status != "done" || run.Dispatched != 2 {
		t.Fatalf("background run = %#v, want done with 2 dispatches", run)
	}
	runtime.mu.Lock()
	spawned := len(runtime.spawned)
	runtime.mu.Unlock()
	if spawned != 2 {
		t.Fatalf("runtime spawned %d workers, want 2", spawned)
	}
}

// Parity: framework/tools/playbook_tools.py::_fast_result_grace
func TestPlaybookDefaultGraceWaitsOutShortRuns(t *testing.T) {
	requirePlaybookPython(t)
	// Default grace (1.5s) with a run that finishes well inside it: the queen
	// gets the real outcome, not "started".
	t.Setenv("HIVE_PLAYBOOK_FAST_GRACE", "1.5")
	runtime := playbookTestRuntime(t, 2)
	content, isError := RunPlaybook(context.Background(), runtime, map[string]any{
		"playbook": pythonJobsScript("fast-jobs"),
	})
	if isError {
		t.Fatalf("fast playbook failed: %s", content)
	}
	payload := playbookPayload(t, content)
	if payload["status"] != "completed" {
		t.Fatalf("status = %v, want completed inside the grace window", payload["status"])
	}
}

// Parity: framework/tools/playbook_tools.py::_notify_complete (the notice data
// and its rendered [PLAYBOOK_COMPLETE] text).
func TestNotifyPlaybookCompletePublishesOnTheColonyBus(t *testing.T) {
	bus := eventbus.NewEventBus()
	runtime := NewColonyRuntime(RuntimeOptions{
		AgentSpec:   testAgentSpec(),
		StoragePath: t.TempDir(),
		StreamID:    "colony_notify",
		EventBus:    bus,
	})
	var received *eventbus.AgentEvent
	subscriptionID, err := runtime.SubscribeToEvents([]eventbus.EventType{eventbus.EventSubagentReport}, func(event *eventbus.AgentEvent) {
		received = event
	})
	if err != nil {
		t.Fatalf("subscribe: %v", err)
	}
	defer runtime.Unsubscribe(subscriptionID)

	notice := playbookCompleteNoticeFields("pb_123", "slow-jobs", "done", "/tmp/colony.db", "", "hint text", `{"remaining": 0}`, 3, 1, []string{"phase: work", "round 1: 3 dispatched, 3 ok, 0 failed"})
	runtime.NotifyPlaybookComplete(notice)
	if received == nil {
		t.Fatal("no completion event published")
	}
	if received.Data["worker_id"] != "playbook:pb_123" {
		t.Fatalf("worker_id = %v", received.Data["worker_id"])
	}
	if received.Data["playbook_run_id"] != "pb_123" || received.Data["playbook_name"] != "slow-jobs" {
		t.Fatalf("event data = %#v", received.Data)
	}
	want := "[PLAYBOOK_COMPLETE]\n" +
		"<run_id>pb_123</run_id>\n" +
		"<status>done</status>\n" +
		"<log_db>/tmp/colony.db</log_db>\n" +
		"<dispatched>3</dispatched>\n" +
		"<dead_lettered>1</dead_lettered>\n" +
		"<result>{\"remaining\": 0}</result>\n" +
		"<hint>hint text</hint>\n" +
		"<log_tail>\nphase: work\nround 1: 3 dispatched, 3 ok, 0 failed\n</log_tail>"
	if got := received.Data["summary"]; got != want {
		t.Fatalf("summary = %q\nwant    = %q", got, want)
	}
	if remaining := runtime.BatchRemaining("", "playbook:pb_123"); remaining != 0 {
		t.Fatalf("batch remaining = %d", remaining)
	}
}

// Parity: framework/tools/playbook_tools.py::_notify_complete (error branch)
func TestPlaybookCompleteNoticeErrorBranchIsUpstreamShaped(t *testing.T) {
	notice := playbookCompleteNoticeForError("pb_err", "jobs", "/tmp/colony.db", "KeyError: 0 (playbook line 16)")
	want := "[PLAYBOOK_COMPLETE]\n" +
		"<run_id>pb_err</run_id>\n" +
		"<status>error</status>\n" +
		"<log_db>/tmp/colony.db</log_db>\n" +
		"<error>KeyError: 0 (playbook line 16)</error>"
	if got := notice["summary"]; got != want {
		t.Fatalf("summary = %q\nwant    = %q", got, want)
	}
	if _, present := notice["dispatched"]; present {
		t.Fatalf("error notice must not carry dispatched: %#v", notice)
	}
}
