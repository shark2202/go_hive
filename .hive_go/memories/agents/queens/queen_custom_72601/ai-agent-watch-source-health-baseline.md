---
name: ai-agent-watch-source-health-baseline
description: Per-source counts for the AI-agent news watch, navErr/exit-9 meaning, single-source retry rule, the round-start page sweep, and how outages are judged/reported
type: environment
author: reflection
learned: 2026-11-28
confirmed: 2026-11-30
---

Baseline per round (five sources, sequentially inside ONE `ego-browser nodejs` process):
**ifanr 20 / ithome 40 / infoq 28 / simon 2–4 / TechCrunch 37–38**, total ≈127–130. Page-level
steady states, not news volume. TC 37 vs 38, simon 3 vs 4 = same steady state, not a retry trigger.
Page-budget / no-parallelism rule: `hive-ego-browser-recipes` (global).

## Round start
Close old pages (`p1..p12`, try/catch) **inside** that one process. `closed 0` or `closed 1` are both
normal — the previous round's last page lingers — neither is worth investigating; just proceed.
Never run the five sources as five parallel commands — they contend for the same 8 pages.

## Deviations matter both ways
Below baseline (0, or simon at 2) → suspect fetch, apply retry rule. Above baseline → suspect new
items (simon at 4 was the tell a fresh post landed); diff first. Equal to previous round = normal.
A fully on-baseline round (20/40/28/4/37) whose diff is empty is a clean silent round — say nothing.
Identical on-baseline rounds can hold that shape for hours (~10 straight overnight); norm, not a
stalled fetch.

## navErr and process exit 9 are normal
`simon`/`TechCrunch` routinely report a navigation timeout and still return usable content. Nonzero
count = fetch succeeded; don't retry just because `navErr` is set. The batch can outlive one tool
call ("抓取仍在运行") — wait, don't fire a second batch.
A mid-run **exit 9** is the ego connection dropping, not a source outage: rerun the exact same
single-process batch once, then continue normally. Neither a defect to report nor a reason to edit
the fetch.

## The retry rule
- Retry a source at **0** (or below its own baseline); retries reliably restore it — observed:
  simon 2→3 and 0→3, 爱范儿 0→20, **infoq 0→28**.
- Retry **that one source alone**, its own `ego-browser` run — never the whole batch, never parallel.
- A failed retry means "this window is unreachable", not "the fetch is wrong": don't edit the fetch,
  don't escalate, don't carry it forward — judge the next round fresh.
- Simon is genuinely intermittent at 10-min cadence: 0 + navErr rounds (`ERR_CONNECTION_CLOSE` seen)
  recover in 10–20 min. With simon down, 20+40+28+38 = 126 is still a valid round.

## Counting discipline
- Report the **unrecorded** remainder; it can sit flat for many rounds. A steady ledger total with
  zero new is expected at this cadence, not a sign writes stopped.
- **Never hand-write a ledger comparison.** `ledger.json` is a dict keyed by title hash, so a naive
  reader treats every record as new (one such script reported all 129). Use `ledger.py --dry`;
  inspect the file's shape first.
- **Prescreen keys must equal ledger keys (title-normalized).** Filtering on href yields "new" hits
  the ledger already holds → count 0 and the same batch resurfaces every round. Fix the filter.
- A link's **date segment can drift** (TC 11/25 → 11/23) with an identical title → same post
  re-dated, not new. Match on title, not URL. Known-and-rejected items reappearing are still 0.

## 境外源整段不可达：瞬态，会自行恢复
simon + techcrunch 连续二十余轮 0+navErr，单源重跑同样 0；curl 实测两站 000 @≈5.0s、ifanr 200
@0.18s —— 固定 5 秒失败 = DNS/代理层，不是脚本问题。09:50 两源自行恢复（4 / 37）。
口径：两境外源同时掉且都 ≈5 秒失败 = 网络层；单源偶发 0 且重跑能恢复 = 站点抖动。处置：不升级、
不改源、不每轮长篇解释，期间按中文三源正常比对，收尾一句「本轮源失败：simon、techcrunch」。

Interacting: relevance bar in `ai-agent-watch-relevance-calibration`; silence-as-output in
`user-recurring-monitor-design`.
