---
name: user-wants-proactive-progress-reports
description: User asks for status unprompted during long runs and expects a compact done/remaining table plus hard blockers — not silence, not tool-call narration
type: preference
author: reflection
learned: 2026-11-26
confirmed: 2026-11-26
---

长时间任务里用户会直接发「目前什么情况了」「主动给我汇报」。

- **主动、定时给进度**，不要连续好几轮只调工具不说话（系统会因此提醒）。
- **格式**：先给计数表（总数 / 已完成 / 待做，按侧或阶段拆），再给已得结论，最后说清阻塞。
- **阻塞要带硬数字和根因**（例如 dispatch 196 / dead-letter 90 / 成功写表 0），并说明这不是随机崩溃；不要用"在跑"掩盖没有产出。
- **主动区分"我自己停的"和"崩了"**——用户会追问这一点。
- 用中文，简短、证据优先，不铺陈背景。
