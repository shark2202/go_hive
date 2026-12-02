---
name: ai-agent-watch-relevance-calibration
description: How to judge "AI Agent 实质进展" for this user's news watch — what counts, the noise catalogue, title rewrites, front-page bursts, silent rounds
type: feedback
author: reflection
learned: 2026-11-28
confirmed: 2026-11-30
---

Bar is in the task text: real substantive progress on AI agents — frameworks/runtime, tool-use,
agent products shipping, agent research with a working artifact. Judgement is mine; keyword
filtering is explicitly rejected.

## Keep edge case: tooling that ships as a product
Azure Logic Apps Standard local CLI public preview (`doctor`/`test`/`run`, aimed at AI coding
agents) = keep: named product, concrete command surface, agent-facing purpose. Same round carried a
Xiaomi phone item (drop) — judge item by item; one verdict must not colour the rest.

## Noise that must NOT be admitted
- 消费电子/垂类: 汽车, 手机评测与销量, 游戏, 电视剧, 军事装备, 芯片与机器人, individual-dev tools
  (browser engines, Datasette, 1Password, Figma), 硬件破解/越狱/刷机.
- 钱: 融资/估值/IPO/并购收购, 零售促销与渠道活动.
- 安全漏洞/攻击面 (CVE、漏洞披露、越权/入侵报告): 剔除，一句「按既定规则剔除」收尾.
- 厂商否认/辟谣/公关声明: rumour, no artifact.
- 「世界模型/大模型」塞进消费硬件 (小米汽车渲染): branding, no weights/benchmark/API. Borrowed brand
  terms are the trap — judge what shipped, not the title's term.
- 厂商 OS 级「AI 功能」放量推送 (HarmonyOS 7); non-AI platform tinkering (LineageOS).
- 人物观点长文/创始人随笔, 高管访谈打地缘政治牌 (Sakana CEO): intent, not progress.
- 技术随笔/工作流小文 (Simon 讲插图 prompts): a core source's side post isn't in scope.
- 无产物的行业趋势稿 (InfoQ Snowflake 数据管道).
- 厂商通稿/软文: several same-vendor pieces at once — the cluster is the signal.
- 消费场景用机建议/隐私提醒 (TC「别用 AI 偷偷录约会」): lifestyle advice, no agent artifact — TC
  ships these often; drop on sight.
- 高管八卦/人事/裁员/抗议/财报, 诉讼/法律摩擦, 股价/监管, infra/capex, 他厂内容治理.

## A rotated front page is a burst, not news
TechCrunch swapped most of its page → 16 locally-unseen candidates, all dropped, three being named
exclusions (冯骥长文、Sakana 访谈、InfoQ 趋势稿). Read every candidate against the bar, then say in
one line the burst was checked and all dropped — volume alone never implies news.

## Rewritten headline ≠ new news
Portals (esp. 爱范儿) re-publish one story under fresh titles, so a title key misses — the 冯骥 talk
returned as a third variant. Recognise by author + subject; judge once, write every variant into the
ledger. A packaging change never reopens the verdict.

## Write rejected items into the ledger anyway
Key in every newly seen item that fails the bar, even though nothing is reported — otherwise it
resurfaces as "unrecorded" and is re-judged. The ledger is dedup state, not a publication log. A
round whose new items are all dropped is complete: one line, no dressing up.

## Holding the line across empty rounds
- Many-round empty stretches are legitimate at 10-minute cadence (a full overnight ~10 rounds, each
  129/129 already-keyed, is the steady state); silence is never a signal to lower the bar. Don't pad
  with the least-bad item and don't send "本轮无新增" — stay silent.
- An empty round that exposed a real defect (page-budget crash, a source at zero, stale /tmp files)
  reports the defect, not the empty result as news.
- A long tool-only streak triggers a platform nudge ("5 consecutive turns without text"): answer it
  with a one-line in-session note (「本轮无新条目，不推送。」), never a user-facing push.

Interacting: counts and retry rule in `ai-agent-watch-source-health-baseline`; fetch/judge split in
`user-recurring-monitor-design`.
