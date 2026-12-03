# UI residuals — latest frontend (2026-12-03)

**Verdict: PASS for the scoped, safely fixable residuals.** Task-list 404
polling is gone, English dates render in English, the 390px sidebar no longer
consumes 240px, and queen-DM console chatter is removed. No console errors in
any viewport.

The honest residual is a **one-shot** task-list probe (still 404 by design)
when an empty session is first opened and again when the Action Plan panel
mounts. It is no longer a 3-second poll. Details under "Exact residual".

- Repository: `/Users/mac/hive`
- Worktree: `/Users/mac/hive/.wt/lane-ui-residual`
- Branch: `lane/ui-residual`
- Baseline: `796cb83de`
- Implementation + tests: `244c1543a`
- Binary: `go_hive/go-hive/dist/hive-embed` (`hive 1.0.27-go.1`)
- Binary SHA-256: `a84507bef91c45f75923ae113d6d5286ee31b1a7e4a38d2080972c84f9aabc36`
- Server: `127.0.0.1:18951`, isolated temp `HIVE_HOME`
  (`/Users/mac/.hermes/profiles/omh-tui/cache/scratch/hive-ui-residual-20261203/home`)
- Browser: Orca `1.4.285`, real page id `ae2474a4-44ce-4052-b7e5-251938f358de`
- No LLM turn was sent. The page opened an existing empty queen session
  (`session_20261203_010300_40117fa9`) so the residual states are deterministic.

## Before / after

Counts are machine-derived by `collect_counts.py` into `counts.json`. "Before"
is the prior real-LLM E2E run in `../ui-llm-e2e-20261203`; "after" is this run.

| Measurement | Before | After | Delta |
| --- | ---: | ---: | ---: |
| Console entries | 234 | 2 | −232 |
| Console errors / warnings | 0 / 0 | 0 / 0 | 0 |
| `[queen-dm…]` console lines | 218 | 0 | −218 |
| Network requests | 1154 | 57 (10s idle) | −1097 |
| All 404s | 45 | 1 (10s idle) | −44 |
| Task-list requests | 92 | 1 (10s idle) | −91 |
| Task-list 404s | 45 | 1 (10s idle) | −44 |
| Task-list request cadence | 3s poll (76 gaps < 3.1s) | 1 one-shot, no repeat | polling removed |

After opening the Action Plan, the page has exactly **2** task requests over
its lifetime, **67.5s apart** (page-load auto-open probe, then panel mount).
There are **0** sub-3.1s gaps, i.e. no poll. See
`counts.json → after.action_plan_open_1440.network.task_request_gaps`.

## What changed

Implementation commit `244c1543a` (10 files):

1. **Task-list 404 polling** — `src/pages/queen-dm.tsx` polled
   `tasksApi.getList(sessionId)` every 3s unconditionally "for the debug panel".
   The poll is now gated on `debug.active` from `DebugStateContext`; the panel
   flips it on mount. Idle sessions make zero task requests. The empty-state
   path is unchanged and still renders **"No tasks yet" / "The agent will create
   them as it plans."** when opened.
2. **English dates on a zh browser** — new `intlLocale(locale)` in
   `src/i18n/index.tsx`; `formatMessageTime` / `formatDayDividerLabel`
   (`src/lib/chat-helpers.ts`), chat timestamps/day dividers
   (`src/components/ChatPanel.tsx`), the session switcher
   (`src/components/QueenSessionSwitcher.tsx`), and the DM history grouping
   (`src/pages/queen-dm.tsx`) now pass the active app locale instead of
   `undefined` (which followed the host browser's `zh-CN`).
3. **390px sidebar** — `src/components/Sidebar.tsx` renders the existing 52px
   icon rail below `768px`. It is viewport-only and does not overwrite the
   persisted desktop collapse preference; the expand control is hidden on the
   narrow rail rather than leaving a dead button.
4. **queen-dm console noise** — removed the per-render log, dependency-change
   log, bootstrap console mirror, and `writeLastSession` logs. File tracing
   (`traceLoad`) is retained. No console `[queen-dm` lines remain.

No dependency changes, no LLM/provider changes, no unrelated UI changes.

## Verification

Frontend (canonical paths):

```sh
cd /Users/mac/hive/.wt/lane-ui-residual/go_hive/go-hive/frontend
NODE_ENV=test ./node_modules/.bin/vitest run
# 52 files passed; 334 passed, 7 skipped
npm run build
cd /Users/mac/hive/.wt/lane-ui-residual
./go_hive/scripts/embed_ui.sh
```

Tests added/updated:

- `src/lib/chat-helpers.test.ts` — `formatMessageTime` /
  `formatDayDividerLabel` produce `Jan`/`January` for `en-US` and `月` for
  `zh-CN`.
- `src/i18n/i18n.test.tsx` — `intlLocale` maps `en → en-US`, `zh-CN → zh-CN`.
- `src/components/Sidebar.colonyList.test.tsx` — narrow viewport renders the
  52px rail with no expanded labels or expand control.

Browser evidence (real Orca captures; see `COMMANDS.md` for exact commands):

| Viewport | Screenshot | DOM assertion |
| --- | --- | --- |
| 1440×900, EN, idle | `screenshots/01-queen-dm-en-1440.png` | `dom-1440.json`: lang `en`, sidebar 240, main 1200, dates `Dec 3, 1:03 AM` / `DECEMBER 3, 1:03 AM`, `hasChineseDate: false` |
| 1440×900, Action Plan empty | `screenshots/02-action-plan-empty-state-1440.png` | body includes `No tasks yet` and `The agent will create them as it plans.` |
| 390×844, EN | `screenshots/03-queen-dm-en-390.png` | `dom-390.json`: lang `en`, sidebar 52, main 338, same English dates, `hasChineseDate: false` |

Console (raw): `console-1440-idle.json`, `console-1440-action-plan.json`,
`console-390.json` — **2 entries total in every view, both `[SSE] opening` /
`[SSE] connected`; 0 errors, 0 warnings, 0 `[queen-dm` logs.**

Network (raw): `network-1440-idle.json`, `network-1440-action-plan.json`,
`network-390.json` — after view is **200-only except the two one-shot task-list
404s described below**. No 5xx, no failed/CORS/blocked requests.

The English date result is the direct regression proof: the same page body that
previously read `12月3日, 1:03` now reads `Dec 3, 1:03 AM` and
`DECEMBER 3, 1:03 AM` with `html[lang]=en`.

## Exact residual

1. **One-shot empty-list probes remain (2 per empty session page).** A page load
   probes the task list once to decide whether to auto-open Action Plan, and
   opening the panel probes once more to render the empty state. Both return
   `404` and are handled. They are not polling: 67.5s apart, no sub-3.1s gap.
   This is the deliberate cost of preserving empty-state/auto-open behavior;
   eliminating it would require a different API contract (e.g. embedding task
   meta in the session snapshot) and is out of scope.
2. **Worker detail was not re-exercised in this run.** The prior run's two
   `worker_1/tasks` 404s were one-shot mounts, not a 3s poll; the global
   queen-DM poll that produced 37 of 45 404s is the one fixed here. A worker
   detail view will still make its single snapshot probe.
3. **390px is an icon rail, not a mobile redesign.** The chat is usable (52px
   rail + 338px main, no overlap/clipping in the screenshot), but this is a
   desktop-first app; the Action Plan rail is still 320px if opened at 390px.
   No pixel-perfect or full responsive claim is made.
4. **No pixel-regression baseline.** Screenshots are real captures, not a
   before/after diff against a frozen visual baseline.
5. **SSE lifecycle logs remain.** Two `[SSE]` console lines are emitted per
   page load. They are lifecycle diagnostics, not the queen-DM render/deps
   noise this task targeted.

## Evidence index

- `REPORT.md` — this file
- `COMMANDS.md` — exact reproduction commands
- `counts.json`, `collect_counts.py` — before/after machine counts
- `run-meta.json` — commit, binary hash, session, browser page/viewports
- `console-*.json`, `network-*.json` — raw Orca console/network captures
- `dom-1440.json`, `dom-390.json` — raw Orca eval assertions
- `screenshots/` — 3 real Orca PNGs
- `server.log` — embedded server startup log
- `binary.sha256`, `implementation-commit.txt`
