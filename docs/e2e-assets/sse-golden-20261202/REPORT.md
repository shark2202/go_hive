# SSE frame golden — Python reference vs Go target

- Generated: `2026-12-02T21:03:18+08:00`
- Repository: `/Users/mac/hive/.wt/lane-sse-golden`
- Branch / commit: `lane/sse-golden` / `f6429aca0c5923148a90996a95f1731a256649e7`
- Reference: `python` `hive 1.0.15`
- Target: `go_hive` `hive 1.0.27-go.1`
- Go toolchain: `go version go1.26.11 darwin/arm64`
- Flow: create queen session -> opening turn settles -> subscribe live -> text turn -> ask_user turn -> answer -> replay -> stop
- Heartbeat idle window: `36.0s`

## Verdict

**Frame golden: PASS.** **Classification: PASS.**
**Heartbeat: PASS_WITH_OBSERVED_TEXT_DIFFERENCE.**

Raw frames: reference=113 target=148; core after registered transforms: reference=111 target=110; dropped registered Go envelope=36.

`golden/diff.json` is authoritative for frame/order/payload equality after the registered-extension transform. `captures/diff.json` and `captures/summary.txt` are the probe's raw payload matrix before that transform, so they still list the Go-only envelope as extra; they are kept for field-level review, not as the frame verdict.

## Stream / order comparison

| Stream | Reference raw | Target raw | Reference core | Target core | Order + payload | First frame |
|---|---:|---:|---:|---:|---|---|
| `live` | 35 | 47 | 34 | 34 | EQUAL | `session_snapshot` |
| `replay` | 17 | 23 | 17 | 17 | EQUAL | `session_snapshot` |
| `history` | 43 | 55 | 42 | 42 | EQUAL | `queen_identity_selected` |
| `stop` | 18 | 23 | 18 | 17 | DIFF | `session_snapshot` |

`stop` sequence ops:
- `delete`: reference=['loop_state_changed'] target=[]

## Registered lifecycle extensions (allowed)

Only frame types present in `go_hive/contracts/event-taxonomy/extensions.json` with `sse` in `parity_surfaces` are allowed as target-only frames. The registry is machine-checked by `api_parity.py` and `check_compat_contracts.py` C14; this report re-reads it at capture time.

| Event | Target occurrences (all streams) | Classification | In chat flow | Allowed | Reason |
|---|---:|---|---|---|---|
| `execution_started` | 12 | `required-go-extension` | True | yes | Go runs one bounded agent loop per chat turn, so each turn opens an execution envelope. The frontend consumes it to mark the queen ready, light the typing indicator, and advance the replay turn counter used for stable message ids. |
| `node_loop_started` | 7 | `required-go-extension` | True | yes | The per-turn boundary is the frontend's fallback streaming signal when an auto-park turn never emits execution_started, and it is in the server's critical-event set so backpressure cannot silently drop a turn start. The session-start occurrence is shared with Python; only the per-turn recurrence is Go-specific. |
| `node_loop_completed` | 6 | `required-go-extension` | True | yes | It closes the per-turn loop envelope opened by node_loop_started and carries the iteration count Go's chat tests pin. Colony chat consumes node_loop_completed for a node's log, and the server's SSE contract includes it in the default feed. |
| `execution_completed` | 12 | `required-go-extension` | True | yes | Go's bounded turn must announce its terminal boundary on the session bus. The frontend clears the typing indicator on it, the history bootstrap uses it to decide whether a restored transcript has finished processing, and the overseer transcript recorder folds a turn's deltas into one assistant row at this boundary. |

## Unregistered extras / missing frames

- Unregistered extra frames: **0**
- Missing frames: **0**
- Payload mismatches (post-canonicalisation): **0**
- Documented shutdown-tail reference-only frames: **1** (the `stop` stream's final `loop_state_changed`; recorded, not contractual)
- Registered `expected_in_chat_flow` events not observed in target live: **[]**
- Registered non-chat events observed in target live: **[]**

- None. Every target-only frame is registered; every reference frame is present in order.

## JSON shape / key fields

Canonicalisation masks volatile leaves (`seq`, ids, timestamps, durations) while keeping field presence, container shape, event name, frame order and enum values. The per-type shape check below compares data-key presence and JSON types.

SSE `event:` field values (null means the data-only frame both runtimes emit): `live`=['null (data-only)'], `replay`=['null (data-only)'], `history`=['null (data-only)'], `stop`=['null (data-only)'].

Per-type data-key counts (full key lists are in `classification.json`):

| Stream | Event | Ref frames | Target frames | Ref keys | Target keys | Shape |
|---|---|---:|---:|---:|---:|---|
| `live` | `client_input_committed` | 3 | 3 | 1 | 1 | same |
| `live` | `client_input_received` | 3 | 3 | 2 | 2 | same |
| `live` | `client_input_requested` | 4 | 4 | 7 | 7 | same |
| `live` | `client_output_delta` | 3 | 3 | 4 | 4 | same |
| `live` | `context_usage_updated` | 5 | 5 | 12 | 12 | same |
| `live` | `execution_completed` | 0 | 3 | 0 | 2 | extension-only |
| `live` | `execution_started` | 0 | 3 | 0 | 2 | extension-only |
| `live` | `llm_turn_complete` | 4 | 4 | 12 | 12 | same |
| `live` | `loop_state_changed` | 6 | 6 | 4 | 4 | same |
| `live` | `node_loop_completed` | 0 | 3 | 0 | 1 | extension-only |
| `live` | `node_loop_iteration` | 3 | 3 | 2 | 2 | same |
| `live` | `node_loop_started` | 0 | 3 | 0 | 1 | extension-only |
| `live` | `session_snapshot` | 1 | 1 | 14 | 14 | same |
| `live` | `session_title_updated` | 1 | 1 | 2 | 2 | same |
| `live` | `tool_call_completed` | 1 | 1 | 5 | 5 | same |
| `live` | `tool_call_started` | 1 | 1 | 10 | 10 | same |
| `replay` | `client_input_committed` | 3 | 3 | 1 | 1 | same |
| `replay` | `client_input_received` | 3 | 3 | 2 | 2 | same |
| `replay` | `client_input_requested` | 1 | 1 | 1 | 1 | same |
| `replay` | `client_output_delta` | 3 | 3 | 4 | 4 | same |
| `replay` | `execution_completed` | 0 | 3 | 0 | 2 | extension-only |
| `replay` | `execution_started` | 0 | 3 | 0 | 2 | extension-only |
| `replay` | `llm_turn_complete` | 4 | 4 | 12 | 12 | same |
| `replay` | `session_snapshot` | 1 | 1 | 14 | 14 | same |
| `replay` | `tool_call_completed` | 1 | 1 | 5 | 5 | same |
| `replay` | `tool_call_started` | 1 | 1 | 10 | 10 | same |
| `history` | `client_input_committed` | 3 | 3 | 1 | 1 | same |
| `history` | `client_input_received` | 3 | 3 | 2 | 2 | same |
| `history` | `client_input_requested` | 4 | 4 | 7 | 7 | same |
| `history` | `client_output_delta` | 3 | 3 | 4 | 4 | same |
| `history` | `context_usage_updated` | 6 | 6 | 12 | 12 | same |
| `history` | `execution_completed` | 0 | 3 | 0 | 2 | extension-only |
| `history` | `execution_started` | 0 | 3 | 0 | 2 | extension-only |
| `history` | `judge_verdict` | 3 | 3 | 4 | 4 | same |
| `history` | `llm_turn_complete` | 4 | 4 | 12 | 12 | same |
| `history` | `loop_state_changed` | 7 | 7 | 4 | 4 | same |
| `history` | `node_loop_completed` | 0 | 3 | 0 | 1 | extension-only |
| `history` | `node_loop_iteration` | 4 | 4 | 2 | 2 | same |
| `history` | `node_loop_started` | 1 | 4 | 1 | 1 | same |
| `history` | `queen_identity_selected` | 1 | 1 | 3 | 3 | same |
| `history` | `reminder_injected` | 1 | 1 | 4 | 4 | same |
| `history` | `session_title_updated` | 1 | 1 | 2 | 2 | same |
| `history` | `tool_call_completed` | 1 | 1 | 5 | 5 | same |
| `history` | `tool_call_started` | 1 | 1 | 10 | 10 | same |
| `stop` | `client_input_committed` | 3 | 3 | 1 | 1 | same |
| `stop` | `client_input_received` | 3 | 3 | 2 | 2 | same |
| `stop` | `client_input_requested` | 1 | 1 | 1 | 1 | same |
| `stop` | `client_output_delta` | 3 | 3 | 4 | 4 | same |
| `stop` | `execution_completed` | 0 | 3 | 0 | 2 | extension-only |
| `stop` | `execution_started` | 0 | 3 | 0 | 2 | extension-only |
| `stop` | `llm_turn_complete` | 4 | 4 | 12 | 12 | same |
| `stop` | `loop_state_changed` | 1 | 0 | 4 | 0 | documented-tail |
| `stop` | `session_snapshot` | 1 | 1 | 14 | 14 | same |
| `stop` | `tool_call_completed` | 1 | 1 | 5 | 5 | same |
| `stop` | `tool_call_started` | 1 | 1 | 10 | 10 | same |

- No data-key or JSON-type divergence for common event types. Registered target-only types add only their documented extension keys.

### Declared value-level / structural exceptions

These are masked before the equality assertion. They are pre-existing prompt/context-counter and provider-name differences, not SSE frame-shape differences; each is recorded with the observed values.

- `loop-iteration-counter` (`intentional-structural`): `node_loop_iteration.data.iteration`
  - reference=['0', '1', '2', '3'] target=['0', '2', '3', '4']
  - Python counts iterations across the whole session; Go restarts the per-turn loop, so its iteration resets each turn.
- `turn-complete-iteration` (`intentional-structural`): `llm_turn_complete.data.iteration`
  - reference=['0', '1', '2', '3'] target=['0', '2', '3', '4']
  - Same counter as loop-iteration-counter: session-cumulative vs per-turn.
- `output-delta-iteration` (`intentional-structural`): `client_output_delta.data.iteration`
  - reference=['0', '1', '3'] target=['0', '2', '4']
  - Same counter as loop-iteration-counter: session-cumulative vs per-turn.
- `model-provider-prefix` (`value-level`): `llm_turn_complete.data.model`
  - reference=['"openai/sse-parity-probe-model"'] target=['"sse-parity-probe-model"']
  - Python reports the litellm-normalised name (provider/model); Go reports the configured model string without the provider prefix.
- `context-usage-ratio` (`value-level`): `context_usage_updated.data.usage_ratio`
  - reference=['0.1754', '0.1755', '0.1757', '0.1759', '0.176'] target=['0.1401', '0.1928', '0.193', '0.1932', '0.1933']
  - Derived from the prompt/tool-definition char counts, which still differ.
- `context-usage-pct` (`value-level`): `context_usage_updated.data.usage_pct`
  - reference=['18'] target=['14', '19']
  - Rounded usage_ratio; see context-usage-ratio.
- `context-usage-estimated-tokens` (`value-level`): `context_usage_updated.data.estimated_tokens`
  - reference=['31577', '31597', '31621', '31668', '31677'] target=['25212', '34708', '34731', '34779', '34788']
  - Char-based projection of the still-divergent prompt and tool definitions.
- `context-usage-message-count` (`value-level`): `context_usage_updated.data.message_count`
  - reference=['1', '3', '5', '7', '8'] target=['0', '3', '5', '7', '8']
  - The opening readout sees one seeded message on the Python side and zero on the Go side; every later readout matches (pinned by the post_tool_call/post_tool_results frame positions).
- `context-usage-breakdown` (`value-level`): `context_usage_updated.data.breakdown.*`
  - reference=['0', '21584', '27978', '28038', '28108', '28250', '28277', '45171'] target=['0', '21692', '28488', '28558', '28700', '28727', '53945']
  - Component char counts of the prompt/tool definitions; the system prompt and tool JSON still differ (prompt/tool parity lanes).

## Heartbeat / keepalive behaviour

Both live subscriptions stayed attached with no producer activity for the idle window. Comment frames are recorded with subscription-relative offsets.

| Side | HTTP | Content-Type | Frames | Last frame (s) | Keepalive text | Count | Intervals (s) | Frames during idle |
|---|---:|---|---:|---:|---|---:|---|---:|
| reference | 200 | `text/event-stream` | 35 | 3.122 | `: keepalive` | 2 | [15.002] | 0 |
| target | 200 | `text/event-stream` | 47 | 3.111 | `: heartbeat` | 3 | [15.0, 15.0] | 0 |

- Both emit comment keepalives: **True**
- Both idle (zero data frames during hold): **True**
- Cadence within 13–17s: **True**
- Comment text equal: **False** (`: keepalive` vs `: heartbeat`)
- Classification: `comment-text-difference-non-blocking`
- First keepalive after the last data frame: reference=15.002s target=11.89s
- Phase behaviour: Python resets its 15s wait on every data frame, so the first keepalive lands ~15s after the last frame. Go uses a fixed 15s ticker, so its first keepalive can land anywhere in the first 15s window.
- Both sides emit SSE comment keepalives at the 15s cadence and send no data frame while idle. The comment text differs (: keepalive vs : heartbeat); SSE comments are ignored by EventSource and carry no frame/event name, so this is an observable wire-text difference, not a frame-shape failure.

## Assertions

| Assertion | Required | Result | Detail |
|---|---|---|---|
| `live-core-equal` | True | PASS | live: 34 reference vs 34 target frames after the documented transforms |
| `replay-core-equal` | True | PASS | replay: 17 reference vs 17 target frames after the documented transforms |
| `history-core-equal` | True | PASS | history: 42 reference vs 42 target frames after the documented transforms |
| `stop-tail-informational` | False | PASS | DELETE is a shutdown tail: the reference permanent loop may publish a final loop_state_changed after the last parked state; Go has already closed its bounded turn. Canonical frames are stored, order is not contractual. |
| `replay-first-frame-snapshot` | True | PASS | first replayed frame: reference='session_snapshot' target='session_snapshot' |
| `replay-subsequence-of-history-reference` | True | PASS | reference: every replayed frame appears in history, in order |
| `replay-subsequence-of-history-target` | True | PASS | target: every replayed frame appears in history, in order |
| `judge-verdicts-equal` | True | PASS | reference=[{'action': 'RETRY', 'feedback': '', 'judge_type': 'implicit', 'iteration': 0}, {'action': 'RETRY', 'feedback': '', 'judge_type': 'implicit', 'iteration': 1}, {'action': 'RETRY', 'feedback': '', 'judge_type': 'implicit', 'iteration': 2}] target=[{'action': 'RETRY', 'feedback': '', 'judge_type': 'implicit', 'iteration': 0}, {'action': 'RETRY', 'feedback': '', 'judge_type': 'implicit', 'iteration': 1}, {'action': 'RETRY', 'feedback': '', 'judge_type': 'implicit', 'iteration': 2}] |
| `async-title-multiset-equal` | True | PASS | session_title_updated payload/multiplicity match; positions are non-contract (reference=[{'stream': 'live', 'index': 11, 'type': 'session_title_updated'}, {'stream': 'history', 'index': 17, 'type': 'session_title_updated'}] target=[{'stream': 'live', 'index': 14, 'type': 'session_title_updated'}, {'stream': 'history', 'index': 20, 'type': 'session_title_updated'}]) |
| `exceptions-observed` | True | PASS | loop-iteration-counter: ref=7 tgt=7; turn-complete-iteration: ref=16 tgt=16; output-delta-iteration: ref=12 tgt=12; model-provider-prefix: ref=16 tgt=16; context-usage-ratio: ref=11 tgt=11; context-usage-pct: ref=11 tgt=11; context-usage-estimated-tokens: ref=11 tgt=11; context-usage-message-count: ref=11 tgt=11; context-usage-breakdown: ref=11 tgt=11 |

## Reproduction

```bash
cd /Users/mac/hive/.wt/lane-sse-golden
uv run --offline python go_hive/scripts/sse_golden_20261202.py --refresh
uv run --offline python go_hive/scripts/sse_golden_20261202.py --check
```

`--refresh` rebuilds the API-only Go binary with `CGO_ENABLED=0 go build -trimpath -o dist/hive-sse-parity ./cmd/hive`, starts both servers on free 127.0.0.1 ports with throwaway `HIVE_HOME` directories, drives the fixed stub-LLM scenario, and rewrites this directory. `--check` never starts a server.

## Risks / caveats

- `session_title_updated` is asynchronous on both sides; its payload and multiplicity are contractual, its position is not.
- The `stop` stream is a shutdown tail: the Python permanent loop may publish one final `loop_state_changed` after Go has closed its bounded turn. It is recorded and excluded from order equality by the canonicaliser.
- Declared context-usage and provider-name exceptions remain; they are prompt/context-counter lanes, not SSE frame-shape lanes.
- Keepalive comment text differs (`: keepalive` vs `: heartbeat`). Both are SSE comments at the same 15s cadence; EventSource ignores them. No product change was made in this verification lane.
- The API-only Go build has no embedded dashboard (`internal/server/uiembed/dist` is absent in this worktree). That does not affect JSON/SSE routes.
