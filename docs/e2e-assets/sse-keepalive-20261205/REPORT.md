# SSE keepalive idle-phase parity

**Date:** 2026-12-05
**Code point:** `e6a0f8648`
**Scope:** global events stream (`GET /api/events/global`) and session chat stream (`GET /api/sessions/{id}/events`)

## Finding

Upstream `core/framework/server/routes_events.py` reads the queue with
`asyncio.wait_for(queue.get(), timeout=KEEPALIVE_INTERVAL)`. The timeout starts
fresh after every delivered event, so an event postpones the next
`: keepalive` comment.

Go used `time.NewTicker`, whose phase stays anchored to connection open: a
heartbeat could fire shortly after an event even though the stream was not idle
for a full interval.

## Change

- `internal/server/routes_events.go` — global stream uses `time.NewTimer` and
  resets it after every payload and after every heartbeat.
- `internal/server/chat_routes.go` — session chat stream uses the same idle
  timer semantics (`sessionEventsHeartbeatInterval`).
- `internal/server/routes_events_test.go` — added
  `TestGlobalEventsStreamKeepaliveResetsAfterEvent`, which delivers an event
  halfway through the idle interval and asserts no heartbeat is available
  before the reset interval elapses.

## Evidence

```text
cd go_hive/go-hive
go test ./internal/server -run 'TestGlobalEventsStreamKeepalive' -count=1 -timeout 120s
ok  github.com/shark2202/go_hive/go-hive/internal/server  1.814s
```

The existing idle-stream test remains green, so the first heartbeat still
arrives at the configured cadence when no events are delivered.

## Residual

The stop tail was since closed by the session shutdown projection: Go now
publishes the same final `loop_state_changed(executing)` frame, so the latest
golden is `stop 18/18` and `reference 113 / target 113`. Keepalive value and
interval are unchanged (`: keepalive`, 15s default).
