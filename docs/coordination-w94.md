# Wave 94 coordination — package-consistency P0 closure

Baseline: `8c1f18d6` (main, after response n-gram stall commit).
Source report: `go_hive/docs/reports/package-consistency-20261124/report.md`.

## File ownership (exclusive)

| Lane | Worktree | Owns | Must not touch |
|---|---|---|---|
| w94/server-wiring | `.wt/w94-server-wiring` | `internal/server/app.go`, `routes_messages_extra.go`, `routes_queens.go`, `routes_queens_sessions.go`, `routes_sentinel.go`, new server tests | credentials, colony, llm, agentloop |
| w94/credentials | `.wt/w94-credentials` | `internal/credentials/**`, `internal/server/routes_credentials*.go`, `internal/cli/cred.go` | `app.go`, other server routes |
| w94/colony | `.wt/w94-colony` | `internal/colony/**` | server, agentloop, credentials |
| w94/data-safety | `.wt/w94-data-safety` | `internal/tracker/**`, `internal/tasks/**`, `internal/mcpregistry/**` | server, tools, colony |
| w94/llm | `.wt/w94-llm` | `internal/llm/**` | agentloop, server |
| w94/agentloop | `.wt/w94-agentloop` | `internal/agentloop/**`, `internal/tools/execute.go` | llm, colony, server |
| w94/memory-soul | `.wt/w94-memory-soul` | `internal/memory/**`, `internal/soul/**`, `internal/cli/loader_soul_daily.go`, `internal/server/routes_soul*.go` | other server routes, app.go |
| w94/tools-storage | `.wt/w94-tools-storage` | `internal/pdf/**`, `internal/storage/**`, `internal/maintenance/**` | tools/execute.go, app.go |

## Lane rules

- Work only in the assigned worktree; branch already exists.
- Read the report section and the upstream Python code before editing.
- Every new test needs `// Parity: <python path>::<test>` or `// Parity-exempt: <reason>`.
- Commit each completed file group with `git add <paths> && git commit -m "fix(<scope>): ..."`.
- Run targeted `go test` and `gofmt`; do not run full `make ci` (main gate owns that).
- No new dependencies, no Makefile/go.mod edits, no unrelated refactors.
- If a fix needs a shared file outside ownership, stop and report the blocker instead of editing it.
