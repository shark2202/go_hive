package tasks

// Parity: framework/tasks/scoping.py
//
// The graph-era scoping helpers (SessionTaskListID, ColonyTaskListID,
// ParseTaskListID, ResolveTaskListID) were test-only: after the unregistered
// colony_template_* tools were removed they had no production caller. They
// were deleted on 2026-12-03; Go task lists are scoped by ExecContext and the
// session storage layout in context.go/store.go. This file remains only as the
// C12 module-inventory anchor for the Python reference module, which is kept
// intentionally under the go_hive-only scope.
