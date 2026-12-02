---
name: hive-worker-sandbox-and-turn-budget
description: run_playbook/run_worker workers are sandboxed to the colony directory (/tmp unreadable) with ~3 inner turns and no max_iterations knob — audit fan-out measurably produces zero; use parallel shell batches inside one turn instead
type: environment
author: reflection
learned: 2026-11-26
confirmed: 2026-11-27
---

Hive's parallel workers (`run_playbook` / `run_worker`) have hard limits that silently kill fan-outs. Both were learned the expensive way — multiple consecutive failed sweeps.

## 1. Sandbox root is the colony, not the filesystem
Workers can only read/write inside the colony directory. Anything under `/tmp` fails immediately:

```
Error: path escapes the sandbox root: /tmp/parity_scratch/briefs/py__tasks.md
```

That error is the diagnostic signature. A worker that "crashes with no verdict" may have spent its whole budget failing to `cat` its input. Tell-tale recovery behaviour: after the path error the worker falls back to `find` / `wc -l` on the real repo and burns another turn — it is self-rescuing, out of budget.

Consequence: put every brief, bundle, and scratch artifact the worker needs **inside the colony directory** (e.g. `<colony>/sweep/briefs/`), and never rely on `/tmp` or absolute paths outside it. Move them with a bulk `mv` and keep the skill/playbook paths in sync.

## 2. Inner turn budget is ~3 — shrinking the brief does not help if the file is unreadable
Default worker budget is 3 inner turns; the failure text is `agent loop: exceeded 3 inner turns`. Real auditing work (read skill → scan pkg → pick symbols → collect line numbers → judge) does not fit in 3 turns once one is wasted. `worker()` has no `max_iterations` parameter, so the budget cannot be raised from the brief.

Cheap pre-flight — dispatch a single worker whose only job is "read the brief and echo back what you see"; if it returns in 2 turns, the path is good, then fan out. Tuning file size while the path is wrong produces zero improvement, which is itself a signal that the problem is elsewhere.

## 3. Measured outcome: not viable for deep-reading audit fan-out
2026-11-26, v5 playbook over 106 parity units: **196 dispatches, 90 dead-letters, 0 tracker writes**. Earlier playbook rounds were stopped by the user, not crashes.

Practical rule: use `run_playbook` only for units that genuinely fit in ≤3 turns. For audits that need cross-package reading, do them sequentially by hand and tell the user up front that per-hour throughput will be low and exactly why — a fan-out that "runs" but writes nothing is worse than no fan-out.

## 4. What to do instead: parallel shell batches inside one turn
Colony workers also cannot read sources outside the colony dir (e.g. `/Users/mac/hive/core/framework`), so拆分取证到 colony 只会拿回空结果.

Working pattern (2026-11-27, 6 packages in one round): in a single assistant turn issue **N independent shell/批 tool calls, one per package/module** — each returns that package's symbol table, constants and line counts — then write results to disk in the next step. Parallelism lives in "同样的取证动作同时做", and the round count drops from one-per-package to one total. Explain this choice to the user when they asked for parallelism: why colony fan-out was rejected, and what the measured speedup actually was.
