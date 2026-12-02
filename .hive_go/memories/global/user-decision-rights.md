---
name: user-decision-rights
description: Split of decision rights — source/config edits are his call (diagnose, hand back an impact record, never land the fix unprompted) while live data/artifact creation like "建一个X" must be done for real, proven end to end, then handed back as keep-or-remove
type: preference
author: reflection
learned: 2026-11-24
confirmed: 2026-11-26
---

The user retains the decision on whether code changes land; live environment changes he expects to be executed.

## Code and config: diagnose, don't land
- He uses the queen to investigate and size a change, not to author it by default.
- "先不改，我自己判断" / "先别改" = stop. Leave the repo untouched and do not ask again or nudge toward the fix.
- Hand back a compact decision record instead: exact location and line numbers, size of the edit, blast radius (what tests/checks would or would not need re-running), and when the defect actually bites in practice vs. when it is harmless.
- Distinguish "a real defect" from "a real defect that only triggers on a rare path" — that distinction is what he decides on.
- Analysis is welcome at full depth; acting on the conclusion unprompted is not.

## Live data / artifacts: do it, then let him choose
- "创建一个 webhook" 之类的请求，意思是在 live 环境真的建出来，不是画配置草图。
- Creating triggers, sessions, colonies and similar artifacts is a data change, not a source change — do it directly instead of asking first.
- Then prove it end to end on the surface he would touch: real request in, real 202, real event, real file on disk. A "created successfully" API response is not evidence (`user-wants-verified-claims`; trigger ladder in `hive-trigger-semantics`).
- Report findings as separate labelled layers, and explicitly separate "real defect" from "looks like a defect but is by design" — that call is part of the answer, not an aside.
- Finish by handing him the disposition: keep it running or remove it. Say plainly you will not roll back unless he says so; leaving the artifact in place is the default, because dropping it unprompted destroys the thing he may want to use.
- Probe in the session/workspace area, never with scratch files in his repo (`queen-workspace-hygiene`).
