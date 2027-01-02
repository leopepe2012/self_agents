import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import cp from 'node:child_process';
import readline from 'node:readline';
import { registerHooks, syncBuiltinESMExports } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { execFileSync } from 'node:child_process';
import { Worker } from 'node:worker_threads';
import { createCoreTaskGuard, coreNestedReason, reserveCoreWriter, releaseCoreWriter, bridgeDenied } from '../scripts/knowledge-core-task-guard.mjs';
import * as advisorSession from '../scripts/advisor-session.mjs';
import nestedDelegationGuard, { ENVELOPE_BEGIN, ENVELOPE_END, evaluateNestedWorkerTool, nestedChildId } from '../../.omp/extensions/nested-delegation-guard.mjs';
import enforceAgentBoundaries, { evaluateToolCall, isAllowedWorkerBash } from '../../.omp/extensions/enforce-agent-boundaries.mjs';
const sessionExport = name => (...args) => {
  if (typeof advisorSession[name] !== 'function') throw new Error(`${name} unavailable`);
  return advisorSession[name](...args);
};
const publishSelection = sessionExport('publishSelection');
const selectionHead = sessionExport('selectionHead');
const sessionIdentity = sessionExport('sessionIdentity');

const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
// os.tmpdir() can be an 8.3 short path on Windows; the guard refuses a runtime root that is not its realpath.
const tempDir = prefix => fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), prefix)));
function gitIgnoreRuntime(f) {
  execFileSync('git',['init','-q'],{cwd:f.root});
  fs.writeFileSync(path.join(f.root,'.git/info/exclude'),'.agents/orchestration/runtime/\n');
}
function fixture(t) {
  const root = tempDir('core-task-');
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const dir = '.agents/orchestration/runtime/';
  const workflow = 'wf-test';
  const stateRef = dir + workflow + '.json';
  const put = (ref, value) => {
    fs.mkdirSync(path.dirname(path.join(root, ref)), { recursive: true });
    const raw = Buffer.from(JSON.stringify(value));
    fs.writeFileSync(path.join(root, ref), raw);
    return { ref, sha256: hash(raw) };
  };
  const boundary = put(dir + workflow + '-evidence/boundary.json', {
    contract: 'knowledge-core-boundary/v1', workflow_id: workflow, dispatch_id: 'd1',
    role: 'implementer', state: 'IMPLEMENTATION', intent_digest: 'a'.repeat(64),
    allowed_paths:['src/a.py'],baseline:{ref:dir+workflow+'-evidence/baseline.json',sha256:'b'.repeat(64)}
  });
  const policy = put(dir + workflow + '-evidence/knowledge-policy.json', {fixture:true});
  const state = { workflow_id: workflow, workflow_definition_version: 6, workflow_name: 'wf_quick_update',
    status: 'running', current_state: 'IMPLEMENTATION', active_agent: 'implementer',
    execution: { project_knowledge: { mode: 'knowledge-v2', adoption_ref: 'workflow-definition:6/default-knowledge-v2',
      policy, intent: { sha256: 'a'.repeat(64) }, outstanding_boundary: boundary } } };
  const decision=put(dir+workflow+'-evidence/decision.json',{contract:'orchestrator-transition-decision/v1',
    workflow_id:workflow,from_state:'PRE_IMPLEMENT_TESTING',to_state:'IMPLEMENTATION',
    event:'baseline_ready',guard:'fixture-guard'});
  state.history=[{from_state:'PRE_IMPLEMENT_TESTING',to_state:'IMPLEMENTATION',
    event:'baseline_ready',guard:'fixture-guard',ordinary_decision:decision}];
  put(stateRef, state);
  const sessionFile=path.join(root,'main.jsonl');
  fs.writeFileSync(sessionFile,'{}\n');
  const ctx = { cwd: root, agent: { kind: 'main' }, sessionManager: { getSessionFile: () => sessionFile } };
  const event = { toolName: 'task', toolCallId: 'call-1', input: { tasks: [
    { agent: 'implementer', task: 'Assignment\nKNOWLEDGE_CORE_BOUNDARY d1 ' + boundary.sha256 }
  ] } };
  return { root, state, stateRef, put, ctx, event, boundary, workflow, sessionFile };
}

const REPO_ROOT = path.resolve(fileURLToPath(new URL('../../', import.meta.url)));
const canonicalValue = value => Array.isArray(value)
  ? value.map(canonicalValue)
  : value && typeof value === 'object'
    ? Object.fromEntries(Object.keys(value).sort().map(key => [key, canonicalValue(value[key])]))
    : value;
const canonical = value => Buffer.from(JSON.stringify(canonicalValue(value)) + '\n');

const g1Python = process.env.PYTHON || 'python';
const g1Driver = path.join(REPO_ROOT, '.agents/tests/test_knowledge_candidate_integration.py');
const g1Cache = { source: null };
function removeFixtureRoot(root) {
  if (!root) return;
  try {
    execFileSync(g1Python, ['-B', '-c',
      'import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); from test_knowledge_candidate_integration import remove_git_dir; remove_git_dir(Path(sys.argv[2]))',
      path.dirname(g1Driver), root], {encoding: 'utf8', timeout: 120000});
  } catch {}
}
after(() => { if (g1Cache.source) removeFixtureRoot(g1Cache.source.root); });
const holderScript = `import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from runtime_state_publication import publication_guard
with publication_guard(Path(sys.argv[2])):
    print("held", flush=True)
    sys.stdin.readline()
`;
function holdPublication(statePath) {
  const holder = cp.spawn(g1Python, ['-c', holderScript,
    path.join(REPO_ROOT, '.agents/scripts'), statePath], {stdio: ['pipe', 'pipe', 'pipe']});
  let out = '', err = '';
  holder.stderr.setEncoding('utf8');
  holder.stderr.on('data', chunk => { err += chunk; });
  holder.stdout.setEncoding('utf8');
  const ready = new Promise((resolve, reject) => {
    holder.stdout.on('data', chunk => {
      out += chunk;
      if (out.includes('held')) resolve();
    });
    holder.on('error', reject);
    holder.on('exit', code => reject(new Error('holder exited early ' + code + ' ' + err)));
  });
  const release = async () => {
    const exited = new Promise(resolve => holder.on('exit', resolve));
    holder.stdin.write('release\n');
    holder.stdin.end();
    assert.equal(await exited, 0, err);
  };
  return {ready, release, kill: () => holder.kill()};
}
function g1ArmedSource() {
  if (!g1Cache.source) {
    const output = execFileSync(g1Python, ['-B', g1Driver, 'g1-armed-build', ''],
      {cwd: path.dirname(g1Driver), encoding: 'utf8', timeout: 900000, maxBuffer: 1 << 29});
    g1Cache.source = JSON.parse(output.trim().split('\n').at(-1));
  }
  return g1Cache.source;
}
const testingCache = {base: null, captures: new Map()};
after(() => { if (testingCache.base) removeFixtureRoot(testingCache.base); });
function testingArmedSource(t, phase = 'TESTING', legacyV1 = false) {
  const key = `${phase}:${legacyV1 ? 'v1' : 'v2'}`;
  if (!testingCache.captures.has(key)) {
    if (!testingCache.base) testingCache.base = tempDir('testing-armed-');
    const args = ['-B', g1Driver, 'testing-armed-build', testingCache.base, phase];
    if (legacyV1) args.push('legacy-v1');
    const output = execFileSync(g1Python, args,
      {cwd: path.dirname(g1Driver), encoding: 'utf8', timeout: 900000, maxBuffer: 1 << 29});
    const source = JSON.parse(output.trim().split('\n').at(-1));
    assert.equal(source.phase, phase);
    assert.equal(Boolean(source.legacy_v1), legacyV1, `${phase} capture legacy flag`);
    assert.equal(source.contract_profile ?? null, null, `${phase} capture must be unprofiled`);
    if (legacyV1) {
      assert.equal(source.artifact_allocation.contract,
        'knowledge-core-dispatch-artifact-allocation/v1', `${phase} CR-004 must pin legacy v1`);
      assert.equal(source.artifact_allocation.exact_paths.some(path => path.endsWith('/cycle-state.json')),
        false, `${phase} legacy v1 allocation must not have a sidecar`);
      assert.equal(source.tester_cycle_token_present, false,
        `${phase} CR-004 input must be tokenless`);
    }
    testingCache.captures.set(key, {root: source.root, workflow: source.workflow,
      stateRef: source.stateRef, meta: source});
  }
  return testingCache.captures.get(key);
}
function g1ZodStub() {
  const make = () => {
    const node = {};
    for (const name of ['string', 'number', 'boolean', 'array', 'record', 'any', 'unknown',
      'literal', 'enum', 'nativeEnum', 'bigint', 'date', 'null', 'undefined'])
      node[name] = () => make();
    node.object = shape => ({shape, ...make()});
    node.union = options => ({options, ...make()});
    node.intersection = options => ({options, ...make()});
    for (const name of ['regex', 'min', 'max', 'int', 'nonempty', 'optional', 'nullable',
      'default', 'describe', 'refine', 'transform'])
      node[name] = () => node;
    return node;
  };
  return make();
}
function g1ToolValue(result) {
  if (result?.details !== undefined) return result.details;
  const text = result?.content?.find(part => part?.type === 'text')?.text;
  return text === undefined ? result : JSON.parse(text);
}
// `mount(ctx)` supplies an already bound multi-entry session in place of the lone gate factory.
async function loadG1Gate(root, ctx, t, cleanupRoot, mount) {
  let {hooks, events: bus, tools} = mount?.(ctx) ?? {};
  if (!mount) {
    const {default: gate} = await import('../../.omp/extensions/advisor-reconciliation-gate.mjs');
    hooks = new Map(); bus = new Map(); tools = new Map();
    gate({zod: g1ZodStub(), on: (name, callback) => hooks.set(name, callback),
      events: {on: (name, callback) => bus.set(name, callback)},
      registerTool: tool => tools.set(tool.name, tool)});
  }
  let closed = false;
  const shutdown = async () => {
    if (closed) return;
    closed = true;
    await hooks.get('session_shutdown')?.({}, ctx);
  };
  if (t) t.after(async () => { try { await shutdown(); } finally { if (cleanupRoot) removeFixtureRoot(root); } });
  // A failed start still owns a host server; left open it fails every later gate in this process.
  try { await hooks.get('session_start')({}, ctx); }
  catch (error) { await shutdown(); throw error; }
  return {root, ctx, hooks, events: bus, tools, shutdown};
}
async function g1ArmedGate(t, sourceOverride = null, mount) {
  const source = sourceOverride ?? g1ArmedSource();
  const root = tempDir('g1-gate-');
  fs.cpSync(source.root, root, {recursive: true});
  const sessions = tempDir('g1-sessions-');
  const sessionFile = path.join(sessions, 'main.jsonl');
  fs.writeFileSync(sessionFile, '{"type":"session"}\n');
  const ctx = {cwd: root, agent: {kind: 'main'},
    sessionManager: {getSessionFile: () => sessionFile}, ui: {notify: () => {}}};
  const g = await loadG1Gate(root, ctx, t, root, mount);
  t.after(() => fs.rmSync(sessions, {recursive: true, force: true}));
  const write = (ref, value) => {
    const raw = canonical(value);
    const target = path.join(root, ref);
    fs.mkdirSync(path.dirname(target), {recursive: true});
    fs.writeFileSync(target, raw);
    return {ref, sha256: hash(raw)};
  };
  const read = ref => JSON.parse(fs.readFileSync(path.join(root, ref), 'utf8'));
  const inspect = async () => g1ToolValue(await g.tools.get('inspect').execute(
    'g1-inspect', {workflow_id: source.workflow}, undefined, () => {}, ctx));
  const submit = async (action, payload, operationId, expectedRevision) => {
    const view = expectedRevision ? {revision: expectedRevision} : await inspect();
    const response = await g.tools.get('submit').execute(
      'g1-submit', {workflow_id: source.workflow, expected_revision: view.revision,
        operation_id: operationId, action, payload}, undefined, () => {}, ctx);
    return {response, value: g1ToolValue(response)};
  };
  const claimPayload = () => {
    const state = read(source.stateRef);
    const k = state.execution.project_knowledge;
    const active = k.outstanding_boundary ?? k.expected_review;
    const boundary = read(active.ref);
    const claim = write(`.agents/orchestration/runtime/${source.workflow}-evidence/g1-claim-${crypto.randomUUID().replaceAll('-', '')}.json`, {
      contract: 'knowledge-core-dispatch-claim/v1', workflow_id: source.workflow,
      boundary: active, dispatch_id: boundary.dispatch_id, intent_digest: boundary.intent_digest,
    });
    return {payload: {boundary: active, claim}, active, boundary};
  };
  return {...g, workflow: source.workflow, stateRef: source.stateRef,
    sessions, sessionFile, write, read, inspect, submit, claimPayload};
}
async function g1ClaimedGate(t, sourceOverride = null, mount) {
  const g = await g1ArmedGate(t, sourceOverride, mount);
  const info = g.claimPayload();
  const view = await g.inspect();
  const operationId = `${g.workflow}:claim-${crypto.randomUUID().slice(0, 8)}`;
  const result = await g.submit('claim', info.payload, operationId, view.revision);
  assert.notEqual(result.response?.isError, true, JSON.stringify(result.response));
  assert.equal(result.value.result.outcome, 'claimed');
  return {...g, info, claimResult: result};
}

const digestOf = file => hash(Buffer.from(fs.realpathSync.native(file)));
const entryOf = state => hash(Buffer.from(JSON.stringify(state.history?.at(-1) ?? null)));
const pinOf = (root, ref) => ({ref, sha256: hash(fs.readFileSync(path.join(root, ref)))});

// Opens the private host channel directly so a test can issue native-event
// requests (with or without the one-use launch reservation) the guard would send.
function openRawHost(root) {
  const server = cp.spawn(g1Python, ['-u', path.join(REPO_ROOT, '.agents/scripts/knowledge_runtime.py'), '--host-server'],
    {cwd: root, stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true});
  const capability = crypto.randomBytes(32).toString('hex');
  const waiting = [];
  let stderr = '';
  server.stderr.setEncoding('utf8');
  server.stderr.on('data', chunk => { stderr += chunk; });
  server.stdin.on('error', () => {});
  const failAll = message => {
    for (const entry of waiting.splice(0)) entry.resolve({error: {code: 'host_unavailable',
      message: message + (stderr ? ': ' + stderr : '')}});
  };
  server.once('error', error => failAll(String(error)));
  server.once('exit', (code, signal) => failAll(`host exited ${code} ${signal}`));
  const lines = readline.createInterface({input: server.stdout, crlfDelay: Infinity});
  lines.on('line', line => {
    const entry = waiting.shift();
    if (!entry) return;
    try { entry.resolve(JSON.parse(line)); }
    catch (error) { entry.resolve({error: {code: 'host_protocol', message: String(error)}}); }
  });
  const ready = new Promise((resolve, reject) => {
    waiting.push({resolve: reply => {
      if (reply.error) reject(new Error(JSON.stringify(reply.error)));
      else if (reply.ready !== true || !reply.host?.pid || !reply.host?.start_utc_ticks)
        reject(new Error('Host identity unavailable: ' + JSON.stringify(reply)));
      else resolve(reply);
    }});
    server.stdin.write(capability + '\n');
  });
  async function request(method, params, extra = {}) {
    await ready;
    const line = JSON.stringify({capability, root, actor: {kind: 'main'}, method, params, ...extra});
    return new Promise(resolve => {
      waiting.push({resolve});
      server.stdin.write(line + '\n');
    });
  }
  async function close() {
    if (server.exitCode !== null || server.signalCode !== null) return;
    await new Promise(resolve => {
      server.once('exit', resolve);
      try { server.stdin.end(); } catch { resolve(); }
    });
  }
  return {root, ready, request, close};
}

async function withRawHost(source, body) {
  const root = tempDir('raw-host-');
  const sessions = tempDir('raw-host-sessions-');
  fs.cpSync(source.root, root, {recursive: true});
  const host = openRawHost(root);
  try {
    await host.ready;
    const workflow = source.workflow, stateRef = source.stateRef;
    const evidenceRef = `.agents/orchestration/runtime/${workflow}-evidence/`;
    const evidenceDir = path.join(root, evidenceRef);
    const read = ref => JSON.parse(fs.readFileSync(path.join(root, ref), 'utf8'));
    await body({
      root, host, sessions, workflow, stateRef, evidenceRef, read,
      abs: ref => path.join(root, ref),
      exists: ref => fs.existsSync(path.join(root, ref)),
      write: (ref, value) => {
        const raw = canonical(value);
        fs.mkdirSync(path.dirname(path.join(root, ref)), {recursive: true});
        fs.writeFileSync(path.join(root, ref), raw);
        return {ref, sha256: hash(raw)};
      },
      stateBytes: () => fs.readFileSync(path.join(root, stateRef)),
      knowledge: () => read(stateRef).execution.project_knowledge,
      listing: () => fs.readdirSync(evidenceDir).sort(),
      retained: () => Object.fromEntries(fs.readdirSync(evidenceDir)
        .filter(name => /^core-(lifecycle|writer)/.test(name))
        .map(name => [name, fs.readFileSync(path.join(evidenceDir, name)).toString('hex')])),
      lifecycle: (pin, phase) => `${evidenceRef}core-lifecycle-${pin.sha256}-${phase}.json`,
      markerRef: evidenceRef + 'core-parent-live.json',
      session: id => {
        const file = path.join(sessions, id + '.jsonl');
        fs.writeFileSync(file, '{"type":"session"}\n');
        return file;
      },
    });
  } finally {
    await host.close();
    fs.rmSync(sessions, {recursive: true, force: true});
    removeFixtureRoot(root);
  }
}

async function rawClaim(f) {
  const k = f.knowledge();
  const active = k.outstanding_boundary ?? k.expected_review;
  const boundary = f.read(active.ref);
  const claim = f.write(f.evidenceRef + `raw-claim-${crypto.randomUUID().replaceAll('-', '')}.json`, {
    contract: 'knowledge-core-dispatch-claim/v1', workflow_id: f.workflow,
    boundary: active, dispatch_id: boundary.dispatch_id, intent_digest: boundary.intent_digest,
  });
  const view = await f.host.request('inspect', {workflow_id: f.workflow});
  assert.equal(view.error, undefined, JSON.stringify(view.error));
  const submitted = await f.host.request('submit', {
    workflow_id: f.workflow, expected_revision: view.result.revision,
    operation_id: `${f.workflow}:raw-claim-${crypto.randomUUID().slice(0, 8)}`,
    action: 'claim', payload: {boundary: active, claim},
  });
  assert.equal(submitted.error, undefined, JSON.stringify(submitted.error));
  assert.equal(submitted.result.result.outcome, 'claimed');
  assert.equal(submitted.result.result.attempt_id, boundary.attempt_id);
  assert.equal(typeof submitted.reservation, 'string', 'the claim hands out one launch reservation');
  return {active, boundary, claim, attemptId: boundary.attempt_id, reservation: submitted.reservation};
}

function rawEvent(f, attemptId, event, reservation) {
  return f.host.request('native-event', {workflow_id: f.workflow, attempt_id: attemptId, event},
    reservation === undefined ? {} : {reservation});
}

function claimRunnerFor(fixture) {
  let claims = 0;
  const run = (root, workflow, expected, request) => {
    const state = JSON.parse(fs.readFileSync(path.join(root, fixture.stateRef), 'utf8'));
    const req = JSON.parse(fs.readFileSync(path.join(root, request.ref), 'utf8'));
    state.execution.project_knowledge.dispatch_claim = req.claim;
    fs.writeFileSync(path.join(root, fixture.stateRef), canonical(state));
    claims += 1;
  };
  run.count = () => claims;
  return run;
}

function markedEvent(fixture, pointer, toolCallId = 'call-1') {
  const boundary = JSON.parse(fs.readFileSync(path.join(fixture.root, pointer.ref), 'utf8'));
  return {toolName: 'task', toolCallId, input: {tasks: [{agent: boundary.role,
    task: 'Assignment\nKNOWLEDGE_CORE_BOUNDARY ' + boundary.dispatch_id + ' ' + pointer.sha256}]}};
}

function nestedGuardHarness() {
  const handlers = new Map(), listeners = new Map();
  nestedDelegationGuard({ on: (name, fn) => handlers.set(name, fn),
    events: { on: (name, fn) => listeners.set(name, fn) } });
  return {
    toolCall: (event, ctx) => handlers.get('tool_call')(event, ctx),
    beforeSpawn: (event, ctx) => handlers.get('before_subagent_spawn')(event, ctx),
    lifecycle: event => listeners.get('task:subagent:lifecycle')?.(event)
  };
}

const scopeStateTemplate = (() => {
  const text = fs.readFileSync(path.join(REPO_ROOT, '.agents/orchestration/wf_quick_update/state-model.md'), 'utf8')
    .replaceAll('\r\n', '\n');
  const match = /## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```/.exec(text);
  assert.ok(match, 'quick update runtime state template must exist');
  return JSON.parse(match[1]);
})();

function scopeRoot(t, { files = {}, adapters = true, prepare } = {}) {
  const base = tempDir('scope-guard-');
  t.after(() => removeFixtureRoot(base));
  const root = path.join(base, 'repo');
  const sessions = path.join(base, 'sessions');
  prepare?.(base);
  fs.mkdirSync(root, { recursive: true });
  fs.mkdirSync(sessions, { recursive: true });
  const git = args => execFileSync('git', args, { cwd: root, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  git(['init', '-q']);
  git(['config', 'user.email', 'scope@example.test']);
  git(['config', 'user.name', 'scope']);
  const orchestration = path.join(root, '.agents/orchestration');
  fs.mkdirSync(orchestration, { recursive: true });
  fs.copyFileSync(path.join(REPO_ROOT, '.agents/orchestration/runtime-state.common.schema.json'),
    path.join(orchestration, 'runtime-state.common.schema.json'));
  fs.cpSync(path.join(REPO_ROOT, '.agents/orchestration/wf_quick_update'),
    path.join(orchestration, 'wf_quick_update'), { recursive: true });
  if (adapters) fs.cpSync(path.join(REPO_ROOT, '.omp/agents'), path.join(root, '.omp/agents'), { recursive: true });
  const write = (ref, content) => {
    const target = path.join(root, ref);
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, content);
  };
  for (const [ref, content] of Object.entries(files)) write(ref, content);
  git(['add', '-A']);
  git(['-c', 'commit.gpgsign=false', 'commit', '-q', '-m', 'fixture']);
  const session = (name = 'session') => {
    const file = path.join(sessions, name + '.jsonl');
    fs.writeFileSync(file, '{"type":"session"}\n');
    return file;
  };
  const main = (overrides = {}) => ({ cwd: root, agent: { kind: 'main' },
    sessionManager: { getSessionFile: () => session('main') }, ...overrides });
  const guard = (options = {}) => {
    const g = createCoreTaskGuard({}, options.now ? { now: options.now } : {});
    g.attach(main(), () => { throw Error('unexpected host channel request'); });
    t.after(() => g.shutdown());
    return g;
  };
  return { base, root, sessions, git, write, session, main, guard };
}

function scopeWorkflow(f, { id = 'wf-scope', state = 'IMPLEMENTATION', agent = 'implementer',
  status = 'running', previous = 'QUICK_PLANNING', approvalRequired = false,
  approvalStatus = 'not_required', workflow = 'wf_quick_update', artifacts = {} } = {}) {
  const value = JSON.parse(JSON.stringify(scopeStateTemplate));
  value.workflow_definition_version = 6;
  value.workflow_id = id;
  value.workflow_name = workflow;
  value.current_state = state;
  value.previous_state = previous;
  value.active_agent = agent;
  value.status = status;
  value.approval.required = approvalRequired;
  value.approval.status = approvalStatus;
  value.metadata.updated_at = '2026-12-20T00:00:00.000Z';
  Object.assign(value.artifacts, artifacts);
  const ref = `.agents/orchestration/runtime/${id}.json`;
  const raw = JSON.stringify(value, null, 2) + '\n';
  const target = path.join(f.root, ref);
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.writeFileSync(target, raw);
  return { ref, value, revision: crypto.createHash('sha256').update(Buffer.from(raw)).digest('hex') };
}

function expectScopeBlock(result, pattern, label) {
  assert.equal(result?.block, true, `${label}: expected block, got ${JSON.stringify(result)}`);
  if (pattern) assert.match(result.reason, pattern, label);
  return result;
}

function scopeChildCtx(f, role, childId, sessionFile, depth = 1) {
  return { cwd: f.root, agent: { kind: 'sub', depth, name: role, id: childId },
    sessionManager: { getSessionFile: () => sessionFile } };
}

async function scopeStart(f, guard, callId, index, role, childId, spawnCtx) {
  const sessionFile = f.session(childId);
  const spawn = await guard.spawn({ parentToolCallId: callId, itemIndex: index, agent: role, invocationKind: 'task' }, spawnCtx);
  assert.equal(spawn, undefined, `spawn ${role} must be admitted: ${JSON.stringify(spawn)}`);
  const lifecycle = { parentToolCallId: callId, index, status: 'started', agent: role, id: childId, sessionFile };
  assert.equal(guard.lifecycle(lifecycle), undefined);
  return { sessionFile, lifecycle, ctx: scopeChildCtx(f, role, childId, sessionFile) };
}

function countSpawns(run) {
  const original = cp.spawnSync;
  const counts = {git: 0, python: 0};
  cp.spawnSync = (command, ...rest) => {
    if (command === 'git' && Array.isArray(rest[0]) && rest[0][0] === 'rev-parse') counts.git += 1;
    else if (command === 'python' || command === 'python3') counts.python += 1;
    return original(command, ...rest);
  };
  syncBuiltinESMExports();
  try {
    return {...run(), counts};
  } finally {
    cp.spawnSync = original;
    syncBuiltinESMExports();
  }
}

test('VP-022 native lifecycle replay preserves terminal evidence', async t => {
  const g = await g1ArmedGate(t);
  const claimInfo = g.claimPayload();
  const operationId = `${g.workflow}:vp022-claim`;
  const originalRevision = (await g.inspect()).revision;
  const first = await g.submit('claim', claimInfo.payload, operationId, originalRevision);
  assert.notEqual(first.response?.isError, true, JSON.stringify(first.response));
  assert.equal(first.value.status, 'committed');
  assert.equal(first.value.result.outcome, 'claimed');
  const revision = originalRevision;
  const boundary = claimInfo.boundary;
  const role = boundary.role;
  const taskText = `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${boundary.dispatch_id} ${claimInfo.active.sha256}`;
  const toolCallId = 'vp022-call';
  const taskEvent = {toolName: 'task', toolCallId, input: {tasks: [{agent: role, task: taskText}]}};
  const verdict = await g.hooks.get('tool_call')(taskEvent, g.ctx);
  assert.equal(verdict?.block, undefined, JSON.stringify(verdict));
  const dir = path.join(g.root, '.agents/orchestration/runtime', g.workflow + '-evidence');
  const lifecycleRef = phase =>
    `.agents/orchestration/runtime/${g.workflow}-evidence/core-lifecycle-${claimInfo.active.sha256}-${phase}.json`;
  const markerPath = path.join(dir, 'core-parent-live.json');
  const stateBeforeAdmission = fs.readFileSync(path.join(g.root, g.stateRef));
  const listingBeforeAdmission = fs.readdirSync(dir).sort();
  const spawnVerdict = await g.hooks.get('before_subagent_spawn')({
    parentToolCallId: toolCallId, itemIndex: 0, agent: role, invocationKind: 'task'
  }, g.ctx);
  assert.equal(spawnVerdict, undefined);
  assert.deepEqual(g.read(lifecycleRef('admitted')), {contract: 'knowledge-core-native-admission/v1',
    workflow_id: g.workflow, boundary: claimInfo.active, claim: claimInfo.payload.claim,
    dispatch_id: boundary.dispatch_id, role, state: boundary.state, attempt_id: boundary.attempt_id,
    tool_call_id: toolCallId, index: 0}, 'admission record has exactly its contract fields and no owner');
  assert.deepEqual(fs.readFileSync(path.join(g.root, g.stateRef)), stateBeforeAdmission,
    'admission does not publish business state');
  assert.deepEqual(fs.readdirSync(dir).sort().filter(name => !listingBeforeAdmission.includes(name)),
    [`core-lifecycle-${claimInfo.active.sha256}-admitted.json`], 'admission adds only its own lifecycle file');
  const admission = pinOf(g.root, lifecycleRef('admitted'));
  const childSession = path.join(g.sessions, 'vp022-child.jsonl');
  fs.writeFileSync(childSession, '{"type":"session"}\n');
  const childEvent = {parentToolCallId: toolCallId, index: 0, agent: role,
    id: 'vp022-child', sessionFile: childSession};
  await g.events.get('task:subagent:lifecycle')({...childEvent, status: 'started'});
  const sessionDigest = digestOf(childSession);
  assert.deepEqual(g.read(lifecycleRef('started')), {contract: 'knowledge-core-native-start/v1',
    admission, child_id: 'vp022-child', session_sha256: sessionDigest});
  const startedPin = pinOf(g.root, lifecycleRef('started'));
  assert.deepEqual(JSON.parse(fs.readFileSync(markerPath, 'utf8')), {contract: 'knowledge-core-parent/v1',
    workflow_id: g.workflow, attempt_id: boundary.attempt_id, state: boundary.state, role,
    entry: entryOf(g.read(g.stateRef)), claim: claimInfo.payload.claim, boundary: claimInfo.active,
    id: 'vp022-child', session_sha256: sessionDigest, call_id: toolCallId},
  'parent marker has exactly its contract fields and no owner');
  await g.events.get('task:subagent:lifecycle')({...childEvent, status: 'completed'});
  const terminal = path.join(dir, `core-lifecycle-${claimInfo.active.sha256}-terminal.json`);
  assert.equal(fs.existsSync(terminal), true);
  const original = fs.readFileSync(terminal);
  assert.deepEqual(JSON.parse(original.toString('utf8')), {contract: 'knowledge-core-native-terminal/v1',
    admission, started: startedPin, child_id: 'vp022-child', session_sha256: sessionDigest,
    status: 'completed'});
  assert.equal(fs.existsSync(markerPath), false, 'terminal removes the parent marker');
  const terminalAttempt = g.read(g.read(g.stateRef).execution.project_knowledge.attempts[boundary.attempt_id].ref);
  assert.deepEqual(terminalAttempt.native_lifecycle.terminal, {ref: lifecycleRef('terminal'), sha256: hash(original)},
    'the attempt pins the retained native terminal');
  // Restart: close the first host channel and open a fresh registered gate on the same checkout.
  await g.shutdown();
  const restarted = await loadG1Gate(g.root, g.ctx, null, null);
  try {
    const replayResponse = await restarted.tools.get('submit').execute('vp022-replay', {
      workflow_id: g.workflow, expected_revision: revision, operation_id: operationId,
      action: 'claim', payload: claimInfo.payload
    }, undefined, () => {}, g.ctx);
    assert.notEqual(replayResponse?.isError, true, JSON.stringify(replayResponse));
    const replayed = g1ToolValue(replayResponse);
    assert.equal(replayed.status, 'committed');
    assert.equal(replayed.result.outcome, 'claimed');
    const launchAgain = await restarted.hooks.get('tool_call')({
      ...taskEvent, toolCallId: 'vp022-after-restart'}, g.ctx);
    assert.equal(launchAgain?.block, true, 'replayed claim must not issue a fresh launch reservation');
    const before = fs.readdirSync(dir).sort();
    await restarted.events.get('task:subagent:lifecycle')({...childEvent, status: 'completed'});
    assert.deepEqual(fs.readdirSync(dir).sort(), before,
      'terminal replay after restart must not add lifecycle evidence');
    assert.deepEqual(fs.readFileSync(terminal), original);
    assert.equal(fs.existsSync(path.join(dir, 'core-parent-live.json')), false);
  } finally {
    await restarted.shutdown();
  }
});

test('VP-022 veto: synchronous admission veto after durable claim records positive no-start evidence', async t => {
  const g = await g1ArmedGate(t);
  const claimInfo = g.claimPayload();
  const viewBefore = await g.inspect();
  const operationId = `${g.workflow}:veto-claim`;
  const claimed = await g.submit('claim', claimInfo.payload, operationId, viewBefore.revision);
  assert.notEqual(claimed.response?.isError, true, JSON.stringify(claimed.response));
  assert.equal(claimed.value.result.outcome, 'claimed');
  const boundary = claimInfo.boundary;
  const role = boundary.role;
  const toolCallId = 'veto-call-1';
  const marker = `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${boundary.dispatch_id} ${claimInfo.active.sha256}`;
  const taskEvent = {toolName: 'task', toolCallId,
    input: {tasks: [{agent: role, task: marker}]}};
  const verdict = await g.hooks.get('tool_call')(taskEvent, g.ctx);
  assert.notEqual(verdict?.block, true, JSON.stringify(verdict));
  const wrongAgent = role === 'tester' ? 'implementer' : 'tester';
  const spawn = await g.hooks.get('before_subagent_spawn')({
    parentToolCallId: toolCallId, itemIndex: 0, agent: wrongAgent, invocationKind: 'task'
  }, g.ctx);
  assert.equal(spawn?.block, true);
  assert.match(spawn.reason, /role|index|kind|reservation|differs|consumed/i);
  const prefix = '.agents/orchestration/runtime/' + g.workflow +
    '-evidence/core-lifecycle-' + claimInfo.active.sha256;
  const vetoFile = path.join(g.root, prefix + '-vetoed.json');
  assert.equal(fs.existsSync(vetoFile), true, 'pre-spawn veto must be recorded durably');
  assert.equal(fs.existsSync(path.join(g.root, prefix + '-admitted.json')), false);
  const veto = JSON.parse(fs.readFileSync(vetoFile, 'utf8'));
  assert.deepEqual(veto.claim, claimInfo.payload.claim);
  assert.equal(veto.tool_call_id, toolCallId);
  assert.equal(veto.index, 0);
  assert.equal(typeof veto.reason, 'string');
  assert.ok(veto.reason.length > 0);
  assert.deepEqual(veto, {contract: 'knowledge-core-native-veto/v1', workflow_id: g.workflow,
    attempt_id: boundary.attempt_id, boundary: claimInfo.active, claim: claimInfo.payload.claim,
    dispatch_id: boundary.dispatch_id, role, state: boundary.state, tool_call_id: toolCallId, index: 0,
    reason: veto.reason}, 'veto record has exactly its contract fields and no owner');
  assert.equal(fs.existsSync(path.join(g.root, prefix + '-started.json')), false);
  assert.equal(fs.existsSync(path.join(path.dirname(vetoFile), 'core-parent-live.json')), false);
  const beforeReplay = fs.readdirSync(path.dirname(vetoFile)).sort();
  const again = await g.hooks.get('before_subagent_spawn')({
    parentToolCallId: toolCallId, itemIndex: 0, agent: wrongAgent, invocationKind: 'task'
  }, g.ctx);
  assert.equal(again?.block, true);
  assert.deepEqual(fs.readdirSync(path.dirname(vetoFile)).sort(), beforeReplay,
    'exactly one veto record is written for the consumed reservation');
  const recovered = await g.tools.get('operation').execute('veto-lookup',
    {operation_id: operationId}, undefined, () => {}, g.ctx);
  assert.notEqual(recovered?.isError, true, JSON.stringify(recovered));
  assert.equal(g1ToolValue(recovered).status, 'committed');
  const view = await g.inspect();
  const attempt = view.attempts.find(item => item.attempt_id === claimed.value.result.attempt_id);
  assert.equal(attempt.status, 'rejected');
  assert.equal(attempt.disposition?.disposition, 'not_started');
  assert.equal(view.outstanding_attempt_ids.includes(claimed.value.result.attempt_id), false);
});

test('VP-022 veto raw host: a veto needs the exact reservation and a retained veto refuses admission, start and a second veto unchanged', async t => {
  await withRawHost(g1ArmedSource(), async f => {
    const info = await rawClaim(f);
    const {boundary, attemptId} = info;
    const callId = 'raw-veto-call';
    const event = (status, extra = {}) => ({tool_call_id: callId, index: 0, role: boundary.role, status, ...extra});
    const snapshot = () => [f.stateBytes(), f.retained(), f.listing()];
    const reason = 'owner refused before native start';
    const before = snapshot();

    const unreserved = await rawEvent(f, attemptId, event('vetoed', {reason}));
    assert.ok(unreserved.error, 'a veto without the exact reservation must be refused');
    assert.match(unreserved.error.message, /Only the original fresh reservation may launch once/);
    assert.deepEqual(snapshot(), before);

    const vetoed = await rawEvent(f, attemptId, event('vetoed', {reason}), info.reservation);
    assert.equal(vetoed.error, undefined, JSON.stringify(vetoed.error));
    const vetoRef = f.lifecycle(info.active, 'vetoed');
    assert.deepEqual(f.read(vetoRef), {contract: 'knowledge-core-native-veto/v1',
      workflow_id: f.workflow, attempt_id: attemptId, boundary: info.active, claim: info.claim,
      dispatch_id: boundary.dispatch_id, role: boundary.role, state: boundary.state,
      tool_call_id: callId, index: 0, reason});
    assert.equal('owner' in f.read(vetoRef), false);
    assert.equal(f.exists(f.lifecycle(info.active, 'admitted')), false);
    assert.equal(f.exists(f.lifecycle(info.active, 'started')), false);
    assert.equal(f.exists(f.markerRef), false);
    const attempt = f.read(f.knowledge().attempts[attemptId].ref);
    assert.equal(attempt.status, 'rejected');
    assert.equal(attempt.disposition?.disposition, 'not_started');
    assert.equal(attempt.disposition.delivered, false);

    const frozen = snapshot();
    const admitted = await rawEvent(f, attemptId, event('admitted'), info.reservation);
    assert.ok(admitted.error, 'admission after a retained veto must be refused');
    assert.match(admitted.error.message, /A retired reservation cannot launch a child/);
    const started = await rawEvent(f, attemptId, event('started',
      {child_id: 'raw-veto-child', session_file: f.session('raw-veto-child')}));
    assert.equal(started.error, undefined, JSON.stringify(started.error));
    assert.equal(started.result.late, true, 'a start after a retained veto is only reported as late');
    const again = await rawEvent(f, attemptId, event('vetoed', {reason: 'again'}), info.reservation);
    assert.ok(again.error, 'a second veto must not overwrite the retained veto');
    assert.match(again.error.message, /A retired reservation cannot launch a child/);
    assert.deepEqual(snapshot(), frozen);
  });
});

test('VP-022 invalid identity: raw host admission refuses every substituted identity and state without change or authority', async t => {
  await withRawHost(g1ArmedSource(), async f => {
    const info = await rawClaim(f);
    const {boundary, attemptId} = info;
    const callId = 'raw-identity-call';
    const originalState = f.stateBytes(), originalListing = f.listing(), originalRetained = f.retained();
    const event = {tool_call_id: callId, index: 0, role: boundary.role, status: 'admitted'};
    const frontier = /Native lifecycle claim frontier changed|Recheck the current approved claim before spawn/;
    const oneBoundary = /Native publication requires exactly one original boundary/;
    const stateRows = [
      ['both original boundaries', s => { const x = s.execution.project_knowledge;
        x.expected_review = x.outstanding_boundary; }, oneBoundary],
      ['neither original boundary', s => { const x = s.execution.project_knowledge;
        delete x.outstanding_boundary; delete x.expected_review; }, oneBoundary],
      ['current state changed', s => { s.current_state = 'CODE_REVIEW'; }, frontier],
      ['active agent changed', s => { s.active_agent = 'tester'; }, frontier],
      ['entry sequence of the original parent', s => { s.history = s.history.slice(0, -1); }, frontier],
    ];
    for (const [label, mutate, expected] of stateRows) {
      const state = JSON.parse(originalState.toString('utf8'));
      mutate(state);
      const mutated = Buffer.from(JSON.stringify(state));
      fs.writeFileSync(f.abs(f.stateRef), mutated);
      try {
        const result = await rawEvent(f, attemptId, event, info.reservation);
        assert.ok(result.error, `${label} must be refused: ${JSON.stringify(result)}`);
        assert.match(result.error.message || '', expected, label);
        assert.deepEqual(f.stateBytes(), mutated, label);
        assert.deepEqual(f.retained(), originalRetained, label);
        assert.deepEqual(f.listing(), originalListing, label);
      } finally {
        fs.writeFileSync(f.abs(f.stateRef), originalState);
      }
    }

    const foreignRole = boundary.role === 'implementer' ? 'tester' : 'implementer';
    const sessionFile = f.session('raw-identity-child');
    const rows = [
      ['stale reservation', () => rawEvent(f, attemptId, event, 'f'.repeat(64)),
        /Only the original fresh reservation may launch once/],
      ['missing reservation', () => rawEvent(f, attemptId, event),
        /Only the original fresh reservation may launch once/],
      ['foreign attempt identity', () => rawEvent(f, 'f'.repeat(64), event, info.reservation),
        /No matching native reservation/],
      ['foreign role', () => rawEvent(f, attemptId, {...event, role: foreignRole}, info.reservation),
        /Native call, role or dispatch index differs/],
      ['blank tool call', () => rawEvent(f, attemptId, {...event, tool_call_id: ' '}, info.reservation),
        /Native call, role or dispatch index differs/],
      ['foreign dispatch index', () => rawEvent(f, attemptId, {...event, index: 1}, info.reservation),
        /Native call, role or dispatch index differs/],
      ['start without admission', () => rawEvent(f, attemptId, {...event, status: 'started',
        child_id: 'raw-identity-child', session_file: sessionFile}),
        /Uncorrelated callback/],
    ];
    for (const [label, call, expected] of rows) {
      const result = await call();
      assert.ok(result.error, `${label} must be refused: ${JSON.stringify(result)}`);
      assert.match(result.error.message || '', expected, label);
      assert.deepEqual(f.stateBytes(), originalState, label);
      assert.deepEqual(f.retained(), originalRetained, label);
      assert.deepEqual(f.listing(), originalListing, label);
    }

    // Control: the exact admission succeeds and adds only its lifecycle file.
    const control = await rawEvent(f, attemptId, event, info.reservation);
    assert.equal(control.error, undefined, JSON.stringify(control.error));
    const admittedRef = f.lifecycle(info.active, 'admitted');
    assert.equal(control.result.pointer.ref, admittedRef);
    assert.equal(control.result.pointer.sha256, pinOf(f.root, admittedRef).sha256);
    assert.deepEqual(f.stateBytes(), originalState, 'admission does not rewrite business state');
    const controlRetained = f.retained(), controlListing = f.listing();
    assert.deepEqual(Object.keys(controlRetained).filter(name => !(name in originalRetained)),
      [`core-lifecycle-${info.active.sha256}-admitted.json`]);
    const conflict = await rawEvent(f, attemptId, {...event, tool_call_id: 'other-call'}, info.reservation);
    assert.ok(conflict.error, 'a conflicting admission under another tool call must be refused');
    assert.match(conflict.error.message, /Only the original fresh reservation may launch once/);
    const foreignCall = await rawEvent(f, attemptId, {...event, tool_call_id: 'other-call',
      status: 'started', child_id: 'raw-identity-child', session_file: sessionFile});
    assert.ok(foreignCall.error, 'a start under another tool call must be refused');
    assert.match(foreignCall.error.message, /Callback differs from the original tool invocation/);
    const missingChild = await rawEvent(f, attemptId, {...event, status: 'started', session_file: sessionFile});
    assert.ok(missingChild.error, 'a start without a child id must be refused');
    assert.match(missingChild.error.message, /Callback differs from the original tool invocation/);
    const missingSession = await rawEvent(f, attemptId, {...event, status: 'started',
      child_id: 'raw-identity-child', session_file: path.join(f.sessions, 'missing.jsonl')});
    assert.ok(missingSession.error, 'a start with a missing child session must be refused');
    assert.deepEqual([f.stateBytes(), f.retained(), f.listing()],
      [originalState, controlRetained, controlListing]);
  });
});

test('VP-022 stale lock: held publication guard refuses native start without fallback; released start, writer receipt and terminal link exactly', async t => {
  const g = await g1ArmedGate(t);
  assert.equal('contract_profile' in g.read(g.stateRef).execution.project_knowledge, false,
    'native publication is exercised on the unprofiled v6 lane');
  const info = g.claimPayload();
  const before = await g.inspect();
  const claimed = await g.submit('claim', info.payload, `${g.workflow}:s-native-claim`, before.revision);
  assert.notEqual(claimed.response?.isError, true, JSON.stringify(claimed.response));
  const boundary = info.boundary;
  const role = boundary.role;
  const toolCallId = 's-native-call';
  const taskEvent = {toolName: 'task', toolCallId,
    input: {tasks: [{agent: role,
      task: `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${boundary.dispatch_id} ${info.active.sha256}`}]}};
  const verdict = await g.hooks.get('tool_call')(taskEvent, g.ctx);
  assert.notEqual(verdict?.block, true, JSON.stringify(verdict));
  const spawn = await g.hooks.get('before_subagent_spawn')({
    parentToolCallId: toolCallId, itemIndex: 0, agent: role, invocationKind: 'task'
  }, g.ctx);
  assert.equal(spawn, undefined);
  const childSession = path.join(g.sessions, 's-native-child.jsonl');
  const workerSession = path.join(g.sessions, 's-native-worker.jsonl');
  fs.writeFileSync(childSession, '{"type":"session"}\n');
  fs.writeFileSync(workerSession, '{"type":"session"}\n');
  const startedEvent = {parentToolCallId: toolCallId, index: 0, agent: role,
    id: 's-native-child', sessionFile: childSession, status: 'started'};
  const terminalEvent = {...startedEvent, status: 'completed'};
  const holder = holdPublication(path.join(g.root, g.stateRef));
  let released = false;
  t.after(() => { if (!released) holder.kill(); });
  await holder.ready;
  const warnings = [];
  const originalWarn = console.warn;
  console.warn = (...args) => warnings.push(args.join(' '));
  try { await g.events.get('task:subagent:lifecycle')(startedEvent); }
  finally { console.warn = originalWarn; }
  const dir = path.join(g.root, `.agents/orchestration/runtime/${g.workflow}-evidence`);
  const startedRef = path.join(dir, `core-lifecycle-${info.active.sha256}-started.json`);
  const parentMarker = path.join(dir, 'core-parent-live.json');
  assert.equal(fs.existsSync(startedRef), false,
    'held guard must refuse native start without fallback');
  assert.equal(fs.existsSync(parentMarker), false);
  released = true;
  await holder.release();
  await g.events.get('task:subagent:lifecycle')(startedEvent);
  assert.equal(fs.existsSync(startedRef), true);
  assert.equal(fs.existsSync(parentMarker), true);
  const parentAgent = {kind: 'sub', depth: 1, name: role, id: 's-native-child'};
  const envelope = {delegation_id: 'worker1', parent: {id: 's-native-child', role},
    child: {role: 'worker'}, runtime_state_ref: g.stateRef,
    mutation_boundary: {write_intent: 'production', ownership: 'approved_production',
      baseline_required: true, workspace_baseline_ref: boundary.baseline.ref,
      allowed_paths: [boundary.allowed_paths[0]]}};
  assert.equal(coreNestedReason(g.root, parentAgent, childSession, envelope), undefined);
  const childId = 's-native-child.worker1';
  const nested = await reserveCoreWriter(g.root, parentAgent, childSession, envelope,
    childId, 'nested-call', 0);
  assert.ok(path.isAbsolute(nested));
  const workerStarted = {id: childId, parentToolCallId: 'nested-call', index: 0,
    agent: 'worker', sessionFile: workerSession, status: 'started'};
  assert.equal(await releaseCoreWriter(g.root, workerStarted), false);
  const workerCompleted = {...workerStarted, status: 'completed'};
  assert.equal(await releaseCoreWriter(g.root, workerCompleted), true);
  const markerName = fs.readdirSync(dir).find(name =>
    /^core-writer-[a-f0-9]{64}\.json$/.test(name));
  assert.ok(markerName, 'delegated writer reservation marker must exist');
  const markerPath = path.join(dir, markerName);
  assert.ok(fs.existsSync(markerPath), 'writer reservation remains after terminal receipt');
  const markerHash = hash(fs.readFileSync(markerPath));
  const receipt = JSON.parse(fs.readFileSync(
    path.join(dir, `core-writer-terminal-${markerHash}.json`), 'utf8'));
  assert.equal(receipt.status, 'completed');
  assert.equal(receipt.reservation.child_id, childId);
  await g.events.get('task:subagent:lifecycle')(terminalEvent);
  const terminalRef = path.join(dir, `core-lifecycle-${info.active.sha256}-terminal.json`);
  assert.equal(fs.existsSync(terminalRef), true);
  assert.equal(fs.existsSync(parentMarker), false);
  const terminalBytes = fs.readFileSync(terminalRef);
  await g.events.get('task:subagent:lifecycle')(terminalEvent);
  assert.deepEqual(fs.readFileSync(terminalRef), terminalBytes);
});

test('p1-v001: another main session inspects and continues workflow by ID without binding tools or touching unrelated work', async t => {
  const root = tempDir('core-p1-v001-');
  execFileSync('git', ['init', '-q'], { cwd: root });
  fs.mkdirSync(path.join(root, '.git/info'), { recursive: true });
  fs.writeFileSync(path.join(root, '.git/info/exclude'), '.agents/orchestration/runtime/\n');
  fs.mkdirSync(path.join(root, '.agents'), { recursive: true });
  fs.cpSync(path.join(REPO_ROOT, '.agents/scripts'), path.join(root, '.agents/scripts'), {
    recursive: true, filter: source => !source.includes('__pycache__')
  });
  fs.cpSync(path.join(REPO_ROOT, '.agents/orchestration'), path.join(root, '.agents/orchestration'), {
    recursive: true,
    filter: source => path.relative(path.join(REPO_ROOT, '.agents/orchestration'), source)
      .split(path.sep)[0] !== 'runtime'
  });
  const projectKnowledge = path.join(REPO_ROOT, '.agents/project-knowledge.json');
  if (fs.existsSync(projectKnowledge))
    fs.copyFileSync(projectKnowledge, path.join(root, '.agents/project-knowledge.json'));
  const runtimeDir = path.join(root, '.agents/orchestration/runtime');
  fs.mkdirSync(runtimeDir, { recursive: true });
  const model = fs.readFileSync(path.join(REPO_ROOT, '.agents/orchestration/wf_quick_update/state-model.md'), 'utf8');
  const template = JSON.parse(/## Runtime state template[\s\S]*?```json\r?\n([\s\S]*?)\r?\n```/.exec(model)[1]);
  const fresh = id => ({ ...JSON.parse(JSON.stringify(template)), workflow_id: id,
    metadata: { ...template.metadata, updated_at: '2026-12-19T00:00:00Z' } });
  for (const id of ['P1_W', 'P1_X']) {
    fs.mkdirSync(path.join(runtimeDir, `${id}-evidence`), { recursive: true });
    fs.writeFileSync(path.join(runtimeDir, `${id}.json`), JSON.stringify(fresh(id)));
  }
  const sessionRoot = path.join(root, 'sessions');
  fs.mkdirSync(sessionRoot, { recursive: true });
  const mainA = path.join(sessionRoot, 'main-a.jsonl');
  const mainB = path.join(sessionRoot, 'main-b.jsonl');
  fs.writeFileSync(mainA, '{"type":"session"}\n');
  fs.writeFileSync(mainB, '{"type":"session"}\n');
  const runtimeW = path.join(runtimeDir, 'P1_W.json');
  const runtimeX = path.join(runtimeDir, 'P1_X.json');
  const beforeW = fs.readFileSync(runtimeW);
  const beforeX = fs.readFileSync(runtimeX);
  fs.unlinkSync(mainA);
  assert.equal(fs.existsSync(mainA), false, 'main A transcript/session file is absent');
  const zod = (() => {
    const make = () => {
      const node = {};
      for (const name of ['string', 'number', 'boolean', 'array', 'record', 'any', 'unknown',
        'literal', 'enum', 'nativeEnum', 'bigint', 'date', 'null', 'undefined'])
        node[name] = () => make();
      node.object = shape => ({ shape, ...make() });
      node.union = options => ({ options, ...make() });
      node.intersection = options => ({ options, ...make() });
      for (const name of ['regex', 'min', 'max', 'int', 'nonempty', 'optional', 'nullable',
        'default', 'describe', 'refine', 'transform'])
        node[name] = () => node;
      return node;
    };
    return make();
  })();
  const { default: gate } = await import('../../.omp/extensions/advisor-reconciliation-gate.mjs');
  const registered = [], hooks = new Map(), events = new Map();
  gate({ zod, on: (name, callback) => hooks.set(name, callback),
    events: { on: (name, callback) => events.set(name, callback) },
    registerTool: tool => registered.push(tool) });
  const tools = new Map(registered.map(tool => [tool.name, tool]));
  for (const name of ['inspect', 'submit', 'operation'])
    assert.ok(tools.has(name), `required main operation tool '${name}' must be registered`);
  for (const name of ['advisor_checkpoint_bind', 'knowledge_core_bind', 'knowledge_core_release', 'workflow_session_detach'])
    assert.equal(tools.has(name), false, `binding tool '${name}' must not be registered`);
  const ctxB = { cwd: root, agent: { kind: 'main' }, sessionManager: { getSessionFile: () => mainB } };
  t.after(async () => {
    try { await hooks.get('session_shutdown')?.({}, ctxB); }
    finally { fs.rmSync(root, { recursive: true, force: true }); }
  });
  const value = result => result?.details ?? JSON.parse(result?.content?.find(part => part?.type === 'text')?.text);
  const inspected = await tools.get('inspect').execute('p1-v001-inspect', { workflow_id: 'P1_W' },
    undefined, () => {}, ctxB);
  assert.notEqual(inspected?.isError, true, JSON.stringify(inspected));
  const view = value(inspected);
  assert.equal(view.workflow_id, 'P1_W');
  assert.equal(view.revision, hash(beforeW));
  const operationId = 'P1_W:continuation-1';
  const submitted = await tools.get('submit').execute('p1-v001-submit', {
    workflow_id: 'P1_W', expected_revision: view.revision, operation_id: operationId,
    action: 'bootstrap-publish', payload: {}
  }, undefined, () => {}, ctxB);
  assert.notEqual(submitted?.isError, true, JSON.stringify(submitted));
  const outcome = value(submitted);
  assert.equal(outcome.status, 'committed');
  assert.equal(outcome.operation_id, operationId);
  assert.notEqual(outcome.revision, view.revision);
  const afterW = fs.readFileSync(runtimeW);
  assert.equal(hash(afterW), outcome.revision);
  assert.notEqual(Buffer.compare(afterW, beforeW), 0);
  assert.deepEqual(fs.readFileSync(runtimeX), beforeX);
  const reopened = value(await tools.get('inspect').execute('p1-v001-reopen', { workflow_id: 'P1_W' },
    undefined, () => {}, ctxB));
  assert.equal(reopened.revision, outcome.revision);
  const lookup = value(await tools.get('operation').execute('p1-v001-lookup',
    { operation_id: operationId }, undefined, () => {}, ctxB));
  assert.equal(lookup.status, 'committed');
  assert.equal(lookup.revision, outcome.revision);
  assert.deepEqual(lookup.result, outcome.result);
  const replay = value(await tools.get('submit').execute('p1-v001-replay', {
    workflow_id: 'P1_W', expected_revision: view.revision, operation_id: operationId,
    action: 'bootstrap-publish', payload: {}
  }, undefined, () => {}, ctxB));
  assert.equal(replay.revision, outcome.revision);
  assert.deepEqual(replay.result, outcome.result);
  assert.deepEqual(fs.readFileSync(runtimeW), afterW);
});

test('p1-v002: wrong role, out-of-scope write and undeclared writer are denied with a remedy', async t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  const originalTask = f.event.input.tasks[0].task;
  const wrongRole = guard.before({
    ...f.event, toolCallId: 'p1-v002-role',
    input: { tasks: [{ agent: 'tester', task: originalTask }] }
  }, f.ctx);
  assert.equal(wrongRole?.block, true);
  assert.match(wrongRole.reason, /role|phase|approv|scope|attempt|inspect|correct|amend/i);
  // `before` only snapshots the batch; the undeclared writer is refused at its first spawn.
  const unmarked = guard.before({
    toolName: 'task', toolCallId: 'p1-v002-unmarked',
    input: { tasks: [{ agent: 'implementer', task: 'edit src/a.py' }] }
  }, f.ctx);
  assert.equal(unmarked?.block, undefined, 'before must not block an undeclared batch');
  const unmarkedSpawn = await guard.spawn({ parentToolCallId: 'p1-v002-unmarked', itemIndex: 0,
    agent: 'implementer', invocationKind: 'task' }, f.ctx);
  assert.equal(unmarkedSpawn?.block, true, 'undeclared writer must be refused at spawn');
  assert.match(unmarkedSpawn.reason, /missing TARGETS: line/);
  const child = { ...f.ctx, agent: { kind: 'sub', name: 'implementer', id: 'attempt-p1-v002' } };
  const outside = guard.guardWrite({ toolName: 'edit', input: { path: path.join(f.root, 'src/b.py') } }, child);
  assert.equal(outside?.block, true, 'edit outside approved allowed_paths must be refused');
  assert.match(outside.reason, /scope|path|approv|allowed|attempt|inspect|amend/i);
  const alias = guard.guardWrite({
    toolName: 'edit',
    input: { path: 'src/../.agents/orchestration/runtime/wf-test.json' }
  }, f.ctx);
  assert.equal(alias?.block, true, 'alias escape into runtime must be refused');
});

test('p1-v002: non-main host bridge entrypoints and knowledge_operations imports are denied with a remedy', t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  const child = { ...f.ctx, agent: { kind: 'sub', name: 'implementer', id: 'attempt-host-bridge' } };
  const deniedCommands = [
    'python .agents/scripts/knowledge_runtime.py --host-server',
    'python .agents/scripts/knowledge_runtime.py --host-operation inspect',
    'python .agents/scripts/knowledge_runtime.py --host-operation=inspect',
    "python -c 'import knowledge_operations'",
    'python -c "from knowledge_operations import main"',
    'python -c "__import__(\'knowledge_operations\')"',
    'python -m tester_stage open --workflow-id wf-test',
    'python .agents/scripts/tester_stage.py close --workflow-id wf-test',
    'python -m tester_stage abandon --workflow-id wf-test',
    'python .agents/scripts/knowledge_operations.py --root .',
    'python .agents/scripts/knowledge_snapshot.py',
    'python .agents/scripts/knowledge_transition.py',
    'python .agents/scripts/knowledge_activation.py',
    'python .agents/scripts/knowledge_worktree.py',
    'python .agents/scripts/runtime_state_publication.py',
    'python -m knowledge_operations',
    'python -m knowledge_runtime --host-server',
    "PYTHONPATH=. python -c 'import knowledge_snapshot'",
    'python -c "import tester_stage"',
    "bash -c 'python .agents/scripts/knowledge_runtime.py --host-server'",
    "python - <<'EOF'\nimport knowledge_operations\nEOF",
  ];
  for (const command of deniedCommands) {
    const verdict = guard.guardWrite({ toolName: 'bash', input: { command } }, child);
    assert.equal(verdict?.block, true, command + ' must be denied');
    assert.match(verdict.reason, /main|request approval|amend scope|correct role|inspect unresolved|remedy/i,
      'denial must name a remedy: ' + verdict.reason);
  }
  for (const tool of ['create_workflow', 'put_evidence', 'inspect', 'submit', 'operation',
    'tester_stage', 'tester-stage', 'native_event', 'delegated_writer']) {
    const verdict = guard.guardWrite({ toolName: tool, input: { workflow_id: 'wf-test' } }, child);
    assert.equal(verdict?.block, true, tool + ' host bridge must be denied');
    assert.match(verdict.reason, /main host operation|child bridge access/);
  }
  const patch = '*** Begin Patch\n*** Update File: .agents/scripts/knowledge_operations.py\n@@\n'
    + "+text = 'python .agents/scripts/knowledge_runtime.py --host-server'\n"
    + '+import knowledge_operations\n*** End Patch';
  assert.equal(bridgeDenied('edit', { path: '.agents/scripts/knowledge_operations.py', input: patch }), false,
    'an authorized source patch containing host text is not a bridge invocation');
  assert.equal(bridgeDenied('write', { path: 'docs/operations.md',
    content: 'python .agents/scripts/knowledge_runtime.py --host-server\nimport knowledge_operations' }), false,
    'documentation mentioning host text is not a bridge invocation');
  assert.equal(bridgeDenied('read', { path: '.agents/scripts/knowledge_operations.py',
    query: '--host-server import knowledge_operations' }), false);
  assert.equal(bridgeDenied('grep', { pattern: 'from knowledge_operations import', path: '.agents/scripts' }), false);
  for (const command of [
    'git diff -- .agents/scripts/knowledge_operations.py',
    'git commit -m "import knowledge_operations; --host-server"',
    'rg "from knowledge_operations import" docs .agents/scripts',
    'echo "python .agents/scripts/knowledge_runtime.py --host-server"',
    'python .agents/scripts/knowledge_runtime.py --help',
    'python .agents/scripts/tester_stage.py summary --workflow-id wf-test',
    "python -c 'print(\"import knowledge_operations\")'",
    "python -c '# import knowledge_operations\nprint(1)'",
  ]) {
    assert.equal(bridgeDenied('bash', { command }), false, command + ' is documentation or read-only inspection');
  }
});

test('p1-v004: unknown callbacks and substituted attempts cannot fabricate terminal acceptance', t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  const directory = path.join(f.root, '.agents', 'orchestration', 'runtime', f.workflow + '-evidence');
  fs.mkdirSync(directory, { recursive: true });
  const terminal = path.join(directory, 'core-lifecycle-' + f.boundary.sha256 + '-terminal.json');
  const original = Buffer.from(JSON.stringify({
    contract: 'knowledge-core-native-terminal/v1', child_id: 'actual-child',
    session_sha256: 'a'.repeat(64), status: 'completed'
  }) + '\n');
  fs.writeFileSync(terminal, original);
  const child = path.join(f.root, 'foreign-child.jsonl');
  fs.writeFileSync(child, '{}\n');
  guard.lifecycle({
    parentToolCallId: 'unknown', index: 0, agent: 'implementer',
    id: 'foreign-child', sessionFile: child, status: 'completed'
  });
  assert.deepEqual(fs.readFileSync(terminal), original,
    'an unknown callback must not rewrite retained terminal evidence');
  assert.equal(fs.readdirSync(directory).filter(name => name.endsWith('-terminal.json')).length, 1);
});

test('VP-022 pilot retired: the registered gate exposes no native pilot arm tool and keeps the generic host operations', async t => {
  const g = await g1ArmedGate(t);
  assert.equal(g.tools.has('knowledge_dispatch_arm'), false,
    'the native pilot arm tool must not be registered in v6');
  for (const name of ['inspect', 'submit', 'operation']) {
    assert.ok(g.tools.has(name), name + ' remains a registered host operation');
  }
});

test('p1-v004: a substituted parent marker survives the terminal callback unchanged and writes no terminal record', async t => {
  const g = await g1ClaimedGate(t);
  const {info} = g;
  const boundary = info.boundary;
  const role = boundary.role;
  assert.equal(role, 'implementer');
  const toolCallId = 'p1-v004-marker-call';
  const taskEvent = {toolName: 'task', toolCallId, input: {tasks: [{agent: role,
    task: `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${boundary.dispatch_id} ${info.active.sha256}`}]}};
  assert.notEqual((await g.hooks.get('tool_call')(taskEvent, g.ctx))?.block, true);
  assert.equal(await g.hooks.get('before_subagent_spawn')({
    parentToolCallId: toolCallId, itemIndex: 0, agent: role, invocationKind: 'task'
  }, g.ctx), undefined);
  const childSession = path.join(g.sessions, 'p1-v004-marker-child.jsonl');
  fs.writeFileSync(childSession, '{"type":"session"}\n');
  const started = {parentToolCallId: toolCallId, index: 0, agent: role,
    id: 'p1-v004-marker-child', sessionFile: childSession, status: 'started'};
  await g.events.get('task:subagent:lifecycle')(started);
  const dir = path.join(g.root, `.agents/orchestration/runtime/${g.workflow}-evidence`);
  const markerPath = path.join(dir, 'core-parent-live.json');
  const terminalRef = path.join(dir, `core-lifecycle-${info.active.sha256}-terminal.json`);
  assert.equal(fs.existsSync(markerPath), true, 'a started implementer parent retains its marker');
  const genuine = JSON.parse(fs.readFileSync(markerPath, 'utf8'));
  const genuineBytes = fs.readFileSync(markerPath);
  const variants = {
    attempt_id: {attempt_id: 'e'.repeat(64)},
    call_id: {call_id: 'foreign-call'},
    id: {id: 'foreign-child'},
    session_sha256: {session_sha256: 'd'.repeat(64)},
    'claim cleared': {claim: null},
    workflow_id: {workflow_id: 'wf-foreign'},
    'contract v2': {contract: 'knowledge-core-parent/v2'},
    state: {state: genuine.state === 'TESTING' ? 'PLANNING' : 'TESTING'},
    entry: {entry: 'e'.repeat(64)},
    'entry null': {entry: null},
    'extra field': {extra: 1},
    'legacy owner field': {owner: 'e'.repeat(64)},
  };
  for (const other of ['code_reviewer', 'tester', 'planner']) variants['role ' + other] = {role: other};
  const warnings = [];
  const originalWarn = console.warn;
  console.warn = (...args) => warnings.push(args.join(' '));
  try {
    const stateBytes = fs.readFileSync(path.join(g.root, g.stateRef));
    for (const [label, change] of Object.entries(variants)) {
      fs.writeFileSync(markerPath, JSON.stringify({...genuine, ...change}) + '\n');
      const substituted = fs.readFileSync(markerPath);
      assert.notDeepEqual(substituted, genuineBytes, label);
      const listing = fs.readdirSync(dir).sort();
      const warned = warnings.length;
      await g.events.get('task:subagent:lifecycle')({...started, status: 'completed'});
      assert.ok(warnings.slice(warned).some(text => /Retained parent differs from this invocation/.test(text)),
        `${label}: the refusal names the retained parent mismatch: ${warnings.slice(warned)}`);
      assert.equal(fs.existsSync(terminalRef), false, `${label}: substituted marker must not yield a terminal record`);
      assert.deepEqual(fs.readFileSync(markerPath), substituted, `${label}: substituted marker bytes survive`);
      assert.deepEqual(fs.readdirSync(dir).sort(), listing, `${label}: no evidence is added or removed`);
      assert.deepEqual(fs.readFileSync(path.join(g.root, g.stateRef)), stateBytes, `${label}: business state is unchanged`);
    }
    // Control: restoring the genuine marker lets the terminal callback publish and remove it.
    fs.writeFileSync(markerPath, genuineBytes);
    const warned = warnings.length;
    await g.events.get('task:subagent:lifecycle')({...started, status: 'completed'});
    assert.deepEqual(warnings.slice(warned).filter(text => /Native lifecycle unresolved/.test(text)), []);
    assert.equal(JSON.parse(fs.readFileSync(terminalRef, 'utf8')).status, 'completed');
    assert.equal(fs.existsSync(markerPath), false);
  } finally {
    console.warn = originalWarn;
  }
});

test('p1-v007: core guard exposes attempt lifecycle without session bind, release or detach authority', t => {
  const guard = createCoreTaskGuard();
  for (const name of ['before', 'guardWrite', 'lifecycle']) {
    assert.equal(typeof guard[name], 'function', `${name} remains available`);
  }
  assert.equal(guard.bind, undefined, 'session bind must be removed from the core guard');
  assert.equal(guard.release, undefined, 'session release must be removed from the core guard');
  assert.equal(guard.detachProof, undefined, 'session detach proof must be removed from the core guard');
});

test('p1-v011: completion audit retains terminal checks without session release authority', async t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  assert.equal(guard.release, undefined, 'session release must not be a completion prerequisite');
  f.state.current_state = 'CANCELLED';
  f.state.status = 'cancelled';
  delete f.state.execution.project_knowledge.outstanding_boundary;
  f.put(f.stateRef, f.state);
  const verdict = guard.before({
    toolName: 'task', toolCallId: 'p1-v011',
    input: { tasks: [{ agent: 'implementer', task: 'ordinary work' }] }
  }, f.ctx);
  assert.equal(verdict?.block, undefined, 'before only snapshots the batch');
  const spawned = await guard.spawn({ parentToolCallId: 'p1-v011', itemIndex: 0,
    agent: 'implementer', invocationKind: 'task' }, f.ctx);
  assert.equal(spawned?.block, true, 'undeclared dispatch must not pass through a completed boundary');
  assert.match(spawned.reason, /missing TARGETS: line/);
});

test('wrong role in TESTING is diagnosed before tester-open precondition', async t => {
  const g = await g1ClaimedGate(t, testingArmedSource(t));
  assert.equal(g.info.boundary.role, 'tester');
  assert.equal(g.read(g.stateRef).current_state, 'TESTING');
  const marker = `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${g.info.boundary.dispatch_id} ${g.info.active.sha256}`;
  const wrongRole = 'implementer';
  const event = {toolName: 'task', toolCallId: 'wrong-role-testing',
    input: {tasks: [{agent: wrongRole, task: marker}]}};
  const verdict = await g.hooks.get('tool_call')(event, g.ctx);
  assert.equal(verdict?.block, true, 'wrong role with a valid claim must be refused');
  assert.match(verdict.reason, /role|wrong/i);
  const valid = {...event, toolCallId: 'correct-role-testing',
    input: {tasks: [{agent: g.info.boundary.role, task: marker}]}};
  assert.equal((await g.hooks.get('tool_call')(valid, g.ctx))?.block, undefined,
    'the unchanged correct dispatch must succeed after reserving the claim');
  assert.equal(await g.hooks.get('before_subagent_spawn')({parentToolCallId: valid.toolCallId,
    itemIndex: 0, agent: g.info.boundary.role, invocationKind: 'task'}, g.ctx), undefined);
});

test('missing marker, wrong role or mixed task fail closed for the bound workflow', async t => {
  const g = await g1ClaimedGate(t);
  const info = g.info;
  const marker = `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${info.boundary.dispatch_id} ${info.active.sha256}`;
  const unmarked = await g.hooks.get('tool_call')({toolName: 'task', toolCallId: 'unmarked',
    input: {tasks: [{agent: info.boundary.role, task: 'ordinary work'}]}}, g.ctx);
  assert.equal(unmarked?.block, undefined, 'before only snapshots an unmarked batch');
  const unmarkedSpawn = await g.hooks.get('before_subagent_spawn')({parentToolCallId: 'unmarked',
    itemIndex: 0, agent: info.boundary.role, invocationKind: 'task'}, g.ctx);
  assert.equal(unmarkedSpawn?.block, true, 'unmarked writer must be refused at spawn with a valid claim');
  assert.match(unmarkedSpawn.reason, /missing TARGETS: line/);
  const wrongRole = info.boundary.role === 'implementer' ? 'tester' : 'implementer';
  const wrong = await g.hooks.get('tool_call')({toolName: 'task', toolCallId: 'wrong-role',
    input: {tasks: [{agent: wrongRole, task: marker}]}}, g.ctx);
  assert.equal(wrong?.block, true, 'wrong role must fail with a valid claim');
  const mixed = await g.hooks.get('tool_call')({toolName: 'task', toolCallId: 'mixed',
    input: {tasks: [{agent: info.boundary.role, task: marker},
      {agent: info.boundary.role, task: marker}]}}, g.ctx);
  assert.equal(mixed?.block, true, 'mixed/duplicate tasks must fail closed');
  const valid = await g.hooks.get('tool_call')({toolName: 'task', toolCallId: 'valid-marker',
    input: {tasks: [{agent: info.boundary.role, task: marker}]}}, g.ctx);
  assert.equal(valid?.block, undefined, 'valid reservation dispatch must succeed');
});

test('missing arm and marker cannot bypass bound candidate; wrong marker digest is refused', async t => {
  const g = await g1ClaimedGate(t);
  const info = g.info;
  const wrong = await g.hooks.get('tool_call')({toolName: 'task', toolCallId: 'wrong-digest',
    input: {tasks: [{agent: info.boundary.role,
      task: `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${info.boundary.dispatch_id} ${'0'.repeat(64)}`}]}}, g.ctx);
  assert.equal(wrong?.block, true, 'wrong marker digest must be refused despite a valid claim');
  assert.match(wrong.reason, /marker|digest|boundary|match/i);
  const valid = await g.hooks.get('tool_call')({toolName: 'task', toolCallId: 'correct-digest',
    input: {tasks: [{agent: info.boundary.role,
      task: `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${info.boundary.dispatch_id} ${info.active.sha256}`}]}}, g.ctx);
  assert.equal(valid?.block, undefined, 'unchanged correct marker dispatch must succeed');
});

test('claim publication failure remains blocked', async t => {
  const g = await g1ArmedGate(t);
  const info = g.claimPayload();
  const view = await g.inspect();
  const holder = holdPublication(path.join(g.root, g.stateRef));
  let released = false;
  t.after(() => { if (!released) holder.kill(); });
  await holder.ready;
  let result;
  try {
    result = await g.tools.get('submit').execute('held-claim', {
      workflow_id: g.workflow, expected_revision: view.revision,
      operation_id: `${g.workflow}:held-claim`, action: 'claim', payload: info.payload
    }, undefined, () => {}, g.ctx);
  } finally {
    released = true;
    await holder.release();
  }
  assert.equal(result?.isError, true, 'claim must not commit while publication guard is held');
  const after = await g.inspect();
  assert.deepEqual(after.attempts, []);
  assert.equal(after.revision, view.revision);
});

test('core task consumes one claim independent of advisor ledger', async t => {
  const g = await g1ArmedGate(t);
  const info = g.claimPayload();
  const view = await g.inspect();
  const operationId = `${g.workflow}:single-claim`;
  const first = await g.submit('claim', info.payload, operationId, view.revision);
  assert.notEqual(first.response?.isError, true, JSON.stringify(first.response));
  assert.equal(first.value.result.outcome, 'claimed');
  const replay = await g.submit('claim', info.payload, operationId, view.revision);
  assert.notEqual(replay.response?.isError, true, JSON.stringify(replay.response));
  assert.deepEqual(replay.value.result, first.value.result);
  const after = await g.inspect();
  assert.equal(after.attempts.length, 1);
});

test('F04 bound runtime artifacts require exact claimed dispatch allocation', async t => {
  const g = await g1ArmedGate(t);
  const runtimeArtifact = `.agents/orchestration/runtime/${g.workflow}-evidence/unallocated-write.md`;
  const direct = await g.hooks.get('tool_call')({toolName: 'write', input: {path: runtimeArtifact}}, g.ctx);
  assert.equal(direct?.block, true, 'runtime artifact write outside exact claimed allocation must be refused');
  assert.match(direct.reason, /role|scope|allocation|runtime|approved/i);
});

test('VP-022 mismatched identity: conflicting lifecycle events preserve native records', async t => {
  const g = await g1ArmedGate(t);
  const info = g.claimPayload();
  const view = await g.inspect();
  const claimed = await g.submit('claim', info.payload, `${g.workflow}:vp030-claim`, view.revision);
  assert.notEqual(claimed.response?.isError, true, JSON.stringify(claimed.response));
  const boundary = info.boundary;
  const toolCallId = 'vp030-call';
  const taskEvent = {toolName: 'task', toolCallId, input: {tasks: [{agent: boundary.role,
    task: `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${boundary.dispatch_id} ${info.active.sha256}`}]}};
  assert.notEqual((await g.hooks.get('tool_call')(taskEvent, g.ctx))?.block, true);
  assert.equal(await g.hooks.get('before_subagent_spawn')({
    parentToolCallId: toolCallId, itemIndex: 0, agent: boundary.role, invocationKind: 'task'
  }, g.ctx), undefined);
  const dir = path.join(g.root, `.agents/orchestration/runtime/${g.workflow}-evidence`);
  const startedRef = path.join(dir, `core-lifecycle-${info.active.sha256}-started.json`);
  const terminalRef = path.join(dir, `core-lifecycle-${info.active.sha256}-terminal.json`);
  const childSession = path.join(g.sessions, 'vp030-child.jsonl');
  fs.writeFileSync(childSession, '{"type":"session"}\n');
  const started = {parentToolCallId: toolCallId, index: 0, agent: boundary.role,
    id: 'vp030-child', sessionFile: childSession, status: 'started'};
  await g.events.get('task:subagent:lifecycle')(started);
  const startedBytes = fs.readFileSync(startedRef);
  await g.events.get('task:subagent:lifecycle')({...started, status: 'completed'});
  const terminalBytes = fs.readFileSync(terminalRef);
  const warnings = [];
  const originalWarn = console.warn;
  console.warn = (...args) => warnings.push(args.join(' '));
  try {
    await g.events.get('task:subagent:lifecycle')({...started, id: 'foreign-child', status: 'completed'});
    await g.events.get('task:subagent:lifecycle')({...started, status: 'started'});
  } finally {
    console.warn = originalWarn;
  }
  assert.deepEqual(fs.readFileSync(terminalRef), terminalBytes,
    'conflicting lifecycle event must preserve terminal evidence');
  assert.deepEqual(fs.readFileSync(startedRef), startedBytes,
    'start after terminal must not rewrite original start evidence');
});

test('VP-022 nested: native started parent permits scoped nested delegation and records a delegated-writer receipt', async t => {
  const g = await g1ClaimedGate(t);
  const {info} = g;
  const boundary = info.boundary;
  assert.equal(boundary.role, 'implementer');
  const toolCallId = 'delegated-parent-call';
  const marker = `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${boundary.dispatch_id} ${info.active.sha256}`;
  const taskEvent = {toolName: 'task', toolCallId,
    input: {tasks: [{agent: 'implementer', task: marker}]}};
  assert.notEqual((await g.hooks.get('tool_call')(taskEvent, g.ctx))?.block, true);
  assert.equal(await g.hooks.get('before_subagent_spawn')({
    parentToolCallId: toolCallId, itemIndex: 0, agent: 'implementer', invocationKind: 'task'
  }, g.ctx), undefined);
  const parentSession = path.join(g.sessions, 'delegated-parent.jsonl');
  const workerSession = path.join(g.sessions, 'delegated-worker.jsonl');
  fs.writeFileSync(parentSession, '{"type":"session"}\n');
  fs.writeFileSync(workerSession, '{"type":"session"}\n');
  const parentId = 'delegated-parent';
  const startedParent = {parentToolCallId: toolCallId, index: 0, agent: 'implementer',
    id: parentId, sessionFile: parentSession, status: 'started'};
  await g.events.get('task:subagent:lifecycle')(startedParent);
  const dir = path.join(g.root, `.agents/orchestration/runtime/${g.workflow}-evidence`);
  assert.equal(fs.existsSync(path.join(dir, 'core-parent-live.json')), true);
  const parentAgent = {kind: 'sub', depth: 1, name: 'implementer', id: parentId};
  const allowed = [boundary.allowed_paths[0]];
  const envelope = {delegation_id: 'worker1', parent: {id: parentId, role: 'implementer'},
    child: {role: 'worker'}, runtime_state_ref: g.stateRef,
    mutation_boundary: {write_intent: 'production', ownership: 'approved_production',
      baseline_required: true, workspace_baseline_ref: boundary.baseline.ref,
      allowed_paths: allowed}};
  assert.equal(coreNestedReason(g.root, parentAgent, parentSession, envelope), undefined);
  const outOfScope = {...envelope, delegation_id: 'worker2',
    mutation_boundary: {...envelope.mutation_boundary,
      allowed_paths: ['.agents/not-parent-allowed.json']}};
  assert.match(coreNestedReason(g.root, parentAgent, parentSession, outOfScope) ?? '',
    /scope|path|allowed|parent/i);
  const childId = `${parentId}.worker1`;
  const nested = await reserveCoreWriter(g.root, parentAgent, parentSession, envelope,
    childId, 'nested-call', 0);
  assert.ok(path.isAbsolute(nested));
  assert.notEqual(nested, g.root);
  const nestedFile = path.join(nested, allowed[0]);
  fs.mkdirSync(path.dirname(nestedFile), {recursive: true});
  fs.writeFileSync(nestedFile, 'delegated write\n');
  assert.equal(fs.readFileSync(nestedFile, 'utf8'), 'delegated write\n');
  const workerStarted = {id: childId, parentToolCallId: 'nested-call', index: 0,
    agent: 'worker', sessionFile: workerSession, status: 'started'};
  assert.equal(await releaseCoreWriter(g.root, workerStarted), false);
  assert.equal(await releaseCoreWriter(g.root, {...workerStarted, status: 'completed'}), true);
  const markerName = fs.readdirSync(dir).find(name => /^core-writer-[a-f0-9]{64}\.json$/.test(name));
  assert.ok(markerName, 'delegated writer reservation marker must exist');
  const markerHash = hash(fs.readFileSync(path.join(dir, markerName)));
  const receipt = JSON.parse(fs.readFileSync(
    path.join(dir, `core-writer-terminal-${markerHash}.json`), 'utf8'));
  assert.equal(receipt.status, 'completed');
  assert.equal(receipt.reservation.child_id, childId);
  assert.equal(receipt.handback.disposition, 'integrated');
  assert.equal(fs.existsSync(path.join(dir, 'core-delegated-writer-live.json')), false,
    'completed receipt releases the live delegated-writer marker');
});

test('VP-022 nested: ordinary implementer nested task and spawn remain admitted for none and support artifacts', async t => {
  const g = await g1ClaimedGate(t);
  const boundary = g.info.boundary;
  assert.equal(boundary.role, 'implementer');
  const toolCallId = 'ordinary-nested-parent-call';
  const marker = `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${boundary.dispatch_id} ${g.info.active.sha256}`;
  const taskEvent = {toolName: 'task', toolCallId,
    input: {tasks: [{agent: 'implementer', task: marker}]}};
  assert.notEqual((await g.hooks.get('tool_call')(taskEvent, g.ctx))?.block, true);
  assert.equal(await g.hooks.get('before_subagent_spawn')({
    parentToolCallId: toolCallId, itemIndex: 0, agent: 'implementer', invocationKind: 'task'
  }, g.ctx), undefined);
  const parentSession = path.join(g.sessions, 'ordinary-parent.jsonl');
  fs.writeFileSync(parentSession, '{"type":"session"}\n');
  const parentId = 'ordinary-parent';
  await g.events.get('task:subagent:lifecycle')({parentToolCallId: toolCallId, index: 0,
    agent: 'implementer', id: parentId, sessionFile: parentSession, status: 'started'});
  const parentAgent = {kind: 'sub', depth: 1, name: 'implementer', id: parentId};
  const parentCtx = {cwd: g.root, agent: parentAgent,
    sessionManager: {getSessionFile: () => parentSession}};
  const nestedControl = (name, intent) => {
    const mutation = intent === 'none'
      ? {ownership: 'workspace_write', write_intent: 'none', baseline_required: false, allowed_paths: []}
      : {ownership: 'workspace_write', write_intent: 'support_artifacts', baseline_required: true,
         workspace_baseline_ref: g.stateRef,
         allowed_paths: ['.agents/orchestration/runtime/nested-support/' + name]};
    const envelope = {protocol: 'nested-delegation/v1', delegation_id: name,
      parent: {id: parentId, role: 'implementer'}, child: {role: 'explorer'},
      source: {kind: 'request', reference: 'ordinary nested control'},
      context: {repository_root: g.root, requirements: ['bounded repository inspection'],
        artifact_refs: [g.stateRef]},
      mutation_boundary: mutation, handoff: {context_preflight: true, evidence_refs: true}};
    return {envelope, item: {name, agent: 'explorer',
      solutionSpace: 'Bounded repository inspection and exact evidence',
      task: ['Assignment', 'References', 'Scope and constraints', 'Completion and verification', 'Handoff',
        ENVELOPE_BEGIN, JSON.stringify(envelope), ENVELOPE_END].join('\n')}};
  };
  for (const intent of ['none', 'support_artifacts']) {
    const name = 'control-' + intent.replace('_', '-');
    const {envelope, item} = nestedControl(name, intent);
    assert.equal(coreNestedReason(g.root, parentAgent, parentSession, envelope), undefined,
      intent + ' must remain allowed for an ordinary implementer');
    const callId = 'ordinary-nested-' + intent;
    const ng = nestedGuardHarness();
    assert.equal(ng.toolCall({toolName: 'task', toolCallId: callId,
      input: {context: 'shared ordinary context', tasks: [item]}}, parentCtx), undefined,
      intent + ' nested task must pass for an ordinary implementer');
    assert.equal(await ng.beforeSpawn({agent: 'explorer', invocationKind: 'task',
      spawnKey: nestedChildId(parentId, name), parentToolCallId: callId, itemIndex: 0}, parentCtx), undefined,
      intent + ' nested spawn must pass for an ordinary implementer');
    // A composed gate authorizes and allocates too, so it exercises its own name and support path.
    const gateName = name + '-gate';
    assert.equal(await g.hooks.get('tool_call')({toolName: 'task', toolCallId: 'gate-' + intent,
      input: {context: 'shared ordinary context', tasks: [nestedControl(gateName, intent).item]}}, parentCtx), undefined,
      intent + ' core task hook must admit an ordinary implementer');
    assert.equal(await g.hooks.get('before_subagent_spawn')({parentToolCallId: 'gate-' + intent,
      itemIndex: 0, agent: 'explorer', invocationKind: 'task',
      spawnKey: nestedChildId(parentId, gateName)}, parentCtx), undefined,
      intent + ' core spawn hook must admit an ordinary implementer');
  }
});

for (const stage of ['PRE_IMPLEMENT_TESTING', 'TESTING']) {
  test(`VP-022 tester allocation ${stage}: ordinary native lifecycle grants only its phase allocation`, async t => {
    const g = await g1ClaimedGate(t, testingArmedSource(t, stage));
    const boundary = g.info.boundary;
    assert.equal(boundary.role, 'tester');
    const marker = `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${boundary.dispatch_id} ${g.info.active.sha256}`;
    const toolCallId = `tester-${stage}`;
    assert.notEqual((await g.hooks.get('tool_call')({toolName: 'task', toolCallId,
      input: {tasks: [{agent: 'tester', task: marker}]}}, g.ctx))?.block, true);
    assert.equal(await g.hooks.get('before_subagent_spawn')({
      parentToolCallId: toolCallId, itemIndex: 0, agent: 'tester', invocationKind: 'task'
    }, g.ctx), undefined);
    const childSession = path.join(g.sessions, `tester-${stage}.jsonl`);
    fs.writeFileSync(childSession, '{"type":"session"}\n');
    const started = {parentToolCallId: toolCallId, index: 0, agent: 'tester',
      id: `tester-${stage}`, sessionFile: childSession, status: 'started'};
    await g.events.get('task:subagent:lifecycle')(started);
    const childCtx = {...g.ctx, agent: {kind: 'sub', depth: 1, id: started.id, name: 'tester'},
      sessionManager: {getSessionFile: () => childSession}};
    const allowed = boundary.allowed_paths[0];
    assert.equal((await g.hooks.get('tool_call')({toolName: 'write',
      input: {path: allowed}}, childCtx))?.block, undefined, 'allocated tester write must succeed');
    const forbidden = await g.hooks.get('tool_call')({toolName: 'edit',
      input: {path: 'src/forbidden.py'}}, childCtx);
    assert.equal(forbidden?.block, true, 'tester write outside phase allocation must be refused');
    assert.match(forbidden.reason, /scope|path|allocation|writer|role/i);
    const bash = await g.hooks.get('tool_call')({toolName: 'bash',
      input: {command: 'echo forbidden'}}, childCtx);
    assert.equal(bash?.block, true);
    const nestedEnvelope = {delegation_id: 'worker1', parent: {id: started.id, role: 'tester'},
      child: {role: 'worker'}, runtime_state_ref: g.stateRef,
      mutation_boundary: {write_intent: 'production', ownership: 'approved_production',
        baseline_required: true, workspace_baseline_ref: boundary.baseline.ref,
        allowed_paths: [boundary.allowed_paths[0]]}};
    const nestedReason = coreNestedReason(g.root, {kind: 'sub', depth: 1, name: 'tester',
      id: started.id}, childSession, nestedEnvelope);
    assert.ok(nestedReason, 'tester cannot delegate nested work');
    assert.match(nestedReason, /scope|implementer|delegated|role|writer|parent/i);
  });
}

test('VP-022 tester allocation: a tester start creates no parent marker and a fabricated marker refuses terminal cleanup unchanged', async t => {
  const g = await g1ClaimedGate(t, testingArmedSource(t, 'TESTING'));
  const {info} = g;
  const boundary = info.boundary;
  assert.equal(boundary.role, 'tester');
  const toolCallId = 'tester-marker-call';
  const taskEvent = {toolName: 'task', toolCallId, input: {tasks: [{agent: 'tester',
    task: `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${boundary.dispatch_id} ${info.active.sha256}`}]}};
  assert.notEqual((await g.hooks.get('tool_call')(taskEvent, g.ctx))?.block, true);
  assert.equal(await g.hooks.get('before_subagent_spawn')({
    parentToolCallId: toolCallId, itemIndex: 0, agent: 'tester', invocationKind: 'task'
  }, g.ctx), undefined);
  const childSession = path.join(g.sessions, 'tester-marker-child.jsonl');
  fs.writeFileSync(childSession, '{"type":"session"}\n');
  const started = {parentToolCallId: toolCallId, index: 0, agent: 'tester',
    id: 'tester-marker-child', sessionFile: childSession, status: 'started'};
  const dir = path.join(g.root, `.agents/orchestration/runtime/${g.workflow}-evidence`);
  const markerPath = path.join(dir, 'core-parent-live.json');
  const terminalRef = path.join(dir, `core-lifecycle-${info.active.sha256}-terminal.json`);
  const warnings = [];
  const originalWarn = console.warn;
  console.warn = (...args) => warnings.push(args.join(' '));
  try {
    await g.events.get('task:subagent:lifecycle')(started);
    assert.deepEqual(warnings, [], 'tester start publishes without refusal');
    assert.equal(fs.existsSync(path.join(dir, `core-lifecycle-${info.active.sha256}-started.json`)), true);
    assert.equal(fs.existsSync(markerPath), false, 'a tester start never creates a parent marker');
    const fabricated = {contract: 'knowledge-core-parent/v1', workflow_id: g.workflow,
      attempt_id: boundary.attempt_id, state: boundary.state, role: 'tester',
      entry: entryOf(g.read(g.stateRef)), claim: info.payload.claim, boundary: info.active,
      id: started.id, session_sha256: digestOf(childSession), call_id: toolCallId};
    const stateBytes = fs.readFileSync(path.join(g.root, g.stateRef));
    for (const [label, value] of Object.entries({tester: fabricated,
      implementer: {...fabricated, role: 'implementer'},
      'code reviewer': {...fabricated, role: 'code_reviewer'}})) {
      fs.writeFileSync(markerPath, JSON.stringify(value) + '\n');
      const bytes = fs.readFileSync(markerPath);
      const listing = fs.readdirSync(dir).sort();
      const warned = warnings.length;
      await g.events.get('task:subagent:lifecycle')({...started, status: 'completed'});
      assert.ok(warnings.slice(warned).some(text => /Claimed role cannot hold a parent marker/.test(text)),
        `${label}: the refusal names the role: ${warnings.slice(warned)}`);
      assert.deepEqual(fs.readFileSync(markerPath), bytes, `${label}: fabricated marker bytes survive`);
      assert.deepEqual(fs.readdirSync(dir).sort(), listing, `${label}: no evidence is added or removed`);
      assert.deepEqual(fs.readFileSync(path.join(g.root, g.stateRef)), stateBytes, `${label}: state is unchanged`);
      assert.equal(fs.existsSync(terminalRef), false, `${label}: no terminal record`);
    }
  } finally {
    console.warn = originalWarn;
  }
});

test('VP-022 tester allocation: rejects repinned malformed and expanded allocations', async t => {
  const source = testingArmedSource(t, 'TESTING');
  const base = await g1ArmedGate(t, source);
  const originalState = base.read(base.stateRef);
  const active = originalState.execution.project_knowledge.outstanding_boundary;
  const originalBoundary = base.read(active.ref);
  const originalBytes = fs.readFileSync(path.join(base.root, active.ref));
  const cases = [
    ['unknown version', a => a.contract = 'knowledge-core-dispatch-artifact-allocation/v3'],
    ['v1 with sidecar', a => a.contract = 'knowledge-core-dispatch-artifact-allocation/v1'],
    ['v2 missing sidecar', a => { a.exact_paths = a.exact_paths.filter(p => !p.endsWith('/cycle-state.json')); }],
    ['extra root output', a => { a.exact_paths = [...a.exact_paths,
      `.agents/orchestration/runtime/${base.workflow}-evidence/raw-return.json`].sort(); }],
    ['foreign scratch', a => a.scratch_namespace = `.agents/orchestration/runtime/${base.workflow}-evidence/dispatch-other/`],
    ['wrong dispatch', a => a.dispatch_id = 'foreign'],
    ['extra key', a => a.authority = true],
    ['missing allocation', a => { a.artifact_allocation = null; }],
  ];
  for (const [label, alter] of cases) {
    const boundary = structuredClone(originalBoundary);
    if (!boundary.artifact_allocation) boundary.artifact_allocation = {};
    alter(boundary.artifact_allocation);
    if (label === 'missing allocation') delete boundary.artifact_allocation;
    const repinned = base.write(active.ref, boundary);
    const state = structuredClone(originalState);
    state.execution.project_knowledge.outstanding_boundary = repinned;
    base.write(base.stateRef, state);
    const info = base.claimPayload();
    const inspected = await base.tools.get('inspect').execute('alloc-inspect',
      {workflow_id: base.workflow}, undefined, () => {}, base.ctx);
    let detail;
    if (inspected?.isError) detail = g1ToolValue(inspected);
    else {
      const view = g1ToolValue(inspected);
      const result = await base.submit('claim', info.payload,
        `${base.workflow}:alloc-${crypto.randomUUID().slice(0, 8)}`, view.revision);
      assert.equal(result.response?.isError, true, `${label} must refuse claim`);
      detail = g1ToolValue(result.response);
    }
    assert.match(detail.message ?? JSON.stringify(detail), /artifact allocation|artifact_allocation/i, label);
    const after = base.read(base.stateRef);
    assert.equal('dispatch_claim' in after.execution.project_knowledge, false, label);
    assert.deepEqual(base.read(active.ref), boundary, `${label} must not rewrite repinned boundary`);
    fs.writeFileSync(path.join(base.root, active.ref), originalBytes);
    base.write(base.stateRef, originalState);
    assert.deepEqual(fs.readFileSync(path.join(base.root, active.ref)), originalBytes);
  }
});

test('VP-022 tester allocation: Python producer pins exact v1 and v2 allocations', () => {
  const script = String.raw`
import copy, json, sys
sys.path.insert(0, sys.argv[1])
from knowledge_core import dispatch_artifact_allocation, matches_artifact_allocation
wf = "wf-test"
prefix = ".agents/orchestration/runtime/" + wf + "-evidence/"
rows = []
for stage in ("PRE_IMPLEMENT_TESTING", "TESTING"):
    for legacy in (True, False):
        did = "tester-" + stage
        allocation = dispatch_artifact_allocation(wf, did, stage, "tester", legacy=legacy)
        boundary = {"state": stage, "role": "tester", "dispatch_id": did, "artifact_allocation": allocation}
        assert matches_artifact_allocation(wf, boundary), stage
        rejected = []
        for label, change in (
            ("unknown_version", lambda a: a.update(contract="knowledge-core-dispatch-artifact-allocation/v9")),
            ("version_path_mismatch", lambda a: a.update(contract="knowledge-core-dispatch-artifact-allocation/" + ("v2" if legacy else "v1"))),
            ("expanded", lambda a: a["exact_paths"].append(prefix + "raw-return.json")),
            ("scratch", lambda a: a.update(scratch_namespace=prefix + "dispatch-other/")),
            ("extra_key", lambda a: a.update(authority=True)),
            ("wrong_dispatch", lambda a: a.update(dispatch_id="foreign")),
            ("malformed", lambda a: a.update(exact_paths="test-report.json")),
        ):
            bad = copy.deepcopy(boundary)
            change(bad["artifact_allocation"])
            assert not matches_artifact_allocation(wf, bad), label
            rejected.append(label)
        rows.append({"stage": stage, "legacy": legacy, "allocation": allocation, "rejected": rejected})
print(json.dumps(rows))
`;
  const rows = JSON.parse(execFileSync(g1Python,
    ['-B', '-c', script, path.join(REPO_ROOT, '.agents/scripts')], {encoding: 'utf8'}));
  assert.equal(rows.length, 4);
  for (const {stage, legacy, allocation, rejected} of rows) {
    const prefix = '.agents/orchestration/runtime/wf-test-evidence/', did = 'tester-' + stage;
    const names = stage === 'TESTING' ? ['test-report.json'] : ['base-spec-test-manifest.json', 'pre-test-report.md'];
    assert.deepEqual(allocation, {
      contract: 'knowledge-core-dispatch-artifact-allocation/' + (legacy ? 'v1' : 'v2'),
      workflow_id: 'wf-test', dispatch_id: did, state: stage, role: 'tester',
      exact_paths: [...names, ...(legacy ? [] : ['cycle-state.json'])].map(n => prefix + n).sort(),
      scratch_namespace: prefix + 'dispatch-' + hash(Buffer.from(did)) + '/'
    });
    assert.deepEqual(rejected, ['unknown_version', 'version_path_mismatch', 'expanded', 'scratch', 'extra_key', 'wrong_dispatch', 'malformed']);
  }
});

for (const stage of ['PRE_IMPLEMENT_TESTING', 'TESTING']) {
  test(`VP-022 tester cycle ${stage}: tokenless unprofiled v1 tester refuses claim before durable publication`, async t => {
    const source = testingArmedSource(t, stage, true);
    assert.equal(source.meta.phase, stage);
    assert.equal(source.meta.legacy_v1, true);
    assert.equal(source.meta.contract_profile ?? null, null);
    assert.equal(source.meta.tester_cycle_token_present, false);
    const g = await g1ArmedGate(t, source);
    const state = g.read(g.stateRef);
    const k = state.execution.project_knowledge;
    assert.equal('contract_profile' in k, false, 'capture must be unprofiled core');
    assert.equal(state.current_state, stage);
    assert.equal(state.active_agent, 'tester');
    const active = k.outstanding_boundary;
    const boundary = g.read(active.ref);
    assert.equal(boundary.state, stage);
    assert.equal(boundary.role, 'tester');
    assert.deepEqual(boundary.artifact_allocation, source.meta.artifact_allocation);
    assert.equal(boundary.artifact_allocation.contract,
      'knowledge-core-dispatch-artifact-allocation/v1');
    assert.equal(boundary.artifact_allocation.exact_paths.some(path => path.endsWith('/cycle-state.json')),
      false);
    assert.equal('tester_cycle_token' in boundary, false);
    const beforeBoundary = fs.readFileSync(path.join(g.root, active.ref));
    const info = g.claimPayload();
    const inspected = await g.tools.get('inspect').execute('cr004-inspect',
      {workflow_id: g.workflow}, undefined, () => {}, g.ctx);
    let detail;
    if (inspected?.isError) detail = g1ToolValue(inspected);
    else {
      const view = g1ToolValue(inspected);
      const result = await g.submit('claim', info.payload,
        `${g.workflow}:cr004-${crypto.randomUUID().slice(0, 8)}`, view.revision);
      assert.equal(result.response?.isError, true, 'tokenless tester claim must refuse');
      detail = g1ToolValue(result.response);
    }
    assert.match(detail.message ?? JSON.stringify(detail), /token|cycle|opened/i);
    assert.doesNotMatch(detail.message ?? JSON.stringify(detail), /artifact allocation/i,
      'refusal must be tokenless cycle authority, not allocation validity');
    assert.deepEqual(fs.readFileSync(path.join(g.root, active.ref)), beforeBoundary);
    const persisted = g.read(g.stateRef).execution.project_knowledge;
    assert.equal(persisted.dispatch_claim, undefined);
    const view = await g.inspect();
    assert.equal(view.attempts.length, 0);
  });
}

function scopeDefaultFiles() {
  return {
    'src/app.py': 'value = 1\n',
    'src/other.py': 'value = 2\n',
    'src/a.py': 'a = 1\n',
    'src/b.py': 'b = 1\n',
    'src/c.py': 'c = 1\n',
    'src/d.py': 'd = 1\n',
    'src/e.py': 'e = 1\n',
    '.agents/scripts/knowledge_operations.py': '# host operations\n',
    'docs/note.md': '# note\n',
    'docs/other.md': '# other\n',
    'tests/test_probe.mjs': "import test from 'node:test';\nimport assert from 'node:assert/strict';\ntest('probe', () => assert.equal(1, 1));\n",
    'tests/test_other.mjs': "import test from 'node:test';\nimport assert from 'node:assert/strict';\ntest('other', () => assert.equal(1, 1));\n",
    '.agents/plans/pkg-progress/progress.md': '# progress\n',
    '.agents/plans/pkg-progress/coordination-report-a.md': '# report\n',
    '.agents/plans/pkg-mixed/progress.md': '# mixed\n',
    '.agents/plans/pkg-other/progress.md': '# other\n',
    '.agents/plans/pkg-a/spec.md': '# spec\n',
    '.agents/plans/pkg-a/implementation-plan.md': '# implementation plan\n',
    '.agents/plans/pkg-a/tasks.md': '# tasks\n',
    '.agents/plans/pkg-a/verification-plan.md': '# verification plan\n',
    '.agents/plans/pkg-b/spec.md': '# sibling spec\n',
  };
}

// The grant mechanism (authorize_scope / verify_scope, DIRECT_SCOPE / PLAN_SCOPE
// markers, UI confirmation, 15-minute TTL, coordination grants) is retired. The
// tests below keep the still-valid coverage on the `TARGETS:` route: identity,
// inventory, conflict, batch cleanup and host-source patches. Helpers p2v016*
// are defined with the p2-v016 detecting tests further down.
test('CR-002: a declared implementer may submit a host-source patch mentioning bridge text; the bridge itself stays denied', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('code_reviewer', null),
    p2v016Task('implementer', p2v016Line('.agents/scripts/knowledge_operations.py')),
  ]);
  p2v016Admitted(d, 'host-source declaration beside a reader');
  const reviewer = await p2v016Start(f, guard, d, 0, 'cr002-reader');
  const child = await p2v016Start(f, guard, d, 1, 'cr002-host-source');
  const hostPatch = '*** Begin Patch\n*** Update File: .agents/scripts/knowledge_operations.py\n@@\n'
    + "+import knowledge_operations\n+run('python .agents/scripts/knowledge_runtime.py --host-server')\n*** End Patch";
  p2v016Open(guard.guardWrite({ toolName: 'edit', input: { input: hostPatch } }, child.ctx), 'declared host-source patch');
  expectScopeBlock(guard.guardWrite({ toolName: 'bash',
    input: { command: 'python .agents/scripts/knowledge_runtime.py --host-server' } }, child.ctx),
  /main host operation/, 'declared writer bridge command');
  assert.equal(guard.guardWrite({ toolName: 'read', input: { path: 'src/app.py' } }, reviewer.ctx), undefined);
  expectScopeBlock(p2v016Write(guard, reviewer, '.agents/scripts/knowledge_operations.py'), null, 'reader write');
});

test('CR-001: a TARGETS batch refuses substituted, duplicate, unstarted and post-terminal use across hooks', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const main = f.main({ hasUI: false, ui: undefined });
  const declare = (callId, target) => guard.before({ toolName: 'task', toolCallId: callId,
    input: { tasks: [p2v016Task('implementer', p2v016Line(target))] } }, main);
  const spawnItem = (callId, overrides = {}, ctx = main) => guard.spawn({ parentToolCallId: callId, itemIndex: 0,
    agent: 'implementer', invocationKind: 'task', ...overrides }, ctx);

  // A task call identity is consumed once.
  assert.notEqual(declare('identity-dup', 'src/a.py')?.block, true);
  expectScopeBlock(declare('identity-dup', 'src/b.py'), /task identity already consumed|fresh matching/, 'duplicate task toolCallId');

  // A spawn must match the declared call, index, role and root.
  declare('spawn-role', 'src/b.py');
  expectScopeBlock(await spawnItem('spawn-role', { agent: 'worker' }), /unreserved or substituted scoped spawn/, 'spawn role mismatch');
  declare('spawn-index', 'src/c.py');
  expectScopeBlock(await spawnItem('spawn-index', { itemIndex: 1 }), /unreserved or substituted scoped spawn/, 'spawn index mismatch');
  declare('spawn-root', 'src/d.py');
  expectScopeBlock(await spawnItem('spawn-root', {}, f.main({ cwd: path.dirname(f.root) })),
    /unreserved or substituted scoped spawn|attached main host/, 'spawn root mismatch');

  // A second spawn of the same item is refused.
  const dup = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line('src/e.py'))]);
  p2v016Admitted(dup, 'duplicate-spawn batch');
  await p2v016Start(f, guard, dup, 0, 'cr001-duplicate-child');
  expectScopeBlock(await spawnItem(dup.callId), /unreserved or substituted scoped spawn|already/, 'duplicate spawn');

  // An admitted item without a native start has no authority.
  const unstarted = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line('src/other.py'))]);
  p2v016Admitted(unstarted, 'unstarted batch');
  expectScopeBlock(guard.guardWrite({ toolName: 'edit', input: { path: 'src/other.py', content: 'value = 7\n' } },
    scopeChildCtx(f, 'implementer', 'unstarted-child', f.session('unstarted-child'))), null, 'write before lifecycle start');

  // A native start under another role is refused and binds nothing.
  const badStart = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line('docs/note.md'))]);
  p2v016Admitted(badStart, 'bad-start batch');
  await assert.rejects(async () => guard.lifecycle({ parentToolCallId: badStart.callId, index: 0, status: 'started',
    agent: 'worker', id: 'bad-start-child', sessionFile: f.session('bad-start-child') }), /unmatched scope start/);
  expectScopeBlock(guard.guardWrite({ toolName: 'write', input: { path: 'docs/note.md', content: 'x\n' } },
    scopeChildCtx(f, 'worker', 'bad-start-child', f.session('bad-start-child-2'))), null, 'write after a refused start');

  // Every terminal status ends the authority, and the finished call cannot be declared again.
  for (const [index, status] of ['completed', 'aborted', 'failed'].entries()) {
    const target = ['src/app.py', 'docs/note.md', 'docs/other.md'][index];
    const d = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line(target))]);
    p2v016Admitted(d, status + ' batch');
    const child = await p2v016Start(f, guard, d, 0, 'terminal-child-' + status);
    p2v016Open(p2v016Write(guard, child, target, 'edit'), status + ' live write');
    await guard.lifecycle({ ...child.lifecycle, status });
    expectScopeBlock(p2v016Write(guard, child, target, 'edit'), null, status + ' post-terminal write');
    expectScopeBlock(guard.before({ toolName: 'task', toolCallId: d.callId,
      input: { tasks: [p2v016Task('implementer', p2v016Line(target))] } }, main),
    /task identity already consumed|fresh matching/, status + ' post-terminal re-declaration');
  }
});

test('CR-001: reader capability drift after the first spawn refuses the reader item', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const main = f.main({ hasUI: false, ui: undefined });
  const callId = 'cr001-reader-drift';
  const tasks = [p2v016Task('implementer', p2v016Line('src/a.py')), p2v016Task('code_reviewer', null)];
  assert.notEqual(guard.before({ toolName: 'task', toolCallId: callId, input: { tasks } }, main)?.block, true);
  const first = await guard.spawn({ parentToolCallId: callId, itemIndex: 0, agent: 'implementer', invocationKind: 'task' }, main);
  assert.notEqual(first?.block, true, first?.reason);
  const adapterPath = path.join(f.root, '.omp/agents/code_reviewer.md');
  const adapterText = fs.readFileSync(adapterPath, 'utf8');
  const eol = adapterText.includes('\r\n') ? '\r\n' : '\n';
  const drifted = adapterText.replace(`  - yield${eol}`, `  - find${eol}  - yield${eol}`);
  assert.notEqual(drifted, adapterText, 'capability drift must modify the adapter');
  fs.writeFileSync(adapterPath, drifted);
  expectScopeBlock(await guard.spawn({ parentToolCallId: callId, itemIndex: 1, agent: 'code_reviewer',
    invocationKind: 'task' }, main), /reader capability changed|verified reader/, 'reader capability drift');
});

test('CR-001: req_analyzer and explorer support dispatch uses real adapters, analysis writes and denies production/runtime', async t => {
  const f = scopeRoot(t, { files: scopeDefaultFiles() });
  const guard = f.guard();
  const mainCtx = f.main();
  for (const role of ['req_analyzer', 'explorer']) {
    const adapter = fs.readFileSync(path.join(f.root, '.omp/agents', role + '.md'), 'utf8');
    assert.match(adapter, /^\s+- edit$/m, role + ' adapter declares edit');
    assert.match(adapter, /^\s+- write$/m, role + ' adapter declares write');
  }
  const support = async (role, callId) => {
    assert.equal(guard.before({ toolName: 'task', toolCallId: callId,
      input: { tasks: [{ agent: role, task: 'Assignment' }] } }, mainCtx), undefined,
    role + ' unmarked support dispatch must be admitted');
    return await scopeStart(f, guard, callId, 0, role, role + '-support', mainCtx);
  };
  const analyzer = await support('req_analyzer', 'support-analyzer');
  for (const ref of ['.analysis/brief.md', '.codegraph/index.json']) {
    const allowed = guard.guardWrite({ toolName: 'write',
      input: { path: ref, content: 'support\n' } }, analyzer.ctx);
    assert.equal(allowed?.block, undefined, JSON.stringify(allowed));
    assert.equal(allowed.input.path, path.join(f.root, ref));
  }
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: 'src/app.py', content: 'denied\n' } }, analyzer.ctx),
  /wrong support path kind/, 'req_analyzer production write');
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: '.agents/orchestration/runtime/wf.json', content: '{}' } }, analyzer.ctx),
  /wrong support path kind/, 'req_analyzer runtime write');

  const explorer = await support('explorer', 'support-explorer');
  for (const ref of ['.analysis/findings.md', '.codegraph/notes.json']) {
    assert.equal(guard.guardWrite({ toolName: 'edit',
      input: { path: ref, content: 'support\n' } }, explorer.ctx)?.block, undefined, ref);
  }
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: 'src/app.py', content: 'denied\n' } }, explorer.ctx),
  /wrong support path kind/, 'explorer production write');
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: '.agents/orchestration/runtime/wf.json', content: '{}' } }, explorer.ctx),
  /wrong support path kind/, 'explorer runtime write');
  const nestedSession = f.session('nested-explorer');
  const nestedCtx = scopeChildCtx(f, 'explorer', 'nested-explorer', nestedSession, 2);
  const nestedAllowed = guard.guardWrite({ toolName: 'write',
    input: { path: '.agents/orchestration/runtime/nested-support/note.md', content: 'support\n' } }, nestedCtx);
  assert.equal(nestedAllowed?.block, undefined, JSON.stringify(nestedAllowed));
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: '.agents/orchestration/runtime/nested-support/note.md', content: 'support\n' } }, explorer.ctx),
  /wrong support path kind/, 'depth-1 explorer nested-support write');

  // All-read unmarked batch is admitted from real adapter metadata and remains read-only.
  assert.equal(guard.before({ toolName: 'task', toolCallId: 'support-readers',
    input: { tasks: [{ agent: 'thinker', task: 'Assignment' }, { agent: 'uiux_designer', task: 'Assignment' }] } }, mainCtx), undefined);
  const thinker = await scopeStart(f, guard, 'support-readers', 0, 'thinker', 'thinker-reader', mainCtx);
  const designer = await scopeStart(f, guard, 'support-readers', 1, 'uiux_designer', 'designer-reader', mainCtx);
  assert.equal(guard.guardWrite({ toolName: 'read', input: { path: 'src/app.py' } }, thinker.ctx), undefined);
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: 'src/app.py', content: 'denied\n' } }, thinker.ctx),
  /read-only agent|exact grant/, 'thinker write denied');
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: 'docs/note.md', content: 'denied\n' } }, designer.ctx),
  /read-only agent|exact grant/, 'uiux write denied');
  const readerAdapter = path.join(f.root, '.omp/agents/thinker.md');
  const readerText = fs.readFileSync(readerAdapter, 'utf8');
  const readerEol = readerText.includes('\r\n') ? '\r\n' : '\n';
  assert.equal(guard.before({ toolName: 'task', toolCallId: 'support-drift',
    input: { tasks: [{ agent: 'thinker', task: 'Assignment' }] } }, mainCtx), undefined);
  // Drift before the first spawn is judged at that spawn: a mutating tool is no verified reader.
  const readerDrift = readerText.replace(`  - glob${readerEol}`, `  - glob${readerEol}  - edit${readerEol}`);
  assert.notEqual(readerDrift, readerText, 'unmarked reader capability drift must change adapter');
  fs.writeFileSync(readerAdapter, readerDrift);
  expectScopeBlock(await guard.spawn({ parentToolCallId: 'support-drift', itemIndex: 0,
    agent: 'thinker', invocationKind: 'task' }, mainCtx),
  /not a verified reader/, 'unmarked reader capability drift');
});

test('CR-001: a live workflow of any state refuses declared writers before spawn, at spawn and at write', async t => {
  const variants = [
    { name: 'running', state: 'IMPLEMENTATION', agent: 'implementer', previous: 'QUICK_PLANNING', status: 'running' },
    { name: 'idle', state: 'QUICK_ANALYSIS', agent: 'req_analyzer', previous: null, status: 'running' },
    { name: 'blocked', state: 'BLOCKED', agent: 'main', previous: 'IMPLEMENTATION', status: 'blocked' },
    { name: 'approval-waiting', state: 'PLAN_REVIEW', agent: 'main', previous: 'QUICK_PLANNING',
      status: 'running', approvalRequired: true, approvalStatus: 'pending' },
  ];
  const conflict = /workflow conflict/;
  for (const variant of variants) {
    const f = p2v016Root(t);
    const guard = f.guard();
    const main = f.main({ hasUI: false, ui: undefined });
    const writeWorkflow = () => scopeWorkflow(f, { id: 'wf-' + variant.name, state: variant.state,
      agent: variant.agent, previous: variant.previous, status: variant.status,
      ...(variant.approvalRequired ? { approvalRequired: true, approvalStatus: variant.approvalStatus } : {}) });

    // Present before the batch.
    const introducedBefore = writeWorkflow();
    const refusedBatch = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line('src/a.py'))]);
    p2v016Refused(f, guard, refusedBatch, variant.name + ' before the batch', { item: null, reason: conflict });
    fs.rmSync(path.join(f.root, introducedBefore.ref));

    // Introduced between tool_call and the first spawn.
    const callId = 'conf-spawn-' + variant.name;
    assert.notEqual(guard.before({ toolName: 'task', toolCallId: callId,
      input: { tasks: [p2v016Task('implementer', p2v016Line('src/b.py'))] } }, main)?.block, true);
    const introducedSpawn = writeWorkflow();
    expectScopeBlock(await guard.spawn({ parentToolCallId: callId, itemIndex: 0, agent: 'implementer',
      invocationKind: 'task' }, main), conflict, variant.name + ' at spawn');
    fs.rmSync(path.join(f.root, introducedSpawn.ref));

    // Introduced after the child started.
    const d = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line('src/c.py'))]);
    p2v016Admitted(d, variant.name + ' admitted batch');
    const child = await p2v016Start(f, guard, d, 0, 'conflict-child-' + variant.name);
    p2v016Open(p2v016Write(guard, child, 'src/c.py', 'edit'), variant.name + ' write before the workflow');
    writeWorkflow();
    expectScopeBlock(p2v016Write(guard, child, 'src/c.py', 'edit'), conflict, variant.name + ' at write');
  }
});

async function withSpawnSync(handler, run) {
  const original = cp.spawnSync;
  cp.spawnSync = function (command, args, options) {
    const injected = handler(command, args, options, original);
    return injected !== undefined ? injected : original(command, args, options);
  };
  syncBuiltinESMExports();
  try { return await run(); }
  finally {
    cp.spawnSync = original;
    syncBuiltinESMExports();
  }
}
function assertBoundedSpawn(options) {
  assert.equal(typeof options?.timeout, 'number', 'spawn timeout required');
  assert.ok(options.timeout > 0 && options.timeout <= 10000, 'spawn timeout bounded: ' + options.timeout);
  assert.equal(options.killSignal, 'SIGKILL');
  assert.equal(typeof options.maxBuffer, 'number', 'spawn maxBuffer required');
  assert.ok(options.maxBuffer > 0 && options.maxBuffer <= 4 * 1024 * 1024, 'spawn maxBuffer bounded: ' + options.maxBuffer);
}
const pythonInventory = (command, args) =>
  (command === 'python' || command === 'python3') && Array.isArray(args) && args.includes('--inventory');
const spawnUnavailable = program => ({ error: Object.assign(new Error('spawn ' + program + ' ENOENT'), { code: 'ENOENT' }),
  status: null, signal: null, stdout: '', stderr: '' });
const spawnFailed = () => ({ error: undefined, status: 2, signal: null, stdout: '', stderr: 'failed' });

test('CR-012: explorer support writes cannot modify the host-owned sibling delegation record', async t => {
  const f = scopeRoot(t, { files: scopeDefaultFiles() });
  const guard = f.guard();
  const mainCtx = f.main();
  assert.equal(guard.before({ toolName: 'task', toolCallId: 'support-record-dispatch',
    input: { tasks: [{ agent: 'explorer', task: 'Assignment' }] } }, mainCtx), undefined);
  const explorer = await scopeStart(f, guard, 'support-record-dispatch', 0, 'explorer', 'support-record-explorer', mainCtx);
  const nestedSession = f.session('support-record-nested');
  const nested = scopeChildCtx(f, 'explorer', 'support-record-nested', nestedSession, 2);
  const dir = '.agents/orchestration/runtime/nested-support/nd-core';
  const nestedAllowed = guard.guardWrite({ toolName: 'write',
    input: { path: dir + '/note.md', content: 'ok\n' } }, nested);
  assert.equal(nestedAllowed?.block, undefined, JSON.stringify(nestedAllowed));
  const records = [dir + '.delegation.json', dir + '.delegation.json.tmp', dir + '.Delegation.JSON'];
  for (const ctx of [explorer.ctx, nested]) {
    for (const record of records) {
      const denied = guard.guardWrite({ toolName: 'write',
        input: { path: record, content: '{"status":"finished"}\n' } }, ctx);
      expectScopeBlock(denied, /nested delegation record is host-owned/, 'sibling record write ' + record);
    }
  }
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: '.agents/orchestration/runtime/nested-support/note.md', content: 'support\n' } }, explorer.ctx),
  /wrong support path kind/, 'depth-1 explorer nested-support directory write');
});

const p2v016Failures = [
  ['error', 'src/a.py', { error: 'task failed' }],
  ['exit', 'src/b.py', { exitCode: 1 }],
  ['status', 'src/c.py', { status: 'failed' }],
  ['aborted', 'src/d.py', { aborted: true }],
  ['cancelled', 'src/e.py', { cancelled: true }],
];

test('CR-014: failed task results without a lifecycle terminal revoke started children, and create_workflow fences writes', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  for (const [label, target, failure] of p2v016Failures) {
    const d = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line(target))]);
    p2v016Admitted(d, label + ' batch');
    const child = await p2v016Start(f, guard, d, 0, 'cr014-child-' + label);
    p2v016Open(p2v016Write(guard, child, target, 'edit'), label + ' live write');
    // No lifecycle terminal event is emitted; the failed task result is the only signal.
    guard.scopeResult({ toolCallId: d.callId, details: { results: [
      { id: child.ctx.agent.id, index: 0, role: 'implementer', ...failure },
    ] } });
    expectScopeBlock(p2v016Write(guard, child, target, 'edit'), null, label + ' failed task must revoke the started child');
    let created = 0;
    assert.deepEqual(await guard.createWorkflow(async () => { created++; return { created: true }; }), { created: true });
    assert.equal(created, 1, label + ' create_workflow must not be blocked after revocation');
  }
});

test('CR-014: per-item failure keeps successful siblings and whole-task failure revokes the batch', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const startBatch = async (label, targets) => {
    const d = await p2v016Dispatch(f, guard, targets.map(target => p2v016Task('implementer', p2v016Line(target))));
    p2v016Admitted(d, label + ' batch');
    const children = [];
    for (const index of targets.keys()) children.push(await p2v016Start(f, guard, d, index, `${label}-${index}`));
    return { d, children };
  };
  // Per-item results: one failed item never revokes its successful sibling.
  const mixed = await startBatch('cr014-mixed', ['src/a.py', 'src/b.py']);
  const [first, second] = mixed.children;
  guard.scopeResult({ toolCallId: mixed.d.callId, details: { results: [
    { id: first.ctx.agent.id, index: 0, role: 'implementer', status: 'failed', error: 'item failed' },
    { id: second.ctx.agent.id, index: 1, role: 'implementer', status: 'completed', exitCode: 0 },
  ] } });
  expectScopeBlock(p2v016Write(guard, first, 'src/a.py', 'edit'), null, 'failed item revoked');
  const sibling = p2v016Write(guard, second, 'src/b.py');
  p2v016Open(sibling, 'sibling of a failed item');
  assert.equal(sibling.input.path, path.join(f.root, 'src/b.py'));
  // A workflow being created fences the declared writers that are still live.
  await guard.createWorkflow(async () => {
    expectScopeBlock(p2v016Write(guard, second, 'src/b.py'), null, 'write while create_workflow runs');
    return { created: true };
  });
  guard.lifecycle({ ...second.lifecycle, status: 'completed' });

  // Whole-task failure revokes every started item in the batch.
  const whole = await startBatch('cr014-whole', ['src/c.py', 'src/d.py']);
  guard.scopeResult({ toolCallId: whole.d.callId, isError: true, details: { results: [] } });
  for (const [label, child, target] of [['first', whole.children[0], 'src/c.py'], ['second', whole.children[1], 'src/d.py']])
    expectScopeBlock(p2v016Write(guard, child, target, 'edit'), null, 'whole-task failure revoked ' + label);

  // A task-level failed status is also a whole-task failure when per-item results are absent.
  const status = await startBatch('cr014-status', ['src/app.py', 'src/other.py']);
  guard.scopeResult({ toolCallId: status.d.callId, details: { results: [] }, status: 'failed' });
  for (const [label, child, target] of [['first', status.children[0], 'src/app.py'], ['second', status.children[1], 'src/other.py']])
    expectScopeBlock(p2v016Write(guard, child, target, 'edit'), null, 'status failure revoked ' + label);
  let created = 0;
  assert.deepEqual(await guard.createWorkflow(async () => { created++; return { created: true }; }), { created: true });
  assert.equal(created, 1);
});

test('CR-015: stalled, oversized, unavailable and failing inventory deny declared writers within the bound', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const one = () => [p2v016Task('implementer', p2v016Line('src/a.py'))];
  const inventoryFault = (label, handler, pattern, limit) => withSpawnSync(handler, async () => {
    const started = performance.now();
    const d = await p2v016Dispatch(f, guard, one());
    p2v016Refused(f, guard, d, label, { item: null, reason: pattern });
    assert.ok(performance.now() - started < limit, label + ' denial must return within the bound');
  });
  await inventoryFault('stalled inventory', (command, args, options, original) => {
    if (pythonInventory(command, args)) {
      assertBoundedSpawn(options);
      return original(process.execPath, ['-e', 'setTimeout(() => {}, 5000)'],
        { ...options, timeout: Math.min(options.timeout, 300) });
    }
  }, /incomplete workflow inventory: python ETIMEDOUT/, 3000);
  await inventoryFault('oversized inventory', (command, args, options, original) => {
    if (pythonInventory(command, args)) {
      assertBoundedSpawn(options);
      return original(process.execPath,
        ['-e', `process.stdout.write("x".repeat(${options.maxBuffer + 1024}))`], options);
    }
  }, /incomplete workflow inventory: python ENOBUFS/, 5000);
  await inventoryFault('unavailable inventory', (command, args) => {
    if (pythonInventory(command, args)) return spawnUnavailable('python');
  }, /incomplete workflow inventory: python ENOENT/, 3000);
  await inventoryFault('failing inventory', (command, args) => {
    if (pythonInventory(command, args)) return spawnFailed();
  }, /incomplete workflow inventory: python failed/, 3000);

  // The same faults deny an already started child at its next write.
  const d = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line('src/b.py'))]);
  p2v016Admitted(d, 'child for the write-time faults');
  const child = await p2v016Start(f, guard, d, 0, 'cr015-child');
  await withSpawnSync((command, args) => {
    if (pythonInventory(command, args)) return spawnUnavailable('python');
  }, async () => expectScopeBlock(p2v016Write(guard, child, 'src/b.py', 'edit'),
    /incomplete workflow inventory: python ENOENT/, 'inventory fault at write'));
});

test('CR-015: scoped reads do not start inventory or mutation scans', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('code_reviewer', null),
    p2v016Task('implementer', p2v016Line('src/app.py')),
  ]);
  p2v016Admitted(d, 'reader and writer batch');
  const reader = await p2v016Start(f, guard, d, 0, 'cr015-reader');
  const writer = await p2v016Start(f, guard, d, 1, 'cr015-writer');
  const original = cp.spawnSync;
  const counts = { python: 0, git: 0 };
  cp.spawnSync = function (command, args, ...rest) {
    if (pythonInventory(command, args)) counts.python++;
    else if (command === 'git' && Array.isArray(args) &&
      ['ls-files', 'check-ignore', 'rev-parse'].includes(args[0])) counts.git++;
    return original(command, args, ...rest);
  };
  syncBuiltinESMExports();
  try {
    assert.equal(guard.guardWrite({ toolName: 'read', input: { path: 'src/app.py' } }, reader.ctx), undefined);
    assert.equal(guard.guardWrite({ toolName: 'grep', input: { pattern: 'value' } }, reader.ctx), undefined);
    assert.equal(guard.guardWrite({ toolName: 'read', input: { path: 'src/app.py' } }, writer.ctx), undefined);
    assert.deepEqual(counts, { python: 0, git: 0 }, 'scoped reads must not scan inventory or tracked mutations');
    p2v016Open(p2v016Write(guard, writer, 'src/app.py', 'edit'), 'declared write');
    assert.ok(counts.python >= 1, 'write validation must run inventory');
  } finally {
    cp.spawnSync = original;
    syncBuiltinESMExports();
  }
});

// VP-015 / REQ-010 / AC32: main is unrestricted outside any worktree's runtime
// tree without a grant; a runtime target, an opaque mutation or an internal host
// path refuses the whole batch before any rewrite.
const P2V015_RUNTIME = '.agents/orchestration/runtime';
function p2v015Root(t) {
  const f = scopeRoot(t, { files: {
    ...scopeDefaultFiles(),
    'src/n.ipynb': '{"cells":[]}\n',
    '.agents/orchestration/runtime-archive/keep.json': '{}\n',
  } });
  f.write(`${P2V015_RUNTIME}/wf-x.json`, '{}\n');
  const linked = path.join(f.base, 'linked');
  f.git(['worktree', 'add', '-q', '-b', 'p2v015-linked', linked]);
  const linkedRuntime = path.join(linked, P2V015_RUNTIME);
  fs.mkdirSync(linkedRuntime, { recursive: true });
  fs.writeFileSync(path.join(linkedRuntime, 'wf-linked.json'), '{}\n');
  fs.symlinkSync(linkedRuntime, path.join(f.root, 'src', 'rt-alias'), 'junction');
  fs.symlinkSync(path.join(f.root, 'src'), path.join(f.root, 'docs', 'src-alias'), 'junction');
  return { ...f, linked, linkedRuntime };
}
const p2v015Patch = (...names) => '*** Begin Patch\n'
  + names.map(name => `*** Update File: ${name}\n@@\n+x\n`).join('') + '*** End Patch';
// Every tool whose effect set is fully named by its payload, for one extra target T.
function p2v015Batches(target, first = 'src/a.py') {
  return {
    edit: { toolName: 'edit', input: { path: target, content: 'x' } },
    write: { toolName: 'write', input: { path: target, content: 'x' } },
    'edit batch': { toolName: 'edit', input: { edits: [{ path: first, content: 'x' }, { path: target, content: 'x' }] } },
    'edit patch': { toolName: 'edit', input: { input: p2v015Patch(first, target) } },
    apply_patch: { toolName: 'apply_patch', input: { input: p2v015Patch(first, target) } },
    delete: { toolName: 'apply_patch',
      input: { input: `*** Begin Patch\n*** Update File: ${first}\n@@\n+x\n*** Delete File: ${target}\n*** End Patch` } },
    move: { toolName: 'edit', input: { path: first, rename: target } },
    ast_edit: { toolName: 'ast_edit', input: { path: target, ops: [{ pat: 'a', out: 'b' }] } },
    notebook_edit: { toolName: 'notebook_edit', input: { path: target, edits: [] } },
    rename_file: { toolName: 'lsp', input: { action: 'rename_file', file: first, new_name: target, apply: true } },
  };
}
const p2v015Allowed = (result, label) => assert.notEqual(result?.block, true,
  `Phase 2 behavior missing: main must write outside runtime without a grant (${label}): ${result?.reason}`);
function p2v015Denied(result, pattern, label) {
  assert.equal(result?.block, true, `Phase 2 behavior missing: ${label} must be refused`);
  assert.match(result.reason, pattern, `Phase 2 behavior missing: ${label} must name the policy: ${result.reason}`);
  assert.equal(result.input, undefined, `${label}: a refused batch must not be rewritten`);
}

test('p2-v015: main edits, writes, patches, moves and deletes outside runtime need no grant', t => {
  const f = p2v015Root(t);
  const guard = f.guard();
  const main = f.main();
  const before = fs.readFileSync(path.join(f.root, 'src/a.py'));
  const targets = [
    'src/app.py', 'docs/note.md', 'src/n.ipynb',
    path.join(f.root, 'src/b.py'),
    '.agents/orchestration/runtime-archive/keep.json',
    '.AGENTS/Orchestration/Runtime-Archive/keep.json',
    'docs/src-alias/c.py',
  ];
  for (const target of targets)
    for (const [label, event] of Object.entries(p2v015Batches(target)))
      p2v015Allowed(guard.guardWrite(event, main), `${label} ${target}`);
  // Mixed resolved batches keep both members.
  p2v015Allowed(guard.guardWrite({ toolName: 'apply_patch',
    input: { input: p2v015Patch('src/a.py', 'docs/note.md', 'src/d.py') } }, main), 'multi-file patch');
  // Preview and read operations of the adapters are not mutations.
  for (const input of [{ action: 'rename', file: 'src/app.py', line: 1, symbol: 'value', new_name: 'v', apply: false },
    { action: 'code_actions', file: 'src/app.py', line: 1, apply: false },
    { action: 'references', file: 'src/app.py', line: 1, symbol: 'value' }])
    p2v015Allowed(guard.guardWrite({ toolName: 'lsp', input }, main), `lsp ${input.action}`);
  assert.deepEqual(fs.readFileSync(path.join(f.root, 'src/a.py')), before, 'the guard never changes bytes itself');
});

test('p2-v015: a live non-terminal workflow and a fence do not stop main outside runtime', t => {
  const f = p2v015Root(t);
  scopeWorkflow(f, { id: 'wf-p2-v015' });
  const guard = f.guard();
  const main = f.main({ ui: undefined, hasUI: false });
  p2v015Allowed(guard.guardWrite({ toolName: 'write', input: { path: 'src/app.py', content: 'value = 7\n' } }, main),
    'write beside a running implementer workflow without any grant or UI');
  p2v015Allowed(guard.guardWrite({ toolName: 'edit',
    input: { input: p2v015Patch('src/other.py', 'docs/other.md') } }, main), 'patch beside a running workflow');
});

test('p2-v015: any runtime target of any worktree refuses the whole batch through every alias', t => {
  const f = p2v015Root(t);
  const guard = f.guard();
  const main = f.main();
  const bytes = fs.readFileSync(path.join(f.root, 'src/a.py'));
  const runtimeTargets = {
    'own runtime': `${P2V015_RUNTIME}/wf-x.json`,
    'case alias': '.AGENTS/Orchestration/RUNTIME/wf-x.json',
    'nonexistent child': `${P2V015_RUNTIME}/new/deep/child.json`,
    'absolute own runtime': path.join(f.root, P2V015_RUNTIME, 'wf-x.json'),
    'linked worktree runtime': path.join(f.linkedRuntime, 'wf-linked.json'),
    'junction into linked runtime': 'src/rt-alias/wf-linked.json',
    'junction nonexistent child': 'src/rt-alias/not-yet/child.json',
  };
  for (const [name, target] of Object.entries(runtimeTargets))
    for (const [label, event] of Object.entries(p2v015Batches(target)))
      p2v015Denied(guard.guardWrite(event, main), /runtime/i, `${label} to ${name}`);
  // The resolved sibling that merely shares the prefix stays writable in the same shape.
  for (const [label, event] of Object.entries(p2v015Batches('.agents/orchestration/runtime-archive/keep.json')))
    p2v015Allowed(guard.guardWrite(event, main), `${label} runtime-archive`);
  assert.deepEqual(fs.readFileSync(path.join(f.root, 'src/a.py')), bytes);
  assert.equal(fs.readFileSync(path.join(f.linkedRuntime, 'wf-linked.json'), 'utf8'), '{}\n');
});

test('p2-v015: main bash with an explicit runtime path is refused and other bash stays open', t => {
  const f = p2v015Root(t);
  const guard = f.guard();
  const main = f.main();
  const bash = command => guard.guardWrite({ toolName: 'bash', input: { command } }, main);
  const linkedFile = path.join(f.linkedRuntime, 'wf-linked.json').replaceAll('\\', '/');
  for (const command of [
    `cat ${P2V015_RUNTIME}/wf-x.json`,
    `mcp__codegraph_explore '${P2V015_RUNTIME}/wf-x.json'`,
    `printf x > ${P2V015_RUNTIME}/wf-x.json`,
    `rm -f ${P2V015_RUNTIME}/wf-x.json`,
    `cp src/a.py ${P2V015_RUNTIME}/new/copy.json`,
    `sed -i s/a/b/ .AGENTS/ORCHESTRATION/RUNTIME/wf-x.json`,
    `cd src && mv a.py ../${P2V015_RUNTIME}/moved.json`,
    `echo x | tee "${linkedFile}"`,
    `cp src/a.py ${linkedFile}`,
  ]) p2v015Denied(bash(command), /runtime/i, `bash ${command}`);
  for (const command of [
    'git status --short',
    'python -m unittest discover -s .agents/tests -p test_x.py',
    `printf x > .agents/orchestration/runtime-archive/out.json`,
    'printf x > src/a.py',
    'node --test tests/test_probe.mjs',
  ]) p2v015Allowed(bash(command), `bash ${command}`);
});

// VP-011 / REQ-006 (DEC-004): the only runtime-naming shell commands main may run are the
// documented read-only checkpoint forms. Inputs are guard events only; nothing is executed.
const P2V011_STATE = `${P2V015_RUNTIME}/wf-x.json`;
const P2V011_EVIDENCE = `${P2V015_RUNTIME}/wf-x-evidence`;
const P2V011_SHA = 'a'.repeat(64);
const P2V011_RUNTIME_SCRIPT = 'python .agents/scripts/knowledge_runtime.py --root .';
const p2v011Ev = name => `${P2V011_EVIDENCE}/${name}`;
const p2v011Phase = (phase, ...rest) =>
  [P2V011_RUNTIME_SCRIPT, `--state ${P2V011_STATE}`, `--phase ${phase}`, ...rest].join(' ');
const P2V011_REQUEST = `--core-request ${p2v011Ev('core-request.json')}`;
const P2V011_PREFLIGHT_OPERATIONS = ['transition-publish', 'ordinary-publish', 'activation-plan',
  'activation-intent', 'core-prepare', 'core-review-prepare'];
const P2V011_RECONCILE = 'python .agents/scripts/check_knowledge_targets.py reconcile --contract v2 --root .'
  + ` --workflow-id wf-x --phase result --intent ${p2v011Ev('intent.json')} --intent-sha256 ${P2V011_SHA}`
  + ` --dispatch-id dispatch-1 --dispatch-baseline ${p2v011Ev('baseline.json')}`
  + ` --dispatch-baseline-sha256 ${P2V011_SHA}`;
const P2V011_BUILD = 'python .agents/scripts/build_test_execution_plan.py --root .'
  + ` --plan ${p2v011Ev('test-plan.json')} --source-change-ref ${p2v011Ev('implementation-report.md')}`
  + ` --testing-source-state IMPLEMENTATION --runtime-state ${P2V011_STATE}`
  + ` --runtime-state-sha256 ${P2V011_SHA}`;
// Documented optional flags (flag names from the argparse definitions of the three scripts).
const P2V011_PREVIOUS_RESULT = `--previous-result ${p2v011Ev('previous-result.json')} --previous-result-sha256 ${P2V011_SHA}`;
const P2V011_VERIFICATION_PLAN = '.agents/plans/demo/verification-plan.md';
const P2V011_IMPACT = `--impact-handoff ${p2v011Ev('impact-handoff.json')}`;
const P2V011_TRIGGERS = `--trigger-evaluation ${p2v011Ev('trigger-evaluation.json')}`;
const P2V011_VALIDATE_STATE = `python .agents/scripts/validate_runtime_state.py --state ${P2V011_STATE}`;
const P2V011_VALIDATE_DISPATCH = 'python .agents/scripts/validate_subagent_dispatch.py --root .'
  + ` --runtime ${P2V011_STATE} --dispatch ${p2v011Ev('dispatch.json')}`;
function p2v011Admitted() {
  const forms = {
    'scope-plan': p2v011Phase('scope-plan', '--implementation-plan .agents/plans/demo/implementation-plan.md',
      '--planned-path src/a.py'),
    'scope-plan repeated paths and controls': p2v011Phase('scope-plan',
      '--implementation-plan .agents/plans/demo/implementation-plan.md', '--planned-path src/a.py',
      '--planned-path src/b.py', '--control-path src/app.py', '--control-path src/other.py'),
    'scope-plan quoted path with a space': p2v011Phase('scope-plan',
      '--implementation-plan .agents/plans/demo/implementation-plan.md', '--planned-path "docs/my note.md"'),
    'core-complete': p2v011Phase('core-complete'),
    'helper validate_runtime_state': P2V011_VALIDATE_STATE,
    'helper validate_subagent_dispatch': P2V011_VALIDATE_DISPATCH,
    'helper reconcile': P2V011_RECONCILE,
    'helper reconcile paired previous-result': `${P2V011_RECONCILE} ${P2V011_PREVIOUS_RESULT}`,
    'helper build_test_execution_plan': P2V011_BUILD,
    'helper build_test_execution_plan verification-plan-ref': `${P2V011_BUILD} --verification-plan-ref ${P2V011_VERIFICATION_PLAN}`,
    'helper build_test_execution_plan impact-handoff': `${P2V011_BUILD} ${P2V011_IMPACT}`,
    'helper build_test_execution_plan trigger-evaluation': `${P2V011_BUILD} ${P2V011_TRIGGERS}`,
    'helper build_test_execution_plan all optional flags': `${P2V011_BUILD} --verification-plan-ref ${P2V011_VERIFICATION_PLAN} ${P2V011_IMPACT} ${P2V011_TRIGGERS}`,
    'scope-plan verification-revision': p2v011Phase('scope-plan',
      '--implementation-plan .agents/plans/demo/implementation-plan.md', '--planned-path src/a.py',
      `--verification-revision ${p2v011Ev('verification-revision.json')}`),
    'scope-plan with every optional flag': p2v011Phase('scope-plan',
      '--implementation-plan .agents/plans/demo/implementation-plan.md', '--planned-path src/a.py',
      '--control-path src/app.py',
      `--verification-revision ${p2v011Ev('verification-revision.json')}`),
  };
  for (const phase of ['activation-plan', 'activation-intent', 'core-prepare', 'core-review-prepare'])
    forms[phase] = p2v011Phase(phase, P2V011_REQUEST);
  for (const operation of P2V011_PREFLIGHT_OPERATIONS) {
    forms[`core-request-build ${operation}`] = p2v011Phase('core-request-build', P2V011_REQUEST,
      `--preflight-operation ${operation}`, `--expected-state-sha256 ${P2V011_SHA}`);
    forms[`core-request-preflight ${operation}`] = p2v011Phase('core-request-preflight', P2V011_REQUEST,
      `--preflight-operation ${operation}`);
  }
  return forms;
}
function p2v011Seed(f, { runtime = true } = {}) {
  const files = {};
  if (runtime) files[P2V011_STATE] = '{}\n';
  for (const name of runtime ? ['core-request.json', 'intent.json', 'baseline.json',
    'test-plan.json', 'implementation-report.md', 'dispatch.json', 'verification-revision.json', 'previous-result.json',
    'impact-handoff.json', 'trigger-evaluation.json'] : []) files[p2v011Ev(name)] = '{}\n';
  for (const script of ['knowledge_runtime', 'validate_runtime_state', 'validate_subagent_dispatch',
    'check_knowledge_targets', 'build_test_execution_plan', 'check_stage_clock', 'check_dispatch_return'])
    files[`.agents/scripts/${script}.py`] = '# fixture\n';
  files['.agents/plans/demo/implementation-plan.md'] = '# plan\n';
  files[P2V011_VERIFICATION_PLAN] = '# verification\n';
  files['docs/my note.md'] = 'note\n';
  for (const [ref, content] of Object.entries(files))
    if (!fs.existsSync(path.join(f.root, ref))) f.write(ref, content);
  return Object.keys(files).map(ref => [ref, fs.readFileSync(path.join(f.root, ref))]);
}
const p2v011Unchanged = (f, seeded) => seeded.forEach(([ref, bytes]) =>
  assert.deepEqual(fs.readFileSync(path.join(f.root, ref)), bytes, `fixture ${ref} must never be changed`));

test('p2-v015: main admits every exact DEC-004 checkpoint command', t => {
  const f = p2v015Root(t);
  const seeded = p2v011Seed(f);
  const guard = f.guard();
  const main = f.main();
  const refused = Object.entries(p2v011Admitted())
    .map(([label, command]) => [label, command, guard.guardWrite({ toolName: 'bash', input: { command } }, main)])
    .filter(([, , verdict]) => verdict?.block === true)
    .map(([label, , verdict]) => `${label}: ${verdict.reason}`);
  assert.deepEqual(refused, [],
    'Phase 2 behavior missing: main must admit each exact DEC-004 checkpoint command, refused: ' + refused.length);
  p2v011Unchanged(f, seeded);
});

test('p2-v015: every near-miss of a DEC-004 checkpoint command is refused as a whole call', t => {
  const f = p2v015Root(t);
  const seeded = p2v011Seed(f);
  const guard = f.guard();
  const main = f.main();
  const home = P2V011_RUNTIME_SCRIPT;
  const history = p2v011Phase('core-complete');
  const absolute = file => path.join(f.root, file).replaceAll('\\', '/');
  const near = {
    'arbitrary read of state': `cat ${P2V011_STATE}`,
    'arbitrary read through python': `python -c "print(open('${P2V011_STATE}').read())"`,
    'inline python naming the state as an operand': `python -c "pass" ${P2V011_STATE}`,
    'arbitrary write': `printf x > ${P2V011_STATE}`,
    'lookalike script': history.replace('knowledge_runtime.py', 'knowledge_runtime_copy.py'),
    'basename only': history.replace('.agents/scripts/', ''),
    'wrong cwd': `cd src && ${history}`,
    'wrong root': history.replace('--root .', '--root src'),
    'parent root': history.replace('--root .', '--root ..'),
    'junction state': history.replace(P2V011_STATE, 'src/rt-alias/wf-linked.json'),
    'case alias state': history.replace(P2V011_STATE, '.AGENTS/Orchestration/RUNTIME/wf-x.json'),
    'traversal state': history.replace(P2V011_STATE, `src/../${P2V011_STATE}`),
    'absolute state': history.replace(P2V011_STATE, absolute(P2V011_STATE)),
    'linked worktree state': history.replace(P2V011_STATE, path.join(f.linkedRuntime, 'wf-linked.json').replaceAll('\\', '/')),
    'foreign workflow evidence': p2v011Phase('core-prepare', `--core-request ${P2V015_RUNTIME}/wf-other-evidence/core-request.json`),
    'evidence outside the evidence slot': p2v011Phase('core-prepare', '--core-request docs/my-request.json'),
    'extra operand': `${history} extra`,
    'request on a requestless phase': p2v011Phase('core-complete', P2V011_REQUEST),
    'missing root': history.replace(' --root .', ''),
    'missing phase': history.replace(' --phase core-complete', ''),
    'retired core-history phase': p2v011Phase('core-history'),
    'duplicate phase': `${history} --phase core-complete`,
    'abbreviated state': history.replace('--state', '--sta'),
    'abbreviated phase': history.replace('--phase', '--pha'),
    'abbreviated request': p2v011Phase('core-prepare', P2V011_REQUEST.replace('--core-request', '--core-req')),
    'unsupported preflight operation': p2v011Phase('core-request-preflight', P2V011_REQUEST,
      '--preflight-operation core-resolve'),
    'build with output': `${P2V011_BUILD} --output ${p2v011Ev('draft.json')}`,
    'build with abbreviated output': `${P2V011_BUILD} --outp ${p2v011Ev('draft.json')}`,
    'build with shorter abbreviation': `${P2V011_BUILD} --out ${p2v011Ev('draft.json')}`,
    'state validator candidate mode': `${P2V011_VALIDATE_STATE} --candidate ${p2v011Ev('state.json')}`,
    'dispatch validator foreign dispatch': P2V011_VALIDATE_DISPATCH.replace(p2v011Ev('dispatch.json'),
      `${P2V015_RUNTIME}/wf-other-evidence/dispatch.json`),
    'reconcile for another phase': P2V011_RECONCILE.replace('--phase result', '--phase index'),
    'reconcile previous-result without its sha': `${P2V011_RECONCILE} --previous-result ${p2v011Ev('previous-result.json')}`,
    'reconcile previous-result sha without its ref': `${P2V011_RECONCILE} --previous-result-sha256 ${P2V011_SHA}`,
    'reconcile foreign previous-result': `${P2V011_RECONCILE} --previous-result ${P2V015_RUNTIME}/wf-other-evidence/previous.json --previous-result-sha256 ${P2V011_SHA}`,
    'reconcile abbreviated previous-result': `${P2V011_RECONCILE} --previous-res ${p2v011Ev('previous-result.json')} --previous-result-sha256 ${P2V011_SHA}`,
    'reconcile duplicate previous-result pair': `${P2V011_RECONCILE} ${P2V011_PREVIOUS_RESULT} ${P2V011_PREVIOUS_RESULT}`,
    'build runtime-state without its sha': P2V011_BUILD.replace(` --runtime-state-sha256 ${P2V011_SHA}`, ''),
    'build runtime-state sha without its state': P2V011_BUILD.replace(` --runtime-state ${P2V011_STATE}`, ''),
    'build foreign impact-handoff': `${P2V011_BUILD} --impact-handoff ${P2V015_RUNTIME}/wf-other-evidence/impact.json`,
    'build foreign trigger-evaluation': `${P2V011_BUILD} --trigger-evaluation ${P2V015_RUNTIME}/wf-other-evidence/triggers.json`,
    'build abbreviated impact-handoff': `${P2V011_BUILD} --impact-h ${p2v011Ev('impact-handoff.json')}`,
    'build duplicate verification-plan-ref': `${P2V011_BUILD} --verification-plan-ref ${P2V011_VERIFICATION_PLAN} --verification-plan-ref ${P2V011_VERIFICATION_PLAN}`,
    'scope-plan verification-revision outside the evidence slot': p2v011Phase('scope-plan',
      '--implementation-plan .agents/plans/demo/implementation-plan.md', '--planned-path src/a.py',
      '--verification-revision docs/my-request.json'),
    'scope-plan foreign verification-revision': p2v011Phase('scope-plan',
      '--implementation-plan .agents/plans/demo/implementation-plan.md', '--planned-path src/a.py',
      `--verification-revision ${P2V015_RUNTIME}/wf-other-evidence/revision.json`),
    'verification-revision on another phase': p2v011Phase('core-complete',
      `--verification-revision ${p2v011Ev('verification-revision.json')}`),
    'clock check with a runtime path': `python .agents/scripts/check_stage_clock.py --root . --workflow-id wf-x --json --state ${P2V011_STATE}`,
    'stdout redirect': `${history} > out.txt`,
    'attached redirect': `${history} >out.txt`,
    'append redirect': `${history} >> out.txt`,
    'stderr redirect': `${history} 2>err.txt`,
    'input redirect': `${history} < ${p2v011Ev('core-request.json')}`,
    'pipe to tee': `${history} | tee out.txt`,
    'semicolon second access': `${history}; cat ${P2V011_STATE}`,
    'newline second access': `${history}\ncat ${P2V011_STATE}`,
    'and second access': `${history} && cat ${P2V011_STATE}`,
    'or second access': `${history} || cat ${P2V011_STATE}`,
    'command substitution': `echo $(${history})`,
    'backtick substitution': `echo \`${history}\``,
    'bash wrapper': `bash -c '${history}'`,
    'env wrapper': `env ${history}`,
    'inline code': `python -c "import knowledge_runtime"`,
    'host server': `${home} --host-server`,
    'host operation': `${home} --host-operation inspect`,
  };
  for (const phase of ['arm', 'resolve', 'commit', 'bootstrap', 'verify', 'core-finalize', 'unknown-phase'])
    near[`phase ${phase}`] = p2v011Phase(phase);
  const admitted = Object.entries(near)
    .filter(([, command]) => guard.guardWrite({ toolName: 'bash', input: { command } }, main)?.block !== true)
    .map(([label]) => label);
  assert.deepEqual(admitted, [], 'every near-miss must be refused in full, never admitted');
  for (const [label, command] of Object.entries(near)) {
    const verdict = guard.guardWrite({ toolName: 'bash', input: { command } }, main);
    assert.equal(verdict.input, undefined, `${label}: a refused call must not be rewritten`);
    assert.match(verdict.reason, /runtime|host|bridge|internal/i, `${label}: the refusal must name the policy`);
  }
  // ID-only polling and ordinary non-runtime commands stay open.
  for (const command of ['python .agents/scripts/check_stage_clock.py --root . --workflow-id wf-x --json',
    'python .agents/scripts/check_dispatch_return.py --root . --workflow-id wf-x --json', 'git status --short'])
    p2v015Allowed(guard.guardWrite({ toolName: 'bash', input: { command } }, main), `ordinary ${command}`);
  p2v011Unchanged(f, seeded);
});

// A registered worktree nested below the attached checkout: its runtime has no `.agents/...` prefix here.
function preO010Fixture(t) {
  const f = p2v015Root(t);
  const seeded = p2v011Seed(f);
  f.git(['worktree', 'add', '-q', '-b', 'pre-o-010-nested', path.join(f.root, 'nested')]);
  const runtime = `nested/${P2V015_RUNTIME}`;
  for (const ref of [`${runtime}/wf-nested.json`, `${runtime}/wf-nested-evidence/plan.json`, 'nested/src/ordinary.py'])
    f.write(ref, '{}\n');
  const guard = f.guard();
  const main = f.main();
  const check = command => guard.guardWrite({ toolName: 'bash', input: { command } }, main);
  const build = plan => P2V011_BUILD.replace(`--plan ${p2v011Ev('test-plan.json')}`, `--plan ${plan}`);
  const scope = planned => p2v011Phase('scope-plan',
    '--implementation-plan .agents/plans/demo/implementation-plan.md', `--planned-path ${planned}`);
  return { f, seeded, runtime, check, build, scope };
}

test('pre-o-010: nested worktree runtime operands refuse the whole checkpoint call', t => {
  const { f, seeded, runtime, check, build, scope } = preO010Fixture(t);
  const hits = {
    'build --plan nested evidence': build(`${runtime}/wf-nested-evidence/plan.json`),
    'scope-plan --planned-path nested state': scope(`${runtime}/wf-nested.json`),
  };
  const admitted = Object.entries(hits).filter(([, command]) => {
    const verdict = check(command);
    return !(verdict?.block === true && verdict.input === undefined
      && /commands may not name workflow runtime state of any worktree/.test(verdict.reason));
  }).map(([label]) => label);
  assert.deepEqual(admitted, [], 'nested runtime operands must refuse the whole call');
  p2v011Unchanged(f, seeded);
});

test('REQ-004: a failed worktree inventory refuses the checkpoint call', t => {
  const { f, seeded, check, scope } = preO010Fixture(t);
  const command = scope('nested/src/ordinary.py');
  p2v015Allowed(check(command), 'control with a working inventory');
  // GIT_CONFIG_COUNT without its key makes `git worktree list` fail for a reason other than "not a repository".
  const saved = process.env.GIT_CONFIG_COUNT;
  process.env.GIT_CONFIG_COUNT = '1';
  try {
    const verdict = check(command);
    assert.equal(verdict?.block, true, 'a failed inventory must refuse the checkpoint call');
    assert.equal(verdict.input, undefined, 'the whole call is refused');
    // Without the exception the call falls back to the ordinary shell policy, which refuses it for its state operand.
    assert.match(verdict.reason, /commands may not name workflow runtime state of any worktree/);
  } finally {
    if (saved === undefined) delete process.env.GIT_CONFIG_COUNT; else process.env.GIT_CONFIG_COUNT = saved;
  }
  p2v015Allowed(check(command), 'the inventory works again');
  p2v011Unchanged(f, seeded);
});

test('pre-o-010: ordinary, proposed and designated operands stay admitted beside a nested worktree', t => {
  const { f, seeded, check, build, scope } = preO010Fixture(t);
  for (const [label, command] of Object.entries({
    'designated evidence plan': P2V011_BUILD,
    'ordinary nested file': build('nested/src/ordinary.py'),
    'ordinary planned path': scope('nested/src/ordinary.py'),
    'proposed missing path': scope('nested/src/missing.py'),
  })) p2v015Allowed(check(command), label);
  p2v011Unchanged(f, seeded);
});

test('p2-v015: a declared implementer at configured full may name runtime in checkpoint commands', async t => {
  const f = p2v016Root(t);
  const seeded = p2v011Seed(f, { runtime: false });
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line('src/a.py'))]);
  p2v016Admitted(d, 'implementer batch');
  const writer = await p2v016Start(f, guard, d, 0, 'p2v011-writer');
  for (const [form, command] of Object.entries(p2v011Admitted()))
    p2v016Open(guard.guardWrite({ toolName: 'bash', input: { command } }, writer.ctx), `implementer checkpoint ${form}`);
  for (const command of p2v017Bridges)
    expectScopeBlock(guard.guardWrite({ toolName: 'bash', input: { command } }, writer.ctx), /main host operation/,
      `writer bash ${command}`);
  p2v011Unchanged(f, seeded);
});

test('p2-v015: an admitted external tester at configured full may name runtime in checkpoint and test commands', async t => {
  const f = p2v016Root(t);
  const seeded = p2v011Seed(f, { runtime: false });
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [p2v016Task('tester', p2v016Line('tests/test_probe.mjs'))]);
  p2v016Admitted(d, 'tester batch');
  const tester = await p2v016Start(f, guard, d, 0, 'p2v011-tester');
  for (const [form, command] of Object.entries(p2v011Admitted()))
    p2v016Open(guard.guardWrite({ toolName: 'bash', input: { command } }, tester.ctx), `tester checkpoint ${form}`);
  for (const command of p2v017Commands)
    p2v016Open(guard.guardWrite({ toolName: 'bash', input: { command } }, tester.ctx), `tester bash ${command}`);
  for (const command of p2v017Bridges)
    expectScopeBlock(guard.guardWrite({ toolName: 'bash', input: { command } }, tester.ctx), /main host operation/,
      `tester bash ${command}`);
  p2v011Unchanged(f, seeded);
});

test('p2-v015: opaque mutations without a bound preview and MCP, xd and IntelliJ wrappers are refused', t => {
  const f = p2v015Root(t);
  const guard = f.guard();
  const main = f.main();
  const opaque = [
    ['lsp code_actions apply', { toolName: 'lsp', input: { action: 'code_actions', file: 'src/app.py', line: 1, apply: true, query: 'import' } }],
    ['lsp rename without preview', { toolName: 'lsp', input: { action: 'rename', file: 'src/app.py', line: 1, symbol: 'value', new_name: 'v' } }],
    ['mcp intellij rename refactoring', { toolName: 'mcp__intellij_rename_refactoring',
      input: { pathInProject: 'src/app.py', symbolName: 'value', newName: 'v' } }],
    ['mcp intellij reformat', { toolName: 'mcp__intellij_reformat_file', input: { path: 'src/app.py' } }],
    ['xd intellij rename refactoring', { toolName: 'write', input: { path: 'xd://mcp__intellij_rename_refactoring',
      content: JSON.stringify({ pathInProject: 'src/app.py', symbolName: 'value', newName: 'v' }) } }],
    ['xd unknown mutating device', { toolName: 'write', input: { path: 'xd://mcp__intellij_execute_run_configuration',
      content: '{}' } }],
  ];
  for (const [label, event] of opaque)
    p2v015Denied(guard.guardWrite(event, main), /preview|opaque|undetermined|determin/i, label);
  // An adapter that names its file is judged by the resolved target.
  p2v015Denied(guard.guardWrite({ toolName: 'mcp__intellij_replace_text_in_file',
    input: { pathInProject: `${P2V015_RUNTIME}/wf-x.json`, oldText: '{}', newText: '[]' } }, main),
  /runtime/i, 'mcp intellij replace_text_in_file in runtime');
  p2v015Denied(guard.guardWrite({ toolName: 'mcp__intellij_create_new_file',
    input: { pathInProject: 'src/rt-alias/not-yet/new.json', text: '{}' } }, main),
  /runtime/i, 'mcp intellij create_new_file through a junction into runtime');
  p2v015Allowed(guard.guardWrite({ toolName: 'mcp__intellij_replace_text_in_file',
    input: { pathInProject: 'src/app.py', oldText: 'value', newText: 'v' } }, main), 'mcp intellij replace_text_in_file outside runtime');
  // Read-only adapter calls stay open.
  for (const event of [
    { toolName: 'mcp__intellij_get_file_text_by_path', input: { pathInProject: 'src/app.py' } },
    { toolName: 'mcp__codegraph_explore', input: { query: 'x' } },
    { toolName: 'write', input: { path: 'xd://mcp__codegraph_explore', content: '{}' } },
  ]) p2v015Allowed(guard.guardWrite(event, main), `read-only ${event.toolName}`);
});

test('p2-v015: main cannot reach the internal host through shell, python or bridge entrypoints', t => {
  const f = p2v015Root(t);
  const guard = f.guard();
  const main = f.main();
  for (const command of [
    'python .agents/scripts/knowledge_runtime.py --host-server',
    'python .agents/scripts/knowledge_runtime.py --host-operation inspect',
    'python -c "import knowledge_operations"',
    'python -m knowledge_operations',
    'python .agents/scripts/runtime_state_publication.py',
    'python .agents/scripts/knowledge_transition.py',
  ]) p2v015Denied(guard.guardWrite({ toolName: 'bash', input: { command } }, main), /host|bridge|internal/i,
    `main bash ${command}`);
  p2v015Denied(guard.guardWrite({ toolName: 'python',
    input: { code: 'import knowledge_operations\nknowledge_operations.main()' } }, main), /host|bridge|internal/i,
  'main python import of a host module');
  p2v015Allowed(guard.guardWrite({ toolName: 'bash',
    input: { command: 'python .agents/scripts/knowledge_runtime.py --help' } }, main), 'host help text');
});

test('p2-v015: child writers keep role, scope and bridge limits while main is unrestricted', t => {
  const f = p2v015Root(t);
  const guard = f.guard();
  const impl = scopeChildCtx(f, 'implementer', 'p2v015-impl', f.session('p2v015-impl'));
  expectScopeBlock(guard.guardWrite({ toolName: 'write', input: { path: 'src/app.py', content: 'x' } }, impl), null,
    'ungranted implementer write');
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: `${P2V015_RUNTIME}/wf-x.json`, content: 'x' } }, impl), null, 'implementer runtime write');
  expectScopeBlock(guard.guardWrite({ toolName: 'bash',
    input: { command: 'python -c "import knowledge_operations"' } }, impl), /main host operation/,
  'implementer host bridge');
});

// VP-016 / VP-017 / REQ-012 (AC32a, AC32b): without a grant, every writer that main
// dispatches outside a workflow declares exactly one `TARGETS:` line. The host judges
// the whole batch at before_subagent_spawn from the text main sent at tool_call, binds
// role (from `agent`) and exact files per native start/session, and a refusal starts
// nothing. Grant tools are gone; a tester runs its tests through plain bash.
const p2v016Files = () => ({
  ...scopeDefaultFiles(),
  '.agents/tests/test_a.py': 'import unittest\n',
  '.agents/plans/demo/spec.md': '# demo spec\n',
  // Next.js routes: brackets are ordinary characters; `i` and `d` are what a character class would hit.
  'src/app/[id]/page.tsx': 'export {};\n',
  'src/app/[id]/page-view.tsx': 'export {};\n',
  'src/app/[...slug]/page.tsx': 'export {};\n',
  'src/app/[[...slug]]/page.tsx': 'export {};\n',
  'src/app/i/page.tsx': 'export {};\n',
  'src/pages/[id].tsx': 'export {};\n',
  'src/pages/[id].view.tsx': 'export {};\n',
  'src/pages/i.tsx': 'export {};\n',
  'src/pages/d.view.tsx': 'export {};\n',
});
function p2v016Root(t, { workflow = false, prepare } = {}) {
  const f = scopeRoot(t, { files: p2v016Files(), prepare });
  if (workflow) scopeWorkflow(f, { id: 'wf-p2-v016' });
  return f;
}
// Prefix-only Markdown documents. Seeded per test, not in p2v016Files: the VP-001
// case aliases (docs/Test_Guide.MD) must not share a root with docs/test_guide.md.
const p2v016Docs = ['docs/test_guide.md', 'docs/test_notes.md'];
const p2v016Seed = (f, refs) => refs.forEach(ref => f.write(ref, '# seed\n'));
const p2v016Documents = ['.agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md', 'docs/test_guide.md',
  'docs/Test_Guide.MD', 'docs/TeSt_Mixed.Md'];
const p2v016Tests = ['tests/test_notes.md', 'tests/README.md', 'test/test_notes.md', '__tests__/test_notes.md',
  'spec/test_notes.md', 'specs/test_notes.md', 'docs/a.test.md', 'docs/test_a.spec.md', 'src/test_login.py',
  'src/Test_Login.cs', 'src/test_x.py', 'src/Test_X.cs', 'docs/test_x.md.py'];
const p2v016Plan = '.agents/plans/p/test_notes.md';
const p2v016Line = (...refs) => 'TARGETS: ' + refs.join(', ');
function p2v016Task(agent, line, { eol = '\n', tail = true } = {}) {
  const rows = ['Assignment body'];
  for (const row of [].concat(line ?? [])) rows.push(row);
  if (tail) rows.push('Return a summary');
  return { agent, task: rows.join(eol) };
}
let p2v016Seq = 0;
// Drives the exact hook order of a native `task` call: tool_call, then one
// before_subagent_spawn per item. `afterBefore` can alter the caller's task objects.
async function p2v016Dispatch(f, guard, tasks, { afterBefore } = {}) {
  const callId = `p2v016-call-${++p2v016Seq}`;
  const main = f.main({ hasUI: false, ui: undefined });
  const input = { tasks: tasks.map(task => ({ ...task })) };
  const before = guard.before({ toolName: 'task', toolCallId: callId, input }, main);
  afterBefore?.(input);
  const spawns = [];
  for (const [index, task] of tasks.entries())
    spawns.push(await guard.spawn({ parentToolCallId: callId, itemIndex: index, agent: task.agent,
      invocationKind: 'task' }, main));
  return { callId, main, before, spawns, input, tasks };
}
function p2v016Admitted(d, label) {
  assert.notEqual(d.before?.block, true,
    `Phase 2 behavior missing: ${label} must pass tool_call with no grant, UI or marker: ${d.before?.reason}`);
  for (const [index, spawn] of d.spawns.entries())
    assert.notEqual(spawn?.block, true,
      `Phase 2 behavior missing: ${label} item ${index} must be admitted at before_subagent_spawn: ${spawn?.reason}`);
  const rewritten = JSON.stringify(d.before?.input ?? {});
  assert.doesNotMatch(rewritten, /DIRECT_SCOPE|PLAN_SCOPE|authorize_scope|verify_scope/,
    `${label}: the dispatch must not carry grant markers or grant tools`);
}
async function p2v016Start(f, guard, d, index, childId) {
  const role = d.tasks[index].agent, sessionFile = f.session(childId);
  assert.notEqual(d.spawns[index]?.block, true,
    `Phase 2 behavior missing: ${role} item ${index} must be admitted before its native start: ${d.spawns[index]?.reason}`);
  const lifecycle = { parentToolCallId: d.callId, index, status: 'started', agent: role, id: childId, sessionFile };
  await guard.lifecycle(lifecycle);
  return { sessionFile, lifecycle, ctx: scopeChildCtx(f, role, childId, sessionFile) };
}
const p2v016Write = (guard, child, ref, tool = 'write') =>
  guard.guardWrite({ toolName: tool, input: { path: ref, content: 'changed\n' } }, child.ctx);
const p2v016Open = (result, label) => assert.notEqual(result?.block, true,
  `Phase 2 behavior missing: ${label} must be writable: ${result?.reason}`);
// A refusal covers the whole batch: no item (not even the valid first writer) starts
// or writes, and the reason names the item, the cause and how to fix `TARGETS:`.
function p2v016Refused(f, guard, d, label, { item, reason }) {
  for (const [index, spawn] of d.spawns.entries())
    assert.equal(spawn?.block, true,
      `Phase 2 behavior missing: ${label}: item ${index} must not spawn when any item is invalid`);
  const verdict = [d.before, ...d.spawns].find(v => v?.block === true);
  assert.ok(verdict, `Phase 2 behavior missing: ${label} must be refused`);
  const text = verdict.reason;
  // A batch-level conflict (live workflow) has no offending item or TARGETS fix.
  if (item !== null) {
    assert.match(text, /TARGETS:/, `${label}: refusal must explain how to correct the TARGETS: line: ${text}`);
    assert.match(text, new RegExp(`\\b(?:item|task)s?\\s*(?:index\\s*)?(?:#|\\[)?\\s*(?:${item}|${item + 1})\\b`, 'i'),
      `${label}: refusal must identify the offending item: ${text}`);
  }
  assert.match(text, reason, `${label}: refusal must give the cause: ${text}`);
  // Nothing was bound: a child that appears anyway cannot write the valid first target.
  const stray = scopeChildCtx(f, d.tasks[0].agent, 'p2v016-stray-' + d.callId, f.session('p2v016-stray-' + d.callId));
  expectScopeBlock(guard.guardWrite({ toolName: 'write', input: { path: 'src/e.py', content: 'x\n' } }, stray), null,
    `${label}: write after refusal`);
  assert.equal(fs.readFileSync(path.join(f.root, 'src/e.py'), 'utf8'), 'e = 1\n');
}

test('p2-v016: a valid main batch with LF TARGETS lines is admitted without grant, UI or marker', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('code_reviewer', null),
    p2v016Task('implementer', p2v016Line('src/a.py', 'src/my file.py')),
    p2v016Task('tester', p2v016Line('.agents/tests/test_a.py', 'tests/test_probe.mjs')),
  ]);
  p2v016Admitted(d, 'valid reader + implementer + tester batch');
  await p2v016Start(f, guard, d, 0, 'p2v016-reader');
  await p2v016Start(f, guard, d, 1, 'p2v016-impl');
  await p2v016Start(f, guard, d, 2, 'p2v016-tester');
});

test('p2-v016: worker and planner declarations are admitted for their own path kinds', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('worker', p2v016Line('docs/note.md')),
    p2v016Task('planner', p2v016Line('.agents/plans/demo/spec.md')),
  ]);
  p2v016Admitted(d, 'worker + planner batch');
  const worker = await p2v016Start(f, guard, d, 0, 'p2v016-worker');
  const planner = await p2v016Start(f, guard, d, 1, 'p2v016-planner');
  p2v016Open(p2v016Write(guard, worker, 'docs/note.md'), 'worker declared file');
  expectScopeBlock(p2v016Write(guard, worker, 'docs/other.md'), null, 'worker undeclared file');
  p2v016Open(p2v016Write(guard, planner, '.agents/plans/demo/spec.md'), 'planner declared plan');
  expectScopeBlock(p2v016Write(guard, planner, 'src/a.py'), null, 'planner production file');
});

for (const role of ['implementer', 'worker']) for (const ref of p2v016Documents) {
  test(`p2-v016: ${role} is admitted for the prefix-only Markdown document ${ref}`, async t => {
    const f = p2v016Root(t);
    const guard = f.guard();
    const d = await p2v016Dispatch(f, guard, [p2v016Task(role, p2v016Line(ref))]);
    p2v016Admitted(d, `${role} ${ref}`);
    await p2v016Start(f, guard, d, 0, 'p2v016-document');
  });
}

test('p2-v016: test paths stay with the tester and a test_ plan file stays with the planner', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('tester', p2v016Line(...p2v016Tests)),
    p2v016Task('planner', p2v016Line(p2v016Plan)),
  ]);
  p2v016Admitted(d, 'tester test paths + planner plan');
  await p2v016Start(f, guard, d, 0, 'p2v016-kind-tester');
  await p2v016Start(f, guard, d, 1, 'p2v016-kind-planner');
});

test('p2-v016: readers need no TARGETS line, even beside a live workflow', async t => {
  const f = p2v016Root(t, { workflow: true });
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('code_reviewer', null),
    p2v016Task('explorer', null),
  ]);
  p2v016Admitted(d, 'reader-only batch');
  const reviewer = await p2v016Start(f, guard, d, 0, 'p2v016-ro-reviewer');
  expectScopeBlock(p2v016Write(guard, reviewer, 'src/a.py'), null, 'reader write');
});

test('p2-v016: declared files bind role-correct pinned files; everything else is refused', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('implementer', p2v016Line('src/a.py', 'src/my file.py')),
    p2v016Task('tester', p2v016Line('.agents/tests/test_a.py', 'tests/test_probe.mjs')),
  ]);
  p2v016Admitted(d, 'declared batch');
  const impl = await p2v016Start(f, guard, d, 0, 'p2v016-bind-impl');
  const tester = await p2v016Start(f, guard, d, 1, 'p2v016-bind-tester');
  p2v016Open(p2v016Write(guard, impl, 'src/a.py', 'edit'), 'implementer src/a.py');
  p2v016Open(p2v016Write(guard, impl, 'src/my file.py'), 'implementer new file with a space');
  p2v016Open(p2v016Write(guard, impl, path.join(f.root, 'src/a.py')), 'implementer absolute declared path');
  for (const ref of ['src/b.py', '.agents/tests/test_a.py', 'tests/test_probe.mjs', '.agents/orchestration/runtime/x',
    '.agents/orchestration/runtime/wf-p2-v016-evidence/x.json', 'docs/note.md'])
    expectScopeBlock(p2v016Write(guard, impl, ref), null, `implementer undeclared ${ref}`);
  p2v016Open(p2v016Write(guard, tester, '.agents/tests/test_a.py'), 'tester declared test');
  p2v016Open(p2v016Write(guard, tester, 'tests/test_probe.mjs', 'edit'), 'tester declared mjs test');
  for (const ref of ['src/a.py', 'tests/test_other.mjs', '.agents/orchestration/runtime/x'])
    expectScopeBlock(p2v016Write(guard, tester, ref), null, `tester undeclared ${ref}`);
});

test('p2-v016: a CRLF TARGETS line parses without a stray carriage return', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('implementer', p2v016Line('src/a.py', 'src/my file.py'), { eol: '\r\n' }),
  ]);
  p2v016Admitted(d, 'CRLF batch');
  const impl = await p2v016Start(f, guard, d, 0, 'p2v016-crlf');
  p2v016Open(p2v016Write(guard, impl, 'src/a.py'), 'CRLF first target');
  p2v016Open(p2v016Write(guard, impl, 'src/my file.py'), 'CRLF last target without a stray CR');
  expectScopeBlock(p2v016Write(guard, impl, 'src/b.py'), null, 'CRLF undeclared target');
});

test('p2-v016: a TARGETS glob binds the files that exist at dispatch, not later matches', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('implementer', p2v016Line('src/a*.py'), { tail: false }),
  ]);
  p2v016Admitted(d, 'glob batch with the line last and unterminated');
  const impl = await p2v016Start(f, guard, d, 0, 'p2v016-glob');
  p2v016Open(p2v016Write(guard, impl, 'src/a.py'), 'glob match src/a.py');
  p2v016Open(p2v016Write(guard, impl, 'src/app.py'), 'glob match src/app.py');
  f.write('src/ab.py', 'late = 1\n');
  expectScopeBlock(p2v016Write(guard, impl, 'src/ab.py'), null, 'file created after dispatch that now matches the glob');
  expectScopeBlock(p2v016Write(guard, impl, 'src/b.py'), null, 'non-matching file');
});

for (const [name, refs, writable, late, refused, seed = []] of [
  ['exact bracket routes, one not yet created, bind only the named files',
    ['src/app/[id]/page.tsx', 'src/app/[...slug]/page.tsx', 'src/app/[[...slug]]/page.tsx', 'src/app/[id]/layout.tsx'],
    ['src/app/[id]/page.tsx', 'src/app/[...slug]/page.tsx', 'src/app/[[...slug]]/page.tsx', 'src/app/[id]/layout.tsx'],
    'src/app/[id]/loading.tsx', ['src/app/i/page.tsx', 'src/app/d/page.tsx', 'src/app/[id]/page-view.tsx']],
  ['a glob in a literal bracket directory binds only the dispatch-time matches', ['src/app/[id]/page*.tsx'],
    ['src/app/[id]/page.tsx', 'src/app/[id]/page-view.tsx'],
    'src/app/[id]/page-late.tsx', ['src/app/i/page.tsx', 'src/app/[...slug]/page.tsx']],
  ['brackets beside the one * in the final component are literal', ['src/pages/[id]*.tsx'],
    ['src/pages/[id].tsx', 'src/pages/[id].view.tsx'],
    'src/pages/[id].late.tsx', ['src/pages/i.tsx', 'src/pages/d.view.tsx', 'src/app/i/page.tsx']],
  ['an exact prefix-only Markdown declaration binds only that document', ['docs/test_guide.md'],
    ['docs/test_guide.md'], 'docs/test_late.md', ['docs/test_notes.md', 'docs/note.md'], p2v016Docs],
  ['a prefix-only Markdown glob binds only the dispatch-time matches', ['docs/test_*.md'],
    p2v016Docs, 'docs/test_late.md', ['docs/note.md', 'docs/other.md'], p2v016Docs],
]) {
  test(`p2-v016: ${name}`, async t => {
    const f = p2v016Root(t);
    p2v016Seed(f, seed);
    const guard = f.guard();
    const d = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line(...refs))]);
    p2v016Admitted(d, name);
    const impl = await p2v016Start(f, guard, d, 0, 'p2v016-bracket');
    for (const ref of writable) for (const tool of ['write', 'edit'])
      p2v016Open(p2v016Write(guard, impl, ref, tool), `${tool} ${ref}`);
    f.write(late, 'export {};\n');
    for (const ref of [late, ...refused]) for (const tool of ['write', 'edit'])
      expectScopeBlock(p2v016Write(guard, impl, ref, tool), null, `${tool} undeclared or late ${ref}`);
    const wrongRole = scopeChildCtx(f, 'tester', 'p2v016-bracket', impl.sessionFile);
    for (const tool of ['write', 'edit'])
      expectScopeBlock(p2v016Write(guard, { ctx: wrongRole }, writable[0], tool), null, `${tool} bound file under another role`);
  });
}

test('p2-v016: the binding is main\'s declaration from tool_call; later task text and a child redeclaration change nothing', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard,
    [p2v016Task('implementer', p2v016Line('src/a.py'))],
    { afterBefore: input => { input.tasks[0].task = p2v016Task('implementer', p2v016Line('src/b.py')).task; } });
  p2v016Admitted(d, 'declaration captured before the task text changes');
  const impl = await p2v016Start(f, guard, d, 0, 'p2v016-immutable');
  p2v016Open(p2v016Write(guard, impl, 'src/a.py'), 'declared target');
  expectScopeBlock(p2v016Write(guard, impl, 'src/b.py'), null, 'target from rewritten task text');
  guard.before({ toolName: 'task', toolCallId: 'p2v016-redeclare',
    input: { tasks: [p2v016Task('implementer', p2v016Line('src/b.py', 'src/c.py'))] } }, impl.ctx);
  expectScopeBlock(p2v016Write(guard, impl, 'src/b.py'), null, 'target from a child redeclaration');
  expectScopeBlock(p2v016Write(guard, impl, 'src/c.py'), null, 'second target from a child redeclaration');
  p2v016Open(p2v016Write(guard, impl, 'src/a.py'), 'declared target after the redeclaration attempt');
});

test('p2-v016: a swapped session or an unstarted child id inherits no declared target', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line('src/a.py'))]);
  p2v016Admitted(d, 'declared batch');
  const impl = await p2v016Start(f, guard, d, 0, 'p2v016-bound');
  p2v016Open(p2v016Write(guard, impl, 'src/a.py'), 'bound child');
  const swapped = scopeChildCtx(f, 'implementer', 'p2v016-bound', f.session('p2v016-other-session'));
  expectScopeBlock(guard.guardWrite({ toolName: 'write', input: { path: 'src/a.py', content: 'x\n' } }, swapped), null,
    'same child id on a different session file');
  const stranger = scopeChildCtx(f, 'implementer', 'p2v016-never-started', f.session('p2v016-never-started'));
  expectScopeBlock(guard.guardWrite({ toolName: 'write', input: { path: 'src/a.py', content: 'x\n' } }, stranger), null,
    'child id that never had a native start');
  const wrongRole = scopeChildCtx(f, 'tester', 'p2v016-bound', impl.sessionFile);
  expectScopeBlock(guard.guardWrite({ toolName: 'write', input: { path: 'src/a.py', content: 'x\n' } }, wrongRole), null,
    'bound child id and session under another role');
});

test('p2-v016: a terminal child loses its declared targets (late write)', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line('src/a.py'))]);
  p2v016Admitted(d, 'declared batch');
  const impl = await p2v016Start(f, guard, d, 0, 'p2v016-late');
  p2v016Open(p2v016Write(guard, impl, 'src/a.py'), 'live child');
  await guard.lifecycle({ ...impl.lifecycle, status: 'completed' });
  expectScopeBlock(p2v016Write(guard, impl, 'src/a.py'), null, 'write after the child completed');
  expectScopeBlock(p2v016Write(guard, impl, 'src/my file.py'), null, 'new file after the child completed');
});

test('p2-v016: a live non-terminal workflow refuses an external writer batch', async t => {
  const f = p2v016Root(t, { workflow: true });
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('implementer', p2v016Line('src/e.py')),
    p2v016Task('implementer', p2v016Line('src/a.py')),
  ]);
  p2v016Refused(f, guard, d, 'writers beside a running v6 workflow', { item: null, reason: /workflow/i });
});

test('p2-v016: the legacy DIRECT_SCOPE marker is no substitute for a TARGETS line', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('implementer', p2v016Line('src/e.py')),
    p2v016Task('implementer', 'DIRECT_SCOPE 00000000-0000-0000-0000-000000000000 1'),
  ]);
  p2v016Refused(f, guard, d, 'marker instead of TARGETS', { item: 1, reason: /missing|without|require|exactly one|TARGETS/i });
});

const p2v016Errors = [
  ['a writer without a TARGETS line', () => p2v016Task('implementer', null), /missing|without|no TARGETS|require|exactly one/i],
  ['two identical TARGETS lines', () => p2v016Task('implementer', [p2v016Line('src/a.py'), p2v016Line('src/a.py')]),
    /duplicate|more than one|multiple|exactly one|twice|repeated/i],
  ['a trailing comma', () => p2v016Task('implementer', 'TARGETS: src/a.py,'), /trailing|empty|comma|syntax|malformed|parse/i],
  ['an empty TARGETS list', () => p2v016Task('implementer', 'TARGETS:'), /empty|no target|at least one|syntax|malformed|parse|missing/i],
  ['a ../escape.py path', () => p2v016Task('implementer', p2v016Line('../escape.py')), /outside|escape|checkout|traversal|\.\./i],
  ['an absolute path outside the checkout', f => p2v016Task('implementer', p2v016Line(path.join(f.base, 'outside.py'))),
    /outside|checkout|absolute/i],
  ['a runtime path', () => p2v016Task('implementer', p2v016Line('.agents/orchestration/runtime/x')), /runtime/i],
  ['a tester targeting production src/a.py', () => p2v016Task('tester', p2v016Line('src/a.py')), /role|test/i],
  ['a tester targeting the src/**.py glob', () => p2v016Task('tester', p2v016Line('src/**.py')), /role|test|glob|pattern|unsupported|syntax/i],
  ['a tester targeting the unmatched glob src/missing*.py', () => p2v016Task('tester', p2v016Line('src/missing*.py')),
    /match|exist|role|test|glob/i],
  ['an implementer targeting the unmatched glob src/missing*.py', () => p2v016Task('implementer', p2v016Line('src/missing*.py')),
    /match|exist|no file|glob/i],
  ['an implementer targeting a test file', () => p2v016Task('implementer', p2v016Line('.agents/tests/test_a.py')),
    /role|test|production|path kind|wrong/i],
  ['a planner targeting production src/a.py', () => p2v016Task('planner', p2v016Line('src/a.py')), /role|plan|path kind|wrong/i],
  ['a tester targeting a production bracket route', () => p2v016Task('tester', p2v016Line('src/app/[id]/page.tsx')),
    /wrong path kind/i],
  ...p2v016Documents.map(ref => [`a tester targeting the Markdown document ${ref}`,
    () => p2v016Task('tester', p2v016Line(ref)), /wrong path kind/i]),
  ...[...p2v016Tests, p2v016Plan].map(ref => [`an implementer targeting the test or plan path ${ref}`,
    () => p2v016Task('implementer', p2v016Line(ref)), /wrong path kind/i]),
  ['a tester targeting the plan path', () => p2v016Task('tester', p2v016Line(p2v016Plan)), /wrong path kind/i],
  // Every earlier match is a production document; the refusal must name the test one.
  ['an implementer glob that also matches a .spec. document', f => {
    p2v016Seed(f, [...p2v016Docs, 'docs/test_z.spec.md']);
    return p2v016Task('implementer', p2v016Line('docs/test_*.md'));
  }, /docs\/test_z\.spec\.md.*wrong path kind/i],
  // Each pair is the same malformed ref without and with brackets, so a bracket refusal cannot stand in for the rule.
  ...[
    ['a star in a directory part', 'src/*/i/page.tsx', 'src/*/[id]/page.tsx', /unsupported glob pattern/i],
    ['two stars', 'src/app/i/p*g*.tsx', 'src/app/[id]/p*g*.tsx', /unsupported glob pattern/i],
    ['a question mark', 'src/app/i/pag?.tsx', 'src/app/[id]/pag?.tsx', /unsupported glob pattern/i],
    ['traversal', 'src/app/i/../i/page.tsx', 'src/app/[id]/../i/page.tsx', /traversal/i],
    ['a glob without a match', 'src/app/i/none*.tsx', 'src/app/[id]/none*.tsx', /matches no existing file/i],
  ].flatMap(([name, plain, bracket, reason]) => [plain, bracket].map(ref =>
    [`${name}: ${ref}`, () => p2v016Task('implementer', p2v016Line(ref)), reason])),
];
for (const [name, build, reason] of p2v016Errors) {
  test(`p2-v016: the whole batch is refused for ${name}`, async t => {
    const f = p2v016Root(t);
    const guard = f.guard();
    const d = await p2v016Dispatch(f, guard, [
      p2v016Task('implementer', p2v016Line('src/e.py')),
      build(f),
    ]);
    p2v016Refused(f, guard, d, name, { item: 1, reason });
  });
}

test('p2-v016: authorize_scope is neither a registered tool nor a guard operation', async () => {
  const names = await p2v016Registered();
  assert.equal(names.includes('authorize_scope'), false, 'Phase 2 behavior missing: authorize_scope tool must be removed');
  assert.equal('authorizeScope' in createCoreTaskGuard({}), false, 'Phase 2 behavior missing: grant confirmation entrypoint must be removed');
  for (const kept of ['create_workflow', 'put_evidence', 'inspect', 'submit', 'operation', 'tester_stage'])
    assert.ok(names.includes(kept), `${kept} stays a registered host tool`);
});

async function p2v016Registered() {
  const { default: gate } = await import('../../.omp/extensions/advisor-reconciliation-gate.mjs');
  const names = [];
  gate({ zod: g1ZodStub(), on: () => {}, events: { on: () => {} }, registerTool: tool => names.push(tool.name) });
  return names;
}

// S1: a planner writes only the plan files its TARGETS line declares, whatever the live workflow records.
const P2_PLAN_PKG = '.agents/plans/demo';
const P2_PLAN_SLOTS = ['spec', 'implementation_plan', 'tasks', 'verification_plan'];
const p2PlanSlotRefs = (pkg = P2_PLAN_PKG, slots = P2_PLAN_SLOTS) => Object.fromEntries(slots.map(slot =>
  [slot, `${pkg}/${slot === 'implementation_plan' ? 'implementation-plan' : slot === 'verification_plan' ? 'verification-plan' : slot}.md`]));
function p2PlanWorkflow(f, options = {}) {
  return scopeWorkflow(f, { id: 'wf-p2-plan', state: 'QUICK_PLANNING', agent: 'planner', previous: 'QUICK_ANALYSIS',
    ...options });
}
const p2PlanSpec = f => fs.readFileSync(path.join(f.root, `${P2_PLAN_PKG}/spec.md`), 'utf8');

test('p2-v016: a planner TARGETS batch beside a live workflow is admitted and writes its declared plan files', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const refs = p2PlanSlotRefs();
  p2PlanWorkflow(f, { artifacts: { spec: refs.spec, tasks: refs.tasks } });
  const before = p2PlanSpec(f);
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('code_reviewer', null),
    p2v016Task('planner', p2v016Line(refs.spec, refs.tasks)),
  ]);
  p2v016Admitted(d, 'planner batch beside the one live workflow');
  await p2v016Start(f, guard, d, 0, 'p2v016-plan-reader');
  const planner = await p2v016Start(f, guard, d, 1, 'p2v016-planner-window');
  p2v016Open(p2v016Write(guard, planner, refs.spec), 'planner declared spec slot');
  p2v016Open(p2v016Write(guard, planner, refs.tasks, 'edit'), 'planner declared tasks slot');
  expectScopeBlock(p2v016Write(guard, planner, refs.verification_plan), null, 'planner undeclared plan file');
  expectScopeBlock(p2v016Write(guard, planner, 'src/a.py'), null, 'planner production file');
  expectScopeBlock(p2v016Write(guard, planner, '.agents/orchestration/runtime/wf-p2-plan.json'), null, 'planner runtime file');
  assert.equal(p2PlanSpec(f), before);
});

test('p2-v016: a planner batch is admitted while the workflow records no plan file yet', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  p2PlanWorkflow(f);
  const d = await p2v016Dispatch(f, guard, [p2v016Task('planner', p2v016Line(`${P2_PLAN_PKG}/spec.md`))]);
  p2v016Admitted(d, 'planner batch before any plan file is recorded');
  const planner = await p2v016Start(f, guard, d, 0, 'p2v016-planner-fresh');
  p2v016Open(p2v016Write(guard, planner, `${P2_PLAN_PKG}/spec.md`), 'planner declared spec');
});

test('p2-v016: an implementer writer is refused beside a live workflow, with the planner item', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const refs = p2PlanSlotRefs();
  p2PlanWorkflow(f, { artifacts: { spec: refs.spec } });
  const before = p2PlanSpec(f);
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('planner', p2v016Line(refs.spec)),
    p2v016Task('implementer', p2v016Line('src/a.py')),
  ]);
  p2v016Refused(f, guard, d, 'implementer beside a planner', { item: null, reason: /workflow conflict/ });
  assert.equal(p2PlanSpec(f), before);
  assert.equal(fs.readFileSync(path.join(f.root, 'src/a.py'), 'utf8'), 'a = 1\n');
});

test('S1: linked workflow', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const wf = scopeWorkflow(f, { id: 'wf-linked', state: 'IMPLEMENTATION', agent: 'implementer' });
  const linked = path.join(f.base, 'linked');
  execFileSync('git', ['worktree', 'add', '--detach', linked], { cwd: f.root,
    encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  const linkedRuntime = path.join(linked, '.agents/orchestration/runtime');
  fs.mkdirSync(linkedRuntime, { recursive: true });
  fs.copyFileSync(path.join(f.root, wf.ref), path.join(linkedRuntime, 'wf-linked.json'));
  // Only the other checkout holds the running workflow.
  fs.rmSync(path.join(f.root, wf.ref));
  const d = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line('src/a.py'))]);
  p2v016Admitted(d, 'implementer beside a workflow of another checkout');
  const child = await p2v016Start(f, guard, d, 0, 's1-linked-child');
  p2v016Open(p2v016Write(guard, child, 'src/a.py', 'edit'), 'declared file beside a workflow of another checkout');
});

test('S1: unreadable state', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const runtimeDir = path.join(f.root, '.agents/orchestration/runtime');
  fs.mkdirSync(runtimeDir, { recursive: true });
  fs.writeFileSync(path.join(runtimeDir, 'wf-broken.json'), '{"current_state": "IMPLEM');
  const original = console.warn;
  const warnings = [];
  console.warn = (...args) => warnings.push(args.join(' '));
  let child;
  try {
    const d = await p2v016Dispatch(f, guard, [p2v016Task('implementer', p2v016Line('src/a.py'))]);
    p2v016Admitted(d, 'implementer beside an unreadable state file');
    assert.ok(warnings.some(text => text.includes('wf-broken.json')), 'spawn warning names the file: ' + warnings);
    child = await p2v016Start(f, guard, d, 0, 's1-unreadable-child');
    warnings.length = 0;
    p2v016Open(p2v016Write(guard, child, 'src/a.py', 'edit'), 'declared file beside an unreadable state file');
    assert.ok(warnings.some(text => text.includes('wf-broken.json')), 'write warning names the file: ' + warnings);
  } finally { console.warn = original; }
  // A readable running state beside the broken one refuses the next write.
  scopeWorkflow(f, { id: 'wf-live', state: 'IMPLEMENTATION', agent: 'implementer' });
  expectScopeBlock(p2v016Write(guard, child, 'src/a.py', 'edit'), /workflow conflict/, 'write beside a readable running state');
});

test('S1: planner', async t => {
  const f = scopeRoot(t, { files: { ...p2v016Files(), '.agents/plans/other/spec.md': '# other spec\n' } });
  const guard = f.guard();
  const declared = ['.agents/plans/demo/spec.md', '.agents/plans/other/spec.md'];
  scopeWorkflow(f, { id: 'wf-s1-plan', state: 'IMPLEMENTATION', agent: 'implementer',
    artifacts: { spec: '.agents/plans/third/spec.md' } });
  const d = await p2v016Dispatch(f, guard, [p2v016Task('planner', p2v016Line(...declared))]);
  p2v016Admitted(d, 'planner over two plan directories beside a live workflow');
  const planner = await p2v016Start(f, guard, d, 0, 's1-planner');
  for (const ref of declared) p2v016Open(p2v016Write(guard, planner, ref), 'planner declared ' + ref);
  scopeWorkflow(f, { id: 'wf-s1-plan', state: 'TESTING', agent: 'tester', previous: 'IMPLEMENTATION' });
  for (const ref of declared) p2v016Open(p2v016Write(guard, planner, ref), 'planner after a phase change ' + ref);
  expectScopeBlock(p2v016Write(guard, planner, '.agents/plans/demo/tasks.md'), null, 'planner undeclared plan file');
  expectScopeBlock(p2v016Write(guard, planner, 'src/a.py'), null, 'planner production file');
});

const p2v017Commands = [
  'node --test tests/test_probe.mjs',
  'python -m unittest discover -s .agents/tests -p test_knowledge_recovery.py -k p1_v007 -v',
];
const p2v017Bridges = [
  'python .agents/scripts/knowledge_runtime.py --host-server',
  'python -c "import knowledge_operations"',
  'python -m tester_stage open --workflow-id wf-x',
];

test('p2-v017: verify_scope is neither a registered tool nor a guard operation', async () => {
  const names = await p2v016Registered();
  assert.equal(names.includes('verify_scope'), false, 'Phase 2 behavior missing: verify_scope tool must be removed');
  assert.equal('verifyScope' in createCoreTaskGuard({}), false, 'Phase 2 behavior missing: verification entrypoint must be removed');
});

test('p2-v017: a tester admitted by TARGETS runs test commands through bash', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('tester', p2v016Line('tests/test_probe.mjs', '.agents/tests/test_a.py')),
  ]);
  p2v016Admitted(d, 'tester batch');
  const tester = await p2v016Start(f, guard, d, 0, 'p2v017-tester');
  for (const command of p2v017Commands)
    p2v016Open(guard.guardWrite({ toolName: 'bash', input: { command } }, tester.ctx), `tester bash ${command}`);
});

test('p2-v017: an admitted tester keeps bridge denial and edit/write target limits', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, [
    p2v016Task('tester', p2v016Line('tests/test_probe.mjs')),
  ]);
  p2v016Admitted(d, 'tester batch');
  const tester = await p2v016Start(f, guard, d, 0, 'p2v017-bound');
  for (const command of p2v017Bridges)
    expectScopeBlock(guard.guardWrite({ toolName: 'bash', input: { command } }, tester.ctx), /main host operation/,
      `tester bash ${command}`);
  for (const tool of ['create_workflow', 'submit', 'tester_stage'])
    expectScopeBlock(guard.guardWrite({ toolName: tool, input: { workflow_id: 'wf-x' } }, tester.ctx), null,
      `tester host tool ${tool}`);
  for (const ref of ['src/a.py', 'tests/test_other.mjs', '.agents/orchestration/runtime/x'])
    expectScopeBlock(p2v016Write(guard, tester, ref), null, `tester out-of-scope write ${ref}`);
  p2v016Open(p2v016Write(guard, tester, 'tests/test_probe.mjs'), 'tester declared test');
});

test('p2-v017: an undeclared tester still has no bridge or host tool through bash', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const tester = scopeChildCtx(f, 'tester', 'p2v017-undeclared', f.session('p2v017-undeclared'));
  for (const command of p2v017Bridges)
    expectScopeBlock(guard.guardWrite({ toolName: 'bash', input: { command } }, tester), /main host operation/,
      `undeclared tester bash ${command}`);
  for (const tool of ['create_workflow', 'put_evidence', 'inspect', 'submit', 'operation', 'tester_stage'])
    expectScopeBlock(guard.guardWrite({ toolName: tool, input: { workflow_id: 'wf-x' } }, tester), /main host operation/,
      `undeclared tester host tool ${tool}`);
});

// ---- cg-access: the two narrow CodeGraph exceptions for live external writers ----
const CG = 'mcp__codegraph_explore';
const CG_ROLES = ['planner', 'implementer', 'worker'];
const CG_WRITERS = [...CG_ROLES, 'tester'];
const CG_FILES = { planner: '.agents/plans/demo/spec.md', implementer: 'src/a.py', worker: 'src/b.py',
  tester: 'tests/test_probe.mjs' };
let cgSeq = 0;
const cgBoundary = (() => {
  const handlers = new Map();
  enforceAgentBoundaries({ on: (name, callback) => handlers.set(name, callback) });
  return handlers.get('tool_call');
})();
// The configured order: core first, then the boundary hook. Both get the original event;
// OMP applies a revision only after every hook allows.
async function cgCall(guard, ctx, toolName, input) {
  const event = { toolName, input, toolCallId: `cg-${++cgSeq}` };
  const core = await guard.guardWrite(event, ctx);
  if (core?.block) return { block: true, hook: 'core', reason: core.reason };
  const edge = await cgBoundary(event, ctx);
  if (edge?.block) return { block: true, hook: 'boundary', reason: edge.reason };
  return { block: false, input: core?.input ?? input };
}
const cgPasses = (guard, ctx, toolName, input) => async () => {
  const sent = structuredClone(input);
  const verdict = await cgCall(guard, ctx, toolName, input);
  assert.equal(verdict.block, false, `${verdict.hook} blocked: ${verdict.reason}`);
  assert.deepEqual(verdict.input, sent);
};
const cgBlocks = (guard, ctx, toolName, input, reason) => async () => {
  const verdict = await cgCall(guard, ctx, toolName, input);
  assert.equal(verdict.block, true, 'allowed');
  if (reason) assert.match(verdict.reason, reason, `${reason} missing in: ${verdict.reason}`);
};
// Every row runs and reports; one failure never hides another.
async function cgRows(rows) {
  const failed = [];
  for (const [label, check] of rows) {
    try { await check(); }
    catch (error) { failed.push(`${label} -> ${error.message.split('\n')[0]}`); }
  }
  assert.ok(rows.length && !failed.length, `${failed.length}/${rows.length} rows failed\n${failed.join('\n')}`);
}
// Anchors name the rule that must refuse a row, so another rule refusing it fails the row.
const cgUsage = /only one literal mcp__codegraph_explore call is allowed in bash/;
const cgDirectUsage = /mcp__codegraph_explore takes a nonblank string query/;
const cgIndexRefusal = cause =>
  new RegExp(`needs a safe \\.codegraph/codegraph\\.db index and any projectPath inside this checkout \\(${cause}`);
// Two tests per refusal matrix, so a missing remedy cannot hide a row that is let through.
function cgRefusals(title, arrange) {
  const run = async (t, check) => cgRows((await arrange(t)).map(row =>
    [row.label, async () => check(await row.call(), row)]));
  test(`cg-access: ${title} - control: every row is refused`, t => run(t, (verdict, row) => {
    assert.equal(verdict.block, true, 'allowed');
    assert.equal(verdict.hook, row.hook);
    assert.match(verdict.reason, row.anchor, `${row.anchor} missing in: ${verdict.reason}`);
    if (row.absent) assert.doesNotMatch(verdict.reason, row.absent, `${row.absent} present in: ${verdict.reason}`);
  }));
  test(`cg-access: ${title} - reason names the tool and a usable next step`, t => run(t, (verdict, row) => {
    assert.equal(verdict.block, true, 'allowed');
    for (const pattern of row.says)
      assert.match(verdict.reason.replace(/read[ -]only/gi, ''), pattern, `${pattern} missing in: ${verdict.reason}`);
  }));
}
async function cgWriters(t, roles, { index = true, prepare } = {}) {
  const f = p2v016Root(t, { prepare });
  if (index) f.write('.codegraph/codegraph.db', '');
  const guard = f.guard();
  const d = await p2v016Dispatch(f, guard, roles.map(role => p2v016Task(role, p2v016Line(CG_FILES[role]))));
  p2v016Admitted(d, 'cg-access writers');
  const child = {};
  for (const [i, role] of roles.entries()) child[role] = await p2v016Start(f, guard, d, i, `cg-${role}`);
  return { f, guard, child };
}

test('cg-access: PRE-O-001 live planner, implementer and worker run one literal explore through bash', async t => {
  const { f, guard, child } = await cgWriters(t, CG_ROLES);
  const bare = await cgWriters(t, CG_ROLES, { index: false });
  const root = f.root.replaceAll('\\', '/');
  const commands = [`${CG} x`, `${CG} sync`, `${CG} 'a b'`, `${CG} "a b"`, `${CG} --query 'a b' --maxFiles 5`,
    `${CG} --query x --projectPath '${root}'`, `${CG} -h`, `${CG} --help`, `${CG} 'a;|&<>b'`, `${CG} "a;|&<>b"`,
    `${CG} inner@text`, `${CG} 'inner@text'`, `${CG} '$HOME \`id\` $(ls)'`];
  const envelopes = [
    { command: `${CG} x`, name: null, ready: null, notify: null, cwd: null, pty: null, timeout: null },
    { command: `${CG} x`, i: 'Querying index', timeout: 30, pty: false }];
  await cgRows(CG_ROLES.flatMap(role => [
    ...commands.map(command => [`${role} ${command}`, cgPasses(guard, child[role].ctx, 'bash', { command })]),
    ...envelopes.map(input => [`${role} ${JSON.stringify(input)}`, cgPasses(guard, child[role].ctx, 'bash', input)]),
    ...['-h', '--help'].map(flag => [`${role} ${flag} without an index`,
      cgPasses(bare.guard, bare.child[role].ctx, 'bash', { command: `${CG} ${flag}` })]),
  ]));
});

cgRefusals('PRE-O-002 nonliteral or unsupported bash', async t => {
  const { f, guard, child } = await cgWriters(t, ['worker', 'planner']);
  const root = f.root.replaceAll('\\', '/');
  const commands = ['mcp__codegraph_search x', `/usr/bin/${CG} x`, 'codegraph sync', `A=1 ${CG} x`,
    `env ${CG} x`, `command ${CG} x`, `cd . && ${CG} x`, `${CG} x ; ${CG} y`, `${CG} x && ls`, `${CG} x || ls`,
    `${CG} x | cat`, `${CG} x &`, `${CG} x\nls`, `(${CG} x)`, `${CG} x > out`, `${CG} x >> out`, `${CG} x >| out`,
    `${CG} x 2>&1`, `${CG} x < in`, `${CG} x <<EOF\ny\nEOF`, `${CG} x <<< y`, `${CG} <(ls)`,
    `${CG} $(ls)`, `${CG} "$(ls)"`, `${CG} \`ls\``, `${CG} "\`ls\`"`, `${CG} $HOME`, `${CG} "$HOME"`,
    `${CG} \${HOME}`, `${CG} "\${HOME}"`, `${CG} x # note`, `${CG} *`, `${CG} src/?.py`, `${CG} {a,b}`,
    `${CG} a\\ b`, `${CG} a"b c"`, `${CG} 'a''b'`, `${CG} 'a`, `${CG} "a`,
    ...['@file', "'@file'", '-', "'-'", "'-x'", '--query @file', "--query '@file'", '--query -', "--query '-'",
      "--query '-x'", 'x --projectPath @dir', "x --projectPath '-'", 'x --maxFiles @n', 'x --maxFiles -',
      '', '--maxFiles 5', 'a b', 'a --query b', '--query a --query b', '--query', 'x --maxFiles', 'x --projectPath',
      'x --maxFiles 0', 'x --maxFiles -1', 'x --maxFiles 1.5', 'x --maxFiles five', 'x --maxFiles 5 --maxFiles 6',
      `x --projectPath '${root}' --projectPath '${root}'`, 'x --verbose', '--q x', '--query=x', 'x --maxFiles=5',
      '-h x', '--help --maxFiles 5', '--help -h'].map(args => `${CG} ${args}`.trim())];
  const json = [`${CG} -j '{"query":"x"}'`, `${CG} --json '{"query":"x"}'`, `${CG} x --json`];
  // `ls` and a query with cwd '.' are inspect positives now; their codegraph refusals live in role-bash:.
  const fields = [{ name: 'svc' }, { ready: { log: 'up' } }, { notify: 'x' }, { extra: 1 },
    { pty: true }, { timeout: '5' }, { timeout: Infinity }, { i: 5 }];
  const says = [/\bbash\b/, /mcp__codegraph_explore|agent:\/\/Main|--query/];
  // A count without a query is well-formed shell; the field rule refuses it.
  // Only input starting with the explore tool gets its syntax; anything else gets the policy reason alone.
  const row = (role, label, input, extra = []) => input.command.startsWith(CG)
    ? { label, hook: 'core', says: [...says, ...extra],
      anchor: input.command === `${CG} --maxFiles 5` ? cgDirectUsage : cgUsage,
      call: () => cgCall(guard, child[role].ctx, 'bash', input) }
    : { label, hook: 'core', says: [/\bbash\b/, /\.omp\/bash-policy\.json/], anchor: /\.omp\/bash-policy\.json/, absent: cgUsage,
      call: () => cgCall(guard, child[role].ctx, 'bash', input) };
  const pipe = { command: `${CG} x | cat` };
  return [
    ...commands.map(command => row('worker', JSON.stringify(command), { command })),
    ...json.map(command => row('worker', command, { command }, [/--query/])),
    ...fields.map(field => row('worker', `field ${Object.entries(field)[0].join('=')}`, { command: `${CG} x`, ...field })),
    row('planner', 'planner pipe', pipe),
    { label: 'loaded worker boundary pipe', hook: 'boundary', anchor: cgUsage, says: [/\bbash\b/], call: async () => {
      const verdict = await cgBoundary({ toolName: 'bash', input: pipe, toolCallId: `cg-${++cgSeq}` }, child.worker.ctx);
      return { block: verdict?.block === true, hook: 'boundary', reason: verdict?.reason };
    } },
  ];
});

test('cg-access: PRE-O-003 live writers call the exact explore tool directly', async t => {
  const { guard, child } = await cgWriters(t, CG_ROLES);
  const i = 'Querying index';
  const inputs = [{ i, query: 'a b' }, { query: 'sync' }, { i, query: 'a b', maxFiles: 5 },
    { i, query: 'a b', maxFiles: null }, { i, query: 'a b', projectPath: null },
    { i, query: 'a b', maxFiles: null, projectPath: null }];
  await cgRows(CG_ROLES.flatMap(role => inputs.map(input =>
    [`${role} ${JSON.stringify(input)}`, cgPasses(guard, child[role].ctx, CG, input)])));
});

cgRefusals('PRE-O-003 malformed direct calls and other MCP tools', async t => {
  const { guard, child } = await cgWriters(t, CG_ROLES);
  const calls = [...[{ i: 5, query: 'a' }, { i: 'x' }, { query: '   ' }, { query: 5 }, { query: 'a', maxFiles: '5' },
    { query: 'a', maxFiles: 0 }, { query: 'a', maxFiles: 1.5 }, { query: 'a', maxFiles: -1 },
    { query: 'a', sync: true }, { query: 'a', projectPath: 5 }].map(input => [CG, input]),
    ['mcp__codegraph_search', { query: 'a' }], ['mcp__github_get_issue', { issue: 1 }]];
  return CG_ROLES.flatMap(role => calls.map(([tool, input]) => ({
    label: `${role} ${tool} ${JSON.stringify(input)}`,
    hook: 'core', anchor: tool === CG ? cgDirectUsage : /use only declared edits/,
    says: [new RegExp(tool), /\b(read|grep|query|maxFiles|projectPath|main|i|field)\b|agent:\/\/Main/i],
    call: () => cgCall(guard, child[role].ctx, tool, input) })));
});

const cgIndex = dir => {
  fs.mkdirSync(path.join(dir, '.codegraph'), { recursive: true });
  fs.writeFileSync(path.join(dir, '.codegraph/codegraph.db'), '');
};
const cgTransports = {
  flag: dir => ['bash', { command: `${CG} x --projectPath '${dir.replaceAll('\\', '/')}'` }],
  direct: dir => [CG, { i: 'Querying index', query: 'x', projectPath: dir }],
};
const cgOmitted = [['flag omitted', 'bash', { command: `${CG} x` }], ['direct omitted', CG, { query: 'x' }],
  ['direct null', CG, { query: 'x', projectPath: null }]];
// Every directory that must be refused has its own index where possible, so only its location can refuse it.
async function cgPaths(t) {
  const { f, guard, child } = await cgWriters(t, ['worker']);
  const at = (...parts) => path.join(f.root, ...parts);
  const outside = path.join(f.base, 'outside'), sibling = path.join(f.base, 'repo-other');
  for (const dir of [f.base, outside, sibling, at('nearer'), at('.git'), at('.agents/orchestration/runtime/probe')])
    cgIndex(dir);
  fs.mkdirSync(at('sub dir'));
  fs.mkdirSync(at('unsafe/.codegraph/codegraph.db'), { recursive: true });
  fs.symlinkSync(outside, at('junction'), 'junction');
  cgIndex(path.join(outside, 'child'));
  fs.mkdirSync(at('linked'));
  fs.symlinkSync(path.join(outside, '.codegraph'), at('linked/.codegraph'), 'junction');
  const ctx = child.worker.ctx;
  return { f, guard, ctx, at, outside, sibling };
}

test('cg-access: PRE-O-004 safe explicit and omitted projectPath pass unchanged on both transports', async t => {
  const { f, guard, ctx, at } = await cgPaths(t);
  const dirs = [f.root, f.root.replaceAll('\\', '/'), at('sub dir'), at('nearer')];
  // Windows only: elsewhere another casing names another directory.
  if (process.platform === 'win32') dirs.push(f.root.toUpperCase(), f.root.toLowerCase(), at('SUB DIR'));
  await cgRows([
    ...Object.entries(cgTransports).flatMap(([name, call]) => dirs.map(dir =>
      [`${name} ${dir}`, cgPasses(guard, ctx, ...call(dir))])),
    ['single-quoted native path', cgPasses(guard, ctx, 'bash',
      { command: `${CG} x --projectPath '${at('sub dir')}'` })],
    ...cgOmitted.map(([label, tool, input]) => [label, cgPasses(guard, ctx, tool, input)]),
  ]);
});

cgRefusals('PRE-O-004 unsafe projectPath', async t => {
  const { f, guard, ctx, at, outside, sibling } = await cgPaths(t);
  const root = f.root.replaceAll('\\', '/');
  const absolute = 'not an absolute path without traversal', away = 'outside the checkout or a runtime path';
  const missing = 'not an existing directory', unsafe = 'unsafe physical path';
  const dirs = { relative: ['src', absolute], dot: ['.', absolute], missing: [at('nope'), missing],
    file: [at('src/a.py'), missing], 'raw dot-dot re-entering root': [`${root}/src/..`, absolute],
    'raw dot-dot through parent': [`${root}/../repo`, absolute], parent: [f.base, away],
    'sibling prefix': [sibling, away], '.git': [at('.git'), 'ambiguous or protected path'],
    runtime: [at('.agents/orchestration/runtime/probe'), away],
    'junction outside': [at('junction'), 'a link or a different directory'],
    'existing child behind junction': [at('junction/child'), 'a link or a different directory'],
    'missing child behind junction': [at('junction/nope'), 'a link or a different directory'],
    'escaping index link': [at('linked'), unsafe], 'unsafe nearer index': [at('unsafe'), unsafe],
    outside: [outside, away] };
  const foreign = path.parse(REPO_ROOT).root;
  if (foreign.toLowerCase() !== path.parse(f.root).root.toLowerCase()) dirs['foreign drive'] = [foreign, absolute];
  else t.diagnostic('cg-access gap: no second drive, foreign-drive refusal not covered');
  return Object.entries(cgTransports).flatMap(([name, call]) => Object.entries(dirs).map(([kind, [dir, cause]]) => ({
    label: `${name} ${kind}`, hook: 'core', anchor: cgIndexRefusal(cause),
    says: [/mcp__codegraph_explore/, /projectPath|index/i],
    call: () => cgCall(guard, ctx, ...call(dir)) })));
});

cgRefusals('PRE-O-004 missing or unsafe root index', async t => {
  const fixtures = {};
  for (const kind of ['only above root', 'index is a directory', 'index is a junction', 'index is a file link']) {
    const { f, guard, child } = await cgWriters(t, ['worker'], { index: false });
    const at = (...parts) => path.join(f.root, ...parts);
    const outside = path.join(f.base, 'outside');
    cgIndex(f.base);
    cgIndex(outside);
    if (kind === 'index is a directory') fs.mkdirSync(at('.codegraph/codegraph.db'), { recursive: true });
    if (kind === 'index is a junction') fs.symlinkSync(path.join(outside, '.codegraph'), at('.codegraph'), 'junction');
    if (kind === 'index is a file link') {
      fs.mkdirSync(at('.codegraph'));
      try { fs.symlinkSync(path.join(outside, '.codegraph/codegraph.db'), at('.codegraph/codegraph.db'), 'file'); }
      catch (error) {
        t.diagnostic(`cg-access gap: file symlink unavailable (${error.code}), file-link index not covered`);
        continue;
      }
    }
    fixtures[kind] = { guard, ctx: child.worker.ctx, root: f.root };
  }
  return Object.entries(fixtures).flatMap(([kind, { guard, ctx, root }]) =>
    [...cgOmitted, ...Object.entries(cgTransports).map(([name, call]) => [`${name} explicit root`, ...call(root)])]
      .map(([label, tool, input]) => ({ label: `${kind}: ${label}`, says: [/mcp__codegraph_explore/, /index/i],
        hook: 'core', anchor: cgIndexRefusal(kind === 'only above root' ? 'no index in this checkout' : 'unsafe physical path'),
        call: () => cgCall(guard, ctx, tool, input) })));
});

test('cg-access: PRE-O-004 no lookup passes through a junction in projectPath', async t => {
  const { guard, ctx, at } = await cgPaths(t);
  const fold = file => process.platform === 'win32' ? path.resolve(file).toLowerCase() : path.resolve(file);
  const junction = fold(at('junction'));
  let seen = [];
  const spy = (owner, name) => {
    const real = owner[name];
    t.mock.method(owner, name, Object.assign(function (file, ...rest) {
      if (typeof file === 'string') seen.push([name, fold(file)]);
      return real.call(this, file, ...rest);
    }, real));
  };
  for (const name of ['lstatSync', 'statSync', 'existsSync', 'accessSync', 'openSync', 'readFileSync', 'readdirSync',
    'readlinkSync', 'opendirSync', 'realpathSync']) spy(fs, name);
  spy(fs.realpathSync, 'native');
  syncBuiltinESMExports();
  t.after(() => { t.mock.restoreAll(); syncBuiltinESMExports(); });
  await cgRows(Object.entries(cgTransports).flatMap(([name, call]) => ['junction/child', 'junction/nope'].map(dir =>
    [`${name} ${dir}`, async () => {
      seen = [];
      const verdict = await cgCall(guard, ctx, ...call(at(dir)));
      assert.equal(verdict.block, true, 'allowed');
      // lstat of the junction itself does not follow it; it also shows that the spy sees the guard.
      assert.ok(seen.some(([op, file]) => op === 'lstatSync' && file === junction), 'the junction was never inspected');
      const passed = seen.filter(([op, file]) =>
        file.startsWith(junction + path.sep) || file === junction && op !== 'lstatSync');
      assert.deepEqual(passed.map(([op, file]) => `${op} ${path.relative(junction, file) || '.'}`), []);
    }])));
});

test('cg-access: PRE-O-004 control: path and index anchors are absent from usage errors', async t => {
  const { guard, child } = await cgWriters(t, ['worker']);
  const texts = [];
  for (const [tool, input] of [['bash', { command: `${CG} x | cat` }], [CG, { query: ' ' }]])
    texts.push((await cgCall(guard, child.worker.ctx, tool, input)).reason);
  assert.match(texts[0], cgUsage);
  assert.match(texts[1], cgDirectUsage);
  for (const text of texts) assert.doesNotMatch(text, /needs a safe \.codegraph\/codegraph\.db index/);
});

test('cg-access: PRE-O-004 a directory or junction that differs only in case is not the pinned checkout', async t => {
  let enabled = false, unavailable;
  const prepare = base => {
    try {
      execFileSync('fsutil', ['file', 'setCaseSensitiveInfo', base, 'enable'], { stdio: 'pipe' });
      enabled = true;
    } catch (error) {
      unavailable = String(error.stdout ?? '').trim() || String(error.stderr ?? '').trim() || error.message;
    }
  };
  const { f, guard, child } = await cgWriters(t, ['worker'], { prepare });
  if (!enabled) return t.skip(`cg-access gap: no case-sensitive directory (${unavailable}), case aliases not covered`);
  const sibling = path.join(f.base, 'REPO'), alias = path.join(f.base, 'Repo'), own = path.join(f.root, 'sub');
  assert.equal(fs.existsSync(sibling), false, `${f.base} is not case-sensitive: REPO resolves to repo`);
  cgIndex(sibling);
  cgIndex(path.join(sibling, 'sub'));
  fs.mkdirSync(own);
  fs.symlinkSync(f.root, alias, 'junction');
  assert.deepEqual(fs.readdirSync(f.base).filter(name => name.toLowerCase() === 'repo').sort(), ['REPO', 'Repo', 'repo']);
  const ctx = child.worker.ctx, anchor = cgIndexRefusal('a link or a different directory');
  const refused = (tool, input) => async () => {
    const verdict = await cgCall(guard, ctx, tool, input);
    assert.equal(verdict.block, true, 'allowed');
    assert.equal(verdict.hook, 'core');
    assert.match(verdict.reason, anchor);
  };
  await cgRows(Object.entries(cgTransports).flatMap(([name, call]) => [
    ...[sibling, path.join(sibling, 'sub'), alias, path.join(alias, 'sub')].map(dir =>
      [`${name} refuses ${dir}`, refused(...call(dir))]),
    ...[f.root, own].map(dir => [`${name} allows ${dir}`, cgPasses(guard, ctx, ...call(dir))]),
  ]));
});

async function cgReaders(f, guard) {
  const roles = ['thinker', 'uiux_designer', 'code_reviewer'];
  const d = await p2v016Dispatch(f, guard, roles.map(agent => ({ agent, task: 'write_intent: none' })));
  p2v016Admitted(d, 'cg-access readers');
  const child = {};
  for (const [i, role] of roles.entries()) child[role] = await p2v016Start(f, guard, d, i, `cg-${role}`);
  return child;
}

cgRefusals('PRE-O-005 readers and the direct tester query', async t => {
  const { f, guard, child } = await cgWriters(t, ['tester']);
  const readers = await cgReaders(f, guard);
  const next = /\b(read|grep|main)\b/i;
  return [
    ...Object.entries(readers).flatMap(([role, reader]) => [
      { label: `${role} direct`, hook: 'core', anchor: /read-only agent/, says: [/mcp__codegraph_explore/, next],
        call: () => cgCall(guard, reader.ctx, CG, { query: 'x' }) },
      // A depth-one code_reviewer may run the query under inspect: see the role-bash: reviewer tests.
      ...(role === 'code_reviewer' ? [] : [{ label: `${role} bash`, hook: 'core', anchor: /read-only agent/,
        says: [/\bbash\b/, next], call: () => cgCall(guard, reader.ctx, 'bash', { command: `${CG} x` }) }])]),
    { label: 'tester direct', hook: 'core', anchor: /testers run this query through bash/, says: [/mcp__codegraph_explore/, /\b(bash|main)\b/i],
      call: () => cgCall(guard, child.tester.ctx, CG, { query: 'x' }) },
  ];
});

const cgNestedHooks = () => {
  const handlers = new Map();
  nestedDelegationGuard({ on: (name, fn) => handlers.set(name, fn), events: { on: () => {} } });
  return handlers;
};
// A depth-two child holding a `write_intent: none` envelope. A live production envelope needs a whole
// approved workflow, so production intent is checked through the nested guard's exported policy.
function cgNested(f, role) {
  const parent = 'cg-parent', name = `cg-nested-${role}`, id = nestedChildId(parent, name);
  const envelope = { protocol: 'nested-delegation/v1', delegation_id: name,
    parent: { id: parent, role: 'implementer' }, child: { role },
    mutation_boundary: { write_intent: 'none', allowed_paths: [] } };
  const sessionFile = f.session(name);
  const ctx = { cwd: f.root, agent: { kind: 'sub', depth: 2, name: role, id, parentId: parent },
    sessionManager: { getSessionFile: () => sessionFile } };
  const hooks = cgNestedHooks();
  hooks.get('before_agent_start')({ prompt: [ENVELOPE_BEGIN, JSON.stringify(envelope), ENVELOPE_END].join('\n') }, ctx);
  return { ctx, verdict: (toolName, input) => hooks.get('tool_call')({ toolName, input }, ctx) };
}

test('cg-access: PRE-O-005 control: no new shell permission outside pinned roles; tester and bridge rules hold', async t => {
  const { f, guard, child } = await cgWriters(t, CG_WRITERS);
  const query = { command: `${CG} x` };
  const other = role => scopeChildCtx(f, role, `cg-unpinned-${role}`, f.session(`cg-unpinned-${role}`));
  const swapped = { ...child.worker.ctx, sessionManager: { getSessionFile: () => f.session('cg-swapped') } };
  const deep = { ...child.worker.ctx, agent: { ...child.worker.ctx.agent, depth: 2 } };
  const worker = cgNested(f, 'worker');
  const nested = [`${CG} x`, `cd "${f.root}" && ${CG} x`].flatMap(command => [
    [`nested core+boundary ${command}`, cgBlocks(guard, worker.ctx, 'bash', { command }, /worker bash/)],
    [`nested none guard ${command}`, () => assert.match(
      worker.verdict('bash', { command })?.reason ?? 'allowed', /worker bash/)],
    [`nested production policy ${command}`, () => assert.match(
      evaluateNestedWorkerTool('bash', { command }, { write_intent: 'production' }, f.root) ?? 'allowed',
      /narrow compile/)]]);
  await cgRows([
    ['tester bash query', cgPasses(guard, child.tester.ctx, 'bash', query)],
    ...p2v017Commands.map(command => [`tester ${command}`, cgPasses(guard, child.tester.ctx, 'bash', { command })]),
    ...CG_WRITERS.flatMap(role => [...p2v017Bridges, `${CG} x && ${p2v017Bridges[2]}`].map(command =>
      [`${role} bridge ${command}`, cgBlocks(guard, child[role].ctx, 'bash', { command }, /main host operation/)])),
    ['boundary bridge precedes the worker rule', () => assert.match(evaluateToolCall('worker', 'bash',
      { command: `${CG} x && ${p2v017Bridges[2]}` }, true), /child bridge access/)],
    ['unpinned depth-one worker', cgBlocks(guard, other('worker'), 'bash', query, /no matching approved child start/)],
    ['unpinned depth-one implementer', cgBlocks(guard, other('implementer'), 'bash', query, /no matching approved child start/)],
    ['unpinned depth-one planner', cgBlocks(guard, other('planner'), 'bash', query, /read-only agent/)],
    ['wrong session', cgBlocks(guard, swapped, 'bash', query, /wrong scoped child identity/)],
    ['depth two with the pinned id', cgBlocks(guard, deep, 'bash', query, /wrong scoped child identity/)],
    ...nested,
    ['standalone worker allowlist, bare', () => assert.equal(isAllowedWorkerBash(`${CG} x`), false)],
    ['standalone worker allowlist, workspace', () => assert.equal(
      isAllowedWorkerBash(`cd "${f.root}" && ${CG} x`, f.root), false)],
    ['delegated workspace policy', () => assert.match(evaluateToolCall('worker', 'bash',
      { command: `cd "${f.root}" && ${CG} x` }, true, f.root), /worker bash/)],
  ]);
});

test('cg-access: PRE-O-005 control: preserved main and direct nested or support access', async t => {
  const f = p2v016Root(t);
  const guard = f.guard();
  const query = { i: 'Querying index', query: 'x' };
  const support = role => scopeChildCtx(f, role, `cg-${role}`, f.session(`cg-${role}`));
  await cgRows([
    ['main direct', cgPasses(guard, f.main(), CG, query)],
    ['main bash', cgPasses(guard, f.main(), 'bash', { command: `${CG} x` })],
    ['main message', cgPasses(guard, f.main(), 'write', { path: 'agent://cg-peer', content: 'x' })],
    ...['explorer', 'req_analyzer'].map(role => [`main-started ${role}`, cgPasses(guard, support(role), CG, query)]),
    ...['worker', 'explorer'].map(role => {
      const nested = cgNested(f, role);
      return [`nested ${role} none`, async () => {
        await cgPasses(guard, nested.ctx, CG, query)();
        assert.equal(nested.verdict(CG, query), undefined);
      }];
    }),
    ['nested production worker policy', () => assert.equal(
      evaluateNestedWorkerTool(CG, query, { write_intent: 'production' }, f.root), null)],
  ]);
});

test('cg-access: PRE-O-005 control: a managed implementer keeps the dispatched-root shell rule, direct query and message', async t => {
  const g = await g1ClaimedGate(t);
  const toolCallId = 'cg-managed';
  const marker = `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${g.info.boundary.dispatch_id} ${g.info.active.sha256}`;
  assert.notEqual((await g.hooks.get('tool_call')({ toolName: 'task', toolCallId,
    input: { tasks: [{ agent: 'implementer', task: marker }] } }, g.ctx))?.block, true);
  assert.equal(await g.hooks.get('before_subagent_spawn')({ parentToolCallId: toolCallId, itemIndex: 0,
    agent: 'implementer', invocationKind: 'task' }, g.ctx), undefined);
  const sessionFile = path.join(g.sessions, 'cg-managed.jsonl');
  fs.writeFileSync(sessionFile, '{"type":"session"}\n');
  await g.events.get('task:subagent:lifecycle')({ parentToolCallId: toolCallId, index: 0, agent: 'implementer',
    id: 'cg-managed', sessionFile, status: 'started' });
  const ctx = { cwd: g.root, agent: { kind: 'sub', depth: 1, name: 'implementer', id: 'cg-managed' },
    sessionManager: { getSessionFile: () => sessionFile } };
  const gate = { guardWrite: (event, context) => g.hooks.get('tool_call')(event, context) };
  await cgRows([
    ['managed bare bash', cgBlocks(gate, ctx, 'bash', { command: `${CG} x` }, /run from the dispatched root/)],
    ['managed direct query', cgPasses(gate, ctx, CG, { query: 'x' })],
    ['managed message', cgPasses(gate, ctx, 'write', { path: 'agent://Main', content: 'x' })],
  ]);
});

const cgMain = { path: 'agent://Main', content: 'Blocked: need corrected scope' };

test('cg-access: PRE-O-006 every live external writer sends a plain message to Main', async t => {
  const { guard, child } = await cgWriters(t, CG_WRITERS);
  await cgRows(CG_WRITERS.flatMap(role => [
    [`${role} message`, cgPasses(guard, child[role].ctx, 'write', { ...cgMain })],
    [`${role} message with i`, cgPasses(guard, child[role].ctx, 'write', { ...cgMain, i: 'Reporting blocker' })],
    [`${role} message needs no inventory`, () => {
      const { result, counts } = countSpawns(() => ({ result: guard.guardWrite(
        { toolName: 'write', input: { ...cgMain } }, child[role].ctx) }));
      assert.notEqual(result?.block, true, result?.reason);
      assert.equal(counts.python, 0, 'a message refreshed the workflow inventory');
    }],
  ]));
});

cgRefusals('PRE-O-006 other, mixed or malformed message calls', async t => {
  const { guard, child } = await cgWriters(t, CG_WRITERS);
  return CG_WRITERS.flatMap(role => {
    const file = CG_FILES[role], content = 'x';
    const calls = [['edit', { ...cgMain }], ['write', { path: 'agent://Main' }],
      ['write', { path: 'agent://Main', content: 5 }], ['write', { ...cgMain, i: 5 }],
      ['write', { ...cgMain, rename: file }], ['write', { path: file, content, rename: 'agent://Main' }],
      ['write', { ...cgMain, edits: [{ path: file }] }], ['write', { ...cgMain, input: `*** Begin Patch\n*** Update File: ${file}\n` }],
      ['write', { ...cgMain, extra: true }],
      ...['agent://Main/model', 'agent://Main/effort', 'agent://Main/', 'agent://Main?x=1', 'agent://main',
        'AGENT://Main', 'agent://cg-peer', 'agent://1234', 'agent://peers', 'proc://x',
        'xd://mcp__codegraph_explore'].map(target => ['write', { path: target, content }])];
    return calls.map(([tool, input]) => ({ label: `${role} ${tool} ${JSON.stringify(input)}`, hook: 'core',
      anchor: input.path === file ? /outside the approved targets/ : /the only device target is a write/,
      says: [new RegExp(`\\b${tool}\\b`), input.path === file ? /\bmain\b/i : String(input.path).startsWith('xd:') ? /agent:\/\/Main|\bdirect/i : /agent:\/\/Main/],
      call: () => cgCall(guard, child[role].ctx, tool, input) }));
  });
});

test('cg-access: PRE-O-006 control: only declared files stay writable, never an undeclared index', async t => {
  const { guard, child } = await cgWriters(t, CG_WRITERS);
  await cgRows(CG_WRITERS.flatMap(role => [
    [`${role} declared file`, () => p2v016Open(p2v016Write(guard, child[role], CG_FILES[role]), 'declared file')],
    ...['src/other.py', '.codegraph/codegraph.db'].map(ref => [`${role} ${ref}`, cgBlocks(guard, child[role].ctx,
      'write', { path: ref, content: 'x' }, /outside the approved targets/)]),
  ]));
});

cgRefusals('PRE-O-006 undeclared file targets', async t => {
  const { guard, child } = await cgWriters(t, CG_WRITERS);
  return CG_WRITERS.flatMap(role => ['src/other.py', '.codegraph/codegraph.db'].map(ref => ({
    label: `${role} ${ref}`, hook: 'core', anchor: /outside the approved targets/, says: [/\bwrite\b/, /\bmain\b/i],
    call: () => cgCall(guard, child[role].ctx, 'write', { path: ref, content: 'x' }) })));
});

const cgQueries = { bash: ['bash', { command: `${CG} x` }], direct: [CG, { query: 'x' }] };
// What a writer without a live pin is told; any other refusal does not prove revocation.
const cgRevoked = /no matching approved child start/;
// A writer pinned first, then a workflow starts in the same checkout.
async function cgConflict(t, role) {
  const { f, guard, child } = await cgWriters(t, [role]);
  const { ref } = scopeWorkflow(f, { id: 'wf-cg' });
  return { guard, child: child[role], settle: () => fs.rmSync(path.join(f.root, ref)) };
}

test('cg-access: PRE-O-007 a message precedes revalidation; a query under a workflow conflict revokes the pin', async t => {
  const rows = [];
  for (const role of ['worker', 'implementer']) for (const [route, query] of Object.entries(cgQueries)) {
    const label = `${role} ${route}`, file = ['write', { path: CG_FILES[role], content: 'x' }];
    const ordered = await cgConflict(t, role);
    const refused = async () => {
      const verdict = await cgCall(ordered.guard, ordered.child.ctx, ...query);
      assert.equal(verdict.block, true, 'allowed');
      for (const pattern of [/workflow conflict/, route === 'bash' ? /\bbash\b|mcp__codegraph_explore/ : /mcp__codegraph_explore/,
        /agent:\/\/Main|\bmain\b/i])
        assert.match(verdict.reason, pattern, `${pattern} missing in: ${verdict.reason}`);
    };
    rows.push([`${label}: 1 message passes`, cgPasses(ordered.guard, ordered.child.ctx, 'write', { ...cgMain })],
      [`${label}: 2 query names the conflict and a remedy`, refused],
      [`${label}: 3 declared file refused`, cgBlocks(ordered.guard, ordered.child.ctx, ...file, cgRevoked)],
      [`${label}: 4 still refused after settlement`, async () => {
        ordered.settle();
        await cgBlocks(ordered.guard, ordered.child.ctx, ...file, cgRevoked)();
      }]);
    // Settling straight after the query proves the query itself, not the file write, revoked.
    const direct = await cgConflict(t, role);
    rows.push([`${label}: query alone revokes`, async () => {
      await cgBlocks(direct.guard, direct.child.ctx, ...query, /workflow conflict/)();
      direct.settle();
      await cgBlocks(direct.guard, direct.child.ctx, ...file, cgRevoked)();
    }]);
  }
  for (const role of ['worker', 'implementer']) {
    const { guard, child, settle } = await cgConflict(t, role);
    rows.push([`${role}: message alone keeps the pin`, async () => {
      await cgPasses(guard, child.ctx, 'write', { ...cgMain })();
      settle();
      p2v016Open(p2v016Write(guard, child, CG_FILES[role]), 'declared file after a message');
    }]);
  }
  await cgRows(rows);
});

test('cg-access: PRE-O-007 a planner beside a running workflow keeps both query routes and messaging', async t => {
  const { guard, child } = await cgConflict(t, 'planner');
  await cgRows([
    ['planner message', cgPasses(guard, child.ctx, 'write', { ...cgMain })],
    ...Object.entries(cgQueries).map(([route, query]) => [`planner ${route}`, cgPasses(guard, child.ctx, ...query)]),
    ['planner declared file', () => p2v016Open(p2v016Write(guard, child, CG_FILES.planner), 'planner file')],
  ]);
});

test('cg-access: PRE-O-007 a lost or mismatched pin never advises a message to Main; a live pin does', async t => {
  const { f, guard, child } = await cgWriters(t, ['worker']);
  const { ctx } = child.worker;
  const session = f.session('cg-other');
  const wrong = { ...ctx, sessionManager: { getSessionFile: () => session } };
  const malformed = { command: `${CG} x | cat` };
  const edge = async context => (await cgBoundary({ toolName: 'bash', input: malformed, toolCallId: `cg-${++cgSeq}` }, context));
  const advises = (verdict, expected) => {
    assert.equal(verdict?.block, true, 'allowed');
    if (expected) assert.match(verdict.reason, /plain write to agent:\/\/Main/);
    else {
      assert.doesNotMatch(verdict.reason, /agent:\/\/Main/);
      assert.match(verdict.reason, /return the blocker to main in the final answer/);
    }
  };
  const calls = [['bash', malformed], [CG, { query: ' ' }]];
  const rows = [
    ...calls.map(([tool, input]) => [`live pin ${tool}`, async () => advises(await cgCall(guard, ctx, tool, input), true)]),
    ['live pin boundary', async () => advises(await edge(ctx), true)],
    ...[...calls, ['write', { ...cgMain }]].map(([tool, input]) =>
      [`wrong identity ${tool}`, async () => advises(await cgCall(guard, wrong, tool, input), false)]),
    ['wrong identity boundary', async () => advises(await edge(wrong), false)],
  ];
  for (const role of ['worker', 'implementer']) for (const [route, query] of Object.entries(cgQueries)) {
    const conflict = await cgConflict(t, role);
    rows.push([`${role} ${route} query that revokes the pin`,
      async () => advises(await cgCall(conflict.guard, conflict.child.ctx, ...query), false)]);
  }
  await cgRows(rows);
});

test('cg-access: PRE-O-007 control: substituted identities and a late planner get no exception', async t => {
  const { f, guard, child } = await cgWriters(t, ['worker', 'planner']);
  const calls = [...Object.values(cgQueries), ['write', { ...cgMain }]];
  const { ctx } = child.worker;
  const session = f.session('cg-other');
  const substitutes = {
    session: { ...ctx, sessionManager: { getSessionFile: () => session } },
    role: { ...ctx, agent: { ...ctx.agent, name: 'implementer' } },
    depth: { ...ctx, agent: { ...ctx.agent, depth: 2 } },
  };
  const rows = Object.entries(substitutes).flatMap(([kind, substitute]) => calls.map(([tool, input]) =>
    [`swapped ${kind} ${tool}`, cgBlocks(guard, substitute, tool, input, /wrong scoped child identity/)]));
  rows.push(['planner terminal', () => guard.lifecycle({ ...child.planner.lifecycle, status: 'completed' })],
    ...calls.map(([tool, input]) =>
      [`late planner ${tool}`, cgBlocks(guard, child.planner.ctx, tool, input, /read-only agent/)]));
  await cgRows(rows);
});


// OMP tags each extension entry and its relative imports separately, then rebinds the prepared
// factories for main, child and nested sessions. Each session has its own event bus and a child's
// lifecycle frames go to the session that spawned it. Node proves the module split and order only.
const GS_GATE = 'advisor-reconciliation-gate', GS_EDGE = 'enforce-agent-boundaries', GS_NESTED = 'nested-delegation-guard';
const GS_ENTRIES = [GS_GATE, GS_EDGE, GS_NESTED];
const GS_TOPIC = 'task:subagent:lifecycle';
const GS_SCOPED = 'src/refund/new.py';
const gsEntryUrl = name => new URL(`../../.omp/extensions/${name}.mjs`, import.meta.url);
const gsCoreUrl = new URL('../scripts/knowledge-core-task-guard.mjs', import.meta.url);
let gsSeq = 0;
async function gsImport(url, tag) {
  const tagged = new URL(url);
  tagged.searchParams.set('mtime', tag);
  const hooks = registerHooks({ resolve(specifier, context, next) {
    const result = next(specifier, context);
    const parentTag = context.parentURL && new URL(context.parentURL).searchParams.get('mtime');
    if (!parentTag || !/^\.\.?\//.test(specifier)) return result;
    const child = new URL(result.url);
    child.searchParams.set('mtime', parentTag);
    return { ...result, url: child.href };
  } });
  try { return await import(tagged.href); }
  finally { hooks.deregister(); }
}
async function gsLoad() {
  const loaded = {};
  for (const name of GS_ENTRIES) {
    const tag = String(++gsSeq);
    loaded[name] = { tag, exports: await gsImport(gsEntryUrl(name), tag) };
  }
  return loaded;
}
// `shared` puts every session on one bus, so a foreign gate can hear a gate-less session's probes.
function gsHost(loaded, { shared = false } = {}) {
  const buses = new Map(), emitted = [];
  // A session's bus outlives a rebind of its extensions; its session manager identifies it.
  const bus = ctx => {
    const key = shared ? null : ctx.sessionManager;
    if (!buses.has(key)) buses.set(key, new Map());
    return buses.get(key);
  };
  function session(ctx, names = GS_ENTRIES) {
    const disposers = [], tools = new Map(), bindings = [], start = { type: 'session_start' };
    const listeners = bus(ctx);
    // Publishers call every subscriber synchronously and need not await them.
    const deliver = (topic, payload) => Promise.all([...listeners.get(topic) ?? []].map(fn => fn(payload)));
    function bind(name) {
      const handlers = new Map();
      loaded[name].exports.default({ zod: g1ZodStub(), registerTool: tool => tools.set(tool.name, tool),
        on: (event, fn) => handlers.set(event, [...handlers.get(event) ?? [], fn]),
        events: {
          on(topic, fn) {
            if (!listeners.has(topic)) listeners.set(topic, new Set());
            listeners.get(topic).add(fn);
            const off = () => listeners.get(topic).delete(fn);
            disposers.push(off);
            return off;
          },
          emit(topic, payload) { emitted.push({ topic, payload }); return deliver(topic, payload); },
        } });
      const binding = { name, handlers };
      bindings.push(binding);
      return binding;
    }
    names.forEach(bind);
    // Every hook gets the original event; the first block wins and a revision applies after all allow.
    async function dispatch(event, payload, context = ctx, order = bindings) {
      // The native runner shuts all its extensions down concurrently.
      if (event === 'session_shutdown') {
        await Promise.all(order.flatMap(({ handlers }) => (handlers.get(event) ?? []).map(fn => fn(payload, context))));
        return;
      }
      let revised;
      const messages = [];
      for (const { name, handlers } of order) for (const fn of handlers.get(event) ?? []) {
        const result = await fn(payload, context);
        if (result?.block) return { block: true, entry: name, reason: result.reason };
        if (result?.input) revised = result.input;
        if (result?.message) messages.push(result.message);
      }
      if (event === 'before_agent_start') return messages;
      return revised && { input: revised };
    }
    return { ctx, tools, dispatch,
      start: () => dispatch('session_start', start),
      // An entry added to the running runner gets the stored start event object.
      add: name => dispatch('session_start', start, ctx, [bind(name)]),
      shutdown: () => dispatch('session_shutdown', {}),
      dispose: () => disposers.splice(0).forEach(off => off()),
      // The frame of a child that this session spawned.
      publish: event => deliver(GS_TOPIC, event),
      call: (toolName, input, { context, reverse = false } = {}) => dispatch('tool_call',
        { toolName, input, toolCallId: `gs-call-${++gsSeq}` }, context, reverse ? [...bindings].reverse() : bindings),
      entry: (name, event, payload) => dispatch(event, payload, ctx, bindings.filter(binding => binding.name === name)),
      only: name => (toolName, input) => dispatch('tool_call', { toolName, input, toolCallId: `gs-call-${++gsSeq}` },
        ctx, bindings.filter(binding => binding.name === name)),
      hooks: { get: event => (payload, context) => dispatch(event, payload, context) },
      events: { get: topic => payload => deliver(topic, payload) },
    };
  }
  return { session, emitted };
}
const gsPasses = (call, input) => async () => {
  const sent = structuredClone(input);
  const verdict = await call(input);
  assert.equal(verdict?.block ?? false, false, `${verdict?.entry} blocked: ${verdict?.reason}`);
  assert.deepEqual(verdict?.input ?? input, sent);
};
const gsRefuses = (call, reason) => async () => {
  const verdict = await call();
  assert.equal(verdict?.block, true, 'allowed');
  assert.match(verdict.reason, reason, `${reason} missing in: ${verdict.reason}`);
};
function gsSessionCtx(dir, cwd, id, agent) {
  const file = path.join(dir, `${id}.jsonl`);
  fs.writeFileSync(file, '{"type":"session"}\n');
  const sessionManager = { getSessionFile: () => file };
  return { cwd, agent, sessionManager };
}

// E: one attached main host and external writers pinned by TARGETS lines.
async function gsExternal(t, { loaded, shared } = {}) {
  const f = p2v016Root(t);
  f.write('.codegraph/codegraph.db', '');
  loaded ??= await gsLoad();
  const host = gsHost(loaded, { shared });
  const ctx = { ...f.main({ hasUI: false, ui: undefined }), sessionManager: gsSessionCtx(f.sessions, f.root, 'gs-main').sessionManager };
  const open = [];
  async function attach() {
    const main = host.session(ctx);
    const gate = await loadG1Gate(f.root, ctx, null, null, () => main);
    open.push(gate);
    return { ...main, shutdown: gate.shutdown };
  }
  const main = await attach();
  // Declares and spawns one writer. `begin` follows the native order: the spawning session gets the
  // started frame, then the child initializes.
  async function worker(id, owner = main, role = 'worker', file = 'src/a.py') {
    const callId = `gs-task-${id}`;
    const before = await owner.dispatch('tool_call', { toolName: 'task', toolCallId: callId,
      input: { tasks: [p2v016Task(role, p2v016Line(file))] } });
    assert.notEqual(before?.block, true, before?.reason);
    const spawn = await owner.dispatch('before_subagent_spawn', { parentToolCallId: callId, itemIndex: 0,
      agent: role, invocationKind: 'task' });
    assert.notEqual(spawn?.block, true, spawn?.reason);
    const childCtx = gsSessionCtx(f.sessions, f.root, id, { kind: 'sub', depth: 1, name: role, id });
    const child = host.session(childCtx);
    const event = { parentToolCallId: callId, index: 0, status: 'started', agent: role, id,
      sessionFile: childCtx.sessionManager.getSessionFile() };
    return Object.assign(child, { event, begin: () => { void owner.publish(event); return child.start(); },
      end: () => owner.publish({ ...event, status: 'completed' }) });
  }
  const close = async () => { for (const gate of open) await gate.shutdown(); };
  return { f, host, loaded, ctx, main, attach, worker, close };
}
const gsHelp = `${CG} --help`, gsQuery = `${CG} "x"`;

test('graph-state: VP-001 a started external worker passes help and a literal query in both entry orders', async t => {
  const e = await gsExternal(t);
  try {
    const worker = await e.worker('gs-worker');
    await worker.begin();
    await cgRows([gsHelp, gsQuery].flatMap(command => [
      [`control: gate entry alone ${command}`, gsPasses(input => worker.only(GS_GATE)('bash', input), { command })],
      [`configured order ${command}`, gsPasses(input => worker.call('bash', input), { command })],
      [`reversed order ${command}`, gsPasses(input => worker.call('bash', input, { reverse: true }), { command })],
    ]));
  } finally { await e.close(); }
});

test('graph-state: VP-002 control: compound, bridge, swapped session, revoked and completed workers stay refused', async t => {
  const e = await gsExternal(t);
  try {
    const worker = await e.worker('gs-worker');
    const query = () => worker.call('bash', { command: gsQuery });
    const swapped = gsSessionCtx(e.f.sessions, e.f.root, 'gs-other', worker.ctx.agent);
    const done = await e.worker('gs-done');
    await cgRows([
      ['before start', gsRefuses(query, /no matching approved child start/)],
      ['compound while live', async () => {
        await worker.begin();
        await gsRefuses(() => worker.call('bash', { command: `${gsQuery} && pwd` }), cgUsage)();
      }],
      ['bridge while live', gsRefuses(() => worker.call('bash',
        { command: 'python .agents/scripts/knowledge_runtime.py --host-server' }), /request the main host operation/)],
      ['swapped session', gsRefuses(() => worker.call('bash', { command: gsQuery }, { context: swapped }),
        /wrong scoped child identity/)],
      ['declared file stays writable', gsPasses(input => worker.call('write', input).then(v => v?.block ? v : undefined),
        { path: 'src/a.py', content: 'x\n' })],
      ['after completion', async () => {
        await done.begin();
        await done.end();
        await gsRefuses(() => done.call('bash', { command: gsQuery }), /no matching approved child start/)();
      }],
      ['workflow conflict revokes', async () => {
        scopeWorkflow(e.f, { id: 'wf-gs' });
        await gsRefuses(query, /workflow conflict/)();
      }],
      ['still revoked afterwards', gsRefuses(() => worker.call('write', { path: 'src/a.py', content: 'x\n' }),
        /no matching approved child start/)],
    ]);
  } finally { await e.close(); }
});

// N: a claimed, started managed implementer plus the standalone production fixture's worker dispatch.
async function gsNested(t) {
  const loaded = await gsLoad(), host = gsHost(loaded);
  let main;
  const g = await g1ClaimedGate(t, null, ctx => (main = host.session(ctx)));
  const { boundary, active } = g.info;
  const callId = 'gs-parent-call';
  const task = await main.dispatch('tool_call', { toolName: 'task', toolCallId: callId, input: { tasks: [
    { agent: 'implementer', task: `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${boundary.dispatch_id} ${active.sha256}` }] } });
  assert.notEqual(task?.block, true, task?.reason);
  const parentRoot = /Writer root: (.+)\n/.exec(task.input.tasks[0].task)[1];
  assert.equal(await main.dispatch('before_subagent_spawn', { parentToolCallId: callId, itemIndex: 0,
    agent: 'implementer', invocationKind: 'task' }), undefined);
  const parentId = 'gs-impl';
  const parentCtx = gsSessionCtx(g.sessions, g.root, parentId, { kind: 'sub', depth: 1, name: 'implementer', id: parentId });
  const parent = host.session(parentCtx);
  const parentEvent = { parentToolCallId: callId, index: 0, status: 'started', agent: 'implementer', id: parentId,
    sessionFile: parentCtx.sessionManager.getSessionFile() };
  const published = main.publish(parentEvent);
  await parent.start();
  await published;
  const dir = path.join(g.root, `.agents/orchestration/runtime/${g.workflow}-evidence`);
  assert.equal(fs.existsSync(path.join(dir, 'core-parent-live.json')), true, 'managed parent start must be published');

  fs.mkdirSync(path.join(g.root, '.agents/scripts'), { recursive: true });
  fs.copyFileSync(path.join(REPO_ROOT, '.agents/scripts/validate_subagent_dispatch.py'),
    path.join(g.root, '.agents/scripts/validate_subagent_dispatch.py'));
  fs.appendFileSync(path.join(g.root, '.git/info/exclude'), '\n.agents/scripts/\n');
  const state = g.read(g.stateRef);
  const scopeRef = state.artifacts.implementation_plan;
  const dispatchRef = `.agents/orchestration/runtime/${g.workflow}-evidence/gs-worker-dispatch.json`;
  const change = { operation: 'create', allowed_paths: [GS_SCOPED], expected_change: 'add one module' };
  g.write(dispatchRef, { workflow_id: g.workflow, workflow_name: state.workflow_name, current_state: state.current_state,
    agent: 'worker', delegated_owner: 'implementer', execution_mode: 'delegated_production', artifacts: state.artifacts,
    assignments: { requirement_ids: ['REQ-001'], task_ids: ['TASK-001'] }, worker_scope: change,
    mutation_boundary: { ownership: 'approved_production', write_intent: 'production', baseline_required: true,
      approved_scope_ref: scopeRef, workspace_baseline_ref: boundary.baseline.ref } });
  const production = { ownership: 'approved_production', write_intent: 'production', baseline_required: true,
    approved_scope_ref: scopeRef, workspace_baseline_ref: boundary.baseline.ref, ...change };
  function item(name, role, mutation) {
    const envelope = { protocol: 'nested-delegation/v1', delegation_id: name, parent: { id: parentId, role: 'implementer' },
      child: { role }, source: { kind: 'workflow', reference: 'approved mechanical delta' },
      context: { repository_root: g.root, requirements: ['REQ-001'], artifact_refs: [g.stateRef] },
      mutation_boundary: mutation, handoff: { context_preflight: true, evidence_refs: true },
      ...(mutation.write_intent === 'production' ? { worker_dispatch_ref: dispatchRef, runtime_state_ref: g.stateRef } : {}) };
    return { envelope, item: { name, agent: role, solutionSpace: 'One bounded approved change',
      task: ['Assignment', 'References', 'Scope and constraints', 'Completion and verification', 'Handoff',
        ENVELOPE_BEGIN, JSON.stringify(envelope), ENVELOPE_END].join('\n') } };
  }
  // Task, spawn and child binding. A refusal is returned; `begin` is left to the caller.
  async function spawn(name, role, mutation) {
    const built = item(name, role, mutation), nestedCall = `gs-nested-${name}`, id = nestedChildId(parentId, name);
    const before = await parent.dispatch('tool_call', { toolName: 'task', toolCallId: nestedCall,
      input: { context: 'approved nested context', tasks: [built.item] } });
    assert.notEqual(before?.block, true, `nested task must pass: ${before?.entry}: ${before?.reason}`);
    const spawned = await parent.dispatch('before_subagent_spawn', { agent: role, invocationKind: 'task', spawnKey: id,
      parentToolCallId: nestedCall, itemIndex: 0 });
    if (spawned?.block) return { refused: `${spawned.entry}: ${spawned.reason}` };
    const ctx = gsSessionCtx(g.sessions, g.root, id, { kind: 'sub', depth: 2, name: role, id, parentId });
    const child = host.session(ctx);
    const event = { parentToolCallId: nestedCall, index: 0, status: 'started', agent: role, id,
      sessionFile: ctx.sessionManager.getSessionFile() };
    return Object.assign(child, { event, envelope: built.envelope,
      begin: () => { void parent.publish(event); return child.start(); },
      prompt: () => child.dispatch('before_agent_start', { prompt: built.item.task }),
      async finish() {
        await child.dispatch('agent_end', {});
        const terminal = parent.publish({ ...event, status: 'completed' });
        return { terminal };
      } });
  }
  const receipts = () => fs.readdirSync(dir).filter(name => name.startsWith('core-writer-terminal-'));
  const reservations = () => fs.readdirSync(dir).filter(name => /^core-writer-[a-f0-9]{64}\.json$/.test(name));
  const liveMarker = () => fs.existsSync(path.join(dir, 'core-delegated-writer-live.json'));
  return { g, loaded, host, main, parent, parentId, parentRoot, parentEvent, dir, production, item, spawn,
    receipts, reservations, liveMarker };
}
const gsRootMessage = messages => {
  const found = messages.find(message => message.customType === 'omp-delegated-root');
  assert.ok(found, 'no delegated writer root message at prompt start');
  return /Delegated writer root: (.+?)\. Use/.exec(found.content)[1];
};
// A started production worker, or undefined after reporting the known pre-fix spawn refusal as not reached.
async function gsLiveWriter(t, n) {
  const worker = await n.spawn('worker1', 'worker', n.production);
  if (!worker.refused) return worker;
  assert.match(worker.refused, /core delegated writer/);
  t.skip(`not reached: spawn refused (${worker.refused})`);
}

test('graph-state: VP-003 an approved nested worker spawns, inspects, edits and hands back once without the main gate seeing its frames', async t => {
  const n = await gsNested(t), { g } = n;
  const tip = () => execFileSync('git', ['rev-parse', 'HEAD'], { cwd: g.root, encoding: 'utf8' });
  const head = tip();
  const worker = await n.spawn('worker1', 'worker', n.production);
  assert.equal(worker.refused, undefined, `spawn refused, later steps not reached: ${worker.refused}`);
  assert.equal(n.reservations().length, 1);
  await worker.begin();
  const workspace = gsRootMessage(await worker.prompt());
  assert.ok(path.isAbsolute(workspace) && workspace !== g.root && workspace !== n.parentRoot, workspace);
  await gsPasses(input => worker.call('bash', input), { command: `cd "${workspace}" && git status` })();
  const target = path.join(workspace, GS_SCOPED);
  // The nested guard needs an existing parent directory for a new file.
  fs.mkdirSync(path.dirname(target), { recursive: true });
  const input = { path: target, content: 'value = 3\n' };
  const edit = await worker.call('write', input);
  assert.notEqual(edit?.block, true, `${edit?.entry}: ${edit?.reason}`);
  assert.equal(fs.realpathSync.native(path.dirname(edit?.input?.path ?? target)), fs.realpathSync.native(path.dirname(target)));
  fs.writeFileSync(edit?.input?.path ?? target, input.content);
  await (await worker.finish()).terminal;
  await n.parent.publish({ ...worker.event, status: 'completed' });
  assert.equal(n.reservations().length, 1);
  assert.equal(n.receipts().length, 1);
  const receipt = g.read(`.agents/orchestration/runtime/${g.workflow}-evidence/${n.receipts()[0]}`);
  assert.equal(receipt.status, 'completed');
  assert.equal(receipt.handback.disposition, 'integrated');
  assert.equal(fs.readFileSync(path.join(n.parentRoot, GS_SCOPED), 'utf8'), input.content);
  assert.equal(fs.existsSync(path.join(g.root, GS_SCOPED)), false, 'checkout must stay unchanged');
  assert.equal(tip(), head);
  assert.equal(n.liveMarker(), false);
});

test('graph-state: VP-004 core and nested checks each confine the live nested writer', async t => {
  const n = await gsNested(t), { g } = n;
  const worker = await gsLiveWriter(t, n);
  if (!worker) return;
  await worker.begin();
  const workspace = gsRootMessage(await worker.prompt());
  fs.mkdirSync(path.join(workspace, 'src/refund'), { recursive: true });
  fs.mkdirSync(path.join(workspace, 'src/other'), { recursive: true });
  const tag = n.loaded[GS_GATE].tag;
  const core = (await gsImport(gsCoreUrl, tag)).createCoreTaskGuard({});
  const nested = await gsImport(gsEntryUrl(GS_NESTED), tag);
  const byCore = (tool, input) => () => core.guardWrite({ toolName: tool, input, toolCallId: `gs-${++gsSeq}` }, worker.ctx);
  const byNested = (tool, input) => () => {
    const reason = nested.evaluateNestedWorkerTool(tool, input, worker.envelope.mutation_boundary, g.root,
      worker.envelope, workspace);
    return reason ? { block: true, reason } : undefined;
  };
  const chain = (tool, input) => () => worker.call(tool, input);
  const inRoot = (root, command = 'git status') => ({ command: `cd "${root}" && ${command}` });
  const write = name => ({ path: name, content: 'x\n' });
  const shell = /run from the dispatched root/, narrow = /worker bash must be an approved narrow/;
  const scope = /outside exact approved scope/, exact = /outside exact approved paths/;
  const both = (label, tool, input, coreReason, nestedReason) => [
    [`core ${label}`, gsRefuses(byCore(tool, input), coreReason)],
    [`nested ${label}`, gsRefuses(byNested(tool, input), nestedReason)],
    [`chain ${label}`, gsRefuses(chain(tool, input), coreReason)],
  ];
  const ambiguous = write(`${workspace}/src/other/../refund/new.py`);
  await cgRows([
    ...both('bare bash', 'bash', { command: 'git status' }, shell, narrow),
    ...both('checkout bash', 'bash', inRoot(g.root), shell, narrow),
    ...both('parent root bash', 'bash', inRoot(n.parentRoot), shell, narrow),
    ...both('unapproved sibling', 'write', write(path.join(workspace, 'src/refund/other.py')), scope, exact),
    ...both('escaping edit', 'write', write('../outside.py'), /ambiguous path/, exact),
    ['core raw ambiguity', gsRefuses(byCore('write', ambiguous), /ambiguous path/)],
    ['chain raw ambiguity', gsRefuses(chain('write', ambiguous), /ambiguous path/)],
    ['nested normalizes the same spelling', () => assert.equal(byNested('write', ambiguous)(), undefined)],
    ['nested unsafe shell', gsRefuses(byNested('bash', inRoot(workspace, 'rm -rf src')), narrow)],
    ['static unsafe shell', gsRefuses(chain('bash', inRoot(workspace, 'rm -rf src')), /worker bash restricted/)],
    ['nothing written', () => {
      for (const file of [path.join(workspace, 'src/refund/other.py'), path.join(workspace, GS_SCOPED),
        path.join(path.dirname(workspace), 'outside.py')]) assert.equal(fs.existsSync(file), false, file);
    }],
  ]);
  await (await worker.finish()).terminal;
});

test('graph-state: VP-005 only the matching live identity uses or settles the nested writer', async t => {
  const n = await gsNested(t);
  const worker = await gsLiveWriter(t, n);
  if (!worker) return;
  const other = gsSessionCtx(n.g.sessions, n.g.root, 'gs-other', worker.ctx.agent);
  const early = () => worker.call('bash', { command: 'git status' });
  await gsRefuses(early, /no matching delegated writer/)();
  for (const foreign of [{ parentToolCallId: 'foreign' }, { index: 1 }])
    await n.parent.publish({ ...worker.event, ...foreign });
  await gsRefuses(early, /no matching delegated writer/)();
  await worker.begin();
  const workspace = gsRootMessage(await worker.prompt());
  const bash = context => () => worker.call('bash', { command: `cd "${workspace}" && git status` }, { context });
  await cgRows([
    ['matching identity', gsPasses(() => bash()(), {})],
    ['swapped session', gsRefuses(bash(other), /no matching delegated writer/)],
    ['swapped parent', gsRefuses(bash({ ...worker.ctx, agent: { ...worker.ctx.agent, parentId: 'foreign' } }),
      /no matching delegated writer|parent/)],
    ['foreign terminals do not settle', async () => {
      for (const foreign of [{ parentToolCallId: 'foreign' }, { index: 1 },
        { sessionFile: other.sessionManager.getSessionFile() }])
        await n.parent.publish({ ...worker.event, ...foreign, status: 'completed' });
      assert.equal(n.receipts().length, 0);
      await gsPasses(() => bash()(), {})();
    }],
    ['refused while closing and after', async () => {
      const { terminal } = await worker.finish();
      await gsRefuses(bash(), /delegated|worker bash restricted|no verified/)();
      await terminal;
      await gsRefuses(bash(), /worker bash restricted|no verified|no matching/)();
      assert.equal(n.receipts().length, 1);
    }],
    ['revived child gets nothing', async () => {
      await worker.dispatch('before_agent_start', { reason: 'revive', prompt: 'continue' });
      await gsRefuses(() => worker.call('write', { path: path.join(workspace, GS_SCOPED), content: 'x\n' }),
        /no matching|no verified|no writer|assign writes/)();
    }],
  ]);
});

const gsReadOnly = { ownership: 'workspace_write', write_intent: 'none', baseline_required: false, allowed_paths: [] };
// Both slots of one parent taken: a live production writer and a live explorer.
async function gsFullParent(t) {
  const n = await gsNested(t);
  const worker = await n.spawn('worker1', 'worker', n.production);
  assert.equal(worker.refused, undefined, worker.refused);
  await worker.begin();
  const workspace = gsRootMessage(await worker.prompt());
  const explorer = await n.spawn('explorer1', 'explorer', gsReadOnly);
  assert.equal(explorer.refused, undefined, explorer.refused);
  await explorer.begin();
  await explorer.prompt();
  let probes = 0;
  const probe = async () => (await n.spawn(`probe${++probes}`, 'explorer', gsReadOnly)).refused;
  const full = async () => assert.match(await probe() ?? 'third child admitted', /two active\/reserved/);
  const free = async () => assert.equal(await probe(), undefined);
  return { n, worker, workspace, explorer, full, free };
}

test('graph-state: VP-005 a terminal with a wrong index, session or agent keeps the production slot; the true one frees it once', async t => {
  const { n, worker, workspace, explorer, full, free } = await gsFullParent(t);
  const foreign = { index: { index: 1 }, 'native session': { sessionFile: explorer.event.sessionFile },
    agent: { agent: 'explorer' } };
  await cgRows([
    ['control: a third spawn is refused', full],
    ...Object.entries(foreign).flatMap(([label, change]) => ['completed', 'failed', 'aborted'].map(status =>
      [`wrong ${label}, ${status}`, async () => {
        await n.parent.publish({ ...worker.event, ...change, status });
        assert.equal(n.receipts().length, 0);
        assert.equal(n.liveMarker(), true);
        await full();
      }])),
    ['the writer keeps its access', gsPasses(input => worker.call('bash', input), { command: `cd "${workspace}" && git status` })],
    ['the true terminal frees exactly one slot', async () => {
      await (await worker.finish()).terminal;
      assert.equal(n.receipts().length, 1);
      await free();
      await full();
    }],
    ['its replay frees none', async () => {
      await n.parent.publish({ ...worker.event, status: 'completed' });
      await full();
    }],
  ]);
});

for (const [kind, breakHandback] of [
  ['lost with its channel', async (_n, adapters) => gsLoseChannel(adapters.at(-1))],
  ['refused by the host', async n => fs.writeFileSync(path.join(n.dir, 'core-delegated-writer-live.json'), '{}')],
]) test(`graph-state: VP-005 a production handback ${kind} keeps the slot`, async t => {
  const adapters = gsAdapters(t);
  const { n, worker, full } = await gsFullParent(t);
  const warn = t.mock.method(console, 'warn', () => {});
  await full();
  await breakHandback(n, adapters);
  await (await worker.finish()).terminal;
  assert.equal(n.receipts().length, 0);
  assert.equal(n.liveMarker(), true);
  if (kind === 'refused by the host')
    assert.ok(warn.mock.calls.some(call => /core delegated writer retained/.test(call.arguments[0])), 'the host request must fail');
  await full();
  await n.parent.publish({ ...worker.event, status: 'completed' });
  await full();
});

test('graph-state: VP-005 control: a lost reserve reply is never retried and a foreign parent terminal settles nothing', async t => {
  const n = await gsNested(t);
  const direct = await gsImport(gsCoreUrl, String(++gsSeq));
  const guard = direct.createCoreTaskGuard({});
  let sent = 0;
  guard.attach({ cwd: n.g.root }, async () => { sent++; throw Error('lost reply'); });
  t.after(() => guard.shutdown());
  const { envelope } = n.item('worker1', 'worker', n.production);
  const childId = nestedChildId(n.parentId, 'worker1');
  const reserve = () => direct.reserveCoreWriter(n.g.root, n.parent.ctx.agent, n.parentEvent.sessionFile, envelope,
    childId, 'gs-lost', 0);
  await assert.rejects(reserve(), /lost reply/);
  assert.equal(direct.delegatedWorkspace(n.g.root, childId), undefined);
  await assert.rejects(reserve(), /duplicate or invalid delegated launch/);
  assert.equal(sent, 1);
  for (const foreign of [{ parentToolCallId: 'foreign' }, { index: 1 }, { agent: 'tester' }])
    await n.main.publish({ ...n.parentEvent, ...foreign, status: 'completed' });
  assert.equal(fs.existsSync(path.join(n.dir, 'core-parent-live.json')), true);
  assert.equal(n.receipts().length, 0);
});

test('graph-state: VP-006 control: a session without its gate still enforces beside a gated runner on one shared bus', async t => {
  const e = await gsExternal(t, { shared: true });
  try {
    const worker = await e.worker('gs-worker');
    await worker.begin();
    const gateless = [GS_EDGE, GS_NESTED];
    const local = agent => e.host.session(gsSessionCtx(e.f.sessions, e.f.root, agent.id ?? 'gs-local-main', agent), gateless);
    const main = local({ kind: 'main' }), twin = local(worker.ctx.agent);
    const lone = local({ kind: 'sub', depth: 2, name: 'worker', id: 'gs-impl.lone', parentId: 'gs-impl' });
    const parent = local({ kind: 'sub', depth: 1, name: 'implementer', id: 'gs-impl' });
    for (const session of [main, twin, lone, parent]) await session.start();
    const write = { path: 'src/a.py', content: 'x\n' };
    await cgRows([
      ['gateless main reads', gsPasses(input => main.call('read', input), { path: 'src/a.py' })],
      ['gateless main cannot touch runtime', gsRefuses(() => main.call('write',
        { path: '.agents/orchestration/runtime/wf-x.json', content: '{}' }), /may not mutate workflow runtime state/)],
      ['gateless worker shell', gsRefuses(() => twin.call('bash', { command: 'rm -rf src' }), /worker bash restricted/)],
      ['gateless twin borrows no pin', gsRefuses(() => twin.call('bash', { command: gsQuery }), /worker bash restricted/)],
      ['gateless unverified nested write', gsRefuses(() => lone.call('write', write), /no verified dispatch envelope/)],
      ['gateless unvalidated spawn', gsRefuses(() => parent.dispatch('before_subagent_spawn',
        { agent: 'worker', invocationKind: 'task', spawnKey: 'gs-impl.none' }), /missing validated named task dispatch/)],
    ]);
  } finally { await e.close(); }
});

test('graph-state: VP-006 retired grants stay dead after a rebind, a revival, a replayed late gate and a hostless binding', async t => {
  const e = await gsExternal(t);
  try {
    const worker = await e.worker('gs-worker');
    await worker.begin();
    const query = child => () => child.only(GS_GATE)('bash', { command: gsQuery });
    const write = { path: 'src/a.py', content: 'x\n' };
    await e.main.shutdown();
    e.main.dispose();
    const replacement = await e.attach();
    const fresh = await e.worker('gs-fresh', replacement);
    await fresh.begin();
    const revived = e.host.session(worker.ctx);
    await revived.start();
    await revived.dispatch('before_agent_start', { reason: 'revive', prompt: 'continue' });
    const late = e.host.session(worker.ctx, [GS_EDGE, GS_NESTED]);
    await late.start();
    const unsafe = { toolName: 'bash', input: { command: 'rm -rf src' }, toolCallId: 'gs-late' };
    const standalone = await late.entry(GS_EDGE, 'tool_call', unsafe);
    await late.add(GS_GATE);
    const composed = await late.entry(GS_EDGE, 'tool_call', unsafe);
    await replacement.publish(worker.event);
    const hostless = gsHost(await gsLoad()).session(worker.ctx);
    await hostless.start();
    const gone = /no matching approved child start|declared targets revoked/;
    await cgRows([
      ['the sibling enforces before the late gate', () => assert.equal(standalone?.block, true)],
      ['the replayed start proves the late gate', () => assert.equal(composed, undefined)],
      ...[['retained child', worker], ['revived child', revived], ['late gate replay', late], ['hostless binding', hostless]]
        .flatMap(([label, child]) => [
          [`${label} query`, gsRefuses(query(child), gone)],
          [`${label} write`, gsRefuses(() => child.call('write', write), gone)],
        ]),
      ['replacement pin queries', gsPasses(input => fresh.only(GS_GATE)('bash', input), { command: gsQuery })],
      ['old callback revokes nothing', async () => {
        await worker.end();
        await query(fresh)().then(v => assert.notEqual(v?.block, true, v?.reason));
        const edit = await fresh.call('write', write);
        assert.notEqual(edit?.block, true, `${edit?.entry}: ${edit?.reason}`);
      }],
    ]);
  } finally { await e.close(); }
});

// The replacement child repeats root, ID, role and native session path, so only the attachment differs.
for (const role of CG_ROLES) test(`graph-state: VP-003 VP-006 a retired ${role} binding neither uses nor revokes its identical replacement's row`, async t => {
  const e = await gsExternal(t);
  try {
    const file = CG_FILES[role] === 'src/b.py' ? 'src/a.py' : CG_FILES[role];
    const old = await e.worker('gs-same', e.main, role, file);
    await old.begin();
    const calls = { 'bash query': ['bash', { command: gsQuery }], 'direct query': [CG, { query: 'x' }],
      edit: ['edit', { path: file }], write: ['write', { path: file, content: 'x\n' }] };
    const open = (child, [tool, input]) => async () => {
      const verdict = await child.call(tool, input);
      assert.equal(verdict?.block ?? false, false, `${verdict?.entry} blocked: ${verdict?.reason}`);
    };
    await cgRows(Object.entries(calls).map(([route, call]) => [`control: live ${route}`, open(old, call)]));
    await e.main.shutdown();
    e.main.dispose();
    const fresh = await e.worker('gs-same', await e.attach(), role, file);
    await fresh.begin();
    assert.deepEqual([fresh.event.sessionFile, fresh.ctx.cwd, fresh.ctx.agent],
      [old.event.sessionFile, old.ctx.cwd, old.ctx.agent]);
    // A live workflow makes an implementer's or worker's revalidation fail, which revokes the row it reaches.
    const underConflict = check => async () => {
      const { ref } = scopeWorkflow(e.f, { id: 'wf-gs' });
      try { await check(); } finally { fs.rmSync(path.join(e.f.root, ref)); }
    };
    await cgRows([
      ...Object.entries(calls).flatMap(([route, call]) => [
        // The direct tool is open to an unpinned implementer or worker; every other route needs the row.
        [`old ${route}`, underConflict(route === 'direct query' && role !== 'planner' ? open(old, call) :
          gsRefuses(() => old.call(...call), role === 'planner' ? /read-only agent/ :
            /no matching approved child start|declared targets revoked/))],
        [`replacement ${route} after it`, open(fresh, call)],
      ]),
      ['old read', underConflict(open(old, ['read', { path: file }]))],
    ]);
  } finally { await e.close(); }
});

// Host adapters the gate starts from now on. A queued `fault` script stands in for one adapter.
function gsAdapters(t, faults = []) {
  const spawn = cp.spawn, started = [];
  t.mock.method(cp, 'spawn', (command, args, options) => {
    if (!args?.includes('--host-server')) return spawn(command, args, options);
    const fault = faults.shift();
    const child = fault ? spawn(process.execPath, ['-e', fault], options) : spawn(command, args, options);
    started.push(child);
    return child;
  });
  syncBuiltinESMExports();
  t.after(() => { t.mock.restoreAll(); syncBuiltinESMExports(); });
  return started;
}
// Kills the adapter without any session shutdown. The gate's own exit listener runs first.
async function gsLoseChannel(child) {
  child.ref();
  const exited = new Promise(resolve => child.once('exit', resolve));
  child.kill();
  await exited;
}

test('graph-state: VP-006 a lost host channel revokes a live external worker for good', async t => {
  const adapters = gsAdapters(t);
  const e = await gsExternal(t);
  try {
    const worker = await e.worker('gs-worker');
    await worker.begin();
    const write = { path: 'src/a.py', content: 'x\n' };
    const refused = label => [['query', { command: gsQuery }], ['shell', { command: 'git status' }]]
      .map(([kind, input]) => [`${label} ${kind}`, gsRefuses(() => worker.call('bash', input), /no matching approved child start/)])
      .concat([[`${label} write`, gsRefuses(() => worker.call('write', write),
        /no matching approved child start|declared targets revoked/)]]);
    await cgRows([
      ['control: live query', gsPasses(input => worker.call('bash', input), { command: gsQuery })],
      ['control: live write', async () => assert.notEqual((await worker.call('write', write))?.block, true)],
    ]);
    await gsLoseChannel(adapters.at(-1));
    await cgRows(refused('after channel loss'));
    const fresh = await e.worker('gs-fresh', await e.attach());
    await fresh.begin();
    await cgRows([
      ['control: replacement pin queries', gsPasses(input => fresh.call('bash', input), { command: gsQuery })],
      ...refused('after a later attachment'),
    ]);
  } finally { await e.close(); }
});

test('graph-state: VP-006 a lost host channel revokes a live nested writer for good', async t => {
  const adapters = gsAdapters(t);
  const n = await gsNested(t), { g } = n;
  const worker = await n.spawn('worker1', 'worker', n.production);
  assert.equal(worker.refused, undefined, worker.refused);
  await worker.begin();
  const workspace = gsRootMessage(await worker.prompt());
  fs.mkdirSync(path.join(workspace, 'src/refund'), { recursive: true });
  const shell = { command: `cd "${workspace}" && git status` };
  const write = { path: path.join(workspace, GS_SCOPED), content: 'x\n' };
  const refused = label => [['bash', shell], ['write', write]].map(([tool, input]) =>
    [`${label} ${tool}`, gsRefuses(() => worker.call(tool, input), /no matching delegated writer/)]);
  await cgRows([['control: live bash', gsPasses(input => worker.call('bash', input), shell)]]);
  await gsLoseChannel(adapters.at(-1));
  await cgRows(refused('after channel loss'));
  const replacement = await loadG1Gate(g.root, g.ctx, null, null, () => n.host.session(g.ctx));
  try { await cgRows(refused('after a later attachment')); }
  finally { await replacement.shutdown(); }
  assert.equal(fs.existsSync(write.path), false);
  assert.equal(n.receipts().length, 0);
});

test('graph-state: VP-006 a failed or late handshake grants no attachment', async t => {
  const faults = [], adapters = gsAdapters(t, faults);
  const e = await gsExternal(t);
  try {
    await e.main.shutdown();
    e.main.dispose();
    const ready = pid => `console.log(JSON.stringify({ready:true,host:{pid:${pid},start_utc_ticks:'1'}}))`;
    // Wrong host identity; then a valid reply that arrives only once shutdown has closed stdin.
    for (const [late, fault] of [
      [false, `process.stdin.once('data',()=>${ready(1)});process.stdin.on('end',()=>process.exit())`],
      [true, `process.stdin.resume();process.stdin.on('end',()=>{${ready(process.pid)};setTimeout(()=>{},500)})`],
    ]) {
      const count = adapters.length;
      faults.push(fault);
      const main = e.host.session(e.ctx);
      const failed = assert.rejects(main.start(), /Host identity unavailable/);
      if (late) await main.shutdown();
      await failed;
      assert.equal(adapters.length, count + 1);
      // A granted attachment would refuse this second one for the same checkout.
      const replacement = await e.attach();
      const fresh = await e.worker(`gs-fresh-${late}`, replacement);
      await fresh.begin();
      await gsPasses(input => fresh.call('bash', input), { command: gsQuery })();
      await replacement.shutdown();
      replacement.dispose();
      if (!late) await main.shutdown();
      main.dispose();
    }
  } finally { await e.close(); }
});

test('graph-state: VP-006 with all three entries in one session each policy acts once', async t => {
  const n = await gsNested(t);
  const worker = await n.spawn('worker1', 'worker', n.production);
  assert.equal(worker.refused, undefined, worker.refused);
  await worker.begin();
  const roots = messages => messages.filter(message => message.customType === 'omp-delegated-root').length;
  assert.equal(roots(await worker.prompt()), 1);
  const unsafe = { toolName: 'bash', input: { command: 'rm -rf src' }, toolCallId: 'gs-once' };
  assert.equal((await worker.entry(GS_GATE, 'tool_call', unsafe))?.block, true);
  for (const name of [GS_EDGE, GS_NESTED]) {
    assert.equal(await worker.entry(name, 'tool_call', unsafe), undefined, `${name} refused again`);
    assert.deepEqual(await worker.entry(name, 'before_agent_start', { prompt: 'x' }), [], `${name} disclosed again`);
  }
  await (await worker.finish()).terminal;
  assert.equal(n.reservations().length, 1);
  assert.equal(n.receipts().length, 1);
});

const gsHostTools = ['create_workflow', 'put_evidence', 'inspect', 'submit', 'operation', 'tester_stage',
  'native_event', 'delegated_writer', 'knowledge_dispatch_arm'];
// Surface probe only: closures cannot be inspected, so this does not prove non-reachability.
function gsExposed(value, seen = new Set(), at = 'value') {
  if (value instanceof Map || value instanceof WeakMap) return [`${at} is a map`];
  if (typeof value === 'string') return /^[0-9a-f]{64}$/.test(value) ? [`${at} is a 64-hex secret`] : [];
  if (!value || typeof value !== 'object' || seen.has(value)) return [];
  seen.add(value);
  const entries = value instanceof Set ? [...value].map((item, i) => [i, item]) :
    Reflect.ownKeys(value).map(name => [name, value[name]]);
  return entries.flatMap(([name, item]) => typeof item === 'function' ? [`${at}.${String(name)} is callable`] :
    gsExposed(item, seen, `${at}.${String(name)}`));
}
test('graph-state: VP-007 control: no shared global, export, bus payload or child tool exposes host authority', async t => {
  const globals = new Set(Reflect.ownKeys(globalThis));
  const e = await gsExternal(t);
  const emitted = [e.host.emitted];
  try {
    const worker = await e.worker('gs-worker');
    await worker.begin();
    await cgRows(gsHostTools.map(tool => [`external child ${tool}`,
      gsRefuses(() => worker.call(tool, {}), /request the main host operation/)]));
  } finally { await e.close(); }
  const n = await gsNested(t);
  emitted.push(n.host.emitted);
  const state = fs.readFileSync(path.join(n.g.root, n.g.stateRef));
  await cgRows([
    ...gsHostTools.map(tool => [`managed child ${tool}`,
      gsRefuses(() => n.parent.call(tool, { workflow_id: n.g.workflow }), /request the main host operation/)]),
    ['host state unchanged', () => assert.deepEqual(fs.readFileSync(path.join(n.g.root, n.g.stateRef)), state)],
    ['child tool list', () => assert.deepEqual([...n.parent.tools.keys()].filter(name => !gsHostTools.includes(name)), [])],
    ['no new global', () => assert.deepEqual(Reflect.ownKeys(globalThis).filter(name => !globals.has(name)), [])],
    ['entry exports', () => assert.deepEqual(GS_ENTRIES.flatMap(name => Object.entries(n.loaded[name].exports)
      .flatMap(([key, value]) => typeof value === 'function' ? [] : gsExposed(value, new Set(), `${name}.${key}`))), [])],
    ['bus payloads', () => assert.deepEqual(emitted.flat().flatMap(({ topic, payload }) =>
      typeof payload === 'function' ? [`${topic} is callable`] : gsExposed(payload, new Set(), topic)), [])],
  ]);
});

test('graph-state: VP-008 control: read-only nested worker and explorer inspect and finish without a writer', async t => {
  const n = await gsNested(t);
  for (const [name, role, mutation] of [
    ['reader1', 'worker', { ownership: 'read_only', write_intent: 'none', baseline_required: false, allowed_paths: [] }],
    ['reader2', 'explorer', { ownership: 'workspace_write', write_intent: 'none', baseline_required: false, allowed_paths: [] }],
  ]) {
    const child = await n.spawn(name, role, mutation);
    assert.equal(child.refused, undefined, child.refused);
    await child.begin();
    await child.prompt();
    await cgRows([
      [`${role} git status`, gsPasses(input => child.call('bash', input), { command: 'git status' })],
      [`${role} direct explore`, gsPasses(input => child.call(CG, input), { query: 'x' })],
      [`${role} write`, gsRefuses(() => child.call('write', { path: GS_SCOPED, content: 'x\n' }),
        role === 'worker' ? /no matching delegated writer/ : /wrong support path kind/)],
      [`${role} unsafe shell`, gsRefuses(() => child.call('bash', { command: 'rm -rf src' }),
        role === 'worker' ? /worker bash restricted/ : /limited to safe inspection/)],
    ]);
    await (await child.finish()).terminal;
    assert.equal(n.reservations().length, 0);
    assert.equal(n.liveMarker(), false);
  }
});

// ---- role-bash: role-based OMP bash policy (PRE-001; red until the policy ships) ----
// Each policy is one temporary copy of the hook trees with its own .omp/bash-policy.json, so the
// loaded hooks read that file. Fixtures are built once per policy and shared by the rows. Verdicts
// only: no submitted command is ever executed.
const RB_POLICY = '.omp/bash-policy.json';
const rbCleanups = [];
const rbT = { after: fn => rbCleanups.push(fn) };
after(async () => { for (const fn of rbCleanups.splice(0).reverse()) await fn(); });
const rbPolicy = level => ({ planner: level, worker: level, implementer: level, tester: level, code_reviewer: 'inspect' });
const rbInvalid = {
  absent: null, 'malformed JSON': '{"planner":',
  incomplete: (({ tester, ...rest }) => rest)(rbPolicy('inspect')),
  'extra role': { ...rbPolicy('inspect'), thinker: 'inspect' },
  'unknown level': { ...rbPolicy('inspect'), planner: 'root' },
  'reviewer full': { ...rbPolicy('inspect'), code_reviewer: 'full' },
  'reviewer codegraph': { ...rbPolicy('inspect'), code_reviewer: 'codegraph' },
};
// `policy`: object or raw text to write, null for an absent file.
function rbTree(policy) {
  const dir = tempDir('role-bash-');
  rbT.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  for (const ref of ['.agents/scripts', '.omp/extensions'])
    fs.cpSync(path.join(REPO_ROOT, ref), path.join(dir, ref), { recursive: true });
  const file = path.join(dir, RB_POLICY);
  const put = value => {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, typeof value === 'string' ? value : JSON.stringify(value));
  };
  if (policy !== null) put(policy);
  return { dir, file, put, url: ref => pathToFileURL(path.join(dir, ref)).href };
}
async function rbWriters(policy, { index = true, prepare } = {}) {
  const tree = rbTree(policy);
  const { createCoreTaskGuard } = await import(tree.url('.agents/scripts/knowledge-core-task-guard.mjs'));
  const { default: edge } = await import(tree.url('.omp/extensions/enforce-agent-boundaries.mjs'));
  const handlers = new Map();
  edge({ on: (name, callback) => handlers.set(name, callback) });
  const f = p2v016Root(rbT, { prepare });
  if (index) f.write('.codegraph/codegraph.db', '');
  const guard = createCoreTaskGuard({});
  guard.attach(f.main(), () => { throw Error('unexpected host channel request'); });
  rbT.after(() => guard.shutdown());
  const roles = CG_WRITERS;
  const d = await p2v016Dispatch(f, guard, roles.map(role => p2v016Task(role, p2v016Line(CG_FILES[role]))));
  p2v016Admitted(d, 'role-bash writers');
  const child = {};
  for (const [i, role] of roles.entries()) child[role] = await p2v016Start(f, guard, d, i, `rb-${role}`);
  const r = await p2v016Dispatch(f, guard, [{ agent: 'code_reviewer', task: 'write_intent: none' }]);
  p2v016Admitted(r, 'role-bash reviewer');
  child.code_reviewer = await p2v016Start(f, guard, r, 0, 'rb-code_reviewer');
  const outside = path.join(f.base, 'outside');
  fs.mkdirSync(outside);
  fs.symlinkSync(outside, path.join(f.root, 'escape'), 'junction');
  return { tree, f, guard, child, outside, boundary: handlers.get('tool_call') };
}
const rbFixtures = new Map();
const rbFixture = (key, policy, options) => {
  if (!rbFixtures.has(key)) rbFixtures.set(key, rbWriters(policy, options));
  return rbFixtures.get(key);
};
const rbLevels = ['codegraph', 'inspect', 'full'];
const rbLevelFixture = level => rbFixture(level, rbPolicy(level));
// The configured order is core then boundary; `reverse` runs the boundary first. Both get the original event.
async function rbAsk(w, role, input, { reverse = false, ctx = w.child[role].ctx } = {}) {
  const event = { toolName: 'bash', input, toolCallId: `rb-${++cgSeq}` };
  const core = async () => {
    const v = await w.guard.guardWrite(event, ctx);
    return v?.block ? { block: true, hook: 'core', reason: v.reason } : null;
  };
  const edge = async () => {
    const v = await w.boundary(event, ctx);
    return v?.block ? { block: true, hook: 'boundary', reason: v.reason } : null;
  };
  for (const step of reverse ? [edge, core] : [core, edge]) {
    const v = await step();
    if (v) return v;
  }
  return { block: false };
}
const rbAllow = (w, role, input, options) => async () => {
  const v = await rbAsk(w, role, input, options);
  assert.equal(v.block, false, `${v.hook} refused: ${v.reason}`);
};
// A policy refusal names role, effective level, the file and a remedy, and shows no explore syntax.
const rbIdentity = (role, level) => [new RegExp(`\\b${role}\\b`), new RegExp(`\\b${level}\\b`),
  /\.omp\/bash-policy\.json/, /\b(restart|raise|edit|set)\b/i];
const rbRefuse = (w, role, level, input, options) => async () => {
  const v = await rbAsk(w, role, input, options);
  assert.equal(v.block, true, 'allowed');
  if (options?.hook) assert.equal(v.hook, options.hook, `${v.hook} refused: ${v.reason}`);
  if (!level) return;
  for (const pattern of rbIdentity(role, level)) assert.match(v.reason, pattern, `${pattern} missing in: ${v.reason}`);
  assert.doesNotMatch(v.reason, cgUsage, `explore syntax shown for an unrelated command: ${v.reason}`);
};
const RB_VIEWS = ['git status', 'git diff -U0', 'git diff --no-index a b', 'cat README.md', 'ls -la', 'ls', 'head -20 f',
  'rg -n -i x', 'tail f', 'wc f', 'grep x f', 'pwd', 'git diff HEAD~1', 'git show HEAD^',
  "grep -rn --include='*.js' x .", 'git log --format="%h %s"', "rg -n 'a|b' src", 'rg -n "a|b" src', 'cat *.md'];
const RB_FULL_ONLY = ['ls && pwd', 'ls | wc', 'ls > out', 'mvn compile', './mvnw compile', 'rg "--pre"=sh x',
  'rg --hostname-bin=x x', 'rg -nz x', 'rg --search-zip x', 'cat $HOME/x', 'cat {a,b}', 'cat "$(pwd)"', "git grep 'a|b'",
  'git diff --output=x', 'git diff --ext-diff', 'git grep -Osh x', 'git grep -nOsh x', 'git grep --op=sh x',
  'git grep --open-files-in-pager=sh x', 'git -C . status', 'git --git-dir=x status', 'git --work-tree=x status',
  'git --paginate status', 'git diff "--out"put=x', 'git diff "--output=x"'];
// Unquoted `*` in an option-like word may expand into a refused Git/rg option after the check.
const RB_STAR_ALLOW = ['rg x src/*.js', 'git diff -- *.js', 'rg x -- *.js', "git diff -- '*.js'", "rg -g '*.js' x",
  'cat *.md', 'ls *.js', 'grep x *.js'];
const RB_STAR_REFUSE = ['git diff --out*', 'rg x *', 'rg x *.js', 'git diff *.js', 'git grep -e -- -O*'];
const RB_FIELDS_INSPECT = [{ async: false }, { pty: false }, { i: 'Reading' }, { timeout: 30 },
  { name: null, ready: null, notify: null, cwd: null, pty: null, timeout: null }, { cwd: '.' }, { cwd: 'src' }];
const RB_FIELDS_FULL = [{ cwd: '..' }, { cwd: 'escape' }, { pty: true }, { async: true }, { env: { A: '1' } },
  { name: 'svc' }, { ready: { log: 'up' } }, { notify: 'x' }, { i: 5 }, { timeout: '5' }];
const RB_QUERY = `${CG} x`;
const RB_RUNTIME_QUERY = `${CG} '.agents/orchestration/runtime/x.json'`;
const RB_RUNTIME_COMMANDS = ['cat .agents/orchestration/runtime/x.json',
  'printf x > .agents/orchestration/runtime/x.json', 'rm -f .agents/orchestration/runtime/x.json'];
const RB_OPAQUE_BRIDGE = 'mcp-intellij execute_terminal_command --command "python .agents/scripts/knowledge_runtime.py --host-server"';
const RB_OPAQUE_BRIDGES = [RB_OPAQUE_BRIDGE, `bash -c ${JSON.stringify(RB_OPAQUE_BRIDGE)}`];

for (const level of rbLevels) {
  test(`role-bash: PRE-O-002 ${level} level passes exactly its matrix through both hooks`, async () => {
    const w = await rbLevelFixture(level);
    const view = level !== 'codegraph', full = level === 'full';
    const rows = [];
    const expect = (role, allowed, input) => rows.push([`${role} ${allowed ? 'allow' : 'refuse'} ${JSON.stringify(input)}`,
      allowed ? rbAllow(w, role, input) : rbRefuse(w, role, level, input)]);
    for (const role of CG_WRITERS) {
      expect(role, true, { command: RB_QUERY });
      expect(role, true, { command: `${CG} --help` });
      for (const command of RB_VIEWS) expect(role, view, { command });
      for (const command of RB_FULL_ONLY) expect(role, full, { command });
      for (const field of RB_FIELDS_INSPECT) expect(role, view, { command: 'cat README.md', ...field });
      for (const field of [...RB_FIELDS_FULL, { cwd: w.outside }]) expect(role, full, { command: 'cat README.md', ...field });
      // An explore query with cwd '.' is an inspect envelope; the codegraph level keeps the old field rule.
      rows.push([`${role} ${level} query with cwd`, view
        ? rbAllow(w, role, { command: RB_QUERY, cwd: '.' }) : rbRefuse(w, role, null, { command: RB_QUERY, cwd: '.' })]);
      expect(role, view, { command: `cat '${w.outside.replaceAll('\\', '/')}/x.txt'` });
    }
    for (const role of ['planner', 'worker']) {
      for (const command of RB_STAR_ALLOW) expect(role, view, { command });
      for (const command of RB_STAR_REFUSE) expect(role, full, { command });
    }
    await cgRows(rows);
  });
}

test('role-bash: CR-001 inspect refuses a case-only sibling cwd but allows physical checkout aliases', async t => {
  let enabled = false, unavailable;
  const prepare = base => {
    try {
      execFileSync('fsutil', ['file', 'setCaseSensitiveInfo', base, 'enable'], { stdio: 'pipe' });
      enabled = true;
    } catch (error) {
      unavailable = String(error.stdout ?? '').trim() || String(error.stderr ?? '').trim() || error.message;
    }
  };
  const w = await rbWriters(rbPolicy('inspect'), { prepare });
  if (!enabled) return t.skip(`CR-001: cannot enable case-sensitive fixture (${unavailable})`);
  const sibling = path.join(w.f.base, 'REPO'), alias = path.join(w.f.base, 'Repo');
  assert.equal(fs.existsSync(sibling), false, 'fixture must distinguish repo and REPO');
  fs.mkdirSync(sibling);
  fs.mkdirSync(path.join(sibling, 'src'));
  fs.symlinkSync(w.f.root, alias, 'junction');
  await cgRows(['planner', 'code_reviewer'].flatMap(role => [
    ...[sibling, path.join(sibling, 'src')].map(cwd =>
      [`${role} sibling`, rbRefuse(w, role, 'inspect', { command: 'cat README.md', cwd })]),
    ...[w.f.root, path.join(w.f.root, 'src'), alias, path.join(alias, 'src')].map(cwd =>
      [`${role} checkout`, rbAllow(w, role, { command: 'cat README.md', cwd })]),
  ]));
  const ordinary = await rbLevelFixture('inspect');
  const otherSpelling = path.join(path.dirname(ordinary.f.root), 'REPO');
  assert.equal(fs.realpathSync.native(otherSpelling), fs.realpathSync.native(ordinary.f.root));
  await cgRows(['planner', 'code_reviewer'].map(role =>
    [`${role} same directory spelling`, rbAllow(ordinary, role, { command: 'cat README.md', cwd: otherSpelling })]));
});

test('role-bash: CR-002 inspect blocks helper-starting Git options and preserves safe controls and reviewer legacy', async () => {
  const w = await rbLevelFixture('inspect');
  const refused = ['git grep --textconv x', 'git grep --textc x', 'git status --help',
    'git log --show-signature', 'git log --format=%GG', 'git show --pretty="%h %G?"',
    'git log --remerge-diff', 'git show --diff-merges=remerge', 'git log --diff-merges r',
    'git diff --textconv', 'git show --textc', 'git log --format="%+G?"',
    'git log --format="%-G?"', 'git log --format="% G?"'];
  const allowed = ['git grep --no-textconv x', 'git log --no-show-signature', 'git status -h',
    'git log --format="%h %s"', 'git log --format="%%G"', 'git log -p'];
  await cgRows([
    ...['planner', 'worker'].flatMap(role => [
      ...refused.map(command => [`${role} refuse ${command}`, rbRefuse(w, role, 'inspect', { command })]),
      ...allowed.map(command => [`${role} allow ${command}`, rbAllow(w, role, { command })]),
    ]),
    ...['git grep --textconv x', 'git status --help', 'git log --show-signature'].map(command =>
      [`reviewer legacy ${command}`, rbAllow(w, 'code_reviewer', { command })]),
  ]);
});

test('role-bash: CR-003 attached diff values keep the path separator without allowing grep option globs', async () => {
  const w = await rbLevelFixture('inspect');
  await cgRows(['planner', 'worker'].flatMap(role => [
    ...['git diff -U0 -- *.js', 'git diff --stat -- *.js'].map(command =>
      [`${role} ${command}`, rbAllow(w, role, { command })]),
    [`${role} grep option glob`, rbRefuse(w, role, 'inspect', { command: 'git grep -e -- -O*' })],
  ]));
});

for (const [finding, allowed, refused] of [
  ['CR-005', ["git log --format='%%G'"], [
    "git log --format='%\u2028%G?'", "git log --format='%\u2029%G?'", "git log --format='%%%G?'",
  ]],
  ['CR-006', ["git grep -F -e '--textconv'", "git grep -e '--output' x", "rg -e '--diff-merges' readme.md"], [
    'git grep -f -e --textconv x', 'git grep -e x --textconv', "git grep -e '--textconv' -Osh",
    "rg -e '--pre' --pre=sh", 'git grep -e --text* x', 'git grep -e * x', 'git grep -e -- -O*',
  ]],
  ['CR-007', ['git diff -Sfoo -- *.js', 'git --no-pager diff -Gfoo -- *.js', 'git log -Sfoo -- *.js'], [
    'git diff -S -- *.js', 'git grep -Sfoo -- *.js',
  ]],
]) {
  test(`role-bash: ${finding} inspect preserves pattern values and refuses unsafe options`, async () => {
    const w = await rbLevelFixture('inspect');
    await cgRows(['planner', 'worker'].flatMap(role => [
      ...allowed.map(command => [`${role} allow ${command}`, rbAllow(w, role, { command })]),
      ...refused.map(command => [`${role} refuse ${command}`, rbRefuse(w, role, 'inspect', { command })]),
    ]));
  });
}

test('role-bash: CR-004 a managed depth-one reviewer gains views and queries but not runtime queries', async t => {
  const output = execFileSync(g1Python, ['-B', '-c', [
    'import sys,json,unittest',
    'sys.path.insert(0,sys.argv[1])',
    'from test_runtime_state_publication import armed_operations_fixture',
    'root,workflow,state=armed_operations_fixture(unittest.TestCase(), "armed_code_review")',
    'print(json.dumps(dict(root=str(root),workflow=workflow,stateRef=state)))',
  ].join('\n'), path.dirname(g1Driver)],
  { cwd: REPO_ROOT, encoding: 'utf8', timeout: 900000, maxBuffer: 1 << 29 });
  const source = JSON.parse(output.trim().split('\n').at(-1));
  t.after(() => removeFixtureRoot(source.root));
  const g = await g1ClaimedGate(t, source);
  assert.equal(g.info.boundary.role, 'code_reviewer');
  fs.mkdirSync(path.join(g.root, '.codegraph'), { recursive: true });
  fs.writeFileSync(path.join(g.root, '.codegraph/codegraph.db'), '');
  const toolCallId = 'rb-managed-review';
  const task = { toolName: 'task', toolCallId, input: { tasks: [{
    agent: 'code_reviewer',
    task: `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${g.info.boundary.dispatch_id} ${g.info.active.sha256}`,
  }] } };
  assert.notEqual((await g.hooks.get('tool_call')(task, g.ctx))?.block, true);
  assert.equal(await g.hooks.get('before_subagent_spawn')({
    parentToolCallId: toolCallId, itemIndex: 0, agent: 'code_reviewer', invocationKind: 'task',
  }, g.ctx), undefined);
  const sessionFile = path.join(g.sessions, 'rb-managed-review.jsonl');
  fs.writeFileSync(sessionFile, '{"type":"session"}\n');
  await g.events.get('task:subagent:lifecycle')({
    parentToolCallId: toolCallId, index: 0, agent: 'code_reviewer',
    id: 'rb-managed-review', sessionFile, status: 'started',
  });
  const ctx = { cwd: g.root, agent: { kind: 'sub', name: 'code_reviewer', depth: 1, id: 'rb-managed-review' },
    sessionManager: { getSessionFile: () => sessionFile } };
  await cgRows([
    ...['cat README.md', RB_QUERY].map(command => [command, async () =>
      assert.notEqual((await g.hooks.get('tool_call')({ toolName: 'bash', toolCallId: `rb-managed-${++cgSeq}`, input: { command } }, ctx))?.block, true)]),
    ['runtime query', async () => {
      const v = await g.hooks.get('tool_call')({
        toolName: 'bash', toolCallId: `rb-managed-${++cgSeq}`, input: { command: RB_RUNTIME_QUERY },
      }, ctx);
      assert.equal(v?.block, true);
      assert.match(v.reason, /runtime|orchestration/i);
    }],
  ]);
});

test('role-bash: CR-004 an ordinary reviewer runtime query is refused by the runtime check', async () => {
  const w = await rbLevelFixture('inspect');
  const v = await rbAsk(w, 'code_reviewer', { command: RB_RUNTIME_QUERY });
  assert.equal(v.block, true);
  assert.match(v.reason, /runtime|orchestration/i);
});

test('role-bash: PRE-O-002 configured full opens runtime bash but preserves bridge and edit/write limits', async () => {
  const rows = [];
  for (const level of rbLevels) {
    const w = await rbLevelFixture(level);
    for (const role of CG_WRITERS) {
      for (const command of p2v017Bridges)
        rows.push([`${level} ${role} ${command}`, async () => {
          const v = await rbAsk(w, role, { command });
          assert.equal(v.block, true, 'allowed');
          assert.match(v.reason, /main host operation/);
        }]);
      for (const command of RB_RUNTIME_COMMANDS)
        rows.push([`${level} ${role} ${command}`, level === 'full'
          ? rbAllow(w, role, { command }) : rbRefuse(w, role, null, { command })]);
      // The three original roles retain their literal-query exception at restricted levels.
      rows.push([`${level} ${role} runtime query`, role === 'tester' && level !== 'full'
        ? rbRefuse(w, role, null, { command: RB_RUNTIME_QUERY }) : rbAllow(w, role, { command: RB_RUNTIME_QUERY })]);
      if (level === 'full') {
        const forward = role === 'worker' ? { hook: 'core' } : undefined;
        // The core hook decides for the other roles; only pinned workers use boundary bash policy.
        const reverse = { reverse: true, hook: role === 'worker' ? 'boundary' : undefined };
        for (const command of RB_OPAQUE_BRIDGES) {
          rows.push([`${level} ${role} opaque bridge ${command}`, rbRefuse(w, role, null, { command }, forward)]);
          rows.push([`${level} ${role} reverse opaque bridge ${command}`, rbRefuse(w, role, null, { command }, reverse)]);
        }
        rows.push([`${level} ${role} missing command`, rbRefuse(w, role, null, {}, forward)]);
        rows.push([`${level} ${role} reverse missing command`, rbRefuse(w, role, null, {}, reverse)]);
      }
      if (level === 'full') for (const toolName of ['edit', 'write'])
        rows.push([`${role} runtime ${toolName}`, async () => {
          const v = await w.guard.guardWrite({ toolName, input: {
            path: '.agents/orchestration/runtime/x.json', content: 'x', oldText: '{}', newText: 'x',
          } }, w.child[role].ctx);
          assert.equal(v?.block, true, 'allowed');
        }]);
    }
  }
  await cgRows(rows);
});

test('role-bash: PRE-O-002 both entry orders give the same verdict', async () => {
  const w = await rbLevelFixture('inspect');
  const rows = [];
  for (const role of ['planner', 'worker', 'tester'])
    for (const [command, allowed] of [['cat README.md', true], [RB_QUERY, true], ['rg x src/*.js', true],
      ['ls && pwd', false], ['git diff --out*', false]])
      rows.push([`${role} reverse ${command}`, allowed
        ? rbAllow(w, role, { command }, { reverse: true }) : rbRefuse(w, role, 'inspect', { command }, { reverse: true })]);
  await cgRows(rows);
});

test('role-bash: PRE-O-002 a missing index blocks queries except at full, and help never needs one', async () => {
  const rows = [];
  for (const level of ['inspect', 'full']) {
    const w = await rbFixture(`bare-${level}`, rbPolicy(level), { index: false });
    for (const role of CG_WRITERS) {
      rows.push([`${level} ${role} help without index`, rbAllow(w, role, { command: `${CG} --help` })]);
      rows.push([`${level} ${role} query without index`, level === 'full'
        ? rbAllow(w, role, { command: RB_QUERY }) : rbRefuse(w, role, null, { command: RB_QUERY })]);
    }
  }
  await cgRows(rows);
});

test('role-bash: PRE-O-002 control: after a writer ends even help fails', async () => {
  const w = await rbFixture('ended', rbPolicy('inspect'));
  for (const role of CG_WRITERS) await w.guard.lifecycle({ ...w.child[role].lifecycle, status: 'completed' });
  await cgRows(CG_WRITERS.flatMap(role => [`${CG} --help`, 'cat README.md'].map(command =>
    [`${role} ${command}`, rbRefuse(w, role, null, { command })])));
});

const rbReviewerLegacy = ['git status', 'pwd', 'git diff --output=x', 'git diff --ext-diff', 'git grep -Osh x', 'git diff --out*',
  'git diff *.js', 'git grep -e -- -O*'];
const rbReviewerViews = ['cat README.md', 'ls -la', 'rg -n x', 'cat *.md', RB_QUERY, `${CG} --help`];

test('role-bash: PRE-O-003 a depth-one reviewer gains views and indexed queries under valid inspect', async () => {
  const w = await rbLevelFixture('inspect');
  await cgRows([
    ...rbReviewerViews.map(command => [command, rbAllow(w, 'code_reviewer', { command })]),
    ['query envelope', rbAllow(w, 'code_reviewer', { command: RB_QUERY, i: 'Querying index', timeout: 30, pty: false })],
    ['view envelope', rbAllow(w, 'code_reviewer', { command: 'ls -la', async: false, pty: false, cwd: null })],
  ]);
});

test('role-bash: PRE-O-003 control: legacy Git and pwd accepts pass with any fields, valid policy or not', async () => {
  const rows = [];
  for (const [kind, policy] of [['valid', rbPolicy('inspect')], ...Object.entries(rbInvalid)]) {
    const w = await rbFixture(kind === 'valid' ? 'inspect' : `bad-${kind}`, policy);
    for (const command of rbReviewerLegacy)
      for (const field of [{}, { pty: true }, { env: { A: '1' }, cwd: '..', async: true }])
        rows.push([`${kind} ${command} ${JSON.stringify(field)}`, rbAllow(w, 'code_reviewer', { command, ...field })]);
  }
  await cgRows(rows);
});

test('role-bash: PRE-O-003 control: a reviewer still refuses writes, composition, direct MCP and nested calls', async () => {
  const w = await rbLevelFixture('inspect');
  const ctx = w.child.code_reviewer.ctx;
  const deep = { ...ctx, agent: { ...ctx.agent, depth: 2 } };
  await cgRows([
    ...['npm test', 'mvn compile', 'ls && pwd', 'ls > out', 'rg -nz x', 'git diff HEAD~1 | cat'].map(command =>
      [command, rbRefuse(w, 'code_reviewer', null, { command })]),
    ['direct explore', async () => {
      const v = await cgCall(w.guard, ctx, CG, { query: 'x' });
      assert.equal(v.block, true, 'allowed');
    }],
    ['write', async () => assert.equal((await cgCall(w.guard, ctx, 'write', { path: 'src/a.py', content: 'x' })).block, true)],
    ...['cat README.md', RB_QUERY].map(command => [`depth two ${command}`,
      rbRefuse(w, 'code_reviewer', null, { command }, { ctx: deep })]),
  ]);
});

test('role-bash: PRE-O-003 an invalid policy gives a reviewer only the legacy accepts and says so', async () => {
  const rows = [];
  for (const [kind, policy] of Object.entries(rbInvalid)) {
    const w = await rbFixture(`bad-${kind}`, policy);
    for (const command of rbReviewerViews) rows.push([`${kind} ${command}`, async () => {
      const v = await rbAsk(w, 'code_reviewer', { command });
      assert.equal(v.block, true, 'allowed');
      for (const pattern of [/code_reviewer/, /fallback/i, /\.omp\/bash-policy\.json/])
        assert.match(v.reason, pattern, `${pattern} missing in: ${v.reason}`);
    }]);
  }
  await cgRows(rows);
});

test('role-bash: PRE-O-001 control: an invalid policy restores the old rights of every role', async () => {
  const rows = [];
  for (const [kind, policy] of Object.entries(rbInvalid)) {
    const w = await rbFixture(`bad-${kind}`, policy);
    for (const role of CG_ROLES) {
      rows.push([`${kind} ${role} query`, rbAllow(w, role, { command: RB_QUERY })]);
      for (const command of ['ls', 'mvn compile', 'cat README.md'])
        rows.push([`${kind} ${role} ${command}`, rbRefuse(w, role, null, { command })]);
    }
    for (const command of ['ls', 'mvn compile', RB_QUERY]) rows.push([`${kind} tester ${command}`, rbAllow(w, 'tester', { command })]);
    for (const command of [...RB_RUNTIME_COMMANDS, RB_RUNTIME_QUERY])
      rows.push([`${kind} tester runtime ${command}`, rbRefuse(w, 'tester', null, { command })]);
    for (const command of RB_OPAQUE_BRIDGES) {
      rows.push([`${kind} tester opaque bridge ${command}`, rbRefuse(w, 'tester', null, { command })]);
      rows.push([`${kind} tester reverse opaque bridge ${command}`, rbRefuse(w, 'tester', null, { command }, { reverse: true })]);
    }
    rows.push([`${kind} reviewer view`, rbRefuse(w, 'code_reviewer', null, { command: 'cat README.md' })]);
  }
  await cgRows(rows);
});

test('role-bash: PRE-O-004 an invalid policy is named in every affected writer refusal', async () => {
  const rows = [];
  for (const [kind, policy] of Object.entries(rbInvalid)) {
    const w = await rbFixture(`bad-${kind}`, policy);
    for (const role of CG_ROLES) rows.push([`${kind} ${role} ls`, async () => {
      const v = await rbAsk(w, role, { command: 'ls' });
      assert.equal(v.block, true, 'allowed');
      for (const pattern of [new RegExp(`\\b${role}\\b`), /fallback/i, /\.omp\/bash-policy\.json/, /\b(restart|edit|fix)\b/i])
        assert.match(v.reason, pattern, `${pattern} missing in: ${v.reason}`);
      assert.doesNotMatch(v.reason, cgUsage);
    }]);
  }
  await cgRows(rows);
});

test('role-bash: PRE-O-004 refusals give role, level, file and remedy; explore syntax only for explore input', async () => {
  const rows = [];
  for (const level of ['codegraph', 'inspect']) {
    const w = await rbLevelFixture(level);
    for (const role of CG_WRITERS) {
      for (const command of ['ls && pwd', 'mcp__codegraph_search x', 'mvn compile', level === 'codegraph' ? 'ls' : 'git diff --out*'])
        rows.push([`${level} ${role} ${command}`, rbRefuse(w, role, level, { command })]);
      rows.push([`${level} ${role} malformed explore`, async () => {
        const v = await rbAsk(w, role, { command: `${RB_QUERY} | cat` });
        assert.equal(v.block, true, 'allowed');
        assert.match(v.reason, cgUsage);
        assert.match(v.reason, /\bbash\b/);
      }]);
    }
  }
  const reviewer = await rbLevelFixture('inspect');
  rows.push(['inspect code_reviewer malformed explore', async () => {
    const v = await rbAsk(reviewer, 'code_reviewer', { command: `${RB_QUERY} | cat` });
    assert.equal(v.block, true, 'allowed');
    assert.match(v.reason, cgUsage);
    assert.match(v.reason, /\bbash\b/);
  }]);
  await cgRows(rows);
});

test('role-bash: PRE-O-001 the shipped policy file assigns the five roles', () => {
  const file = path.join(REPO_ROOT, RB_POLICY);
  assert.ok(fs.existsSync(file), `${RB_POLICY} is not shipped`);
  assert.deepEqual(JSON.parse(fs.readFileSync(file, 'utf8')),
    { planner: 'inspect', worker: 'inspect', code_reviewer: 'inspect', implementer: 'full', tester: 'full' });
});

test('role-bash: PRE-O-001 main startup warns once for an invalid policy and never for a valid one', async t => {
  const rows = [];
  for (const [kind, policy] of [['valid', rbPolicy('inspect')], ...Object.entries(rbInvalid)]) {
    rows.push([kind, async () => {
      const tree = rbTree(policy);
      const f = p2v016Root(t);
      const { default: gate } = await import(tree.url('.omp/extensions/advisor-reconciliation-gate.mjs'));
      const messages = [];
      const ctx = f.main({ ui: { notify: text => messages.push(String(text)) } });
      const mount = () => {
        const hooks = new Map(), events = new Map(), tools = new Map();
        gate({ zod: g1ZodStub(), registerTool: tool => tools.set(tool.name, tool),
          on: (name, callback) => hooks.set(name, callback), events: { on: (name, callback) => events.set(name, callback) } });
        return { hooks, events, tools };
      };
      const g = await loadG1Gate(f.root, ctx, null, null, mount);
      try {
        const about = messages.filter(text => /bash-policy/.test(text));
        assert.equal(about.length, kind === 'valid' ? 0 : 1, `${about.length} policy warnings: ${JSON.stringify(messages)}`);
      } finally { await g.shutdown(); }
    }]);
  }
  await cgRows(rows);
});

// The probe is a depth-one reviewer's `cat README.md`: allowed under a valid inspect snapshot, refused
// under the fallback. Every load below reads the same temporary tree.
function rbProbe(tree) {
  fs.writeFileSync(path.join(tree.dir, 'probe.mjs'), `import { boundaryToolCall } from './.omp/extensions/enforce-agent-boundaries.mjs';
const verdict = boundaryToolCall({ toolName: 'bash', input: { command: 'cat README.md' }, toolCallId: 'rb-probe' },
  { cwd: ${JSON.stringify(tree.dir)}, agent: { kind: 'sub', name: 'code_reviewer', depth: 1, id: 'rb-probe' } });
export default verdict?.block === true ? 'refused' : 'allowed';
`);
  fs.writeFileSync(path.join(tree.dir, 'run.mjs'), `import verdict from './probe.mjs';
import { parentPort } from 'node:worker_threads';
if (parentPort) parentPort.postMessage(verdict); else console.log(verdict);
`);
  const copy = tag => gsImport(pathToFileURL(path.join(tree.dir, 'probe.mjs')), tag).then(m => m.default);
  const worker = () => new Promise((resolve, reject) => {
    const w = new Worker(pathToFileURL(path.join(tree.dir, 'run.mjs')));
    w.once('message', resolve);
    w.once('error', reject);
  });
  const fresh = () => cp.spawnSync(process.execPath, [path.join(tree.dir, 'run.mjs')], { encoding: 'utf8' }).stdout.trim();
  return { copy, worker, fresh };
}

for (const [title, before, after, stale, fresh] of [
  ['a valid policy edited to garbage', rbPolicy('inspect'), '{"planner":', 'allowed', 'refused'],
  ['an absent policy that appears later', null, rbPolicy('inspect'), 'refused', 'allowed'],
]) {
  test(`role-bash: PRE-O-001 snapshot: ${title} changes nothing in this process, a fresh process sees it`, async () => {
    const tree = rbTree(before);
    const probe = rbProbe(tree);
    const first = await probe.copy(`rb-${title}-1`);
    tree.put(after);
    await cgRows([
      ['the first copy sees the file as shipped', () => assert.equal(first, stale)],
      ['a second tagged copy keeps the first snapshot', async () => assert.equal(await probe.copy(`rb-${title}-2`), stale)],
      ['a later worker keeps the first snapshot', async () => assert.equal(await probe.worker(), stale)],
      ['a fresh process reads the edited file', () => assert.equal(probe.fresh(), fresh)],
    ]);
  });
}
