package pipeline

import (
	"io/fs"
	"log"
	"os"
	"path/filepath"
	"sync"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/skills"
)

const (
	// defaultSkillWatchInterval is the polling cadence. The Go port has no
	// watchfiles dependency, so the manager's watched directories are
	// polled instead of receiving filesystem events.
	defaultSkillWatchInterval = time.Second
	// defaultSkillWatchDebounce matches upstream's watchfiles debounce:
	// changes must be quiet for this long before the catalog reloads.
	defaultSkillWatchDebounce = time.Second
)

// skillFileStamp is one watched path's change fingerprint.
type skillFileStamp struct {
	modTime time.Time
	size    int64
}

// skillWatchSnapshot maps every watched SKILL.md / override file to its
// fingerprint at scan time.
type skillWatchSnapshot map[string]skillFileStamp

// SkillWatcher polls a SkillsManager's watched roots and reloads the manager
// when a SKILL.md or the queen overrides file changes — the Go counterpart of
// upstream's asyncio watchfiles task.
//
// Parity: core/framework/skills/manager.py::SkillsManager.start_watching
type SkillWatcher struct {
	manager  *skills.SkillsManager
	interval time.Duration
	debounce time.Duration

	stop     chan struct{}
	done     chan struct{}
	stopOnce sync.Once
}

// StartSkillWatcher starts a watcher over the manager's discovered roots. It
// returns nil when there is nothing to watch, exactly as upstream's
// start_watching is a silent no-op without watchfiles or watched paths.
func StartSkillWatcher(manager *skills.SkillsManager, interval, debounce time.Duration) *SkillWatcher {
	if manager == nil || (len(manager.WatchedDirs()) == 0 && len(manager.WatchedFiles()) == 0) {
		return nil
	}
	if interval <= 0 {
		interval = defaultSkillWatchInterval
	}
	if debounce < 0 {
		debounce = 0
	}
	watcher := &SkillWatcher{
		manager:  manager,
		interval: interval,
		debounce: debounce,
		stop:     make(chan struct{}),
		done:     make(chan struct{}),
	}
	// Take the baseline before returning so a write that races the goroutine's
	// first wake-up still counts as a change.
	baseline := watcher.scan()
	go watcher.run(baseline)
	return watcher
}

// Stop ends the watch loop and waits for it to exit. It is safe to call more
// than once and on a nil watcher.
func (w *SkillWatcher) Stop() {
	if w == nil {
		return
	}
	w.stopOnce.Do(func() { close(w.stop) })
	<-w.done
}

// run polls the watched paths, waits for a quiet debounce window after the
// last change, then reloads the manager and rescans (a reload can discover new
// roots).
func (w *SkillWatcher) run(snapshot skillWatchSnapshot) {
	defer close(w.done)
	ticker := time.NewTicker(w.interval)
	defer ticker.Stop()

	var pendingSince time.Time
	for {
		select {
		case <-w.stop:
			return
		case now := <-ticker.C:
			current := w.scan()
			if !snapshotsEqual(snapshot, current) {
				snapshot = current
				pendingSince = now
			}
			if pendingSince.IsZero() || now.Sub(pendingSince) < w.debounce {
				continue
			}
			pendingSince = time.Time{}
			lock := w.manager.MutationLock()
			lock.Lock()
			err := w.manager.Reload()
			lock.Unlock()
			if err != nil {
				// Upstream logs and keeps the previous prompts.
				log.Printf("Skill reload failed; keeping previous prompts: %v", err)
			}
			// Discovery can add or drop scopes on reload.
			snapshot = w.scan()
		}
	}
}

// scan fingerprints every SKILL.md under the watched directories plus the
// watched override files. A missing override file is recorded with a zero
// stamp so its later creation counts as a change.
func (w *SkillWatcher) scan() skillWatchSnapshot {
	snapshot := skillWatchSnapshot{}
	for _, dir := range w.manager.WatchedDirs() {
		if dir == "" {
			continue
		}
		_ = filepath.WalkDir(dir, func(path string, entry fs.DirEntry, err error) error {
			if err != nil {
				// A disappearing directory is itself a change; the reload's
				// own discovery decides what remains.
				return nil
			}
			if entry.IsDir() || entry.Name() != "SKILL.md" {
				return nil
			}
			if info, statErr := entry.Info(); statErr == nil {
				snapshot[path] = skillFileStamp{modTime: info.ModTime(), size: info.Size()}
			}
			return nil
		})
	}
	for _, path := range w.manager.WatchedFiles() {
		if path == "" {
			continue
		}
		if info, err := os.Stat(path); err == nil && !info.IsDir() {
			snapshot[path] = skillFileStamp{modTime: info.ModTime(), size: info.Size()}
		} else {
			snapshot[path] = skillFileStamp{}
		}
	}
	return snapshot
}

func snapshotsEqual(left, right skillWatchSnapshot) bool {
	if len(left) != len(right) {
		return false
	}
	for path, stamp := range left {
		if other, ok := right[path]; !ok || other != stamp {
			return false
		}
	}
	return true
}
