package playbook

// Shared, language-neutral stdio bridge for script playbooks.
//
// Python (.play.py) and Node (.play.js/.play.ts) differ only in:
//   - the interpreter resolver (HIVE_PYTHON vs HIVE_NODE),
//   - the embedded bootstrap source (python_bootstrap.py vs node_bootstrap.js),
//   - interpreter argv and the child environment.
//
// Everything else is shared: the line JSON-RPC protocol, request handling,
// stall guard, process-group lifecycle, error mapping and result envelope. The
// transport contract is frozen in docs/playbook-transport-stdio-design.json.

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"
)

const (
	// pythonLoadTimeout bounds the synchronous load phase (compile + exec at
	// module scope + meta validation). A module-level infinite loop is the case
	// this exists for; a real script's imports finish far inside it.
	pythonLoadTimeout = 120 * time.Second
	// pythonDefaultTimeout is the per-worker dispatch default the bootstrap
	// receives (upstream PlaybookRun(default_timeout=600)). It is NOT a cap on
	// the whole run: upstream never bounds run() as a whole.
	pythonDefaultTimeout = 600 * time.Second
	// pythonStallGrace is added to the worker timeout to form the default
	// no-activity budget. A dispatch_one answer can legitimately stay silent for
	// a full worker timeout, so the silence guard must sit above it.
	pythonStallGrace = 300 * time.Second
	// pythonMaxLineBytes caps one protocol line.
	pythonMaxLineBytes = 32 << 20
	// pythonMaxStderrBytes keeps the tail of stderr for diagnostics.
	pythonMaxStderrBytes = 64 << 10
	// pythonKillGrace is how long SIGTERM gets before SIGKILL.
	pythonKillGrace = 2 * time.Second
)

// DefaultStallTimeout is the parent-side silence guard a run gets when
// ScriptOptions.StallTimeout is unset: one full worker dispatch
// (pythonDefaultTimeout) plus pythonStallGrace.
func DefaultStallTimeout() time.Duration { return pythonDefaultTimeout + pythonStallGrace }

// PythonUnavailableError means the environment cannot run the requested
// language: no interpreter on PATH, a bad HIVE_* override, or an interpreter
// too old to run the bootstrap. Callers should report `unsupported` with this
// reason rather than pretending a run happened.
type PythonUnavailableError struct {
	Reason string
}

func (e *PythonUnavailableError) Error() string {
	if e == nil || e.Reason == "" {
		return "no script interpreter is available"
	}
	return e.Reason
}

// IsPythonUnavailable reports whether err is an environment-capability error
// (as opposed to a script/bridge failure).
func IsPythonUnavailable(err error) bool {
	var target *PythonUnavailableError
	return errors.As(err, &target)
}

// PythonScriptError is a script-level failure reported by the bootstrap: it
// wraps the script's own root cause (SyntaxError, NameError, validation
// errors) with the upstream-style concise line and full traceback.
type PythonScriptError struct {
	Kind      string
	Message   string
	Concise   string
	Traceback string
	Stage     string // "load" or "run"
}

func (e *PythonScriptError) Error() string {
	if e == nil {
		return ""
	}
	if e.Concise != "" {
		return e.Concise
	}
	if e.Kind != "" {
		return e.Kind + ": " + e.Message
	}
	return e.Message
}

// PythonBridgeError is a transport failure: the child died, wrote non-JSON, or
// could not be started. It is never a script success.
type PythonBridgeError struct {
	Message  string
	Stderr   string
	ExitCode int
	HasExit  bool
}

func (e *PythonBridgeError) Error() string {
	if e == nil {
		return ""
	}
	var b strings.Builder
	b.WriteString(e.Message)
	if e.HasExit {
		fmt.Fprintf(&b, " (exit code %d)", e.ExitCode)
	}
	if e.Stderr != "" {
		b.WriteString("; stderr: ")
		b.WriteString(e.Stderr)
	}
	return b.String()
}

// ScriptOptions wires one script-playbook run. DispatchOne and QueryRows are
// the same two colony callables the upstream runner receives. Language-neutral:
// Python and Node share it.
type ScriptOptions struct {
	DispatchOne DispatchOne
	QueryRows   QueryRows
	RunID       string
	SourcePath  string
	Interpreter string
	// NodeModulesPath, when set for a Node run, is symlinked into the temp
	// work dir as <workDir>/node_modules. ESM resolves bare imports from the
	// importing file's directory tree, so this is how a playbook can depend on
	// the colony's or the host project's installed npm packages. The bridge
	// never installs or manages dependencies.
	NodeModulesPath string
	DefaultTimeout  *time.Duration
	// StallTimeout bounds how long the bridge may stay silent before Execute
	// kills it and reports the stall. Zero means "use DefaultTimeout +
	// pythonStallGrace". Deliberately not an env var.
	StallTimeout   *time.Duration
	ConcurrencyCap *int
}

// PythonOptions and NodeOptions are aliases so existing call sites and tests
// keep their names while the implementation is shared.
type PythonOptions = ScriptOptions
type NodeOptions = ScriptOptions

// runtimeSpec is the only language-specific seam in the shared bridge.
type runtimeSpec struct {
	Language           string
	BootstrapSource    string
	ResolveInterpreter func() (string, error)
	VersionErrorKind   string
	ChildEnv           func() []string
	ExtraArgs          []string
}

// ScriptPlaybook is a loaded script whose process is waiting for the run
// command. Call Close when done; it is idempotent.
type ScriptPlaybook struct {
	RunID         string
	Meta          map[string]any
	PythonVersion string // generic runtime version (kept for compatibility)
	Interpreter   string
	Language      string

	dispatchOne    DispatchOne
	queryRows      QueryRows
	defaultTimeout time.Duration
	stallTimeout   time.Duration
	lastActivity   time.Time

	cmd        *exec.Cmd
	stdin      io.WriteCloser
	workDir    string
	stderr     *pythonTailBuffer
	events     chan bridgeEvent
	closed     chan struct{}
	waitDone   chan struct{}
	readDone   chan struct{}
	stderrDone chan struct{}
	closeOnce  sync.Once
	termOnce   sync.Once
	writeMu    sync.Mutex

	// reqMu guards the bridge-request bookkeeping used by a stall report:
	// served counts answered child requests, reqInFlight names the ones whose
	// answer has not been written yet.
	reqMu       sync.Mutex
	reqServed   int
	reqInFlight map[int64]string

	ctxMu sync.Mutex
	ctx   context.Context
}

// PythonPlaybook and NodePlaybook are aliases for the shared implementation.
type PythonPlaybook = ScriptPlaybook
type NodePlaybook = ScriptPlaybook

type bridgeMessage struct {
	ID            int64           `json:"id"`
	Type          string          `json:"type"`
	Method        string          `json:"method"`
	Params        json.RawMessage `json:"params"`
	Result        json.RawMessage `json:"result"`
	Error         json.RawMessage `json:"error"`
	Meta          map[string]any  `json:"meta"`
	PythonVersion string          `json:"python_version"`
	NodeVersion   string          `json:"node_version"`
}

func (m bridgeMessage) runtimeVersion() string {
	if m.NodeVersion != "" {
		return m.NodeVersion
	}
	return m.PythonVersion
}

type bridgeEvent struct {
	Type          string
	Meta          map[string]any
	PythonVersion string
	Result        json.RawMessage
	Error         pythonWireError
	Err           string
	Line          string
}

type pythonWireError struct {
	Kind      string `json:"kind"`
	Message   string `json:"message"`
	Concise   string `json:"concise"`
	Traceback string `json:"traceback"`
}

type pythonTailBuffer struct {
	mu  sync.Mutex
	buf []byte
	max int
}

func newPythonTailBuffer(max int) *pythonTailBuffer {
	return &pythonTailBuffer{max: max}
}

func (b *pythonTailBuffer) Write(p []byte) (int, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	b.buf = append(b.buf, p...)
	if len(b.buf) > b.max {
		b.buf = b.buf[len(b.buf)-b.max:]
	}
	return len(p), nil
}

func (b *pythonTailBuffer) String() string {
	if b == nil {
		return ""
	}
	b.mu.Lock()
	defer b.mu.Unlock()
	return strings.TrimSpace(string(b.buf))
}

// startScriptPlaybook resolves the interpreter, starts the bootstrap, sends
// the script and waits for the synchronous load to report meta (or fail).
func startScriptPlaybook(ctx context.Context, script string, opts ScriptOptions, spec runtimeSpec) (*ScriptPlaybook, error) {
	interpreter := strings.TrimSpace(opts.Interpreter)
	if interpreter == "" {
		resolved, err := spec.ResolveInterpreter()
		if err != nil {
			return nil, err
		}
		interpreter = resolved
	}

	workDir, err := os.MkdirTemp("", "hive-playbook-")
	if err != nil {
		return nil, fmt.Errorf("script playbook: create temp dir: %w", err)
	}
	// Node ESM resolves bare specifiers from the importing file's directory
	// tree, not from NODE_PATH. Link the configured node_modules into the
	// temp dir so `import "pkg"` works; CJS also benefits. A platform without
	// symlink permission simply skips this (no-dependency scripts still run).
	if spec.Language == "node" && strings.TrimSpace(opts.NodeModulesPath) != "" {
		if info, statErr := os.Stat(opts.NodeModulesPath); statErr == nil && info.IsDir() {
			_ = os.Symlink(opts.NodeModulesPath, filepath.Join(workDir, "node_modules"))
		}
	}
	bootstrapExt := ".py"
	if spec.Language == "node" {
		bootstrapExt = ".js"
	}
	bootstrapPath := filepath.Join(workDir, "bootstrap"+bootstrapExt)
	if err := os.WriteFile(bootstrapPath, []byte(spec.BootstrapSource), 0o600); err != nil {
		_ = os.RemoveAll(workDir)
		return nil, fmt.Errorf("script playbook: write bootstrap: %w", err)
	}

	stdinR, stdinW, err := os.Pipe()
	if err != nil {
		_ = os.RemoveAll(workDir)
		return nil, fmt.Errorf("script playbook: stdin pipe: %w", err)
	}
	stdoutR, stdoutW, err := os.Pipe()
	if err != nil {
		_ = stdinR.Close()
		_ = stdinW.Close()
		_ = os.RemoveAll(workDir)
		return nil, fmt.Errorf("script playbook: stdout pipe: %w", err)
	}
	stderrR, stderrW, err := os.Pipe()
	if err != nil {
		_ = stdinR.Close()
		_ = stdinW.Close()
		_ = stdoutR.Close()
		_ = stdoutW.Close()
		_ = os.RemoveAll(workDir)
		return nil, fmt.Errorf("script playbook: stderr pipe: %w", err)
	}

	defaultTimeout := pythonDefaultTimeout
	if opts.DefaultTimeout != nil && *opts.DefaultTimeout > 0 {
		defaultTimeout = *opts.DefaultTimeout
	}
	stallTimeout := DefaultStallTimeout()
	if defaultTimeout != pythonDefaultTimeout {
		stallTimeout = defaultTimeout + pythonStallGrace
	}
	if opts.StallTimeout != nil && *opts.StallTimeout > 0 {
		stallTimeout = *opts.StallTimeout
	}
	runID := opts.RunID
	if runID == "" {
		runID = "playbook"
	}
	p := &ScriptPlaybook{
		RunID:          runID,
		Interpreter:    interpreter,
		Language:       spec.Language,
		dispatchOne:    opts.DispatchOne,
		queryRows:      opts.QueryRows,
		defaultTimeout: defaultTimeout,
		stallTimeout:   stallTimeout,
		lastActivity:   time.Now(),
		workDir:        workDir,
		stdin:          stdinW,
		stderr:         newPythonTailBuffer(pythonMaxStderrBytes),
		events:         make(chan bridgeEvent, 8),
		closed:         make(chan struct{}),
		waitDone:       make(chan struct{}),
		readDone:       make(chan struct{}),
		stderrDone:     make(chan struct{}),
		ctx:            ctx,
	}

	// Manual pipes (instead of cmd.StdoutPipe) so cmd.Wait never races the
	// protocol reader by closing the descriptor it is reading.
	args := append(append([]string{}, spec.ExtraArgs...), bootstrapPath)
	cmd := exec.Command(interpreter, args...)
	cmd.Env = spec.ChildEnv()
	cmd.Stdin = stdinR
	cmd.Stdout = stdoutW
	cmd.Stderr = stderrW
	configureProcessGroup(cmd)
	if err := cmd.Start(); err != nil {
		_ = stdinR.Close()
		_ = stdinW.Close()
		_ = stdoutR.Close()
		_ = stdoutW.Close()
		_ = stderrR.Close()
		_ = stderrW.Close()
		_ = os.RemoveAll(workDir)
		return nil, &PythonUnavailableError{
			Reason: fmt.Sprintf("script playbook: cannot start %s: %v", interpreter, err),
		}
	}
	p.cmd = cmd
	// The child holds duplicated descriptors; drop the parent's copies of the
	// child's ends.
	_ = stdinR.Close()
	_ = stdoutW.Close()
	_ = stderrW.Close()

	go p.waitLoop()
	go p.drainStderr(stderrR)
	go p.readLoop(stdoutR)

	// The init write is bounded too: a child that never reads stdin would
	// otherwise park the caller in a full pipe before any timeout can arm.
	if err := p.sendWithin(map[string]any{
		"type":            "init",
		"protocol":        "hive-playbook/1",
		"language":        spec.Language,
		"script":          script,
		"source_path":     opts.SourcePath,
		"work_dir":        workDir,
		"run_id":          runID,
		"default_timeout": defaultTimeout.Seconds(),
		"concurrency_cap": opts.ConcurrencyCap,
	}, pythonLoadTimeout); err != nil {
		p.Close()
		return nil, &PythonBridgeError{
			Message: "script playbook: cannot send the script to the interpreter: " + err.Error(),
			Stderr:  p.stderr.String(),
		}
	}

	event, err := p.waitEvent(ctx, pythonLoadTimeout)
	if err != nil {
		p.Close()
		return nil, err
	}
	switch event.Type {
	case "loaded":
		meta := event.Meta
		if meta == nil {
			meta = map[string]any{}
		}
		if !isTruthy(meta["name"]) {
			p.Close()
			return nil, &PythonScriptError{
				Kind:    "PlaybookScriptError",
				Message: "playbook must define a `meta` dict with at least a 'name'",
				Concise: "PlaybookScriptError: playbook must define a `meta` dict with at least a 'name'",
				Stage:   "load",
			}
		}
		p.Meta = meta
		p.PythonVersion = event.PythonVersion
		return p, nil
	case "load_error":
		p.Close()
		return nil, p.scriptError(event, "load")
	case "fatal":
		p.Close()
		scriptErr := p.scriptError(event, "load")
		var typed *PythonScriptError
		if errors.As(scriptErr, &typed) &&
			(typed.Kind == "PythonVersionError" || typed.Kind == "NodeVersionError" || typed.Kind == spec.VersionErrorKind) {
			return nil, &PythonUnavailableError{Reason: typed.Error()}
		}
		return nil, scriptErr
	case "protocol_error":
		p.Close()
		return nil, p.protocolError(event)
	default:
		p.Close()
		return nil, &PythonBridgeError{
			Message: fmt.Sprintf("script playbook: unexpected handshake message %q", event.Type),
			Stderr:  p.stderr.String(),
		}
	}
}

// Execute sends the run command and drives the convergence loop to completion.
func (p *ScriptPlaybook) Execute(ctx context.Context, args any, concurrencyCap int) (map[string]any, error) {
	p.setContext(ctx)
	stallLimit := p.stallTimeout
	if stallLimit <= 0 {
		stallLimit = p.defaultTimeout + pythonStallGrace
	}
	deadline := time.Now().Add(stallLimit)
	var capPayload any
	if concurrencyCap > 0 {
		capPayload = concurrencyCap
	}
	if err := p.sendWithin(map[string]any{
		"type":            "run",
		"args":            args,
		"concurrency_cap": capPayload,
	}, time.Until(deadline)); err != nil {
		return nil, &PythonBridgeError{
			Message: "script playbook: cannot start the run: " + err.Error(),
			Stderr:  p.stderr.String(),
		}
	}
	runTimer := time.NewTimer(p.stallRemaining(stallLimit))
	defer runTimer.Stop()
	for {
		select {
		case <-ctx.Done():
			p.terminate()
			return nil, ctx.Err()
		case <-runTimer.C:
			p.stopProcess()
			return nil, p.runTimeoutError(stallLimit)
		case event, ok := <-p.events:
			if !ok {
				p.stopProcess()
				return nil, p.exitError()
			}
			switch event.Type {
			case "result":
				if len(event.Result) == 0 {
					return nil, &PythonBridgeError{
						Message: "script playbook: the interpreter returned no result",
						Stderr:  p.stderr.String(),
					}
				}
				var out map[string]any
				if err := json.Unmarshal(event.Result, &out); err != nil {
					return nil, &PythonBridgeError{
						Message: "script playbook: cannot decode the result: " + err.Error(),
						Stderr:  p.stderr.String(),
					}
				}
				if out == nil {
					out = map[string]any{}
				}
				if out["meta"] == nil {
					out["meta"] = p.Meta
				}
				return out, nil
			case "run_error":
				return nil, p.scriptError(event, "run")
			case "fatal":
				return nil, p.scriptError(event, "run")
			case "protocol_error":
				return nil, p.protocolError(event)
			default:
				return nil, &PythonBridgeError{
					Message: fmt.Sprintf("script playbook: unexpected bridge message %q", event.Type),
					Stderr:  p.stderr.String(),
				}
			}
		}
	}
}

// Close stops the child (SIGTERM then SIGKILL), reaps it, and removes the
// temporary bootstrap directory. Safe to call multiple times.
func (p *ScriptPlaybook) Close() {
	if p == nil {
		return
	}
	p.closeOnce.Do(func() {
		close(p.closed)
		p.stopProcess()
		if p.stdin != nil {
			_ = p.stdin.Close()
		}
		if p.workDir != "" {
			_ = os.RemoveAll(p.workDir)
		}
	})
}

func (p *ScriptPlaybook) stopProcess() {
	if p == nil || p.cmd == nil {
		return
	}
	select {
	case <-p.waitDone:
	default:
		p.terminate()
		select {
		case <-p.waitDone:
		case <-time.After(pythonKillGrace):
			p.forceKill()
			select {
			case <-p.waitDone:
			case <-time.After(pythonKillGrace):
			}
		}
	}
	p.waitStreams(pythonKillGrace)
}

func (p *ScriptPlaybook) waitStreams(limit time.Duration) {
	if limit <= 0 {
		return
	}
	timer := time.NewTimer(limit)
	defer timer.Stop()
	for _, done := range []chan struct{}{p.readDone, p.stderrDone} {
		if done == nil {
			continue
		}
		select {
		case <-done:
		case <-timer.C:
			return
		}
	}
}

func (p *ScriptPlaybook) setContext(ctx context.Context) {
	p.ctxMu.Lock()
	p.ctx = ctx
	p.ctxMu.Unlock()
}

func (p *ScriptPlaybook) context() context.Context {
	p.ctxMu.Lock()
	defer p.ctxMu.Unlock()
	if p.ctx == nil {
		return context.Background()
	}
	return p.ctx
}

func (p *ScriptPlaybook) terminate() {
	p.termOnce.Do(func() {
		select {
		case <-p.waitDone:
			return
		default:
		}
		terminateProcess(p.cmd)
	})
}

func (p *ScriptPlaybook) forceKill() {
	select {
	case <-p.waitDone:
		return
	default:
	}
	forceKillProcess(p.cmd)
}

func (p *ScriptPlaybook) send(payload any) error {
	data, err := json.Marshal(payload)
	if err != nil {
		return err
	}
	data = append(data, '\n')
	p.writeMu.Lock()
	defer p.writeMu.Unlock()
	if p.stdin == nil {
		return errors.New("bridge is closed")
	}
	_, err = p.stdin.Write(data)
	return err
}

func (p *ScriptPlaybook) sendWithin(payload any, limit time.Duration) error {
	if limit <= 0 {
		return p.send(payload)
	}
	done := make(chan error, 1)
	go func() {
		done <- p.send(payload)
	}()
	timer := time.NewTimer(limit)
	defer timer.Stop()
	select {
	case err := <-done:
		return err
	case <-timer.C:
		p.terminate()
		return fmt.Errorf("bridge write did not complete within %s", limit)
	}
}

func (p *ScriptPlaybook) respond(id int64, result any) {
	if err := p.send(map[string]any{"id": id, "result": result}); err != nil {
		_ = err
	}
}

func (p *ScriptPlaybook) respondError(id int64, message string) {
	_ = p.send(map[string]any{"id": id, "error": message})
}

func (p *ScriptPlaybook) waitLoop() {
	_ = p.cmd.Wait()
	close(p.waitDone)
}

func (p *ScriptPlaybook) drainStderr(pipe io.ReadCloser) {
	defer close(p.stderrDone)
	defer pipe.Close()
	buf := make([]byte, 4096)
	for {
		n, err := pipe.Read(buf)
		if n > 0 {
			_, _ = p.stderr.Write(buf[:n])
		}
		if err != nil {
			return
		}
	}
}

func (p *ScriptPlaybook) readLoop(pipe io.ReadCloser) {
	defer close(p.readDone)
	defer pipe.Close()
	defer close(p.events)
	reader := bufio.NewReaderSize(pipe, 64*1024)
	for {
		line, err := reader.ReadBytes('\n')
		if len(line) > 0 {
			trimmed := bytes.TrimSpace(line)
			if len(trimmed) > 0 && !p.handleLine(trimmed) {
				return
			}
		}
		if err != nil {
			if !errors.Is(err, io.EOF) {
				p.emitEvent(bridgeEvent{Type: "protocol_error", Err: err.Error()})
			}
			return
		}
	}
}

func (p *ScriptPlaybook) handleLine(line []byte) bool {
	p.touchActivity()
	if len(line) > pythonMaxLineBytes {
		p.emitEvent(bridgeEvent{
			Type: "protocol_error",
			Err:  fmt.Sprintf("protocol line exceeds %d bytes", pythonMaxLineBytes),
		})
		return false
	}
	var message bridgeMessage
	if err := json.Unmarshal(line, &message); err != nil {
		p.emitEvent(bridgeEvent{
			Type: "protocol_error",
			Err:  "cannot parse interpreter output as JSON: " + err.Error(),
			Line: truncateProtocolLine(line),
		})
		return false
	}
	if message.Type != "" {
		event := bridgeEvent{
			Type:          message.Type,
			Meta:          message.Meta,
			PythonVersion: message.runtimeVersion(),
			Result:        message.Result,
		}
		if len(message.Error) > 0 {
			_ = json.Unmarshal(message.Error, &event.Error)
		}
		p.emitEvent(event)
		return true
	}
	if message.ID != 0 {
		go p.handleRequest(message)
		return true
	}
	p.emitEvent(bridgeEvent{
		Type: "protocol_error",
		Err:  "interpreter output has neither a type nor an id",
		Line: truncateProtocolLine(line),
	})
	return false
}

func (p *ScriptPlaybook) emitEvent(event bridgeEvent) {
	select {
	case p.events <- event:
	case <-p.closed:
	}
}

// handleRequest serves the two callables that cross the process boundary. It is
// shared by the Python and Node bootstraps.
func (p *ScriptPlaybook) handleRequest(message bridgeMessage) {
	p.trackRequest(message.ID, message.Method)
	defer p.untrackRequest(message.ID)
	switch message.Method {
	case "query_rows":
		var params struct {
			SQL string `json:"sql"`
		}
		if err := json.Unmarshal(message.Params, &params); err != nil {
			p.respondError(message.ID, "invalid query_rows params: "+err.Error())
			return
		}
		rows := []map[string]any{}
		if p.queryRows != nil {
			if got := p.queryRows(params.SQL); got != nil {
				rows = got
			}
		}
		p.respond(message.ID, rows)
	case "dispatch_one":
		var params struct {
			Task    string         `json:"task"`
			Data    map[string]any `json:"data"`
			Profile string         `json:"profile"`
			Timeout *float64       `json:"timeout"`
			Schema  map[string]any `json:"schema"`
			Goal    *string        `json:"goal"`
		}
		if err := json.Unmarshal(message.Params, &params); err != nil {
			p.respondError(message.ID, "invalid dispatch_one params: "+err.Error())
			return
		}
		if p.dispatchOne == nil {
			p.respondError(message.ID, "no dispatch_one configured")
			return
		}
		options := DispatchOptions{
			Data:    params.Data,
			Profile: params.Profile,
			Schema:  params.Schema,
			Goal:    params.Goal,
		}
		if params.Timeout != nil && *params.Timeout > 0 {
			options.Timeout = time.Duration(*params.Timeout * float64(time.Second))
		}
		report, err := p.dispatchOne(p.context(), params.Task, options)
		if err != nil {
			p.respondError(message.ID, err.Error())
			return
		}
		p.respond(message.ID, report)
	default:
		p.respondError(message.ID, "unknown bridge method "+message.Method)
	}
}

func (p *ScriptPlaybook) waitEvent(ctx context.Context, timeout time.Duration) (bridgeEvent, error) {
	var timer <-chan time.Time
	if timeout > 0 {
		t := time.NewTimer(timeout)
		defer t.Stop()
		timer = t.C
	}
	select {
	case event, ok := <-p.events:
		if !ok {
			return bridgeEvent{}, p.exitError()
		}
		return event, nil
	case <-ctx.Done():
		p.terminate()
		return bridgeEvent{}, ctx.Err()
	case <-timer:
		p.terminate()
		return bridgeEvent{}, &PythonBridgeError{
			Message: fmt.Sprintf("script playbook did not finish loading within %s", timeout),
			Stderr:  p.stderr.String(),
		}
	}
}

func (p *ScriptPlaybook) exitError() error {
	reaped := true
	select {
	case <-p.waitDone:
	case <-time.After(pythonKillGrace):
		reaped = false
	}
	code := -1
	if reaped && p.cmd != nil && p.cmd.ProcessState != nil {
		code = p.cmd.ProcessState.ExitCode()
	}
	message := "script playbook exited before producing a result"
	if !reaped {
		message = "script playbook stopped producing output and did not exit"
	}
	return &PythonBridgeError{
		Message:  message,
		Stderr:   p.stderr.String(),
		ExitCode: code,
		HasExit:  code >= 0,
	}
}

func (p *ScriptPlaybook) runTimeoutError(limit time.Duration) error {
	served, inFlight := p.requestSnapshot()
	message := fmt.Sprintf("script playbook: no bridge activity for %s (bridge stalled)", limit)
	message += "; the interpreter did not answer and was terminated"
	message += fmt.Sprintf("; bridge requests served=%d", served)
	if len(inFlight) > 0 {
		message += "; in-flight=[" + strings.Join(inFlight, ", ") + "]"
	} else {
		message += "; in-flight=[]"
	}
	return &PythonBridgeError{
		Message: message,
		Stderr:  tailLines(p.stderr.String(), 20),
	}
}

func (p *ScriptPlaybook) touchActivity() {
	p.reqMu.Lock()
	p.lastActivity = time.Now()
	p.reqMu.Unlock()
}

func (p *ScriptPlaybook) stallRemaining(limit time.Duration) time.Duration {
	p.reqMu.Lock()
	last := p.lastActivity
	p.reqMu.Unlock()
	if last.IsZero() {
		return limit
	}
	left := limit - time.Since(last)
	if left < time.Second {
		left = time.Second
	}
	return left
}

func (p *ScriptPlaybook) trackRequest(id int64, method string) {
	p.reqMu.Lock()
	if p.reqInFlight == nil {
		p.reqInFlight = map[int64]string{}
	}
	p.reqInFlight[id] = method
	p.reqMu.Unlock()
}

func (p *ScriptPlaybook) untrackRequest(id int64) {
	p.reqMu.Lock()
	if _, ok := p.reqInFlight[id]; ok {
		delete(p.reqInFlight, id)
		p.reqServed++
	}
	p.reqMu.Unlock()
}

func (p *ScriptPlaybook) requestSnapshot() (int, []string) {
	p.reqMu.Lock()
	defer p.reqMu.Unlock()
	inFlight := make([]string, 0, len(p.reqInFlight))
	for id, method := range p.reqInFlight {
		inFlight = append(inFlight, fmt.Sprintf("%d:%s", id, method))
	}
	sort.Strings(inFlight)
	return p.reqServed, inFlight
}

func tailLines(text string, n int) string {
	if text == "" || n <= 0 {
		return ""
	}
	lines := strings.Split(strings.TrimRight(text, "\n"), "\n")
	if len(lines) > n {
		lines = lines[len(lines)-n:]
	}
	return strings.Join(lines, "\n")
}

func (p *ScriptPlaybook) scriptError(event bridgeEvent, stage string) error {
	wire := event.Error
	concise := wire.Concise
	if concise == "" {
		if wire.Kind != "" {
			concise = wire.Kind + ": " + wire.Message
		} else {
			concise = wire.Message
		}
	}
	return &PythonScriptError{
		Kind:      wire.Kind,
		Message:   wire.Message,
		Concise:   concise,
		Traceback: wire.Traceback,
		Stage:     stage,
	}
}

func (p *ScriptPlaybook) protocolError(event bridgeEvent) error {
	message := "script playbook: cannot parse interpreter output"
	if event.Err != "" {
		message += ": " + event.Err
	}
	if event.Line != "" {
		message += " (line: " + event.Line + ")"
	}
	return &PythonBridgeError{Message: message, Stderr: p.stderr.String()}
}

func truncateProtocolLine(line []byte) string {
	text := strings.TrimSpace(string(line))
	const max = 400
	if len(text) > max {
		return text[:max] + "…"
	}
	return text
}
