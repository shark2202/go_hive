package acp

// A JSON-RPC 2.0 client over an agent's stdin/stdout, framed as
// newline-delimited JSON (one message per line). It routes responses by id,
// turns agent requests into handler calls, and forwards notifications to one
// callback.

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os/exec"
	"strings"
	"sync"
	"time"
)

const (
	// maxLine bounds one NDJSON message (the drafts' 4 MiB cap).
	maxLine = 4 * 1024 * 1024
	// maxStderr bounds what a failed run reports back.
	maxStderr = 64 * 1024
)

// ErrClientClosed reports a client whose process or stream ended.
var ErrClientClosed = errors.New("acp client closed")

// Handler answers one agent-to-client request.
type Handler func(ctx context.Context, params json.RawMessage) (any, *rpcError)

// NotificationHandler receives agent notifications (session/update, ...).
type NotificationHandler func(method string, params json.RawMessage)

type callResult struct {
	result json.RawMessage
	err    *rpcError
	closed error
}

// Client speaks ACP v1 with one agent process.
type Client struct {
	cmd    *exec.Cmd
	stdin  io.WriteCloser
	stdout io.ReadCloser
	stderr *boundedBuffer

	writeMu sync.Mutex

	mu       sync.Mutex
	nextID   int64
	pending  map[int64]chan callResult
	handlers map[string]Handler
	onNotify NotificationHandler

	done      chan struct{}
	closeOnce sync.Once
}

// NewClient starts command in cwd with env and returns a ready client.
func NewClient(command []string, cwd string, env []string) (*Client, error) {
	if len(command) == 0 {
		return nil, errors.New("acp: no command")
	}
	stdin, err := pipeFor(command)
	if err != nil {
		return nil, err
	}
	client := &Client{
		cmd:      stdin.cmd,
		stdin:    stdin.stdin,
		stdout:   stdin.stdout,
		stderr:   &boundedBuffer{limit: maxStderr},
		done:     make(chan struct{}),
		pending:  map[int64]chan callResult{},
		handlers: map[string]Handler{},
	}
	client.cmd.Dir = cwd
	client.cmd.Env = env
	client.cmd.Stderr = client.stderr
	configureProcessGroup(client.cmd)
	if err := client.cmd.Start(); err != nil {
		return nil, err
	}
	go client.readLoop()
	return client, nil
}

type pipes struct {
	cmd    *exec.Cmd
	stdin  io.WriteCloser
	stdout io.ReadCloser
}

func pipeFor(command []string) (pipes, error) {
	cmd := exec.Command(command[0], command[1:]...)
	stdin, err := cmd.StdinPipe()
	if err != nil {
		return pipes{}, err
	}
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		return pipes{}, err
	}
	return pipes{cmd: cmd, stdin: stdin, stdout: stdout}, nil
}

func (c *Client) readLoop() {
	scanner := bufio.NewScanner(c.stdout)
	scanner.Buffer(make([]byte, 64*1024), maxLine)
	for scanner.Scan() {
		line := bytes.TrimSpace(scanner.Bytes())
		if len(line) == 0 {
			continue
		}
		var message rpcMessage
		if err := json.Unmarshal(line, &message); err != nil {
			continue
		}
		switch {
		case len(message.ID) > 0 && message.Method != "":
			c.handleRequest(message)
		case len(message.ID) > 0:
			c.handleResponse(message)
		case message.Method != "":
			c.handleNotification(message)
		}
	}
	c.fail(ErrClientClosed)
}

func (c *Client) handleResponse(message rpcMessage) {
	id, ok := parseID(message.ID)
	if !ok {
		return
	}
	c.mu.Lock()
	ch, present := c.pending[id]
	if present {
		delete(c.pending, id)
	}
	c.mu.Unlock()
	if !present {
		return
	}
	ch <- callResult{result: message.Result, err: message.Error}
}

func (c *Client) handleRequest(message rpcMessage) {
	c.mu.Lock()
	handler := c.handlers[message.Method]
	c.mu.Unlock()
	if handler == nil {
		c.respondError(message.ID, &rpcError{Code: -32601, Message: "method not found: " + message.Method})
		return
	}
	result, rpcErr := handler(context.Background(), message.Params)
	if rpcErr != nil {
		c.respondError(message.ID, rpcErr)
		return
	}
	c.respondResult(message.ID, result)
}

func (c *Client) handleNotification(message rpcMessage) {
	c.mu.Lock()
	handler := c.onNotify
	c.mu.Unlock()
	if handler != nil {
		handler(message.Method, message.Params)
	}
}

// SetNotificationHandler installs the one notification callback.
func (c *Client) SetNotificationHandler(handler NotificationHandler) {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.onNotify = handler
}

// RegisterHandler answers one agent-to-client method.
func (c *Client) RegisterHandler(method string, handler Handler) {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.handlers[method] = handler
}

// Call sends one request and waits for its result.
func (c *Client) Call(ctx context.Context, method string, params any) (json.RawMessage, error) {
	id, ch, err := c.begin()
	if err != nil {
		return nil, err
	}
	if err := c.send(map[string]any{
		"jsonrpc": "2.0",
		"id":      id,
		"method":  method,
		"params":  params,
	}); err != nil {
		c.forget(id)
		return nil, err
	}
	select {
	case result := <-ch:
		if result.closed != nil {
			return nil, result.closed
		}
		if result.err != nil {
			return nil, fmt.Errorf("%s: %d %s", method, result.err.Code, result.err.Message)
		}
		return result.result, nil
	case <-ctx.Done():
		c.forget(id)
		return nil, ctx.Err()
	case <-c.done:
		c.forget(id)
		return nil, ErrClientClosed
	}
}

// Notify sends one notification (no response).
func (c *Client) Notify(method string, params any) error {
	return c.send(map[string]any{"jsonrpc": "2.0", "method": method, "params": params})
}

func (c *Client) begin() (int64, chan callResult, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	select {
	case <-c.done:
		return 0, nil, ErrClientClosed
	default:
	}
	c.nextID++
	id := c.nextID
	ch := make(chan callResult, 1)
	c.pending[id] = ch
	return id, ch, nil
}

func (c *Client) forget(id int64) {
	c.mu.Lock()
	delete(c.pending, id)
	c.mu.Unlock()
}

func (c *Client) send(payload any) error {
	data, err := json.Marshal(payload)
	if err != nil {
		return err
	}
	c.writeMu.Lock()
	defer c.writeMu.Unlock()
	select {
	case <-c.done:
		return ErrClientClosed
	default:
	}
	if _, err := c.stdin.Write(append(data, '\n')); err != nil {
		return err
	}
	return nil
}

func (c *Client) respondResult(id json.RawMessage, result any) {
	_ = c.send(map[string]any{"jsonrpc": "2.0", "id": json.RawMessage(id), "result": result})
}

func (c *Client) respondError(id json.RawMessage, rpcErr *rpcError) {
	_ = c.send(map[string]any{"jsonrpc": "2.0", "id": json.RawMessage(id), "error": rpcErr})
}

// fail ends the client and wakes pending calls.
func (c *Client) fail(err error) {
	c.closeOnce.Do(func() {
		close(c.done)
		c.mu.Lock()
		pending := c.pending
		c.pending = map[int64]chan callResult{}
		c.mu.Unlock()
		for _, ch := range pending {
			ch <- callResult{closed: err}
		}
	})
}

// Initialize negotiates ACP v1 and returns the agent's capabilities.
func (c *Client) Initialize(ctx context.Context) (InitializeResult, error) {
	raw, err := c.Call(ctx, "initialize", InitializeParams{
		ProtocolVersion: ProtocolVersion,
		ClientCapabilities: ClientCapabilities{
			FS: &FSCapabilities{ReadTextFile: true, WriteTextFile: true},
		},
		ClientInfo: ClientInfo{Name: "hive", Version: "1"},
	})
	if err != nil {
		return InitializeResult{}, err
	}
	var result InitializeResult
	if err := json.Unmarshal(raw, &result); err != nil {
		return InitializeResult{}, err
	}
	if result.ProtocolVersion != ProtocolVersion {
		return result, fmt.Errorf("acp: agent speaks protocol v%d, Hive requires v1", result.ProtocolVersion)
	}
	return result, nil
}

// Close stops the agent and its process tree. It is idempotent and bounded.
func (c *Client) Close() error {
	if c == nil {
		return nil
	}
	c.closeOnce.Do(func() {
		close(c.done)
		_ = c.stdin.Close()
		killProcessTree(c.cmd)
		done := make(chan struct{})
		go func() {
			_ = c.cmd.Wait()
			close(done)
		}()
		select {
		case <-done:
		case <-time.After(5 * time.Second):
		}
	})
	return nil
}

// StderrTail is the last part of the agent's stderr, for diagnostics.
func (c *Client) StderrTail() string {
	if c == nil || c.stderr == nil {
		return ""
	}
	return strings.TrimSpace(c.stderr.String())
}

type boundedBuffer struct {
	mu    sync.Mutex
	data  []byte
	limit int
}

func (b *boundedBuffer) Write(p []byte) (int, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	b.data = append(b.data, p...)
	if len(b.data) > b.limit {
		b.data = b.data[len(b.data)-b.limit:]
	}
	return len(p), nil
}

func (b *boundedBuffer) String() string {
	b.mu.Lock()
	defer b.mu.Unlock()
	return string(b.data)
}

func parseID(raw json.RawMessage) (int64, bool) {
	var id int64
	if err := json.Unmarshal(raw, &id); err == nil {
		return id, true
	}
	return 0, false
}
