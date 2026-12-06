#!/usr/bin/env node
// Hive Node.js playbook bridge — bootstrap shim (embedded in the Go binary).
//
// The Go runner (internal/playbook/node.go) writes this file to a temporary
// directory and starts it with the host interpreter:
//
//     node <tmpdir>/bootstrap.js
//
// It re-implements the hook surface of the frozen stdio transport
// (internal/playbook/bridge.go + python_bootstrap.py) so an unmodified
// .play.js / .play.ts script behaves like a Python .play.py script:
// converge / worker / tracker_query / tracker_count / lane / deadletter / log /
// phase are available, and run() returns the same result envelope.
//
// Only two callables cross the process boundary — dispatch_one and query_rows —
// as newline-delimited JSON-RPC over the child's stdin/stdout.
//
// Protocol (one JSON object per line):
//
//   host  -> bridge  {"type":"init","protocol":"hive-playbook/1","language":"node",
//                     "script":"...","source_path":"...","run_id":"...",
//                     "default_timeout":600.0,"concurrency_cap":8}
//                    {"type":"run","args":...,"concurrency_cap":8}
//   bridge -> host   {"type":"loaded","meta":{...},"node_version":"24.21.0"}
//                    {"type":"load_error","error":{kind,message,concise,traceback}}
//                    {"id":1,"method":"query_rows","params":{"sql":"..."}}
//                    {"id":2,"method":"dispatch_one","params":{...}}
//                    {"type":"result","result":{meta,result,logs,deadletter,dispatched}}
//                    {"type":"run_error","error":{...}}
//                    {"type":"fatal","error":{...}}
//   host  -> bridge  {"id":1,"result":[...]} / {"id":1,"error":"..."}
//
// Responses are matched by id. The pending slot is registered BEFORE the
// request is written, so an immediate host reply can never arrive before there
// is somewhere to deliver it (the historical P0).
//
// Script console.log/process.stdout.write is redirected to stderr; stdout
// belongs to the protocol.

'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const readline = require('node:readline');
const { pathToFileURL } = require('node:url');

// ---------------------------------------------------------------------------
// stdio: stdout is the host RPC channel
// ---------------------------------------------------------------------------

const _stdoutWrite = process.stdout.write.bind(process.stdout);
process.stdout.write = process.stderr.write.bind(process.stderr);
console.log = console.error;
console.info = console.error;
console.warn = console.error;
console.debug = console.error;

function writeLine(payload) {
  let text;
  try {
    text = JSON.stringify(payload, (_key, value) => (typeof value === 'bigint' ? String(value) : value));
  } catch (error) {
    text = JSON.stringify({
      type: 'run_error',
      error: {
        kind: 'SerializationError',
        message: String(error),
        concise: `SerializationError: ${error}`,
        traceback: '',
      },
    });
  }
  _stdoutWrite(text + '\n');
}

// ---------------------------------------------------------------------------
// errors
// ---------------------------------------------------------------------------

class PlaybookError extends Error {}
class PlaybookScriptError extends PlaybookError {
  constructor(message, options = {}) {
    super(message);
    this.name = 'PlaybookScriptError';
    if (options && options.cause) this.cause = options.cause;
  }
}
class BridgeError extends Error {
  constructor(message) {
    super(message);
    this.name = 'BridgeError';
  }
}

function errorDetail(error) {
  let root = error;
  while (root && root.cause) root = root.cause;
  const stack = String((root && root.stack) || '');
  let line = null;
  const re = /hive-playbook-[^:()\s]+:(\d+):(\d+)/g;
  let match;
  while ((match = re.exec(stack))) line = Number(match[1]);
  const where = line !== null ? ` (playbook line ${line})` : '';
  const name = (root && root.name) || 'Error';
  const message = root && root.message !== undefined ? root.message : String(root);
  return { concise: `${name}: ${message}${where}`, full: stack || `${name}: ${message}` };
}

function errorPayload(error) {
  const { concise, full } = errorDetail(error);
  let root = error;
  while (root && root.cause) root = root.cause;
  return {
    kind: (root && root.name) || 'Error',
    message: String(root && root.message !== undefined ? root.message : root),
    concise,
    traceback: full,
  };
}

// ---------------------------------------------------------------------------
// JSON-RPC bridge
// ---------------------------------------------------------------------------

const pending = new Map();
const control = [];
const controlWaiters = [];
let nextId = 0;
let terminal = false;
let currentRun = null;
let currentScript = null;

function pushControl(message) {
  if (controlWaiters.length > 0) {
    controlWaiters.shift()(message);
  } else {
    control.push(message);
  }
}

function nextControl() {
  if (control.length > 0) return Promise.resolve(control.shift());
  return new Promise((resolve) => controlWaiters.push(resolve));
}

function failPending(error) {
  for (const slot of pending.values()) slot.reject(error);
  pending.clear();
}

function rpc(method, params) {
  const id = ++nextId;
  const promise = new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
  });
  try {
    writeLine({ id, method, params });
  } catch (error) {
    pending.delete(id);
    throw error;
  }
  return promise;
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on('line', (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;
  let message;
  try {
    message = JSON.parse(trimmed);
  } catch (error) {
    failPending(new BridgeError(`playbook bridge: malformed host message: ${error}`));
    pushControl({ type: 'protocol_error', message: `malformed host message: ${error}` });
    return;
  }
  if (!message || typeof message !== 'object' || Array.isArray(message)) {
    failPending(new BridgeError('playbook bridge: malformed host message (not an object)'));
    pushControl({ type: 'protocol_error', message: 'host message is not a JSON object' });
    return;
  }
  if (Object.prototype.hasOwnProperty.call(message, 'id') && ('result' in message || 'error' in message)) {
    const slot = pending.get(message.id);
    pending.delete(message.id);
    if (slot) {
      if ('error' in message) slot.reject(new BridgeError(String(message.error)));
      else slot.resolve(message.result);
    } else {
      console.error(`playbook bridge: response for unknown id ${message.id} dropped`);
    }
    return;
  }
  pushControl(message);
});
rl.on('close', () => {
  failPending(new BridgeError('playbook bridge: host closed the connection'));
  pushControl({ type: 'eof' });
});

// ---------------------------------------------------------------------------
// runtime primitives (ports of python_bootstrap.py)
// ---------------------------------------------------------------------------

class DeadLetter {
  constructor() {
    this._items = [];
  }
  add(item) {
    this._items.push(item);
  }
  list() {
    return this._items.slice();
  }
  get size() {
    return this._items.length;
  }
  get length() {
    return this._items.length;
  }
}

class Semaphore {
  constructor(count) {
    this.count = Math.max(1, Number(count) || 1);
    this.queue = [];
  }
  acquire() {
    if (this.count > 0) {
      this.count -= 1;
      return Promise.resolve();
    }
    return new Promise((resolve) => this.queue.push(resolve));
  }
  release() {
    const next = this.queue.shift();
    if (next) next();
    else this.count += 1;
  }
}

class RateGate {
  constructor(ratePerMin) {
    this.minInterval = 60000 / Number(ratePerMin);
    this.nextAt = null;
    this.lock = Promise.resolve();
  }
  async acquire() {
    let release;
    const previous = this.lock;
    this.lock = new Promise((resolve) => {
      release = resolve;
    });
    await previous;
    const now = performance.now();
    const start = this.nextAt === null ? now : Math.max(now, this.nextAt);
    this.nextAt = start + this.minInterval;
    const wait = start - now;
    release();
    if (wait > 0) await sleep(wait);
  }
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function maybeAwait(value) {
  return Promise.resolve(value);
}

function isFailure(result) {
  if (result instanceof Error) return true;
  if (result && typeof result === 'object' && !Array.isArray(result)) {
    const status = result.status;
    if (status === undefined || status === null) return false;
    return String(status) !== 'done';
  }
  return false;
}

class PlaybookRun {
  constructor(runId, defaultTimeout, concurrencyCap) {
    this.runId = runId;
    this.defaultTimeout = defaultTimeout;
    this.concurrencyCap = concurrencyCap === undefined || concurrencyCap === null ? null : Number(concurrencyCap);
    this.deadletter = new DeadLetter();
    this.logs = [];
    this.lanes = new Map();
    this.laneSpecs = new Map();
    this.laneGates = new Map();
    this.phase = null;
    this.dispatched = 0;
    this.meta = null;
    this.runFn = null;
  }

  log(message) {
    this.logs.push(String(message));
  }

  phaseTitle(title) {
    this.phase = String(title);
    this.log(`phase: ${title}`);
  }

  lane(name, options = {}) {
    let concurrency = options.concurrency === undefined ? 1 : Number(options.concurrency);
    if (!Number.isFinite(concurrency) || concurrency < 1) concurrency = 1;
    const ratePerMin = options.rate_per_min;
    this.lanes.set(name, new Semaphore(concurrency));
    this.laneSpecs.set(name, { concurrency, rate_per_min: ratePerMin === undefined ? null : ratePerMin });
    if (ratePerMin !== undefined && ratePerMin !== null && Number(ratePerMin) > 0) {
      this.laneGates.set(name, new RateGate(ratePerMin));
      this.log(
        `lane '${name}': concurrency=${concurrency}, rate_per_min=${ratePerMin} ` +
          `(>= ${(60 / Number(ratePerMin)).toFixed(1)}s between dispatches)`
      );
    }
    const cap = this.concurrencyCap;
    if (cap !== null && concurrency > cap) {
      this.log(
        `note: lane '${name}' concurrency=${concurrency} exceeds the colony cap ` +
          `(${cap}) — at most ${cap} of this account's workers run at once. Raise ` +
          `max_concurrent_workers to go higher.`
      );
    }
  }

  async tracker_query(sql) {
    const rows = await rpc('query_rows', { sql: String(sql) });
    return Array.isArray(rows) ? rows : [];
  }

  async tracker_count(sql) {
    return (await this.tracker_query(sql)).length;
  }

  async worker(taskOrOptions, options = {}) {
    // Accept both the Python-shaped worker(task, options) and the JS-shaped
    // worker({ task, ...options }) the design documents.
    let opts;
    let task;
    if (taskOrOptions && typeof taskOrOptions === 'object' && !Array.isArray(taskOrOptions)) {
      opts = taskOrOptions;
      task = opts.task;
    } else {
      task = taskOrOptions;
      opts = options;
    }
    let taskText = String(task);
    if (opts.skill && !taskText.includes(opts.skill)) {
      taskText += `\n\nFollow the '${opts.skill}' skill.`;
    }
    const timeout = opts.timeout === undefined || opts.timeout === null ? this.defaultTimeout : opts.timeout;
    const attempts = Math.max(1, (Number(opts.retries) || 0) + 1);
    let lastError = null;
    let receipt = {};

    for (let attempt = 1; attempt <= attempts; attempt += 1) {
      const report = await this._dispatchGuarded(taskText, {
        data: opts.data,
        profile: opts.profile,
        timeout,
        lane: opts.lane,
        schema: opts.schema,
        goal: opts.goal,
      });
      this.dispatched += 1;
      const result = report && typeof report === 'object' ? report : {};
      const status = result.status === undefined || result.status === null ? 'unknown' : String(result.status);
      receipt = result.data && typeof result.data === 'object' ? result.data : {};
      if (status === 'success') {
        return { status: 'done', receipt, attempts: attempt, error: null };
      }
      lastError = result.error || `worker status=${status}`;
      if (attempt < attempts) await this._backoff(opts.backoff, attempt);
    }
    return { status: 'failed', receipt, attempts, error: lastError };
  }

  async _dispatchGuarded(taskText, options) {
    const params = {
      task: taskText,
      data: options.data,
      profile: options.profile,
      timeout: options.timeout,
      schema: options.schema,
    };
    if (options.goal !== undefined && options.goal !== null) params.goal = options.goal;
    const gate = options.lane ? this.laneGates.get(options.lane) : null;
    if (gate) await gate.acquire();
    const sem = options.lane ? this.lanes.get(options.lane) : null;
    if (sem) {
      await sem.acquire();
      try {
        return await rpc('dispatch_one', params);
      } finally {
        sem.release();
      }
    }
    if (options.lane && !sem) {
      this.log(`warning: lane '${options.lane}' not declared via lane(); dispatching unthrottled`);
    }
    return rpc('dispatch_one', params);
  }

  async _backoff(backoff, attempt) {
    if (backoff === 'exp') {
      await sleep(Math.min(30, Math.pow(2, attempt)) * 1000);
    } else if (backoff === 'linear') {
      await sleep(Math.min(30, 2 * attempt) * 1000);
    }
  }

  async converge(options) {
    const cap = this.concurrencyCap;
    let chunk = options.chunk;
    if (chunk === undefined || chunk === null) chunk = cap;
    if (cap !== null && cap !== undefined) {
      let laneTotal = 0;
      for (const spec of this.laneSpecs.values()) laneTotal += Number(spec.concurrency) || 0;
      if ((chunk !== null && chunk !== undefined && chunk > cap) || laneTotal > cap) {
        this.log(
          `note: colony max_concurrent_workers=${cap} bounds this run; chunk=${chunk} / total lane concurrency=${laneTotal} ` +
            `above it won't increase actual parallelism — raise the colony cap to go higher.`
        );
      }
    }

    const maxRounds = Math.max(1, Number(options.max_rounds) || 1);
    let rounds = 0;
    for (let round = 0; round < maxRounds; round += 1) {
      const rows = await maybeAwait(options.pending());
      if (!rows || rows.length === 0) break;
      rounds += 1;
      const results = await this._dispatchRound(rows, options.dispatch, chunk);
      let failed = 0;
      for (const result of results) if (isFailure(result)) failed += 1;
      this.log(`round ${rounds}: ${rows.length} dispatched, ${rows.length - failed} ok, ${failed} failed`);
      if (
        options.circuit_breaker !== undefined &&
        options.circuit_breaker !== null &&
        rows.length > 0 &&
        failed / rows.length > options.circuit_breaker
      ) {
        this.log(
          `circuit breaker tripped: ${failed}/${rows.length} failed > ${Math.round(options.circuit_breaker * 100)}%; stopping`
        );
        break;
      }
    }

    const remaining = (await maybeAwait(options.pending())) || [];
    for (const row of remaining) {
      this.deadletter.add({ row, reason: `unresolved after ${rounds} round(s)` });
    }
    return {
      rounds,
      converged: remaining.length === 0,
      remaining: remaining.length,
      dead_lettered: remaining.length,
    };
  }

  async _dispatchRound(rows, dispatch, chunk) {
    const sem = chunk && chunk > 0 ? new Semaphore(chunk) : null;
    const runOne = async (row, index) => {
      if (sem) await sem.acquire();
      try {
        return await maybeAwait(dispatch(row, index));
      } finally {
        if (sem) sem.release();
      }
    };
    const settled = await Promise.allSettled(rows.map((row, index) => runOne(row, index)));
    return settled.map((entry) => (entry.status === 'fulfilled' ? entry.value : entry.reason));
  }

  context() {
    return {
      converge: this.converge.bind(this),
      worker: this.worker.bind(this),
      tracker_query: this.tracker_query.bind(this),
      tracker_count: this.tracker_count.bind(this),
      lane: this.lane.bind(this),
      deadletter: this.deadletter,
      log: this.log.bind(this),
      phase: this.phaseTitle.bind(this),
    };
  }

  async runLoaded(args) {
    try {
      let result = this.runFn(args, this.context());
      result = await maybeAwait(result);
      return {
        meta: this.meta,
        result,
        logs: this.logs,
        deadletter: this.deadletter.list(),
        dispatched: this.dispatched,
      };
    } catch (error) {
      if (error instanceof PlaybookScriptError) throw error;
      throw new PlaybookScriptError(
        `playbook run() raised: ${error && error.message ? error.message : error}`,
        { cause: error }
      );
    }
  }
}

function installGlobals(run) {
  globalThis.converge = run.converge.bind(run);
  globalThis.worker = run.worker.bind(run);
  globalThis.tracker_query = run.tracker_query.bind(run);
  globalThis.tracker_count = run.tracker_count.bind(run);
  globalThis.lane = run.lane.bind(run);
  globalThis.deadletter = run.deadletter;
  globalThis.log = run.log.bind(run);
  globalThis.phase = run.phaseTitle.bind(run);
}

function cleanup(file) {
  if (!file) return;
  try {
    fs.rmSync(file, { force: true });
  } catch (_error) {
    // best effort
  }
}

// ---------------------------------------------------------------------------
// main
// ---------------------------------------------------------------------------

async function main() {
  const version = process.versions.node || '0.0.0';
  const [major, minor] = version.split('.').map((part) => parseInt(part, 10));

  if (!Number.isFinite(major) || major < 20) {
    writeLine({
      type: 'fatal',
      error: {
        kind: 'NodeVersionError',
        message: `Node 20+ is required to run playbooks; got ${version}`,
        concise: `NodeVersionError: Node 20+ required, got ${version}`,
        traceback: '',
      },
    });
    return 2;
  }

  const init = await nextControl();
  if (!init || init.type !== 'init') {
    writeLine({
      type: 'fatal',
      error: {
        kind: 'BridgeProtocolError',
        message: 'expected an init message first',
        concise: 'BridgeProtocolError: expected an init message first',
        traceback: '',
      },
    });
    return 2;
  }
  if (init.protocol && String(init.protocol) !== 'hive-playbook/1') {
    writeLine({
      type: 'fatal',
      error: {
        kind: 'ProtocolVersionError',
        message: `unsupported playbook protocol ${init.protocol}`,
        concise: `ProtocolVersionError: unsupported playbook protocol ${init.protocol}`,
        traceback: '',
      },
    });
    return 2;
  }

  const script = String(init.script || '');
  const sourcePath = String(init.source_path || '');
  const typescript = /\.(ts|mts|cts)$/i.test(sourcePath);
  const cjs = /\.(cjs|cts)$/i.test(sourcePath) || /\bmodule\.exports\b/.test(script);

  if (typescript && (major < 22 || (major === 22 && minor < 6))) {
    // fatal (not load_error) so the Go bridge can map the environment failure
    // to status="unsupported" rather than "playbook did not start".
    writeLine({
      type: 'fatal',
      error: {
        kind: 'NodeVersionError',
        message: `TypeScript playbooks need Node 22.6+; got ${version}`,
        concise: `NodeVersionError: TypeScript playbooks need Node 22.6+, got ${version}`,
        traceback: '',
      },
    });
    return 0;
  }

  const extension = typescript ? (cjs ? '.cts' : '.ts') : cjs ? '.cjs' : '.mjs';
  // Write the playbook beside the bootstrap (the Go side's work dir) so the
  // node_modules symlink created there is on the ESM resolution path. Fall
  // back to os.tmpdir() for direct bootstrap invocations.
  const workDir = String(init.work_dir || os.tmpdir());
  const tmp = path.join(workDir, `hive-playbook-${process.pid}-${Date.now()}${extension}`);
  currentScript = tmp;

  try {
    fs.writeFileSync(tmp, script, { encoding: 'utf8', mode: 0o600 });

    const run = new PlaybookRun(
      String(init.run_id || 'playbook'),
      Number(init.default_timeout) || 600,
      init.concurrency_cap
    );
    currentRun = run;
    installGlobals(run);

    let namespace;
    try {
      namespace = await import(pathToFileURL(tmp).href);
    } catch (error) {
      const wrapped = new PlaybookScriptError(
        `playbook body failed to load: ${error && error.message ? error.message : error}`,
        { cause: error }
      );
      writeLine({ type: 'load_error', error: errorPayload(wrapped) });
      return 0;
    }

    const meta = namespace.meta !== undefined ? namespace.meta : namespace.default && namespace.default.meta;
    const runFn = namespace.run !== undefined ? namespace.run : namespace.default && namespace.default.run;

    if (!meta || typeof meta !== 'object' || Array.isArray(meta) || !meta.name) {
      writeLine({
        type: 'load_error',
        error: {
          kind: 'PlaybookScriptError',
          message: "playbook must define a `meta` dict with at least a 'name'",
          concise: "PlaybookScriptError: playbook must define a `meta` dict with at least a 'name'",
          traceback: '',
        },
      });
      return 0;
    }
    if (typeof runFn !== 'function') {
      writeLine({
        type: 'load_error',
        error: {
          kind: 'PlaybookScriptError',
          message: 'playbook must define `async def run(args)`',
          concise: 'PlaybookScriptError: playbook must define `async def run(args)`',
          traceback: '',
        },
      });
      return 0;
    }

    run.meta = meta;
    run.runFn = runFn;
    writeLine({ type: 'loaded', meta, node_version: version });

    const control = await nextControl();
    if (!control || control.type === 'eof') {
      return 1;
    }
    if (control.type === 'protocol_error') {
      writeLine({
        type: 'fatal',
        error: {
          kind: 'BridgeProtocolError',
          message: String(control.message || 'bad host message'),
          concise: `BridgeProtocolError: ${control.message || 'bad host message'}`,
          traceback: '',
        },
      });
      return 2;
    }
    if (control.type !== 'run') {
      writeLine({
        type: 'fatal',
        error: {
          kind: 'BridgeProtocolError',
          message: `unexpected control message ${control.type}`,
          concise: `BridgeProtocolError: unexpected control message ${control.type}`,
          traceback: '',
        },
      });
      return 2;
    }

    if (control.concurrency_cap !== undefined && control.concurrency_cap !== null) {
      run.concurrencyCap = Number(control.concurrency_cap);
    }

    try {
      const out = await run.runLoaded(control.args);
      terminal = true;
      writeLine({ type: 'result', result: out });
    } catch (error) {
      terminal = true;
      const payload = errorPayload(error);
      payload.logs = run.logs;
      payload.dispatched = run.dispatched;
      payload.deadletter = run.deadletter.list();
      writeLine({ type: 'run_error', error: payload });
    }
    return 0;
  } finally {
    cleanup(tmp);
  }
}

process.on('unhandledRejection', (reason) => {
  if (terminal) return;
  terminal = true;
  const payload = errorPayload(reason);
  payload.logs = currentRun ? currentRun.logs : [];
  payload.dispatched = currentRun ? currentRun.dispatched : 0;
  payload.deadletter = currentRun ? currentRun.deadletter.list() : [];
  writeLine({ type: 'run_error', error: payload });
  cleanup(currentScript);
  process.exitCode = 0;
});

main().then(
  (code) => {
    process.exitCode = code;
  },
  (error) => {
    if (!terminal) {
      terminal = true;
      writeLine({ type: 'fatal', error: errorPayload(error) });
    }
    process.exitCode = 2;
  }
);
