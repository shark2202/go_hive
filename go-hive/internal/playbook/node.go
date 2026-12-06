package playbook

// Node.js `.play.js` / `.play.ts` playbook support: an external Node process
// plus the shared stdio RPC bridge in bridge.go.
//
// Node is a specialization of the frozen transport ontology:
//   - wire shape, request handling, stall guard and process lifecycle are shared;
//   - Node adds only the interpreter resolver (HIVE_NODE), the embedded
//     bootstrap, the Node child environment and the TypeScript version gate.
//
// TypeScript uses Node's native type stripping (Node >= 22.6). No tsx, ts-node
// or esbuild dependency is introduced; enum/namespace/parameter properties and
// experimental decorators are rejected with an explicit load error.

import (
	"context"
	_ "embed"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
)

//go:embed node_bootstrap.js
var nodeBootstrapSource string

// ResolveNodeInterpreter finds the interpreter a Node playbook runs on:
// HIVE_NODE when set (an explicit deployment override), else `node`, else
// `nodejs` on PATH. Node 20+ is enforced by the bootstrap at startup;
// .play.ts additionally needs Node 22.6+.
func ResolveNodeInterpreter() (string, error) {
	if override := strings.TrimSpace(os.Getenv("HIVE_NODE")); override != "" {
		if filepath.IsAbs(override) || strings.ContainsRune(override, os.PathSeparator) {
			info, err := os.Stat(override)
			if err != nil {
				return "", &PythonUnavailableError{
					Reason: fmt.Sprintf("HIVE_NODE=%q is not usable: %v", override, err),
				}
			}
			if info.IsDir() {
				return "", &PythonUnavailableError{
					Reason: fmt.Sprintf("HIVE_NODE=%q is a directory, not an interpreter", override),
				}
			}
			return override, nil
		}
		if path, err := exec.LookPath(override); err == nil {
			return path, nil
		}
		return "", &PythonUnavailableError{
			Reason: fmt.Sprintf("HIVE_NODE=%q was not found on PATH", override),
		}
	}
	for _, name := range []string{"node", "nodejs"} {
		if path, err := exec.LookPath(name); err == nil {
			return path, nil
		}
	}
	return "", &PythonUnavailableError{
		Reason: "no Node.js interpreter found: looked for `node`, then `nodejs` on PATH. " +
			"Node playbooks need an external Node 20+ (Node 22.6+ for .play.ts); install it or set HIVE_NODE to the interpreter path",
	}
}

// StartNodePlaybook resolves the interpreter, starts the bootstrap, sends the
// script and waits for the synchronous load to report meta (or fail).
func StartNodePlaybook(ctx context.Context, script string, opts NodeOptions) (*NodePlaybook, error) {
	interpreter := strings.TrimSpace(opts.Interpreter)
	if interpreter == "" {
		resolved, err := ResolveNodeInterpreter()
		if err != nil {
			return nil, err
		}
		interpreter = resolved
		opts.Interpreter = interpreter
	}
	return startScriptPlaybook(ctx, script, opts, nodeSpec(nodeVersion(interpreter)))
}

func nodeSpec(version string) runtimeSpec {
	extra := []string{}
	if nodeSupportsTypeStripping(version) {
		extra = append(extra, "--experimental-strip-types")
	}
	return runtimeSpec{
		Language:           "node",
		BootstrapSource:    nodeBootstrapSource,
		ResolveInterpreter: ResolveNodeInterpreter,
		VersionErrorKind:   "NodeVersionError",
		ChildEnv:           nodeChildEnv,
		ExtraArgs:          extra,
	}
}

// nodeVersion returns "vX.Y.Z" or "" when the probe fails. The bootstrap also
// checks process.versions.node; this probe only decides whether to pass the
// type-stripping flag.
func nodeVersion(path string) string {
	out, err := exec.Command(path, "--version").Output()
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(out))
}

func nodeSupportsTypeStripping(version string) bool {
	v := strings.TrimPrefix(strings.TrimSpace(version), "v")
	parts := strings.SplitN(v, ".", 3)
	if len(parts) < 2 {
		return false
	}
	major, majorErr := strconv.Atoi(parts[0])
	minor, minorErr := strconv.Atoi(parts[1])
	if majorErr != nil || minorErr != nil {
		return false
	}
	return major > 22 || (major == 22 && minor >= 6)
}

// nodeChildEnv is the minimal environment the Node child sees. HIVE_* and
// provider credentials are never inherited; NODE_PATH is inherited so the
// script resolves the host's node_modules.
func nodeChildEnv() []string {
	env := []string{
		"NODE_NO_WARNINGS=1",
	}
	for _, name := range []string{
		"PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE",
		"TMPDIR", "TMP", "TEMP", "TZ",
		"NODE_PATH",
		// Windows essentials for starting a console program / Node bootstrap.
		"SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT",
		"USERPROFILE", "HOMEDRIVE", "HOMEPATH", "NUMBER_OF_PROCESSORS",
	} {
		if value, ok := os.LookupEnv(name); ok {
			env = append(env, name+"="+value)
		}
	}
	return env
}
