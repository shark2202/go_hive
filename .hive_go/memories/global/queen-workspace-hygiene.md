---
name: queen-workspace-hygiene
description: Don't leave scratch files in the user's Hive repo — keep probes in the session dir, prove "repo unchanged" with git status instead of asserting it, and name pre-existing modifications as not mine
type: feedback
author: reflection
learned: 2026-11-24
confirmed: 2026-11-24
---

The user's working tree is his deliverable; treat leaving artifacts in it as a real mistake, of the same kind as an unverified claim.

- Never write analysis scratch files (TS Compiler API scripts, ad-hoc probes, dumped JSON) into the repo. Put them in the session directory (e.g. `<session>/tools/`). An untracked file in `frontend/` is still dirt, even if it "looks temporary".
- Do not assert "仓库保持原样" from memory. Run `git status` and look. Same rule as any other claim: verify, don't recall.
- When reporting status, separate cleanly: what I touched vs. pre-existing modifications and untracked docs left by earlier sessions. Name the pre-existing files so the user is not left wondering whether they are mine.
- If a promised action turns out not to be needed, say so plainly rather than silently skipping it.

同源规则：任何"某功能已有入口 / 仓库没动过"的断言都必须实测，见 `user-wants-verified-claims`。
