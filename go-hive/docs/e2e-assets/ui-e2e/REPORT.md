# UI E2E verification — colony in sidebar + colony page

**Verdict: PASS (confirmed).** Verified through the live UI, not by reading source.

Colony `ui_e2e_012144` (queen `queen_growth` / "Steve Jobs", created_at 1795368110.64702)
appears in the navigation sidebar **and** resolves correctly on its colony detail page.

## How it was verified
Fresh Chrome profile per run (`--user-data-dir=$(mktemp -d)`, `--headless=new`,
`--virtual-time-budget=N --dump-dom`) against `http://127.0.0.1:8788`.
A fresh profile has no localStorage and no cached colonies list — this is the real
cold-load user path, and it is the *hardest* case for the concern being tested.

| Budget | h1 | queen subtitle | panel tabs | sidebar |
|--------|----|----------------|-----------|---------|
| 250 ms | `Ui E2E 012144` | Head of Growth | 4/4 | yes |
| 600 ms | `Ui E2E 012144` | Head of Growth | 4/4 | yes |
| 1200 ms | `Ui E2E 012144` | Head of Growth | 4/4 | yes |
| 2500 ms | `Ui E2E 012144` | Head of Growth | 4/4 | yes |
| 5000 ms | `Ui E2E 012144` | Head of Growth | 4/4 | yes |
| 6000 ms | `Ui E2E 012144` | Head of Growth | 4/4 | yes |

**There is no transient window.** The correct render is present at the earliest
sample (250 ms) and every sample after. Evidence: `coldload-colony-page-012144.png`,
`coldload-sidebar-012144.png`.

Backend corroboration: `/api/discover` returns `Ui E2E 012144` →
`/Users/mac/.hive-go/colonies/ui_e2e_012144`; `/api/sessions` returns
`colony_id: ui_e2e_012144`, `queen_name: "Steve Jobs"`. Disk `metadata.json` matches.
Five things agree: route id, page title, queen ownership, API, disk.

## Retraction
An earlier pass this session reported a page rendering the **raw route slug**
(`ui-e2e-012144`) with no queen subtitle and **no panel tabs**, and hypothesised
that "cold loads are broken". **That hypothesis is retracted.** It does not reproduce.

The raw-slug signature is not a distinct renderer — it is the *same* renderer on a
*cache miss*. Both `pages/colony-chat.tsx:303` and `components/AppHeader.tsx:124`:

    title = colony?.name ?? colonyId;        // raw-slug fallback

The decisive test is the **negative control**: a colony that genuinely does not exist
(`#/colony/does-not-exist-xyz`) renders *exactly* the observed signature —
`h1 = does-not-exist-xyz`, no subtitle, 0 tabs. So that signature is what an
*unresolved route* looks like; it is not evidence of a broken cold load.

## Unresolved: why the raw-slug state was observed at all
Could not be pinned down, and none of the candidates is a live defect:
1. **The frontend was rebuilt mid-investigation** — the served bundle changed from
   `assets/index-Xxi3YZWg.js` to `assets/index-DcWO4k4r.js` between the two passes.
   A hash-routed SPA loaded across a rebuild can hold a stale module graph.
2. **The browser surface was shared and contested** — the Orca browser is a
   worktree-scoped surface other agents were actively creating/destroying tabs on
   (`browser_tab_not_found` recurred). A read can land on a tab that is not the one
   intended.
3. **A read may have landed before the colonies fetch resolved** in a fresh tab.

The current bundle is verified good at every timing above. Recommend re-running the
gate after any frontend rebuild.

## Gate delivered
`check_ui_e2e_colony.sh` — deterministic, self-contained, ~1.5 s.

- asserts: sidebar entry, h1 resolves to display name (not raw slug), queen subtitle,
  4/4 panel tabs.
- includes its own **negative control** so a green result cannot be vacuous.
- retries with a growing virtual-time budget before believing a missing element.

Validation matrix (all as predicted):
| Case | Expected | Result |
|------|----------|--------|
| `ui_e2e_012144` | PASS | PASS |
| `ui_e2e_011834` (sibling) | PASS | PASS |
| `no_such_colony_zzz` | FAIL | FAIL |
| `ui_e2e_012144` w/ wrong expected name | FAIL | FAIL |
| repeat `ui_e2e_012144` ×3 | PASS | 3/3 PASS |

Two bugs were found **in the gate itself** during validation and fixed, both of which
had produced false results:
- `set -o pipefail` + `printf | grep -q` → grep exits early on match, SIGPIPEs the
  writer, pipeline reports failure. Silently false-failed on large DOMs. Now pure-bash
  matching, no pipelines.
- `--virtual-time-budget` can outrun the metadata fetches → spurious missing subtitle
  and tabs. Now retries with a growing budget.

This is exactly why the negative control and the wrong-name case are in the matrix: a
gate that has never failed has never been tested.

## Separate observation — NOT a verdict input, NOT reproduced
`/api/sessions` returns **277–280 in-memory sessions** for the single colony
`ui_e2e_012144`, created in a burst ~70 ms apart during 01:30:42–01:31:06, then static
across every subsequent sample (delta 0 over 20 s, and over 10 min).

- Sibling `ui_e2e_011834` has exactly **1**. So this is specific to `012144`.
- Every row: `has_messages: false`, `description: ""`, `goal: ""`.
- **Zero** sessions on disk: `GET /api/colonies/ui_e2e_012144/sessions` → `[]`.
- **Not caused by page loads** (controlled): count held constant at 280 across a gate
  run (3–5 page loads) *and* a raw fresh-profile load. Creating a page load does not
  create a session.

Flagged for a dedicated look; the burst appears to be a one-time event. Mechanism not
claimed — I could not reproduce it, so I am not asserting a cause.

## Latent code smell — static read only, NOT observed live
`pages/colony-chat.tsx:712`:

    const isColonyClick = Boolean(colony?.id && colony?.agentPath);

On a cache miss `agentPath` is `""`, so this is `false` and the code takes the `else`
branch, which matches cold history with:

    allHistory.find((s) => s.agent_path?.endsWith(agentSlug(agentPath)) && s.has_messages)

`agentSlug("")` returns `""`, and `anything.endsWith("")` is `true` for **every**
session — so the "cold history" fallback can match an arbitrary session. Compounding
it, `ui_e2e_012144` has **0** disk sessions and **0** `has_messages`, so cold-history
restore finds nothing and the page falls through to creating a fresh session.

Plausible contributor to the duplicate-session observation above, but **not
demonstrated**; needs a targeted reproduction before anyone acts on it.
