# Hive Go dashboard — real-browser UI E2E (2026-12-02)

**Verdict: PASS, no blocking UI defects.**

- Repository: `/Users/mac/hive` (worktree `/Users/mac/hive/.wt/lane-ui-e2e`)
- Branch: `lane/ui-e2e`
- Baseline / tested revision: `0aff7b13d6db1e46cd2dbd3f5c66aa66541850d6` (same as `main` when tested)
- Binary: `go_hive/go-hive/dist/hive-embed` (`hive 1.0.27-go.1`, `-tags embed_ui`)
- Binary SHA-256: `28bd3d873aa511b0b9761be39b23d62754c383275263fff46d4c69ef8308e528`
- Browser: Orca `1.4.285`, built-in Chromium browser, 1440×900 desktop and 390×844 mobile emulation
- Backend: `hive serve --port 18787 --host 127.0.0.1 --colony ui_e2e_main --colony ui_e2e_side`
- Isolated home: `/Users/mac/.hermes/profiles/omh-tui/cache/scratch/hive-ui-e2e-20261202/home`
- Dashboard served from the embedded `go_hive/go-hive/frontend/dist` staged from the matching `main` checkout (frontend `dist/` is a gitignored build output).

No product behavior was changed; this run is verification only.

## Pages checked

| Page | URL | Viewport | Screenshot | Result |
| --- | --- | --- | --- | --- |
| Dashboard home (zh first paint) | `http://127.0.0.1:18787/#/` | 1223×752 | `screenshots/01-dashboard.png` | PASS |
| Dashboard home (EN, tour dismissed) | `http://127.0.0.1:18787/#/` | 1440×900 | `screenshots/02-dashboard-en-1440.png` | PASS |
| Colony session view (Data) | `http://127.0.0.1:18787/#/colony/ui-e2e-main` | 1440×900 | `screenshots/03-colony-main-1440.png` | PASS |
| Colony · Workers tab | same | 1440×900 | `screenshots/04-colony-workers-1440.png` | PASS |
| Colony · Plan tab | same | 1440×900 | `screenshots/05-colony-plan-1440.png` | PASS |
| Colony · Automations tab | same | 1440×900 | `screenshots/06-colony-automations-1440.png` | PASS |
| Queen DM | `http://127.0.0.1:18787/#/queen/queen_growth` | 1440×900 | `screenshots/07-queen-dm-1440.png` | PASS |
| Queen profile · Persona | `http://127.0.0.1:18787/#/queen/queen_growth/profile` | 1440×900 | `screenshots/08-queen-profile-1440.png` | PASS |
| Queen profile · Mind (contents nav) | same | 1440×900 | `screenshots/09-queen-profile-mind-1440.png` | PASS |
| Queen profile · Memory (contents nav) | same | 1440×900 | `screenshots/10-queen-profile-memory-1440.png` | PASS |
| Colony session view (second colony) | `http://127.0.0.1:18787/#/colony/ui-e2e-side` | 1440×900 | `screenshots/11-colony-side-session-1440.png`, `screenshots/14-colony-side-1440.png` | PASS |
| Dashboard home · mobile | `http://127.0.0.1:18787/#/` | 390×844 (mobile emulation) | `screenshots/12-dashboard-mobile-390.png` | PASS with non-blocking responsive note |
| Org chart | `http://127.0.0.1:18787/#/org-chart` | 1440×900 | `screenshots/13-org-chart-1440.png` | PASS |
| Colony session view with a rendered user message | `http://127.0.0.1:18787/#/colony/ui-e2e-main` | 1440×900 | `screenshots/15-colony-session-message-1440.png` | PASS |

Session IDs observed from `/api/sessions` and the UI SSE console:

- `ui_e2e_main` → `session_20261202_211731_92c01e29`
- `ui_e2e_side` → `session_20261202_211731_b52284b5`

## DOM assertions

`dom-assertions.json` contains the full per-page read-back. Highlights:

- Home: `title="Hive"`, `h1="Hey there, what can I help you with?"`, sidebar lists both colonies and all six active queens, `document.scrollWidth == innerWidth` (no horizontal overflow).
- Colony main: `h1="Ui E2E Main"`, queen badge `Head of Technology`, tabs `Data / Plan / Automations / Workers`, empty states for data/workers, conversation composer present.
- Colony side: `h1="Ui E2E Side"`, Data tab rendered (`No data recorded yet`).
- Tab interaction: clicking `Workers` changed the panel to `No workers spawned yet`; `Plan` showed `Tasks 0 / 0` and `No tasks yet`; `Automations` showed `Sentinel is watching` and `Put this colony on a schedule`. All three tab states render without overlap.
- Queen DM: `h1="Steve Jobs"`, `Head of Growth`, `Action Plan`, `Start Colony`, conversation composer and model-setup banner.
- Queen profile: `h1="Steve Jobs"`, dossier header `QUEEN DOSSIER // queen_growth`, stats `MEMORIES 0`, `CHATS 1`, `MODEL claude-sonnet-5-5`, contents nav `01 Persona … 06 Colonies`, regions `Who she is / What she has become / How she thinks / What she remembers / What she can do / Where she leads`.
- Contents nav interaction: clicking `03 Mind` scrolled the dossier container to `scrollTop=1659`, placing `How she thinks` at `top=136`; clicking `04 Memory` left `What she remembers` visible at `top=468`. The page reports `page: "unchanged"` because only the inner scroll container moves — this is working navigation, not an inert control.
- Org chart: heading `Org Chart`, subheading `6 queens · 2 colonies`, six queen cards, connector lines, colony chip `Ui E2E Side` under Steve Jobs.
- Keyboard navigation: focusing the sidebar link `Ui E2E Main` and pressing `Enter` changed the hash to `#/colony/ui-e2e-main` and rendered `h1="Ui E2E Main"`.
- Language toggle: clicking `EN` on the Chinese first paint changed `html[lang]` to `en` and localized the headline/sidebar (`New Chat`, `Org Chart`, `COLONIES`, `QUEEN BEES`).
- Session transcript: recording a user message through the public route and reloading rendered the bubble, timestamp, and conversation divider (`E2E probe: this user message should render in the session view.`).

## Console and network

Evidence: `console.json`, `network.json`, `dom-assertions.json`, `server-run.log`.

- Console: **0 errors, 0 warnings, 0 page errors** across the seven assertion navigations. 106 `console.log` entries were recorded; they are SSE lifecycle lines (`[SSE] opening/connected`) and `queen-dm` bootstrap/render diagnostics. No uncaught exceptions.
- Network: 387 recorded requests — 369 × `200`, 7 × `304`, **11 × `404`**.
- Every 404 is `GET /api/sessions/{id}/tasks` before a session has a task list. This is an explicitly handled empty state: `frontend/src/api/tasks.ts` documents the 404 and returns `null` so the task panel hides until the first `task_create`. Not a failed feature.
- No `5xx`, no blocked requests, no failed asset loads, no CORS errors.
- Expected backend warnings only: no LLM API key configured for the fixture colonies (`colony runtime unavailable ... no API key configured`), so chat is intentionally in the "No AI model yet" state.

## Findings (non-blocking)

1. **Mobile 390 layout is desktop-first.** `aside` stays 240 px and `main` gets 150 px; the prompt card and lower map stats are clipped by the viewport even though there is no document-level horizontal scroll. If mobile is in scope, the sidebar needs a collapsed/overlay mode. Evidence: `12-dashboard-mobile-390.png` (aside 240 px, main 150 px, `innerWidth=390`, `scrollWidth=390`).
2. **English UI shows Chinese date strings.** With the app in EN, the session divider reads `12月2日, 21:25` and the queen DM date dropdown reads `12月2日 21:20`. The frontend calls `toLocaleDateString()` / `toLocaleTimeString()` without the app locale. Cosmetic i18n inconsistency.
3. **Verbose production console logging.** `queen-dm.tsx` emits bootstrap/render diagnostics via `console.log` on every render (27 lines for one DM navigation). Not an error, but noisy for a shipped dashboard.
4. **Fixture caveat, not a product defect.** The fixture's `ui_e2e_main` was created under `queen_technology`, which this fresh home treats as inactive; the dashboard correctly surfaces it under "Colonies whose queen is no longer active". The org-chart header says `2 colonies` while only the active `ui_e2e_side` chip renders. Re-test with an active queen before treating the count/chip difference as a bug.

## Reproduction

```sh
# 1. Stage the matching built dashboard (read-only source from main) and build
cd /Users/mac/hive/.wt/lane-ui-e2e/go_hive/go-hive
mkdir -p frontend/dist internal/server/uiembed/dist
cp -R /Users/mac/hive/go_hive/go-hive/frontend/dist/. frontend/dist/
cp -R /Users/mac/hive/go_hive/go-hive/frontend/dist/. internal/server/uiembed/dist/
CGO_ENABLED=0 go build -trimpath -tags embed_ui -o dist/hive-embed ./cmd/hive

# 2. Seed two minimal colonies in an isolated home, then start the server
export HIVE_HOME=/Users/mac/.hermes/profiles/omh-tui/cache/scratch/hive-ui-e2e-20261202/home
./dist/hive-embed serve --port 18787 --host 127.0.0.1 \
  --colony ui_e2e_main --colony ui_e2e_side

# 3. Open in Orca's built-in browser (from this worktree)
orca tab create --worktree path:/Users/mac/hive/.wt/lane-ui-e2e \
  --url http://127.0.0.1:18787/ --json

# 4. Collect DOM/console/network evidence
cd docs/e2e-assets/ui-e2e-20261202
ORCA_PAGE_ID=<browserPageId> BASE_URL=http://127.0.0.1:18787 \
  uv run --no-project python collect_ui_evidence.py

# 5. Render a transcript message in the colony session view (fixture only)
curl -sS -X POST \
  http://127.0.0.1:18787/api/sessions/session_20261202_211731_92c01e29/record-message \
  -H 'Content-Type: application/json' \
  -d '{"message":"E2E probe: this user message should render in the session view."}'
```

Orca UI actions used: `goto`, `wait --load load`, `snapshot --interactive`, `click`, `focus`, `keypress`, `viewport`, `screenshot`, `console`, `network`, `eval`.

## Risks / limits

- The fixture had no LLM credentials, so chat generation, streaming tokens, task creation, worker spawning, and colony execution were not exercised. This run verifies rendering, routing, session hydration, tab/contents navigation, console cleanliness, and network behavior — not model output.
- The embedded dashboard was staged from the matching `main` build because `frontend/dist` is a gitignored artifact in this worktree. Frontend source revision is the same `0aff7b13d` baseline.
- Orca console/network buffers accumulate across navigations in one tab; per-page counts in `dom-assertions.json` use length deltas, while the top-level `console.json`/`network.json` are cumulative.
- The server read machine-wide skills from `/Users/mac/.agents/skills` (read-only warnings about two skill-name mismatches). All Hive state writes went to the isolated `HIVE_HOME` above.
- Screenshots were rendered by Orca's desktop browser; pixel dimensions are recorded in the table and match the requested viewports (the one 1223×752 shot is the initial pre-resize first paint).
