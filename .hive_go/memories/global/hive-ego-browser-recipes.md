---
name: hive-ego-browser-recipes
description: How to drive the ego browser from a queen session — ego-browser nodejs API, the mandatory goto try/catch (nav timeouts still commit the page), one page per newPage, per-site href regexes for the news sources, and the 8-page budget trap that silently kills recurring monitors
type: environment
author: reflection
learned: 2026-11-28
confirmed: 2026-11-28
---

`ego-browser` is the working retrieval path in this environment (user's words:「使用 ego 浏览器操作网络」). Which of the other tools are dead: `hive-web-research-tool-availability`.

## Invocation and API
`/Applications/ego lite.app/.../ego-skills/ego-browser/SKILL.md`; binary `ego-browser` is on PATH.
Runs Node scripts over stdin: `ego-browser nodejs < script.js`. API: `await taskSpace(name)`,
`task.page("p1")`, `page.goto(url, {timeout, waitUntil})`, `page.waitForTimeout(ms)`,
`page.evaluate(fn, arg)`, `page.title()`, `page.url()`. Scripts must `import("node:fs/promises")`
to write results out.

## `goto` MUST be wrapped in try/catch
`waitUntil: "domcontentloaded"` is the best you can ask for. simonwillison.net and techcrunch.com
time out on BOTH `load` and `domcontentloaded` (readyState stays "loading"), the throw is a
PageNavigationTimeoutError — but navigation has already committed. Catch it,
`await page.waitForTimeout(2000)`, then `page.evaluate` works fine. Do NOT let the throw kill the
script; it would abandon the page and exit code 1.

## One page per `newPage`
`task.page("p1")` only exists on the first call in a task space; asking for "p2" throws. Each
`ego-browser nodejs` invocation is a separate process, so a fresh `taskSpace(name)` + `newPage()`
per source is the reliable pattern.

## Link extraction — use a per-site href regex
Every source yields real article URLs, far better than web_scrape. A generic text filter drags in
nav/tag/teaser links, so anchor on the URL shape. Confirmed shapes:
- ifanr `/1695671`
- ithome `/<n>/<ddd>/<n>.htm` (tag page redirects `/tag/AI` → `/tags/AI/`; the `/0/...` download
  links in the sidebar are NOT articles)
- infoq `/article/<id>` and `/news/<id>`
- simon `/2026/Nov/25/slug/` (title lives in an `h3 > a`, the anchor text elsewhere is a timestamp)
- techcrunch `/2026/11/25/slug`

One sequential run over all five sources: ~20–40s, no credentials, no extension, no search API.
Per-source steady-state counts and how to read deviations: queen scope
`ai-agent-watch-source-health-baseline`.

## Page budget — the trap that kills a recurring monitor
A task space holds **max 8 pages**, and pages persist across separate `ego-browser nodejs` processes
that use the same `taskSpace(name)`. A monitor that opens pages every round and never closes them
fails on its 9th page with `PageBudgetError: Page budget reached (8/8)` and exits 1 — the round
silently produces nothing.
- Always `await page.close()` in a `finally` after extracting, and start each run with a sweep:
  `for (let i=1;i<=12;i++) { try { await task.page("p"+i).close() } catch(e){} }`
- Do **not** fan out one source per parallel `terminal_exec`: parallel processes compete for the
  same 8 slots. Loop all sources sequentially inside ONE process (~35s for five sources).
- Reusing `task.page("pN").goto(url)` is the alternative to newPage, but a fixed page name only
  resolves if that page already exists; `newPage()` + `close()` is the simpler invariant.

How the monitor around this is shaped (agent fetches+judges, script only bookkeeps):
`user-recurring-monitor-design`.
