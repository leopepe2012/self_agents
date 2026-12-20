import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import cp from 'node:child_process';
import readline from 'node:readline';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { coreNestedReason, reserveCoreWriter } from '../scripts/knowledge-core-task-guard.mjs';
import { evaluateToolCall } from '../../.omp/extensions/enforce-agent-boundaries.mjs';
import nestedDelegationGuard, { ENVELOPE_BEGIN, ENVELOPE_END, nestedChildId } from '../../.omp/extensions/nested-delegation-guard.mjs';

const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const REPO_ROOT = path.resolve(fileURLToPath(new URL('../../', import.meta.url)));
const canonicalValue = value => Array.isArray(value)
  ? value.map(canonicalValue)
  : value && typeof value === 'object'
    ? Object.fromEntries(Object.keys(value).sort().map(key => [key, canonicalValue(value[key])]))
    : value;
const canonical = value => Buffer.from(JSON.stringify(canonicalValue(value)) + '\n');
const g1Python = process.env.PYTHON || 'python';
const g1Driver = path.join(REPO_ROOT, '.agents/tests/test_knowledge_candidate_integration.py');

function removeFixtureRoot(root) {
  if (!root) return;
  try {
    execFileSync(g1Python, ['-B', '-c',
      'import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); from test_knowledge_candidate_integration import remove_git_dir; remove_git_dir(Path(sys.argv[2]))',
      path.dirname(g1Driver), root], {encoding: 'utf8', timeout: 120000});
  } catch {}
}

const sNativeCache = new Map();
after(() => { for (const item of sNativeCache.values()) removeFixtureRoot(item.base); });

function sSource(kind, name) {
  if (!sNativeCache.has(kind)) {
    const base = fs.mkdtempSync(path.join(os.tmpdir(), 's-native-'));
    const output = execFileSync(g1Python, ['-B', g1Driver, 's-native-build', base, kind],
      {cwd: path.dirname(g1Driver), encoding: 'utf8', timeout: 1200000, maxBuffer: 1 << 29});
    sNativeCache.set(kind, {base, built: JSON.parse(output.trim().split('\n').at(-1))});
  }
  const {built} = sNativeCache.get(kind);
  const capture = built.captures[name];
  assert.ok(capture, `missing S capture ${name}`);
  return {root: capture.root, workflow: built.workflow,
    stateRef: `.agents/orchestration/runtime/${built.workflow}.json`, capture};
}

function enableSRollout(root) {
  fs.mkdirSync(path.join(root, '.agents/orchestration/runtime'), {recursive: true});
  fs.writeFileSync(path.join(root, '.agents/orchestration/runtime/.s-rollout.local'),
    JSON.stringify({writer_enabled: true, mode: 'default'}) + '\n');
}

function fixtureView({root, workflow, stateRef, sessions, capture, host}) {
  const evidenceRef = `.agents/orchestration/runtime/${workflow}-evidence/`;
  const evidenceDir = path.join(root, evidenceRef);
  const read = ref => JSON.parse(fs.readFileSync(path.join(root, ref), 'utf8'));
  const write = (ref, value) => {
    const raw = canonical(value);
    const target = path.join(root, ref);
    fs.mkdirSync(path.dirname(target), {recursive: true});
    fs.writeFileSync(target, raw);
    return {ref, sha256: hash(raw)};
  };
  return {
    root, workflow, stateRef, sessions, capture, host,
    evidenceRef, evidenceDir,
    abs: ref => path.join(root, ref),
    bytes: ref => fs.readFileSync(path.join(root, ref)),
    exists: ref => fs.existsSync(path.join(root, ref)),
    json: read,
    read,
    write,
    state: () => read(stateRef),
    stateBytes: () => fs.readFileSync(path.join(root, stateRef)),
    knowledge: () => read(stateRef).execution.project_knowledge,
    listing: () => fs.readdirSync(evidenceDir).sort(),
    authorityListing: () => fs.readdirSync(evidenceDir).sort()
      .filter(n => n !== 'core-parent-live.json' && !n.includes('rejected')),
    retained: () => Object.fromEntries(fs.readdirSync(evidenceDir)
      .filter(n => /^core-(lifecycle|writer)/.test(n) && !n.includes('rejected'))
      .map(n => [n, fs.readFileSync(path.join(evidenceDir, n)).toString('hex')])),
    lifecycle: (boundary, phase) => evidenceRef + 'core-lifecycle-' + boundary.sha256 + '-' + phase + '.json',
    pointer: ref => ({ref, sha256: hash(fs.readFileSync(path.join(root, ref)))}),
    markerRef: evidenceRef + 'core-parent-live.json',
    session: (id, transcript) => {
      const file = path.join(sessions, id + '.jsonl');
      fs.writeFileSync(file, transcript ? Buffer.from(transcript, 'base64') : '{}\n');
      return file;
    },
    correctionPayload: () => {
      const state = read(stateRef);
      const active = state.execution.project_knowledge.correction_boundary;
      assert.ok(active, 'capture must contain a correction boundary');
      const boundary = read(active.ref);
      const claim = write(evidenceRef + `correction-claim-${crypto.randomUUID().slice(0, 8)}.json`, {
        contract: 'knowledge-core-dispatch-claim/v1', workflow_id: workflow,
        boundary: active, dispatch_id: boundary.dispatch_id, intent_digest: boundary.intent_digest,
      });
      return {payload: {boundary: active, claim}, active, boundary};
    },
  };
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

async function g1ArmedGate(t, source) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 's-correction-gate-'));
  fs.cpSync(source.root, root, {recursive: true});
  const sessions = fs.mkdtempSync(path.join(os.tmpdir(), 's-correction-sessions-'));
  const sessionFile = path.join(sessions, 'main.jsonl');
  fs.writeFileSync(sessionFile, '{"type":"session"}\n');
  const ctx = {cwd: root, agent: {kind: 'main'},
    sessionManager: {getSessionFile: () => sessionFile}, ui: {notify: () => {}}};
  const g = await loadG1Gate(root, ctx, t, root);
  t.after(() => fs.rmSync(sessions, {recursive: true, force: true}));
  const view = fixtureView({root, workflow: source.workflow, stateRef: source.stateRef,
    sessions, capture: source.capture});
  const inspect = async () => g1ToolValue(await g.tools.get('inspect').execute(
    'inspect', {workflow_id: source.workflow}, undefined, () => {}, ctx));
  const submit = async (action, payload, operationId, expectedRevision) => {
    const rev = expectedRevision ? {revision: expectedRevision} : await inspect();
    const response = await g.tools.get('submit').execute(
      'submit', {workflow_id: source.workflow, expected_revision: rev.revision,
        operation_id: operationId, action, payload}, undefined, () => {}, ctx);
    return {response, value: g1ToolValue(response)};
  };
  return {...g, ...view, root, workflow: source.workflow, stateRef: source.stateRef,
    capture: source.capture, sessions, sessionFile, inspect, submit};
}

async function sGate(t, kind, name) {
  const source = sSource(kind, name);
  const g = await g1ArmedGate(t, source);
  enableSRollout(g.root);
  return g;
}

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

async function withRawHost(t, kind, name, body) {
  const source = sSource(kind, name);
  const root = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 's-correction-raw-')));
  const sessions = fs.mkdtempSync(path.join(os.tmpdir(), 's-correction-raw-sessions-'));
  fs.cpSync(source.root, root, {recursive: true});
  enableSRollout(root);
  t.after(() => {
    fs.rmSync(sessions, {recursive: true, force: true});
    removeFixtureRoot(root);
  });
  const host = openRawHost(root);
  try {
    await host.ready;
    const f = fixtureView({root, workflow: source.workflow, stateRef: source.stateRef,
      sessions, capture: source.capture, host});
    await body(f);
  } finally {
    await host.close();
  }
}

async function rawClaim(host, f) {
  const info = f.correctionPayload();
  const view = await host.request('inspect', {workflow_id: f.workflow});
  assert.equal(view.error, undefined, JSON.stringify(view.error));
  const submitted = await host.request('submit', {
    workflow_id: f.workflow, expected_revision: view.result.revision,
    operation_id: `${f.workflow}:correction-${crypto.randomUUID().slice(0, 8)}`,
    action: 'correction-claim', payload: info.payload,
  });
  assert.equal(submitted.error, undefined, JSON.stringify(submitted.error));
  assert.equal(submitted.result.result.outcome, 'claimed');
  assert.equal(submitted.result.result.attempt_id, info.boundary.attempt_id);
  return {...info, claim: info.payload.claim, reservation: submitted.reservation};
}

function rawEvent(f, attemptId, event, reservation) {
  const privateFields = reservation === undefined ? {} : {reservation};
  return f.host.request('native-event',
    {workflow_id: f.workflow, attempt_id: attemptId, event}, privateFields);
}

function digestOf(file) {
  return hash(Buffer.from(fs.realpathSync.native(file)));
}

function entryOf(state) {
  return hash(Buffer.from(JSON.stringify(state.history?.at(-1) ?? null)));
}

const originalOf = knowledge => knowledge.outstanding_boundary ?? knowledge.expected_review;

const taskEvent = (agent, text, id) => ({toolName: 'task', toolCallId: id,
  input: {tasks: [{agent, task: 'Assignment\n' + text}]}});
const correctionEvent = c => taskEvent(c.role,
  'KNOWLEDGE_CORE_CORRECTION ' + c.parentDispatch + ' ' + c.index + ' ' + c.boundary.sha256, c.child);

async function quiet(run) {
  const warnings = [], original = console.warn;
  console.warn = (...args) => warnings.push(args.join(' '));
  try { await run(); } finally { console.warn = original; }
  return warnings;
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

async function startedRawCorrection(f) {
  const c = f.capture;
  const info = await rawClaim(f.host, f);
  const boundary = info.boundary, attemptId = boundary.attempt_id, callId = c.child;
  const childFile = f.session(c.child, c.transcript);
  const event = (status, extra = {}) => ({tool_call_id: callId, index: 0, role: c.role, status, ...extra});
  assert.equal((await rawEvent(f, attemptId, event('admitted'), info.reservation)).error, undefined);
  assert.equal((await rawEvent(f, attemptId, event('started',
    {child_id: c.child, session_file: childFile}))).error, undefined);
  const genuine = f.json(f.markerRef);
  assert.equal(genuine.role, c.role);
  return {c, info, boundary, attemptId, callId, childFile, event, genuine};
}

async function completeRawTerminal(f, ctx) {
  const {c, attemptId, childFile, event} = ctx;
  const result = await rawEvent(f, attemptId, event('completed', {child_id: c.child, session_file: childFile}));
  assert.equal(result.error, undefined, JSON.stringify(result.error));
  assert.equal(f.exists(f.markerRef), false);
  const terminalRef = f.lifecycle(c.boundary, 'terminal');
  assert.equal(result.result.pointer.ref, terminalRef);
  assert.deepEqual(f.json(terminalRef), {contract: 'knowledge-core-native-terminal/v1',
    admission: f.pointer(f.lifecycle(c.boundary, 'admitted')),
    started: f.pointer(f.lifecycle(c.boundary, 'started')),
    child_id: c.child, session_sha256: digestOf(childFile), status: 'completed'});
  const attempt = f.json(f.knowledge().attempts[ctx.boundary.attempt_id].ref);
  assert.equal(attempt.status, 'integrated');
  assert.deepEqual(attempt.disposition, {disposition: 'no_delta'});
}

async function childToolGuard(g, ctx, event) {
  const verdict = await g.hooks.get('tool_call')(event, ctx);
  if (verdict?.block) return verdict;
  const role = String(ctx.agent?.name ?? '').trim().toLowerCase();
  const routed = ctx.agent?.kind === 'sub' &&
    (['implementer', 'tester', 'planner', 'worker'].includes(role) ||
      role === 'explorer' && ctx.agent.depth === 2);
  const reason = evaluateToolCall(role, event.toolName, event.input, routed);
  return reason ? {block: true, reason} : verdict;
}

async function correctionThroughGuard(t, kind, name, {marker}) {
  const f = await sGate(t, kind, name);
  const c = f.capture;
  const k0 = f.knowledge(), parentBoundary = originalOf(k0), parentClaim = k0.dispatch_claim;
  assert.equal(k0.contract_profile, 'knowledge-core/flex-v2', 'S native test must exercise the S profile');
  assert.ok(parentClaim && parentBoundary && c.boundary.sha256 === k0.correction_boundary.sha256);
  assert.equal('correction_claim' in k0, false);
  const parentRetained = f.retained();
  assert.ok(Object.keys(parentRetained).some(n => n.includes(parentBoundary.sha256 + '-terminal')),
    'parent completed through the guard');
  const childBoundary = f.json(c.boundary.ref);
  // Child constructors omit the original entry and epoch; the original parent frontier carries them.
  assert.equal('entry_sequence' in childBoundary || 'owner_epoch' in childBoundary || 'owner' in childBoundary, false);
  assert.deepEqual([childBoundary.parent_boundary, childBoundary.parent_claim], [parentBoundary, parentClaim]);
  assert.equal(childBoundary.parent_dispatch_id, c.parentDispatch);
  assert.equal(childBoundary.parent_attempt_id, f.json(parentBoundary.ref).attempt_id);
  assert.notEqual(childBoundary.attempt_id, childBoundary.parent_attempt_id);

  const info = f.correctionPayload();
  const view = await f.inspect();
  const claimed = await f.submit('correction-claim', info.payload,
    `${f.workflow}:correction-${crypto.randomUUID().slice(0, 8)}`, view.revision);
  assert.notEqual(claimed.response?.isError, true, JSON.stringify(claimed.response));
  assert.equal(claimed.value.result.outcome, 'claimed');
  const k1 = f.knowledge(), claim = k1.correction_claim;
  assert.deepEqual(claim, info.payload.claim);
  assert.deepEqual(f.json(claim.ref), {contract: 'knowledge-core-dispatch-claim/v1', workflow_id: f.workflow,
    boundary: c.boundary, dispatch_id: childBoundary.dispatch_id, intent_digest: childBoundary.intent_digest});
  // The original parent claim and its completed evidence are untouched; only the child SHA names new lifecycle records.
  assert.deepEqual([originalOf(k1), k1.dispatch_claim], [parentBoundary, parentClaim]);
  const stateAfterClaim = f.stateBytes();

  const input = correctionEvent(c);
  const callId = input.toolCallId;
  const verdict = await f.hooks.get('tool_call')(input, f.ctx);
  assert.notEqual(verdict?.block, true, JSON.stringify(verdict));
  const spawn = await f.hooks.get('before_subagent_spawn')({
    parentToolCallId: callId, itemIndex: 0, agent: c.role, invocationKind: 'task'
  }, f.ctx);
  assert.equal(spawn, undefined, JSON.stringify(spawn));
  const admission = f.pointer(f.lifecycle(c.boundary, 'admitted'));
  assert.deepEqual(f.json(admission.ref), {contract: 'knowledge-core-native-admission/v1',
    workflow_id: f.workflow, boundary: c.boundary, claim, dispatch_id: childBoundary.dispatch_id,
    role: c.role, state: childBoundary.state, attempt_id: childBoundary.attempt_id,
    tool_call_id: callId, index: 0});
  assert.equal('owner' in f.json(admission.ref), false);
  assert.deepEqual(f.stateBytes(), stateAfterClaim, 'admission does not publish business state');
  const added = Object.keys(f.retained()).filter(n => !(n in parentRetained));
  assert.deepEqual(added, ['core-lifecycle-' + c.boundary.sha256 + '-admitted.json']);

  const childFile = f.session(c.child, c.transcript);
  const started = {parentToolCallId: callId, index: 0, agent: c.role,
    id: c.child, sessionFile: childFile, status: 'started'};
  assert.deepEqual(await quiet(() => f.events.get('task:subagent:lifecycle')(started)), []);
  const session = digestOf(childFile);
  const startedPtr = f.pointer(f.lifecycle(c.boundary, 'started'));
  assert.deepEqual(f.json(startedPtr.ref), {contract: 'knowledge-core-native-start/v1',
    admission, child_id: c.child, session_sha256: session});
  if (marker) {
    assert.deepEqual(f.json(f.markerRef), {contract: 'knowledge-core-parent/v1', workflow_id: f.workflow,
      attempt_id: childBoundary.attempt_id, state: childBoundary.state, role: c.role,
      entry: entryOf(f.state()), claim, boundary: c.boundary, id: c.child,
      session_sha256: session, call_id: callId});
  } else {
    assert.equal(f.exists(f.markerRef), false, 'a tester correction never creates a parent marker');
  }

  const issues = [];
  const check = async (label, run) => {
    try { await run(); } catch (error) { issues.push(label + ': ' + error.message); }
  };
  const childAgent = {kind: 'sub', depth: 1, name: c.role, id: c.child};
  const childCtx = {cwd: f.root, agent: childAgent,
    sessionManager: {getSessionFile: () => childFile}};
  const envelope = {delegation_id: 'worker1', parent: {id: c.child, role: c.role},
    child: {role: 'worker'}, runtime_state_ref: f.stateRef,
    mutation_boundary: {write_intent: 'production', ownership: 'approved_production',
      baseline_required: true, workspace_baseline_ref: childBoundary.baseline?.ref ?? 'x',
      allowed_paths: [c.artifact]}};
  await check('nested writer reason', async () => {
    const reason = coreNestedReason(f.root, childAgent, childFile, envelope);
    assert.ok(reason, 'a correction child cannot delegate nested work');
    assert.match(reason, /Knowledge|delegat|scope|workspace|parent|role/i);
  });
  await check('nested writer reservation', async () => {
    await assert.rejects(() => reserveCoreWriter(f.root, childAgent, childFile, envelope,
      c.child + '.worker1', 'nested-call', 0), /Knowledge|delegat|scope|workspace|parent|role/i);
    assert.equal(f.listing().some(n => n.startsWith('core-writer-')), false);
  });
  await check('correction bash', async () => {
    const bash = await childToolGuard(f, childCtx, {toolName: 'bash', input: {command: 'echo hi'}});
    assert.equal(bash?.block, true, 'a correction child cannot execute bash commands');
  });
  await check('correction write', async () => {
    const write = await childToolGuard(f, childCtx,
      {toolName: 'write', input: {path: f.abs(c.artifact)}});
    if (c.successor) assert.equal(write?.block, true, 'a reviewer correction is return-only');
    else assert.notEqual(write?.block, true, 'the canonical correction artifact write must be admitted');
  });

  // The child leaves the corrected canonical artifact; terminal pins admission and start exactly.
  const successorFile = path.join(f.sessions, 'corrected-return.json');
  fs.writeFileSync(c.successor ? successorFile : f.abs(c.artifact), Buffer.from(c.corrected, 'base64'));
  const done = {...started, status: 'completed'};
  assert.deepEqual(await quiet(() => f.events.get('task:subagent:lifecycle')(done)), []);
  const terminal = f.pointer(f.lifecycle(c.boundary, 'terminal'));
  assert.deepEqual(f.json(terminal.ref), {contract: 'knowledge-core-native-terminal/v1',
    admission, started: startedPtr, child_id: c.child, session_sha256: session, status: 'completed'});
  assert.equal(f.exists(f.markerRef), false);
  const kAfterTerminal = f.knowledge();
  assert.deepEqual([originalOf(kAfterTerminal), kAfterTerminal.dispatch_claim,
    kAfterTerminal.correction_boundary, kAfterTerminal.correction_claim],
  [parentBoundary, parentClaim, c.boundary, claim]);
  assert.equal(kAfterTerminal.correction_lineage[c.parentDispatch][0].resolution, null);
  const attemptAfter = f.json(kAfterTerminal.attempts[childBoundary.attempt_id].ref);
  assert.equal(attemptAfter.status, 'integrated');
  assert.deepEqual(attemptAfter.disposition, {disposition: 'no_delta'});
  for (const ptr of [claim, c.boundary, admission, startedPtr, terminal, parentBoundary, parentClaim])
    assert.equal(hash(f.bytes(ptr.ref)), ptr.sha256, ptr.ref);

  // Exact terminal replay is byte-stable; conflicting lifecycle evidence changes no retained authority.
  const frozen = f.retained(), frozenListing = f.listing(), frozenState = f.stateBytes();
  assert.deepEqual(await quiet(() => f.events.get('task:subagent:lifecycle')(done)), []);
  assert.deepEqual([f.stateBytes(), f.retained(), f.listing()], [frozenState, frozen, frozenListing]);
  assert.notDeepEqual(await quiet(() => f.events.get('task:subagent:lifecycle')(started)), []);
  assert.deepEqual([f.stateBytes(), f.retained(), f.listing()], [frozenState, frozen, frozenListing]);
  assert.notDeepEqual(await quiet(() =>
    f.events.get('task:subagent:lifecycle')({...done, id: 'foreign-child'})), []);
  assert.deepEqual([f.stateBytes(), f.retained(), f.listing()], [frozenState, frozen, frozenListing]);

  // Real resolve and commit: settlement charges once, the original parent claim and evidence stay intact.
  const settled = JSON.parse(execFileSync(g1Python,
    ['-B', g1Driver, 's-native-settle', f.root, childFile, ...(c.successor ? [successorFile] : [])],
    {cwd: path.dirname(g1Driver), encoding: 'utf8', maxBuffer: 1 << 28, timeout: 180000})
    .trim().split('\n').at(-1));
  assert.deepEqual([settled.outcome, settled.committed, settled.replay, settled.replay_stable,
    settled.slot_corrections], ['corrected', 'correction_committed', 'correction_already_committed', true, 1]);
  const k2 = f.knowledge();
  assert.deepEqual([originalOf(k2), k2.dispatch_claim], [parentBoundary, parentClaim]);
  assert.equal('correction_boundary' in k2 || 'correction_claim' in k2, false);
  const [lineageDispatch, rows] = Object.entries(k2.correction_lineage)[0];
  assert.equal(lineageDispatch, c.parentDispatch);
  assert.deepEqual(rows.map(row => [row.index, row.boundary, row.resolution !== null]),
    [[1, c.boundary, true]]);
  for (const [name, hex] of Object.entries(parentRetained))
    assert.equal(f.bytes(f.evidenceRef + name).toString('hex'), hex, name);

  // A restarted guard replays the settled terminal callback without new authority.
  await f.shutdown();
  const restarted = await loadG1Gate(f.root, f.ctx, null, null);
  try {
    const settledBytes = f.stateBytes(), settledRetained = f.retained(), settledListing = f.listing();
    assert.deepEqual(await quiet(() => restarted.events.get('task:subagent:lifecycle')(done)), []);
    assert.deepEqual([f.stateBytes(), f.retained(), f.listing()],
      [settledBytes, settledRetained, settledListing]);
    assert.notDeepEqual(await quiet(() =>
      restarted.events.get('task:subagent:lifecycle')(started)), []);
    assert.deepEqual([f.stateBytes(), f.retained(), f.listing()],
      [settledBytes, settledRetained, settledListing]);
    assert.notDeepEqual(await quiet(() =>
      restarted.events.get('task:subagent:lifecycle')({...done, id: 'foreign-child'})), []);
    assert.deepEqual([f.stateBytes(), f.retained(), f.listing()],
      [settledBytes, settledRetained, settledListing]);
  } finally {
    await restarted.shutdown();
  }
  assert.deepEqual(issues, [], issues.join('\n'));
}

test('s_native_correction: mutation correction publishes under its own identity through the guard', async t => {
  await correctionThroughGuard(t, 'IMPLEMENTATION', 's_correction_armed_implementation', {marker: true});
});

test('s_native_correction: review correction publishes under its own identity through the guard', async t => {
  await correctionThroughGuard(t, 'CODE_REVIEW', 's_correction_armed_code_review', {marker: true});
});

test('s_native_correction: tester correction publishes without a parent marker', async t => {
  await correctionThroughGuard(t, 'pre', 's_correction_armed_pre_implement_testing', {marker: false});
});

test('s_native_correction: implementer correction refuses nested task and spawn for every write intent', async t => {
  const f = await sGate(t, 'IMPLEMENTATION', 's_correction_armed_implementation');
  const c = f.capture;
  assert.equal(c.role, 'implementer');
  const childBoundary = f.json(c.boundary.ref);
  const info = f.correctionPayload();
  const view = await f.inspect();
  const claimed = await f.submit('correction-claim', info.payload,
    `${f.workflow}:correction-${crypto.randomUUID().slice(0, 8)}`, view.revision);
  assert.notEqual(claimed.response?.isError, true, JSON.stringify(claimed.response));
  assert.equal(claimed.value.result.outcome, 'claimed');
  const input = correctionEvent(c);
  const callId = input.toolCallId;
  assert.notEqual((await f.hooks.get('tool_call')(input, f.ctx))?.block, true, 'correction dispatch must open');
  assert.equal(await f.hooks.get('before_subagent_spawn')({
    parentToolCallId: callId, itemIndex: 0, agent: c.role, invocationKind: 'task'
  }, f.ctx), undefined);
  const childFile = f.session(c.child, c.transcript);
  const started = {parentToolCallId: callId, index: 0, agent: c.role, id: c.child,
    sessionFile: childFile, status: 'started'};
  assert.deepEqual(await quiet(() => f.events.get('task:subagent:lifecycle')(started)), []);
  const childAgent = {kind: 'sub', depth: 1, name: c.role, id: c.child};
  const childCtx = {cwd: f.root, agent: childAgent,
    sessionManager: {getSessionFile: () => childFile}};
  const envelopeFor = (name, intent) => {
    const base = {protocol: 'nested-delegation/v1', delegation_id: name,
      parent: {id: c.child, role: c.role},
      source: {kind: 'request', reference: 'correction nested control'},
      context: {repository_root: f.root, requirements: ['bounded nested control'], artifact_refs: [f.stateRef]},
      handoff: {context_preflight: true, evidence_refs: true}};
    if (intent === 'none') return {...base, child: {role: 'explorer'},
      mutation_boundary: {ownership: 'workspace_write', write_intent: 'none', baseline_required: false, allowed_paths: []}};
    if (intent === 'support_artifacts') return {...base, child: {role: 'explorer'},
      mutation_boundary: {ownership: 'workspace_write', write_intent: 'support_artifacts', baseline_required: true,
        workspace_baseline_ref: f.stateRef,
        allowed_paths: ['.agents/orchestration/runtime/nested-support/' + name]}};
    return {...base, child: {role: 'worker'}, runtime_state_ref: f.stateRef, worker_dispatch_ref: f.stateRef,
      mutation_boundary: {ownership: 'approved_production', write_intent: 'production', baseline_required: true,
        approved_scope_ref: childBoundary.baseline?.ref ?? f.stateRef,
        workspace_baseline_ref: childBoundary.baseline?.ref ?? f.stateRef,
        allowed_paths: [c.artifact], operation: 'update', expected_change: 'bounded correction'}};
  };
  const refusal = /correction_execution_forbidden|nested tasks are not allowed/;
  for (const intent of ['none', 'support_artifacts', 'production']) {
    const name = 'nested-' + intent.replaceAll('_', '-');
    const envelope = envelopeFor(name, intent);
    const item = {name, agent: envelope.child.role, solutionSpace: 'bounded nested control',
      task: ['Assignment', 'References', 'Scope and constraints', 'Completion and verification', 'Handoff',
        ENVELOPE_BEGIN, JSON.stringify(envelope), ENVELOPE_END].join('\n')};
    assert.match(coreNestedReason(f.root, childAgent, childFile, envelope) ?? '', refusal,
      'correction cannot delegate nested work: ' + intent);
    await assert.rejects(() => reserveCoreWriter(f.root, childAgent, childFile, envelope,
      c.child + '.' + name, 'nested-call', 0), refusal);
    assert.equal(f.listing().some(n => n.startsWith('core-writer-')), false);
    const taskVerdict = await f.hooks.get('tool_call')({toolName: 'task',
      toolCallId: 'correction-nested-' + intent,
      input: {context: 'shared nested context', tasks: [item]}}, childCtx);
    assert.equal(taskVerdict?.block, true, 'correction nested task must be refused: ' + intent);
    assert.match(taskVerdict.reason, refusal);
    const spawnVerdict = await f.hooks.get('before_subagent_spawn')({
      parentToolCallId: 'correction-nested-' + intent, itemIndex: 0,
      agent: envelope.child.role, invocationKind: 'task'}, childCtx);
    assert.equal(spawnVerdict?.block, true, 'correction nested spawn must be refused: ' + intent);
    assert.match(spawnVerdict.reason, refusal);
    const ng = nestedGuardHarness();
    const nestedTask = ng.toolCall({toolName: 'task', toolCallId: 'nd-correction-' + intent,
      input: {context: 'shared nested context', tasks: [item]}}, childCtx);
    assert.equal(nestedTask?.block, true, 'nested extension task hook must refuse correction: ' + intent);
    assert.match(nestedTask.reason, refusal);
    const nestedSpawn = await ng.beforeSpawn({agent: envelope.child.role, invocationKind: 'task',
      spawnKey: nestedChildId(c.child, name), parentToolCallId: 'nd-correction-' + intent, itemIndex: 0}, childCtx);
    assert.equal(nestedSpawn?.block, true, 'nested extension spawn hook must refuse correction: ' + intent);
  }
});

test('s_native_correction: exclusive veto before start names its exact claim and owner and permits no start', async t => {
  await withRawHost(t, 'IMPLEMENTATION', 's_correction_armed_implementation', async f => {
    const c = f.capture;
    const originalParentClaim = f.knowledge().dispatch_claim;
    const info = await rawClaim(f.host, f);
    const boundary = info.boundary, attemptId = boundary.attempt_id, callId = c.child;
    const event = (status, extra = {}) => ({tool_call_id: callId, index: 0, role: c.role, status, ...extra});
    const state = f.stateBytes(), listing = f.listing(), retained = f.retained();
    const reason = 'owner refused before native start';

    const unreserved = await rawEvent(f, attemptId, event('vetoed', {reason}));
    assert.ok(unreserved.error, 'a veto without the exact reservation must be refused');
    assert.match(unreserved.error.message, /Only the original fresh reservation may launch once/);
    assert.deepEqual([f.stateBytes(), f.retained(), f.listing()], [state, retained, listing]);

    const vetoed = await rawEvent(f, attemptId, event('vetoed', {reason}), info.reservation);
    assert.equal(vetoed.error, undefined, JSON.stringify(vetoed.error));
    const vetoRef = f.lifecycle(c.boundary, 'vetoed');
    assert.deepEqual(f.json(vetoRef), {contract: 'knowledge-core-native-veto/v1',
      workflow_id: f.workflow, attempt_id: boundary.attempt_id, boundary: c.boundary,
      claim: info.claim, dispatch_id: boundary.dispatch_id, role: c.role,
      state: boundary.state, tool_call_id: callId, index: 0, reason});
    assert.equal('owner' in f.json(vetoRef), false);
    assert.equal(f.exists(f.lifecycle(c.boundary, 'admitted')), false);
    assert.equal(f.exists(f.lifecycle(c.boundary, 'started')), false);
    assert.equal(f.exists(f.markerRef), false);
    const knowledge = f.knowledge();
    assert.deepEqual(knowledge.dispatch_claim, originalParentClaim);
    assert.deepEqual(knowledge.correction_claim, info.claim);
    const attempt = f.json(knowledge.attempts[boundary.attempt_id].ref);
    assert.equal(attempt.status, 'rejected');
    assert.deepEqual(attempt.disposition, {disposition: 'not_started'});

    const frozenState = f.stateBytes(), frozenListing = f.listing(), frozenRetained = f.retained();
    const admitted = await rawEvent(f, attemptId, event('admitted'), info.reservation);
    assert.ok(admitted.error, 'admission after a retained veto must be refused');
    assert.match(admitted.error.message, /Only the original fresh reservation may launch once/);
    const started = await rawEvent(f, attemptId, event('started',
      {child_id: c.child, session_file: f.session(c.child, c.transcript)}));
    assert.ok(started.error, 'native start after a retained veto must be refused');
    assert.match(started.error.message, /Uncorrelated callback|inspect the original admission/);
    const replay = await rawEvent(f, attemptId, event('vetoed', {reason: 'again'}), info.reservation);
    assert.ok(replay.error, 'a second veto must not overwrite the retained veto');
    assert.match(replay.error.message, /Only the original fresh reservation may launch once/);
    assert.deepEqual([f.stateBytes(), f.retained(), f.listing()],
      [frozenState, frozenRetained, frozenListing]);
  });
});

test('s_native_correction: every invalid identity refuses without fallback, state change or authority', async t => {
  await withRawHost(t, 'IMPLEMENTATION', 's_correction_armed_implementation', async f => {
    const c = f.capture;
    const info = await rawClaim(f.host, f);
    const boundary = info.boundary, attemptId = boundary.attempt_id, callId = c.child;
    const originalState = f.stateBytes(), originalListing = f.listing(), originalRetained = f.retained();
    const event = {tool_call_id: callId, index: 0, role: c.role, status: 'admitted'};
    const sessionFile = f.session(c.child, c.transcript);
    const failures = [];
    const cleanup = () => {
      fs.writeFileSync(f.abs(f.stateRef), originalState);
      for (const name of f.listing()) if (!originalListing.includes(name))
        fs.rmSync(f.abs(f.evidenceRef + name));
    };
    const refuse = async (label, call, expected) => {
      try {
        const result = await call();
        assert.ok(result.error, `${label} must be refused: ${JSON.stringify(result)}`);
        assert.match(result.error.message || '', expected, label);
        assert.deepEqual(f.bytes(f.stateRef), originalState, label);
        assert.deepEqual(f.retained(), originalRetained, label);
        assert.deepEqual(f.listing(), originalListing, label);
      } catch (error) {
        failures.push(label + ': ' + error.message);
      } finally {
        cleanup();
      }
    };

    const rows = [
      ['half pair: claim missing', s => { delete s.execution.project_knowledge.correction_claim; },
        /Recheck the current approved claim before spawn|exact armed and claimed tail/],
      ['half pair: boundary missing', s => { delete s.execution.project_knowledge.correction_boundary; },
        /Recheck the current approved claim before spawn|exact armed and claimed tail/],
      ['unresolved orphan without a correction pair', s => {
        delete s.execution.project_knowledge.correction_boundary;
        delete s.execution.project_knowledge.correction_claim;
      }, /Recheck the current approved claim before spawn|exact armed and claimed tail/],
      ['both original boundaries', s => { const x = s.execution.project_knowledge;
        const o = originalOf(x); x.outstanding_boundary = o; x.expected_review = o; },
        /Ambiguous pending retry allocation|exactly one original boundary/],
      ['neither original boundary', s => { const x = s.execution.project_knowledge;
        delete x.outstanding_boundary; delete x.expected_review; },
        /Correction lineage names a parent that is not a reserved dispatch|exactly one original boundary/],
      ['wrong parent claim', s => { const x = s.execution.project_knowledge;
        x.dispatch_claim = x.correction_claim; },
        /Persisted claim does not match outstanding boundary|differs|Recheck the current approved claim/],
      ['wrong parent pointer', s => { const x = s.execution.project_knowledge;
        if (x.outstanding_boundary) x.outstanding_boundary = x.correction_boundary;
        else x.expected_review = x.correction_boundary; },
        /Correction lineage names a parent that is not a reserved dispatch|Persisted claim does not match outstanding boundary|differs|frontier changed/],
      ['child claim of the parent', s => { const x = s.execution.project_knowledge;
        x.correction_claim = x.dispatch_claim; },
        /Recheck the current approved claim before spawn|Native correction claim differs from charged child/],
      ['dispatch identity', s => { const x = s.execution.project_knowledge;
        x.correction_lineage = {['other-' + c.parentDispatch]: x.correction_lineage[c.parentDispatch]}; },
        /Correction child differs from its parent or charged index|Native correction differs from completed parent or charged lineage/],
      ['index', s => { s.execution.project_knowledge.correction_lineage[c.parentDispatch][0].index = 2; },
        /Correction lineage row is not the contiguous charged index|Invalid native correction row/],
      ['correction head', s => { const x = s.execution.project_knowledge; x.correction_head = x.policy; },
        /Correction event fields differ|Native correction differs from completed parent or charged lineage/],
      ['entry sequence of the original parent', s => { s.history = s.history.slice(0, -1); },
        /Native lifecycle claim frontier changed|differs|Recheck the current approved claim/],
      ['role and state', s => { s.current_state = 'CODE_REVIEW'; },
        /Recheck the current approved claim before spawn|Native lifecycle claim frontier changed/],
      ['active agent', s => { s.active_agent = 'tester'; },
        /Recheck the current approved claim before spawn|Native lifecycle claim frontier changed/],
    ];
    for (const [label, mutate, expected] of rows) {
      const state = JSON.parse(originalState.toString('utf8'));
      mutate(state);
      const mutated = Buffer.from(JSON.stringify(state));
      fs.writeFileSync(f.abs(f.stateRef), mutated);
      try {
        const result = await rawEvent(f, attemptId, event, info.reservation);
        assert.ok(result.error, `${label} must be refused: ${JSON.stringify(result)}`);
        assert.match(result.error.message || '', expected, label);
        assert.deepEqual(f.bytes(f.stateRef), mutated, label);
        assert.deepEqual(f.retained(), originalRetained, label);
        assert.deepEqual(f.listing(), originalListing, label);
      } catch (error) {
        failures.push(label + ': ' + error.message);
      } finally {
        cleanup();
      }
    }

    const extraRows = [
      ['stale reservation', () => rawEvent(f, attemptId, event, 'f'.repeat(64)),
        /Only the original fresh reservation may launch once|Stale/],
      ['missing reservation', () => rawEvent(f, attemptId, event),
        /Only the original fresh reservation may launch once/],
      ['foreign attempt identity', () => rawEvent(f, 'f'.repeat(64), event, info.reservation),
        /No matching native reservation/],
      ['foreign role', () => rawEvent(f, attemptId,
        {...event, role: c.role === 'implementer' ? 'tester' : 'implementer'}, info.reservation),
        /Native call, role or dispatch index differs|differs from bound owner/],
      ['start without admission', () => rawEvent(f, attemptId,
        {tool_call_id: callId, index: 0, role: c.role, status: 'started',
          child_id: c.child, session_file: sessionFile}),
        /Uncorrelated callback|inspect the original admission/],
    ];
    for (const [label, call, expected] of extraRows) await refuse(label, call, expected);

    // Control: the exact admission succeeds; later conflicting or malformed starts stay refused.
    const control = await rawEvent(f, attemptId, event, info.reservation);
    assert.equal(control.error, undefined, JSON.stringify(control.error));
    const admittedRef = f.lifecycle(c.boundary, 'admitted');
    assert.equal(control.result.pointer.ref, admittedRef);
    assert.equal(control.result.pointer.sha256, hash(f.bytes(admittedRef)));
    assert.deepEqual(f.bytes(f.stateRef), originalState, 'admission does not rewrite business state');
    const controlRetained = f.retained(), controlListing = f.listing();
    assert.deepEqual(Object.keys(controlRetained).filter(n => !(n in originalRetained)),
      ['core-lifecycle-' + c.boundary.sha256 + '-admitted.json']);
    const conflict = await rawEvent(f, attemptId, {...event, tool_call_id: 'other-call'}, info.reservation);
    assert.ok(conflict.error, 'a conflicting admission must be refused');
    assert.match(conflict.error.message, /Only the original fresh reservation|Retained evidence differs|differs/i);
    const foreignStart = await rawEvent(f, attemptId, {tool_call_id: callId, index: 0, role: c.role,
      status: 'started', child_id: c.child, session_file: path.join(f.sessions, 'missing.jsonl')});
    assert.ok(foreignStart.error, 'a foreign child session must be refused');
    assert.deepEqual([f.bytes(f.stateRef), f.retained(), f.listing()],
      [originalState, controlRetained, controlListing]);
    assert.deepEqual(failures, [], failures.join('\n'));
  });
});

for (const [kind, name] of [['IMPLEMENTATION', 's_correction_armed_implementation'],
  ['CODE_REVIEW', 's_correction_armed_code_review']]) {
  test('s_native_correction: pending-correction parent cleanup refuses every substituted ' + kind + ' marker and keeps its bytes', async t => {
    await withRawHost(t, kind, name, async f => {
      const ctx = await startedRawCorrection(f);
      const {c, genuine, event, attemptId, childFile} = ctx;
      const genuineBytes = f.bytes(f.markerRef);
      const knowledge = f.knowledge();
      const variants = {
        attempt_id: {attempt_id: 'e'.repeat(64)},
        'owner legacy field': {owner: 'e'.repeat(64)},
        workflow_id: {workflow_id: 'wf-foreign'},
        call_id: {call_id: 'foreign-call'},
        id: {id: 'foreign-child'},
        session_sha256: {session_sha256: 'd'.repeat(64)},
        contract: {contract: 'knowledge-core-parent/v2'},
        state: {state: genuine.state === 'TESTING' ? 'PLANNING' : 'TESTING'},
        entry: {entry: 'e'.repeat(64)},
        'entry null': {entry: null},
        'claim of the original parent': {claim: knowledge.dispatch_claim},
        'claim cleared': {claim: null},
        'boundary of the original parent': {boundary: originalOf(knowledge)},
        'extra field': {extra: 1},
      };
      for (const role of ['implementer', 'code_reviewer', 'tester', 'planner'])
        if (role !== c.role) variants['role ' + role] = {role};
      const state = f.stateBytes(), retained = f.retained(), listing = f.authorityListing();
      const terminalRef = f.lifecycle(c.boundary, 'terminal');
      for (const [label, change] of Object.entries(variants)) {
        const value = {...genuine, ...change};
        fs.writeFileSync(f.abs(f.markerRef), JSON.stringify(value) + '\n');
        const bytes = f.bytes(f.markerRef);
        assert.notDeepEqual(bytes, genuineBytes, label);
        const result = await rawEvent(f, attemptId, event('completed',
          {child_id: c.child, session_file: childFile}));
        assert.ok(result.error, `${label} must be refused: ${JSON.stringify(result)}`);
        assert.match(result.error.message, /Retained parent differs from this invocation/, label);
        assert.deepEqual(f.bytes(f.markerRef), bytes, label);
        assert.deepEqual([f.stateBytes(), f.retained(), f.authorityListing()],
          [state, retained, listing], label);
        assert.equal(f.exists(terminalRef), false, label);
        assert.equal(f.exists(f.markerRef), true, label);
      }
      // Control: the genuine marker completes the terminal callback and is removed.
      fs.writeFileSync(f.abs(f.markerRef), genuineBytes);
      await completeRawTerminal(f, ctx);
    });
  });

  test('s_native_correction: a ' + kind + ' marker substituted before the child terminal survives that callback unchanged', async t => {
    await withRawHost(t, kind, name, async f => {
      const ctx = await startedRawCorrection(f);
      const {c, genuine, event, attemptId, childFile} = ctx;
      const genuineBytes = f.bytes(f.markerRef);
      const knowledge = f.knowledge();
      fs.writeFileSync(f.abs(f.markerRef),
        JSON.stringify({...genuine, claim: knowledge.dispatch_claim}) + '\n');
      const substituted = f.bytes(f.markerRef);
      assert.notDeepEqual(substituted, genuineBytes);
      const state = f.stateBytes(), retained = f.retained(), listing = f.authorityListing();
      const terminalRef = f.lifecycle(c.boundary, 'terminal');
      const result = await rawEvent(f, attemptId, event('completed',
        {child_id: c.child, session_file: childFile}));
      assert.ok(result.error, `substituted marker must refuse the terminal callback: ${JSON.stringify(result)}`);
      assert.match(result.error.message, /Retained parent differs from this invocation/);
      assert.deepEqual(f.bytes(f.markerRef), substituted,
        'substituted marker bytes must survive the refused callback unchanged');
      assert.deepEqual([f.stateBytes(), f.retained(), f.authorityListing()], [state, retained, listing]);
      assert.equal(f.exists(terminalRef), false,
        'whole-callback refusal writes no terminal record');
      assert.equal(f.exists(f.markerRef), true);
      // Restore the genuine marker: the correct path publishes terminal and removes the marker.
      fs.writeFileSync(f.abs(f.markerRef), genuineBytes);
      await completeRawTerminal(f, ctx);
    });
  });
}

test('s_native_correction: a tester correction refuses cleanup of every marker, including a fabricated matching one', async t => {
  await withRawHost(t, 'pre', 's_correction_armed_pre_implement_testing', async f => {
    const c = f.capture;
    const info = await rawClaim(f.host, f);
    const boundary = info.boundary, attemptId = boundary.attempt_id, callId = c.child;
    const childBoundary = f.json(c.boundary.ref);
    const childFile = f.session(c.child, c.transcript);
    const event = (status, extra = {}) => ({tool_call_id: callId, index: 0, role: c.role, status, ...extra});
    assert.equal((await rawEvent(f, attemptId, event('admitted'), info.reservation)).error, undefined);
    assert.equal((await rawEvent(f, attemptId, event('started',
      {child_id: c.child, session_file: childFile}))).error, undefined);
    assert.equal(c.role, 'tester');
    assert.equal(f.exists(f.markerRef), false, 'a tester correction never creates a parent marker');
    const knowledge = f.knowledge();
    const claim = knowledge.correction_claim;
    const fabricated = {contract: 'knowledge-core-parent/v1', workflow_id: f.workflow,
      attempt_id: childBoundary.attempt_id, state: childBoundary.state, role: 'tester',
      entry: entryOf(f.state()), claim, boundary: c.boundary, id: c.child,
      session_sha256: digestOf(childFile), call_id: callId};
    const state = f.stateBytes(), retained = f.retained(), listing = f.authorityListing();
    for (const [label, value] of Object.entries({tester: fabricated,
      implementer: {...fabricated, role: 'implementer'},
      'code reviewer': {...fabricated, role: 'code_reviewer'},
      'original parent claim': {...fabricated, claim: knowledge.dispatch_claim}})) {
      fs.writeFileSync(f.abs(f.markerRef), JSON.stringify(value) + '\n');
      const bytes = f.bytes(f.markerRef);
      const result = await rawEvent(f, attemptId, event('completed',
        {child_id: c.child, session_file: childFile}));
      assert.ok(result.error, `${label} marker cleanup must be refused: ${JSON.stringify(result)}`);
      assert.match(result.error.message, /Claimed role cannot hold a parent marker/, label);
      assert.deepEqual(f.bytes(f.markerRef), bytes, label);
      assert.deepEqual([f.stateBytes(), f.retained(), f.authorityListing()],
        [state, retained, listing], label);
      assert.equal(f.exists(f.lifecycle(c.boundary, 'terminal')), false, label);
    }
  });
});

test('s_native_correction: isolated, repinned child identities refuse inherited slot, intent and parent lifecycle drift', async t => {
  await withRawHost(t, 'IMPLEMENTATION', 's_correction_armed_implementation', async f => {
    const c = f.capture;
    const info = await rawClaim(f.host, f);
    const boundary = info.boundary, attemptId = boundary.attempt_id;
    const event = {tool_call_id: c.child, index: 0, role: c.role, status: 'admitted'};
    const childBoundary = f.json(c.boundary.ref);
    assert.ok(childBoundary.slot_id && childBoundary.intent_digest &&
      childBoundary.parent_lifecycle?.status === 'completed');
    const retained = f.retained();

    function repinChild(mutate) {
      const current = f.knowledge();
      const oldClaim = current.correction_claim;
      const attemptPtr = current.attempts[attemptId];
      const saved = {state: f.stateBytes(), boundary: f.bytes(c.boundary.ref),
        claim: f.bytes(oldClaim.ref), attempt: f.bytes(attemptPtr.ref), listing: f.listing()};
      const child = f.json(c.boundary.ref);
      mutate(child);
      const boundaryBytes = canonical(child);
      const newBoundary = {ref: c.boundary.ref, sha256: hash(boundaryBytes)};
      fs.writeFileSync(f.abs(c.boundary.ref), boundaryBytes);
      const claimValue = {...f.json(oldClaim.ref), boundary: newBoundary,
        intent_digest: child.intent_digest};
      const claimBytes = canonical(claimValue);
      fs.writeFileSync(f.abs(oldClaim.ref), claimBytes);
      const newClaim = {ref: oldClaim.ref, sha256: hash(claimBytes)};
      const attempt = f.json(attemptPtr.ref);
      attempt.boundary = newBoundary;
      attempt.claim = newClaim;
      const attemptBytes = canonical(attempt);
      fs.writeFileSync(f.abs(attemptPtr.ref), attemptBytes);
      const state = f.state();
      const k = state.execution.project_knowledge;
      k.correction_boundary = newBoundary;
      k.correction_claim = newClaim;
      k.attempts[attemptId] = {ref: attemptPtr.ref, sha256: hash(attemptBytes)};
      for (const rows of Object.values(k.correction_lineage))
        for (const row of rows) if (row.resolution === null) row.boundary = newBoundary;
      fs.writeFileSync(f.abs(f.stateRef), canonical(state));
      return {boundary: newBoundary, claim: newClaim, restore: () => {
        fs.writeFileSync(f.abs(c.boundary.ref), saved.boundary);
        fs.writeFileSync(f.abs(oldClaim.ref), saved.claim);
        fs.writeFileSync(f.abs(attemptPtr.ref), saved.attempt);
        fs.writeFileSync(f.abs(f.stateRef), saved.state);
        for (const name of f.listing()) if (!saved.listing.includes(name))
          fs.rmSync(f.abs(f.evidenceRef + name));
      }};
    }

    // Control: a byte-identical child, fully repinned, is accepted.
    const control = repinChild(child => { child.__neutral = undefined; });
    try {
      const bytes = f.stateBytes();
      const accepted = await rawEvent(f, attemptId, event, info.reservation);
      assert.equal(accepted.error, undefined,
        'the repinning itself must be valid: ' + JSON.stringify(accepted.error));
      assert.deepEqual(f.stateBytes(), bytes);
    } finally {
      control.restore();
    }
    assert.deepEqual(f.retained(), retained);

    const parentChain = childBoundary.parent_lifecycle;
    const failures = [];
    for (const [label, mutate, expected] of [
      ['inherited slot differs', child => { child.slot_id = 'foreign-' + child.slot_id; },
        /Correction child differs from its parent slot, role, state or intent|Native correction differs from completed parent or charged lineage/],
      ['inherited slot missing', child => { delete child.slot_id; },
        /Correction child differs from its parent or charged index|Correction child differs from its parent slot|Native correction differs from completed parent or charged lineage/],
      ['intent digest differs', child => { child.intent_digest = 'a'.repeat(64); },
        /Correction child differs from its parent slot, role, state or intent|Native correction differs from completed parent or charged lineage/],
      ['intent digest missing', child => { delete child.intent_digest; },
        /intent_digest|Correction child differs|Native correction differs from completed parent or charged lineage/],
      ['completed parent lifecycle: status rewritten', child => {
        child.parent_lifecycle = {...parentChain, status: 'started'}; },
        /Correction child differs|parent lifecycle|Correction lineage|Native correction differs from completed parent or charged lineage/],
      ['completed parent lifecycle: missing', child => { delete child.parent_lifecycle; },
        /Correction child differs|parent lifecycle|Correction lineage|Native correction differs from completed parent or charged lineage/],
    ]) {
      const repinned = repinChild(mutate);
      try {
        const mutated = f.stateBytes(), listing = f.listing();
        const result = await rawEvent(f, attemptId, event, info.reservation);
        assert.ok(result.error, `${label} must be refused: ${JSON.stringify(result)}`);
        assert.match(result.error.message || '', expected, label);
        assert.deepEqual([f.stateBytes(), f.listing()], [mutated, listing], label);
      } catch (error) {
        failures.push(label + ': ' + error.message);
      } finally {
        repinned.restore();
      }
      assert.deepEqual(f.retained(), retained, label);
    }
    assert.deepEqual(failures, [], failures.join('\n'));
  });
});
