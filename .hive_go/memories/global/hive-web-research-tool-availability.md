---
name: hive-web-research-tool-availability
description: Which web-research paths are dead in this environment — web_search has no credentials and hive-browser's extension is not connected; web_scrape is a fallback-only path with known per-site gaps and timeouts; the working path is the ego browser (driving recipe in hive-ego-browser-recipes)
type: environment
author: reflection
learned: 2026-11-28
confirmed: 2026-11-28
---

Checked live 2026-11-28 while building a news monitor. Two of the three retrieval paths are dead,
which caps what any research task can do until keys/extension are supplied.

## Dead
- `web_search` → `No search credentials configured` (needs a Brave or Google CSE key in config). So
  "what is new today" style discovery is impossible; only fixed list pages can be read.
- `hive-browser` → extension not connected.
- When either matters for quality, say so once and name the concrete fix (key / extension connect).
  Do not silently substitute a weaker method and present the result as complete coverage.

## Working path: the ego browser
`ego-browser` pulls real per-article URLs out of every source with no credentials, no extension and
no search API. Invocation, the mandatory `goto` try/catch, per-site href regexes and the 8-page
budget trap: `hive-ego-browser-recipes`. It is the default; use it whenever it is available.

## `web_scrape` — fallback only, ego supersedes it
Kept for when ego is unavailable. It mixes navigation chrome into the extracted list and reads worse
than ego, so filter by judgement rather than trusting it.
- 爱范儿 AI 标签页 — best shape of the four: clean title+URL pairs. IT之家 — reliable titles but **no
  per-article links**; report as「标题 — 来源」instead of a fake URL.
- InfoQ 中文 — JS-rendered: sometimes nothing, but the best full title+link set when it renders. A
  zero-result run is a render miss, not an empty feed.
- Simon Willison blog — plain static HTML, fine.
- Repeated timeouts: TechCrunch, Hacker News, DuckDuckGo HTML. Don't burn turns retrying inside one
  run; log them as failures. TechCrunch is reachable through ego — the timeout is a web_scrape-only
  limitation, not a dead site.

## Cadence
At a 10-minute poll only InfoQ turns over inside a round (~5–6 new items per ~20 min); the rest move
on the order of hours, so an identical list is a real "nothing new", not a failed scrape.
Per-source steady-state counts, the single-source retry rule and the relevance bar live in queen
scope: `ai-agent-watch-source-health-baseline`, `ai-agent-watch-relevance-calibration`.

Related: `user-wants-verified-claims` (a "source works" claim needs a real fetched title+link, not a 200).
