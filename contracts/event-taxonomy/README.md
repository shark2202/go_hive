# Event taxonomy extensions (Go chat lifecycle)

`extensions.json` is a **machine-checked allowlist**, not a documentation
note. It records the Go-only chat lifecycle frames the API parity harness is
allowed to accept as intentional, with the evidence that makes each one
legitimate.

## Why an allowlist is the right disposition here

Python's queen keeps **one permanent `AgentLoop`** for the whole session.
`POST /api/sessions/{id}/chat` injects a message into that running loop
(`core/framework/server/routes_execution.py::handle_chat`), so the interactive
chat path never runs `ExecutionManager` and never publishes a per-turn
execution envelope. Its loop boundaries are announced by
`loop_state_changed`, `node_loop_iteration`, `client_input_requested` and
`client_input_committed`.

The Go port runs **one bounded `AgentLoop` per chat turn**. Each turn therefore
opens and closes a per-turn envelope. The event *types* are shared — they exist
in Python's `EventType` enum and Python publishes them for worker/graph
executions — but the per-turn chat cadence is Go-only. Removing the envelope
would be a frontend/architecture change: the dashboard consumes
`execution_started`/`execution_completed` for its typing indicator and history
bootstrap, `node_loop_started` is its fallback streaming signal, and
`node_loop_completed` closes the loop envelope and feeds colony node logs.

## What each entry contains

| Field | Meaning |
|---|---|
| `event` | Event type name; must exist in both Go's `event_type.go` and Python's `EventType` enum. |
| `classification` | `required-go-extension`, `misnamed-equivalent`, or `unnecessary`. Only registered and justified names pass. |
| `expected_in_chat_flow` | `true` means every successful parity chat turn must emit it; `api_parity` fails if a registered expected event stops appearing (stale allowlist). |
| `python_equivalence` | The Python event/cadence that covers the same state. |
| `reason` | Why the Go extension exists and which consumer depends on it. |
| `go_emitters` | `repo-relative/path:symbol` anchors for the producers. C14 verifies the file and symbol still exist. |
| `go_consumers` | `repo-relative/path:symbol` anchors for the frontend/server consumers. C14 verifies them too. |
| `parity_surfaces` | Which comparisons may see the extra: `sse`, `stats.events_by_type`. |

## Current entries

| Event | Classification | Every chat turn | Python equivalence |
|---|---|---|---|
| `execution_started` | required-go-extension | yes | `loop_state_changed(activity=executing)` |
| `execution_completed` | required-go-extension | yes | `client_input_requested` + `loop_state_changed(activity=awaiting_user)` |
| `node_loop_started` | required-go-extension | yes | one session-start `node_loop_started`; Go repeats per turn |
| `node_loop_completed` | required-go-extension | yes | only when the permanent loop exits; Go closes per turn |
| `execution_failed` | required-go-extension | no (error path) | chat failure is surfaced by the loop state/system bubble; `execution_failed` is an `ExecutionManager` frame |

## Machine checks

1. `go_hive/scripts/event_taxonomy_extensions.py --check` validates the schema,
   the Go/Python event tables, both frontends' `EventTypeName` unions, and every
   evidence anchor. It runs offline as `compat-check` **C14**, so the allowlist
   cannot rot silently.
2. `go_hive/scripts/api_parity.py` loads the same registry:
   * SSE: a Go-only event passes only if its name is registered; an
     unregistered extra fails. A registered `expected_in_chat_flow` event that
     is absent from Go also fails.
   * Stats: registered Go-only `event_bus.events_by_type` keys are removed
     before the shape comparison; unregistered extra keys still fail.
3. `go_hive/go-hive/internal/server/event_taxonomy_extension_test.go` drives
   the chat emitter and requires the registry's four expected frames, in
   contract order.
4. `go_hive/go-hive/frontend/src/lib/event-taxonomy.test.ts` keeps the
   frontend consumer contract: registered names stay in `EventTypeName`, do
   not synthesize duplicate bubbles, and `execution_started` still advances the
   replay turn counter.
5. `go_hive/scripts/test_event_taxonomy_extensions.py` unit-tests the
   validator and the SSE/stats classification helpers, including unregistered
   extras, missing Python events, stale expected events, and non-mutation.

## Adding an entry

1. Prove the event has a real Go emitter and a real consumer (frontend or
   server), and that the same name already exists in Python's taxonomy.
2. Decide the classification. A Go-only *emission cadence* of a shared event
   type is `required-go-extension`; a different name for the same state is
   `misnamed-equivalent` and should normally be aligned instead; an event with
   no consumer is `unnecessary` and should be removed.
3. Add the `path:symbol` anchors (symbols, not line numbers).
4. Run `python3 go_hive/scripts/event_taxonomy_extensions.py --check` and the
   targeted Go/frontend tests.
