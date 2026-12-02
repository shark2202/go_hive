---
name: user-deep-dive-report-production
description: How to produce the multi-thousand-line Chinese deep-dive reports this user accepts — per-section length proportional to package size, depth-distribution table, in-body corrections, 统计口径 verified before publishing aggregates
type: preference
author: reflection
learned: 2026-11-27
confirmed: 2026-11-27
---

给这个用户写几万字级别的框架/代码库深度报告时，用这套成型做法（2026-11-27 的 `hive_framework_pilot.md`：23 节 / 2,482 行 / 37,040 中文字 / 218 KB，被接受）。

## 交付形态
- 单个 Markdown 文件作为附件一次交付；聊天里只写结构、关键结论，以及**「这一版相对上一版实质变了什么」**（分点、编号）。
- 不要在聊天里铺正文摘要，用户看附件。
- 这是「深度报告」这类交付物；与 parity 审计「只在聊天里给结论、不落文件」的规则不同（见 `go-hive-parity-audit`），两种交付别混用。

## 篇幅
- 每节字数**按包体量分配**，不搞"每节 1000 字"的一刀切。设一个下限（如 1000 中文字），最大包写到 3,000 字以上。
- 体量大但信息密度低的包要**刻意少写并说明理由**：例如 `server` 26,985 行里 24 个文件是同构路由表，逐条罗列无信息增量 → 只写路由密度分布、中间件装配顺序、通道边界。
- 总纲里加一节把「包 / 生产行数 / 中文字数 / 每千行字数」列成表，比例最低与最高的位置一眼可见。
- 包体量、行数、测试数等口径的实测来源见 `hive-framework-layout-and-sizing`（数值会漂移，引用前重新统计）。

## 内容
- **具体取值优先于定性描述**：重试配额、常量分界、超时值、并发控制方式都写实际数字并带 `file:line`。
- 后期发现推翻前面小节的结论时，**回正文改掉旧说法**，并在总纲的「本次更正 / 深度分布」节列出改了什么；不要只在文末追加新节留下自相矛盾。
- 聚合统计（测试数、行数、文件数）发布前先确认**文件实际在哪、按什么口径数**；同一数字前后不一致就是口径错，先改口径再改文字。

## 机械装配
- 往既有长文档插新段落时按**标题序号定位**，不要朴素追加（会掉到文末）；插完核对每节字数、重复小节号、交叉引用。
