# Hive Go dashboard — real-LLM UI E2E (2026-12-03)

**Verdict: PASS.** Chat, streaming, task creation, colony spawn, and a worker
execution all ran against a real remote model through the embedded Go server.
No uncaught console errors.

- Repository: `/Users/mac/hive`
- Worktree: `/Users/mac/hive` (original lane worktree removed after merge)
- Branch: `main` (lane `lane/ui-llm-e2e`, merged at `7ded3ee29`)
- Baseline commit: `5d5be03888c2dba31fb9e723bfef2d25e6ef2ec7`
- Binary: `go_hive/go-hive/dist/hive-embed` (`hive 1.0.27-go.1`, `-tags embed_ui`)
- Binary SHA-256: `5a254419d64eca1f62578c3ad05419950d2e3b86fed1771ad3d70134a0f175f0`
- Server: `hive-embed serve --host 127.0.0.1 --port 18810 --model deepseek-flash-1017 --verbose`
- Isolated home: `/Users/mac/.hermes/profiles/omh-tui/cache/scratch/hive-ui-llm-e2e-20261203/home`
  (temporary; `configuration.json` holds `api_key_env_var: BROADTOKEN_API_KEY`, never the key)
- Browser: Orca `1.4.285` built-in browser. The in-run pass used a 1223×752 CSS
  viewport (DPR 2); final states were re-captured at 1440×900 (DPR 1) after
  Orca reset the viewport on navigation.

## Model

| Field | Value |
| --- | --- |
| Provider adapter | `openai` (OpenAI-compatible) |
| API base | `https://token.tokenbroad.com/v1` |
| Configured model | `deepseek-flash-1017` |
| Provider-reported model in every `llm_turn_complete` | `deepseek-ai/DeepSeek-Flash-1017` |
| Key check | `GET /api/config/llm` → `has_api_key: true`; value never printed or stored |

No key, bearer token, or credential file is included in this directory.

## What ran

1. Fresh isolated `HIVE_HOME`, embedded dashboard served on `18810` (health 200).
2. Dashboard first paint (Chinese, onboarding) → dismissed → EN.
3. Queen DM (`#/queen/queen_growth`), real opening turn from the queen.
4. Sent a prompt asking the queen to call `task_create` and return a 3-step plan.
5. Observed streamed reply, one tool call (`task_create`), task #1 created,
   and the Action Plan panel listing it.
6. "Start Colony" → created `ui_llm_e2e` from the DM; the colony session
   (`session_20261203_005330_17bf79c2`) used the same real model.
7. The colony queen called `task_update`, `run_worker`, `report_to_parent`,
   and `terminal_exec`; worker `worker_1` completed on a real model.
8. Additional direct colony-chat turns (retention paragraph, 400-word memo)
   for independent streaming/completion checks.
9. Read back Plan, Workers, and worker transcript panels; re-captured at 1440×900.

| Session | ID |
| --- | --- |
| Queen DM (spawned the colony) | `session_20261203_004957_1327865f` |
| Colony | `ui_llm_e2e` |
| Colony session | `session_20261203_005330_17bf79c2` |
| Worker | `worker_1` (batch `rpw_20261202T165345Z_f6be02d7`) |

## Streaming and completion

Evidence: `streaming-progress.json`, `chat-turn.jsonl`, `server-events.json`,
`screenshots/06-…`, `07-…`, `08-…`, `24-colony-final-1440.png`.

An in-page 50 ms sampler watched the newest `[data-message-id]` node while a
single assistant reply rendered. The reply grew incrementally, not in one
insertion:

| t (ms) | rendered chars | tail |
| --- | --- | --- |
| 12103 | 82 | `…Retention compounds because every user you keep is` |
| 12352 | 237 | `…month. Acquired users cost you again every period to replace` |
| 12502 | 568 | `…the bucket; retention decides whether the bucket holds water.` |

The turn then stopped growing and the runtime parked at `turn_done`. On the
server side the colony session emitted 7 `client_output_delta` events and the
queen's `llm_turn_complete` carried
`model=deepseek-ai/DeepSeek-Flash-1017`, `stop_reason=stop`, and real input/output
token counts. The DM turn's sample log (`chat-turn.jsonl`) shows `busy=true`
while waiting, then a 310-char completed reply; the colony sampler above is the
fine-grained proof that the UI renders partial content before completion.

The provider delivers coarse chunks (single-digit to ~150-char deltas), not
one token per frame, so the DOM jumps between chunk boundaries. That is
incremental rendering, but not a per-token animation.

## Task evidence

`POST /chat` → `task_create` → task #1 persisted and later completed.

- `server-events.json` → `colony_session.tasks.tasks[0]`:
  `{id: 1, subject: "E2E real-LLM verification", status: "completed"}`
- UI: `screenshots/09-action-plan-task-panel-1223x752.png`,
  `18-colony-plan-tasks-1223x752.png`, `20-colony-plan-tasks-1440.png`
- Read-back: `dom-assertions.json` → Plan step `task_lines` contains
  `E2E real-LLM verification`; the panel reads `TASKS · 1/1` with `Clear done`.

## Worker execution

The colony queen spawned one worker through `run_worker`. The worker ran on the
same real model and returned a structured report:

- Worker `worker_1`, status `completed`, duration `3.664857542s`,
  `tool_calls_used: 1`, `tokens_used: 38539` in `workers/worker_1/result.json`.
- Arithmetic: `47*89 = 4183`; `13^3 = 2197`; `4183+2197 = 6380`;
  `6380-412 = 5968` (independently correct).
- Nonce `ORBIT-7731` returned intact;
  sentence: `ORBIT-7731 indicates that monthly retention curves flatten sharply
  after the third billing cycle.` (13 words).
- `report_to_parent` delivered `{status: "success", nonce, arithmetic_result,
  sentence, steps}`; the queen received it and closed task #1.
- UI: `screenshots/13-workers-tab-1223x752.png`,
  `14-worker-execution-transcript-1223x752.png`,
  `21-colony-workers-1440.png`, `22-worker-detail-1440.png`.

This is a real worker execution, not a mocked worker: the events carry
`execution_started stream=worker:worker_1`, per-turn model telemetry, a
`subagent_report`, and `execution_completed`.

## Console and network

Evidence: `console.json`, `network.json`, `dom-assertions.json`.

- Console: **234 entries, all `log`; 0 errors, 0 warnings, 0 page errors.**
  The logs are SSE lifecycle and queen-dm bootstrap diagnostics (noise, not
  failures).
- Network: **1154 requests — 1105 × 200, 1 × 201, 3 × 304, 45 × 404; 0 × 5xx,
  0 failed/CORS/blocked.**
- Every 404 is a task-list empty-state poll:
  - 37 × `GET /api/sessions/session_20261203_004957_1327865f/tasks` before the
    first `task_create` (documented handled 404 in `frontend/src/api/tasks.ts`)
  - 6 × `GET /api/sessions/session_20261203_010300_40117fa9/tasks` from an
    extra DM opened during the final screenshot pass
  - 2 × `GET /api/sessions/worker_1/tasks` from the worker detail view
- SSE: `GET /api/sessions/<id>/events` → 200; `POST /api/sessions/<id>/chat`
  → 200. No stream reconnect failures were observed.

## Screenshots

21 canonical images in `screenshots/`; all are real Orca captures.

| # | File | Viewport | Shows |
| --- | --- | --- | --- |
| 01 | `01-dashboard-initial-zh.png` | 1223×752 | First paint, Chinese, onboarding modal |
| 02 | `02-dashboard-home-en-1223x752.png` | 1223×752 | Dashboard EN after dismissing onboarding |
| 03 | `03-queen-dm-onboarding-1223x752.png` | 1223×752 | Queen DM with 4-step playbook tour |
| 04 | `04-queen-dm-ready-1223x752.png` | 1223×752 | Queen DM composer ready; real greeting rendered |
| 05 | `05-queen-prompt-filled-1223x752.png` | 1223×752 | Task prompt typed into the composer |
| 06 | `06-queen-reply-streaming-1223x752.png` | 1223×752 | Turn in flight (busy) |
| 07 | `07-queen-reply-midstream-1223x752.png` | 1223×752 | Thought/tool activity during the turn |
| 08 | `08-queen-reply-complete-1223x752.png` | 1223×752 | Completed 3-step reply, `Thought · 1 tool` |
| 09 | `09-action-plan-task-panel-1223x752.png` | 1223×752 | Action Plan panel listing task #1 |
| 10 | `10-start-colony-form-1223x752.png` | 1223×752 | "Set Up a Colony" form filled |
| 11 | `11-colony-created-1223x752.png` | 1223×752 | Colony `ui_llm_e2e` created and streaming |
| 12 | `12-colony-worker-report-1223x752.png` | 1223×752 | Colony queen reports the worker result |
| 13 | `13-workers-tab-1223x752.png` | 1223×752 | Workers tab: Worker A-01 completed |
| 14 | `14-worker-execution-transcript-1223x752.png` | 1223×752 | Worker transcript and `report_to_parent` payload |
| 18 | `18-colony-plan-tasks-1223x752.png` | 1223×752 | Plan tab: task #1, `Clear done` |
| 19 | `19-dashboard-after-run-1223x752.png` | 1223×752 | Home shows 1 colony / 1 needs you |
| 20 | `20-colony-plan-tasks-1440.png` | 1440×900 | Plan tab re-captured at 1440 |
| 21 | `21-colony-workers-1440.png` | 1440×900 | Workers history re-captured at 1440 |
| 22 | `22-worker-detail-1440.png` | 1440×900 | Worker detail re-captured at 1440 |
| 23 | `23-dashboard-after-run-1440.png` | 1440×900 | Dashboard after the run at 1440 |
| 24 | `24-colony-final-1440.png` | 1440×900 | Final colony conversation at 1440 |

## Findings

Non-blocking; recorded, not fixed (product code was intentionally left at the
tested baseline so the evidence commit and binary match).

1. **`tokens_used` is lost in the worker HTTP views.** `GET
   /api/sessions/<id>/workers` returns `result.tokens_used: 0`, while
   `workers/worker_1/result.json` and the worker report event carry `38539`.
   `colonyWorkerInfoView` uses `tokensUsedFromData(result.Data)`
   (`internal/server/adapters_colony.go:111`) instead of the dedicated
   `WorkerResult.TokensUsed` (`internal/colony/worker.go:35`); the report data
   map has no `tokens_used` key. A safe fix is to prefer `result.TokensUsed` and
   fall back to the data map for older rows, plus an adapter test.
2. **English UI still prints Chinese dates.** The DM and colony headers show
   `12月3日, 0:49` / `12月3日 1:03` with `html[lang]=en`. Known locale issue from
   the 2026-12-02 run; not fixed here.
3. **Verbose production console logging.** 234 `console.log` lines for two
   conversations and panel switches. No errors, but noisy for a shipped build.
4. **Task-list 404 polling noise.** 45 handled 404s while a session has no task
   list (and for the worker-scoped fetch). The UI hides the panel correctly;
   the request pattern is still noisy.
5. **Viewport reset on navigation.** Orca returned to 1223×752 after each
   `goto`; final-state shots were re-captured at 1440×900 explicitly. This is a
   harness behavior, not a product issue. The prior 390 px mobile finding was
   not re-tested in this run.
6. **Reasoning is visible as a long `Thought` block.** The colony conversation
   renders the queen's full internal reasoning in the activity panel; useful
   for verification, verbose for production.

## Reproduction

```sh
cd /Users/mac/hive/.wt/lane-ui-llm-e2e

# 1. Build the embedded binary (frontend dist copied from the matching main
#    checkout because dist/ is a gitignored build output in this worktree)
mkdir -p go_hive/go-hive/frontend/dist
cp -R /Users/mac/hive/go_hive/go-hive/frontend/dist/. go_hive/go-hive/frontend/dist/
./go_hive/scripts/embed_ui.sh

# 2. Isolated home + real model (key stays in the environment)
HOME_DIR=/Users/mac/.hermes/profiles/omh-tui/cache/scratch/hive-ui-llm-e2e-20261203/home
mkdir -p "$HOME_DIR"
cat > "$HOME_DIR/configuration.json" <<'JSON'
{
  "llm": {
    "provider": "openai",
    "model": "deepseek-flash-1017",
    "api_base": "https://token.tokenbroad.com/v1",
    "api_key_env_var": "BROADTOKEN_API_KEY"
  },
  "stall_check": false
}
JSON

set +x
source ~/.hive-go/env
HIVE_HOME="$HOME_DIR" ./go_hive/go-hive/dist/hive-embed serve \
  --host 127.0.0.1 --port 18810 --model deepseek-flash-1017 --verbose \
  > "$HOME_DIR/server-run.log" 2>&1 &

curl -sS http://127.0.0.1:18810/api/health

# 3. Open the dashboard in Orca
orca tab create --worktree path:/Users/mac/hive/.wt/lane-ui-llm-e2e \
  --url http://127.0.0.1:18810/ --json

# 4. Replay the DOM/console/network read-back (needs the page id)
cd go_hive/docs/e2e-assets/ui-llm-e2e-20261203
ORCA_PAGE_ID=<browserPageId> BASE_URL=http://127.0.0.1:18810 \
  uv run --no-project python collect_dom.py
HIVE_HOME="$HOME_DIR" uv run --no-project python extract_server_evidence.py
```

Orca commands used: `tab create`, `goto`, `wait --load load`, `viewport`,
`snapshot --interactive`, `click`, `fill`, `keypress`, `screenshot`, `console`,
`network`, `eval`.

## Limits

- One run, one provider endpoint, one model. No fallback model or fake provider
  was used.
- The provider streams in coarse chunks, so screenshots do not catch a
  single-token partial frame; `streaming-progress.json` is the primary
  incremental-rendering evidence.
- `tokens_used` totals come from the worker's own result file/events, because
  the HTTP view drops them (finding 1).
- The extra DM opened during the final screenshot pass is not part of the
  assertions; it is why the 404 counts include a second session.
