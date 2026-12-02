package channels

// Section-name entry-point discovery: the Go host resolves an enabled
// section that names neither command nor entry_point to the installed
// hive.channels entry point with the same name. Injected discovery covers the
// host decisions without an interpreter; the end-to-end bridge path lives in
// the section-only tests here and in python_test.go.

import (
	"context"
	"errors"
	"fmt"
	"path/filepath"
	"strings"
	"testing"
)

// TestSectionOnlyChannelStartsTheInstalledEntryPoint is the end-to-end
// contract: a section with no command/entry_point binds the installed
// hive.channels entry point with the same name and runs it through the
// embedded bridge.
//
// Parity: core/framework/server/channels.py::start_channels
func TestSectionOnlyChannelStartsTheInstalledEntryPoint(t *testing.T) {
	site := writeFakePythonPackage(t, "w158auto", "w158auto", fakePythonChannelSource)
	record := filepath.Join(t.TempDir(), "auto.jsonl")
	host := startFakeHost(t, map[string]any{"channels": map[string]any{
		"w158auto": map[string]any{
			"enabled":     true,
			"interpreter": []any{requirePython3(t)},
			"python_path": []any{site.Root},
			"env":         []any{"W158_RECORD=" + record},
		},
	}}, newFakeBackend(), nil)

	if state := host.States()["w158auto"]; state["state"] != "running" {
		t.Fatalf("state = %#v, want running", state)
	}
	start := recordByKind(t, waitRecords(t, record, 1), "start")
	if start["name"] != "w158auto" {
		t.Fatalf("host.name = %v, want the section name", start["name"])
	}
}

// TestSectionOnlyDiscoveryHonorsSectionEnvironment keeps discovery and launch
// on the same environment: a package reachable only through the section's
// PYTHONPATH is found, exactly as an explicit entry_point would be.
//
// Parity: core/framework/server/channels.py::_installed
func TestSectionOnlyDiscoveryHonorsSectionEnvironment(t *testing.T) {
	site := writeFakePythonPackage(t, "w158envauto", "w158envauto", fakePythonChannelSource)
	record := filepath.Join(t.TempDir(), "envauto.jsonl")
	host := startFakeHost(t, map[string]any{"channels": map[string]any{
		"w158envauto": map[string]any{
			"enabled":     true,
			"interpreter": []any{requirePython3(t)},
			"env":         []any{"PYTHONPATH=" + site.Root, "W158_RECORD=" + record},
		},
	}}, newFakeBackend(), nil)

	if state := host.States()["w158envauto"]; state["state"] != "running" {
		t.Fatalf("state = %#v, want running", state)
	}
	recordByKind(t, waitRecords(t, record, 1), "start")
}

// TestExplicitEntryPointSkipsDiscovery keeps entry_point authoritative: a
// channel that names one starts without asking the interpreter what is
// installed, even when the section name itself is not an entry point.
//
// Parity: core/framework/server/channels.py::start_channels
func TestExplicitEntryPointSkipsDiscovery(t *testing.T) {
	site := writeFakePythonPackage(t, "w158explicit", "w158explicit", fakePythonChannelSource)
	record := filepath.Join(t.TempDir(), "explicit.jsonl")
	calls := 0
	host := startFakeHost(t, map[string]any{"channels": map[string]any{
		"renamed": map[string]any{
			"enabled":     true,
			"entry_point": "w158explicit",
			"interpreter": []any{requirePython3(t)},
			"python_path": []any{site.Root},
			"env":         []any{"W158_RECORD=" + record},
		},
	}}, newFakeBackend(), func(options *HostOptions) {
		options.DiscoverEntryPoints = func(context.Context, []string, []string, []string) ([]EntryPointInfo, error) {
			calls++
			return nil, errors.New("discovery must not run for an explicit entry_point")
		}
	})

	if calls != 0 {
		t.Fatalf("discovery calls = %d, want 0 for an explicit entry_point", calls)
	}
	if state := host.States()["renamed"]; state["state"] != "running" {
		t.Fatalf("state = %#v, want running", state)
	}
	recordByKind(t, waitRecords(t, record, 1), "start")
}

// TestSectionOnlyWithoutInstalledEntryPointFails keeps the loud-failure rule:
// upstream ignores a configured name that is not installed, Go reports it.
//
// Parity: core/framework/server/channels.py::start_channels
func TestSectionOnlyWithoutInstalledEntryPointFails(t *testing.T) {
	host := startFakeHost(t, map[string]any{"channels": map[string]any{
		"ghost": map[string]any{"enabled": true},
	}}, newFakeBackend(), func(options *HostOptions) {
		options.DiscoverEntryPoints = func(context.Context, []string, []string, []string) ([]EntryPointInfo, error) {
			return []EntryPointInfo{{Name: "someone_else", Value: "pkg:Factory"}}, nil
		}
	})

	state := host.States()["ghost"]
	if state["state"] != "failed" {
		t.Fatalf("state = %#v, want failed", state)
	}
	message, _ := state["error"].(string)
	if !strings.Contains(message, `no installed hive.channels entry point named "ghost"`) {
		t.Fatalf("error = %q", message)
	}
}

// TestSectionOnlyDiscoveryErrorFailsTheChannel reports a discovery failure as
// that channel's failed state instead of an empty installed set.
//
// Parity: core/framework/server/channels.py::_installed
func TestSectionOnlyDiscoveryErrorFailsTheChannel(t *testing.T) {
	host := startFakeHost(t, map[string]any{"channels": map[string]any{
		"ghost": map[string]any{"enabled": true},
	}}, newFakeBackend(), func(options *HostOptions) {
		options.DiscoverEntryPoints = func(context.Context, []string, []string, []string) ([]EntryPointInfo, error) {
			return nil, errors.New("no Python interpreter found")
		}
	})

	state := host.States()["ghost"]
	if state["state"] != "failed" {
		t.Fatalf("state = %#v, want failed", state)
	}
	message, _ := state["error"].(string)
	if !strings.Contains(message, "entry point discovery failed: no Python interpreter found") {
		t.Fatalf("error = %q", message)
	}
}

// TestDiscoveryErrorsArePerChannelAndNotCached gives every section-only
// channel its own failure: a failed scan is not stored as an empty installed
// set, so the second channel reports the interpreter error too instead of a
// misleading "entry point not installed".
//
// Parity: core/framework/server/channels.py::_installed
func TestDiscoveryErrorsArePerChannelAndNotCached(t *testing.T) {
	calls := 0
	host := startFakeHost(t, map[string]any{"channels": map[string]any{
		"one": map[string]any{"enabled": true},
		"two": map[string]any{"enabled": true},
	}}, newFakeBackend(), func(options *HostOptions) {
		options.DiscoverEntryPoints = func(context.Context, []string, []string, []string) ([]EntryPointInfo, error) {
			calls++
			return nil, errors.New("interpreter exploded")
		}
	})

	if calls != 2 {
		t.Fatalf("discovery calls = %d, want one per section-only channel", calls)
	}
	states := host.States()
	for _, name := range []string{"one", "two"} {
		state := states[name]
		if state["state"] != "failed" {
			t.Fatalf("%s state = %#v, want failed", name, state)
		}
		message, _ := state["error"].(string)
		if !strings.Contains(message, "entry point discovery failed: interpreter exploded") ||
			!strings.Contains(message, `named "`+name+`"`) {
			t.Fatalf("%s error = %q", name, message)
		}
	}
}

// TestDiscoveryUsesTheSectionEnvironment checks the section's interpreter,
// python_path and env (the bridge keys) are what discovery observes.
//
// Parity: core/framework/server/channels.py::_installed
func TestDiscoveryUsesTheSectionEnvironment(t *testing.T) {
	var gotInterpreter, gotPath, gotEnv []string
	host := startFakeHost(t, map[string]any{"channels": map[string]any{
		"ghost": map[string]any{
			"enabled":     true,
			"interpreter": []any{"/opt/py/bin/python3"},
			"python_path": []any{"/opt/channels"},
			"env":         []any{"W158_TOKEN=from-section"},
		},
	}}, newFakeBackend(), func(options *HostOptions) {
		options.DiscoverEntryPoints = func(_ context.Context, interpreter, pythonPath, env []string) ([]EntryPointInfo, error) {
			gotInterpreter = append([]string(nil), interpreter...)
			gotPath = append([]string(nil), pythonPath...)
			gotEnv = append([]string(nil), env...)
			return nil, nil
		}
	})
	if state := host.States()["ghost"]; state["state"] != "failed" {
		t.Fatalf("state = %#v, want failed", state)
	}
	if strings.Join(gotInterpreter, "|") != "/opt/py/bin/python3" ||
		strings.Join(gotPath, "|") != "/opt/channels" ||
		strings.Join(gotEnv, "|") != "W158_TOKEN=from-section" {
		t.Fatalf("discovery saw interpreter=%v python_path=%v env=%v", gotInterpreter, gotPath, gotEnv)
	}
}

// TestDiscoveryRunsOnlyWhenASectionNeedsIt pins the lazy behavior behind the
// registered "installed entry points without a section are not listed as off"
// difference: a command-only (or fully disabled) configuration never asks an
// interpreter what is installed, so no unconfigured entry point appears in
// the state map.
//
// Parity-exempt: upstream scans in-process on every serve start; deferring the
// scan is the Go process-boundary extension.
func TestDiscoveryRunsOnlyWhenASectionNeedsIt(t *testing.T) {
	calls := 0
	record := t.TempDir() + "/plugin.jsonl"
	host := startFakeHost(t, map[string]any{"channels": map[string]any{
		"stdio": fakeSection("recorder", record, map[string]any{"subscribe_session": "session_1"}),
		"off":   map[string]any{"enabled": false},
	}}, newFakeBackend(), func(options *HostOptions) {
		options.DiscoverEntryPoints = func(context.Context, []string, []string, []string) ([]EntryPointInfo, error) {
			calls++
			return []EntryPointInfo{{Name: "installed_only", Value: "pkg:Factory"}}, nil
		}
	})
	if calls != 0 {
		t.Fatalf("discovery calls = %d, want 0 for a command-only configuration", calls)
	}
	states := host.States()
	if _, listed := states["installed_only"]; listed {
		t.Fatalf("an installed entry point without a section was listed: %#v", states)
	}
	if states["stdio"]["state"] != "running" || states["off"]["state"] != "off" {
		t.Fatalf("states = %#v", states)
	}
}

// TestDiscoveryCacheKeyIncludesInterpreterPythonPathAndEnv keeps one scan from
// bleeding into another channel's view: interpreter, python_path and env all
// participate in the key, while an identical triple shares a single scan.
//
// Parity-exempt: discovery caching is the Go process-boundary adapter.
func TestDiscoveryCacheKeyIncludesInterpreterPythonPathAndEnv(t *testing.T) {
	calls := map[string]int{}
	host := startFakeHost(t, map[string]any{"channels": map[string]any{
		"one": map[string]any{
			"enabled": true, "interpreter": []any{"/py/one"},
			"python_path": []any{"/site/a"}, "env": []any{"W158_TOKEN=a"},
		},
		"two": map[string]any{"enabled": true, "interpreter": []any{"/py/two"}},
		"three": map[string]any{
			"enabled": true, "interpreter": []any{"/py/one"},
			"python_path": []any{"/site/a"}, "env": []any{"W158_TOKEN=a"},
		},
		"four": map[string]any{
			"enabled": true, "interpreter": []any{"/py/one"},
			"python_path": []any{"/site/b"}, "env": []any{"W158_TOKEN=a"},
		},
		"five": map[string]any{
			"enabled": true, "interpreter": []any{"/py/one"},
			"python_path": []any{"/site/a"}, "env": []any{"W158_TOKEN=b"},
		},
	}}, newFakeBackend(), func(options *HostOptions) {
		options.DiscoverEntryPoints = func(_ context.Context, interpreter, pythonPath, env []string) ([]EntryPointInfo, error) {
			key := fmt.Sprintf("%s|%s|%s", strings.Join(interpreter, "|"), strings.Join(pythonPath, "|"), strings.Join(env, "|"))
			calls[key]++
			return nil, nil
		}
	})

	want := map[string]int{
		"/py/one|/site/a|W158_TOKEN=a": 1,
		"/py/two||":                    1,
		"/py/one|/site/b|W158_TOKEN=a": 1,
		"/py/one|/site/a|W158_TOKEN=b": 1,
	}
	if len(calls) != len(want) {
		t.Fatalf("scans = %#v, want %#v", calls, want)
	}
	for key, count := range want {
		if calls[key] != count {
			t.Fatalf("scans = %#v, want %#v", calls, want)
		}
	}
	for name, state := range host.States() {
		if state["state"] != "failed" {
			t.Fatalf("%s state = %#v, want failed", name, state)
		}
	}
}
