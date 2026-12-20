/** Workflow-scoped observations. Unassigned diagnostics can never settle a workflow. */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

export const digest = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const SHA = /^[a-f0-9]{64}$/;
const ID = /^[A-Za-z0-9_-]{1,80}$/;
const ROOT = '.agents/orchestration/runtime';
const pending = new Map();
export const physical = value => fs.realpathSync.native(value);
export function canonical(value) {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (value && typeof value === 'object') return '{' + Object.keys(value).sort().map(k => JSON.stringify(k) + ':' + canonical(value[k])).join(',') + '}';
  return JSON.stringify(value);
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
function inventoryDir(root, workflow, create = false) {
  if (workflow != null && !ID.test(workflow)) throw Error('invalid_workflow_id');
  const parts = workflow == null ? ['.advisor-unassigned'] : [`${workflow}-evidence`, 'advisor-inventory'];
  return directory(root, [...ROOT.split('/'), ...parts], create);
}
function read(file) {
  const st = fs.lstatSync(file);
  if (st.isSymbolicLink() || !st.isFile() || st.nlink!==1 || st.size > 8 * 1024 * 1024) throw Error('unsafe_inventory_record');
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
  } finally { fs.unlinkSync(temp); }
  syncDir(dir);
  const sha256=digest(raw);
  if (read(file).sha256 !== sha256) throw Error('workflow_publication_conflict');
  return { ref: file, sha256 };
}
/** Failures stay visible in process; no durability claim is made until publication. */
function saveWarning(root, value) {
  const dir=inventoryDir(root,value.workflow_id,true);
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

export function recordWarning(root, fields) {
  const workspace=physical(root), identity={workspace,workspace_sha256:digest(workspace)};
  const basis = { category: fields.category, reason: String(fields.reason || fields.category).slice(0,240),
    stage: fields.stage ?? 'unavailable', actor: fields.actor ?? { kind: 'unavailable', id: null },
    correlation: fields.correlation ?? { call_id: null }, evidence: fields.evidence ?? 'unavailable',
    ...(ID.test(fields.workflow_id ?? '') ? { workflow_id: fields.workflow_id } : {}) };
  const occurrence = basis.correlation.call_id ? digest(canonical(basis)) : crypto.randomUUID();
  const key = identity.workspace_sha256 + '/' + occurrence;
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
function validRecord(v,name,root) {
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
  if(v.contract==='advisor-workflow-answer/v1')
    return typeof v.decision?.ref==='string' && SHA.test(v.decision?.sha256??'') &&
      name==='answer-'+digest(canonical(v))+'.json';
  return false;
}
export function workflowInventory(root, workflow) {
  const records=[], diagnostics=[];
  let dir;
  try { dir=inventoryDir(root,workflow); }
  catch(error) { if(error.code!=='ENOENT') diagnostics.push('advisor_inventory_unavailable'); }
  if(dir) {
    for(const name of fs.readdirSync(dir).sort()) {
      if(name.startsWith('.publish-')) continue;
      try {
        const {value,sha256}=read(path.join(dir,name));
        if((value.workflow_id??null)!==workflow || !validRecord(value,name,root)) throw Error('wrong_inventory');
        records.push({...value,record_sha256:sha256});
      } catch { diagnostics.push('invalid_advisor_record:'+digest(name)); }
    }
  }
  for(const {value} of pending.values()) {
    if(value.workspace===physical(root) && (value.workflow_id??null)===workflow)
      diagnostics.push('unpersisted_warning:'+value.occurrence_id);
  }
  return {contract:'advisor-workflow-inventory/v1',workflow_id:workflow,records,diagnostics};
}
export function recordQuestion(root, assessment) {
  const workspace=physical(root), identity={workspace,workspace_sha256:digest(workspace)};
  const dir=inventoryDir(root,assessment.workflow_id,true);
  // Keep only continuation identities in the workflow inventory, not advisor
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
export function recordAnswer(root, workflow, decision) {
  if(!ID.test(workflow)) throw Error('exact_workflow_required');
  const workspace=physical(root);
  const value={contract:'advisor-workflow-answer/v1',workspace,
    workspace_sha256:digest(workspace),workflow_id:workflow,decision};
  immutable(inventoryDir(root,workflow,true),'answer-'+digest(canonical(value))+'.json',value);
  return value;
}
