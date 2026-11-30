# C12 call-chain residual audit — 2026-11-30

> **2026-11-30 update**: C12-A1/A2 were implemented by `lane/c12-account-preflight` (HEAD `ad7c3ca86`) and C12-T1 by `lane/c12-humanize` (HEAD `ce829b381`), then merged. G2 cleanup later removed the remaining unregistered Go colony template dead code, so C12 is now 273 = 242 ported / 21 partial / 10 out_of_scope, residual 31, call_chain 0, true_gap 0. The original audit evidence and commands below are retained as the audit snapshot.

- Lane: `lane/c12-callchain-audit`, worktree `/Users/mac/hive/.wt/lane-c12-callchain-audit`
- Code HEAD examined: `25afff2de0fd1399e7ef38b195831e0dc6c6872b` (same commit as the lane base; no code drift during the audit)
- Ledger baseline at audit start: `273 = 240 ported / 23 partial / 10 out_of_scope / 0 unported`, `residual=33`, `true_gap=0`
- Scope: the four `call_chain` residuals. The 7 `surface_reexport`, 4 `dead`, and 3 `reference_no_op` partials were reviewed only for misclassification evidence; their ledger entries were not touched.
- This lane is read-only for product code. No file under `core/`, `go_hive/go-hive/`, `contracts/`, `scripts/`, or `Makefile` was modified. Only this report is added.

## 1. Verdict

| # | Module | Ledger residual | Python anchor | Go anchor | Disposition | Actual behavior gap? |
|---|---|---|---|---|---|---|
| 1 | `core/framework/agent_loop/agent_loop.py` | `call_chain` (partial) | `agent_loop.py:722` | `internal/agentloop/loop.go:84` | **FAIL (narrow)** — reminder and cursor-persistence branches are ported and production-wired; the **strict-account preflight** and the **structured credential tool-error payload** are not. | **Yes** — 2 bounded items (C12-A1, C12-A2) |
| 2 | `core/framework/agent_loop/internals/judge_pipeline.py` | `call_chain` (partial) | `judge_pipeline.py:104` | `internal/agentloop/judge.go:218` | **PASS** — every production-reachable branch is ported; Level 1 and `mark_complete` are unreachable on both sides. | No — reclassify to `ported` |
| 3 | `core/framework/agents/queen/agent.py` | `call_chain` (partial) | `agent.py:31` | `internal/agentloop/loop_config.go:304` | **PASS** — both loop profiles are ported and tested; `queen_goal.to_prompt_context()` is the empty string, so there is no model-visible injection to port. | No — reclassify to `ported` |
| 4 | `core/framework/utils/text.py` | `call_chain` (partial) | `text.py:6` | `internal/server/routes_colonies.go:498` | **FAIL (bounded, cosmetic)** — `humanizeSlug` is a faithful port, but the Go call sites that replace Python's cross-file imports use `humanizeColonyName`, which is not `str.title()`-equivalent. | **Yes** — 1 bounded item (C12-T1) |

The ledger's four reason sentences are stale in different ways. The corrected statements:

| Module | Ledger reason (current, condensed) | Tree evidence |
|---|---|---|
| `agent_loop.py` | "preflight/reminder/persistence branches still Python-side" | Reminder hub and cursor persistence are ported and wired (`chat_reminders.go:207`, `cursor_resume.go:81`, restore callers at `colony/runtime.go:1389`, `colony/worker_reminders.go:288`, `server/chat_runtime.go:631`). Only the strict-account preflight (and the credential-error shaping) is missing. |
| `judge_pipeline.py` | "残余是 Level 2b conversation-aware judge 协议，转 conversation_judge 条目的 true_gap" | Stale: Level 2b is implemented (`conversation_judge.go`, `judge.go:241`) and `conversation_judge.py` is already `ported`. No production-reachable branch remains. |
| `queen/agent.py` | "queen_goal 的 Goal/GoalContext 面在 Go DM queen 无对应对象与 goal_context 注入" | `queen_goal` has `success_criteria=[]`, `constraints=[]`, `context={}`; `to_prompt_context()` returns `""`. The Python DM queen therefore injects nothing model-visible. Go's empty `GoalContext` is identical. |
| `text.py` | "仅因 C12 跨文件调用规则不命中（唯一引用在定义文件内），无行为缺口" | The "same file only" statement is true for **Go** (`humanizeSlug` has exactly 1 call site, in its own file), not for Python (7 production call sites in 5 modules). The Go session-meta surface uses `humanizeColonyName`, which differs on digit→letter word boundaries. |

## 2. `core/framework/agent_loop/agent_loop.py` — FAIL (narrow)

### 2.1 Python production call chain

- `_execute_tool` is defined at `core/framework/agent_loop/agent_loop.py:6538`; every real tool call reaches it from the turn loop.
- The strict-account gate is `_queen_account_preflight` (`agent_loop.py:370-437`), called at `agent_loop.py:6609` with the comment that the stdio MCP subprocess cannot see the parent's `_strict_account_mode` ContextVar.
- The gate is reachable only under `queen_strict_account_mode()`, set in production by `core/framework/server/queen_orchestrator.py:2002-2013` around `agent_loop.execute(ctx)`. The comment states the product intent explicitly: a queen has no `worker.json` profile to pin a default account, so silently picking the first credential makes the target inbox/workspace unpredictable.
- The same ambiguity is also enforced lower down: `tools/src/aden_tools/credentials/store_adapter.py:216-250` raises `AccountSelectionRequiredError` from `get()` when strict mode sees more than one Aden **or** local account.
- The tool-error converter `_build_tool_error_result` (`agent_loop.py:451-512`, called at `agent_loop.py:5687`) turns `CredentialExpiredError` into `{"error":"credential_expired", …, "reauth_url": …}` and `AccountSelectionRequiredError` into `{"error":"account_selection_required", …, "available_accounts": …}`.

### 2.2 Go production path

- The Go loop is `internal/agentloop/loop.go:84` (`AgentLoop`); tool dispatch is `executeTool` at `loop.go:1228`, which also covers background tools (`Config.BackgroundTool` branch) — the "non-background, non-preflight subset" wording at `loop.go:74-75` is a truncated, stale comment.
- Reminder branch: `ReminderHub` is a field (`loop.go:88`), bound at `loop.go:561`, fired at `loop.go:495`; production sources are registered in `internal/server/chat_reminders.go:207-240`, `internal/colony/overseer_reminders.go:89-97`, `internal/colony/worker_reminders.go:312-327`, and `internal/server/sentinel_runtime.go:185` (escalation). Together these register the Python set from `agent_loop.py:918-965`; the Go code is not a "non-preflight subset" in the way the stale comment claims.
- Persistence branch: `RestoreCursorState` (`cursor_resume.go:81`), `PersistCursorState` (`cursor_resume.go:185`), `PersistCursorStateFor` (`cursor_resume.go:201`), with production restore callers at `internal/colony/runtime.go:1389`, `internal/colony/worker_reminders.go:288`, and `internal/server/chat_runtime.go:631`.
- Preflight branch: **absent**. `grep -rn "account_selection_required" --include=*.go .` returns nothing (rc=1). `AccountSelectionRequiredError` exists only as a type + `Error()` method at `internal/credentials/models.go:430,437` and is never constructed. There is no strict-account mode anywhere in the Go tree.
- With no alias, the integration runtime falls back to the module's own token: `internal/tools/integrations/oauth.go:190-195` (`accountToken` → `moduleToken`), and `internal/tools/integrationkit/registry.go:162-168` only sets an alias when the action declares `account` and the model supplied one. If the fallback token is missing, the call returns a plain `"<tool> credentials not configured"` map (`internal/tools/integrationkit/rest.go:231-236`).
- The Go prompt does carry the soft guidance (`internal/pipeline/accounts_prompt.go:61`: "When a provider below has multiple accounts, ask the user which one to use … do not guess"), matching `core/framework/orchestrator/prompting.py:126`. But the hard gate that turns an omission into `account_selection_required` is missing.

Reachability: the trigger condition is reachable in Go production. The session credential view supports multiple accounts per provider (`internal/credentials/adapter.go:36-133` merges Aden and local accounts; `AccountToken` resolves per alias), and the DM queen's tool surface is built through `internal/cli/session_tools.go:158` (`SetAccountSource(newSessionAccountSource(home))`), which the chat sessions use (`NewChatRuntime` is constructed only from `internal/cli/loader_preloaded_session.go:209` and `loader_session_runtime.go:48`, with `Execute: tools.Execute`). A DM queen with two authorized Google accounts that calls Gmail without `account=` therefore gets the default/env token (or "credentials not configured") in Go, where Python returns `account_selection_required` and tells the model to ask the user.

The branch is not dead on the Python side: `queen_strict_account_mode()` is a production context manager, and the only reason the preflight exists (stdio MCP) is architectural, not product-specific. The product behavior it protects — never guess among multiple accounts — applies to the Go in-process tool surface equally.

### 2.3 Tests run

`go test ./internal/agentloop` passes in full (7.367s), including the reminder/cursor/background/budget tests. `go test ./internal/credentials` passes (1.346s). `go test ./internal/tools/integrations -run 'AccountAlias|InstalledRegistryReadsTargetAccountSource'` passes (0.500s). None of these asserts the missing gate; the existing account tests cover explicit aliases and unresolved aliases only.

### 2.4 Disposition

Keep the ledger row `partial` / `call_chain`, but replace the reason: the only missing production branches are (a) the strict-account preflight and (b) the `credential_expired` / `account_selection_required` tool-result shaping. Reminders and persistence should be removed from the reason and can be cited as ported evidence in the same row.

## 3. `core/framework/agent_loop/internals/judge_pipeline.py` — PASS

### 3.1 Python production call chain

`judge_turn` (`judge_pipeline.py:42-145`) has these branches:

| Level | Branch | Line |
|---|---|---|
| 0 | `mark_complete_flag` → ACCEPT | 73 |
| 0 | `ctx.agent_spec.skip_judge` → RETRY, no feedback | 76 |
| 1 | custom `judge` → `judge.evaluate(context)`; RETRY without feedback gets "Custom judge returned RETRY." | 81-96 |
| 2 | `tool_results` non-empty → silent RETRY | 101 |
| 2 | missing output keys → RETRY "Task incomplete…" | 106 |
| 2 | all keys nullable and none set → RETRY set_output hint | 120 |
| 2b | `success_criteria and ctx.llm` → conversation judge; non-ACCEPT keeps the action + fallback "Phase criteria not met." | 127-143 |
| 2 | otherwise ACCEPT, feedback `""` | 145 |

Production reachability:

- `mark_complete_flag` is always `False`: the only `judge_turn` call site is `agent_loop.py:6227-6228`.
- Level 1 is not reachable in production: all 5 production `AgentLoop(...)` constructions omit `judge=` (`colony_runtime.py:1477,2322`, `queen_orchestrator.py:1640`, `node_worker.py:592-594` passes `judge=None`, `orchestrator.py:764-766` passes `judge=None`). `self._judge` therefore stays `None`; the remaining two grep hits are the class definition and the `core/hive/__init__.py` docstring example.
- `skip_judge` is only set on queen specs (`queen_orchestrator.py:1665`, `agents/queen/nodes/__init__.py:772`).
- `SubagentJudge` (`judge_pipeline.py:15-39`) has no production consumer; `core/tests/test_subagent.py:1-5` states the subagent architecture is gone and only the class survives for tests.

### 3.2 Go production path

- `shouldJudge` (`judge.go:142-168`) implements Level 0: `SkipJudge` → false, no evaluation; natural stop / tool failure / `JudgeEveryNTurns` cadence otherwise.
- `runJudgeStep` (`loop_judge.go:20-37`) calls `evaluateJudge` for tool turns; `settleTextOnlyTurn` (`worker_stall.go:127-213`) handles natural stops and text-only turns, including the worker-stall branches and the queen `skip_judge` path (returns success at `worker_stall.go:212`).
- `evaluateJudge` (`judge.go:188-233`) implements Level 2: `Judge == nil && len(records) > 0` → silent RETRY; `implicitOutputKeyVerdict` (`judge.go:298-346`) handles missing keys, all-nullable/none-set, ACCEPT, or hand-off; `evaluateConversationJudge` (`judge.go:241-268`) is Level 2b and maps non-ACCEPT to RETRY with the "Phase criteria not met." fallback.
- `judge.go` is cross-file referenced by `loop_judge.go:25` and `worker_stall.go:161`, so the C12 caller rule for a `ported` row is satisfied.
- `implicitOutputKeyVerdict` order matches the Python Level 2 order exactly (tool records → missing → all-nullable → accept/hand-off), and the feedback strings use `pyStringListRepr` to match Python's list repr.

### 3.3 Tests run

`go test ./internal/agentloop -run 'TestAMessage|TestExecuteTurnAppliesLoopContextLimits|TestImplicitJudge|TestJudge|TestConversationJudge|TestOutputAccumulator' -count=1 -v` → PASS, 0.461s. This covers `judge_test.go`, `judge_output_keys_test.go`, `judge_j2_parity_test.go`, `conversation_judge_test.go`, and the ledger's `loop_context_limits_test.go` and `loop_midturn_test.go`. `TestConversationJudgeQueenSkipJudgeStaysOff` explicitly asserts the queen's static path spends no judge LLM call.

### 3.4 Latent note (not a current gap)

If `ConfigureJudge` ever gains a production caller, Go's ordering diverges from Python: with `Judge != nil`, output keys present, and tool records in the turn, `implicitOutputKeyVerdict` returns a silent RETRY before the custom judge runs (`judge.go:298-304`), whereas Python's Level 1 calls the custom judge first and never reaches Level 2. Today `ConfigureJudge` is referenced only by `judge_test.go:376-397`; the test comment calling it "the Go production wiring entry point" is inaccurate. Keep this as a guard test when the seam is wired.

### 3.5 Disposition

Reclassify to `ported`. Remove the residual reason: Level 2b is no longer a residual, and Level 1 / `mark_complete` are dead API surfaces on both sides, not port gaps.

## 4. `core/framework/agents/queen/agent.py` — PASS

### 4.1 Python production call chain

`agent.py` contains exactly three behavior units:

- `queen_goal = Goal(id="queen-manager", name="Queen Manager", description=..., success_criteria=[], constraints=[])` (`agent.py:11-17`).
- `queen_loop_config` (`agent.py:20-26`): `max_iterations=999_999`, `tool_call_budget=30`, `max_context_tokens=180_000`; the hard stop is the default multiple 5 → 150.
- `queen_colony_loop_config` (`agent.py:31-36`): `max_iterations=999_999`, `tool_call_budget=50`, `tool_call_hard_multiple=10`, `max_context_tokens=180_000`; hard stop 500.

`queen_goal` is imported once by `queen_orchestrator.py:514` and used once in production at `queen_orchestrator.py:1674` as `goal_context=queen_goal.to_prompt_context()`. Its projection is the empty string because all three projection inputs are empty (`core/framework/schemas/goal.py:88-90`). The DM queen passes no `Goal` object; the colony overseer does pass `goal=self._goal` (`colony_runtime.py:2335`), but `AgentContext.goal` has no production reader in `core/framework` (grep for `ctx.goal` / `context.goal` lands only on the Sentinel park-context fields; the Sentinel goal comes from the task-store meta at `agent_loop.py:1030-1032`).

### 4.2 Go production path

- `QueenLoopConfig()` (`internal/agentloop/loop_config.go:285-296`) and `ColonyQueenLoopConfig()` (`loop_config.go:304-309`) encode the same 30/150 and 50/500 envelopes and inherit `DefaultLoopConfig`'s 180_000 context window (`loop_config.go:210`). Production callers: `internal/colony/overseer_loop_config.go:19` and the chat loop config used by `internal/server/chat_runtime.go:623`.
- The DM queen's `AgentContext` (`internal/server/chat_runtime.go:548-583`) sets no `GoalContext`. That is correct: Go's `GoalContext` is injected into the initial message only when non-empty (`loop.go:552-553`), and the Python reference value is empty.
- The colony overseer intentionally keeps `GoalContext` empty (`internal/colony/decision_runtime.go:100-110`), matching upstream `start_overseer`'s `goal_context=""` (`colony_runtime.py:2334`). Workers do receive the goal (`colony_runtime.py:1573` vs `decision_runtime.go:108-110`), which is the only place the reference injects it.

### 4.3 Tests run

`go test ./internal/agentloop -run 'TestQueenLoopProfilesMatchUpstreamBudgets' -count=1 -v` → PASS. This test pins both profiles and the 180k window, and asserts `toolBudgetLimits()` returns (30,150) and (50,500). `TestExecuteTurnAppliesLoopContextLimits` also passes.

### 4.4 Disposition

Reclassify to `ported`. The Goal/GoalContext "missing object" is a reference no-op: the only production projection is `""`; the Go DM queen's empty context is behaviorally identical, and the overseer/worker split matches upstream exactly.

## 5. `core/framework/utils/text.py` — FAIL (bounded, cosmetic)

### 5.1 Python production call chain

`humanize_slug` (`text.py:6-13`) is `slug.replace("_", " ").title()`. It has **7 production call sites in 5 modules**, plus the `framework.utils` re-export:

| Call site | Purpose |
|---|---|
| `core/framework/host/worker.py:373-375` | worker browser profile display label (`profile_display_name`) |
| `core/framework/server/routes_sessions.py:638` | colony fork session `meta.json` `agent_name` |
| `core/framework/server/session_manager.py:369,1261` | session metadata `name` / `agent_name` |
| `core/framework/server/routes_execution.py:2070,2291` | destination metadata `agent_name` |
| `core/framework/server/queen_orchestrator.py:1572-1574` | queen `profile_display_name` prefix |

The ledger's "唯一引用在定义文件内" refers to the Go side, not Python.

### 5.2 Go production path

- `humanizeSlug` (`internal/server/routes_colonies.go:498-515`) is a faithful port, including Python `str.title()`'s letter/non-letter word boundaries. It has exactly one call site, `routes_colonies.go:478` (worker.json scaffold name), in the same file — that is why the C12 caller rule rejects `ported`.
- The session-meta surfaces that Python feeds with `humanize_slug` are fed in Go by `humanizeColonyName` (`internal/cli/loader.go:935-944`), with 3 production call sites: `internal/cli/colony_pivot_lean.go:303`, `loader.go:873`, `internal/cli/colony_fork_seed.go:177`.
- `humanizeColonyName` uppercases the first byte of each underscore-separated word and lowercases the rest. It is **not** equivalent to `str.title()` when a letter follows a digit inside a word: `str.title()` treats the digit as a non-letter boundary, so the next letter is uppercased; `humanizeColonyName` only looks at the first byte.
- The two profile-label call sites (`worker.py:375`, `queen_orchestrator.py:1574`) have no Go producer at all: `profile_display_name` is a recognized execution-context key (`internal/tools/mcp.go:116`, `internal/tools/mcp_registry.go:714`) but no production path assigns it (`SetExecutionContext`/`SetSessionContext` are referenced only from tests).

### 5.3 Evidence (executed)

Python (real module):

```text
09_hubspot_parteners -> 09 Hubspot Parteners
2fa_rollout -> 2Fa Rollout
team_2alpha -> Team 2Alpha
abc1def -> Abc1Def
```

Go (verbatim copies of the two cited function bodies, run as a scratch probe because both helpers are unexported and this lane is read-only):

```text
09_hubspot_parteners     humanizeSlug="09 Hubspot Parteners" humanizeColonyName="09 Hubspot Parteners"
2fa_rollout              humanizeSlug="2Fa Rollout"          humanizeColonyName="2fa Rollout"
team_2alpha              humanizeSlug="Team 2Alpha"          humanizeColonyName="Team 2alpha"
abc1def                  humanizeSlug="Abc1Def"              humanizeColonyName="Abc1def"
```

All four names are legal under the repo's `^[a-z0-9_]+$` colony validation (`core/framework/server/routes_sessions.py:307`, `internal/server/routes_colonies.go:107-118`). The divergence is user-visible: `internal/server/routes_session_detail.go:65,84` returns `meta["agent_name"]`, and `colony_pivot_lean.go:303` writes the fork response's `agent_name`.

### 5.4 Tests run

`go test ./internal/server -run 'TestColony|TestSessionDetail|TestSessionHistory' -count=1` → ok, 0.692s.
`go test ./internal/cli -run 'TestCreateColonyFromSourceDMFWritesForkMetadata|TestCreateColonyFromSourceCopiesQueenSessionAndRewritesMeta' -count=1 -v` → both PASS, 0.857s. The metadata test only asserts the ASCII all-lowercase case (`agent_name == "Forked"`), so it does not catch the digit-boundary case.

### 5.5 Disposition

The `text.py` function itself is ported faithfully as `humanizeSlug`; the C12 anchor is a caller-rule artifact. But the residual is **not only** an artifact: the Go call sites that replace the Python cross-file imports use a divergent clone. Keep `partial` / `call_chain`, correct the reason, and schedule C12-T1. After C12-T1, the row can be re-pointed to `internal/cli/loader.go:935` (which has non-test cross-file callers) and moved to `ported` without a rule exception.

## 6. Smallest bounded implementation items (not implemented in this lane)

### C12-A1 — Strict-account preflight for the queen tool surface

- **Where:** the DM queen's tool executor seam, i.e. the function passed to `NewAgentLoop` at `internal/server/chat_runtime.go:623` (or the equivalent session-catalogue executor in `internal/cli/session_tools.go`), because that is where the queen-session flag, the `tools.AccountSource`, and the tool→credential map are all available without importing `internal/credentials` into `internal/agentloop`.
- **Inputs:** a per-session `strictAccount` bool set where the DM queen session is built (`internal/server/chat_runtime.go:548`), `credentials.GeneratedToolProviderMap` (tool → credential id), and the session `AccountSource`.
- **Rule:** if `strictAccount && tool is credential-bound && input["account"] is empty && len(source.Accounts(provider)) > 1`, return a `ToolResult` whose content is the JSON payload `{"error":"account_selection_required","credential_id":…,"provider":…,"available_accounts":[{"alias":…,"identity":…}],"message":…,"instructions":…}`, `IsError: true`, and do not call the model-facing tool implementation. Count Aden and local accounts together, as `adapter.go:36-133` already does.
- **Why bounded:** one predicate + one payload builder + one wiring flag; no store, schema, or generator change.
- **Acceptance test:** a Go test `TestQueenStrictAccountPreflightRequiresAlias` in the package that owns the executor, with a fake `AccountSource` returning two accounts for `google` and a credential-bound tool whose implementation records calls: (a) strict on, no `account` → the JSON error with `error=account_selection_required` and 2 `available_accounts`, implementation not called; (b) strict on, `account="work"` → implementation called with work's token; (c) strict off, no `account` → current fallback unchanged; (d) one account, strict on, no `account` → current fallback unchanged. Mirror Python's `tools/tests/test_credentials_tool.py::test_strict_mode_counts_local_accounts` for the local-account count.

### C12-A2 — Structured credential tool-error payload

- **Where:** `internal/agentloop/loop_executor.go:59-62` and `:79-81`, where an executor error is currently flattened to `err.Error()`; the Python anchor is `_build_tool_error_result` (`agent_loop.py:451-512`, call at `:5687`).
- **Rule:** if `errors.As(err, &expired)` matches a `*credentials.CredentialExpiredError`, return the JSON `credential_expired` payload with `credential_id`, `provider`, `alias` (when set) and `reauth_url` (from `HelpURL`). The `account_selection_required` half follows from C12-A1, which already returns the payload before the executor runs.
- **Acceptance test:** a loop test with an executor returning a `*credentials.CredentialExpiredError`; assert the model-visible `ToolResult.Content` parses as JSON with `error=credential_expired` and the `reauth_url`, instead of a raw message. Keep the existing OAuth-refresh map shape (`internal/tools/integrationkit/oauth.go:92-100`) unchanged.

### C12-T1 — Make the session display-name helper `str.title()`-equivalent

- **Where:** `internal/cli/loader.go:935-944` (`humanizeColonyName`). Replace the per-word `ToUpper(word[:1]) + ToLower(word[1:])` with the same rune walk used by `humanizeSlug` (`internal/server/routes_colonies.go:498-515`), or extract that walk into a shared package so the two helpers cannot drift again.
- **Acceptance test:** table test over `09_hubspot_parteners` → `09 Hubspot Parteners`, `2fa_rollout` → `2Fa Rollout`, `team_2alpha` → `Team 2Alpha`, `abc1def` → `Abc1Def`, plus the existing `forked` → `Forked` assertion in `internal/cli/colony_fork_seed_test.go:298` staying green.
- **Related (separate, not part of this residual):** `profile_display_name` is never produced in Go (worker/queen browser labels). That is a browser-bridge context gap, not a `text.py` function gap.

## 7. Adjacent partials — misclassification review

No ledger entry was changed. Spot checks:

| Bucket | Entry | Check | Misclassification evidence |
|---|---|---|---|
| `surface_reexport` | `core/framework/__init__.py`, `agent_loop/__init__.py`, `agents/queen/__init__.py`, `credentials/__init__.py`, `host/__init__.py`, `llm/__init__.py`, `orchestrator/__init__.py` | Read each file: imports/`__getattr__`/`__all__` only; no behavior unit. | None. |
| `dead` | `agents/__init__.py` (`list_framework_agents`) | `grep -rn "list_framework_agents" --include=*.py core` → definition only. | None. |
| `dead` | `agents/queen/config.py` (`RuntimeConfig`, `default_config`) | Only re-exported by `agents/queen/__init__.py:4`; no production reader. | None. |
| `dead` | `tasks/tools/register.py` (`register_task_tools`) | Callers are only `core/framework/tasks/tests/*`; Go `RegisterTaskTools` likewise has no production caller. | None. |
| `dead` | `tools/queen_lifecycle/context.py` (`QueenToolContext`) | Only re-exported by `queen_lifecycle/__init__.py:8`; no production reader. | None. |
| `reference_no_op` | `cloud_sync_hooks.py` | `core/framework/cloud_sync.py` does not exist in this checkout, so `schedule_push` swallows the import error and returns; Go `SchedulePush` is the same no-op seam. | None (the production callers in `routes_queen_tools.py:574,670` and `routes_prompts.py:104` are real, but the reference behavior is still a no-op here). |
| `reference_no_op` | `orchestrator/goal.py` vs `schemas/goal.py` | Near-duplicate Pydantic models; same fields, different docstrings/comments. Go has one `schemas/goal.go`. | None. |
| `reference_no_op` | `schemas/goal.py` | Schema-only module; Go has `internal/schemas/goal.go`; the residual notes the one Go-side extension in `goal_eval.go`. | None. |

## 8. Commands and raw exits

All Go commands were run from `/Users/mac/hive/.wt/lane-c12-callchain-audit/go_hive/go-hive` with `CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod`. All Python commands were run from `/Users/mac/hive/.wt/lane-c12-callchain-audit` with `PYTHONPATH=core:tools/src` and the repo's `uv` toolchain.

```text
$ cd /Users/mac/hive/.wt/lane-c12-callchain-audit/go_hive/go-hive
$ CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go test ./internal/agentloop \
    -run 'TestAMessage|TestExecuteTurnAppliesLoopContextLimits|TestImplicitJudge|TestJudge|TestConversationJudge|TestOutputAccumulator' \
    -count=1 -v
--- PASS: TestJudgeAcceptEndsTurn
--- PASS: TestJudgeRetryRunsOneMoreTurn
--- PASS: TestJudgeEscalateStopsTurnAndWritesEvent
--- PASS: TestJudgeWithoutCriteriaIsNeverCalled
--- PASS: TestJudgeLevel2bRunsByDefaultWithCriteria
--- PASS: TestJudgeLevel2bIsOffWithoutAnLLM
--- PASS: TestJudgeRunsEveryNTurns
--- PASS: TestJudgeRunsOnToolFailure
--- PASS: TestJudgeVerdictEventCarriesUpstreamFields
--- PASS: TestImplicitJudgeAcceptsWhenOutputKeysAlreadySet
--- PASS: TestImplicitJudgeSilentRetryAfterToolBatch
--- PASS: TestImplicitJudgeAllNullableNoValueRetries
--- PASS: TestOutputAccumulatorScansSuccessfulSetOutputCalls
--- PASS: TestExecuteTurnAppliesLoopContextLimits
--- PASS: TestAMessageSentWhileAToolRunsIsReadOnTheNextCall
--- PASS: TestAMessageMidTurnGetsTheContextATurnsFirstMessageGets
--- PASS: TestAMessageSentDuringTheResponseStopsItsToolFromWaiting
PASS
ok  	github.com/shark2202/go_hive/go-hive/internal/agentloop	0.461s
EXIT=0
```

```text
$ CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go test ./internal/agentloop -count=1
ok  	github.com/shark2202/go_hive/go-hive/internal/agentloop	7.367s
EXIT=0

$ CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go test ./internal/agentloop -run 'TestCursor|TestRestoredToolCallCount|TestToolBudgetCheckpointReminderIsInjected|TestSessionStartReminderReachesTheModel|TestPostToolUseReminderRidesTheToolResult' -count=1
ok  	github.com/shark2202/go_hive/go-hive/internal/agentloop	0.911s
EXIT=0

$ CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go test ./internal/agentloop -run 'TestBackground' -count=1
ok  	github.com/shark2202/go_hive/go-hive/internal/agentloop	0.304s
EXIT=0

$ CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go test ./internal/agentloop -run 'TestQueenLoopProfilesMatchUpstreamBudgets' -count=1 -v
--- PASS: TestQueenLoopProfilesMatchUpstreamBudgets (0.00s)
PASS
ok  	github.com/shark2202/go_hive/go-hive/internal/agentloop	0.436s
EXIT=0
```

```text
$ CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go test ./internal/server -run 'TestColony|TestSessionDetail|TestSessionHistory' -count=1
ok  	github.com/shark2202/go_hive/go-hive/internal/server	0.692s
EXIT=0

$ CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go test ./internal/cli -run 'TestCreateColonyFromSourceDMFWritesForkMetadata|TestCreateColonyFromSourceCopiesQueenSessionAndRewritesMeta' -count=1 -v
--- PASS: TestCreateColonyFromSourceCopiesQueenSessionAndRewritesMeta (0.13s)
--- PASS: TestCreateColonyFromSourceDMFWritesForkMetadata (0.07s)
ok  	github.com/shark2202/go_hive/go-hive/internal/cli	0.857s
EXIT=0
[noise] [SKILL_NAME_MISMATCH] from ~/.agents/skills/*.md (host environment, not repo state)
```

```text
$ CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go test ./internal/credentials -count=1
ok  	github.com/shark2202/go_hive/go-hive/internal/credentials	1.346s
EXIT=0

$ CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go test ./internal/tools/integrations -run 'AccountAlias|InstalledRegistryReadsTargetAccountSource' -count=1
ok  	github.com/shark2202/go_hive/go-hive/internal/tools/integrations	0.500s
EXIT=0
```

```text
$ PYTHONPATH=core:tools/src uv run --no-project python3 -m pytest core/tests/test_subagent.py -q
....                                                                     [100%]
4 passed in 0.35s
EXIT=0

$ PYTHONPATH=core:tools/src uv run --no-project python3 -m pytest tools/tests/test_credentials_tool.py -q -k "strict_mode"
.                                                                        [100%]
1 passed, 19 deselected in 1.32s
EXIT=0
```

```text
$ PYTHONPATH=core:tools/src uv run --no-project python3 -c "from framework.utils.text import humanize_slug; [print(s, '->', humanize_slug(s)) for s in ['09_hubspot_parteners','2fa_rollout','team_2alpha','abc1def']]"
09_hubspot_parteners -> 09 Hubspot Parteners
2fa_rollout -> 2Fa Rollout
team_2alpha -> Team 2Alpha
abc1def -> Abc1Def
EXIT=0

$ cd /Users/mac/.hermes/profiles/omh-tui/cache/scratch/humanize_probe && GO111MODULE=off go run main.go
09_hubspot_parteners     humanizeSlug="09 Hubspot Parteners" humanizeColonyName="09 Hubspot Parteners"
2fa_rollout              humanizeSlug="2Fa Rollout"          humanizeColonyName="2fa Rollout"
team_2alpha              humanizeSlug="Team 2Alpha"          humanizeColonyName="Team 2alpha"
abc1def                  humanizeSlug="Abc1Def"              humanizeColonyName="Abc1def"
EXIT=0
```

```text
$ PYTHONPATH=core:tools/src uv run --no-project python3 -c "from framework.agents.queen.agent import queen_goal; print(repr(queen_goal.to_prompt_context()))"
goal_context= ''
EXIT=0
```

```text
$ grep -rn "AccountSelectionRequiredError" --include=*.go .
./internal/credentials/models.go:430:type AccountSelectionRequiredError struct {
./internal/credentials/models.go:437:func (e *AccountSelectionRequiredError) Error() string { return e.msg }
rc=0

$ grep -rn "account_selection_required" --include=*.go .
rc=1

$ grep -rni "strict.*account\|account.*strict" --include=*.go .
./internal/cli/cred.go:349:  ... "restrict to one connected-account alias"
rc=0
```

```text
$ cd /Users/mac/hive/.wt/lane-c12-callchain-audit
$ PYTHONPATH=core:tools/src uv run --no-project python3 scripts/check_module_inventory.py --check
module-inventory: total=273 registered=273 unregistered=0 ported=240 partial=23 out_of_scope=10 unported=0 residual=33 (call_chain=4,surface_reexport=7,dead=4,graph_era=15,reference_no_op=3,true_gap=0)
verdict=PASS
EXIT=0

$ PYTHONPATH=core:tools/src uv run --no-project python3 scripts/check_c12_residuals.py
c12-residuals: total=273 partial=23 out_of_scope=10 residual=33 (call_chain=4,surface_reexport=7,dead=4,graph_era=15,reference_no_op=3,true_gap=0)
verdict=PASS
EXIT=0
```

## 9. Limits and blockers

- Did not run full `make ci`; this lane only runs focused package tests and the C12 gates, per the lane brief.
- `humanizeSlug` / `humanizeColonyName` are unexported and the lane is read-only, so the comparison used a scratch program with the two function bodies copied verbatim from the cited lines. The Go outputs above are from that probe, not from a package test. A follow-up lane should add the C12-T1 table test inside `internal/cli`, which then protects the real function.
- The `internal/cli` tests emit `SKILL_NAME_MISMATCH` warnings from `~/.agents/skills/` (host environment). They do not affect the exit code; the two fork tests pass.
- No real multi-account credential fixture was exercised end to end. C12-A1's reachability argument is static: the store/source support multiple accounts, the queen session installs the source, and the only missing piece is the predicate.
- The ledger was not edited. If the owner accepts these dispositions, the recommended ledger edits are: reclassify `judge_pipeline.py` and `agents/queen/agent.py` to `ported`; rewrite the `agent_loop.py` and `text.py` residual reasons; leave `true_gap` at 0 until C12-A1/C12-T1 are scheduled (C12-A1 is the only user-visible non-cosmetic item).
