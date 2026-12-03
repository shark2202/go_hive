# Worker detail re-check — 2026-12-03

- **Verdict:** PASS (worker detail view is live and renders real worker data)
- Repository: `/Users/mac/hive`
- Binary: `/tmp/hive-ui-current` (`hive 1.0.27-go.1`, `embed_ui`)
- Binary SHA-256: `dd089ded3ee20d0e12399ef09679c0e312a5060e104b997fd88721a6832600fc`
- Server: `127.0.0.1:18812`
- HIVE_HOME: `/Users/mac/.hermes/profiles/omh-tui/cache/scratch/hive-ui-llm-e2e-20261203/home`
- Browser: Orca built-in browser, page `2d24eed0-8d85-46cc-83bf-734d3cd7f4fb`
- Viewport: `886×752` CSS px
- Route: `http://127.0.0.1:18812/#/colony/ui-llm-e2e`

## What was verified

1. Opened the real colony `ui_llm_e2e` (fixture home from the prior real-LLM run).
2. Clicked the **工作节点** tab; history listed **Worker #1**.
3. Opened Worker #1. The detail panel displayed:
   - `historical`
   - `00:53:45 · 3.7s · 38,539 tok`
   - `Batch worker 1 of 1`
   - the saved summary and the 3-entry transcript, including `report_to_parent`
4. DOM text contained `38,539`; no blank detail pane and no fallback error.

Screenshot: `screenshots/04-worker-detail-current.png`.

## Notes

- This re-check uses the existing worker fixture, so it is a read-only UI/detail
  verification; it does not re-send an LLM turn.
- The prior UI residual report listed "worker detail 未复测"; that residual is
  now closed for the current build. The unrelated one-shot task-list 404 probes
  remain as documented in the same parent report.
