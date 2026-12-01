package routescolonies

// Parity: framework/server/session_manager.py::_ensure_minimal_colony
//
// The scaffold writes metadata.json + worker.json only; skills/, runs/ and
// triggers.json belong to a colony that a real session opened, never to the
// scaffold.

import (
	"errors"
	"os"
	"path/filepath"
	"strings"
	"time"
	"unicode"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/server/routeutil"
)

// EnsureMinimalColony materialises metadata.json + worker.json for a colony
// path (mirrors framework/server/session_manager.py::_ensure_minimal_colony).
// An existing file is never rewritten.
func EnsureMinimalColony(home hivehome.Home, colonyID, queenName string) error {
	return ensureMinimalColony(home, colonyID, queenName)
}

// Parity: framework/server/session_manager.py::_ensure_minimal_colony
func ensureMinimalColony(home hivehome.Home, colonyID, queenName string) error {
	colonyDir := home.ColonyDir(colonyID)
	if err := os.MkdirAll(colonyDir, 0o755); err != nil {
		return err
	}

	metadataPath := filepath.Join(colonyDir, "metadata.json")
	if _, err := os.Stat(metadataPath); errors.Is(err, os.ErrNotExist) {
		meta := map[string]any{"name": colonyID, "created_at": float64(time.Now().UnixNano()) / 1e9}
		if queenName != "" {
			meta["queen_name"] = queenName
		}
		if err := routeutil.WriteJSONObjectAtomic(metadataPath, meta, ".metadata."); err != nil {
			return err
		}
	}

	workerPath := filepath.Join(colonyDir, "worker.json")
	if _, err := os.Stat(workerPath); errors.Is(err, os.ErrNotExist) {
		worker := map[string]any{
			"name":        humanizeSlug(colonyID),
			"description": "Colony " + colonyID,
			"tools":       []any{},
			"goal":        map[string]any{"description": "Work on tasks for colony " + colonyID},
		}
		if queenName != "" {
			worker["queen_name"] = queenName
		}
		if err := routeutil.WriteJSONObjectAtomic(workerPath, worker, ".worker."); err != nil {
			return err
		}
	}
	// Parity: _ensure_minimal_colony writes metadata.json + worker.json only.
	// skills/, runs/ and triggers.json are created when a real session opens
	// the colony, never by the scaffold.
	return nil
}

// humanizeSlug mirrors framework/utils/text.py::humanize_slug, including
// Python str.title()'s letter/non-letter word boundaries.
func humanizeSlug(slug string) string {
	lowered := strings.ReplaceAll(slug, "_", " ")
	runes := []rune(lowered)
	previousIsLetter := false
	for index, ch := range runes {
		if unicode.IsLetter(ch) {
			if previousIsLetter {
				runes[index] = unicode.ToLower(ch)
			} else {
				runes[index] = unicode.ToUpper(ch)
			}
			previousIsLetter = true
			continue
		}
		previousIsLetter = false
	}
	return string(runes)
}
