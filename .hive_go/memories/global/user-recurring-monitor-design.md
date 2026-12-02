---
name: user-recurring-monitor-design
description: How this user wants recurring monitors built — agent fetches+judges, script only dedups/ledgers, verdict layer feeding a 20:00 markdown daily report sent as a file, three-key dedup, silent first run
type: preference
author: reflection
learned: 2026-11-28
confirmed: 2026-11-29
---

He rejected the first monitor design because the script did the fetching and keyword-matching. The
split he wants is by *nature of the work*.

## Agent judges, script bookkeeps
- Fetching and relevance calls stay with the agent: read each source, decide what counts. Keyword
  matching is not good enough — it misses curve judgement (substantive vs. a stock take or review).
- The script is narrowed to the mechanical, stateless part: normalise titles, compare to the ledger,
  return new-vs-seen. "Don't drive the script" means don't let it think — not that the agent avoids
  all scripting.
- Write the acceptance criteria into the task text so the rule is visible and editable.

## Dedup must be three-key, not title-only
1. **Normalised title**. 2. **Link key** (canonical URL). 3. **Near-duplicate title** — same story
re-published with a changed prefix ("X 发布 Y" → "Y 发布，X 也说…"), which strict matching misses.
Do it in the ledger script, not by eyeballing old items. When canonical links become obtainable
later, backfill existing entries rather than re-seeding (re-seeding replays old items or loses the
baseline).

## A "seen" ledger is not a report — add a verdict layer
- Layer 1 (seen): mechanical three-key dedup, written by the script.
- Layer 2 (`verdicts.jsonl`): one line per judged new item, **keep and drop both recorded** (a drop
  not written gets re-reported next round), written by the agent as step three of the round.
- The daily report reads **only** the verdict layer, filtered by keep and local date. No keeps =
  write 「今日无」, never skip the day — and test that empty case.
- Backfill the verdict layer when introducing it so the first report isn't empty.

## The daily report: 20:00 CST, one markdown per day, sent as a file
His chosen shape, picked over the offered alternatives:
- **Timing:** its own cron at **20:00 local (CST)** — schedule as `0 12 * * *` UTC; same-day only.
- **Content:** only items judged real progress. The excluded pile (手机销量、人事、软文) never appears.
- **Delivery:** markdown named by date (`reports/YYYY-MM-DD.md`), sent as one attached file — not
  pasted prose. A re-run must not change a byte.

## A new monitor must be silent on its first real run
Seed the ledger with the current front pages, replay the same batch, require 0. A first tick that
dumps 40 old items is broken, not "working".

## Output shape he accepts
Flat, one line per item「标题 — 链接」, grouped by source, cap ~15 lines plus one tail line for the
remainder and one line listing failed sources. No restating bodies, no analysis — a watch report is
a feed, not a briefing. Zero items = no message at all.

Interacting: sources in `hive-web-research-tool-availability`; trigger semantics in
`hive-trigger-semantics`; prove it runs before claiming (`user-wants-verified-claims`).

## 2026-11-28 修正：抓取必须由 agent 现场用 ego 浏览器做
「不是直接驱动脚本，是驱动agent使用tools完成」→「使用ego浏览器操作网络」。
- 抓取 = agent 每轮现写现跑 `ego-browser nodejs` 内联 heredoc；不写 fetch 脚本，不调
  collect.py，不用 web_scrape（TechCrunch 必超时）。
- 排期一律按 UTC 写；改任务文本/频率/源都要 remove_trigger → set_trigger，新文本从下一次整点
  轮才生效。
