package channels

// Section-name entry-point discovery. Upstream start_channels iterates the
// installed hive.channels entry points and binds the one whose name matches a
// configuration section; a section never names the entry point itself. Go
// keeps the process boundary, so the host asks the embedded bridge which
// entry points the section's interpreter can see and then runs the same-name
// one through the ordinary bridge path. Discovery is lazy and cached per
// interpreter/python_path/env: a configuration that only uses Go stdio
// commands never starts Python, and several section-only channels with the
// same interpreter environment share one scan.
//
// Parity: framework/server/channels.py::_installed
// Parity: framework/server/channels.py::start_channels (section name -> entry
// point binding)
// Parity-exempt: running importlib.metadata in a child interpreter and caching
// the result per interpreter/python_path/env is the Go process-boundary
// adapter.

import (
	"context"
	"strings"
	"sync"
)

// entryPointDiscovery runs list once per distinct interpreter/python_path/env
// and remembers the installed names. An error is not cached: startOne reports
// it for the channel and a later host could retry with a repaired interpreter.
type entryPointDiscovery struct {
	list func(ctx context.Context, interpreter, pythonPath, env []string) ([]EntryPointInfo, error)

	mu    sync.Mutex
	cache map[string]map[string]bool
}

func newEntryPointDiscovery(list func(ctx context.Context, interpreter, pythonPath, env []string) ([]EntryPointInfo, error)) *entryPointDiscovery {
	return &entryPointDiscovery{list: list, cache: map[string]map[string]bool{}}
}

// installed returns the installed hive.channels entry-point names for one
// interpreter/python_path/env triple.
func (d *entryPointDiscovery) installed(ctx context.Context, interpreter, pythonPath, env []string) (map[string]bool, error) {
	key := discoveryKey(interpreter, pythonPath, env)
	d.mu.Lock()
	names, cached := d.cache[key]
	d.mu.Unlock()
	if cached {
		return names, nil
	}
	entries, err := d.list(ctx, interpreter, pythonPath, env)
	if err != nil {
		return nil, err
	}
	names = make(map[string]bool, len(entries))
	for _, entry := range entries {
		if name := strings.TrimSpace(entry.Name); name != "" {
			names[name] = true
		}
	}
	d.mu.Lock()
	d.cache[key] = names
	d.mu.Unlock()
	return names, nil
}

// discoveryKey distinguishes interpreter argv, PYTHONPATH entries and the
// section env without letting one list bleed into another; NUL cannot occur in
// a normal configuration string. The whole env participates because the
// bridge turns its PYTHONPATH into the interpreter's import path, and other
// section env vars (PYTHONHOME and friends) can also change what is visible:
// a different environment reruns the scan instead of trusting a stale answer.
func discoveryKey(interpreter, pythonPath, env []string) string {
	return strings.Join(interpreter, "\x00") + "\x01" +
		strings.Join(pythonPath, "\x00") + "\x01" +
		strings.Join(env, "\x00")
}
