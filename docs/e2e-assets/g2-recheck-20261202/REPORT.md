# G2 recheck at c46f5ebe8 — 2026-12-02

> Scope: re-run the G2 old-`HIVE_HOME` lossless-replacement evidence at the current tree, because G2 was accepted on 2026-11-23 at `42f2b932` and the tree has changed since.
> Evidence code point: `c46f5ebe8c18b70a3b66eac389d3e764509db2c5` (lane/g2-recheck worktree, frozen in `head-freeze.txt`).
> Main at evidence import: `43157d508` (slot reports only). `git diff c46f5ebe8..43157d508 -- go_hive/go-hive core tools` is empty; the only changes are the three channel doc generators, so this evidence applies to the current Go product code.
> Verdict: **PASS (data level, macOS arm64)** — no new G2 blocker. This does not claim Windows/Linux real-host or real third-party-credential validation.

## 1. Environment and freeze

- Date: 2026-12-02 09:25 CST (`2026-12-02T01:25:31Z`)
- Branch/worktree: `lane/g2-recheck` / `.wt/lane-g2-recheck`
- Go: `go1.26.11 darwin/arm64`; Python: `3.11.16` (repo `.venv`, `UV_NO_SYNC=1`)
- Starting tree: clean except the new evidence directory and recheck script.
- Fixtures are generated synthetic non-empty homes; credentials are fixed fake Fernet values, not real third-party tokens.

## 2. Commands and exit codes

```bash
# main evidence: v1/v2 rich old-home double run
OUT=go_hive/docs/e2e-assets/g2-recheck-20261202
UV_NO_SYNC=1 bash go_hive/scripts/g2_home_e2e_run.sh \
  --work /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck \
  --out "$OUT/home-e2e" > "$OUT/home-e2e-run.txt" 2>&1
# exit 0; GREEN

# rollback + install/upgrade drill
UV_NO_SYNC=1 FRONTEND_DIST=go_hive/go-hive/frontend/dist \
  bash go_hive/scripts/g2_rollback_drill_recheck.sh \
  --work /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-rollback-recheck \
  > "$OUT/rollback-upgrade-run.txt" 2>&1
# exit 0; archive verification 13/13 PASS
```

The recheck script is the existing drill with one port relocation (`8799` -> `9899`) to avoid a listener conflict; the diff is preserved in `rollback-port-relocation.diff`.

## 3. Main evidence — rich legacy-home double run

| Fixture | Files py/go | Identical | Changed | Semantic | Opaque | JSON field diffs | SQLite mismatches | Read probes | API probes | Credentials | Cross-consume |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| v1-rich | 50/50 | 47 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | ok | clean |
| v2-rich | 99/99 | 95 | 1 (format-only) | 0 | 3 | 0 | 0 | 0 | 0 | ok | clean |

- The one v2 byte difference is `colonies/alpha/worker.json` key order (`input_data.binding`); parsed fields/values are equal (R-G2-1).
- The 3 opaque files per side are `*.db` SQLite page-layout differences; schema, rows, triggers and `user_version` compare clean (R-G2-2). v1 tracker `updated_at` differs only by the two migration instants and normalizes equal.
- Credential four-way reads (`demo_api_key`, `demo_oauth`) are consistent; cross-consume is clean; startup tree is equal.
- Machine summary: `home-e2e/summary.json`, `home-e2e/summary.md`; command log: `home-e2e/commands.md`.

## 4. Rollback + install/upgrade

| Stage | Result | Diff / write evidence |
| --- | --- | --- |
| v2 home -> Go serve #1 + write probes | health 200; migration markers + tracker schema 3 | `D0` +59 / -40 / 0, sqlite_changed 6 (migration moves) |
| Python CLI cold read | 2 sessions readable; queen/colony readable | `D1a` +2 (summary cache) |
| Python API read-back | history/credentials/tracker readable | `D1b` +4 (summary cache) |
| Python serve on same home | health/API 200 | `D2` modified 1 (shared log append) |
| Go CLI cold read | session id/message count/queen id agree | `D3` 0 |
| Go serve #2 | health 200; idempotent | `D4` modified 1 (log append) |
| Dashboard/UI startup | health/API 200 | `D5` modified 1 (log append) |
| Old v2 home -> current release | startup migration, sessions readable | `DU` +45 / -40 / 0, sqlite_changed 5 |
| Previous binary reads migrated home | health 200; same session | `DU2` 0/0/0/0 |
| New binary second start | health 200; only log append | `DU3` modified 1 |

- Destructive writes: **0 deletions / 0 overwrites**; only read caches (`summary.json`), server log appends and self-cleaning lifecycle locks.
- Install/upgrade: four binaries installed with SHA256; installed `serve` health 200; release archive verification **13/13 PASS** (including bridge child reap).
- These diff counts reproduce the 2026-11-23 accepted run (same `D0`/`D1a`/`D1b`/`D2`/`D3`/`D4`/`DU`/`DU2` counts), so no migration drift was introduced.
- Full stdout: `rollback-upgrade-run.txt`; selected diff JSONs: `rollback/snap/`.

## 5. Residuals and unverified boundaries

Registered residuals (unchanged from the 2026-11-23 acceptance): R-G2-1 worker.json key order; R-G2-2 SQLite page layout; R-G2-3/4 runtime health/read-probe timestamps; R-G2-5 `provider_id` null vs `""`; F4 `.migrations` as a colony-like entry; F5/F6 old-binary visibility and numeric JSON serialization; drill release-label legacy.

Not verified here: Windows/Linux real hosts; real third-party OAuth/provider tokens; long-tail real user data (huge parts, corrupt JSON, permission errors); full HTTP history endpoint capture; frontend interaction regression. This is macOS arm64 and synthetic fixtures.

## 6. Verdict

**G2 remains accepted at the current Go product code: data-level lossless replacement PASS on macOS arm64.** The recheck is recorded in `gate-acceptance.json` as a `recheck` entry; G2's original `accepted_at`/`accepted_code_point` remain unchanged. G3 external items (`windows-real`, `actions-release`) are still open.
