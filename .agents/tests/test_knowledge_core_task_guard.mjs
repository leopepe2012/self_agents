import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import cp from 'node:child_process';
import { syncBuiltinESMExports } from 'node:module';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { createCoreTaskGuard, coreNestedReason, reserveCoreWriter, releaseCoreWriter, bridgeDenied } from '../scripts/knowledge-core-task-guard.mjs';
import * as advisorSession from '../scripts/advisor-session.mjs';
import nestedDelegationGuard, { ENVELOPE_BEGIN, ENVELOPE_END, nestedChildId } from '../../.omp/extensions/nested-delegation-guard.mjs';
const sessionExport = name => (...args) => {
  if (typeof advisorSession[name] !== 'function') throw new Error(`${name} unavailable`);
  return advisorSession[name](...args);
};
const publishSelection = sessionExport('publishSelection');
const selectionHead = sessionExport('selectionHead');
const sessionIdentity = sessionExport('sessionIdentity');

const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
function gitIgnoreRuntime(f) {
  execFileSync('git',['init','-q'],{cwd:f.root});
  fs.writeFileSync(path.join(f.root,'.git/info/exclude'),'.agents/orchestration/runtime/\n');
}
function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'core-task-'));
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
const exitedHostScript = `
import ctypes, json, os, subprocess, sys
from ctypes import wintypes
class FileTime(ctypes.Structure):
    _fields_ = [('lo', wintypes.DWORD), ('hi', wintypes.DWORD)]
k = ctypes.WinDLL('kernel32', use_last_error=True)
k.GetCurrentProcess.restype = wintypes.HANDLE
k.GetProcessTimes.argtypes = [wintypes.HANDLE, ctypes.POINTER(FileTime), ctypes.POINTER(FileTime),
                              ctypes.POINTER(FileTime), ctypes.POINTER(FileTime)]
creation, exit_time, kernel, user = FileTime(), FileTime(), FileTime(), FileTime()
assert k.GetProcessTimes(k.GetCurrentProcess(), ctypes.byref(creation), ctypes.byref(exit_time),
                         ctypes.byref(kernel), ctypes.byref(user))
ticks = (((creation.hi << 32) | creation.lo) + 504911232000000000)
child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(180)'],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         close_fds=True)
print(json.dumps({'host': {'pid': os.getpid(), 'start_utc_ticks': str(ticks)},
                  'child_pid': child.pid}), flush=True)
`;
function exitedHostWithChild(t) {
  const output = execFileSync(g1Python, ['-B', '-c', exitedHostScript],
    {encoding: 'utf8', timeout: 120000});
  const spawned = JSON.parse(output.trim());
  t.after(() => cp.spawnSync('taskkill', ['/PID', String(spawned.child_pid), '/T', '/F'],
    {stdio: 'ignore'}));
  return spawned;
}
function injectExitedHost(g, attemptId, hostIdentity) {
  const state = g.read(g.stateRef);
  const pointer = state.execution.project_knowledge.attempts[attemptId];
  const attempt = g.read(pointer.ref);
  const actualDomain = attempt.host?.domain;
  assert.ok(actualDomain, 'actual claim host identity must carry its observation domain');
  attempt.host = {...hostIdentity, domain: actualDomain};
  state.execution.project_knowledge.attempts[attemptId] = g.write(pointer.ref, attempt);
  g.write(g.stateRef, state);
}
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
    if (!testingCache.base) testingCache.base = fs.mkdtempSync(path.join(os.tmpdir(), 'testing-armed-'));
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
const sNativeCache = new Map();
after(() => { for (const item of sNativeCache.values()) removeFixtureRoot(item.base); });
function sArmedSource(t, kind = 'pre', name = 's_armed_implementation') {
  if (!sNativeCache.has(kind)) {
    const base = fs.mkdtempSync(path.join(os.tmpdir(), 's-native-'));
    const output = execFileSync(g1Python, ['-B', g1Driver, 's-native-build', base, kind],
      {cwd: path.dirname(g1Driver), encoding: 'utf8', timeout: 900000, maxBuffer: 1 << 29});
    sNativeCache.set(kind, {base, built: JSON.parse(output.trim().split('\n').at(-1))});
  }
  const {built} = sNativeCache.get(kind);
  const capture = built.captures[name];
  assert.ok(capture, `missing S capture ${name}`);
  return {root: capture.root, workflow: built.workflow,
    stateRef: `.agents/orchestration/runtime/${built.workflow}.json`};
}
function enableSRollout(g) {
  fs.writeFileSync(path.join(g.root, '.agents/orchestration/runtime/.s-rollout.local'),
    JSON.stringify({writer_enabled: true, mode: 'default'}) + '\n');
}
async function sClaimedGate(t, kind, name) {
  const g = await g1ArmedGate(t, sArmedSource(t, kind, name));
  enableSRollout(g);
  const info = g.claimPayload();
  const view = await g.inspect();
  const result = await g.submit('claim', info.payload,
    `${g.workflow}:claim-${crypto.randomUUID().slice(0, 8)}`, view.revision);
  assert.notEqual(result.response?.isError, true, JSON.stringify(result.response));
  assert.equal(result.value.result.outcome, 'claimed');
  return {...g, info};
}
function correctionPayload(g) {
  const state = g.read(g.stateRef);
  const active = state.execution.project_knowledge.correction_boundary;
  assert.ok(active, 'capture must contain a correction boundary');
  const boundary = g.read(active.ref);
  const claim = g.write(`.agents/orchestration/runtime/${g.workflow}-evidence/correction-claim-${crypto.randomUUID().slice(0, 8)}.json`, {
    contract: 'knowledge-core-dispatch-claim/v1', workflow_id: g.workflow,
    boundary: active, dispatch_id: boundary.dispatch_id, intent_digest: boundary.intent_digest,
  });
  return {payload: {boundary: active, claim}, active, boundary};
}
async function sCorrectionGate(t, name = 's_correction_armed_pre_implement_testing') {
  const g = await g1ArmedGate(t, sArmedSource(t, 'pre', name));
  enableSRollout(g);
  const info = correctionPayload(g);
  const view = await g.inspect();
  const result = await g.submit('correction-claim', info.payload,
    `${g.workflow}:correction-${crypto.randomUUID().slice(0, 8)}`, view.revision);
  assert.notEqual(result.response?.isError, true, JSON.stringify(result.response));
  assert.equal(result.value.result.outcome, 'claimed');
  return {...g, info};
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
async function loadG1Gate(root, ctx, t, cleanupRoot) {
  const {default: gate} = await import('../../.omp/extensions/advisor-reconciliation-gate.mjs');
  const registered = [], hooks = new Map(), bus = new Map();
  gate({zod: g1ZodStub(), on: (name, callback) => hooks.set(name, callback),
    events: {on: (name, callback) => bus.set(name, callback)},
    registerTool: tool => registered.push(tool)});
  const tools = new Map(registered.map(tool => [tool.name, tool]));
  let shutdown = async () => {};
  let closed = false;
  await hooks.get('session_start')({}, ctx);
  shutdown = async () => {
    if (closed) return;
    closed = true;
    await hooks.get('session_shutdown')?.({}, ctx);
  };
  if (t) t.after(async () => { try { await shutdown(); } finally { if (cleanupRoot) removeFixtureRoot(root); } });
  return {root, ctx, hooks, events: bus, tools, shutdown};
}
async function g1ArmedGate(t, sourceOverride = null) {
  const source = sourceOverride ?? g1ArmedSource();
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'g1-gate-'));
  fs.cpSync(source.root, root, {recursive: true});
  const sessions = fs.mkdtempSync(path.join(os.tmpdir(), 'g1-sessions-'));
  const sessionFile = path.join(sessions, 'main.jsonl');
  fs.writeFileSync(sessionFile, '{"type":"session"}\n');
  const ctx = {cwd: root, agent: {kind: 'main'},
    sessionManager: {getSessionFile: () => sessionFile}, ui: {notify: () => {}}};
  const g = await loadG1Gate(root, ctx, t, root);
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
async function g1ClaimedGate(t, sourceOverride = null) {
  const g = await g1ArmedGate(t, sourceOverride);
  const info = g.claimPayload();
  const view = await g.inspect();
  const operationId = `${g.workflow}:claim-${crypto.randomUUID().slice(0, 8)}`;
  const result = await g.submit('claim', info.payload, operationId, view.revision);
  assert.notEqual(result.response?.isError, true, JSON.stringify(result.response));
  assert.equal(result.value.result.outcome, 'claimed');
  return {...g, info, claimResult: result};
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

function scopeRoot(t, { files = {}, adapters = true } = {}) {
  const base = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 'scope-guard-')));
  t.after(() => removeFixtureRoot(base));
  const root = path.join(base, 'repo');
  const sessions = path.join(base, 'sessions');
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
    sessionManager: { getSessionFile: () => session('main') },
    hasUI: true, ui: { confirm: async () => true }, ...overrides });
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

function scopeMarkedTasks(roles, id, marker = 'DIRECT_SCOPE') {
  return roles.map((agent, index) => ({ agent, task: `Assignment\n${marker} ${id} ${index}` }));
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
  const spawnVerdict = await g.hooks.get('before_subagent_spawn')({
    parentToolCallId: toolCallId, itemIndex: 0, agent: role, invocationKind: 'task'
  }, g.ctx);
  assert.equal(spawnVerdict, undefined);
  const childSession = path.join(g.sessions, 'vp022-child.jsonl');
  fs.writeFileSync(childSession, '{"type":"session"}\n');
  const childEvent = {parentToolCallId: toolCallId, index: 0, agent: role,
    id: 'vp022-child', sessionFile: childSession};
  await g.events.get('task:subagent:lifecycle')({...childEvent, status: 'started'});
  await g.events.get('task:subagent:lifecycle')({...childEvent, status: 'completed'});
  const dir = path.join(g.root, '.agents/orchestration/runtime', g.workflow + '-evidence');
  const terminal = path.join(dir, `core-lifecycle-${claimInfo.active.sha256}-terminal.json`);
  assert.equal(fs.existsSync(terminal), true);
  const original = fs.readFileSync(terminal);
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

test('VP-024 guard admits legacy harness without checkout ownership', async t => {
  const output = execFileSync(g1Python, ['-B', g1Driver, 'harness-armed-build'],
    {cwd: path.dirname(g1Driver), encoding: 'utf8', timeout: 900000, maxBuffer: 1 << 29});
  const source = JSON.parse(output.trim().split('\n').at(-1));
  t.after(() => removeFixtureRoot(source.root));
  const g = await g1ArmedGate(t, source);
  assert.equal(g.read(g.stateRef).execution.project_knowledge.contract_profile,
    'knowledge-core/harness-v1', 'VP-024 must exercise the Harness profile');
  const runtime = path.join(g.root, '.agents/orchestration/runtime');
  assert.equal(fs.existsSync(path.join(runtime, '.knowledge-core-worktree-occupant.json')), false);
  assert.equal(fs.existsSync(path.join(runtime, '.knowledge-core-session-binding.json')), false);
  const view = await g.inspect();
  assert.equal(view.workflow_id, g.workflow);
  assert.equal(view.phase, 'IMPLEMENTATION');
  assert.deepEqual(view.outstanding_attempt_ids, []);
  const ordinary = await g.hooks.get('tool_call')({
    toolName: 'task', toolCallId: 'vp024-unmarked',
    input: {tasks: [{agent: 'thinker', task: 'inspect without writer reservation'}]}
  }, g.ctx);
  assert.equal(ordinary, undefined);
});

test('W01b durable stop fence refuses task claim and protected direct writes', async t => {
  const g = await g1ArmedGate(t);
  const ref = `.agents/orchestration/runtime/${g.workflow}-evidence/core-stop-fence-${hash(Buffer.from(g.workflow))}.json`;
  g.write(ref, {contract: 'knowledge-core-stop-fence/v1', workflow_id: g.workflow,
    decision: 'retain_boundary_and_attempt', release_authorized: false,
    successor_authorized: false, confirmation: {fixture: 'stop'}});
  const view = await g.inspect();
  assert.ok(view.blockers.includes('stop_fence'), JSON.stringify(view.blockers));
  const claim = g.claimPayload();
  const attempted = await g.submit('claim', claim.payload, `${g.workflow}:w01b-claim`, view.revision);
  assert.equal(attempted.response?.isError, true, JSON.stringify(attempted.response));
  const detail = g1ToolValue(attempted.response);
  assert.match(detail.message ?? JSON.stringify(detail), /stop fence|fenced/i);
  const task = {toolName: 'task', toolCallId: 'w01b-task',
    input: {tasks: [{agent: claim.boundary.role,
      task: `Assignment\nKNOWLEDGE_CORE_BOUNDARY ${claim.boundary.dispatch_id} ${claim.active.sha256}`}]}};
  const verdict = await g.hooks.get('tool_call')(task, g.ctx);
  assert.equal(verdict?.block, true);
  const direct = await g.hooks.get('tool_call')({toolName: 'edit', input: {path: ref}}, g.ctx);
  assert.equal(direct?.block, true);
  assert.match(direct.reason, /guard|publication|approved writer|role|stop|fence/i);
});

test('p1-v004: adapter interrupted consent confirms, declines, headless and replays', async t => {
  async function interruptedFixture(context, realOrphan = false) {
    if (realOrphan) {
      const g = await g1ArmedGate(context);
      const claimInfo = g.claimPayload();
      const before = await g.inspect();
      const claimed = await g.submit('claim', claimInfo.payload,
        `${g.workflow}:prep-real-${crypto.randomUUID().slice(0, 8)}`, before.revision);
      assert.notEqual(claimed.response?.isError, true, JSON.stringify(claimed.response));
      const attemptId = claimed.value.result.attempt_id;
      const spawned = exitedHostWithChild(context);
      injectExitedHost(g, attemptId, spawned.host);
      const view = await g.inspect();
      const attempt = view.attempts.find(item => item.attempt_id === attemptId);
      assert.equal(attempt.probe.liveness.status, 'exited');
      assert.equal(attempt.probe.scan.status, 'matched');
      assert.ok(attempt.probe.scan.matches.some(row => row.ProcessId === spawned.child_pid));
      return {g, attemptId, view, childPid: spawned.child_pid};
    }
    const rowsDir = fs.mkdtempSync(path.join(os.tmpdir(), 'consent-rows-'));
    context.after(() => fs.rmSync(rowsDir, {recursive: true, force: true}));
    const rowsFile = path.join(rowsDir, 'rows.json');
    const scripts = path.join(REPO_ROOT, '.agents/scripts');
    fs.writeFileSync(path.join(rowsDir, 'sitecustomize.py'), String.raw`
import json, os, sys
sys.path.insert(0, os.environ['KNOWLEDGE_TEST_SCRIPTS'])
import knowledge_operations as _ops
import knowledge_process as _process
_rows_file = os.environ['KNOWLEDGE_TEST_ROWS']
def _rows():
    with open(_rows_file, encoding='utf-8') as handle:
        spec = json.load(handle)
    real = _process.process_rows()
    if spec.get('mode') != 'exited':
        return real
    parent = os.getppid()
    row = next(item for item in real if item['ProcessId'] == parent)
    start = int(row['CreationDate'])
    return [
        {'ProcessId': parent, 'ParentProcessId': 1, 'CreationDate': str(start + 10000)},
        {'ProcessId': int(spec['child']), 'ParentProcessId': parent,
         'CreationDate': str(start + 5000)},
    ]
_ops._BridgeHost.rows = staticmethod(_rows)
if sys.platform == 'darwin':
    _real_scan = _process.scan_descendants
    def _test_scan(identity, *, rows=None, domain=None):
        if rows is None:
            return _real_scan(identity, rows=rows, domain=domain)
        try:
            snapshot = {row['ProcessId']: row for row in rows()}
            _process.require_domain(identity, domain=domain)
            pid = identity['pid']
            start = _process._ticks(identity['start_utc_ticks'])
            current = _process._ticks(snapshot[pid]['CreationDate']) if pid in snapshot else None
            if current == start:
                return {'status': 'not_detected', 'matches': []}
            matches = [row for row in snapshot.values() if row.get('ParentProcessId') == pid]
            matches.sort(key=lambda row: (int(row['CreationDate']), row['ProcessId']))
            return {'status': 'matched' if matches else 'not_detected', 'matches': matches}
        except Exception:
            return {'status': 'unknown', 'matches': []}
    _process.scan_descendants = _test_scan
`);
    fs.writeFileSync(rowsFile, JSON.stringify({mode: 'live'}));
    const saved = {PYTHONPATH: process.env.PYTHONPATH, KNOWLEDGE_TEST_SCRIPTS: process.env.KNOWLEDGE_TEST_SCRIPTS,
      KNOWLEDGE_TEST_ROWS: process.env.KNOWLEDGE_TEST_ROWS};
    process.env.PYTHONPATH = [rowsDir, saved.PYTHONPATH].filter(Boolean).join(path.delimiter);
    process.env.KNOWLEDGE_TEST_SCRIPTS = scripts;
    process.env.KNOWLEDGE_TEST_ROWS = rowsFile;
    let g;
    try {
      g = await g1ArmedGate(context);
    } finally {
      for (const [key, value] of Object.entries(saved)) {
        if (value === undefined) delete process.env[key];
        else process.env[key] = value;
      }
    }
    const claimInfo = g.claimPayload();
    const before = await g.inspect();
    const claimed = await g.submit('claim', claimInfo.payload,
      `${g.workflow}:prep-${crypto.randomUUID().slice(0, 8)}`, before.revision);
    assert.notEqual(claimed.response?.isError, true, JSON.stringify(claimed.response));
    const attemptId = claimed.value.result.attempt_id;
    const childPid = 9001;
    fs.writeFileSync(rowsFile, JSON.stringify({mode: 'exited', child: childPid}));
    const view = await g.inspect();
    const attempt = view.attempts.find(item => item.attempt_id === attemptId);
    assert.equal(attempt.probe.liveness.status, 'exited');
    assert.equal(attempt.probe.scan.status, 'matched');
    assert.ok(attempt.probe.scan.matches.some(row => row.ProcessId === childPid));
    return {g, attemptId, view, childPid};
  }
  if (process.platform === 'win32') {
    await t.test('Windows real orphaned-child observation', async t => {
      const real = await interruptedFixture(t, true);
      await real.g.shutdown();
    });
  }
  const interrupted = (f, operationId, revision = f.view.revision) => f.g.tools.get('submit').execute(
    operationId, {workflow_id: f.g.workflow, expected_revision: revision, operation_id: operationId,
      action: 'interrupted', payload: {attempt_id: f.attemptId}},
    undefined, () => {}, f.g.ctx);
  const accepted = await interruptedFixture(t);
  const dialogs = [];
  accepted.g.ctx.hasUI = true;
  accepted.g.ctx.ui = {notify: () => {},
    confirm: async (title, detail) => { dialogs.push({title, detail}); return true; },
    select: async () => { throw Error('unexpected select'); }};
  const operationId = `${accepted.g.workflow}:adapter-consent`;
  const submitted = await interrupted(accepted, operationId);
  assert.notEqual(submitted?.isError, true, JSON.stringify(submitted));
  const committed = g1ToolValue(submitted);
  assert.equal(committed.status, 'committed');
  assert.equal(committed.result.outcome, 'interrupted');
  assert.equal(dialogs.length, 1);
  assert.match(dialogs[0].title, /descendant/i);
  const decision = JSON.parse(fs.readFileSync(path.join(accepted.g.root, committed.result.consent.ref), 'utf8'));
  assert.equal(decision.decision, 'proceed');
  assert.equal(decision.attempt_id, accepted.attemptId);
  assert.ok(decision.matches.some(row => row.ProcessId === accepted.childPid));
  const replay = await interrupted(accepted, operationId);
  assert.notEqual(replay?.isError, true, JSON.stringify(replay));
  assert.deepEqual(g1ToolValue(replay).result, committed.result);
  assert.equal(dialogs.length, 1, 'existing operation replay must not ask for consent again');
  const conflict = await interrupted(accepted, operationId, 'b'.repeat(64));
  assert.equal(conflict?.isError, true);
  assert.equal(g1ToolValue(conflict).code, 'operation_conflict');
  assert.equal(dialogs.length, 1);
  await accepted.g.shutdown();

  const declined = await interruptedFixture(t);
  let declinedDialogs = 0;
  declined.g.ctx.hasUI = true;
  declined.g.ctx.ui = {notify: () => {},
    confirm: async () => { declinedDialogs += 1; return false; }};
  const refusal = await interrupted(declined, `${declined.g.workflow}:adapter-declined`);
  assert.equal(refusal?.isError, true, JSON.stringify(refusal));
  assert.match(g1ToolValue(refusal).message ?? JSON.stringify(g1ToolValue(refusal)),
    /not confirmed|Stop the listed/i);
  assert.equal(declinedDialogs, 1);
  const declinedEvidence = path.join(declined.g.root,
    `.agents/orchestration/runtime/${declined.g.workflow}-evidence`);
  assert.equal(fs.readdirSync(declinedEvidence)
    .filter(name => name.startsWith('core-host-decision-')).length, 0);
  assert.equal((await declined.g.inspect()).attempts.find(item => item.attempt_id === declined.attemptId).status, 'open');
  await declined.g.shutdown();

  const headless = await interruptedFixture(t);
  headless.g.ctx.hasUI = false;
  delete headless.g.ctx.ui;
  const blocked = await interrupted(headless, `${headless.g.workflow}:adapter-headless`);
  assert.equal(blocked?.isError, true, JSON.stringify(blocked));
  assert.match(g1ToolValue(blocked).message ?? JSON.stringify(g1ToolValue(blocked)),
    /interactive main host|Stop the listed descendants/i);
  const headlessEvidence = path.join(headless.g.root,
    `.agents/orchestration/runtime/${headless.g.workflow}-evidence`);
  assert.equal(fs.readdirSync(headlessEvidence)
    .filter(name => name.startsWith('core-host-decision-')).length, 0);
  assert.equal((await headless.g.inspect()).attempts.find(item => item.attempt_id === headless.attemptId).status, 'open');
});

test('synchronous admission veto after durable claim records positive no-start evidence', async t => {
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

test('s_native_publication: held guard refuses native start without fallback; released start, writer receipt and terminal link exactly', async t => {
  const source = sArmedSource(t, 'pre', 's_armed_implementation');
  const g = await g1ArmedGate(t, source);
  const profile = g.read(g.stateRef).execution.project_knowledge.contract_profile;
  assert.equal(profile, 'knowledge-core/flex-v2', 'S native test must exercise the S profile');
  fs.writeFileSync(path.join(g.root, '.agents/orchestration/runtime/.s-rollout.local'),
    JSON.stringify({writer_enabled: true, mode: 'default'}) + '\n');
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
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'core-p1-v001-'));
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

test('p1-v002: wrong role, out-of-scope write and unmarked writer are denied with a remedy', t => {
  const f = fixture(t);
  const guard = createCoreTaskGuard(() => assert.fail('must not claim'));
  const originalTask = f.event.input.tasks[0].task;
  const wrongRole = guard.before({
    ...f.event, toolCallId: 'p1-v002-role',
    input: { tasks: [{ agent: 'tester', task: originalTask }] }
  }, f.ctx);
  assert.equal(wrongRole?.block, true);
  assert.match(wrongRole.reason, /role|phase|approv|scope|attempt|inspect|correct|amend/i);
  const unmarked = guard.before({
    toolName: 'task', toolCallId: 'p1-v002-unmarked',
    input: { tasks: [{ agent: 'implementer', task: 'edit src/a.py' }] }
  }, f.ctx);
  assert.equal(unmarked?.block, true, 'unmarked writer must require an active approved attempt');
  assert.match(unmarked.reason, /role|phase|approv|scope|attempt|inspect|correct|amend/i);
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
    'python .agents/scripts/knowledge_recovery_control.py',
    'python .agents/scripts/knowledge_return_correction.py',
    'python .agents/scripts/knowledge_finalization.py',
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
  for (const tool of ['authorize_scope', 'create_workflow', 'put_evidence', 'inspect', 'submit', 'operation',
    'tester_stage', 'tester-stage', 'record_decision', 'native_event', 'delegated_writer',
    'knowledge_dispatch_arm']) {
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

test('p1-v007: core guard exposes attempt lifecycle without session bind, release or detach authority', t => {
  const guard = createCoreTaskGuard();
  for (const name of ['before', 'guardWrite', 'lifecycle']) {
    assert.equal(typeof guard[name], 'function', `${name} remains available`);
  }
  assert.equal(guard.bind, undefined, 'session bind must be removed from the core guard');
  assert.equal(guard.release, undefined, 'session release must be removed from the core guard');
  assert.equal(guard.detachProof, undefined, 'session detach proof must be removed from the core guard');
});

test('p1-v011: completion audit retains terminal checks without session release authority', t => {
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
  assert.equal(verdict?.block, true, 'unapproved dispatch must not pass through a completed boundary');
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
  assert.equal(unmarked?.block, true, 'unmarked writer must fail with a valid claim');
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

test('retired_profile: every retired pin is rejected before claim exactly like an unknown identity', async t => {
  const RETIRED_PROFILES = ['knowledge-core/b1-v1', 'knowledge-core/b2-v1',
    'knowledge-core/b3-v1', 'knowledge-core/b4-v1', 'knowledge-core/flex-v1'];
  const REASON = 'unsupported explicit core contract profile; compatible reader required';
  const g = await g1ArmedGate(t);
  const state = g.read(g.stateRef);
  const k = state.execution.project_knowledge;
  const saved = structuredClone(k);
  const evidenceDir = path.join(g.root, `.agents/orchestration/runtime/${g.workflow}-evidence`);
  const inventory = () => fs.readdirSync(evidenceDir).sort();
  const rows = ['unknown', ...RETIRED_PROFILES].map(profile =>
    [profile + ' bare', {contract_profile: profile}]);
  rows.push(['b3 retry accounting', {contract_profile: 'knowledge-core/b3-v1', retry_policy: {}}]);
  rows.push(['b4 populated window', {contract_profile: 'knowledge-core/b4-v1', retry_policy: {},
    plan_control_window: {ref: `.agents/orchestration/runtime/${g.workflow}-evidence/window.json`,
      sha256: 'a'.repeat(64)}}]);
  rows.push(['flex-v1 open record', {contract_profile: 'knowledge-core/flex-v1',
    tester_open: {ref: `.agents/orchestration/runtime/${g.workflow}-evidence/open.json`,
      sha256: 'a'.repeat(64)}}]);
  const initialClaims = () => inventory().filter(name => /claim|request|admission/.test(name));
  const baselineClaims = initialClaims();
  let control, controlBytes;
  for (const [label, fields] of rows) {
    for (const key of Object.keys(k)) delete k[key];
    Object.assign(k, structuredClone(saved), fields);
    g.write(g.stateRef, state);
    const before = fs.readFileSync(path.join(g.root, g.stateRef));
    const files = inventory();
    const inspected = await g.tools.get('inspect').execute('retired-profile-inspect',
      {workflow_id: g.workflow}, undefined, () => {}, g.ctx);
    assert.equal(inspected?.isError, true, `${label} must be rejected before claim`);
    const detail = g1ToolValue(inspected);
    const text = detail.message ?? detail.code ?? JSON.stringify(detail);
    assert.match(text, new RegExp(REASON, 'i'), label);
    if (control === undefined) { control = structuredClone(detail); controlBytes = before; }
    assert.deepEqual(detail, control, `${label} refusal must match unknown control exactly`);
    assert.deepEqual(fs.readFileSync(path.join(g.root, g.stateRef)), before,
      `${label} must leave runtime bytes unchanged`);
    const persisted = JSON.parse(before).execution.project_knowledge;
    assert.equal('dispatch_claim' in persisted, false, label);
    assert.equal('correction_claim' in persisted, false, label);
    assert.equal('admission' in persisted, false, label);
    assert.deepEqual(inventory(), files, `${label} must not create evidence files`);
    assert.deepEqual(initialClaims(), baselineClaims, `${label} must not create claim or admission files`);
  }
  assert.ok(controlBytes);
});

test('unprofiled guard refuses retry accounting before claim', async t => {
  const g = await g1ArmedGate(t);
  const state = g.read(g.stateRef);
  state.execution.project_knowledge.retry_policy = {
    contract: 'knowledge-core-retry-policy/v2', workflow_id: g.workflow,
    workflow_name: state.workflow_name, knowledge_policy: state.execution.project_knowledge.policy,
    effective: {max_execution_attempts: 2}};
  g.write(g.stateRef, state);
  const info = g.claimPayload();
  const inspected = await g.tools.get('inspect').execute('unprofiled-retry-inspect',
    {workflow_id: g.workflow}, undefined, () => {}, g.ctx);
  if (inspected?.isError) {
    assert.match(g1ToolValue(inspected).message ?? JSON.stringify(g1ToolValue(inspected)),
      /retry|S profile|profile/i);
    return;
  }
  const view = g1ToolValue(inspected);
  const result = await g.submit('claim', info.payload, `${g.workflow}:unprofiled-retry`, view.revision);
  assert.equal(result.response?.isError, true);
  assert.match(g1ToolValue(result.response).message ?? JSON.stringify(g1ToolValue(result.response)),
    /retry|S profile|profile/i);
});

test('unprofiled lane never admits tester-retirement evidence', async t => {
  const g = await g1ArmedGate(t);
  const state = g.read(g.stateRef);
  state.execution.project_knowledge.tester_open = {ref: '.agents/orchestration/runtime/x.json', sha256: 'a'.repeat(64)};
  g.write(g.stateRef, state);
  const info = g.claimPayload();
  const inspected = await g.tools.get('inspect').execute('unprofiled-retirement-inspect',
    {workflow_id: g.workflow}, undefined, () => {}, g.ctx);
  if (inspected?.isError) {
    assert.match(g1ToolValue(inspected).message ?? JSON.stringify(g1ToolValue(inspected)),
      /tester|retirement|S profile|profile/i);
    return;
  }
  const view = g1ToolValue(inspected);
  const result = await g.submit('claim', info.payload, `${g.workflow}:unprofiled-retirement`, view.revision);
  assert.equal(result.response?.isError, true);
  assert.match(g1ToolValue(result.response).message ?? JSON.stringify(g1ToolValue(result.response)),
    /tester|retirement|S profile|profile/i);
});

test('operator recovery command and records are agent-refused but compile-only call is not', async t => {
  const g = await g1ArmedGate(t);
  const script = path.join(REPO_ROOT, '.agents/scripts/knowledge_operator_recovery.py');
  const statePath = path.join(g.root, g.stateRef);
  const before = fs.readFileSync(statePath);
  const diagnosed = cp.spawnSync(g1Python, [script, '--root', g.root, '--workflow-id', g.workflow],
    {cwd: g.root, encoding: 'utf8', timeout: 60000});
  assert.equal(diagnosed.status, 0, diagnosed.stderr);
  assert.equal(JSON.parse(diagnosed.stdout).transition_authorized, false);
  assert.deepEqual(fs.readFileSync(statePath), before);
  const compile = await g.hooks.get('tool_call')({toolName: 'bash',
    input: {command: `python -m py_compile ${script}`}}, g.ctx);
  assert.equal(compile?.block, undefined, 'compile-only inspection remains usable');
  const record = `.agents/orchestration/runtime/${g.workflow}-evidence/core-operator-retirement-${'a'.repeat(64)}.json`;
  const write = await g.hooks.get('tool_call')({toolName: 'write', input: {path: record}}, g.ctx);
  assert.equal(write?.block, true, 'direct operator record write must be agent-refused');
});

test('F04 bound runtime artifacts require exact claimed dispatch allocation', async t => {
  const g = await g1ArmedGate(t);
  const runtimeArtifact = `.agents/orchestration/runtime/${g.workflow}-evidence/unallocated-write.md`;
  const direct = await g.hooks.get('tool_call')({toolName: 'write', input: {path: runtimeArtifact}}, g.ctx);
  assert.equal(direct?.block, true, 'runtime artifact write outside exact claimed allocation must be refused');
  assert.match(direct.reason, /role|scope|allocation|runtime|approved/i);
});

test('VP-030 conflicting lifecycle events preserve native records', async t => {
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

test('native started parent permits scoped nested delegation and records a delegated-writer receipt', async t => {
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

test('ordinary implementer nested task and spawn remain admitted for none and support artifacts', async t => {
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
    assert.equal(await g.hooks.get('tool_call')({toolName: 'task', toolCallId: 'gate-' + intent,
      input: {context: 'shared ordinary context', tasks: [item]}}, parentCtx), undefined,
      intent + ' core task hook must admit an ordinary implementer');
    assert.equal(await g.hooks.get('before_subagent_spawn')({parentToolCallId: 'gate-' + intent,
      itemIndex: 0, agent: 'explorer', invocationKind: 'task'}, parentCtx), undefined,
      intent + ' core spawn hook must admit an ordinary implementer');
  }
});

test('explicit S profile accepted by the native guard only with its typed v2 retry pin and S-only fields', async t => {
  const g = await g1ArmedGate(t, sArmedSource(t, 'pre', 's_armed_implementation'));
  enableSRollout(g);
  const state = g.read(g.stateRef);
  const k = state.execution.project_knowledge;
  assert.equal(k.contract_profile, 'knowledge-core/flex-v2');
  const saved = structuredClone(k);
  const boundary = g.claimPayload();
  const rows = [
    ['non-object retry policy', {retry_policy: 'v2'}, /retry/i],
    ['malformed retry policy ref', {retry_policy_ref: {ref: 'rel.json', sha256: 'a'.repeat(64)}}, /retry|pointer|policy/i],
    ['malformed retry extension', {retry_extensions: [{ref: 'rel.json', sha256: 'a'.repeat(64)}]}, /retry|pointer|extension/i],
    ['malformed correction head', {correction_head: {ref: 'rel.json', sha256: 'a'.repeat(64)}}, /correction|pointer|head/i],
    ['deferred obligations without head', {deferred_obligations: []}, /deferred|correction/i],
  ];
  for (const [label, fields, pattern] of rows) {
    for (const key of Object.keys(k)) delete k[key];
    Object.assign(k, structuredClone(saved), fields);
    g.write(g.stateRef, state);
    const before = fs.readFileSync(path.join(g.root, g.stateRef));
    const inspected = await g.tools.get('inspect').execute('s-profile-inspect',
      {workflow_id: g.workflow}, undefined, () => {}, g.ctx);
    let detail;
    if (inspected?.isError) detail = g1ToolValue(inspected);
    else {
      const view = g1ToolValue(inspected);
      const result = await g.submit('claim', boundary.payload,
        `${g.workflow}:bad-s-${crypto.randomUUID().slice(0, 8)}`, view.revision);
      assert.equal(result.response?.isError, true, `${label} must refuse claim`);
      detail = g1ToolValue(result.response);
    }
    assert.match(detail.message ?? JSON.stringify(detail), pattern, label);
    const afterState = JSON.parse(fs.readFileSync(path.join(g.root, g.stateRef), 'utf8'));
    const beforeState = JSON.parse(before);
    delete afterState.operation_head; delete beforeState.operation_head;
    assert.deepEqual(afterState, beforeState, `${label} must leave business state unchanged`);
    assert.equal('dispatch_claim' in afterState.execution.project_knowledge, false, label);
  }
  for (const key of Object.keys(k)) delete k[key];
  Object.assign(k, structuredClone(saved));
  g.write(g.stateRef, state);
  const accepted = await g.submit('claim', boundary.payload,
    `${g.workflow}:typed-s-claim`, (await g.inspect()).revision);
  assert.notEqual(accepted.response?.isError, true, JSON.stringify(accepted.response));
  assert.equal(accepted.value.result.outcome, 'claimed');
});

for (const [stage, capture] of [['PRE_IMPLEMENT_TESTING', 's_armed_pre_implement_testing'],
  ['TESTING', 's_armed_testing']]) {
  test(`tester_guard VP-001 ${stage} ordinary native lifecycle grants only its phase allocation`, async t => {
    const g = await sClaimedGate(t, 'pre', capture);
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

test('tester_guard VP-003 correction retains scoped writes and forbids nested execution without a linked worktree', async t => {
  const g = await sCorrectionGate(t);
  const boundary = g.info.boundary;
  assert.equal(boundary.role, 'tester');
  const marker = `Assignment\nKNOWLEDGE_CORE_CORRECTION ${boundary.parent_dispatch_id} ${boundary.index} ${g.info.active.sha256}`;
  const toolCallId = 'correction-tester-call';
  assert.notEqual((await g.hooks.get('tool_call')({toolName: 'task', toolCallId,
    input: {tasks: [{agent: 'tester', task: marker}]}}, g.ctx))?.block, true);
  assert.equal(await g.hooks.get('before_subagent_spawn')({
    parentToolCallId: toolCallId, itemIndex: 0, agent: 'tester', invocationKind: 'task'
  }, g.ctx), undefined);
  const childSession = path.join(g.sessions, 'correction-child.jsonl');
  fs.writeFileSync(childSession, '{"type":"session"}\n');
  const started = {parentToolCallId: toolCallId, index: 0, agent: 'tester',
    id: 'correction-child', sessionFile: childSession, status: 'started'};
  await g.events.get('task:subagent:lifecycle')(started);
  const childCtx = {...g.ctx, agent: {kind: 'sub', depth: 1, id: started.id, name: 'tester'},
    sessionManager: {getSessionFile: () => childSession}};
  const allowed = boundary.allowed_paths[0];
  assert.equal((await g.hooks.get('tool_call')({toolName: 'write',
    input: {path: allowed}}, childCtx))?.block, undefined, 'correction artifact write must succeed');
  assert.equal((await g.hooks.get('tool_call')({toolName: 'edit',
    input: {path: 'src/a.py'}}, childCtx))?.block, true, 'write outside correction scope must fail');
  assert.equal((await g.hooks.get('tool_call')({toolName: 'bash',
    input: {command: 'echo forbidden'}}, childCtx))?.block, true);
  const nestedEnvelope = {delegation_id: 'worker1', parent: {id: started.id, role: 'tester'},
    child: {role: 'worker'}, runtime_state_ref: g.stateRef,
    mutation_boundary: {write_intent: 'production', ownership: 'approved_production',
      baseline_required: true, workspace_baseline_ref: boundary.baseline.ref,
      allowed_paths: [boundary.allowed_paths[0]]}};
  const nestedReason = coreNestedReason(g.root, {kind: 'sub', depth: 1, name: 'tester',
    id: started.id}, childSession, nestedEnvelope);
  assert.ok(nestedReason, 'nested execution without a linked worktree must be refused');
  assert.match(nestedReason, /scope|implementer|delegated|role|writer|parent/i);
  await g.events.get('task:subagent:lifecycle')({...started, status: 'completed'});
  const terminal = fs.readFileSync(path.join(g.root,
    `.agents/orchestration/runtime/${g.workflow}-evidence/core-lifecycle-${g.info.active.sha256}-terminal.json`));
  await g.events.get('task:subagent:lifecycle')({...started, status: 'completed'});
  assert.deepEqual(fs.readFileSync(path.join(g.root,
    `.agents/orchestration/runtime/${g.workflow}-evidence/core-lifecycle-${g.info.active.sha256}-terminal.json`)),
  terminal, 'correction lifecycle replay must retain the original terminal evidence');
});


test('tester_guard VP-002 rejects repinned malformed and expanded allocations', async t => {
  const source = sArmedSource(t, 'pre', 's_armed_testing');
  const base = await g1ArmedGate(t, source);
  enableSRollout(base);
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

test('tester_guard VP-002 Python producer and historical reader replay exact v1 and v2 pins', t => {
  const f = fixture(t);
  const script = String.raw`
import copy, hashlib, json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from knowledge_bootstrap import canonical_bytes
from check_knowledge_targets import canonical_digest, CheckError
from knowledge_core import dispatch_artifact_allocation, matches_artifact_allocation, logical_slot
from knowledge_recovery import historical_stage
root = Path(sys.argv[2])
wf = "wf-test"
prefix = ".agents/orchestration/runtime/" + wf + "-evidence/"
def put(name, value):
    raw = canonical_bytes(value)
    ref = prefix + name
    target = root / ref
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return {"ref": ref, "sha256": hashlib.sha256(raw).hexdigest()}
rows = []
for stage in ("PRE_IMPLEMENT_TESTING", "TESTING"):
    for legacy in (True, False):
        did = "tester-" + stage
        allocation = dispatch_artifact_allocation(wf, did, stage, "tester", legacy=legacy)
        approval = {"status": "approved", "knowledge_approval_ref": "fixture-approved",
                    "approved_verification_scope": ["test.py"]}
        intent = {"approval_ref": "fixture-approved", "planned_paths": ["test.py"],
                  "enabled": False, "staging_schedule": None}
        state = {"workflow_id": wf, "current_state": stage,
                 "history": [{"sequence": 1, "from_state": "IMPLEMENTATION", "to_state": stage}],
                 "execution": {"project_knowledge": {}}, "metadata": {"raw_context": {"agent_outputs": []}}}
        dispatch = put("replay-dispatch.json", {"result_contract": "result-contract/v1",
            "invocation_kind": "workflow", "workflow_id": wf, "current_state": stage,
            "agent": "tester", "dispatch_id": did,
            "mutation_boundary": {"ownership": "test_only", "baseline_required": True, "write_intent": "test_artifacts"}})
        readiness = put("replay-preflight.json", {"reconcile_contract": "knowledge-reconcile/v2",
            "runtime_gate": "knowledge-runtime-gate/v1", "phase": "preflight", "workflow_id": wf,
            "intent_digest": "a"*64, "enabled": False, "findings": [], "staging_schedule": None,
            "staging_amendment": None, "latest_result_sha256": None, "outcome": "not_enabled",
            "transition_authorized": False})
        boundary = {"contract": "knowledge-core-boundary/v1", "workflow_id": wf, "state": stage,
            "role": "tester", "dispatch_id": did, "dispatch": dispatch, "entry_sequence": 1,
            "intent_digest": "a"*64, "slot_id": logical_slot(state, "a"*64),
            "approval_snapshot": approval, "approval_ref": "fixture-approved",
            "scope_digest": canonical_digest(["test.py"]), "ownership": "test_only",
            "allowed_paths": ["test.py"], "preflight": readiness, "artifact_allocation": allocation,
            "intent_provenance": put("replay-provenance.json", {"intent": put("replay-intent.json", intent)})}
        boundary_ref = put("replay-boundary.json", boundary)
        resolution = {"boundary": boundary_ref, "outcome": "not_started"}
        state["execution"]["project_knowledge"]["boundary_history"] = [put("replay-resolution.json", resolution)]
        historical_stage(root, state, intent, boundary, resolution, None)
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
            try:
                historical_stage(root, state, intent, bad, resolution, None)
            except CheckError as exc:
                assert "Historical per-dispatch artifact allocation differs" in str(exc), str(exc)
                rejected.append(label)
            else:
                raise AssertionError("historical reader accepted " + label)
        rows.append({"stage": stage, "legacy": legacy, "allocation": allocation, "rejected": rejected})
print(json.dumps(rows))
`;
  const rows = JSON.parse(execFileSync(g1Python,
    ['-B', '-c', script, path.join(REPO_ROOT, '.agents/scripts'), f.root], {encoding: 'utf8'}));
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
  test(`tester_guard CR-004 ${stage} tokenless unprofiled v1 tester refuses claim before durable publication`, async t => {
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

test('VP-035 correction marker, child limits and lifecycle replay retain original claim', async t => {
  const g = await sCorrectionGate(t);
  const boundary = g.info.boundary;
  assert.equal(boundary.role, 'tester');
  const initialKnowledge = g.read(g.stateRef).execution.project_knowledge;
  const parentClaim = initialKnowledge.dispatch_claim;
  assert.ok(parentClaim, 'correction capture has an established parent claim');
  const parentBoundary = initialKnowledge.outstanding_boundary;
  const correctionAttemptId = boundary.attempt_id;
  assert.ok(correctionAttemptId, 'correction boundary carries the original attempt id');
  const parentClaimBytes = () => fs.readFileSync(path.join(g.root, parentClaim.ref));
  const initialParentClaimBytes = parentClaimBytes();
  const correctionClaim = initialKnowledge.correction_claim;
  assert.deepEqual(correctionClaim, g.info.payload.claim);
  const marker = `Assignment\nKNOWLEDGE_CORE_CORRECTION ${boundary.parent_dispatch_id} ${boundary.index} ${g.info.active.sha256}`;
  const toolCallId = 'vp035-call';
  const wrongRole = boundary.role === 'tester' ? 'implementer' : 'tester';
  const event = {toolName: 'task', toolCallId, input: {tasks: [{agent: boundary.role, task: marker}]}};
  assert.equal((await g.hooks.get('tool_call')({...event, input: {tasks: [{agent: wrongRole, task: marker}]}}, g.ctx))?.block, true);
  assert.equal((await g.hooks.get('tool_call')(event, g.ctx))?.block, undefined);
  assert.equal((await g.hooks.get('tool_call')(event, g.ctx))?.block, true, 'correction marker can be consumed once');
  assert.equal(await g.hooks.get('before_subagent_spawn')({parentToolCallId: toolCallId,
    itemIndex: 0, agent: boundary.role, invocationKind: 'task'}, g.ctx), undefined);
  const childSession = path.join(g.sessions, 'vp035-child.jsonl');
  fs.writeFileSync(childSession, '{"type":"session"}\n');
  const started = {parentToolCallId: toolCallId, index: 0, agent: boundary.role,
    id: 'vp035-child', sessionFile: childSession, status: 'started'};
  await g.events.get('task:subagent:lifecycle')(started);
  const childCtx = {...g.ctx, agent: {kind: 'sub', depth: 1, id: started.id, name: boundary.role},
    sessionManager: {getSessionFile: () => childSession}};
  const allowed = boundary.allowed_paths[0];
  assert.equal((await g.hooks.get('tool_call')({toolName: 'read',
    input: {path: allowed}}, childCtx))?.block, undefined);
  assert.equal((await g.hooks.get('tool_call')({toolName: 'write',
    input: {path: allowed}}, childCtx))?.block, undefined);
  assert.equal((await g.hooks.get('tool_call')({toolName: 'bash',
    input: {command: 'echo forbidden'}}, childCtx))?.block, true);
  assert.equal((await g.hooks.get('tool_call')({toolName: 'edit',
    input: {path: 'src/a.py'}}, childCtx))?.block, true);
  const correctionActor = {kind: 'sub', depth: 1, name: boundary.role, id: started.id};
  for (const intent of ['none', 'support_artifacts', 'production']) {
    const nestedBoundary = intent === 'none'
      ? {write_intent: 'none', ownership: 'workspace_write', baseline_required: false, allowed_paths: []}
      : intent === 'support_artifacts'
      ? {write_intent: 'support_artifacts', ownership: 'workspace_write', baseline_required: true,
         workspace_baseline_ref: boundary.baseline.ref,
         allowed_paths: ['.agents/orchestration/runtime/nested-support/worker1']}
      : {write_intent: 'production', ownership: 'approved_production', baseline_required: true,
         workspace_baseline_ref: boundary.baseline.ref, allowed_paths: [allowed]};
    const nestedEnvelope = {delegation_id: 'worker1', parent: {id: started.id, role: boundary.role},
      ...(intent === 'production' ? {runtime_state_ref: g.stateRef} : {}),
      child: {role: intent === 'production' ? 'worker' : 'explorer'}, mutation_boundary: nestedBoundary};
    const reason = coreNestedReason(g.root, correctionActor, childSession, nestedEnvelope);
    assert.match(reason ?? '', /correction_execution_forbidden|nested tasks are not allowed/,
      'nested delegation is forbidden for correction child: ' + intent);
    const nestedItem = {name: 'worker1', agent: nestedEnvelope.child.role, solutionSpace: 'bounded nested control',
      task: ['Assignment', 'References', 'Scope and constraints', 'Completion and verification', 'Handoff'].join('\n')};
    const taskVerdict = await g.hooks.get('tool_call')({toolName: 'task', toolCallId: 'vp035-nested-' + intent,
      input: {context: 'shared nested context', tasks: [nestedItem]}}, childCtx);
    assert.equal(taskVerdict?.block, true, 'nested task is refused for correction: ' + intent);
    assert.match(taskVerdict.reason, /correction_execution_forbidden|nested tasks are not allowed/);
    const spawnVerdict = await g.hooks.get('before_subagent_spawn')({parentToolCallId: 'vp035-nested-' + intent,
      itemIndex: 0, agent: nestedEnvelope.child.role, invocationKind: 'task'}, childCtx);
    assert.equal(spawnVerdict?.block, true, 'nested spawn is refused for correction: ' + intent);
    assert.match(spawnVerdict.reason, /correction_execution_forbidden|nested tasks are not allowed/);
  }
  const dir = path.join(g.root, `.agents/orchestration/runtime/${g.workflow}-evidence`);
  const terminalRef = path.join(dir, `core-lifecycle-${g.info.active.sha256}-terminal.json`);
  await g.events.get('task:subagent:lifecycle')({...started, id: 'foreign-child', status: 'completed'});
  assert.equal(fs.existsSync(terminalRef), false, 'foreign completion cannot terminate correction');
  await g.events.get('task:subagent:lifecycle')({...started, status: 'completed'});
  const terminalBytes = fs.readFileSync(terminalRef);
  const listed = fs.readdirSync(dir).sort();
  await g.events.get('task:subagent:lifecycle')({...started, status: 'completed'});
  assert.deepEqual(fs.readFileSync(terminalRef), terminalBytes, 'terminal replay preserves bytes');
  assert.deepEqual(fs.readdirSync(dir).sort(), listed, 'replay must not create replacement records');
  const finalState = g.read(g.stateRef).execution.project_knowledge;
  assert.deepEqual(finalState.dispatch_claim, parentClaim,
    'correction lifecycle preserves the original parent claim');
  assert.deepEqual(finalState.correction_claim, correctionClaim,
    'correction lifecycle preserves the original correction claim');

  // After settlement clears the correction pointers, a fresh adapter has no
  // in-memory call map and must correlate the late lifecycle by retained admission.
  const settledState = g.read(g.stateRef);
  delete settledState.execution.project_knowledge.correction_boundary;
  delete settledState.execution.project_knowledge.correction_claim;
  g.write(g.stateRef, settledState);
  const parentTerminalRef = path.join(dir,
    `core-lifecycle-${parentBoundary.sha256}-terminal.json`);
  const parentTerminalBefore = fs.existsSync(parentTerminalRef)
    ? fs.readFileSync(parentTerminalRef) : null;
  const terminalsBefore = fs.readdirSync(dir)
    .filter(name => name.endsWith('-terminal.json')).sort();
  await g.shutdown();
  const originalSpawn = cp.spawn;
  const nativeRequests = [];
  cp.spawn = (command, args, options) => {
    const child = originalSpawn(command, args, options);
    if (Array.isArray(args) && args.includes('--host-server') && child.stdin) {
      const originalWrite = child.stdin.write.bind(child.stdin);
      child.stdin.write = (chunk, ...rest) => {
        try {
          if (typeof chunk === 'string' && chunk.trim().startsWith('{')) {
            const request = JSON.parse(chunk);
            if (request.method === 'native-event') nativeRequests.push(request);
          }
        } catch {}
        return originalWrite(chunk, ...rest);
      };
    }
    return child;
  };
  syncBuiltinESMExports();
  try {
    const fresh = await loadG1Gate(g.root, g.ctx, t, null);
    await fresh.events.get('task:subagent:lifecycle')({...started, status: 'completed'});
    await fresh.shutdown();
  } finally {
    cp.spawn = originalSpawn;
    syncBuiltinESMExports();
  }
  assert.ok(nativeRequests.some(request =>
    request.params?.attempt_id === correctionAttemptId &&
    request.params?.workflow_id === g.workflow &&
    request.params?.event?.tool_call_id === toolCallId &&
    request.params?.event?.role === boundary.role &&
    request.params?.event?.child_id === started.id &&
    request.params?.event?.status === 'completed'),
  'fresh adapter must send the late event against the original correction attempt: ' +
    JSON.stringify(nativeRequests.map(request => request.params)));
  const parentTerminalAfter = fs.existsSync(parentTerminalRef)
    ? fs.readFileSync(parentTerminalRef) : null;
  assert.deepEqual(parentTerminalAfter, parentTerminalBefore,
    'late correction replay must not create or rewrite a parent terminal');
  assert.deepEqual(fs.readdirSync(dir)
    .filter(name => name.endsWith('-terminal.json')).sort(), terminalsBefore,
  'late correction replay must not add a terminal record');
  assert.deepEqual(parentClaimBytes(), initialParentClaimBytes,
    'late correction replay must preserve parent claim bytes');
  assert.deepEqual(g.read(g.stateRef).execution.project_knowledge.dispatch_claim, parentClaim,
    'late correction replay must preserve parent claim authority');
});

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

test('CR-001: direct grants admit implementer, worker, tester verification and mixed read/write through every hook', async t => {
  const f = scopeRoot(t, { files: scopeDefaultFiles() });
  const guard = f.guard();
  const mainCtx = f.main();
  const params = (items) => ({ mode: 'direct', root: f.root, items });

  // Implementer production: before -> spawn -> started -> guardWrite, reused by the same child.
  const implGrant = await guard.authorizeScope(mainCtx,
    params([{ role: 'implementer', operation: 'production', targets: ['src/app.py'] }]));
  assert.equal(typeof implGrant.id, 'string');
  assert.deepEqual(implGrant.scope,
    { mode: 'direct', root: f.root, items: [{ role: 'implementer', operation: 'production', targets: ['src/app.py'] }] });
  const implCall = 'direct-impl';
  const implBefore = guard.before({ toolName: 'task', toolCallId: implCall,
    input: { tasks: scopeMarkedTasks(['implementer'], implGrant.id) } }, mainCtx);
  assert.equal(implBefore?.block, undefined, JSON.stringify(implBefore));
  assert.match(implBefore.input.tasks[0].task, new RegExp(`DIRECT_SCOPE ${implGrant.id} 0`));
  assert.match(implBefore.input.tasks[0].task, /Approved scope/);
  const implChild = await scopeStart(f, guard, implCall, 0, 'implementer', 'impl-child', mainCtx);
  const implMapped = guard.guardWrite({ toolName: 'edit',
    input: { path: 'src/app.py', content: 'value = 3\n' } }, implChild.ctx);
  assert.equal(implMapped?.block, undefined, JSON.stringify(implMapped));
  assert.equal(implMapped.input.path, path.join(f.root, 'src/app.py'));
  const implReuse = guard.guardWrite({ toolName: 'write',
    input: { path: path.join(f.root, 'src/app.py'), content: 'value = 4\n' } }, implChild.ctx);
  assert.equal(implReuse?.block, undefined, JSON.stringify(implReuse));
  expectScopeBlock(guard.guardWrite({ toolName: 'edit',
    input: { path: 'src/other.py', content: 'value = 5\n' } }, implChild.ctx),
  /outside the approved targets/, 'direct implementer changed target');

  // Mechanical worker.
  const workerGrant = await guard.authorizeScope(mainCtx,
    params([{ role: 'worker', operation: 'mechanical', targets: ['docs/note.md'] }]));
  const workerCall = 'direct-worker';
  const workerBefore = guard.before({ toolName: 'task', toolCallId: workerCall,
    input: { tasks: scopeMarkedTasks(['worker'], workerGrant.id) } }, mainCtx);
  assert.equal(workerBefore?.block, undefined, JSON.stringify(workerBefore));
  const workerChild = await scopeStart(f, guard, workerCall, 0, 'worker', 'worker-child', mainCtx);
  const workerWrite = guard.guardWrite({ toolName: 'write',
    input: { path: 'docs/note.md', content: '# updated\n' } }, workerChild.ctx);
  assert.equal(workerWrite?.block, undefined, JSON.stringify(workerWrite));
  assert.equal(workerWrite.input.path, path.join(f.root, 'docs/note.md'));
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: 'docs/other.md', content: '# denied\n' } }, workerChild.ctx),
  /outside the approved targets/, 'worker changed target'); 

  // Tester verification: exact argv/targets and verify_scope execution.
  const verifyTarget = 'tests/test_probe.mjs';
  const verifyArgv = ['node', '--test', verifyTarget];
  const verifyGrant = await guard.authorizeScope(mainCtx, params([
    { role: 'tester', operation: 'verify', targets: [verifyTarget], argv: verifyArgv },
  ]));
  const verifyCall = 'direct-verify';
  const verifyBefore = guard.before({ toolName: 'task', toolCallId: verifyCall,
    input: { tasks: scopeMarkedTasks(['tester'], verifyGrant.id) } }, mainCtx);
  assert.equal(verifyBefore?.block, undefined, JSON.stringify(verifyBefore));
  const verifyChild = await scopeStart(f, guard, verifyCall, 0, 'tester', 'verify-child', mainCtx);
  assert.equal(guard.guardWrite({ toolName: 'verify_scope',
    input: { argv: verifyArgv, targets: [verifyTarget] } }, verifyChild.ctx), undefined);
  const executed = await guard.verifyScope(verifyChild.ctx,
    { argv: verifyArgv, targets: [verifyTarget] }, undefined);
  assert.equal(typeof executed.stdout, 'string');
  await assert.rejects(() => guard.verifyScope(verifyChild.ctx,
    { argv: ['node', '--test', 'tests/test_other.mjs'], targets: [verifyTarget] }, undefined),
  /exact live verification grant required/);
  await assert.rejects(() => guard.verifyScope(verifyChild.ctx,
    { argv: verifyArgv, targets: ['tests/test_other.mjs'] }, undefined),
  /exact live verification grant required/);
  expectScopeBlock(guard.guardWrite({ toolName: 'verify_scope',
    input: { argv: ['node', '--test', verifyTarget, '--test-name-pattern=x'], targets: [verifyTarget] } }, verifyChild.ctx),
  /approved edits or exact verification/, 'verify scope changed argv');
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: verifyTarget, content: '// denied\n' } }, verifyChild.ctx),
  /approved edits or exact verification/, 'verify write');
  assert.equal(guard.lifecycle({ ...verifyChild.lifecycle, status: 'completed' }), undefined);
  await assert.rejects(() => guard.verifyScope(verifyChild.ctx,
    { argv: verifyArgv, targets: [verifyTarget] }, undefined),
  /exact live verification grant required/);
  expectScopeBlock(guard.guardWrite({ toolName: 'verify_scope',
    input: { argv: verifyArgv, targets: [verifyTarget] } }, verifyChild.ctx),
  /exact live (?:(?:tester )?verification grant required|approved edits or exact verification)/,
  'verify after terminal');

  // Mixed DIRECT batch: reader and writer items keep their ordered identity.
  const mixedGrant = await guard.authorizeScope(mainCtx, params([
    { role: 'code_reviewer', operation: 'read', targets: [] },
    { role: 'implementer', operation: 'production', targets: ['src/other.py'] },
  ]));
  const mixedCall = 'direct-mixed';
  const mixedBefore = guard.before({ toolName: 'task', toolCallId: mixedCall,
    input: { tasks: scopeMarkedTasks(['code_reviewer', 'implementer'], mixedGrant.id) } }, mainCtx);
  assert.equal(mixedBefore?.block, undefined, JSON.stringify(mixedBefore));
  assert.equal(mixedBefore.input.tasks.length, 2);
  assert.match(mixedBefore.input.tasks[1].task, new RegExp(`DIRECT_SCOPE ${mixedGrant.id} 1`));
  const reviewChild = await scopeStart(f, guard, mixedCall, 0, 'code_reviewer', 'review-child', mainCtx);
  const mixedImpl = await scopeStart(f, guard, mixedCall, 1, 'implementer', 'mixed-impl-child', mainCtx);
  assert.equal(guard.guardWrite({ toolName: 'read', input: { path: 'src/app.py' } }, reviewChild.ctx), undefined);
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: 'src/other.py', content: 'denied\n' } }, reviewChild.ctx),
  /approved edits or exact verification/, 'reader write denied');
  const mixedWrite = guard.guardWrite({ toolName: 'edit',
    input: { path: 'src/other.py', content: 'value = 6\n' } }, mixedImpl.ctx);
  assert.equal(mixedWrite?.block, undefined, JSON.stringify(mixedWrite));

  // CR-002: an authorized writer may submit a host-source patch mentioning bridge text.
  const scriptGrant = await guard.authorizeScope(mainCtx,
    params([{ role: 'implementer', operation: 'production', targets: ['.agents/scripts/knowledge_operations.py'] }]));
  const scriptCall = 'direct-host-source';
  assert.equal(guard.before({ toolName: 'task', toolCallId: scriptCall,
    input: { tasks: scopeMarkedTasks(['implementer'], scriptGrant.id) } }, mainCtx)?.block, undefined);
  const scriptChild = await scopeStart(f, guard, scriptCall, 0, 'implementer', 'host-source-child', mainCtx);
  const hostPatch = '*** Begin Patch\n*** Update File: .agents/scripts/knowledge_operations.py\n@@\n'
    + "+import knowledge_operations\n+run('python .agents/scripts/knowledge_runtime.py --host-server')\n*** End Patch";
  const scriptWrite = guard.guardWrite({ toolName: 'edit', input: { input: hostPatch } }, scriptChild.ctx);
  assert.equal(scriptWrite?.block, undefined, JSON.stringify(scriptWrite));
});

test('CR-001: coordination progress grants are reusable and deny source, runtime and other packages', async t => {
  const f = scopeRoot(t, { files: scopeDefaultFiles() });
  const guard = f.guard();
  const mainCtx = f.main();
  const progress = '.agents/plans/pkg-progress/progress.md';
  const grant = await guard.authorizeScope(mainCtx, { mode: 'coordination', root: f.root,
    package: '.agents/plans/pkg-progress',
    items: [{ role: 'main', operation: 'coordination', targets: [progress] }] });
  assert.equal(typeof grant.id, 'string');
  for (const content of ['# progress one\n', '# progress two\n']) {
    const allowed = guard.guardWrite({ toolName: 'write',
      input: { path: progress, content } }, mainCtx);
    assert.equal(allowed?.block, undefined, JSON.stringify(allowed));
    assert.equal(allowed.input.path, path.join(f.root, progress));
  }
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: 'src/app.py', content: 'value = 9\n' } }, mainCtx),
  /coordination scope|one coordination|target/, 'coordination source denial');
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: '.agents/orchestration/runtime/wf-x.json', content: '{}' } }, mainCtx),
  /coordination scope|one coordination|target/, 'coordination runtime denial');
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: '.agents/plans/pkg-other/progress.md', content: '# denied\n' } }, mainCtx),
  /coordination scope|one coordination|target/, 'coordination other package denial');
  const mixedPatch = '*** Begin Patch\n*** Update File: .agents/plans/pkg-progress/progress.md\n@@\n+x\n'
    + '*** Update File: src/app.py\n@@\n+y\n*** End Patch';
  expectScopeBlock(guard.guardWrite({ toolName: 'edit', input: { input: mixedPatch } }, mainCtx),
    /coordination scope|one coordination|target/, 'coordination mixed patch denial');
  const rejections = [
    { mode: 'coordination', root: f.root, package: '.agents/plans/pkg-progress',
      items: [{ role: 'main', operation: 'coordination', targets: ['.agents/plans/pkg-progress/notes.md'] }] },
    { mode: 'coordination', root: f.root, package: '.agents/plans/pkg-progress',
      items: [{ role: 'main', operation: 'coordination', targets: ['.agents/plans/pkg-other/progress.md'] }] },
    { mode: 'coordination', root: f.root, package: '.agents/plans/pkg-progress',
      items: [{ role: 'main', operation: 'coordination', targets: ['src/app.py'] }] },
    { mode: 'coordination', root: f.root, package: '.agents/plans/pkg-progress',
      items: [{ role: 'main', operation: 'coordination', targets: ['.agents/orchestration/runtime/wf-x.json'] }] },
  ];
  for (const [index, request] of rejections.entries())
    await assert.rejects(() => guard.authorizeScope(mainCtx, request), /package|report|protected|target|runtime/, 'coordination rejection ' + index);
});

test('CR-001: create_workflow revokes coordination grants, rejects live DIRECT grants and replaces stale revisions', async t => {
  const f = scopeRoot(t, { files: scopeDefaultFiles() });
  const guard = f.guard();
  const mainCtx = f.main();
  const progress = '.agents/plans/pkg-progress/progress.md';
  let confirms = 0;
  const confirming = f.main({ ui: { confirm: async () => { confirms++; return true; } } });
  const coordination = () => guard.authorizeScope(confirming, { mode: 'coordination', root: f.root,
    package: '.agents/plans/pkg-progress',
    items: [{ role: 'main', operation: 'coordination', targets: [progress] }] });
  await coordination();
  assert.equal(confirms, 1);
  assert.equal(guard.guardWrite({ toolName: 'write',
    input: { path: progress, content: '# used\n' } }, mainCtx)?.block, undefined);
  let created = 0;
  const result = await guard.createWorkflow(async () => { created++; return { created: true }; });
  assert.deepEqual(result, { created: true });
  assert.equal(created, 1);
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: progress, content: '# after create\n' } }, mainCtx),
  /approved writer role|coordination/, 'old coordination grant after create_workflow');

  const direct = await guard.authorizeScope(confirming, { mode: 'direct', root: f.root,
    items: [{ role: 'implementer', operation: 'production', targets: ['src/app.py'] }] });
  const call = 'direct-live-create';
  assert.equal(guard.before({ toolName: 'task', toolCallId: call,
    input: { tasks: scopeMarkedTasks(['implementer'], direct.id) } }, mainCtx)?.block, undefined);
  const child = await scopeStart(f, guard, call, 0, 'implementer', 'live-direct-child', mainCtx);
  let requested = 0;
  await assert.rejects(() => guard.createWorkflow(async () => { requested++; return {}; }),
    /finish or expire live scopes/);
  assert.equal(requested, 0);
  guard.lifecycle({ ...child.lifecycle, status: 'completed' });

  // Workflow-scoped coordination: stale old grant is refused; re-issuing replaces it with a working one.
  const wf = scopeWorkflow(f, { id: 'wf-coord', state: 'IMPLEMENTATION', agent: 'implementer' });
  let revision = wf.revision;
  const scopedParams = (rev) => ({ mode: 'coordination', root: f.root, workflow_id: 'wf-coord',
    revision: rev, package: '.agents/plans/pkg-progress',
    items: [{ role: 'main', operation: 'coordination', targets: [progress] }] });
  const oldGrant = await guard.authorizeScope(confirming, scopedParams(revision));
  const mutateRevision = (suffix) => {
    const target = path.join(f.root, wf.ref);
    const value = JSON.parse(fs.readFileSync(target, 'utf8'));
    value.metadata.updated_at = '2026-12-20T00:00:0' + suffix + 'Z';
    const raw = JSON.stringify(value, null, 2) + '\n';
    fs.writeFileSync(target, raw);
    revision = crypto.createHash('sha256').update(Buffer.from(raw)).digest('hex');
    return revision;
  };
  mutateRevision('1');
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: progress, content: '# stale old\n' } }, mainCtx),
  /workflow conflict, revision or planning state changed/, 'stale coordination grant refused');
  const newGrant = await guard.authorizeScope(confirming, scopedParams(revision));
  assert.notEqual(newGrant.id, oldGrant.id);
  assert.equal(guard.guardWrite({ toolName: 'write',
    input: { path: progress, content: '# new grant\n' } }, mainCtx)?.block, undefined);

  const report = '.agents/plans/pkg-progress/coordination-report-a.md';
  const reportParams = (rev) => ({ mode: 'coordination', root: f.root, workflow_id: 'wf-coord',
    revision: rev, package: '.agents/plans/pkg-progress',
    items: [{ role: 'main', operation: 'coordination', targets: [report] }] });
  const older = await guard.authorizeScope(confirming, reportParams(revision));
  mutateRevision('2');
  const replacement = await guard.authorizeScope(confirming, reportParams(revision));
  assert.notEqual(replacement.id, older.id);
  assert.equal(guard.guardWrite({ toolName: 'write',
    input: { path: report, content: '# replaced\n' } }, mainCtx)?.block, undefined);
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
  const readerDrift = readerText.replace(`  - glob${readerEol}`, `  - glob${readerEol}  - find${readerEol}`);
  assert.notEqual(readerDrift, readerText, 'unmarked reader capability drift must change adapter');
  fs.writeFileSync(readerAdapter, readerDrift);
  expectScopeBlock(await guard.spawn({ parentToolCallId: 'support-drift', itemIndex: 0,
    agent: 'thinker', invocationKind: 'task' }, mainCtx),
  /reader capability changed/, 'unmarked reader capability drift');
});

test('CR-001: direct scope refuses forged, reused, mismatched, unstarted and post-terminal use across hooks', async t => {
  const f = scopeRoot(t, { files: scopeDefaultFiles() });
  const guard = f.guard();
  const mainCtx = f.main();
  const paramsFor = (target = 'src/a.py') => ({ mode: 'direct', root: f.root,
    items: [{ role: 'implementer', operation: 'production', targets: [target] }] });
  await assert.rejects(() => guard.authorizeScope(f.main({ hasUI: false }), paramsFor()),
    /interactive main host required/);
  await assert.rejects(() => guard.authorizeScope(f.main({ ui: { confirm: async () => false } }), paramsFor()),
    /scope not confirmed/);
  let prompts = 0;
  await assert.rejects(() => guard.authorizeScope(
    f.main({ ui: { confirm: async () => { prompts++; return 'yes'; } } }), paramsFor()),
  /scope not confirmed/);
  assert.equal(prompts, 1);
  await assert.rejects(() => guard.authorizeScope(
    { ...f.main(), agent: { kind: 'sub', name: 'implementer', id: 'forged-child', depth: 1 } }, paramsFor()),
  /interactive main host required/);
  await assert.rejects(() => guard.authorizeScope(f.main({ cwd: path.dirname(f.root) }), paramsFor()),
    /interactive main host required/);
  await assert.rejects(() => guard.authorizeScope(f.main(), { ...paramsFor(), root: '.' }),
    /physical checkout root/);
  await assert.rejects(() => guard.authorizeScope(f.main(), { ...paramsFor(), root: path.dirname(f.root) }),
    /physical checkout root/);

  expectScopeBlock(guard.before({ toolName: 'task', toolCallId: 'forged-id',
    input: { tasks: scopeMarkedTasks(['implementer'], 'not-a-grant') } }, mainCtx),
  /one unused grant|fresh matching|role/, 'forged grant id');

  const grant = await guard.authorizeScope(mainCtx, paramsFor('src/a.py'));
  expectScopeBlock(guard.before({ toolName: 'task', toolCallId: 'wrong-index',
    input: { tasks: [{ agent: 'implementer', task: `Assignment\nDIRECT_SCOPE ${grant.id} 1` }] } }, mainCtx),
  /wrong scope marker/, 'wrong marker index');
  expectScopeBlock(guard.before({ toolName: 'task', toolCallId: 'wrong-role',
    input: { tasks: [{ agent: 'worker', task: `Assignment\nDIRECT_SCOPE ${grant.id} 0` }] } }, mainCtx),
  /wrong scope marker|role/, 'wrong marker role');
  expectScopeBlock(guard.before({ toolName: 'task', toolCallId: 'mixed-managed',
    input: { tasks: [{ agent: 'implementer',
      task: `Assignment\nDIRECT_SCOPE ${grant.id} 0\nKNOWLEDGE_CORE_BOUNDARY d1 ${'a'.repeat(64)}` }] } }, mainCtx),
  /unmixed scope|scope marker|role/, 'managed marker mixed with direct scope');
  const call = 'direct-reject';
  assert.equal(guard.before({ toolName: 'task', toolCallId: call,
    input: { tasks: scopeMarkedTasks(['implementer'], grant.id) } }, mainCtx)?.block, undefined);
  expectScopeBlock(guard.before({ toolName: 'task', toolCallId: call,
    input: { tasks: [{ agent: 'implementer', task: 'Assignment' }] } }, mainCtx),
  /task identity already consumed|fresh matching/, 'duplicate task toolCallId');
  expectScopeBlock(guard.before({ toolName: 'task', toolCallId: 'reuse-grant',
    input: { tasks: scopeMarkedTasks(['implementer'], grant.id) } }, mainCtx),
  /one unused grant|complete batch/, 'reused grant id');

  const freshBefore = async (target, callId) => {
    const fresh = await guard.authorizeScope(mainCtx, paramsFor(target));
    const before = guard.before({ toolName: 'task', toolCallId: callId,
      input: { tasks: scopeMarkedTasks(['implementer'], fresh.id) } }, mainCtx);
    assert.equal(before?.block, undefined, `${callId} before must pass: ${JSON.stringify(before)}`);
    return fresh;
  };
  await freshBefore('src/b.py', 'spawn-role');
  expectScopeBlock(await guard.spawn({ parentToolCallId: 'spawn-role', itemIndex: 0,
    agent: 'worker', invocationKind: 'task' }, mainCtx),
  /unreserved or substituted scoped spawn/, 'spawn role mismatch');
  await freshBefore('src/c.py', 'spawn-index');
  expectScopeBlock(await guard.spawn({ parentToolCallId: 'spawn-index', itemIndex: 1,
    agent: 'implementer', invocationKind: 'task' }, mainCtx),
  /unreserved or substituted scoped spawn/, 'spawn index mismatch');
  await freshBefore('src/d.py', 'spawn-root');
  expectScopeBlock(await guard.spawn({ parentToolCallId: 'spawn-root', itemIndex: 0,
    agent: 'implementer', invocationKind: 'task' }, f.main({ cwd: path.dirname(f.root) })),
  /unreserved or substituted scoped spawn/, 'spawn root mismatch');

  const duplicateGrant = await freshBefore('src/e.py', 'spawn-duplicate');
  const duplicateChild = await scopeStart(f, guard, 'spawn-duplicate', 0,
    'implementer', 'duplicate-child', mainCtx);
  expectScopeBlock(await guard.spawn({ parentToolCallId: 'spawn-duplicate', itemIndex: 0,
    agent: 'implementer', invocationKind: 'task' }, mainCtx),
  /unreserved or substituted scoped spawn|already/, 'duplicate spawn');
  assert.equal(duplicateGrant.id.length > 0, true);
  assert.ok(duplicateChild.ctx);

  await freshBefore('src/other.py', 'missing-start');
  assert.equal(await guard.spawn({ parentToolCallId: 'missing-start', itemIndex: 0,
    agent: 'implementer', invocationKind: 'task' }, mainCtx), undefined);
  const unstartedSession = f.session('unstarted-child');
  expectScopeBlock(guard.guardWrite({ toolName: 'edit',
    input: { path: 'src/other.py', content: 'value = 7\n' } },
  scopeChildCtx(f, 'implementer', 'unstarted-child', unstartedSession)),
  /approved child start|wrong role|scope/, 'guardWrite before lifecycle start');

  await freshBefore('docs/note.md', 'bad-start');
  assert.equal(await guard.spawn({ parentToolCallId: 'bad-start', itemIndex: 0,
    agent: 'implementer', invocationKind: 'task' }, mainCtx), undefined);
  const badSession = f.session('bad-start-child');
  assert.throws(() => guard.lifecycle({ parentToolCallId: 'bad-start', index: 0,
    status: 'started', agent: 'worker', id: 'bad-start-child', sessionFile: badSession }),
  /unmatched scope start/);

  for (const [index, status] of ['completed', 'aborted', 'failed'].entries()) {
    const target = ['src/app.py', 'docs/note.md', 'docs/other.md'][index];
    const terminalCall = 'terminal-' + status;
    const terminalGrant = await freshBefore(target, terminalCall);
    const child = await scopeStart(f, guard, terminalCall, 0,
      'implementer', 'terminal-child-' + status, mainCtx);
    assert.equal(guard.guardWrite({ toolName: 'edit',
      input: { path: target, content: 'value = 8\n' } }, child.ctx)?.block, undefined);
    if (status === 'completed') {
      expectScopeBlock(guard.guardWrite({ toolName: 'edit',
        input: { path: target, content: 'value = 8\n' } }, { ...child.ctx, cwd: path.dirname(f.root) }),
      /approved child start|scope|wrong|role/, 'guardWrite changed root');
    }
    assert.equal(guard.lifecycle({ ...child.lifecycle, status }), undefined);
    expectScopeBlock(guard.guardWrite({ toolName: 'edit',
      input: { path: target, content: 'value = 9\n' } }, child.ctx),
    /approved child start|scope expired|revoked|approved writer/, status + ' post-terminal guardWrite');
    expectScopeBlock(guard.before({ toolName: 'task', toolCallId: 'after-' + status,
      input: { tasks: scopeMarkedTasks(['implementer'], terminalGrant.id) } }, mainCtx),
    /one unused grant|complete batch|scope expired|revoked/, status + ' post-terminal grant reuse');
  }
});

test('CR-001: direct scope capability drift and conflicting workflows are denied between hooks', async t => {
  {
    const f = scopeRoot(t, { files: scopeDefaultFiles() });
    const guard = f.guard();
    const mainCtx = f.main();
    const grant = await guard.authorizeScope(mainCtx, { mode: 'direct', root: f.root, items: [
      { role: 'code_reviewer', operation: 'read', targets: [] },
      { role: 'implementer', operation: 'production', targets: ['src/app.py'] },
    ] });
    const call = 'capability-drift';
    assert.equal(guard.before({ toolName: 'task', toolCallId: call,
      input: { tasks: scopeMarkedTasks(['code_reviewer', 'implementer'], grant.id) } }, mainCtx)?.block, undefined);
    const adapterPath = path.join(f.root, '.omp/agents/code_reviewer.md');
    const adapterText = fs.readFileSync(adapterPath, 'utf8');
    const eol = adapterText.includes('\r\n') ? '\r\n' : '\n';
    const drifted = adapterText.replace(`  - yield${eol}`, `  - find${eol}  - yield${eol}`);
    assert.notEqual(drifted, adapterText, 'capability drift must modify the adapter');
    fs.writeFileSync(adapterPath, drifted);
    expectScopeBlock(await guard.spawn({ parentToolCallId: call, itemIndex: 0,
      agent: 'code_reviewer', invocationKind: 'task' }, mainCtx),
    /reader capability changed/, 'reader capability drift');
  }
  const variants = [
    { name: 'running', state: 'IMPLEMENTATION', agent: 'implementer', previous: 'QUICK_PLANNING', status: 'running' },
    { name: 'idle', state: 'QUICK_ANALYSIS', agent: 'req_analyzer', previous: null, status: 'running' },
    { name: 'blocked', state: 'BLOCKED', agent: 'main', previous: 'IMPLEMENTATION', status: 'blocked' },
    { name: 'approval-waiting', state: 'PLAN_REVIEW', agent: 'main', previous: 'QUICK_PLANNING',
      status: 'running', approvalRequired: true, approvalStatus: 'pending' },
  ];
  for (const variant of variants) {
    const f = scopeRoot(t, { files: scopeDefaultFiles() });
    const guard = f.guard();
    const mainCtx = f.main();
    const conflict = /settle every workflow|incomplete workflow inventory|workflow conflict|scope expired|revoked/;
    const writeWorkflow = () => scopeWorkflow(f, { id: 'wf-' + variant.name.replaceAll('_', '-'),
      state: variant.state, agent: variant.agent, previous: variant.previous, status: variant.status,
      ...(variant.approvalRequired ? { approvalRequired: true, approvalStatus: variant.approvalStatus } : {}) });
    const params = target => ({ mode: 'direct', root: f.root,
      items: [{ role: 'implementer', operation: 'production', targets: [target] }] });

    const beforeGrant = await guard.authorizeScope(mainCtx, params('src/a.py'));
    const introducedBefore = writeWorkflow();
    expectScopeBlock(guard.before({ toolName: 'task', toolCallId: 'conf-before-' + variant.name,
      input: { tasks: scopeMarkedTasks(['implementer'], beforeGrant.id) } }, mainCtx),
    conflict, variant.name + ' before');
    fs.rmSync(path.join(f.root, introducedBefore.ref));

    const spawnGrant = await guard.authorizeScope(mainCtx, params('src/b.py'));
    assert.equal(guard.before({ toolName: 'task', toolCallId: 'conf-spawn-' + variant.name,
      input: { tasks: scopeMarkedTasks(['implementer'], spawnGrant.id) } }, mainCtx)?.block, undefined);
    const introducedSpawn = writeWorkflow();
    expectScopeBlock(await guard.spawn({ parentToolCallId: 'conf-spawn-' + variant.name, itemIndex: 0,
      agent: 'implementer', invocationKind: 'task' }, mainCtx),
    conflict, variant.name + ' spawn');
    fs.rmSync(path.join(f.root, introducedSpawn.ref));

    const writeGrant = await guard.authorizeScope(mainCtx, params('src/c.py'));
    const writeCall = 'conf-write-' + variant.name;
    assert.equal(guard.before({ toolName: 'task', toolCallId: writeCall,
      input: { tasks: scopeMarkedTasks(['implementer'], writeGrant.id) } }, mainCtx)?.block, undefined);
    const child = await scopeStart(f, guard, writeCall, 0,
      'implementer', 'conflict-child-' + variant.name, mainCtx);
    writeWorkflow();
    expectScopeBlock(guard.guardWrite({ toolName: 'edit',
      input: { path: 'src/c.py', content: 'c = 99\n' } }, child.ctx),
    conflict, variant.name + ' guardWrite');
  }
});

test('CR-001: duplicate workflow IDs across linked roots and incomplete inventory are denied between hooks', async t => {
  {
    const f = scopeRoot(t, { files: scopeDefaultFiles() });
    const guard = f.guard();
    const mainCtx = f.main();
    const wf = scopeWorkflow(f, { id: 'wf-linked', state: 'IMPLEMENTATION', agent: 'implementer' });
    const progress = '.agents/plans/pkg-progress/progress.md';
    const grant = await guard.authorizeScope(mainCtx, { mode: 'coordination', root: f.root,
      workflow_id: 'wf-linked', revision: wf.revision, package: '.agents/plans/pkg-progress',
      items: [{ role: 'main', operation: 'coordination', targets: [progress] }] });
    assert.equal(typeof grant.id, 'string');
    const linked = path.join(f.base, 'linked');
    execFileSync('git', ['worktree', 'add', '--detach', linked], { cwd: f.root,
      encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
    const linkedRuntime = path.join(linked, '.agents/orchestration/runtime');
    fs.mkdirSync(linkedRuntime, { recursive: true });
    fs.copyFileSync(path.join(f.root, wf.ref), path.join(linkedRuntime, 'wf-linked.json'));
    expectScopeBlock(guard.guardWrite({ toolName: 'write',
      input: { path: progress, content: '# duplicate id\n' } }, mainCtx),
    /workflow conflict|duplicate|scope expired|revoked/, 'duplicate ID across linked roots');
  }
  {
    const f = scopeRoot(t, { files: scopeDefaultFiles() });
    const guard = f.guard();
    const mainCtx = f.main();
    const params = target => ({ mode: 'direct', root: f.root,
      items: [{ role: 'implementer', operation: 'production', targets: [target] }] });
    const beforeGrant = await guard.authorizeScope(mainCtx, params('src/a.py'));
    const runtimeDir = path.join(f.root, '.agents/orchestration/runtime');
    fs.mkdirSync(runtimeDir, { recursive: true });
    fs.writeFileSync(path.join(runtimeDir, 'stray.txt'), 'incomplete\n');
    expectScopeBlock(guard.before({ toolName: 'task', toolCallId: 'incomplete-before',
      input: { tasks: scopeMarkedTasks(['implementer'], beforeGrant.id) } }, mainCtx),
    /incomplete workflow inventory|settle every workflow|cannot inventory/, 'incomplete inventory before');
    fs.rmSync(path.join(runtimeDir, 'stray.txt'));

    const writeGrant = await guard.authorizeScope(mainCtx, params('src/b.py'));
    const call = 'incomplete-write';
    assert.equal(guard.before({ toolName: 'task', toolCallId: call,
      input: { tasks: scopeMarkedTasks(['implementer'], writeGrant.id) } }, mainCtx)?.block, undefined);
    const child = await scopeStart(f, guard, call, 0, 'implementer', 'incomplete-child', mainCtx);
    fs.writeFileSync(path.join(runtimeDir, 'stray.txt'), 'incomplete\n');
    expectScopeBlock(guard.guardWrite({ toolName: 'edit',
      input: { path: 'src/b.py', content: 'b = 2\n' } }, child.ctx),
    /incomplete workflow inventory|settle every workflow|cannot inventory/, 'incomplete inventory guardWrite');
  }
});

test('CR-001: grant expiry follows monotonic time despite Date.now rollback or roll-forward and shutdown revokes grants', async t => {
  const f = scopeRoot(t, { files: scopeDefaultFiles() });
  let clock = 1000;
  const guard = f.guard({ now: () => clock });
  const mainCtx = f.main();
  const day = 24 * 60 * 60 * 1000;
  const ttl = 15 * 60 * 1000;
  const paramsFor = (target) => ({ mode: 'direct', root: f.root,
    items: [{ role: 'implementer', operation: 'production', targets: [target] }] });
  const realNow = Date.now;
  try {
    // Date.now rolled forward/backward within the monotonic TTL does not expire the grant.
    const g1 = await guard.authorizeScope(mainCtx, paramsFor('src/a.py'));
    const call1 = 'expiry-valid';
    Date.now = () => realNow() + day;
    clock += 10;
    assert.equal(guard.before({ toolName: 'task', toolCallId: call1,
      input: { tasks: scopeMarkedTasks(['implementer'], g1.id) } }, mainCtx)?.block, undefined);
    Date.now = () => realNow() - day;
    clock += 10;
    assert.equal(await guard.spawn({ parentToolCallId: call1, itemIndex: 0,
      agent: 'implementer', invocationKind: 'task' }, mainCtx), undefined);
    const session1 = f.session('expiry-valid-child');
    assert.equal(guard.lifecycle({ parentToolCallId: call1, index: 0, status: 'started',
      agent: 'implementer', id: 'expiry-valid-child', sessionFile: session1 }), undefined);
    Date.now = () => realNow() - day;
    clock += 10;
    assert.equal(guard.guardWrite({ toolName: 'edit',
      input: { path: 'src/a.py', content: 'value = 10\n' } },
    scopeChildCtx(f, 'implementer', 'expiry-valid-child', session1))?.block, undefined);

    // Expired at before even before any sweep, with Date.now rolled backward.
    const g2 = await guard.authorizeScope(mainCtx, paramsFor('src/b.py'));
    const issued2 = clock;
    clock = issued2 + ttl;
    Date.now = () => realNow() - day;
    expectScopeBlock(guard.before({ toolName: 'task', toolCallId: 'expired-before',
      input: { tasks: scopeMarkedTasks(['implementer'], g2.id) } }, mainCtx),
    /scope expired or revoked|expired|revoked/, 'expired at before');

    // Expired at spawn with Date.now rolled forward; before had succeeded inside TTL.
    const g3 = await guard.authorizeScope(mainCtx, paramsFor('src/c.py'));
    const issued3 = clock;
    Date.now = () => realNow() + day;
    clock = issued3 + 100;
    assert.equal(guard.before({ toolName: 'task', toolCallId: 'expired-spawn',
      input: { tasks: scopeMarkedTasks(['implementer'], g3.id) } }, mainCtx)?.block, undefined);
    clock = issued3 + ttl;
    Date.now = () => realNow() + day;
    expectScopeBlock(await guard.spawn({ parentToolCallId: 'expired-spawn', itemIndex: 0,
      agent: 'implementer', invocationKind: 'task' }, mainCtx),
    /scope expired or revoked|expired|revoked/, 'expired at spawn');

    // Expired at guardWrite with Date.now rolled backward; started child was live before expiry.
    const g4 = await guard.authorizeScope(mainCtx, paramsFor('src/d.py'));
    const issued4 = clock;
    Date.now = () => realNow() + day;
    clock = issued4 + 100;
    const call4 = 'expired-write';
    assert.equal(guard.before({ toolName: 'task', toolCallId: call4,
      input: { tasks: scopeMarkedTasks(['implementer'], g4.id) } }, mainCtx)?.block, undefined);
    const session4 = f.session('expired-write-child');
    assert.equal(await guard.spawn({ parentToolCallId: call4, itemIndex: 0,
      agent: 'implementer', invocationKind: 'task' }, mainCtx), undefined);
    assert.equal(guard.lifecycle({ parentToolCallId: call4, index: 0, status: 'started',
      agent: 'implementer', id: 'expired-write-child', sessionFile: session4 }), undefined);
    Date.now = () => realNow() - day;
    clock = issued4 + ttl;
    expectScopeBlock(guard.guardWrite({ toolName: 'edit',
      input: { path: 'src/d.py', content: 'd = 2\n' } },
    scopeChildCtx(f, 'implementer', 'expired-write-child', session4)),
    /scope expired or revoked|expired|revoked/, 'expired at guardWrite');

    // Shutdown revokes a live started grant even before expiry.
    const g5 = await guard.authorizeScope(mainCtx, paramsFor('src/e.py'));
    const issued5 = clock;
    Date.now = () => realNow() + day;
    clock = issued5 + 100;
    const call5 = 'shutdown-grant';
    assert.equal(guard.before({ toolName: 'task', toolCallId: call5,
      input: { tasks: scopeMarkedTasks(['implementer'], g5.id) } }, mainCtx)?.block, undefined);
    const session5 = f.session('shutdown-child');
    assert.equal(await guard.spawn({ parentToolCallId: call5, itemIndex: 0,
      agent: 'implementer', invocationKind: 'task' }, mainCtx), undefined);
    assert.equal(guard.lifecycle({ parentToolCallId: call5, index: 0, status: 'started',
      agent: 'implementer', id: 'shutdown-child', sessionFile: session5 }), undefined);
    guard.shutdown();
    expectScopeBlock(guard.guardWrite({ toolName: 'edit',
      input: { path: 'src/e.py', content: 'e = 2\n' } },
    scopeChildCtx(f, 'implementer', 'shutdown-child', session5)),
    /approved child start|scope expired|revoked|scope/, 'shutdown revokes live grant');
  } finally {
    Date.now = realNow;
  }
});

test('CR-003: planner PLAN_SCOPE admits assigned slots and denies sibling, unassigned, progress, protected, alias and mixed edits without change', async t => {
  const f = scopeRoot(t, { files: scopeDefaultFiles() });
  const guard = f.guard();
  const mainCtx = f.main();
  const pkg = '.agents/plans/pkg-a';
  const spec = pkg + '/spec.md';
  const impl = pkg + '/implementation-plan.md';
  const wf = scopeWorkflow(f, { id: 'wf-plan', state: 'QUICK_PLANNING', agent: 'planner',
    previous: 'QUICK_ANALYSIS', artifacts: {
      spec, implementation_plan: impl, tasks: pkg + '/tasks.md',
      verification_plan: pkg + '/verification-plan.md',
    } });
  const planningParams = (overrides = {}) => ({ mode: 'planning', root: f.root,
    workflow_id: 'wf-plan', revision: wf.revision, package: pkg,
    items: [{ role: 'planner', operation: 'planning', targets: [spec, impl] }], ...overrides });
  const grant = await guard.authorizeScope(mainCtx, planningParams());
  assert.equal(typeof grant.id, 'string');
  const call = 'plan-call';
  const before = guard.before({ toolName: 'task', toolCallId: call,
    input: { tasks: scopeMarkedTasks(['planner'], grant.id, 'PLAN_SCOPE') } }, mainCtx);
  assert.equal(before?.block, undefined, JSON.stringify(before));
  assert.match(before.input.tasks[0].task, new RegExp(`PLAN_SCOPE ${grant.id} 0`));
  const child = await scopeStart(f, guard, call, 0, 'planner', 'plan-child', mainCtx);
  const specBefore = fs.readFileSync(path.join(f.root, spec), 'utf8');
  const tasksBefore = fs.readFileSync(path.join(f.root, pkg + '/tasks.md'), 'utf8');
  const siblingBefore = fs.readFileSync(path.join(f.root, '.agents/plans/pkg-b/spec.md'), 'utf8');
  const first = guard.guardWrite({ toolName: 'edit',
    input: { path: spec, content: '# spec updated\n' } }, child.ctx);
  assert.equal(first?.block, undefined, JSON.stringify(first));
  assert.equal(first.input.path, path.join(f.root, spec));
  const second = guard.guardWrite({ toolName: 'write',
    input: { path: path.join(f.root, impl), content: '# impl\n' } }, child.ctx);
  assert.equal(second?.block, undefined, JSON.stringify(second));
  const third = guard.guardWrite({ toolName: 'edit',
    input: { path: spec, content: '# spec again\n' } }, child.ctx);
  assert.equal(third?.block, undefined, JSON.stringify(third));
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: '.agents/plans/pkg-b/spec.md', content: '# hijack\n' } }, child.ctx),
  /outside the approved targets/, 'planner sibling package write');
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: pkg + '/tasks.md', content: '# hijack\n' } }, child.ctx),
  /outside the approved targets/, 'planner unassigned slot write');
  expectScopeBlock(guard.guardWrite({ toolName: 'write',
    input: { path: pkg + '/progress.md', content: '# hijack\n' } }, child.ctx),
  /outside the approved targets/, 'planner progress write');
  expectScopeBlock(guard.guardWrite({ toolName: 'bash',
    input: { command: 'echo hi' } }, child.ctx),
  /approved edits or exact verification|delegation/, 'planner bash');
  const mixedPatch = '*** Begin Patch\n*** Update File: ' + spec + '\n@@\n+# changed\n'
    + '*** Update File: ' + pkg + '/tasks.md\n@@\n+# changed\n*** End Patch';
  expectScopeBlock(guard.guardWrite({ toolName: 'edit',
    input: { input: mixedPatch } }, child.ctx),
  /outside the approved targets|approved edits/, 'planner mixed valid and invalid edit');
  assert.equal(fs.readFileSync(path.join(f.root, spec), 'utf8'), specBefore);
  assert.equal(fs.readFileSync(path.join(f.root, pkg + '/tasks.md'), 'utf8'), tasksBefore);
  assert.equal(fs.readFileSync(path.join(f.root, '.agents/plans/pkg-b/spec.md'), 'utf8'), siblingBefore);
  assert.equal(fs.existsSync(path.join(f.root, pkg + '/progress.md')), false);

  const rejections = [
    ['sibling package', { mode: 'planning', root: f.root, workflow_id: 'wf-plan', revision: wf.revision,
      package: '.agents/plans/pkg-b', items: [{ role: 'planner', operation: 'planning',
        targets: ['.agents/plans/pkg-b/spec.md'] }] }, /wrong planning package|outside the declared package|planning slot/],
    ['sibling target', planningParams({ items: [{ role: 'planner', operation: 'planning',
      targets: ['.agents/plans/pkg-b/spec.md'] }] }), /outside the declared package/],
    ['unassigned slot', planningParams({ items: [{ role: 'planner', operation: 'planning',
      targets: [pkg + '/notes.md'] }] }), /assign each planning slot once/],
    ['progress', planningParams({ items: [{ role: 'planner', operation: 'planning',
      targets: [pkg + '/progress.md'] }] }), /assign each planning slot once/],
    ['protected name', planningParams({ items: [{ role: 'planner', operation: 'planning',
      targets: [pkg + '/AGENTS.md'] }] }), /assign each planning slot once|protected/],
    ['protected runtime', planningParams({ items: [{ role: 'planner', operation: 'planning',
      targets: ['.agents/orchestration/runtime/x.md'] }] }), /protected|outside the declared package/],
    ['case alias', planningParams({ items: [{ role: 'planner', operation: 'planning',
      targets: [pkg + '/Spec.md'] }] }), /case-alias|outside|slot/],
    ['duplicate slot aliases', planningParams({ items: [{ role: 'planner', operation: 'planning',
      targets: [impl, pkg + '/plan.md'] }] }), /assign each planning slot once/],
  ];
  for (const [label, params, pattern] of rejections)
    await assert.rejects(() => guard.authorizeScope(mainCtx, params), pattern, label);
});

const coordinationBuildCache = { base: null, built: null };
after(() => { if (coordinationBuildCache.base) removeFixtureRoot(coordinationBuildCache.base); });

function coordinationArmedSources() {
  if (coordinationBuildCache.built) return coordinationBuildCache.built;
  const base = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 'coordination-armed-')));
  coordinationBuildCache.base = base;
  const script = [
    'import json, sys, tempfile',
    'from pathlib import Path',
    'sys.path.insert(0, sys.argv[2])',
    'base = Path(sys.argv[1]).resolve()',
    'base.mkdir(parents=True, exist_ok=True)',
    'tempfile.tempdir = str(base)',
    'from test_runtime_state_publication import armed_operations_fixture',
    'class Dummy:',
    '    def addCleanup(self, *args, **kwargs):',
    '        pass',
    '    def assertEqual(self, first, second, *args, **kwargs):',
    '        if first != second:',
    '            raise AssertionError(f"{first!r} != {second!r}")',
    'out = {}',
    'for capture in ("armed_implementation", "armed_code_review"):',
    '    root, workflow, state_ref = armed_operations_fixture(Dummy(), capture=capture)',
    '    out[capture] = {"root": str(root), "workflow": workflow, "stateRef": state_ref}',
    'print(json.dumps(out))',
  ].join('\n');
  const output = execFileSync(g1Python, ['-B', '-c', script, base, path.dirname(g1Driver)],
    { cwd: path.dirname(g1Driver), encoding: 'utf8', timeout: 1800000, maxBuffer: 1 << 29 });
  const built = JSON.parse(output.trim().split('\n').at(-1));
  assert.ok(built.armed_implementation?.root, 'armed_implementation fixture required');
  assert.ok(built.armed_code_review?.root, 'armed_code_review fixture required');
  coordinationBuildCache.built = built;
  return built;
}

function coordinationInventory(root) {
  const output = execFileSync(g1Python, ['-B',
    path.join(REPO_ROOT, '.agents/scripts/knowledge_runtime.py'), '--inventory', '--root', root],
  { cwd: root, encoding: 'utf8', timeout: 120000, maxBuffer: 1 << 28 });
  const report = JSON.parse(output.trim().split('\n').at(-1));
  assert.equal(report.complete, true, 'real inventory must be complete: ' + JSON.stringify(report));
  return report;
}

function coordinationRow(report, workflow) {
  const rows = report.workflows.filter(row => row.workflow_id === workflow);
  assert.equal(rows.length, 1, 'expected one inventory row for ' + workflow + ': ' + JSON.stringify(report));
  return rows[0];
}

function coordinationState(root, workflow) {
  const file = path.join(root, `.agents/orchestration/runtime/${workflow}.json`);
  const raw = fs.readFileSync(file);
  return { file, raw, value: JSON.parse(raw.toString('utf8')), revision: hash(raw) };
}

function coordinationPackage(state) {
  const dirs = [];
  for (const slot of ['spec', 'tasks', 'implementation_plan', 'verification_plan']) {
    const ref = state.artifacts?.[slot];
    if (typeof ref === 'string' && ref.includes('/')) dirs.push(path.posix.dirname(ref));
  }
  if (!dirs.length) return '.agents/plans/coordination-fixture';
  assert.ok(dirs.every(dir => dir === dirs[0]), 'fixture planning artifacts must share one package: ' + dirs.join(', '));
  return dirs[0];
}

function coordinationProgress(root, progress) {
  const file = path.join(root, progress);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  if (!fs.existsSync(file)) fs.writeFileSync(file, '# initial progress\n');
  return fs.readFileSync(file);
}

function coordinationDigest(value) {
  return crypto.createHash('sha256').update(JSON.stringify(canonicalValue(value))).digest('hex');
}

test('CR-001: managed coordination accepts own single claimed attempt for outstanding boundary and expected review', async t => {
  const sources = coordinationArmedSources();
  for (const [capture, field] of [
    ['armed_implementation', 'outstanding_boundary'],
    ['armed_code_review', 'expected_review'],
  ]) {
    const g = await g1ClaimedGate(t, sources[capture]);
    const root = fs.realpathSync.native(g.root);
    const workflow = g.workflow;
    const state = coordinationState(root, workflow);
    const k = state.value.execution.project_knowledge;
    assert.ok(k.dispatch_claim, capture + ' must carry the real host claim pointer');
    assert.equal(Object.keys(k.attempts ?? {}).length, 1, capture + ' must have one open attempt');
    assert.ok(k[field], capture + ' must carry ' + field);
    if (field === 'expected_review') assert.equal(state.value.active_agent, 'code_reviewer');
    const report = coordinationInventory(root);
    const row = coordinationRow(report, workflow);
    assert.equal(row.revision, state.revision, capture + ' inventory revision must match state bytes');
    assert.equal(row.settled, false, capture + ' claimed workflow is unsettled');
    assert.deepEqual([...row.reasons].sort(),
      ['nonterminal', 'outstanding_attempt', 'dispatch_claim', field].sort(),
      capture + ' real inventory reasons must surface the own claim control');
    const pkg = coordinationPackage(state.value);
    const progress = pkg + '/progress.md';
    const initial = coordinationProgress(root, progress);
    const scopeCtx = { ...g.ctx, cwd: root, hasUI: true, ui: { confirm: async () => true, notify: () => {} } };
    const response = await g.tools.get('authorize_scope').execute('coord-auth-' + capture, {
      mode: 'coordination', root, workflow_id: workflow, revision: state.revision, package: pkg,
      items: [{ role: 'main', operation: 'coordination', targets: [progress] }],
    }, undefined, () => {}, scopeCtx);
    assert.notEqual(response.isError, true, JSON.stringify(response));
    const grant = g1ToolValue(response);
    assert.equal(typeof grant.id, 'string');
    const write = await g.hooks.get('tool_call')({ toolName: 'write', toolCallId: 'coord-write-' + capture,
      input: { path: progress, content: '# updated progress\n' } }, scopeCtx);
    assert.equal(write?.block, undefined, JSON.stringify(write));
    assert.equal(write.input.path, path.join(root, progress));
    assert.deepEqual(fs.readFileSync(path.join(root, progress)), initial);
    await g.shutdown();
  }
});

test('CR-001: managed coordination refuses unmatched boundary, second attempt, lock, stop fence, pending effect and foreign workflow attempt without change', async t => {
  const sources = coordinationArmedSources();
  const g = await g1ClaimedGate(t, sources.armed_implementation);
  const root = fs.realpathSync.native(g.root);
  const workflow = g.workflow;
  const state = coordinationState(root, workflow);
  const pkg = coordinationPackage(state.value);
  const progress = pkg + '/progress.md';
  const progressFile = path.join(root, progress);
  const initial = coordinationProgress(root, progress);
  const scopeCtx = { ...g.ctx, cwd: root, hasUI: true, ui: { confirm: async () => true, notify: () => {} } };
  const originalRaw = state.raw;
  const stateFile = state.file;
  const expectedReasons = ['nonterminal', 'outstanding_attempt', 'dispatch_claim', 'outstanding_boundary'].sort();
  const params = revision => ({ mode: 'coordination', root, workflow_id: workflow, revision,
    package: pkg, items: [{ role: 'main', operation: 'coordination', targets: [progress] }] });
  const authorize = async label => {
    const revision = coordinationState(root, workflow).revision;
    return await g.tools.get('authorize_scope').execute('coord-negative-' + label,
      params(revision), undefined, () => {}, scopeCtx);
  };
  const writeAttempt = async label => await g.hooks.get('tool_call')({ toolName: 'write',
    toolCallId: 'coord-negative-write-' + label, input: { path: progress, content: '# changed ' + label + '\n' } }, scopeCtx);
  const assertUnchanged = label => assert.deepEqual(fs.readFileSync(progressFile), initial, label + ' must not change progress');
  const runtimeDir = path.join(root, '.agents/orchestration/runtime');

  // Own publication lock appears between grant and progress write.
  const lockResponse = await authorize('lock');
  assert.notEqual(lockResponse.isError, true, JSON.stringify(lockResponse));
  const lockFile = path.join(runtimeDir, workflow + '-core-update.lock');
  fs.writeFileSync(lockFile, 'fixture lock\n');
  try {
    const row = coordinationRow(coordinationInventory(root), workflow);
    assert.equal(row.settled, false);
    assert.ok(row.reasons.includes('publication_lock'), 'real inventory must report the own lock');
    const write = await writeAttempt('lock');
    assert.equal(write?.block, true, JSON.stringify(write));
    assert.match(write.reason, /workflow conflict or unmatched coordination claim|publication_lock/);
    assertUnchanged('lock');
  } finally { fs.rmSync(lockFile, { force: true }); }

  // Durable stop fence appears between grant and progress write.
  const fenceResponse = await authorize('stop-fence');
  assert.notEqual(fenceResponse.isError, true, JSON.stringify(fenceResponse));
  const fenceName = 'core-stop-fence-' + hash(Buffer.from(workflow)) + '.json';
  const fenceFile = path.join(runtimeDir, workflow + '-evidence', fenceName);
  fs.mkdirSync(path.dirname(fenceFile), { recursive: true });
  fs.writeFileSync(fenceFile, canonical({ contract: 'knowledge-core-stop-fence/v1', workflow_id: workflow }));
  try {
    const row = coordinationRow(coordinationInventory(root), workflow);
    assert.equal(row.settled, false);
    assert.ok(row.reasons.includes(fenceName), 'real inventory must report the stop fence');
    const write = await writeAttempt('stop-fence');
    assert.equal(write?.block, true, JSON.stringify(write));
    assert.match(write.reason, /workflow conflict or unmatched coordination claim|stop-fence/);
    assertUnchanged('stop-fence');
  } finally { fs.rmSync(fenceFile, { force: true }); }

  // A foreign workflow with an outstanding attempt appears between grant and progress write.
  const foreignResponse = await authorize('foreign-attempt');
  assert.notEqual(foreignResponse.isError, true, JSON.stringify(foreignResponse));
  const foreignId = 'wf-foreign-outstanding';
  const foreignAttemptId = 'd'.repeat(64);
  const foreignEvidence = path.join(runtimeDir, foreignId + '-evidence');
  fs.mkdirSync(foreignEvidence, { recursive: true });
  const foreignAttemptRaw = canonical({ workflow_id: foreignId, attempt_id: foreignAttemptId, status: 'open' });
  const foreignAttemptFile = path.join(foreignEvidence, 'fixture-attempt.json');
  fs.writeFileSync(foreignAttemptFile, foreignAttemptRaw);
  const foreignAttemptRef = `.agents/orchestration/runtime/${foreignId}-evidence/fixture-attempt.json`;
  const foreign = structuredClone(state.value);
  foreign.workflow_id = foreignId;
  delete foreign.operation_head;
  const foreignKnowledge = foreign.execution.project_knowledge;
  for (const key of ['dispatch_claim', 'outstanding_boundary', 'expected_review', 'correction_boundary',
    'correction_claim', 'plan_control_window', 'partial_recovery']) delete foreignKnowledge[key];
  foreignKnowledge.attempts = { [foreignAttemptId]: { ref: foreignAttemptRef, sha256: hash(foreignAttemptRaw) } };
  foreignKnowledge.results = [];
  foreign.history = [];
  const foreignFile = path.join(runtimeDir, foreignId + '.json');
  fs.writeFileSync(foreignFile, canonical(foreign));
  try {
    const report = coordinationInventory(root);
    const foreignRow = coordinationRow(report, foreignId);
    assert.equal(foreignRow.settled, false);
    assert.ok(foreignRow.reasons.includes('outstanding_attempt'),
      'real inventory must report the foreign outstanding attempt');
    const write = await writeAttempt('foreign-attempt');
    assert.equal(write?.block, true, JSON.stringify(write));
    assert.match(write.reason, /workflow conflict|unmatched coordination claim/);
    assertUnchanged('foreign-attempt');
  } finally {
    fs.rmSync(foreignFile, { force: true });
    fs.rmSync(foreignEvidence, { recursive: true, force: true });
  }

  // Unmatched boundary: exact new revision is supplied; ownClaim must still refuse.
  const unmatched = structuredClone(state.value);
  const attemptId = Object.keys(unmatched.execution.project_knowledge.attempts)[0];
  const attemptPin = unmatched.execution.project_knowledge.attempts[attemptId];
  const attemptValue = JSON.parse(fs.readFileSync(path.join(root, attemptPin.ref), 'utf8'));
  unmatched.execution.project_knowledge.outstanding_boundary = attemptValue.claim;
  fs.writeFileSync(stateFile, canonical(unmatched));
  try {
    const row = coordinationRow(coordinationInventory(root), workflow);
    assert.deepEqual([...row.reasons].sort(), expectedReasons, 'unmatched boundary surfaces the same claim controls');
    const response = await authorize('unmatched-boundary');
    assert.equal(response.isError, true, JSON.stringify(response));
    const detail = g1ToolValue(response);
    assert.match(detail.message ?? JSON.stringify(detail), /workflow conflict or unmatched coordination claim/);
    assertUnchanged('unmatched-boundary');
  } finally { fs.writeFileSync(stateFile, originalRaw); }

  // Second open attempt: add a matching committed claim record and an extra open
  // attempt sorted before the genuine one so the genuine valid attempt is last.
  const second = structuredClone(state.value);
  const originalHead = second.operation_head;
  assert.ok(originalHead?.ref, 'claimed fixture must carry an operation record head');
  const originalRecord = JSON.parse(fs.readFileSync(path.join(root, originalHead.ref), 'utf8'));
  const genuineAttemptId = Object.keys(second.execution.project_knowledge.attempts)[0];
  assert.equal(Object.keys(second.execution.project_knowledge.attempts).length, 1,
    'the genuine fixture must contain exactly one attempt');
  const secondAttemptId = '0'.repeat(64);
  assert.ok(secondAttemptId < genuineAttemptId,
    'extra attempt id must sort before the genuine attempt after canonical serialization');
  const secondAttemptRef = `.agents/orchestration/runtime/${workflow}-evidence/fixture-second-attempt.json`;
  const secondAttemptRaw = canonical({ workflow_id: workflow, attempt_id: secondAttemptId, status: 'open' });
  const secondAttemptFile = path.join(root, secondAttemptRef);
  fs.writeFileSync(secondAttemptFile, secondAttemptRaw);
  const secondRequest = { ...originalRecord.request, operation_id: workflow + ':fixture-second-claim' };
  const secondRecord = { ...originalRecord, request: secondRequest, request_sha256: coordinationDigest(secondRequest),
    status: 'committed', result: { attempt_id: secondAttemptId, outcome: 'claimed' }, error: null,
    previous: originalHead };
  const secondRecordRaw = canonical(secondRecord);
  const secondRecordRef = `.agents/orchestration/runtime/${workflow}-evidence/fixture-second-claim-operation.json`;
  const secondRecordFile = path.join(root, secondRecordRef);
  fs.writeFileSync(secondRecordFile, secondRecordRaw);
  second.execution.project_knowledge.attempts[secondAttemptId] = { ref: secondAttemptRef, sha256: hash(secondAttemptRaw) };
  second.operation_head = { ref: secondRecordRef, sha256: hash(secondRecordRaw) };
  fs.writeFileSync(stateFile, canonical(second));
  const persistedOrder = Object.keys(JSON.parse(fs.readFileSync(stateFile, 'utf8'))
    .execution.project_knowledge.attempts);
  assert.deepEqual(persistedOrder, [secondAttemptId, genuineAttemptId],
    'canonical state must present the extra attempt before the genuine one, leaving the genuine attempt last');
  try {
    const row = coordinationRow(coordinationInventory(root), workflow);
    assert.deepEqual([...row.reasons].sort(), expectedReasons, 'second open attempt keeps the real inventory reason set');
    const response = await authorize('second-attempt');
    assert.equal(response.isError, true, JSON.stringify(response));
    const detail = g1ToolValue(response);
    assert.match(detail.message ?? JSON.stringify(detail), /workflow conflict or unmatched coordination claim/);
    assertUnchanged('second-attempt');
  } finally {
    fs.writeFileSync(stateFile, originalRaw);
    fs.rmSync(secondAttemptFile, { force: true });
    fs.rmSync(secondRecordFile, { force: true });
  }

  // Pending effect: commit a pending operation receipt at the state head.
  const pending = structuredClone(state.value);
  const pendingHead = pending.operation_head;
  const pendingBase = JSON.parse(fs.readFileSync(path.join(root, pendingHead.ref), 'utf8'));
  const pendingRequest = { ...pendingBase.request, operation_id: workflow + ':fixture-pending-effect' };
  const pendingRecord = { ...pendingBase, request: pendingRequest, request_sha256: coordinationDigest(pendingRequest),
    status: 'pending', result: { attempt_id: null, effect: 'fixture-pending' }, error: null, previous: pendingHead };
  const pendingRaw = canonical(pendingRecord);
  const pendingRef = `.agents/orchestration/runtime/${workflow}-evidence/fixture-pending-effect.json`;
  const pendingFile = path.join(root, pendingRef);
  fs.writeFileSync(pendingFile, pendingRaw);
  pending.operation_head = { ref: pendingRef, sha256: hash(pendingRaw) };
  fs.writeFileSync(stateFile, canonical(pending));
  try {
    const row = coordinationRow(coordinationInventory(root), workflow);
    assert.equal(row.settled, false);
    assert.ok(row.reasons.includes('pending_publication'), 'real inventory must report the pending effect');
    const response = await authorize('pending-effect');
    assert.equal(response.isError, true, JSON.stringify(response));
    const detail = g1ToolValue(response);
    assert.match(detail.message ?? JSON.stringify(detail), /workflow conflict or unmatched coordination claim/);
    assertUnchanged('pending-effect');
  } finally {
    fs.writeFileSync(stateFile, originalRaw);
    fs.rmSync(pendingFile, { force: true });
  }
});

test('CR-001: authorize_scope and verify_scope are registered tools and refuse non-main authorization', async () => {
  const { default: gate } = await import('../../.omp/extensions/advisor-reconciliation-gate.mjs');
  const registered = [], hooks = new Map();
  gate({ zod: g1ZodStub(), on: (name, fn) => hooks.set(name, fn),
    events: { on: () => {} }, registerTool: tool => registered.push(tool) });
  const tools = new Map(registered.map(tool => [tool.name, tool]));
  assert.ok(tools.has('authorize_scope'), 'authorize_scope must be registered');
  assert.ok(tools.has('verify_scope'), 'verify_scope must be registered');
  const childCtx = { cwd: process.cwd(), agent: { kind: 'sub', name: 'implementer', id: 'child-1' },
    hasUI: true, ui: { confirm: async () => true } };
  const authorized = await tools.get('authorize_scope').execute('authorize-call',
    { mode: 'direct', root: process.cwd(), items: [] }, undefined, () => {}, childCtx);
  assert.equal(authorized.isError, true);
  assert.match(authorized.details.message, /actual main host/);
  const verified = await tools.get('verify_scope').execute('verify-call',
    { argv: ['node', '--test', 'tests/test_probe.mjs'], targets: ['tests/test_probe.mjs'] },
    undefined, () => {}, childCtx);
  assert.equal(verified.isError, true);
  assert.match(verified.details.message, /exact live (?:tester )?verification grant required/);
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
const gitInventory = (command, args) =>
  command === 'git' && Array.isArray(args) && args[0] === 'ls-files';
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

test('CR-014: failed task results without a lifecycle terminal revoke started children and unblock create_workflow', async t => {
  const f = scopeRoot(t, { files: scopeDefaultFiles() });
  const guard = f.guard();
  const mainCtx = f.main();
  const params = target => ({ mode: 'direct', root: f.root,
    items: [{ role: 'implementer', operation: 'production', targets: [target] }] });
  const variants = [
    ['error', 'src/a.py', { error: 'task failed' }],
    ['exit', 'src/b.py', { exitCode: 1 }],
    ['status', 'src/c.py', { status: 'failed' }],
    ['aborted', 'src/d.py', { aborted: true }],
    ['cancelled', 'src/e.py', { cancelled: true }],
  ];
  for (const [label, target, failure] of variants) {
    const grant = await guard.authorizeScope(mainCtx, params(target));
    const call = 'cr014-' + label;
    const before = guard.before({ toolName: 'task', toolCallId: call,
      input: { tasks: scopeMarkedTasks(['implementer'], grant.id) } }, mainCtx);
    assert.equal(before?.block, undefined, JSON.stringify(before));
    const child = await scopeStart(f, guard, call, 0, 'implementer', 'cr014-child-' + label, mainCtx);
    const live = guard.guardWrite({ toolName: 'edit',
      input: { path: target, content: 'value = 1\n' } }, child.ctx);
    assert.equal(live?.block, undefined, JSON.stringify(live));
    // No lifecycle terminal event is emitted; the failed task result is the only signal.
    guard.scopeResult({ toolCallId: call, details: { results: [
      { id: child.ctx.agent.id, index: 0, role: 'implementer', ...failure },
    ] } });
    expectScopeBlock(guard.guardWrite({ toolName: 'edit',
      input: { path: target, content: 'value = 2\n' } }, child.ctx),
    /no matching approved child start|scope expired|revoked|approved child start/, label + ' failed task must revoke started child');
    let created = 0;
    const result = await guard.createWorkflow(async () => { created++; return { created: true }; });
    assert.deepEqual(result, { created: true });
    assert.equal(created, 1, label + ' create_workflow must not be blocked after revocation');
  }
});

test('CR-014: per-item failure keeps successful siblings and whole-task failure revokes the batch', async t => {
  const f = scopeRoot(t, { files: scopeDefaultFiles() });
  const guard = f.guard();
  const mainCtx = f.main();
  const directBatch = targets => ({ mode: 'direct', root: f.root,
    items: targets.map(target => ({ role: 'implementer', operation: 'production', targets: [target] })) });
  const startBatch = async (label, grant, call) => {
    const before = guard.before({ toolName: 'task', toolCallId: call,
      input: { tasks: scopeMarkedTasks(['implementer', 'implementer'], grant.id) } }, mainCtx);
    assert.equal(before?.block, undefined, JSON.stringify(before));
    const first = await scopeStart(f, guard, call, 0, 'implementer', label + '-one', mainCtx);
    const second = await scopeStart(f, guard, call, 1, 'implementer', label + '-two', mainCtx);
    return [first, second];
  };
  // Per-item results: one failed item never revokes its successful sibling.
  const mixedGrant = await guard.authorizeScope(mainCtx, directBatch(['src/a.py', 'src/b.py']));
  const mixedCall = 'cr014-mixed';
  const [first, second] = await startBatch('cr014-mixed', mixedGrant, mixedCall);
  guard.scopeResult({ toolCallId: mixedCall, details: { results: [
    { id: first.ctx.agent.id, index: 0, role: 'implementer', status: 'failed', error: 'item failed' },
    { id: second.ctx.agent.id, index: 1, role: 'implementer', status: 'completed', exitCode: 0 },
  ] } });
  expectScopeBlock(guard.guardWrite({ toolName: 'edit',
    input: { path: 'src/a.py', content: 'a = 2\n' } }, first.ctx),
  /no matching approved child start|scope expired|revoked|approved child start/, 'failed item revoked');
  const sibling = guard.guardWrite({ toolName: 'write',
    input: { path: 'src/b.py', content: 'b = 2\n' } }, second.ctx);
  assert.equal(sibling?.block, undefined, JSON.stringify(sibling));
  assert.equal(sibling.input.path, path.join(f.root, 'src/b.py'));
  let blockedCreate = 0;
  await assert.rejects(() => guard.createWorkflow(async () => { blockedCreate++; return {}; }),
    /finish or expire live scopes/);
  assert.equal(blockedCreate, 0);
  guard.lifecycle({ ...second.lifecycle, status: 'completed' });
  let created = 0;
  assert.deepEqual(await guard.createWorkflow(async () => { created++; return { created: true }; }), { created: true });
  assert.equal(created, 1);

  // Whole-task failure revokes every started item in the batch.
  const batchGrant = await guard.authorizeScope(mainCtx, directBatch(['src/c.py', 'src/d.py']));
  const batchCall = 'cr014-whole';
  const [third, fourth] = await startBatch('cr014-whole', batchGrant, batchCall);
  guard.scopeResult({ toolCallId: batchCall, isError: true, details: { results: [] } });
  for (const [label, child, target] of [['first', third, 'src/c.py'], ['second', fourth, 'src/d.py']])
    expectScopeBlock(guard.guardWrite({ toolName: 'edit',
      input: { path: target, content: 'value = 3\n' } }, child.ctx),
    /no matching approved child start|scope expired|revoked|approved child start/, 'whole-task failure revoked ' + label);
  created = 0;
  assert.deepEqual(await guard.createWorkflow(async () => { created++; return { created: true }; }), { created: true });
  assert.equal(created, 1);

  // A task-level failed status is also a whole-task failure when per-item results are absent.
  const statusGrant = await guard.authorizeScope(mainCtx, directBatch(['src/app.py', 'src/other.py']));
  const statusCall = 'cr014-status';
  const [fifth, sixth] = await startBatch('cr014-status', statusGrant, statusCall);
  guard.scopeResult({ toolCallId: statusCall, details: { results: [] }, status: 'failed' });
  for (const [label, child, target] of [['first', fifth, 'src/app.py'], ['second', sixth, 'src/other.py']])
    expectScopeBlock(guard.guardWrite({ toolName: 'edit',
      input: { path: target, content: 'value = 4\n' } }, child.ctx),
    /no matching approved child start|scope expired|revoked|approved child start/, 'status failure revoked ' + label);
  created = 0;
  assert.deepEqual(await guard.createWorkflow(async () => { created++; return { created: true }; }), { created: true });
  assert.equal(created, 1);
});

test('CR-015: stalled, oversized and unavailable inventory and git subprocesses deny within the bound', async t => {
  const f = scopeRoot(t, { files: scopeDefaultFiles() });
  const guard = f.guard();
  let prompts = 0;
  const confirming = f.main({ ui: { confirm: async () => { prompts++; return true; } } });
  const params = target => ({ mode: 'direct', root: f.root,
    items: [{ role: 'implementer', operation: 'production', targets: [target] }] });

  // Stalled inventory: real kill through production bounds returns ETIMEDOUT.
  await withSpawnSync((command, args, options, original) => {
    if (pythonInventory(command, args)) {
      assertBoundedSpawn(options);
      return original(process.execPath, ['-e', 'setTimeout(() => {}, 5000)'],
        { ...options, timeout: Math.min(options.timeout, 300) });
    }
  }, async () => {
    const started = performance.now();
    await assert.rejects(() => guard.authorizeScope(confirming, params('src/app.py')),
      /incomplete workflow inventory: python ETIMEDOUT/);
    assert.ok(performance.now() - started < 3000, 'stalled inventory denial must return within the bound');
  });
  // Oversized inventory output is bounded by maxBuffer and fails closed.
  await withSpawnSync((command, args, options, original) => {
    if (pythonInventory(command, args)) {
      assertBoundedSpawn(options);
      return original(process.execPath,
        ['-e', `process.stdout.write("x".repeat(${options.maxBuffer + 1024}))`], options);
    }
  }, async () => {
    const started = performance.now();
    await assert.rejects(() => guard.authorizeScope(confirming, params('src/app.py')),
      /incomplete workflow inventory: python ENOBUFS/);
    assert.ok(performance.now() - started < 5000, 'oversized inventory denial must return within the bound');
  });
  await withSpawnSync((command, args) => {
    if (pythonInventory(command, args)) return spawnUnavailable('python');
  }, () => assert.rejects(() => guard.authorizeScope(confirming, params('src/app.py')),
    /incomplete workflow inventory: python ENOENT/));
  await withSpawnSync((command, args) => {
    if (pythonInventory(command, args)) return spawnFailed();
  }, () => assert.rejects(() => guard.authorizeScope(confirming, params('src/app.py')),
    /incomplete workflow inventory: python failed/));
  assert.equal(prompts, 0, 'inventory denials occur before operator confirmation');

  const liveChild = async (target, label) => {
    const grant = await guard.authorizeScope(confirming, params(target));
    const call = 'cr015-' + label;
    const before = guard.before({ toolName: 'task', toolCallId: call,
      input: { tasks: scopeMarkedTasks(['implementer'], grant.id) } }, confirming);
    assert.equal(before?.block, undefined, JSON.stringify(before));
    return await scopeStart(f, guard, call, 0, 'implementer', 'cr015-child-' + label, confirming);
  };
  const gitCase = async (label, target, handler, pattern) => {
    const child = await liveChild(target, label);
    await withSpawnSync(handler, async () => {
      const started = performance.now();
      expectScopeBlock(guard.guardWrite({ toolName: 'edit',
        input: { path: target, content: 'value = 1\n' } }, child.ctx), pattern, label);
      assert.ok(performance.now() - started < 3000, label + ' denial must return within the bound');
    });
  };
  await gitCase('git stalled', 'src/a.py', (command, args, options, original) => {
    if (gitInventory(command, args)) {
      assertBoundedSpawn(options);
      return original(process.execPath, ['-e', 'setTimeout(() => {}, 5000)'],
        { ...options, timeout: Math.min(options.timeout, 300) });
    }
  }, /incomplete workflow inventory: git ETIMEDOUT/);
  await gitCase('git oversized', 'src/b.py', (command, args, options, original) => {
    if (gitInventory(command, args)) {
      assertBoundedSpawn(options);
      return original(process.execPath,
        ['-e', `process.stdout.write("x".repeat(${options.maxBuffer + 1024}))`], options);
    }
  }, /incomplete workflow inventory: git ENOBUFS/);
  await gitCase('git unavailable', 'src/c.py', (command, args) => {
    if (gitInventory(command, args)) return spawnUnavailable('git');
  }, /incomplete workflow inventory: git ENOENT/);
  await gitCase('git failed', 'src/d.py', (command, args) => {
    if (gitInventory(command, args)) return spawnFailed();
  }, /incomplete workflow inventory: git failed/);
});

test('CR-015: scoped reads do not start inventory or mutation scans', async t => {
  const f = scopeRoot(t, { files: scopeDefaultFiles() });
  const guard = f.guard();
  const mainCtx = f.main();
  const grant = await guard.authorizeScope(mainCtx, { mode: 'direct', root: f.root, items: [
    { role: 'code_reviewer', operation: 'read', targets: [] },
    { role: 'implementer', operation: 'production', targets: ['src/app.py'] },
  ] });
  const call = 'cr015-reads';
  const before = guard.before({ toolName: 'task', toolCallId: call,
    input: { tasks: scopeMarkedTasks(['code_reviewer', 'implementer'], grant.id) } }, mainCtx);
  assert.equal(before?.block, undefined, JSON.stringify(before));
  const reader = await scopeStart(f, guard, call, 0, 'code_reviewer', 'cr015-reader', mainCtx);
  const writer = await scopeStart(f, guard, call, 1, 'implementer', 'cr015-writer', mainCtx);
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
    const write = guard.guardWrite({ toolName: 'edit',
      input: { path: 'src/app.py', content: 'value = 5\n' } }, writer.ctx);
    assert.equal(write?.block, undefined, JSON.stringify(write));
    assert.ok(counts.python >= 1, 'write validation must run inventory');
    assert.ok(counts.git >= 1, 'write validation must check tracked aliases');
  } finally {
    cp.spawnSync = original;
    syncBuiltinESMExports();
  }
});

test('CR-015: verify_scope revalidates live controls between hook admission and execution', async t => {
  const f = scopeRoot(t, { files: scopeDefaultFiles() });
  const guard = f.guard();
  const mainCtx = f.main();
  const target = 'tests/test_probe.mjs';
  const argv = ['node', '--test', target];
  const grant = await guard.authorizeScope(mainCtx, { mode: 'direct', root: f.root,
    items: [{ role: 'tester', operation: 'verify', targets: [target], argv }] });
  const call = 'cr015-verify';
  const before = guard.before({ toolName: 'task', toolCallId: call,
    input: { tasks: scopeMarkedTasks(['tester'], grant.id) } }, mainCtx);
  assert.equal(before?.block, undefined, JSON.stringify(before));
  const child = await scopeStart(f, guard, call, 0, 'tester', 'cr015-tester', mainCtx);
  // The hook admits only the exact live request and does not scan controls.
  const original = cp.spawnSync;
  const counts = { python: 0 };
  cp.spawnSync = function (command, args, ...rest) {
    if (pythonInventory(command, args)) counts.python++;
    return original(command, args, ...rest);
  };
  syncBuiltinESMExports();
  try {
    const hook = guard.guardWrite({ toolName: 'verify_scope', input: { argv, targets: [target] } }, child.ctx);
    assert.equal(hook?.block, undefined, JSON.stringify(hook));
    assert.equal(counts.python, 0, 'verify_scope hook must not scan controls');
  } finally {
    cp.spawnSync = original;
    syncBuiltinESMExports();
  }
  const executed = await guard.verifyScope(child.ctx, { argv, targets: [target] }, undefined);
  assert.equal(typeof executed.stdout, 'string');
  // A live control introduced after the hook passes is caught at execution.
  scopeWorkflow(f, { id: 'wf-live-change', state: 'IMPLEMENTATION', agent: 'implementer' });
  await assert.rejects(() => guard.verifyScope(child.ctx, { argv, targets: [target] }, undefined),
    /settle every workflow|workflow conflict|incomplete workflow inventory|scope expired|revoked/);
});

test('CR-012: active standalone nested support blocks planning, coordination and DIRECT grants until finished', async t => {
  const files = { ...scopeDefaultFiles(), 'evidence/baseline.json': '{"baseline":true}\n',
    '.agents/plans/pkg-a/progress.md': '# progress\n' };
  const f = scopeRoot(t, { files });
  const guard = f.guard();
  const mainCtx = f.main();
  const pkg = '.agents/plans/pkg-a';
  const spec = pkg + '/spec.md';
  const impl = pkg + '/implementation-plan.md';
  const progress = pkg + '/progress.md';
  const wf = scopeWorkflow(f, { id: 'wf-control', state: 'QUICK_PLANNING', agent: 'planner',
    previous: 'QUICK_ANALYSIS', artifacts: { spec, implementation_plan: impl, tasks: pkg + '/tasks.md',
      verification_plan: pkg + '/verification-plan.md' } });
  const planner = { kind: 'sub', name: 'planner', id: 'planner-control', depth: 1 };
  const name = 'nd-live';
  const envelope = { protocol: 'nested-delegation/v1', delegation_id: name,
    parent: { id: planner.id, role: planner.name }, child: { role: 'explorer' },
    source: { kind: 'request', reference: 'standalone support allocation' },
    context: { repository_root: '.', requirements: ['Bounded repository inspection'], artifact_refs: [] },
    mutation_boundary: { ownership: 'workspace_write', write_intent: 'support_artifacts', baseline_required: true,
      workspace_baseline_ref: 'evidence/baseline.json',
      allowed_paths: ['.agents/orchestration/runtime/nested-support/' + name] },
    handoff: { context_preflight: true, evidence_refs: true } };
  const item = { name, agent: 'explorer', solutionSpace: 'Bounded repository inspection and exact evidence',
    task: ['Assignment', 'References', 'Scope and constraints', 'Completion and verification', 'Handoff',
      ENVELOPE_BEGIN, JSON.stringify(envelope), ENVELOPE_END].join('\n') };
  const ng = nestedGuardHarness();
  const parentCtx = { cwd: f.root, agent: planner };
  const callId = 'cr012-support-call';
  assert.equal(ng.toolCall({ toolName: 'task', toolCallId: callId,
    input: { context: 'shared support context', tasks: [item] } }, parentCtx), undefined);
  const spawn = await ng.beforeSpawn({ agent: 'explorer', invocationKind: 'task',
    spawnKey: nestedChildId(planner.id, name), parentToolCallId: callId, itemIndex: 0 }, parentCtx);
  assert.equal(spawn, undefined, JSON.stringify(spawn));
  const recordFile = path.join(f.root, '.agents/orchestration/runtime/nested-support', name + '.delegation.json');
  assert.equal(JSON.parse(fs.readFileSync(recordFile, 'utf8')).status, 'active');
  // Real inventory reports the live standalone control on the checkout.
  const live = coordinationInventory(f.root);
  assert.equal(live.complete, true, JSON.stringify(live));
  assert.equal(live.unsettled, true);
  assert.equal(live.controls.length, 1, JSON.stringify(live.controls));
  assert.equal(live.controls[0].delegation_id, name);
  assert.equal(live.controls[0].reason, 'nested_support_active');
  const planningParams = () => ({ mode: 'planning', root: f.root, workflow_id: 'wf-control', revision: wf.revision,
    package: pkg, items: [{ role: 'planner', operation: 'planning', targets: [spec, impl] }] });
  const coordinationParams = () => ({ mode: 'coordination', root: f.root, workflow_id: 'wf-control', revision: wf.revision,
    package: pkg, items: [{ role: 'main', operation: 'coordination', targets: [progress] }] });
  const directParams = () => ({ mode: 'direct', root: f.root,
    items: [{ role: 'implementer', operation: 'production', targets: ['src/app.py'] }] });
  for (const [label, request] of [['planning', planningParams()], ['coordination', coordinationParams()], ['direct', directParams()]])
    await assert.rejects(() => guard.authorizeScope(mainCtx, request),
      /workflow conflict: active checkout-level controls/, label + ' denied while support is active');
  await ng.lifecycle({ id: nestedChildId(planner.id, name), parentToolCallId: callId, status: 'completed' });
  assert.equal(JSON.parse(fs.readFileSync(recordFile, 'utf8')).status, 'finished');
  const settled = coordinationInventory(f.root);
  assert.equal(settled.complete, true, JSON.stringify(settled));
  assert.deepEqual(settled.controls, []);
  const planning = await guard.authorizeScope(mainCtx, planningParams());
  assert.equal(typeof planning.id, 'string');
  const coordination = await guard.authorizeScope(mainCtx, coordinationParams());
  assert.equal(typeof coordination.id, 'string');
  await assert.rejects(() => guard.authorizeScope(mainCtx, directParams()), /settle every workflow/);
  fs.rmSync(path.join(f.root, wf.ref));
  const direct = await guard.authorizeScope(mainCtx, directParams());
  assert.equal(typeof direct.id, 'string');
});

test('CR-012: inventory without an array controls field denies DIRECT, planning and coordination', async t => {
  const files = { ...scopeDefaultFiles(), '.agents/plans/pkg-a/progress.md': '# progress\n' };
  const f = scopeRoot(t, { files });
  const guard = f.guard();
  const pkg = '.agents/plans/pkg-a';
  const spec = pkg + '/spec.md';
  const impl = pkg + '/implementation-plan.md';
  const progress = pkg + '/progress.md';
  const wf = scopeWorkflow(f, { id: 'wf-controls', state: 'QUICK_PLANNING', agent: 'planner',
    previous: 'QUICK_ANALYSIS', artifacts: { spec, implementation_plan: impl, tasks: pkg + '/tasks.md',
      verification_plan: pkg + '/verification-plan.md' } });
  const baseReport = coordinationInventory(f.root);
  assert.equal(Array.isArray(baseReport.controls), true);
  const variants = [
    ['missing', report => { const copy = { ...report }; delete copy.controls; return copy; }],
    ['object', report => ({ ...report, controls: {} })],
    ['string', report => ({ ...report, controls: 'none' })],
    ['null', report => ({ ...report, controls: null })],
  ];
  const requests = [
    ['direct', { mode: 'direct', root: f.root,
      items: [{ role: 'implementer', operation: 'production', targets: ['src/app.py'] }] }],
    ['planning', { mode: 'planning', root: f.root, workflow_id: 'wf-controls', revision: wf.revision, package: pkg,
      items: [{ role: 'planner', operation: 'planning', targets: [spec, impl] }] }],
    ['coordination', { mode: 'coordination', root: f.root, workflow_id: 'wf-controls', revision: wf.revision, package: pkg,
      items: [{ role: 'main', operation: 'coordination', targets: [progress] }] }],
  ];
  for (const [label, mutate] of variants) {
    const payload = JSON.stringify(mutate(baseReport));
    let prompts = 0;
    const confirming = f.main({ ui: { confirm: async () => { prompts++; return true; } } });
    await withSpawnSync((command, args) => {
      if (pythonInventory(command, args))
        return { error: undefined, status: 0, signal: null, stdout: payload, stderr: '' };
    }, async () => {
      for (const [mode, request] of requests)
        await assert.rejects(() => guard.authorizeScope(confirming, request),
          /incomplete workflow inventory/, `${label} controls denied ${mode}`);
      assert.equal(prompts, 0, 'denied before operator confirmation: ' + label);
    });
  }
});
