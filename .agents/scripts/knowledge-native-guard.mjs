/** Native knowledge guard for explicitly enrolled OMP pilots.
 * Reuses advisor session binding and task lifecycle IDs, not transcript scanning.
 * One serialized mutation/review boundary; no claim of provider or sandbox proof.
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { findBoundLedger, loadWorkflowRuntime, nativeDispatchId } from './advisor-reconciliation-core.mjs';
import { sessionIdentity, selectionHead } from './advisor-session.mjs';
import { advisorEnrollmentIssues } from './advisor-reconciliation-enforcement.mjs';

const MUTATING = new Set(['implementer', 'tester', 'worker']);
const REVIEWER = 'code_reviewer';
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const fail = reason => ({ block: true, reason: 'Knowledge native pilot: ' + reason });
const canonicalRef = id => '.agents/orchestration/runtime/' + id + '-evidence/knowledge-native.json';

function safeFile(root, ref, missing = false) {
  if (typeof ref !== 'string' || ref.includes('\\') || ref.split('/').some(p => !p || p === '.' || p === '..') || path.isAbsolute(ref))
    throw new Error('unsafe evidence path');
  let current = fs.realpathSync(root);
  const parts = ref.split('/');
  for (let i = 0; i < parts.length; i++) {
    current = path.join(current, parts[i]);
    let st;
    try { st = fs.lstatSync(current); }
    catch (e) { if (missing && i === parts.length - 1 && e.code === 'ENOENT') return current; throw e; }
    if (st.isSymbolicLink() || (i < parts.length - 1 ? !st.isDirectory() : !st.isFile()))
      throw new Error('unsafe evidence entry');
  }
  return current;
}
function store(root, ref, value, expected = null) {
  const file = safeFile(root, ref, true);
  const bytes = Buffer.from(JSON.stringify(value) + '\n');
  // The caller owns the original raw digest. Never overwrite an intervening
  // journal update, including a lifecycle event from another process.
  const lock = safeFile(root, ref + '.lock', true);
  const fd = fs.openSync(lock, 'wx', 0o600);
  const tmp = file + '.tmp-' + crypto.randomBytes(8).toString('hex');
  try {
    const current = fs.existsSync(file) ? hash(fs.readFileSync(safeFile(root, ref))) : null;
    if (current !== expected) throw new Error('stale native journal; reload before recovery');
    if (expected === null) {
      const out = fs.openSync(file, 'wx', 0o600);
      try { fs.writeFileSync(out, bytes); fs.fsyncSync(out); }
      finally { fs.closeSync(out); }
    } else {
      const out = fs.openSync(tmp, 'wx', 0o600);
      try { fs.writeFileSync(out, bytes); fs.fsyncSync(out); }
      finally { fs.closeSync(out); }
      if (hash(fs.readFileSync(safeFile(root, ref))) !== expected)
        throw new Error('stale native journal before replace');
      fs.renameSync(tmp, file);
    }
  } finally {
    if (fs.existsSync(tmp)) fs.unlinkSync(tmp);
    fs.closeSync(fd);
    fs.unlinkSync(lock);
  }
  return { ref, sha256: hash(bytes) };
}
export function nativeEnrollment(runtime) {
  const k = runtime.execution?.project_knowledge || {};
  if (runtime.workflow_definition_version !== 6) {
    if (Object.hasOwn(k, 'native_adoption_ref')) throw new Error('separate native adoption requires definition 6');
    return Object.hasOwn(k, 'native_guard') ? 'legacy-native' : 'manual';
  }
  if (!Object.hasOwn(k, 'native_guard') && !Object.hasOwn(k, 'native_adoption_ref')) return 'manual';
  const adoption = 'workflow-definition:6/default-knowledge-v2';
  const id = runtime.workflow_id;
  const advisor = runtime.execution?.advisor_reconciliation || {};
  const approval = runtime.approval || {};
  const validRef = ref => typeof ref === 'string' && ref.trim() === ref && ref.length > 0 && ref !== adoption && ref !== 'candidate-only';
  if (!['wf_feature_development','wf_bug_resolving','wf_quick_update'].includes(runtime.workflow_name) ||
      k.mode !== 'knowledge-v2' || k.adoption_ref !== adoption ||
      typeof id !== 'string' || !/^[A-Za-z0-9_-]{1,80}$/.test(id) || k.native_guard !== canonicalRef(id) ||
      !validRef(k.native_adoption_ref) || !validRef(advisor.approval_ref) ||
      k.native_adoption_ref === advisor.approval_ref ||
      k.native_adoption_ref !== approval.knowledge_native_approval_ref ||
      advisor.approval_ref !== approval.advisor_checkpoint_approval_ref ||
      advisor.mode !== 'checkpoint' || advisor.ledger_ref !== '.agents/orchestration/runtime/' + id + '-evidence/advisor-concerns.json' ||
      k.outstanding_boundary || k.expected_review || k.dispatch_claim || k.boundary_history?.length || k.results?.length || k.review || k.completion)
    throw new Error('independent native and advisor checkpoint approvals required; no core takeover');
  return 'staged-native';
}

function rejectStagedNative(runtime, root = null) {
  if(root && advisorEnrollmentIssues(root,runtime).length) throw new Error('advisor completion enrollment unverified');
  if (nativeEnrollment(runtime) === 'staged-native')
    throw new Error('native v6 execution is staged pending activation prerequisites');
}

function readJournal(root, id, runtime) {
  rejectStagedNative(runtime);
  const ref = canonicalRef(id);
  const file = safeFile(root, ref, true);
  const configured = runtime.execution?.project_knowledge?.native_guard;
  if (!configured && !fs.existsSync(file)) return null;
  if (configured !== ref || runtime.execution?.project_knowledge?.mode !== 'knowledge-v2-pilot')
    throw new Error('native enrollment removed or invalid');
  const raw = fs.readFileSync(file);
  const data = JSON.parse(raw.toString('utf8'));
  if (data.contract !== 'knowledge-native/v1' || data.workflow_id !== id || !Array.isArray(data.entries))
    throw new Error('invalid native journal');
  return { ref, data, sha256: hash(raw) };
}
function python(root, id, phase, extra = []) {
  // Python is a harness prerequisite. No shell and no user-controlled executable.
  const args = ['.agents/scripts/knowledge_runtime.py', '--root', '.', '--state',
    '.agents/orchestration/runtime/' + id + '.json', '--phase', phase, ...extra];
  let result = spawnSync('python', args, { cwd: root, encoding: 'utf8', timeout: 45000, maxBuffer: 8 * 1024 * 1024, windowsHide: true });
  if (result.error?.code === 'ENOENT' && process.platform !== 'win32')
    result = spawnSync('python3', args, { cwd: root, encoding: 'utf8', timeout: 45000, maxBuffer: 8 * 1024 * 1024 });
  if (result.error || result.status !== 0) throw new Error('checkpoint ' + phase + ' refused: ' + (result.stdout || result.error?.message || '').slice(0, 800));
  const value = JSON.parse(result.stdout);
  const outcomes = ['verify','native-enrollment-check'].includes(phase) ? ['verified'] : phase === 'preflight' ? ['ready', 'not_enabled'] : ['passed', 'enabled_no_capture_required', 'not_enabled'];
  if (!outcomes.includes(value.outcome) || !Array.isArray(value.findings) || value.findings.length)
    throw new Error('unexpected checkpoint outcome');
  return value;
}

export function createKnowledgeGuard(pi, run = python) {
  const armed = new Map(), calls = new Map();
  // Existing advisor checkpoint binding is independently opted into; do not
  // enable or change advisor policy from this tool.
  if (typeof pi.registerTool === 'function' && pi.zod) pi.registerTool({
    name: 'knowledge_dispatch_arm', label: 'Arm knowledge dispatch',
    description: 'For a bound OMP native knowledge pilot only: arm one next serialized task with its approved logical dispatch ID and role. Initialize the journal on first call (after explicit enrollment). Does not authorize the task.',
    loadMode: 'essential', approval: 'exec',
    parameters: pi.zod.object({ workflow_id: pi.zod.string().regex(/^[A-Za-z0-9_-]{1,80}$/),
      dispatch_id: pi.zod.string().regex(/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/),
      role: pi.zod.string().regex(/^(implementer|tester|worker|code_reviewer)$/) }),
    async execute(_id, params, signal, _update, ctx) {
      try {
        if (signal?.aborted || ctx?.agent?.kind !== 'main' || !ctx.cwd) throw new Error('main session required');
        if (!params || typeof params.dispatch_id !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/.test(params.dispatch_id) ||
            !['implementer','tester','worker','code_reviewer'].includes(params.role)) throw new Error('invalid dispatch identity or role');
        const session = ctx.sessionManager?.getSessionFile?.();
        const ledger = findBoundLedger(ctx.cwd, session, { active:true });
        if (!ledger || ledger.workflow_id !== params.workflow_id) throw new Error('bind the existing advisor checkpoint session first');
        const runtime = loadWorkflowRuntime(ctx.cwd, ledger.workflow_id);
        rejectStagedNative(runtime);
        const k = runtime.execution?.project_knowledge;
        if (runtime.status !== 'running' || runtime.execution?.advisor_reconciliation?.mode !== 'checkpoint' ||
            k?.mode !== 'knowledge-v2-pilot' || k.native_guard !== canonicalRef(ledger.workflow_id))
          throw new Error('explicit native pilot and independent advisor checkpoint enrollment required');
        // Refuse stale live v5/native execution before creating any journal.
        run(ctx.cwd, ledger.workflow_id, 'native-enrollment-check');
        const ref = canonicalRef(ledger.workflow_id);
        if (!fs.existsSync(safeFile(ctx.cwd, ref, true))) {
          if (k.results?.length || k.review || k.completion) throw new Error('cannot enroll after dispatch results');
          store(ctx.cwd, ref, { contract: 'knowledge-native/v1', workflow_id: ledger.workflow_id, entries: [] });
        }
        run(ctx.cwd, ledger.workflow_id, 'verify');
        const journal = readJournal(ctx.cwd, ledger.workflow_id, runtime);
        if (journal.data.entries.some(e => e.dispatch_id === params.dispatch_id)) throw new Error('dispatch ID already used');
        // Pin the state and intent at arm. A subsequent revision/role change
        // requires a new arm; no silent transfer to another workspace.
        if (armed.has(session)) throw new Error('previous native arm still pending');
        armed.set(session, { ...params, root: fs.realpathSync(ctx.cwd),
          state: runtime.current_state, intent_digest: k.intent?.sha256 });
        return { content: [{ type: 'text', text: JSON.stringify({ status: 'armed', dispatch_id: params.dispatch_id }) }] };
      } catch (error) { return { isError: true, content: [{ type: 'text', text: error.message }] }; }
    }
  });

  function before(event, ctx, ledger, runtime) {
    try {
      rejectStagedNative(runtime, ctx.cwd);
      const configured = runtime.execution?.project_knowledge?.native_guard;
      if (!configured && !fs.existsSync(path.join(ctx.cwd, canonicalRef(ledger.workflow_id)))) {
        const known = unbound({toolName:'task'}, ctx);
        return known || undefined;
      }
      if (runtime.execution?.advisor_reconciliation?.mode !== 'checkpoint') return fail('native session inventory unavailable');
      const j = readJournal(ctx.cwd, ledger.workflow_id, runtime);
      if (!j) return fail('native journal unavailable');
      if (ctx.agent.kind !== 'main') return fail('nested task dispatch is not certified in the serialized native pilot');
      const items = Array.isArray(event.input?.tasks) ? event.input.tasks : [event.input];
      if (!items.length || items.some(item => typeof item?.agent !== 'string')) return fail('unknown task shape');
      const relevant = items.filter(item => MUTATING.has(item.agent) || item.agent === REVIEWER);
      if (!relevant.length) {
        run(ctx.cwd, ledger.workflow_id, 'verify');
        return undefined;
      }
      if (items.length !== 1) return fail('parallel/mixed mutation or review task is not certified');
      const session = ctx.sessionManager?.getSessionFile?.();
      const arm = armed.get(session);
      const owner = findBoundLedger(ctx.cwd, session, { active:true });
      if (!owner || owner.workflow_id !== ledger.workflow_id) return fail('native main session binding changed');
      const role = items[0].agent;
      const allowed = { PREPARE_CODEBASE: 'implementer', IMPLEMENTATION: 'implementer', REMEDIATION: 'implementer', PRE_IMPLEMENT_TESTING: 'tester', TESTING: 'tester', CODE_REVIEW: 'code_reviewer' };
      if (allowed[runtime.current_state] !== role) return fail('role does not own current workflow stage');
      if (!arm || arm.workflow_id !== ledger.workflow_id || arm.role !== role ||
          arm.root !== fs.realpathSync(ctx.cwd) || arm.state !== runtime.current_state ||
          arm.intent_digest !== runtime.execution.project_knowledge.intent?.sha256)
        return fail('arm the exact next dispatch under the current state and intent');
      if (j.data.entries.some(e => e.dispatch_id === arm.dispatch_id)) return fail('dispatch ID already used');
      const nativeId = nativeDispatchId(ledger.workflow_id, event.toolCallId, 0, role);
      const prompt = items[0].task;
      if (typeof prompt !== 'string' || !prompt.trim()) return fail('native task prompt unavailable');
      const phase = role === REVIEWER ? 'review' : 'result';
      const value = run(ctx.cwd, ledger.workflow_id, phase === 'review' ? 'review' : 'preflight',
        phase === 'result' ? ['--capture-boundary'] : []);
      const prefix = j.ref.replace(/knowledge-native\.json$/, 'native-' + nativeId + '-');
      const pointer = store(ctx.cwd, prefix + (phase === 'review' ? 'review.json' : 'baseline.json'),
        phase === 'review' ? value : value.boundary_baseline);
      const entry = { dispatch_id: arm.dispatch_id, native_id: nativeId, role, phase,
        intent_digest: runtime.execution.project_knowledge.intent.sha256, state: runtime.current_state,
        baseline: phase === 'result' ? pointer : null, readiness: phase === 'review' ? pointer : null,
        status: 'expected', prompt_sha256: hash(Buffer.from(prompt, 'utf8')) };
      j.data.entries.push(entry);
      store(ctx.cwd, j.ref, j.data, j.sha256);
      armed.delete(session);
      calls.set(event.toolCallId, { root: fs.realpathSync(ctx.cwd), id: ledger.workflow_id, nativeId, role, session });
      return undefined;
    } catch (error) { return fail(error.message); }
  }
  function lifecycle(event) {
    const call = calls.get(event.parentToolCallId);
    if (!call) return;
    try {
      if (event.index !== 0 || event.agent !== call.role || typeof event.id !== 'string' || !event.id.trim() || !['started','completed','failed','aborted'].includes(event.status))
        throw new Error('native child identity mismatch');
      // While the advisor checkpoint is actively bound, its persisted inventory remains the
      // independent corroborating evidence (a callback alone is insufficient). After detach or
      // without an active ledger, native admission owns its lifecycle via the proof below.
      const owner = findBoundLedger(call.root, call.session, { active:true });
      if (owner) {
        if (owner.workflow_id !== call.id ||
            nativeDispatchId(call.id, event.parentToolCallId, event.index, event.agent) !== call.nativeId ||
            !owner.inventory.expected_dispatch_ids?.includes(call.nativeId) ||
            owner.inventory.native_gaps?.some(gap => typeof gap === 'string' && gap.includes(call.nativeId)))
          throw new Error('native lifecycle inventory unavailable or conflicted');
        const matches = owner.inventory.sessions.filter(child => child.kind === 'sub' &&
          (child.dispatch_ids || [child.dispatch_id]).includes(call.nativeId));
        if (matches.length !== 1 || matches[0].agent_id !== event.id || matches[0].role !== call.role ||
            matches[0].lifecycle_status !== event.status || typeof event.sessionFile !== 'string' ||
            !path.isAbsolute(event.sessionFile) ||
            fs.realpathSync(path.dirname(event.sessionFile)) !== fs.realpathSync(matches[0].source_root || owner.inventory.sessions_root) ||
            path.basename(event.sessionFile) !== matches[0].session_file)
          throw new Error('native lifecycle does not match persisted child session');
      }
      if(typeof event.sessionFile!=='string' || !path.isAbsolute(event.sessionFile) ||
          !fs.lstatSync(event.sessionFile).isFile()) throw Error('actual native session unavailable');
      const session_sha256=hash(fs.realpathSync(event.sessionFile));
      const prefix=canonicalRef(call.id).replace('knowledge-native.json','native-'+call.nativeId+'-');
      const startRef=prefix+'lifecycle-start.json';
      const phase=event.status==='started'?'start':'terminal';
      const proof={contract:'knowledge-native-lifecycle/v1',workflow_id:call.id,native_id:call.nativeId,
        call_id:event.parentToolCallId,role:call.role,child_id:event.id,session_sha256,status:event.status};
      // Inventory-corroborated lifecycle may report terminal without a delivered start.
      if(phase==='terminal' && (!owner || fs.existsSync(safeFile(call.root,startRef,true)))) {
        const start=JSON.parse(fs.readFileSync(safeFile(call.root,startRef),'utf8'));
        if(start.child_id!==event.id || start.session_sha256!==session_sha256 ||
            start.call_id!==event.parentToolCallId || start.role!==call.role) throw Error('native start identity differs');
      }
      const proofRef=prefix+'lifecycle-'+phase+'.json';
      if(fs.existsSync(safeFile(call.root,proofRef,true))) {
        const old=JSON.parse(fs.readFileSync(safeFile(call.root,proofRef),'utf8'));
        if(JSON.stringify(old)!==JSON.stringify(proof)) throw Error('native lifecycle conflict');
      } else store(call.root,proofRef,proof);
      const runtime = loadWorkflowRuntime(call.root, call.id);
      const j = readJournal(call.root, call.id, runtime);
      const entry = j.data.entries.find(e => e.native_id === call.nativeId);
      if (!entry) throw new Error('native boundary missing');
      if (['completed','failed','aborted'].includes(entry.status)) {
        if (entry.status !== event.status && event.status !== 'started') throw new Error('native terminal status conflict');
        call.terminal=true;
        return;
      }
      entry.status = event.status;
      store(call.root, j.ref, j.data, j.sha256);
      if (event.status !== 'started') call.terminal=true;
    } catch (error) { console.warn('knowledge-native lifecycle refused: ' + error.message); }
  }
  function terminal(ctx, ledger, runtime) {
    try {
      rejectStagedNative(runtime);
      if (!runtime.execution?.project_knowledge?.native_guard &&
          !fs.existsSync(path.join(ctx.cwd, canonicalRef(ledger.workflow_id)))) return undefined;
      if (runtime.status !== 'completed' && runtime.current_state !== 'COMPLETED') return undefined;
      readJournal(ctx.cwd, ledger.workflow_id, runtime);
      run(ctx.cwd, ledger.workflow_id, 'verify');
      return undefined;
    } catch (error) { return { decision: 'block', reason: 'Knowledge native completion: ' + error.message }; }
  }
  function uncertainJournals(ctx,known_workflows,{terminalOnly=false}={}) {
    const runtimeDir=path.join(ctx.cwd,'.agents/orchestration/runtime');
    if(!fs.existsSync(runtimeDir)) return undefined;
    for(const name of fs.readdirSync(runtimeDir).filter(n=>/^[A-Za-z0-9_-]+-evidence$/.test(n))) {
      const id=name.slice(0,-'-evidence'.length);
      if(known_workflows.includes(id) || !fs.existsSync(path.join(ctx.cwd,canonicalRef(id)))) continue;
      try {
        const runtime=loadWorkflowRuntime(ctx.cwd,id);
        if(terminalOnly && runtime.status!=='completed' && runtime.current_state!=='COMPLETED') continue;
        const journal=readJournal(ctx.cwd,id,runtime);
        if(!terminalOnly && (!['completed','cancelled','deferred'].includes(runtime.status) ||
            journal?.data.entries.some(e=>['expected','started'].includes(e.status))))
          return fail('retained native authority is unresolved; binding uncertainty cannot admit another writer');
        run(ctx.cwd,id,'verify');
      } catch { return fail('retained native authority cannot be independently verified'); }
    }
    return undefined;
  }
  function unbound(event, ctx, {uncertain=false,known_workflows=[]}={}) {
    // No owner is inferred from uncertainty. Known arms/calls and retained
    // journal authority still refuse mutation until their own proof is settled.
    const session = ctx?.sessionManager?.getSessionFile?.();
    if (event?.toolName === 'task' && session &&
        ((armed.has(session) && !known_workflows.includes(armed.get(session).workflow_id)) ||
          [...calls.values()].some(call => call.session === session && !call.terminal && !known_workflows.includes(call.id))))
      return fail('armed or outstanding native session lost its workflow binding');
    if(event?.toolName==='task' && session && ctx.cwd) {
      let nativeKnown=false;
      try {
        const head=selectionHead(ctx.cwd,sessionIdentity(ctx.cwd,session).session_sha256);
        if(head) {
          const id=head.value.workflow_id;
          nativeKnown=!known_workflows.includes(id) && fs.existsSync(path.join(ctx.cwd,canonicalRef(id)));
          if(nativeKnown) {
            const runtime=loadWorkflowRuntime(ctx.cwd,id),journal=readJournal(ctx.cwd,id,runtime);
            if(!['completed','cancelled','deferred'].includes(runtime.status) ||
                journal?.data.entries.some(e=>['expected','started'].includes(e.status)))
              return fail('retained native workflow requires its exact active binding');
            run(ctx.cwd,id,'verify');
          }
        }
      } catch { if(nativeKnown || armed.has(session)) return fail('retained native session selection unavailable'); }
    }
    if(uncertain && ctx?.cwd && event?.toolName==='task') {
      const items=Array.isArray(event.input?.tasks)?event.input.tasks:[event.input];
      const mutation=items.some(item=>!item?.agent || MUTATING.has(item.agent)||item.agent===REVIEWER);
      if(mutation) return uncertainJournals(ctx,known_workflows);
    }
    return undefined;
  }
  function terminalUnbound(ctx,{uncertain=false,known_workflows=[]}={}) {
    const session=ctx?.sessionManager?.getSessionFile?.();
    const ids=new Set([...calls.values()].filter(c=>c.session===session).map(c=>c.id));
    if(armed.has(session)) ids.add(armed.get(session).workflow_id);
    try {
      const head=selectionHead(ctx.cwd,sessionIdentity(ctx.cwd,session).session_sha256);
      if(head && fs.existsSync(path.join(ctx.cwd,canonicalRef(head.value.workflow_id)))) ids.add(head.value.workflow_id);
    } catch { if(ids.size) return {decision:'block',reason:'Knowledge native completion: retained selection unavailable'}; }
    for(const id of ids) {
      try {
        const runtime=loadWorkflowRuntime(ctx.cwd,id);
        if(runtime.status==='completed' || runtime.current_state==='COMPLETED') {
          readJournal(ctx.cwd,id,runtime); run(ctx.cwd,id,'verify');
        }
      } catch { return {decision:'block',reason:'Knowledge native completion: retained authority unavailable'}; }
    }
    if(uncertain) {
      const verdict=uncertainJournals(ctx,[...new Set([...known_workflows,...ids])],{terminalOnly:true});
      if(verdict) return {decision:'block',reason:verdict.reason};
    }
    return undefined;
  }
  return { before, lifecycle, terminal, terminalUnbound, unbound };
}
