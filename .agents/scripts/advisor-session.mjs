/** Session selection is an overlay, never workflow ownership or release authority. */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawnSync } from 'node:child_process';

export const digest = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const SHA = /^[a-f0-9]{64}$/;
const ID = /^[A-Za-z0-9_-]{1,80}$/;
const ROOT = '.agents/orchestration/runtime/.advisor-sessions';
const pending = new Map();
/** Single physical-path identity policy for session selection, inventory, binding and lifecycle
 * consumers. The native canonicalizer resolves case aliases and 8.3 short names (matching the core
 * guard's session digest), so equivalent Windows spellings share one namespace. Stored digests stay
 * replayable from their retained strings; nothing re-reads the filesystem to verify them. */
export const physical = value => fs.realpathSync.native(value);
export function canonical(value) {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (value && typeof value === 'object') return '{' + Object.keys(value).sort().map(k => JSON.stringify(k) + ':' + canonical(value[k])).join(',') + '}';
  return JSON.stringify(value);
}
export function sessionIdentity(root, sessionFile) {
  const workspace = physical(root), session = physical(sessionFile);
  if (!path.isAbsolute(sessionFile) || !fs.lstatSync(sessionFile).isFile() || !fs.statSync(session).isFile()) throw Error('actual_regular_session_required');
  return { workspace, workspace_sha256: digest(workspace), session_sha256: digest(session) };
}
function directory(root, parts, create = false) {
  let at = physical(root);
  for (const part of parts) {
    if (!part || part === '.' || part === '..' || /[\\/]/.test(part)) throw Error('unsafe_session_store');
    at = path.join(at, part);
    if (create && !fs.existsSync(at)) { try { fs.mkdirSync(at); } catch (e) { if (e.code !== 'EEXIST') throw e; } }
    const st = fs.lstatSync(at);
    if (st.isSymbolicLink() || !st.isDirectory()) throw Error('unsafe_session_store');
  }
  return at;
}
function workspaceDir(root, create = false) {
  const base = physical(root);
  return directory(base, [...ROOT.split('/'), digest(base)], create);
}
function sessionDir(root, session, create = false) {
  if (!SHA.test(session)) throw Error('canonical_session_digest_required');
  return directory(root, [...ROOT.split('/'), digest(physical(root)), session], create);
}
function read(file) {
  const st = fs.lstatSync(file);
  if (st.isSymbolicLink() || !st.isFile() || st.size > 8 * 1024 * 1024) throw Error('unsafe_session_record');
  const raw = fs.readFileSync(file);
  return { value: JSON.parse(raw), sha256: digest(raw) };
}
function syncDir(dir) {
  if (process.platform !== 'win32') { const fd = fs.openSync(dir, 'r'); try { fs.fsyncSync(fd); } finally { fs.closeSync(fd); } }
}
function immutable(dir, name, value) {
  const raw = Buffer.from(canonical(value) + '\n'), file = path.join(dir, name);
  const temp = path.join(dir, '.publish-' + crypto.randomUUID());
  const fd = fs.openSync(temp, 'wx', 0o600);
  try { fs.writeFileSync(fd, raw); fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
  try {
    try { fs.linkSync(temp, file); } catch (e) { if (e.code !== 'EEXIST') throw e; }
    syncDir(dir);
    if (read(file).sha256 !== digest(raw)) throw Error('session_publication_conflict');
  } finally { fs.unlinkSync(temp); }
  return { ref: file, sha256: digest(raw) };
}
export function selectionHead(root, session, publishedCore=null) {
  let dir;
  try { dir = sessionDir(root, session); } catch (e) { if (e.code === 'ENOENT') return null; throw e; }
  const names = fs.readdirSync(dir).filter(n => /^selection-[0-9]{12}\.json$/.test(n)).sort();
  let previous = null;
  for (const name of names) {
    const record = read(path.join(dir, name)), v = record.value;
    if (v.contract !== 'session-selection/v1' || v.workspace_sha256 !== digest(physical(root)) ||
        v.session_sha256 !== session || v.generation !== (previous?.value.generation ?? 0) + 1 ||
        v.prior_sha256 !== (previous?.sha256 ?? null) || !ID.test(v.workflow_id) ||
        !['bind','detach'].includes(v.action) || !Array.isArray(v.bindings) || !v.bindings.length ||
        name !== `selection-${String(v.generation).padStart(12,'0')}.json`)
      throw Error('invalid_session_selection_chain');
    if(publishedCore && v.action==='bind' && v.bindings.some(b=>b.side==='core' &&
        b.identity===bindingIdentity('core',v.workflow_id,session))) publishedCore.add(v.workflow_id);
    previous = record;
  }
  return previous;
}
function bindingIntents(root, session) {
  let dir;
  try { dir=sessionDir(root,session); } catch(e) { if(e.code==='ENOENT') return []; throw e; }
  const committed=new Set();
  for(const name of fs.readdirSync(dir).filter(n=>/^selection-[0-9]{12}\.json$/.test(n)))
    for(const id of read(path.join(dir,name)).value.binding_intents||[]) committed.add(id);
  return fs.readdirSync(dir).filter(n=>/^binding-intent-[a-f0-9]{64}\.json$/.test(n)).map(name=>{
    const value=read(path.join(dir,name)).value;
    if(value.contract!=='session-binding-intent/v1' || value.session_sha256!==session ||
        value.workspace_sha256!==digest(physical(root)) || !ID.test(value.workflow_id))
      throw Error('invalid_binding_intent');
    return {id:name,value};
  }).filter(item=>!committed.has(item.id));
}
export function checkBindingSelection(root, sessionFile, workflow, expected) {
  const identity=sessionIdentity(root,sessionFile);
  let sessions;
  try { sessions=fs.readdirSync(workspaceDir(root)); }
  catch(error) { if(error.code!=='ENOENT') throw error; sessions=[]; }
  for(const session of sessions.filter(n=>SHA.test(n) && n!==identity.session_sha256))
    if(bindingIntents(root,session).some(item=>item.value.workflow_id===workflow))
      throw Error('foreign_interrupted_binding_requires_original_recovery');
  if((selectionHead(root,identity.session_sha256)?.sha256??null)!==(expected??null)) throw Error('stale_session_selection');
  return identity;
}
export function reserveBinding(root, sessionFile, workflow, side, expected) {
  const identity=checkBindingSelection(root,sessionFile,workflow,expected);
  const dir=sessionDir(root,identity.session_sha256,true);
  const value={contract:'session-binding-intent/v1',...identity,workflow_id:workflow,side,prior_sha256:expected??null};
  const id='binding-intent-'+digest(canonical(value))+'.json';
  immutable(dir,id,value);
  return id;
}
export function unsettledSelection(root, session) { return bindingIntents(root,session).map(item=>item.value.workflow_id); }

export function associationSelected(root, session, workflow, identity) {
  const head = selectionHead(root, session);
  if (!head) return bindingIntents(root,session).length===0; // Legacy association must be proved by its caller.
  return head.value.workflow_id === workflow && head.value.action === 'bind' &&
    head.value.bindings.some(b => b.identity === identity);
}
export function selectionRequest(root, session, request) {
  if(!SHA.test(request??'')) throw Error('actual_request_digest_required');
  selectionHead(root,session); // Validate the chain before using a retained acknowledgment.
  let dir;
  try { dir=sessionDir(root,session); } catch(e) { if(e.code==='ENOENT') return null;throw e; }
  const ack=path.join(dir,'selection-request-'+request+'.json');
  if(fs.existsSync(ack)) {
    const value=read(ack).value;
    if(!Number.isSafeInteger(value.generation)||value.generation<1||!SHA.test(value.selection_sha256??''))
      throw Error('invalid_selection_acknowledgment');
    const event=read(path.join(dir,`selection-${String(value.generation).padStart(12,'0')}.json`));
    if(value.contract!=='session-selection-request/v1' || value.request_sha256!==request ||
        value.session_sha256!==session || event.sha256!==value.selection_sha256)
      throw Error('invalid_selection_acknowledgment');
    return event;
  }
  for(const name of fs.readdirSync(dir).filter(n=>/^selection-[0-9]{12}\.json$/.test(n))) {
    const event=read(path.join(dir,name));
    if(event.value.request_sha256===request) return event;
  }
  return null;
}
export function publishSelection(root, sessionFile, workflow, action, bindings, expected, { automatic = false, request_sha256 = null } = {}) {
  if (!ID.test(workflow) || !['bind','detach'].includes(action) || !bindings.length) throw Error('proven_session_association_required');
  const identity = sessionIdentity(root, sessionFile), dir = sessionDir(root, identity.session_sha256, true);
  const lock = path.join(dir, 'selection.lock'), fd = fs.openSync(lock, 'wx', 0o600);
  try {
    const head = selectionHead(root, identity.session_sha256);
    if ((head?.sha256 ?? null) !== (expected ?? null)) throw Error('stale_session_selection');
    const acknowledge=event=>{
      if(request_sha256) immutable(dir,'selection-request-'+request_sha256+'.json',{
        contract:'session-selection-request/v1',session_sha256:identity.session_sha256,
        request_sha256,generation:event.value.generation,selection_sha256:event.sha256});
      return {...event.value,sha256:event.sha256};
    };
    if (head?.value.workflow_id === workflow && head.value.action === action &&
        canonical(head.value.bindings) === canonical(bindings)) return acknowledge(head);
    if (action === 'bind' && head?.value.action === 'bind' && head.value.workflow_id !== workflow) throw Error('session_bound_to_other_workflow');
    if (automatic && head?.value.action === 'detach' && head.value.workflow_id === workflow) throw Error('explicit_reselect_required');
    const value = { contract: 'session-selection/v1', ...identity, workflow_id: workflow, action,
      generation: (head?.value.generation ?? 0) + 1, prior_sha256: head?.sha256 ?? null, request_sha256,
      bindings, binding_intents:action==='bind'?bindingIntents(root,identity.session_sha256)
        .filter(item=>item.value.workflow_id===workflow && item.value.prior_sha256===(head?.sha256??null)).map(item=>item.id):[],
      confirmation: action === 'detach' ? 'selection_only_owner_and_evidence_retained' : null };
    const p = immutable(dir, `selection-${String(value.generation).padStart(12,'0')}.json`, value);
    if (selectionHead(root, identity.session_sha256)?.sha256 !== p.sha256) throw Error('session_head_changed');
    return acknowledge({value,sha256:p.sha256});
  } finally { fs.closeSync(fd); fs.unlinkSync(lock); }
}
export function bindingIdentity(side, workflow, session) { return digest(canonical({ side, workflow, session })); }

/** Failures stay visible in process; no durability claim is made until publication. */
function saveWarning(root, value) {
  const dir=sessionDir(root,value.session_sha256,true);
  const filename='warning-'+digest(value.occurrence_id)+'.json';
  if(fs.existsSync(path.join(dir,filename))) {
    const old=read(path.join(dir,filename)).value;
    if(canonical({...old,observed_at:value.observed_at})!==canonical(value)) throw Error('warning_replay_conflict');
    return old;
  }
  immutable(dir,filename,value);
  return value;
}
export function retryWarnings(root) {
  const workspace=digest(physical(root));
  for(const [key,item] of pending) {
    if(item.value.workspace_sha256!==workspace) continue;
    try { saveWarning(root,item.value); pending.delete(key); } catch { /* Initial visible loss warning remains true. */ }
  }
}

export function recordWarning(root, sessionFile, fields) {
  let identity;
  try { identity = sessionIdentity(root, sessionFile); }
  catch { identity = { workspace: physical(root), workspace_sha256: digest(physical(root)), session_sha256: digest('unassigned') }; }
  const basis = { category: fields.category, reason: String(fields.reason || fields.category).slice(0,240),
    stage: fields.stage ?? 'unavailable', actor: fields.actor ?? { kind: 'unavailable', id: null },
    correlation: fields.correlation ?? { call_id: null }, evidence: fields.evidence ?? 'unavailable',
    ...(ID.test(fields.workflow_id ?? '') ? { workflow_id: fields.workflow_id } : {}),
    ...(SHA.test(fields.main_session_sha256??'')?{main_session_sha256:fields.main_session_sha256}:{}) };
  const occurrence = basis.correlation.call_id ? digest(canonical(basis)) : crypto.randomUUID();
  const key = identity.workspace_sha256 + '/' + identity.session_sha256 + '/' + occurrence;
  const old = pending.get(key);
  const value = old?.value ?? { contract: 'advisor-warning/v1', ...identity, ...basis,
    occurrence_id: occurrence, observed_at: new Date().toISOString() };
  pending.set(key, { value, persisted: false });
  try {
    const saved=saveWarning(root,value);
    pending.delete(key);
    return { ...saved, persistence: 'persisted' };
  } catch { return { ...value, persistence: 'not_persisted', loss_risk: 'reopen_durability_unavailable' }; }
}
function validSessionRecord(v,name,root) {
  if(v.workspace!==physical(root) || (v.workflow_id!==undefined && !ID.test(v.workflow_id))) return false;
  if(v.contract==='advisor-warning/v1') {
    if(!['D1','D2','D3','D4','D5','D5b'].includes(v.category) || typeof v.reason!=='string' ||
        !v.reason || v.reason.length>240 || typeof v.stage!=='string' || typeof v.observed_at!=='string' ||
        typeof v.occurrence_id!=='string' || !v.correlation || typeof v.correlation!=='object' ||
        !v.actor || !['main','sub','unavailable'].includes(v.actor.kind) ||
        name!=='warning-'+digest(v.occurrence_id)+'.json') return false;
    if(v.correlation.call_id!==null && typeof v.correlation.call_id!=='string') return false;
    if(v.evidence!=='unavailable' && (!v.evidence || typeof v.evidence!=='object' || Array.isArray(v.evidence))) return false;
    if(v.evidence?.problems!==undefined && (!Array.isArray(v.evidence.problems) ||
        v.evidence.problems.some(p=>typeof p!=='string'))) return false;
    if(v.evidence?.tasks!==undefined && (!Array.isArray(v.evidence.tasks) ||
        v.evidence.tasks.some(t=>!t||typeof t.agent!=='string'))) return false;
    return true;
  }
  if(v.contract==='advisor-pending-question/v1')
    return Array.isArray(v.assessment?.unanswered_keys) && v.assessment.unanswered_keys.every(k=>SHA.test(k)) &&
      Array.isArray(v.assessment.items) && v.assessment.items.every(i=>i && SHA.test(i.key) && SHA.test(i.evidence_digest)) &&
      name==='question-'+digest(canonical(v))+'.json';
  if(v.contract==='advisor-session-answer/v1')
    return typeof v.decision?.ref==='string' && SHA.test(v.decision?.sha256??'') &&
      name==='answer-'+digest(canonical(v))+'.json';
  return false;
}
export function sessionInventory(root, { session_sha256 = null, unassigned = false, workflow_id = null } = {}) {
  const records = [], diagnostics = [];
  let base;
  try { base = workspaceDir(root); } catch (e) { if (e.code !== 'ENOENT') diagnostics.push('session_store_unavailable'); }
  if (base) for (const name of fs.readdirSync(base)) {
    if (!SHA.test(name)) continue;
    try {
      const dir = sessionDir(root, name);
      for (const file of fs.readdirSync(dir).filter(n => /^(warning|question|answer)-[a-f0-9]{64}\.json$/.test(n)).sort()) {
        const stored = read(path.join(dir, file)), v = stored.value;
        if (!validSessionRecord(v,file,root) || v.session_sha256 !== name ||
            v.workspace_sha256 !== digest(physical(root))) throw Error('invalid_session_record');
        if (workflow_id && v.workflow_id !== workflow_id) continue;
        if (unassigned && v.workflow_id) continue;
        if(!unassigned && session_sha256!==null && v.session_sha256!==session_sha256 && v.main_session_sha256!==session_sha256) continue;
        records.push({ ...v, persistence: 'persisted', record_sha256: stored.sha256 });
      }
    } catch { diagnostics.push('invalid_session_record:' + name); }
  }
  for (const item of [...pending.values()]) {
    const v = item.value;
    if (v.workspace_sha256 !== digest(physical(root)) || (workflow_id && v.workflow_id !== workflow_id) ||
        (unassigned ? Boolean(v.workflow_id) : session_sha256 !== null && v.session_sha256 !== session_sha256 && v.main_session_sha256!==session_sha256)) continue;
    records.push({ ...v, persistence: 'not_persisted' });
  }
  let selection=null, selection_sha256=null, pending_bindings=[];
  if(session_sha256!==null && !unassigned) {
    try {
      const head=selectionHead(root,session_sha256);
      selection=head?.value??null;selection_sha256=head?.sha256??null;
      pending_bindings=bindingIntents(root,session_sha256).map(item=>item.value);
    } catch { diagnostics.push('session_selection_unavailable'); }
  }
  return { contract: 'advisor-session-inventory/v1', session_sha256, unassigned, selection, selection_sha256, pending_bindings, records, diagnostics };
}
export function recordQuestion(root, sessionFile, assessment) {
  const identity = sessionIdentity(root, sessionFile), dir = sessionDir(root, identity.session_sha256, true);
  // Keep only continuation identities in the external journal, not advisor
  // note bodies or the original report. Reassess those authorized sources on reopen.
  const notice={workflow_id:assessment.workflow_id,completion_profile:assessment.completion_profile,
    profile_pin:assessment.profile_pin,boundary:assessment.boundary,decision_required:assessment.decision_required,
    unanswered_keys:assessment.unanswered_keys,question:assessment.question,available_actions:assessment.available_actions,
    items:assessment.items.map(item=>({key:item.key,id:item.id,kind:item.kind,
      evidence_digest:item.evidence_digest,eligible:item.eligible,excluded_reason:item.excluded_reason??null,
      actions:item.actions}))};
  const value = { contract: 'advisor-pending-question/v1', ...identity,
    ...(assessment.workflow_id ? { workflow_id: assessment.workflow_id } : {}), assessment:notice };
  immutable(dir, 'question-' + digest(canonical(value)) + '.json', value);
  return value;
}
export function recordAnswer(root, session, workflow, decision) {
  if(!SHA.test(session) || !ID.test(workflow)) throw Error('exact_session_and_workflow_required');
  const value={contract:'advisor-session-answer/v1',workspace:physical(root),
    workspace_sha256:digest(physical(root)),session_sha256:session,workflow_id:workflow,decision};
  immutable(sessionDir(root,session,true),'answer-'+digest(canonical(value))+'.json',value);
  return value;
}

function authoritativeSettlement(root, workflow) {
  try {
    const file=path.join(physical(root),'.agents/orchestration/runtime',workflow+'.json');
    const before=read(file),state=before.value,k=state.execution?.project_knowledge;
    const statuses={COMPLETED:'completed',CANCELLED:'cancelled',DEFERRED:'deferred'};
    if(state.workflow_id!==workflow || state.status!==statuses[state.current_state] ||
        !Object.hasOwn(statuses,state.current_state) ||
        ['outstanding_boundary','expected_review','dispatch_claim','partial_recovery','correction_boundary',
          'correction_claim','plan_control_window'].some(key=>k?.[key])) return false;
    const runtime=path.join(physical(root),'.agents/orchestration/runtime');
    if([workflow+'-bootstrap.lock',workflow+'-core-update.lock'].some(name=>fs.existsSync(path.join(runtime,name))) ||
        ['core-parent-live.json','core-delegated-writer-live.json'].some(name=>
          fs.existsSync(path.join(runtime,workflow+'-evidence',name)))) return false;
    // Terminal text alone never lifts retained isolation. Reuse the normal
    // persisted reader; no recovery, release, mutation or retry is performed.
    const args=['.agents/scripts/validate_runtime_state.py','--state',`.agents/orchestration/runtime/${workflow}.json`];
    let result=spawnSync('python',args,{cwd:root,encoding:'utf8',windowsHide:true,timeout:20000});
    if(result.error?.code==='ENOENT' && process.platform!=='win32')
      result=spawnSync('python3',args,{cwd:root,encoding:'utf8',timeout:20000});
    return !result.error && result.status===0 && read(file).sha256===before.sha256;
  } catch { return false; }
}
export function detachedHolds(root) {
  let base;
  try { base = workspaceDir(root); } catch (e) { if (e.code === 'ENOENT') return []; throw e; }
  const candidates=new Set();
  for (const name of fs.readdirSync(base).filter(n => SHA.test(n))) {
    const head = selectionHead(root, name);
    for(const intent of bindingIntents(root,name)) candidates.add(intent.value.workflow_id);
    if(head?.value.action==='detach') candidates.add(head.value.workflow_id);
  }
  return [...candidates].filter(id=>!authoritativeSettlement(root,id));
}
