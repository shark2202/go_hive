---
name: hive-trigger-semantics
description: How Hive triggers actually behave — payload shape per arrival path (webhook vs run-now), bodyless trigger_fired events, colony-loaded scope, next_due_at write-time semantics, stale task text after reconfig
type: environment
author: reflection
learned: 2026-11-26
confirmed: 2026-11-28
---

Reusable facts about Hive's trigger subsystem (`set_trigger` / `list_triggers` / `remove_trigger`, `timer` and `webhook` types, definitions persisted to the colony's `triggers.json`).

## Payload shape tells you which path fired
- Real incoming HTTP POST (`handleTriggerWebhook`): always six fields — `task`, `path`, `method`, `headers`, `payload`, `query_params` (empty `{}`, not absent).
- Manual "run now" (`handleRunTrigger`): only three fields — `task`, `trigger_config`, `forced: true`. No headers/method/path/body, because no request occurred. `forced: true` is the identifier.
- Don't treat an extra/missing field as corruption before checking which handler produced it.
- Assembled message format: `[TRIGGER: <type>/<id>]` header, a `Task:` line, then the JSON body.

## `trigger_fired` events carry no body — by design
`EmitTriggerFired` records metadata only (`task`, `trigger_id`, `trigger_type`, `fire_count`, `last_fired_at`); payload/headers/query_params travel separately via `injectTrigger` into the agent loop. So "the event has no payload" is expected. `last_fired_at` can still read `null` right after a fire — confirm arrival via `fire_count` and `events.jsonl` entries instead.

## `next_due_at` is written only on fire — `null` is not a defect
- `set_trigger` goes through the queen lifecycle path and calls `StartTriggerTimer`, so the in-memory timer is armed at set time. But `next_due_at` is persisted **only when the trigger actually fires**. A fresh trigger therefore shows `next_due_at: null` = "hasn't fired yet", not "not scheduled".
- Editing the cron does **not** recompute `next_due_at`; it keeps the old value until the next real fire pushes it forward. A correct-looking `0 12 * * *` can sit next to a stale `next_due_at` from the previous schedule.
- So the file cannot prove a new schedule. Prove it by a live fire: temporarily schedule a one-shot for the next minute, confirm `last_fired_at` lands on the exact second and `next_due_at` advances, then revert to the real cron. State plainly what remains unproven ("the next 20:00 run is only provable tonight") rather than implying the file proves it.

## Scope: colony-loaded sessions only
Triggers only fire where the colony is loaded. Run-now returns 409 "Colony not loaded" when `session.ColonyID == ""`; the webhook path drops the event silently.

## A reconfigured trigger still delivers the OLD task text once
Editing a trigger's `task` does not rewrite a firing already queued: a tick taken before the edit arrives with the previous task text and header (symptoms: it tells you to run a script you just deleted).
- Check incoming `task` against current `triggers.json` before obeying literally; say one short line that the payload is stale, then drive the current design — don't obey stale text, don't stop and ask.
- Same when the user changes the design mid-run: the newest stated design wins over anything in flight.
- An already-active trigger rejects `set_trigger` with "already active" — `remove_trigger` first when changing task text or frequency.

## Verification ladder for any trigger claim
port listening (not a second process) → real request returns 202 → `events.jsonl` gains `trigger_fired` with `fire_count` incremented → definition persisted to `triggers.json`. Any single layer alone is not proof; only a live fire with `next_due_at` advancing proves the schedule.

Disposition rule for actually creating one: `user-decision-rights`; end-to-end standard: `user-wants-verified-claims`.
