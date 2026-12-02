# Storage residual closure — SC-02 / SC-03 / SC-04 / SC-05 / SC-07

- Date: 2026-12-03 (CST)
- Worktree: `/Users/mac/hive/.wt/lane-storage-residual` (`lane/storage-residual`)
- Baseline: `759c4bb39`
- Implementation/tests commit: `986f530bf`
- Evidence commit: the commit that adds this directory
- Source of truth: `docs/storage-contract-diff.md` §5/§10, `go_hive/docs/storage-compat.html` §08
- Constraints honoured: no Python reference changes, no new dependencies, no loosening of Go credential permissions, no Go formatting rewrite solely to match Python.

## Verdict

| SC | Residual | Classification | Open? |
| --- | --- | --- | --- |
| SC-02 | JSON indentation / separators / key order | **accepted-text-level** | No (registered) |
| SC-03 | Timestamp rendering (`+00:00`/microseconds vs `Z`/nanos) | **accepted-text-level** | No (registered) |
| SC-04 | Credential directory/file permissions | **accepted-security-posture** | No (registered) |
| SC-05 | `provider_id` null vs `""` | **fixed** (display normalisation + regression) | No |
| SC-07 | Go scaffold extra `skills/`, `runs/`, empty `triggers.json` | **fixed** (already in baseline `546f59146`; verified + regression) | No |

No storage residual remains open on macOS. The only unverified boundaries are Windows/Linux hardware and real third-party OAuth refresh, unchanged from the prior report.

## Before / after

### SC-05 — `provider_id`

**Before** (baseline `759c4bb39`), the single-credential cross-read printed Go's zero value:

```text
$ go run ./e2e/cmd/storagecompat read-credential \
    --dir <py-home>/credentials --key <py-home>/secrets/credential_key --id demo_api_key
{"id": "demo_api_key", ..., "provider_id": ""}
```

Python writes an explicit `null` for the same credential, so the cross-read looked like a semantic difference even though the store round-trips it:

```json
{"id": "demo_api_key", ..., "provider_id": null}
```

**After** (`986f530bf`), both the single-id path and `--all` use `credentialDetailProbe` / `nilIfEmpty`:

```text
$ go run ./e2e/cmd/storagecompat read-credential ... --id demo_api_key
{"id": "demo_api_key", ..., "provider_id": null}

$ go run ./e2e/cmd/storagecompat read-credential ... --id demo_oauth
{"id": "demo_oauth", ..., "provider_id": "oauth2"}
```

Python reading the Go-written store is unchanged and correct:

```text
demo_api_key  provider_id=None (present=true)
demo_oauth    provider_id="oauth2" (present=true)
```

Neither writer emits an explicit `provider_id: ""`: Python's `str | None` default is `None`, and every provider assignment in the reference is a non-empty id. Go's zero value therefore maps to the same "no provider" state; Python reads a Go-omitted key as `None`, not `""`. The encrypted payload survives a Python-null → Go load/save → Python-read cycle as `None`; `sc05/sc05.json` records `provider_id`, index provider and index envelope equality all `true`. `TestProviderIDNullRoundTrip` pins that storage round-trip; `TestCredentialDetailProbeNormalizesUnsetProviderID` pins the display boundary.

### SC-07 — scaffold directories

The old Go scaffold (`7f5c83f88`) created `skills/`, `runs/` and an empty `triggers.json`. Baseline `546f59146` removed that: `ensureMinimalColony` stopped calling `ensureColonyScaffold` and returned after writing metadata+worker (`git show 546f59146 -- go_hive/go-hive/internal/server/routes_colonies.go`). The residual register was stale. This lane did **not** change product scaffold behaviour. It added a function-level regression test and a dual probe:

```text
python entries: [("metadata.json","file"), ("worker.json","file")]  extras: []
go     entries: [("metadata.json","file"), ("worker.json","file")]  extras: []
presence_equal=true  metadata_and_worker_only=true
```

The SC-04 probe independently reports `only_go=0`, so the Go home contains no scaffold-only extra path. `TestEnsureMinimalColonyWritesOnlyMetadataAndWorker` and the existing `TestScaffoldColonyCreatesMinimalLayoutOnly` both pass; the former also verifies a pre-existing skills/runs/triggers layout is not clobbered.

### SC-02 — JSON text

Measured over the 10 common JSON files written by the real Python and Go writers:

- parsed structure differences: **0**
- byte-identical files: **0**
- text-only differences: **10**

Examples:

| File | Python | Go | Parsed equal |
| --- | --- | --- | --- |
| `colonies/probe_colony/metadata.json` | `indent=2`, 58 bytes | single line, 52 bytes | yes |
| `conversations/meta.json` | insertion order (`system_prompt`, `max_context_tokens`, …), 229 bytes | sorted keys (`compaction_buffer_ratio`, …), compact, 216 bytes | yes |
| `conversations/parts/0000000000.json` | `seq, role, content, is_client_input` | `content, is_client_input, role, seq` | yes |

Decision: **do not change Go formatting**. The contract is field/type/presence, both parsers accept each other, and a byte-for-byte goal would be a separate, larger change.

### SC-03 — timestamps

- Fixed timestamps whose text differs but whose instant is identical: **3**
  - credentials index `demo_oauth.expires_at`: `2026-12-31T00:00:00+00:00` vs `2026-12-31T00:00:00Z`
  - checkpoint `created_at`: `2026-01-01T00:00:00+00:00` vs `2026-01-01T00:00:00Z`
  - checkpoints index `created_at`: same
- Wall-clock timestamps excluded because the two writers ran about 1 s apart: **5** (`created_at`/`updated_at`/`generated_at` in the credentials index)
- Instant mismatches: **0**

Decision: **accepted-text-level**. The tracker `_tracker_meta.updated_at` was already aligned to `+00:00`/seconds in §4.1; changing every remaining writer to Python's microsecond text has a wider blast radius than the residual justifies.

### SC-04 — permissions

`storage_sc04_06_run.sh --suite sc04` (temporary homes, umask 0022):

| Count | Value |
| --- | ---: |
| Compared paths | 36 |
| Equal modes | 26 |
| Different modes | 10 |
| Only Python | 0 |
| Only Go | 0 |

All 10 differences are Go-stricter:

- 4 directories: Go `0700`, Python `0755` (`credentials`, `credentials/credentials`, `credentials/metadata`, `secrets`)
- 6 files: Go `0600`, Python `0644` (colony metadata/worker, credential `.enc` ×2, index, credential key)

Decision: **accepted-security-posture**. Loosening Go to `0755`/`0644` would be a security regression. The correct follow-up is an upstream Python change to tighten its credential directories, tracked separately, not in this lane.

## Tests

All run with `go test -count=1`; logs are in `sc05/` and `sc07/`.

| Command | Result |
| --- | --- |
| `go test -run TestProviderIDNullRoundTrip -v ./internal/credentials` | PASS |
| `go test -run 'TestCredentialDetailProbeNormalizesUnsetProviderID|TestReadCredentialCommandPrintsNullProviderID' -v ./e2e/cmd/storagecompat` | PASS |
| `go test -run 'TestScaffoldColonyCreatesMinimalLayoutOnly|TestEnsureMinimalColonyWritesOnlyMetadataAndWorker' -v ./internal/server/routescolonies` | PASS |
| `go test ./internal/credentials ./internal/server/routescolonies ./e2e/cmd/storagecompat` | PASS (3 packages) |

## Files changed

Implementation/tests (`986f530bf`):

- `go_hive/go-hive/e2e/cmd/storagecompat/main.go` — single-id output uses `credentialDetailProbe`; add `scaffold-probe`
- `go_hive/go-hive/e2e/cmd/storagecompat/main_test.go` — SC-05 display regression
- `go_hive/go-hive/internal/credentials/storage_test.go` — SC-05 storage round-trip regression
- `go_hive/go-hive/internal/server/routescolonies/colony_scaffold_test.go` — SC-07 function-level regression
- `go_hive/scripts/storage_compat_probes.py` — Python `scaffold-probe`
- `go_hive/scripts/storage_residual_audit.py` — JSON-text/credentials/colony-tree evidence collector
- `go_hive/scripts/storage_residual_run.sh` — reproducible evidence run
- `docs/storage-contract-diff.md`, `go_hive/docs/storage-compat.html`, `go_hive/docs/g2-lossless-replacement.html`, `go_hive/docs/alignment-gaps-20261202.md`, `go_hive/contracts/invariants.json` — register updates

No Python reference file and no Go product writer was changed for SC-02/03/04/05/07; the only Go product-adjacent change is the cross-read harness output.

## Residual

- SC-02/03: accepted-text-level, not byte-identical. If a future consumer requires byte identity, open a separate formatting goal; do not fold it into field parity.
- SC-04: accepted-security-posture; Python remains looser than Go until an upstream Python credential-permission fix lands.
- SC-05/SC-07: closed. No open code residual.
- Unverified: Windows/Linux hardware; real third-party OAuth refresh; corrupted/oversized user data.

## Reproduce

```bash
bash go_hive/scripts/storage_residual_run.sh \
  --work /tmp/storage-residual-work \
  --out go_hive/docs/e2e-assets/storage-residual-20261203
```

The run uses `uv` for Python, a temporary `HIVE_HOME` per side, a fixed fake Fernet key, and prints no secret values. See `COMMANDS.md` for the individual commands and observed output.
