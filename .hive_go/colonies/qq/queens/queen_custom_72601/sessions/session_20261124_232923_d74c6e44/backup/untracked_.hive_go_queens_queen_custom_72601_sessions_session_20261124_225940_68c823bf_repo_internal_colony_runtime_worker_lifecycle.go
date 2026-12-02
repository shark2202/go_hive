package colony

// Worker lifecycle and terminal-report helpers: the worker run entry point
// and every finish path it can end on. Split out of runtime.go to keep the
// runtime file under its size budget; the bodies are unchanged.

import (
	"context"
	"fmt"

	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
)

func (r *ColonyRuntime) finishWorkerStopped(worker *Worker, summary string) {
	// A report that landed just before cancellation is more informative than
	// the stop marker — preserve it instead of masking a delivered result.
	if worker.ExplicitReport() != nil {
		worker.finishOnce(WorkerCompleted, r.workerTerminalResult(worker, map[string]any{}, nil), func() {
			r.publishReport(worker, summary)
		})
		return
	}
	errorText := summary
	// A21: a stopped worker reports the live tool-call/budget telemetry
	// upstream's CancelledError branch fills from the loop. Without it a
	// worker stopped mid-run looked like it never called a tool.
	result := WorkerResult{
		Output:        map[string]any{},
		Error:         &errorText,
		ToolCallsUsed: worker.LoopToolCallsUsed(),
		BudgetLimited: worker.LoopBudgetLimited(),
	}
	worker.finishOnce(WorkerStopped, result, func() {
		r.publishStopped(worker, summary)
	})
}

// StopWorker stops one live or queued worker. Running workers unwind through
// their own context; queued workers wake from the admission gate and publish a
// stopped report. Returns false when the worker is unknown or already terminal.
// Parity: framework/host/colony_runtime.py::ColonyRuntime.stop_worker
func (r *ColonyRuntime) StopWorker(id string) bool {
	worker := r.GetWorker(id)
	if worker == nil {
		return false
	}
	cancel, active := worker.requestStop()
	if !active {
		return false
	}
	if cancel != nil {
		cancel()
	}
	return true
}

func (r *ColonyRuntime) runWorker(ctx context.Context, worker *Worker) {
	if err := ctx.Err(); err != nil {
		r.finishWorkerStopped(worker, "Worker was stopped before it started.")
		return
	}
	// Parity: framework/host/worker.py::Worker.run (browser-profile
	// pre-flight). A worker bound to a specific Chrome profile whose
	// extension is not connected fails before its first model call. "default"
	// and unbound workers are untouched, and an unreachable probe is unknown
	// (proceed), never a false failure.
	if unavailable, errorText, summary := r.workerBrowserProfileUnavailable(worker); unavailable {
		r.finishWorkerBrowserUnavailable(worker, errorText, summary)
		return
	}

	spec := r.specForWorker(worker)
	if worker.Context == nil {
		worker.Context = r.buildWorkerContext(worker, spec, r.workerToolDefs(), r.workerStorage(worker.ID), nil)
	}
	// The worker's transcript is persisted before the first LLM call, so a
	// worker stopped mid-run can be resumed from exactly where it stopped.
	// A fresh worker owns an empty store: stray parts from a previous process
	// that reused this id must not leak into its conversation.
	conv := worker.conversation
	if conv == nil {
		store := r.workerConversationStore(worker.ID)
		_ = store.Destroy()
		conv = agentloop.NewNodeConversationWithOptions(agentloop.ConversationOptions{
			SystemPrompt: r.workerSystemPrompt(worker, spec),
			Store:        store,
		})
		if worker.Task != "" {
			_, _ = conv.AddUserMessage(worker.Task, agentloop.UserMessageOptions{})
		} else {
			_, _ = conv.AddUserMessage("Hello", agentloop.UserMessageOptions{})
		}
	}
	worker.conversation = conv

	cfg := worker.loopConfig
	if cfg == nil {
		built, err := BuildWorkerLoopConfig(worker.loopOverrides)
		if err != nil {
			errorText := err.Error()
			worker.finishOnce(WorkerFailed, WorkerResult{Error: &errorText, Output: map[string]any{}}, func() {
				r.publishFailed(worker, errorText)
			})
			return
		}
		cfg = &built
	}
	tools := r.workerTools(worker)
	// A23: a resume may carry an explicit tool scope (upstream run_worker's
	// tools_override — the queen's current scope at resume time). It replaces
	// the live surface for this run; report_to_parent is the worker's terminal
	// channel and is re-added, and escalate stays off every colony worker.
	if scope := worker.resumeToolScope(); len(scope) > 0 {
		tools = appendMissingToolDefs(scope, agentloop.BuildReportToParentTool(r.reportSchemaFor(worker)))
		tools = withoutTool(tools, agentloop.EscalateToolName)
	}
	loop, stopHub := r.newWorkerAgentLoop(worker, *cfg, tools)
	defer stopHub()
	// The deterministic doom-loop detection is published as
	// node_tool_doom_loop at the threshold that also raises the escalation, so
	// the session event log and a watching SSE client see the repetition.
	loop.DoomLoopSink = r.workerDoomLoopSink(worker)
	loop.NodeStalledSink = r.workerNodeStalledSink(worker)
	// A goal that declares criteria but whose spec carries no compiled
	// criteria paragraph still gets a judge: the criteria come from the goal.
	judgeSpec := worker.Context.AgentSpec
	if !agentloop.HasSuccessCriteria(judgeSpec) {
		if goalCriteria := agentloop.GoalCriteriaText(r.goal); goalCriteria != nil {
			judgeSpec.SuccessCriteria = goalCriteria
		}
	}
	loop.ConfigureJudge(judgeSpec, r.workerCompleter(), r.judgeEventWriter())
	// The judge's RETRY/ESCALATE verdict is the in-band miss the improvement
	// loop consumes; record it as soon as the loop normalizes it.
	loop.OnJudgeVerdict = func(verdict agentloop.JudgeVerdict, iteration int) {
		r.recordJudgeImprovementSignal(worker, verdict, iteration)
	}
	worker.SetAgentLoop(loop)
	// A23: resume guidance enters as client input, exactly where upstream's
	// resume_worker inject_event leaves it: queued for the first resumed
	// iteration, not appended to the saved transcript.
	if guidance := worker.takeResumeGuidance(); guidance != "" {
		loop.InjectEvent(guidance, true, nil)
	}
	r.ApplyAdaptiveBudget(worker)

	// Publish the worker's live turn progress on the colony bus. The session
	// bridge re-stamps text/tool/token events onto the session stream with
	// relayed_from=<worker id>, so the worker is visible while it runs.
	previousObserver := worker.Context.Observer
	if r.bus != nil {
		executionID := worker.Context.ExecutionID
		if executionID == "" {
			executionID = worker.ID
		}
		worker.Context.Observer = newWorkerEmitter(r.bus, worker.StreamID, executionID)
	}

	turn, err := loop.ExecuteTurn(ctx, worker.Context, conv, tools)
	worker.Context.Observer = previousObserver

	if err != nil {
		if ctx.Err() != nil {
			r.finishWorkerStopped(worker, "Worker was cancelled before completion.")
			return
		}
		errorText := err.Error()
		worker.finishOnce(WorkerFailed, r.workerTerminalResult(worker, map[string]any{}, &errorText), func() {
			r.publishFailed(worker, errorText)
		})
		return
	}

	// Execute the goal's weighted success criteria against the worker's final
	// output and turn misses into improvement signals. No declared criteria
	// means no evaluation and no signal (nil is "nothing to execute").
	evaluation := r.evaluateWorkerGoal(ctx, worker, loop, turn)
	worker.SetGoalEvaluation(evaluation)
	r.recordGoalImprovementSignals(worker, evaluation)

	output := map[string]any{"text": turn.FinalText}
	if evaluation != nil {
		output["goal_evaluation"] = evaluation.Map()
	}
	// Parity: framework/host/worker.py::Worker._build_result. A worker that
	// ran the loop to a clean exit without ever calling report_to_parent gets
	// a synthesised `partial` report (data.no_explicit_report=true) instead of
	// a success, so the queen never reads a silent no-op as an accepted task.
	if worker.ExplicitReport() == nil {
		r.finishWorkerWithoutReport(worker, output)
		return
	}
	worker.finishOnce(WorkerCompleted, r.workerTerminalResult(worker, output, nil), func() {
		r.publishReport(worker, turn.FinalText)
	})
}

// finishWorkerWithoutReport mirrors Worker._build_result's clean-exit
// backstop: no explicit report + a successful turn-loop synthesises a
// `partial` report carrying the Python summary and data.no_explicit_report.
// The worker's runtime status stays COMPLETED — it terminated cleanly; the
// REPORT is what says partial.
//
// Parity: framework/host/worker.py::Worker._build_result (outcome 2)
func (r *ColonyRuntime) finishWorkerWithoutReport(worker *Worker, output map[string]any) {
	data := make(map[string]any, len(output)+1)
	for key, value := range output {
		data[key] = value
	}
	data["no_explicit_report"] = true
	summary := fmt.Sprintf(
		"Worker terminated without calling report_to_parent. Task: '%s'. "+
			"Iteration / grace budget exhausted, or the agent yielded an empty turn.",
		truncateTaskForReport(worker.Task),
	)
	result := r.workerTerminalResult(worker, output, nil)
	result.Summary = summary
	result.Data = data
	result.ReportStatus = "partial"
	worker.finishOnce(WorkerCompleted, result, func() {
		r.publishSynthesizedPartial(worker, summary, data)
	})
}

// finishWorkerBrowserUnavailable fails a worker at the browser-profile
// pre-flight: status FAILED, no lifecycle executed, one failed report with
// upstream's "Not attempted" summary.
//
// Parity: framework/host/worker.py::Worker.run (browser-profile pre-flight)
func (r *ColonyRuntime) finishWorkerBrowserUnavailable(worker *Worker, errorText, summary string) {
	result := r.workerTerminalResult(worker, map[string]any{}, &errorText)
	result.Summary = summary
	result.ReportStatus = "failed"
	worker.finishOnce(WorkerFailed, result, func() {
		r.publishBrowserPreflightFailure(worker, errorText, summary)
	})
}

// truncateTaskForReport mirrors Python's task[:80] slice (code points, not
// bytes).
func truncateTaskForReport(task string) string {
	runes := []rune(task)
	if len(runes) <= 80 {
		return task
	}
	return string(runes[:80])
}

// Parity: framework/host/worker.py::Worker._build_result (telemetry)
func (r *ColonyRuntime) workerTerminalResult(worker *Worker, output map[string]any, errorText *string) WorkerResult {
	return WorkerResult{
		Output:        output,
		Error:         errorText,
		ToolCallsUsed: worker.LoopToolCallsUsed(),
		BudgetLimited: worker.LoopBudgetLimited(),
		TokensUsed:    worker.LoopTokensUsed(),
	}
}
