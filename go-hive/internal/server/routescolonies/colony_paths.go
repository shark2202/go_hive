package routescolonies

// Session/path containment helpers for the colony delete and rename routes.
// A directory move must stop every live session whose worker lives below it,
// and the comparison runs on resolved symlinks so a linked hive tree still
// matches.

import (
	"os"
	"path/filepath"

	"github.com/shark2202/go_hive/go-hive/internal/server/routescoloniesimport"
)

func stopSessionsUnderPaths(deps Deps, roots ...string) {
	if deps.Sessions == nil {
		return
	}
	resolvedRoots := make([]string, 0, len(roots))
	for _, root := range roots {
		resolvedRoots = append(resolvedRoots, resolveExistingPath(root))
	}
	for _, session := range deps.Sessions() {
		if session.WorkerPath == "" {
			continue
		}
		workerPath := resolveExistingPath(session.WorkerPath)
		for _, root := range resolvedRoots {
			if colonyPathWithin(workerPath, root) {
				if deps.StopSession != nil {
					deps.StopSession(session.ID)
				}
				break
			}
		}
	}
}

// resolveExistingPath resolves symlinks for the deepest existing ancestor and
// re-joins the missing tail, so a not-yet-created worker path still compares
// against the resolved hive tree.
func resolveExistingPath(path string) string {
	cleaned := filepath.Clean(path)
	existing := cleaned
	var tail []string
	for {
		if _, err := os.Lstat(existing); err == nil {
			break
		}
		next := filepath.Dir(existing)
		if next == existing {
			break
		}
		tail = append([]string{filepath.Base(existing)}, tail...)
		existing = next
	}
	resolved, err := filepath.EvalSymlinks(existing)
	if err != nil {
		resolved = existing
	}
	for _, segment := range tail {
		resolved = filepath.Join(resolved, segment)
	}
	return resolved
}

func colonyPathWithin(path, root string) bool {
	return routescoloniesimport.PathWithin(path, root)
}
