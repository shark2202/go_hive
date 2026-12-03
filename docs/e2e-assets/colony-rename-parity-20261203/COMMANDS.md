# Commands — colony rename disk-state probe

Worktree: `/Users/mac/hive/.wt/lane-colony-rename`
Branch: `lane/colony-rename`
Baseline: `5c692ba10`
Implementation/test commit: `c3977c0ea`

All commands use disposable `HIVE_HOME` directories. No real home, network,
credentials, or host file manager is touched.

## Environment

```bash
go version          # go1.26.11 darwin/arm64
uv --version
```

## 1. Focused Go regression

```bash
cd /Users/mac/hive/.wt/lane-colony-rename/go_hive/go-hive
go test ./internal/server/routescolonies \
  -run '^TestRenamePersistsNewIdentityAndRepointsReferences$' \
  -count=1 -v
```

Expected: `--- PASS`, plus one `COLONY_RENAME_PROBE {...}` line carrying the
before/after documents used by the cross-language probe.

## 2. Go package suite

```bash
cd /Users/mac/hive/.wt/lane-colony-rename/go_hive/go-hive
go test ./internal/server/routescolonies -count=1
```

Expected: `ok github.com/shark2202/go_hive/go-hive/internal/server/routescolonies`.

## 3. Python reference rename tests

```bash
cd /Users/mac/hive/.wt/lane-colony-rename
uv run --offline pytest -q core/framework/server/tests/test_colony_rename_soft_deleted.py
```

Expected: `6 passed`.

## 4. Cross-language temp-home probe

```bash
cd /Users/mac/hive/.wt/lane-colony-rename
uv run --offline python \
  go_hive/docs/e2e-assets/colony-rename-parity-20261203/probe_colony_rename.py
```

The probe:

1. creates a disposable home;
2. seeds metadata + colony queen session + worker meta/state + run + source DM
   session;
3. performs one real rename through each handler;
4. normalizes the temp-home prefix;
5. asserts Python's after-state equals its before-state;
6. asserts Go's after-state equals the same fixture with exactly eight identity
   references repointed;
7. reads Python's post-rename `SessionManager.list_colony_sessions(new)` and
   records the stale old `agent_path`;
8. writes `summary.json`.

Expected final line:

```json
{"verdict": "PASS", "difference_count": 8, ...}
```

## 5. Evidence files

```bash
ls -l go_hive/docs/e2e-assets/colony-rename-parity-20261203/
# COMMANDS.md  REPORT.md  probe_colony_rename.py  source-anchors.json  summary.json
```

## Notes

- GitNexus CLI (`.gitnexus/run.cjs`) is not present in this worktree, so the
  impact check was done by text search over the call sites, as the task allows.
- The Go test uses `t.TempDir()` via `hivehome.ResolveAt`; the Python probe uses
  `tempfile.mkdtemp`. Neither reads the operator's home.
- The probe script is evidence-only; it is not wired into `make ci`.
