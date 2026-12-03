# Commands — latest-only cleanup 2026-12-03

Worktree: `/Users/mac/hive/.wt/lane-latest-only`
Baseline: `11a1315b01553cbbea4bd564d2e32201cb054ba2`

## Before/after call-site scans

```bash
git grep -n -E 'NeedsMigrationV2|RunMigrationV2|migrateV2|migrate_v2' \
  11a1315b0 -- go_hive/go-hive go_hive/scripts   # -> rg-before-v2.txt

rg -n 'NeedsMigrationV2|RunMigrationV2|migrateV2' go_hive/go-hive \
  --glob '!internal/quality/*' --glob '!**/*_test.go'   # -> 0, rg-after-v2.txt

git grep -n -E 'queens/default|QueenSessionDir\("default"' \
  11a1315b0 -- go_hive/go-hive/internal          # -> fallback-before.txt

rg -n 'queens/default|QueenSessionDir\("default"' go_hive/go-hive/internal \
  --glob '!**/*_test.go'                         # -> fallback-after.txt
```

## Fixtures

```bash
uv run --no-project python3 go_hive/scripts/storage_compat_gen_fixture.py \
  --dest <scratch>/v2 --version v2
uv run --no-project python3 go_hive/scripts/storage_compat_gen_fixture.py \
  --fix-paths <scratch>/v2

uv run --no-project python3 go_hive/scripts/g2_home_fixture.py \
  --dest <scratch>/v2-rich --version v2-rich
uv run --no-project python3 go_hive/scripts/g2_home_fixture.py \
  --fix-paths <scratch>/v2-rich

go build -o <scratch>/storagecompat ./e2e/cmd/storagecompat
<scratch>/storagecompat migrate --home <scratch>/v2
<scratch>/storagecompat migrate --home <scratch>/v2-rich
<scratch>/storagecompat migrate --home <scratch>/v1
```

## Tests

```bash
go test ./internal/server -run 'TestStorageStartupMigrations' -count=1 -v
go test ./internal/cli \
  -run 'TestCreateChatSession(UsesQueenSessionsLayout|IgnoresLegacyDefaultSession|KeepsQueensSeparate|WithoutQueenBindsDefaultQueen|ResumeDoesNotCrossQueens)$' \
  -count=1 -v
go test ./internal/storage ./internal/cli ./internal/server ./internal/quality \
  ./e2e/cmd/storagecompat -count=1
make module-inventory-check          # from go_hive/go-hive
uv run --no-project python3 go_hive/scripts/gen_consistency_matrix.py --check
uv run --no-project python3 go_hive/scripts/verify_consistency_evidence.py --check
bash -n go_hive/scripts/{storage_compat_run,g2_home_e2e_run,emoh_exports_baseline}.sh
```

Full `make ci` was not run (targeted lane). The `ci` target is
`go_hive/go-hive/Makefile:434`; the root Makefile has no `ci` target.
