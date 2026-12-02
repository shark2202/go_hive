---
name: user-wants-verified-claims
description: User rejects claims inferred from one layer; every "it exists / it works" claim must be verified end to end on the surface he touches — includes the Hive checklist route → frontend API wrapper → UI control and its render condition → pinning test
type: feedback
author: reflection
learned: 2026-11-24
confirmed: 2026-11-27
---

The user will call out any conclusion that was inferred rather than verified, especially when it sounds like a capability already exists.

- Treat "supported" / "implemented" as meaning usable end to end by the user. One layer passing (backend endpoints, green tests) is not proof the user can reach the feature.
- Verify the layer the user actually touches before reporting on the layer that is easiest to read.
- When corrected, admit the overstatement plainly and up front, re-verify against the real surface (call sites, actual entry points), then restate the accurate, narrower claim. The user responds to directness, not hedging.

## Hive: "does feature X exist?" checklist

Features in this codebase routinely ship as server-side capability with no user-facing entry point, so answer by tracing the whole chain, in this order:

1. Server route/handler (e.g. `internal/server/routes_*.go`, `session_fork_handoff.go`).
2. Frontend API wrapper (`frontend/src/api/*.ts`).
3. The actual UI control and its **render condition** — a button that only appears in a locked/superseded state is not a general entry point.
4. Tests that pin the behaviour; quote real test names as evidence.

Report each step's status separately (implemented / wired / reachable), and lead with the gap rather than the capability. The frontend may only be inspectable as a built `dist`, so locate `frontend/src` before concluding anything about the UI.

## 数量类断言同样要穷举

"只有一个入口 / 硬编码点只有一处 / 涉及面很小" 这类**计数结论**和他验过的"存在性结论"一样会被打回。这个仓库里同一常量常有多份副本（Python 基线 `core/framework`、Go 版、前端、工具实现各自一份），**逐个副本数完再报数字**；发现漏数就当场更正并重报，不要只在新段落里追加。

同一原则作用于工作区状态（"仓库没被我弄脏"也要 `git status` 实测）：见 `queen-workspace-hygiene`。检索工具的选择与 rg 只能当上界估计的规则：见 `hive-code-search-tooling`。
