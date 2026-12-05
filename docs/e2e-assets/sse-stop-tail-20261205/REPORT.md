# SSE stop-tail parity

**Date:** 2026-12-05
**Scope:** `DELETE /api/sessions/{id}` shutdown tail

## Finding

The Python reference runs a permanent queen loop. `SessionManager.stop_session`
cancels `queen_task`, and `AgentLoop._set_activity` publishes a final
`loop_state_changed(executing)` before the event log closes. The Go chat runtime
is a bounded per-turn loop and had already parked, so its close path emitted no
corresponding frame (`stop 18/17`).

## Change

- `ChatRuntime` records the last execution id (`lastExecutionID`).
- `ChatRuntime.emitStopTail` publishes the final
  `loop_state_changed(executing)` with null park/interrupt causes.
- `SessionManager.StopSession` calls it after `ChatRuntime.Close` quiesces the
  turn and before the session bus is torn down.
- `TestEmitStopTailPublishesFinalLoopState` pins the frame type, activity,
  null park reason and execution id.

## Evidence

```text
go test ./internal/server -run 'TestEmitStopTailPublishesFinalLoopState|TestStopSession$' -count=1 -timeout 120s
ok  github.com/shark2202/go_hive/go-hive/internal/server  0.571s
```

```text
uv run python go_hive/scripts/sse_frames_canonical.py --check
SSE frame golden --check OK: 113 reference / 113 target frames, 9 declared exceptions, verdict=PASS
```

`summary.txt`: live 34/34, replay 17/17, history 42/42, **stop 18/18**;
no Go-only envelope frames; the remaining 9 entries are the declared
structural/value exceptions (iteration counters, litellm model prefix, and
context-usage projections tied to prompt/tool serialization).
