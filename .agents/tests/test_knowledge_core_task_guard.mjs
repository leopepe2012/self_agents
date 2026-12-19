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
import { createCoreTaskGuard, coreNestedReason, reserveCoreWriter, releaseCoreWriter } from '../scripts/knowledge-core-task-guard.mjs';
import * as advisorSession from '../scripts/advisor-session.mjs';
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
  for (const command of [
    'python .agents/scripts/knowledge_runtime.py --host-server',
    'python .agents/scripts/knowledge_runtime.py --host-operation inspect',
    "python -c 'import knowledge_operations'",
  ]) {
    const verdict = guard.guardWrite({ toolName: 'bash', input: { command } }, child);
    assert.equal(verdict?.block, true, command + ' must be denied');
    assert.match(verdict.reason, /main|request approval|amend scope|correct role|inspect unresolved|remedy/i,
      'denial must name a remedy: ' + verdict.reason);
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
  const nestedEnvelope = {delegation_id: 'worker1', parent: {id: started.id, role: boundary.role},
    child: {role: 'worker'}, runtime_state_ref: g.stateRef,
    mutation_boundary: {write_intent: 'production', ownership: 'approved_production',
      baseline_required: true, workspace_baseline_ref: boundary.baseline.ref,
      allowed_paths: [allowed]}};
  assert.ok(coreNestedReason(g.root, {kind: 'sub', depth: 1, name: boundary.role,
    id: started.id}, childSession, nestedEnvelope), 'nested delegation is forbidden for correction child');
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
