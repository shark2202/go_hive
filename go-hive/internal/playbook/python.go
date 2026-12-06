package playbook

// Python `.play.py` playbook support: an external interpreter + stdio RPC.
//
// The shared bridge lives in bridge.go; this file only holds the Python
// interpreter resolver, the embedded bootstrap source and the Python-specific
// child environment. Upstream executes playbooks in-process, so the external
// interpreter and process boundary are the Go adapter, not an upstream
// behavior.

import (
	"context"
	_ "embed"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

//go:embed python_bootstrap.py
var pythonBootstrapSource string

// ResolvePythonInterpreter finds the interpreter a Python playbook runs on:
// HIVE_PYTHON when set (an explicit deployment override), else `python3`, else
// `python` on PATH. Python 3.8+ is enforced by the bootstrap at startup.
func ResolvePythonInterpreter() (string, error) {
	if override := strings.TrimSpace(os.Getenv("HIVE_PYTHON")); override != "" {
		if filepath.IsAbs(override) || strings.ContainsRune(override, os.PathSeparator) {
			info, err := os.Stat(override)
			if err != nil {
				return "", &PythonUnavailableError{
					Reason: fmt.Sprintf("HIVE_PYTHON=%q is not usable: %v", override, err),
				}
			}
			if info.IsDir() {
				return "", &PythonUnavailableError{
					Reason: fmt.Sprintf("HIVE_PYTHON=%q is a directory, not an interpreter", override),
				}
			}
			return override, nil
		}
		if path, err := exec.LookPath(override); err == nil {
			return path, nil
		}
		return "", &PythonUnavailableError{
			Reason: fmt.Sprintf("HIVE_PYTHON=%q was not found on PATH", override),
		}
	}
	for _, name := range []string{"python3", "python"} {
		if path, err := exec.LookPath(name); err == nil {
			return path, nil
		}
	}
	return "", &PythonUnavailableError{
		Reason: "no Python interpreter found: looked for `python3`, then `python` on PATH. " +
			"Python playbooks need an external Python 3.8+; install it or set HIVE_PYTHON to the interpreter path",
	}
}

// StartPythonPlaybook resolves the interpreter, starts the bootstrap, sends
// the script and waits for the synchronous load to report meta (or fail). The
// returned handle is ready for Execute.
func StartPythonPlaybook(ctx context.Context, script string, opts PythonOptions) (*PythonPlaybook, error) {
	return startScriptPlaybook(ctx, script, opts, pythonSpec())
}

func pythonSpec() runtimeSpec {
	return runtimeSpec{
		Language:           "python",
		BootstrapSource:    pythonBootstrapSource,
		ResolveInterpreter: ResolvePythonInterpreter,
		VersionErrorKind:   "PythonVersionError",
		ChildEnv:           pythonChildEnv,
		ExtraArgs:          []string{"-u"},
	}
}

// pythonChildEnv builds the deliberately small environment the child sees:
// interpreter plumbing plus locale/temp essentials, never HIVE_* secrets or
// provider credentials from the host process.
func pythonChildEnv() []string {
	env := []string{
		"PYTHONUNBUFFERED=1",
		"PYTHONDONTWRITEBYTECODE=1",
		"PYTHONIOENCODING=utf-8",
	}
	for _, name := range []string{
		"PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE",
		"TMPDIR", "TMP", "TEMP", "TZ",
		// Windows essentials for starting a console program / Python bootstrap.
		"SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT",
		"USERPROFILE", "HOMEDRIVE", "HOMEPATH", "NUMBER_OF_PROCESSORS",
	} {
		if value, ok := os.LookupEnv(name); ok {
			env = append(env, name+"="+value)
		}
	}
	return env
}
