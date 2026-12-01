package server

import (
	"context"
	"errors"
	"strings"
	"sync"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
)

// streamWatchdog trips when a streaming completion produces no event inside
// the TTFT budget, or goes silent for the inter-event budget after the first
// event. It mirrors the upstream loop's LLM stream watchdog
// (agent_loop.py::_run_turn_loop's _watchdog_verdict); the distinction between
// a slow first token and a stalled live stream is preserved because the two
// budgets are separate.
//
// Parity: framework/agent_loop/agent_loop.py (stream watchdog verdicts
// "ttft" / "inactive").
type streamWatchdog struct {
	mu         sync.Mutex
	ttft       time.Duration
	interEvent time.Duration
	firstEvent bool
	lastEvent  time.Time
	startedAt  time.Time
	done       bool
	stalled    *llm.StreamStalledError
	timer      *time.Timer
	cancel     context.CancelFunc
}

func newStreamWatchdog(cancel context.CancelFunc, ttft, interEvent time.Duration) *streamWatchdog {
	return &streamWatchdog{cancel: cancel, ttft: ttft, interEvent: interEvent, startedAt: time.Now()}
}

// start arms the TTFT budget. A no-op when every budget is disabled.
func (w *streamWatchdog) start() {
	w.arm("ttft", w.ttft, w.startedAt)
}

// event records one stream event and re-arms the inter-event budget.
func (w *streamWatchdog) event() {
	w.mu.Lock()
	if w.done {
		w.mu.Unlock()
		return
	}
	w.firstEvent = true
	w.lastEvent = time.Now()
	w.mu.Unlock()
	w.arm("inactive", w.interEvent, time.Time{})
}

// finish marks the stream complete: a timer that fires after this is ignored
// (the completion is already in hand).
func (w *streamWatchdog) finish() {
	w.mu.Lock()
	w.done = true
	if w.timer != nil {
		w.timer.Stop()
		w.timer = nil
	}
	w.mu.Unlock()
}

// stalledError returns the verdict when the watchdog tripped, else nil.
func (w *streamWatchdog) stalledError() *llm.StreamStalledError {
	w.mu.Lock()
	defer w.mu.Unlock()
	return w.stalled
}

func (w *streamWatchdog) arm(reason string, limit time.Duration, base time.Time) {
	w.mu.Lock()
	defer w.mu.Unlock()
	if w.done || limit <= 0 {
		return
	}
	if w.timer != nil {
		w.timer.Stop()
	}
	if base.IsZero() {
		base = w.lastEvent
	}
	w.timer = time.AfterFunc(limit, func() {
		w.trip(reason, limit, base)
	})
}

func (w *streamWatchdog) trip(reason string, limit time.Duration, base time.Time) {
	w.mu.Lock()
	if w.done || w.stalled != nil {
		w.mu.Unlock()
		return
	}
	if base.IsZero() {
		base = w.startedAt
	}
	w.stalled = &llm.StreamStalledError{
		Reason:         reason,
		ElapsedSeconds: time.Since(base).Seconds(),
		LimitSeconds:   limit.Seconds(),
	}
	w.mu.Unlock()
	// Cancel the in-flight stream so the transport unwinds; the caller
	// reports the verdict instead of the cancellation error.
	w.cancel()
}

// chatStreamSinks is the per-turn event surface the streaming adapter writes
// to. Text and reasoning each have their own publisher: reasoning streams live
// (throttled, like upstream) while the consolidated client_reasoning block
// lands once, before the first visible text.
//
// Parity: framework/agent_loop/agent_loop.py::_run_turn_loop
// (_stream_reasoning_delta / _flush_reasoning)
type chatStreamSinks struct {
	Text            func(content, snapshot string, iteration int)
	ReasoningDelta  func(content, snapshot string, iteration int)
	ClientReasoning func(reasoning string, iteration int)
}

// reasoningSnapshotTail mirrors upstream's 4000-code-point tail cap on the
// live reasoning snapshot. The delta itself still carries the full tail since
// the previous frame; only the accumulated snapshot is capped.
//
// Parity: framework/agent_loop/agent_loop.py::_run_turn_loop
// (snapshot=_reasoning_native[-4000:])
func reasoningSnapshotTail(value string, limit int) string {
	runes := []rune(value)
	if len(runes) <= limit {
		return value
	}
	return string(runes[len(runes)-limit:])
}

// chatStreamingCompleter bridges a streaming provider to the Completer the
// agent loop calls. The loop has one LLM seam (AComplete); when the configured
// provider can stream, this adapter runs the streaming call and forwards each
// text increment to the turn's emitter as a client_output_delta frame.
//
// It only streams the conversation call: compaction and other auxiliary calls
// share the same completer but a different system prompt, and must keep their
// text out of the chat transcript.
type chatStreamingCompleter struct {
	completer llm.Completer
	streamer  llm.StreamCompleter

	mu sync.Mutex
	// streaming is true between beginTurn and endTurn.
	streaming bool
	// disabled latches after the provider reports ErrStreamingUnsupported, so
	// later turns skip the failed streaming attempt.
	disabled bool
	// systemPrompt identifies the conversation call inside a turn.
	systemPrompt string
	// sinks publish one frame; nil means the session has no live event bus.
	sinks chatStreamSinks
	// iteration is set by LoopObserver.IterationStarted, which the loop calls
	// immediately before each LLM request.
	iteration int
	// textIteration is the last iteration whose text was already streamed, so
	// the loop's end-of-call AssistantText does not publish it a second time.
	textIteration int
	// ttftBudget / interEventBudget are the upstream LLM stream watchdog
	// budgets. Zero disables that budget; both zero disables the watchdog and
	// leaves the pre-existing streaming behaviour untouched.
	ttftBudget       time.Duration
	interEventBudget time.Duration
	// payment routes a classified 402 to the session's event bus with the
	// turn's stream/execution identity, so the SSE feed receives
	// payment_required instead of only execution_failed.
	payment agentloop.PaymentRequiredTarget
	// providerPublishes is true when the provider behind this adapter carries
	// the sink itself: its transport publishes payment_required, and the
	// adapter must not publish a second frame.
	providerPublishes bool
}

// newChatStreamingCompleter returns nil when the provider cannot stream, which
// keeps the non-streaming path byte-for-byte unchanged.
func newChatStreamingCompleter(completer llm.Completer) *chatStreamingCompleter {
	if completer == nil {
		return nil
	}
	streamer, ok := completer.(llm.StreamCompleter)
	if !ok {
		return nil
	}
	return &chatStreamingCompleter{completer: completer, streamer: streamer}
}

// setStreamWatchdog installs the LLM stream watchdog budgets (upstream's
// llm_stream_ttft_timeout_seconds / llm_stream_inter_event_idle_seconds).
// Both zero disables the watchdog.
func (c *chatStreamingCompleter) setStreamWatchdog(ttft, interEvent time.Duration) {
	if c == nil {
		return
	}
	c.mu.Lock()
	c.ttftBudget = ttft
	c.interEventBudget = interEvent
	c.mu.Unlock()
}

// setPaymentRequiredSink installs the billing-gate routing for the turn's
// stream. The provider publishes payment_required from inside its transport
// with this stream/execution identity, so a 402 reaches the session SSE feed
// (and the desktop upgrade popup) instead of only the generic
// execution_failed. A provider that cannot carry the sink (a non-*llm.Provider
// streaming transport) is covered by the adapter's own event-boundary emit.
//
// A nil emitter means the session has no live bus: the routing is cleared so a
// later turn's provider never publishes a stale frame.
//
// Parity: core/framework/agent_loop/agent_loop.py::_run_turn_loop
// (StreamErrorEvent error_type=="payment_required" -> emit_payment_required)
func (c *chatStreamingCompleter) setPaymentRequiredSink(emitter llm.PaymentRequiredEmitter, streamID, executionID string) {
	if c == nil {
		return
	}
	target := agentloop.PaymentRequiredTarget{Sink: emitter, StreamID: streamID}
	if executionID != "" {
		id := executionID
		target.ExecutionID = &id
	}
	// c.completer is fixed at construction; install before publishing the
	// target so providerPublishes and the routing become visible together.
	providerPublishes := emitter != nil && agentloop.InstallProviderPaymentRequiredSink(c.completer, target)
	c.mu.Lock()
	c.payment = target
	c.providerPublishes = providerPublishes
	c.mu.Unlock()
}

// emitStreamPaymentRequired publishes a non-recoverable billing gate the
// provider did not already publish from inside its transport.
func (c *chatStreamingCompleter) emitStreamPaymentRequired(event *llm.StreamErrorEvent, err error) {
	if c == nil {
		return
	}
	c.mu.Lock()
	skip := c.providerPublishes
	target := c.payment
	c.mu.Unlock()
	if skip {
		return
	}
	agentloop.EmitPaymentRequiredForStreamError(target, event, err)
}

// streamWatchdogBudgets resolves the loop config's stream budgets through the
// shared agentloop helper so the chat adapter, workers and the overseer apply
// the same legacy-alias rule.
//
// Parity: framework/agent_loop/agent_loop.py::_run_turn_loop (budget
// resolution with the `_legacy` back-compat rule).
func streamWatchdogBudgets(config agentloop.LoopConfig) (time.Duration, time.Duration) {
	return agentloop.StreamWatchdogBudgets(config)
}

// ModelName forwards the provider's model so the loop keeps resolving the same
// model name it did before the adapter existed.
func (c *chatStreamingCompleter) ModelName() string {
	if namer, ok := c.completer.(llm.ModelNamer); ok {
		return namer.ModelName()
	}
	return ""
}

// beginTurn arms streaming for one turn. systemPrompt is the conversation
// system prompt; only a request carrying it is treated as the model call that
// belongs to the chat transcript.
func (c *chatStreamingCompleter) beginTurn(systemPrompt string, sinks chatStreamSinks) {
	if c == nil {
		return
	}
	c.mu.Lock()
	c.streaming = true
	c.systemPrompt = systemPrompt
	c.sinks = sinks
	c.iteration = 0
	c.textIteration = 0
	c.mu.Unlock()
}

func (c *chatStreamingCompleter) endTurn() {
	if c == nil {
		return
	}
	c.mu.Lock()
	c.streaming = false
	c.sinks = chatStreamSinks{}
	c.iteration = 0
	// The turn's execution is over. Keep the sink so a post-turn auxiliary
	// 402 still reaches the session feed, but stop attributing it to the
	// finished execution (upstream passes `execution_id or None`).
	c.payment.ExecutionID = nil
	target := c.payment
	completer := c.completer
	providerPublishes := c.providerPublishes
	c.mu.Unlock()
	if providerPublishes {
		agentloop.InstallProviderPaymentRequiredSink(completer, target)
	}
}

// noteIteration records the loop iteration the next LLM call belongs to.
func (c *chatStreamingCompleter) noteIteration(iteration int) {
	if c == nil {
		return
	}
	c.mu.Lock()
	c.iteration = iteration
	c.mu.Unlock()
}

// textStreamed reports whether the given iteration's assistant text already
// reached the bus as deltas.
func (c *chatStreamingCompleter) textStreamed(iteration int) bool {
	if c == nil {
		return false
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.textIteration != 0 && c.textIteration == iteration
}

// AComplete streams the conversation call and falls back to the non-streaming
// completion when the provider (or an auxiliary call) cannot stream.
func (c *chatStreamingCompleter) AComplete(ctx context.Context, req llm.CompletionRequest) (llm.Completion, error) {
	if c == nil || c.completer == nil {
		return llm.Completion{}, errors.New("server: chat streaming completer is not initialised")
	}

	c.mu.Lock()
	streamThisCall := !c.disabled && c.streaming && c.sinks.Text != nil && req.System == c.systemPrompt
	sinks := c.sinks
	ttftBudget := c.ttftBudget
	interEventBudget := c.interEventBudget
	c.mu.Unlock()
	if !streamThisCall {
		return c.completer.AComplete(ctx, req)
	}

	// Stream watchdog: a trip cancels the in-flight stream and reports the
	// verdict as a typed error, which the agent loop turns into the
	// STREAM_STALLED reminder point (continue-nudge recovery).
	streamCtx, cancelStream := context.WithCancel(ctx)
	defer cancelStream()
	watchdog := newStreamWatchdog(cancelStream, ttftBudget, interEventBudget)
	watchdog.start()

	streamed := false
	var streamError *llm.StreamErrorEvent
	var reasoning strings.Builder
	reasoningStreamedLen := 0
	var reasoningPublishedAt time.Time
	lastReasoning := ""
	iteration := 0

	// publishReasoningDelta mirrors upstream's ~1s throttle: the first chunk of
	// a silent thinking phase goes out immediately, later chunks coalesce until
	// the next second, and the consolidated client_reasoning carries the rest.
	//
	// Parity: core/framework/agent_loop/agent_loop.py::_run_turn_loop
	// (_stream_reasoning_delta)
	publishReasoningDelta := func() {
		if sinks.ReasoningDelta == nil || reasoning.Len() <= reasoningStreamedLen {
			return
		}
		now := time.Now()
		if !reasoningPublishedAt.IsZero() && now.Sub(reasoningPublishedAt) < time.Second {
			return
		}
		tail := reasoning.String()[reasoningStreamedLen:]
		reasoningStreamedLen = reasoning.Len()
		reasoningPublishedAt = now
		sinks.ReasoningDelta(tail, reasoningSnapshotTail(reasoning.String(), 4000), iteration)
	}

	// flushReasoning publishes the consolidated block once per inner turn:
	// upstream flushes before the first visible text and at the terminal frame,
	// deduped against the reasoning already surfaced.
	//
	// Parity: core/framework/agent_loop/agent_loop.py::_run_turn_loop
	// (_flush_reasoning)
	flushReasoning := func() {
		if sinks.ClientReasoning == nil {
			return
		}
		text := reasoning.String()
		if text == "" || text == lastReasoning {
			return
		}
		lastReasoning = text
		sinks.ClientReasoning(text, iteration)
	}

	completion, err := c.streamer.ACompleteStream(streamCtx, req, func(event llm.StreamEvent) {
		watchdog.event()
		c.mu.Lock()
		iteration = c.iteration
		c.mu.Unlock()
		switch typed := event.(type) {
		case llm.StreamErrorEvent:
			// The terminal frame carries error_type/upstream_status; keep it
			// so the billing gate does not re-parse the returned error. The
			// callback runs synchronously in the stream, the same assumption
			// `streamed` makes.
			captured := typed
			streamError = &captured
			return
		case llm.ReasoningDeltaEvent:
			if typed.Content == "" {
				return
			}
			reasoning.WriteString(typed.Content)
			publishReasoningDelta()
		case llm.TextDeltaEvent:
			if typed.Content == "" {
				return
			}
			// Surface the reasoning accumulated so far just before the first
			// visible character, so a monitor sees the grounding that precedes
			// the spoken line.
			flushReasoning()
			c.mu.Lock()
			c.textIteration = iteration
			c.mu.Unlock()
			streamed = true
			sinks.Text(typed.Content, typed.Snapshot, iteration)
		case llm.FinishEvent:
			// A reasoning-only or tool-only turn produces no text delta; flush
			// at the terminal frame so the block still reaches monitors. A
			// transport that only reported reasoning on the terminal frame
			// (the non-streaming fallback) seeds the accumulator here.
			if reasoning.Len() == 0 && typed.ReasoningContent != "" {
				reasoning.WriteString(typed.ReasoningContent)
			}
			flushReasoning()
		}
	})
	watchdog.finish()
	if stalled := watchdog.stalledError(); stalled != nil {
		return llm.Completion{}, stalled
	}
	if err == nil {
		// A transport that closes without a FinishEvent still owes monitors the
		// reasoning it accumulated; one that only fills Completion gets it here.
		if reasoning.Len() == 0 && completion.ReasoningContent != "" {
			reasoning.WriteString(completion.ReasoningContent)
		}
		flushReasoning()
		return completion, nil
	}
	if errors.Is(err, llm.ErrStreamingUnsupported) && !streamed {
		// The transport told us up front that it cannot stream; run this call
		// and every later one through the ordinary completion path.
		c.mu.Lock()
		c.disabled = true
		c.mu.Unlock()
		completion, fallbackErr := c.completer.AComplete(ctx, req)
		if fallbackErr != nil {
			// The non-streaming transport never builds a StreamErrorEvent, so
			// this is the only place its 402 can reach the event bus.
			c.mu.Lock()
			target := c.payment
			c.mu.Unlock()
			agentloop.EmitPaymentRequiredForStreamError(target, nil, fallbackErr)
		}
		return completion, fallbackErr
	}
	c.emitStreamPaymentRequired(streamError, err)
	return llm.Completion{}, err
}

// emitStreamStallDiagnostics publishes the session events upstream emits
// around a continue-nudge: the watchdog verdict (ttft / inactive), the nudge
// itself, and the generic reminder-injected event for the injected block.
//
// Parity: framework/agent_loop/agent_loop.py::_run_turn_loop
// (emit_stream_ttft_exceeded / emit_stream_inactive / emit_stream_nudge_sent)
// Parity: framework/agent_loop/agent_loop.py::_emit_reminder_injected.
func (r *ChatRuntime) emitStreamStallDiagnostics(nudge agentloop.StreamStallNudge) {
	if r == nil || r.bus == nil {
		return
	}
	var executionID *string
	if r.agentCtx != nil && r.agentCtx.ExecutionID != "" {
		id := r.agentCtx.ExecutionID
		executionID = &id
	}
	if nudge.Reason == "ttft" {
		r.bus.EmitStreamTTFTExceeded(chatStreamID, chatNodeID, nudge.ElapsedSeconds, nudge.LimitSeconds, executionID)
	} else {
		r.bus.EmitStreamInactive(chatStreamID, chatNodeID, nudge.ElapsedSeconds, nudge.LimitSeconds, executionID)
	}
	r.bus.EmitStreamNudgeSent(chatStreamID, chatNodeID, nudge.Reason, nudge.NudgeCount, executionID)
	r.bus.EmitReminderInjected(chatStreamID, chatNodeID, "stream_stall", nudge.Reason, map[string]any{
		"reason":      nudge.Reason,
		"elapsed":     nudge.ElapsedSeconds,
		"nudge_count": nudge.NudgeCount,
	}, executionID)
}
