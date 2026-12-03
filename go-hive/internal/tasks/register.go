package tasks

// Parity: framework/tasks/tools/register.py
//
// RegisterTaskTools was test-only plumbing: it copied BuildSessionTools into an
// in-memory Registry, and only tests called it. Production wiring is done by
// internal/cli/toolcatalog/tasktools.go, internal/colony/worker_task_tools.go
// and internal/colony/overseer_tools.go, which all build the same
// BuildSessionTools slice. The helper was deleted on 2026-12-03; tests keep
// equivalent coverage through registerTaskToolsForTest in tools_test.go. This
// file remains only as the C12 module-inventory anchor for the Python
// reference module, which is kept intentionally under the go_hive-only scope.
