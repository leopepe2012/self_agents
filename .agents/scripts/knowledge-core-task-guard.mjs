/** Candidate core task admission, independent of advisor/native enrollment.
 * An active worktree lease excludes all task calls except the exact one main
 * mutation/reviewer task. This is a cooperating OMP hook, not a sandbox or
 * installed-runtime certification. Explicit durable session binding is required.
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { isDeepStrictEqual } from 'node:util';
import { spawnSync } from 'node:child_process';
import { verifyRetirement } from './knowledge_recovery_signature.mjs';

const ROOT = '.agents/orchestration/runtime/';
const LEASE = ROOT + '.knowledge-core-worktree-lease.json';
const BINDING = ROOT + '.knowledge-core-session-binding.json';
const DELIVERY = new Set(['wf_feature_development','wf_bug_resolving','wf_quick_update']);
const TERMINAL = new Set(['COMPLETED','DEFERRED','CANCELLED']);
const CORE = new Set(['PREPARE_CODEBASE','PRE_IMPLEMENT_TESTING','IMPLEMENTATION','TESTING','REMEDIATION','CODE_REVIEW']);
const liveCandidate = state => state?.workflow_definition_version === 6 && DELIVERY.has(state.workflow_name) && !TERMINAL.has(state.current_state);
function sessionPathDigest(file) {
  if (typeof file !== 'string' || !path.isAbsolute(file))
    throw new Error('actual session file required');
  const canonical = fs.realpathSync(file);
  if (!fs.statSync(canonical).isFile()) throw new Error('session file unavailable');
  return hash(Buffer.from(canonical));
}
function sessionIdentity(ctx) {
  const file = ctx.sessionManager?.getSessionFile?.();
  if (ctx.agent?.kind !== 'main' || typeof file !== 'string' || !path.isAbsolute(file))
    throw new Error('actual main session file required');
  return sessionPathDigest(file);
}
function bindingLocation(root) {
  const file = safeFile(root, BINDING, true) || path.join(fs.realpathSync(root), BINDING);
  for (const args of [['rev-parse','--show-prefix'], ['ls-files','--',BINDING]]) {
    const result = spawnSync('git', args, {cwd:root,encoding:'utf8',windowsHide:true});
    if (result.error || result.status !== 0 || result.stdout.trim() !== '')
      throw new Error('binding requires canonical Git worktree and untracked storage');
  }
  const ignored = spawnSync('git',['check-ignore','-q','--',BINDING],{cwd:root,windowsHide:true});
  if (ignored.error || ignored.status !== 0) throw new Error('binding must be ignored');
  return file;
}
function binding(root) {
  const value = read(root, BINDING, true)?.value;
  if (value === undefined) return null;
  if (value?.contract !== 'knowledge-core-session-binding/v1' || !ID.test(value.workflow_id ?? '') ||
      value.workspace !== fs.realpathSync(root) || !SHA.test(value.session_sha256 ?? '') ||
      value.state_ref !== ROOT + value.workflow_id + '.json' ||
      (value.recovery_public_key_sha256!==undefined && !SHA.test(value.recovery_public_key_sha256)))
    throw new Error('invalid durable core session binding');
  const state=read(root,value.state_ref).value,k=state.execution?.project_knowledge;
  if(k?.recovery_authority || k?.owner_transfers) {
    const a=evidence(root,value.workflow_id,k.recovery_authority);
    // A distinct contract fails closed in old readers; local assertions are
    // cooperative only, never independent attestation or host fencing.
    if(a.contract==='knowledge-core-recovery-authority/local-operator-v1') {
      const workflow=value.workflow_id, get=ref=>evidence(root,workflow,ref);
      const snapshot=(kind,digest)=>get({ref:ROOT+workflow+'-evidence/core-owner-'+kind+'-'+digest+'.bin',sha256:digest});
      const original=snapshot('binding',a.binding_sha256),choice=get(a.trust_choice);
      if(Object.hasOwn(value,'recovery_public_key_sha256')||Object.hasOwn(original,'recovery_public_key_sha256')||
         !isDeepStrictEqual(original,value)||a.workflow_id!==workflow||a.initial_owner!==value.session_sha256||
         a.binding_sha256!==hash(read(root,BINDING).raw)||a.mode!=='local_operator_cooperative'||
         choice.answer?.recovery_mode!==a.mode||typeof choice.accepted_assurance_limit!=='string'||!choice.accepted_assurance_limit.trim())
        throw new Error('invalid local recovery authority or trust choice');
      let owner=a.initial_owner,previous=null,end=0;
      const seen=new Set([owner]),prefix=[],history=k.boundary_history||[];
      if(!Array.isArray(k.owner_transfers||[])) throw new Error('invalid local transfer list');
      for(const ref of k.owner_transfers||[]) {
        const commit=get(ref),v=get(commit.declaration);
        if(commit.contract!=='knowledge-core-operator-commit/v1'||commit.workflow_id!==workflow||!samePointer(commit.authority,k.recovery_authority)||
           commit.assurance!==a.mode||commit.independently_attested!==false||
           !Array.isArray(commit.transcript)||commit.transcript.length!==1||
           commit.transcript[0].answer!==workflow+' '+commit.declaration.sha256.slice(0,12)||!commit.committed_at||
           v.contract!=='knowledge-core-operator-retirement/v1'||v.workflow_id!==workflow||!samePointer(v.authority,k.recovery_authority)||
           v.binding_sha256!==a.binding_sha256||v.assurance!==a.mode||v.independently_attested!==false||
           v.old_owner!==owner||!SHA.test(v.new_owner)||seen.has(v.new_owner)||
           !isDeepStrictEqual(v.previous_transfer,previous)||!Number.isInteger(v.boundary_count)||v.boundary_count<end||v.boundary_count>history.length||
           v.all_execution_stopped!==true||v.restart_prevented!==true||typeof v.reason!=='string'||!v.reason.trim()||
           !v.operator?.declared_by||!v.operator.os_user||!v.operator.host||!Number.isInteger(v.operator.pid)||v.operator.pid<=0||
           !v.operator.started_at||!v.operator.declared_at||!Array.isArray(v.transcript)||v.transcript.length!==5||
           !Array.isArray(v.operator_evidence)||!Array.isArray(v.markers))
          throw new Error('invalid local operator recovery lineage');
        const names=['workflow_id','authority','binding_sha256','previous_transfer','old_owner','new_owner','state_sha256','history_digest',
          'history_count','boundary_count','intent','boundary','claim','native_lifecycle','markers','lease','observed_snapshot'];
        const observation={contract:'knowledge-core-owner-retirement/v1'};
        for(const name of names) observation[name]=v[name];
        if(!isDeepStrictEqual(v.transcript.map(row=>row.answer),[workflow+' '+canonicalDigest(observation).slice(0,12),'STOPPED','NO-RESTART',v.reason,v.operator.declared_by]))
          throw new Error('invalid local declaration transcript');
        for(const p of v.operator_evidence) {
          if(!p||Object.keys(p).sort().join(',')!=='ref,sha256'||typeof p.ref!=='string'||
             !p.ref.startsWith(ROOT+workflow+'-evidence/')||!SHA.test(p.sha256||'')||hash(fs.readFileSync(safeFile(root,p.ref)))!==p.sha256)
            throw new Error('invalid local operator source evidence');
        }
        const prior=snapshot('state',v.state_sha256),pk=prior.execution?.project_knowledge;
        if(prior.workflow_id!==workflow||!liveCandidate(prior)||!pk||!isDeepStrictEqual(pk.recovery_authority,k.recovery_authority)||
           !isDeepStrictEqual(pk.owner_transfers||[],prefix)||!isDeepStrictEqual(pk.boundary_history||[],history.slice(0,v.boundary_count))||
           !isDeepStrictEqual(pk.intent??null,v.intent)||!isDeepStrictEqual(pk.outstanding_boundary||pk.expected_review||null,v.boundary)||
           !isDeepStrictEqual(pk.dispatch_claim??null,v.claim)||!Number.isInteger(v.history_count)||v.history_count!==(prior.history||[]).length||
           canonicalDigest(prior.history||[])!==v.history_digest)
          throw new Error('local recovery differs from retained observation');
        if(v.boundary!==null) {
          const e=get(history[v.boundary_count]);
          if(!samePointer(e.operator_cessation,ref)||e.external_cessation!=null||!samePointer(e.boundary,v.boundary)||!samePointer(e.claim,v.claim)||e.outcome!=='interrupted')
            throw new Error('local recovery lacks exact abandoned claim');
        } else if(v.claim!==null||v.native_lifecycle!==null||v.lease!==null||v.observed_snapshot!==null||v.markers.length)
          throw new Error('idle local recovery contains execution evidence');
        end=v.boundary_count+(v.boundary===null?0:1);
        owner=v.new_owner;seen.add(owner);previous=ref;prefix.push(ref);
      }
      return {...value,session_sha256:owner};
    }
    if(a.contract!=='knowledge-core-recovery-authority/v1'||a.workflow_id!==value.workflow_id||
       a.initial_owner!==value.session_sha256||a.binding_sha256!==hash(read(root,BINDING).raw)||
       value.recovery_public_key_sha256!==hash(Buffer.from(a.public_key,'utf8')))
      throw new Error('recovery authority differs from original binding');
    let owner=value.session_sha256,previous=null,end=0;
    const seen=new Set([owner]);
    for(const ref of k.owner_transfers||[]) {
      const v=verifyRetirement(a.public_key,evidence(root,value.workflow_id,ref));
      if(v.contract!=='knowledge-core-owner-retirement/v1'||v.workflow_id!==value.workflow_id||
         !samePointer(v.authority,k.recovery_authority)||v.binding_sha256!==a.binding_sha256||
         (previous===null?v.previous_transfer!==null:!samePointer(v.previous_transfer,previous))||
         v.old_owner!==owner||!SHA.test(v.new_owner)||seen.has(v.new_owner)||
         !Number.isInteger(v.boundary_count)||v.boundary_count<end||
         v.boundary_count>(k.boundary_history||[]).length||v.all_execution_stopped!==true||v.restart_prevented!==true)
        throw new Error('invalid signed owner recovery lineage');
      if(v.boundary!==null) {
        const e=evidence(root,value.workflow_id,k.boundary_history[v.boundary_count]);
        if(!samePointer(e.external_cessation,ref)||!samePointer(e.boundary,v.boundary)||!samePointer(e.claim,v.claim)||e.outcome!=='interrupted')
          throw new Error('owner recovery lacks exact abandoned claim');
      }
      end=v.boundary_count+(v.boundary===null?0:1);
      owner=v.new_owner;seen.add(owner);previous=ref;
    }
    return {...value,session_sha256:owner};
  }
  return value;
}
function hasUnboundCandidate(root) {
  // Inspect top-level runtime JSON only; never choose a workflow or its owner.
  const dir = path.join(fs.realpathSync(root), ROOT);
  if (!fs.existsSync(dir)) return false;
  for (const item of fs.readdirSync(dir, {withFileTypes:true})) {
    if (!/^[A-Za-z0-9_-]{1,80}\.json$/.test(item.name) || !item.isFile()) continue;
    let state;
    try { state = read(root, ROOT + item.name).value; } catch { continue; }
    if (liveCandidate(state)) return true;
  }
  return false;
}
function pinnedPolicy(root, workflow, state) {
  const k = state.execution?.project_knowledge;
  if (k?.mode !== 'knowledge-v2' || k.adoption_ref !== 'workflow-definition:6/default-knowledge-v2' ||
      Object.hasOwn(k,'native_guard') || Object.hasOwn(k,'native_adoption_ref') ||
      k.policy?.ref !== ROOT + workflow + '-evidence/knowledge-policy.json')
    throw new Error('checked core bootstrap required');
  if (Object.hasOwn(k,'contract_profile') && !['knowledge-core/b1-v1','knowledge-core/b2-v1','knowledge-core/b3-v1','knowledge-core/b4-v1'].includes(k.contract_profile))
    throw new Error('unsupported explicit core contract profile; compatible reader required');
  evidence(root, workflow, k.policy);
  if (k.contract_profile!=='knowledge-core/b4-v1' && ['plan_control_window','plan_control_registration','plan_control_history','plan_control_snapshots','plan_control_recoveries'].some(key=>Object.hasOwn(k,key)))
    throw new Error('planning controls require explicit B4 profile');
  const typedRetry=['knowledge-core/b3-v1','knowledge-core/b4-v1'].includes(k.contract_profile);
  if (!typedRetry && ['retry_policy','retry_policy_ref','retry_extensions'].some(key=>Object.hasOwn(k,key)))
    throw new Error('retry accounting cannot mix with legacy profiles');
  if (typedRetry && (k.retry_policy?.contract!=='knowledge-core-retry-policy/v1' || k.retry_policy.workflow_id!==workflow || k.retry_policy.workflow_name!==state.workflow_name || !samePointer(k.retry_policy.knowledge_policy,k.policy)))
    throw new Error('missing or foreign pinned B3 retry policy');
  if (typedRetry) {
    if(k.retry_policy_ref?.ref!==ROOT+workflow+'-evidence/core-retry-policy.json')
      throw new Error('missing canonical B3 policy snapshot');
    if (!isDeepStrictEqual(evidence(root,workflow,k.retry_policy_ref),k.retry_policy))
      throw new Error('B3 policy differs from immutable bootstrap snapshot');
  }
  // Python claim recomputes the authoritative reservation under state CAS.
  return k;
}
function invokeBootstrap(root, workflow, current) {
  const args = ['.agents/scripts/knowledge_runtime.py','--root','.','--state',ROOT+workflow+'.json',
    '--phase','bootstrap-publish','--expected-state-sha256',hash(current.raw)];
  let result = spawnSync('python',args,{cwd:root,encoding:'utf8',windowsHide:true,timeout:45000});
  if (result.error?.code === 'ENOENT' && process.platform !== 'win32')
    result=spawnSync('python3',args,{cwd:root,encoding:'utf8',timeout:45000});
  if (result.error || result.status !== 0) throw new Error('bootstrap refused: '+(result.stdout || result.error?.message || '').slice(0,800));
  const output=JSON.parse(result.stdout);
  if (!['ready','already_initialized'].includes(output.outcome) || output.transition_authorized !== false)
    throw new Error('unexpected bootstrap result');
}
const SHA = /^[a-f0-9]{64}$/;
const ID = /^[A-Za-z0-9_-]{1,80}$/;
const DISPATCH = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;
const MARKER = 'KNOWLEDGE_CORE_BOUNDARY ';
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
function canonicalDigest(value) {
  const encode=item=>Array.isArray(item)?'['+item.map(encode).join(',')+']':
    item!==null&&typeof item==='object'?'{'+Object.keys(item).sort().map(key=>encode(key)+':'+encode(item[key])).join(',')+'}':
    JSON.stringify(item).replace(/[\u007f-\uffff]/g,char=>'\\u'+char.charCodeAt(0).toString(16).padStart(4,'0'));
  return hash(Buffer.from(encode(value),'utf8'));
}
const fail = reason => ({ block: true, reason: 'Knowledge core candidate: ' + reason });

function safeFile(root, ref, missing = false) {
  if (typeof ref !== 'string' || ref.includes('\\') || path.isAbsolute(ref) ||
      ref.split('/').some(p => !p || p === '.' || p === '..' || p.includes(':')))
    throw new Error('unsafe runtime reference');
  let file = fs.realpathSync(root);
  const parts = ref.split('/');
  for (let i = 0; i < parts.length; i++) {
    file = path.join(file, parts[i]);
    let st;
    try { st = fs.lstatSync(file); }
    catch (e) { if (missing && e.code === 'ENOENT') return null; throw e; }
    if (st.isSymbolicLink() || (i < parts.length - 1 ? !st.isDirectory() : !st.isFile()))
      throw new Error('unsafe runtime entry');
  }
  return file;
}

function read(root, ref, missing = false) {
  const file = safeFile(root, ref, missing);
  if (file === null) return null;
  const raw = fs.readFileSync(file);
  return { raw, value: JSON.parse(raw.toString('utf8')) };
}

function evidence(root, workflow, ptr) {
  if (!ptr || Object.keys(ptr).sort().join(',') !== 'ref,sha256' ||
      typeof ptr.ref !== 'string' || !ptr.ref.startsWith(ROOT + workflow + '-evidence/') ||
      !SHA.test(ptr.sha256 ?? '')) throw new Error('invalid evidence pointer');
  const data = read(root, ptr.ref);
  if (hash(data.raw) !== ptr.sha256) throw new Error('evidence digest mismatch');
  return data.value;
}

function store(root, workflow, suffix, value) {
  const ref = ROOT + workflow + '-evidence/core-task-' + crypto.randomBytes(16).toString('hex') + '-' + suffix + '.json';
  // Evidence parent must already exist; no guessed or created directories.
  const anchor = safeFile(root, ROOT + workflow + '.json');
  if (!anchor || !fs.lstatSync(path.join(path.dirname(anchor), workflow + '-evidence')).isDirectory() ||
      fs.lstatSync(path.join(path.dirname(anchor), workflow + '-evidence')).isSymbolicLink())
    throw new Error('unsafe evidence directory');
  const file = path.join(fs.realpathSync(root), ref);
  if (safeFile(root, ref, true) !== null) throw new Error('evidence already exists');
  const bytes = Buffer.from(JSON.stringify(value) + '\n');
  const fd = fs.openSync(file, 'wx');
  try { fs.writeFileSync(fd, bytes); fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
  return { ref, sha256: hash(bytes) };
}

function publish(root, workflow, expected, request) {
  const args = ['.agents/scripts/knowledge_runtime.py', '--root', '.', '--state', ROOT + workflow + '.json',
    '--phase', 'activation-publish', '--publish-operation', 'claim', '--expected-state-sha256', expected,
    '--core-request', request.ref];
  let result = spawnSync('python', args, { cwd: root, encoding: 'utf8', timeout: 45000, windowsHide: true, maxBuffer: 8 * 1024 * 1024 });
  if (result.error?.code === 'ENOENT' && process.platform !== 'win32')
    result = spawnSync('python3', args, { cwd: root, encoding: 'utf8', timeout: 45000, maxBuffer: 8 * 1024 * 1024 });
  if (result.error || result.status !== 0) throw new Error('claim refused: ' + (result.stdout || result.error?.message || '').slice(0, 800));
  const output = JSON.parse(result.stdout);
  if (output.outcome !== 'claimed' || output.transition_authorized !== false || !SHA.test(output.state_sha256 ?? ''))
    throw new Error('unexpected claim output');
  return output;
}

function verifyTerminal(root, workflow) {
  const args=['.agents/scripts/knowledge_runtime.py','--root','.','--state',ROOT+workflow+'.json','--phase','core-history'];
  let result=spawnSync('python',args,{cwd:root,encoding:'utf8',windowsHide:true,timeout:45000});
  if(result.error?.code==='ENOENT' && process.platform!=='win32')
    result=spawnSync('python3',args,{cwd:root,encoding:'utf8',windowsHide:true,timeout:45000});
  if(result.error || result.status!==0 || JSON.parse(result.stdout).outcome!=='history_checked')
    throw new Error('terminal core evidence not verified');
}

// The Python profile selector is authoritative for live B4 admission.
function verifyPlannerWindow(root,workflow,window,stateHash,owner) {
  const args=['.agents/scripts/knowledge_runtime.py','--root','.','--state',ROOT+workflow+'.json','--phase','core-recovery-status'];
  let result=spawnSync('python',args,{cwd:root,encoding:'utf8',windowsHide:true,timeout:45000,maxBuffer:8*1024*1024});
  if(result.error?.code==='ENOENT' && process.platform!=='win32')
    result=spawnSync('python3',args,{cwd:root,encoding:'utf8',timeout:45000,maxBuffer:8*1024*1024});
  if(result.error||result.status!==0) throw new Error('planner writer check refused: '+(result.stdout||result.error?.message||'').slice(0,500));
  const output=JSON.parse(result.stdout), obs=output.planner_observation;
  if(output.outcome!=='recovery_status'||output.status!=='planner_unknown'||output.transition_authorized!==false||
     output.planner_admission_ready!==true||
     !samePointer(obs?.window,window)||obs.state_sha256!==stateHash||obs.native_owner!==owner)
    throw new Error('planner admission does not match live checked pre-write frontier: '+(output.planner_admission_issue??''));
}
const PARENT_ROLES = new Set(['planner','implementer','code_reviewer']);
const PLAN_MARKER='KNOWLEDGE_PLAN_CONTROL ';
const PLAN_STATES=new Set(['PLANNING','QUICK_PLANNING','QUICK_FIX_PLANNING','FIX_PLANNING']);
function planLifecycleRef(workflow,window,phase) {
  if(!SHA.test(window?.sha256??'') || !['admitted','started','terminal'].includes(phase))
    throw new Error('invalid planner window identity');
  return ROOT+workflow+'-evidence/core-plan-lifecycle-'+window.sha256+'-'+phase+'.json';
}
function planLifecycle(root,workflow,window,phase,value) {
  return writeImmutable(root,planLifecycleRef(workflow,window,phase),value);
}
function lifecycleRef(workflow,boundary,phase) {
  if(!SHA.test(boundary?.sha256??'') || !['admitted','started','terminal','vetoed'].includes(phase))
    throw new Error('invalid core lifecycle identity');
  return ROOT+workflow+'-evidence/core-lifecycle-'+boundary.sha256+'-'+phase+'.json';
}
function writeLifecycle(root,workflow,boundary,phase,value) {
  return writeImmutable(root,lifecycleRef(workflow,boundary,phase),value);
}
function writeImmutable(root,ref,value) {
  const bytes=Buffer.from(JSON.stringify(value)+'\n');
  const previous=read(root,ref,true);
  if(previous) {
    if(!previous.raw.equals(bytes)) throw new Error('conflicting immutable core evidence '+ref);
    return {ref,sha256:hash(bytes)};
  }
  const ignored=spawnSync('git',['check-ignore','-q','--',ref],{cwd:root,windowsHide:true});
  const tracked=spawnSync('git',['ls-files','--',ref],{cwd:root,encoding:'utf8',windowsHide:true});
  if(ignored.status!==0||tracked.status!==0||tracked.stdout.trim()!=='')
    throw new Error('native lifecycle storage must be ignored and untracked');
  const file=path.join(fs.realpathSync(root),ref);
  const fd=fs.openSync(file,'wx',0o600);
  try {fs.writeFileSync(fd,bytes);fs.fsyncSync(fd);}
  finally {fs.closeSync(fd);}
  if(process.platform!=='win32') {
    const dir=fs.openSync(path.dirname(file),'r');
    try {fs.fsyncSync(dir);} finally {fs.closeSync(dir);}
  }
  return {ref,sha256:hash(bytes)};
}
function lifecyclePointer(root,workflow,boundary,phase) {
  const ref=lifecycleRef(workflow,boundary,phase);
  const data=read(root,ref,true);
  return data ? {ref,sha256:hash(data.raw)} : null;
}
const parentRef = workflow => ROOT + workflow + '-evidence/core-parent-live.json';
const writerRef = workflow => ROOT + workflow + '-evidence/core-delegated-writer-live.json';
function samePointer(a,b) {
  return a?.ref === b?.ref && a?.sha256 === b?.sha256;
}
function entryDigest(state) {
  return hash(Buffer.from(JSON.stringify(state.history?.at(-1) ?? null)));
}
function liveParent(root,owner,state) {
  const record=read(root,parentRef(owner.workflow_id),true)?.value;
  if(!record || record.contract!=='knowledge-core-parent/v1' || record.workflow_id!==owner.workflow_id ||
      record.owner!==owner.session_sha256 || record.state!==state.current_state ||
      record.role!==state.active_agent || record.entry!==entryDigest(state) ||
      typeof record.id!=='string' || !record.id || !SHA.test(record.session_sha256??''))
    throw new Error('matching actual started core parent required');
  const k=pinnedPolicy(root,owner.workflow_id,state);
  const lease=read(root,LEASE,true)?.value;
  if(record.claim) {
    if(!lease || lease.workflow_id!==owner.workflow_id ||
        !samePointer(lease.boundary,record.boundary) ||
        !samePointer(k.dispatch_claim,record.claim) ||
        !samePointer(k.outstanding_boundary||k.expected_review,record.boundary))
      throw new Error('parent claim or lease no longer active');
    const claim=evidence(root,owner.workflow_id,record.claim);
    const boundary=evidence(root,owner.workflow_id,record.boundary);
    if(claim.contract!=='knowledge-core-dispatch-claim/v1' || claim.workflow_id!==owner.workflow_id ||
        !samePointer(claim.boundary,record.boundary) || claim.dispatch_id!==boundary.dispatch_id ||
        boundary.role!==record.role || boundary.state!==record.state)
      throw new Error('parent claim identity differs');
    return {record,boundary};
  }
  if(lease || k.dispatch_claim || k.outstanding_boundary || k.expected_review || record.role!=='planner')
    throw new Error('support parent no longer owns its stage');
  return {record,boundary:null};
}
// Used by the existing nested-delegation extension at admission, spawn and
// each depth-two tool call. Native context, not an LLM-supplied ID, identifies
// the parent. No advisor ledger dependency; no new child permissions.
export function coreNestedReason(root,agent,session,envelope=null) {
  try {
    const owner=binding(root);
    if(!owner) return undefined;
    const state=read(root,owner.state_ref).value;
    if(!liveCandidate(state)||state.status!=='running') throw new Error('core workflow is not running');
    const {record,boundary}=liveParent(root,owner,state);
    if(agent?.kind!=='sub') throw new Error('native nested context required');
    if(agent.depth===1) {
      if(agent.id!==record.id || agent.name!==record.role || sessionPathDigest(session)!==record.session_sha256)
        throw new Error('foreign core parent');
    } else if(agent.depth===2) {
      if(agent.parentId!==record.id || !envelope || envelope.parent?.id!==record.id ||
          agent.id!==record.id+'.'+envelope.delegation_id || agent.name!==envelope.child?.role)
        throw new Error('nested child identity differs from live core parent');
    } else throw new Error('unsupported core delegation depth');
    if(!envelope) return undefined;
    const b=envelope.mutation_boundary;
    if(envelope.parent?.id!==record.id || envelope.parent?.role!==record.role || !b)
      throw new Error('nested envelope differs from actual parent');
    if(b.write_intent==='none' && b.baseline_required===false && (b.allowed_paths??[]).length===0)
      return undefined; // existing guard verifies role allowlist and read-only tool set
    if(envelope.child?.role==='explorer' && b.write_intent==='support_artifacts' && record.role==='planner' && !boundary) {
      const ref=b.allowed_paths?.[0];
      if(b.allowed_paths?.length!==1 || ref!=='.agents/orchestration/runtime/nested-support/'+envelope.delegation_id)
        throw new Error('expected isolated support directory');
      const ignored=spawnSync('git',['check-ignore','-q','--',ref],{cwd:root,windowsHide:true});
      const tracked=spawnSync('git',['ls-files','--',ref],{cwd:root,encoding:'utf8',windowsHide:true});
      if(ignored.status!==0 || tracked.status!==0 || tracked.stdout.trim()!=='')
        throw new Error('nested support directory must be ignored and untracked');
      return undefined;
    }
    if(envelope.child?.role==='worker' && b.write_intent==='production' && record.role==='implementer' &&
        ['IMPLEMENTATION','REMEDIATION'].includes(record.state) && boundary?.contract==='knowledge-core-boundary/v1' &&
        envelope.runtime_state_ref===owner.state_ref && b.workspace_baseline_ref===boundary.baseline?.ref &&
        Array.isArray(b.allowed_paths) && b.allowed_paths.length && b.allowed_paths.every(p=>boundary.allowed_paths?.includes(p))) {
      if(agent.depth===2) {
        const writer=read(root,writerRef(owner.workflow_id),true)?.value;
        if(writer?.contract!=='knowledge-core-delegated-writer/v1' || writer.child_id!==agent.id ||
           writer.parent_id!==record.id || writer.workflow_id!==owner.workflow_id ||
           !samePointer(writer.claim,record.claim) || JSON.stringify(writer.allowed_paths)!==JSON.stringify(b.allowed_paths))
          throw new Error('live delegated writer reservation required');
      }
      return undefined; // existing worker dispatch validator and exact path tool guard still apply
    }
    throw new Error('nested write is not inside live parent ownership');
  } catch(error) {return 'Knowledge core delegation: '+error.message;}
}

// The existing nested guard creates this reservation only at verified
// before_subagent_spawn; child terminal events are the only normal release.
// A missing terminal event blocks core resolution, never releases on timeout.
export function reserveCoreWriter(root,agent,session,envelope,childId,callId) {
  if(envelope?.mutation_boundary?.write_intent!=='production') return false;
  const owner=binding(root);
  if(!owner) return false;
  const reason=coreNestedReason(root,agent,session,envelope);
  if(reason) throw new Error(reason);
  if(typeof callId!=='string'||!callId.trim()||childId!==agent.id+'.'+envelope.delegation_id)
    throw new Error('actual nested spawn identity required');
  const state=read(root,owner.state_ref).value;
  const {record}=liveParent(root,owner,state);
  const ref=writerRef(owner.workflow_id);
  if(safeFile(root,ref,true)!==null) throw new Error('a delegated core writer remains reserved/live');
  const ignored=spawnSync('git',['check-ignore','-q','--',ref],{cwd:root,windowsHide:true});
  const tracked=spawnSync('git',['ls-files','--',ref],{cwd:root,encoding:'utf8',windowsHide:true});
  if(ignored.status!==0||tracked.status!==0||tracked.stdout.trim()!=='') throw new Error('unsafe delegated reservation storage');
  const value={contract:'knowledge-core-delegated-writer/v1',workflow_id:owner.workflow_id,
    parent_id:record.id,child_id:childId,parent_tool_call_id:callId,claim:record.claim,
    allowed_paths:envelope.mutation_boundary.allowed_paths};
  const fd=fs.openSync(path.join(root,ref),'wx',0o600);
  try {fs.writeFileSync(fd,JSON.stringify(value)+'\n');fs.fsyncSync(fd);}
  finally {fs.closeSync(fd);}
  return true;
}
export function releaseCoreWriter(root,event) {
  if(!['completed','failed','aborted'].includes(event?.status)||event.agent!=='worker') return false;
  const owner=binding(root);
  if(!owner) return false;
  const ref=writerRef(owner.workflow_id);
  const value=read(root,ref,true)?.value;
  if(value?.contract!=='knowledge-core-delegated-writer/v1'||value.workflow_id!==owner.workflow_id||
     value.child_id!==event.id||value.parent_tool_call_id!==event.parentToolCallId) return false;
  const raw=read(root,ref).raw;
  const marker={ref,sha256:hash(raw)};
  const terminalRef=ROOT+owner.workflow_id+'-evidence/core-writer-terminal-'+marker.sha256+'.json';
  writeImmutable(root,terminalRef,{contract:'knowledge-core-writer-terminal/v1',
    workflow_id:owner.workflow_id,marker,reservation:value,status:event.status});
  if(!read(root,ref).raw.equals(raw)) throw new Error('delegated writer reservation changed');
  fs.unlinkSync(safeFile(root,ref));
  return true;
}

function publishBindingRelease(root,workflow,expected,diagnostic) {
  const ptr=store(root,workflow,'binding-recovery',diagnostic);
  const request=store(root,workflow,'request',{diagnostic:ptr});
  const args=['.agents/scripts/knowledge_runtime.py','--root','.','--state',ROOT+workflow+'.json',
    '--phase','activation-publish','--publish-operation','recover-binding',
    '--expected-state-sha256',expected,'--core-request',request.ref];
  let result=spawnSync('python',args,{cwd:root,encoding:'utf8',windowsHide:true,timeout:45000});
  if(result.error?.code==='ENOENT' && process.platform!=='win32')
    result=spawnSync('python3',args,{cwd:root,encoding:'utf8',timeout:45000});
  if(result.error||result.status!==0) throw new Error('terminal binding release refused: '+(result.stdout||result.error?.message||'').slice(0,800));
  const output=JSON.parse(result.stdout);
  if(output.outcome!=='binding_recovered'||output.transition_authorized!==false)
    throw new Error('unexpected binding release result');
}

export function attachedCoreRoot(ctx) {
  if(ctx?.agent?.kind!=='main'||!ctx.cwd) return null;
  const root=fs.realpathSync(ctx.cwd), owner=binding(root);
  return owner && sessionIdentity(ctx)===owner.session_sha256 ? root : null;
}

export function createCoreTaskGuard(run = publish, bootstrap = invokeBootstrap, locate = bindingLocation, audit = verifyTerminal, releaseBinding = publishBindingRelease, verifyPlanner = verifyPlannerWindow) {
  const parentCalls=new Map();
  let attached=null;
  function attach(ctx) {
    if(ctx?.agent?.kind!=='main') return;
    attached=null;
    try {
      const root=attachedCoreRoot(ctx);
      if(root) attached={root,owner:sessionIdentity(ctx)};
    } catch(error) { console.warn('knowledge-core attach refused: '+error.message); }
  }
  function restoreExpected(event) {
    if(!attached) return null;
    const {root}=attached, owner=binding(root);
    if(!owner || owner.session_sha256!==attached.owner) return null;
    const workflow=owner.workflow_id,state=read(root,owner.state_ref).value;
    const k=pinnedPolicy(root,workflow,state), boundary=k.outstanding_boundary||k.expected_review,claim=k.dispatch_claim;
    if(!boundary||!claim) {
      const window=k.plan_control_window;
      if(!window) return null;
      const v=evidence(root,workflow,window);
      const ref=planLifecycleRef(workflow,window,'admitted');
      const data=read(root,ref,true);
      if(!data||data.value.tool_call_id!==event?.parentToolCallId) return null;
      const a=data.value;
      if(v.contract!=='knowledge-plan-control-window/v1'||v.workflow_id!==workflow||
         v.native_owner!==owner.session_sha256||v.declaration?.state!==state.current_state||
         v.declaration?.entry_sequence!==(state.history||[]).length||
         state.active_agent!=='planner'||a.contract!=='knowledge-plan-control-admission/v1'||
         a.workflow_id!==workflow||!samePointer(a.window,window)||a.dispatch_id!==v.dispatch_id||
         a.owner!==owner.session_sha256||a.state!==state.current_state||a.role!=='planner'||a.index!==0)
        throw new Error('retained planner admission differs from exact window');
      return {root,workflow,owner:owner.session_sha256,state:state.current_state,role:'planner',
        entry:entryDigest(state),claim:null,boundary:null,planWindow:window,
        planAdmission:{ref,sha256:hash(data.raw)}};
    }
    const admission=lifecyclePointer(root,workflow,boundary,'admitted');
    if(!admission) return null;
    const a=evidence(root,workflow,admission),b=evidence(root,workflow,boundary);
    if(a.tool_call_id!==event?.parentToolCallId) return null;
    const expected={contract:'knowledge-core-native-admission/v1',workflow_id:workflow,boundary,claim,
      dispatch_id:b.dispatch_id,role:b.role,state:b.state,owner:owner.session_sha256,tool_call_id:event.parentToolCallId,index:0};
    try {
      if(Object.keys(a).length!==Object.keys(expected).length ||
          Object.entries(expected).some(([key,value])=>key==='boundary'||key==='claim' ? !samePointer(a[key],value) : a[key]!==value) ||
          state.current_state!==b.state || state.active_agent!==b.role)
        throw new Error('retained admission differs from current claim or owner');
      const lease=read(root,LEASE).value;
      if(lease.workflow_id!==workflow||!samePointer(lease.boundary,boundary)) throw new Error('retained admission lease mismatch');
      return {root,workflow,owner:owner.session_sha256,state:b.state,role:b.role,entry:entryDigest(state),claim,boundary,admission};
    } catch(error) {
      store(root,workflow,'lifecycle-rejected',{contract:'knowledge-core-lifecycle-rejection/v1',
        workflow_id:workflow,boundary,claim,call_id:event.parentToolCallId,role:event.agent,
        status:event.status,child_id:event.id,reason:String(error.message).slice(0,500)});
      throw error;
    }
  }
  function expectParent(event,ctx,owner,state,claim=null,boundary=null) {
    if(!claim && !PARENT_ROLES.has(state.active_agent)) return;
    if(typeof event.toolCallId!=='string' || !event.toolCallId.trim()) throw new Error('parent tool call identity required');
    const root=fs.realpathSync(ctx.cwd);
    attached={root,owner:owner.session_sha256};
    const expected={root,workflow:owner.workflow_id,owner:owner.session_sha256,
      state:state.current_state,role:state.active_agent,entry:entryDigest(state),claim,boundary};
    if(claim) {
      const b=evidence(root,owner.workflow_id,boundary);
      expected.admission=writeLifecycle(root,owner.workflow_id,boundary,'admitted',{
        contract:'knowledge-core-native-admission/v1',workflow_id:owner.workflow_id,
        boundary,claim,dispatch_id:b.dispatch_id,role:b.role,state:b.state,
        owner:owner.session_sha256,tool_call_id:event.toolCallId,index:0});
    }
    if(!claim && state.active_agent==='planner') {
      const k=pinnedPolicy(root,owner.workflow_id,state);
      if(k.contract_profile==='knowledge-core/b4-v1' && PLAN_STATES.has(state.current_state)) {
        const window=k.plan_control_window;
        const v=evidence(root,owner.workflow_id,window);
        expected.planWindow=window;
        expected.planAdmission=planLifecycle(root,owner.workflow_id,window,'admitted',{
          contract:'knowledge-plan-control-admission/v1',workflow_id:owner.workflow_id,window,
          dispatch_id:v.dispatch_id,owner:owner.session_sha256,state:state.current_state,role:'planner',
          tool_call_id:event.toolCallId,index:0});
      }
    }
    parentCalls.set(event.toolCallId,expected);
  }
  function lifecycle(event) {
    let expected=parentCalls.get(event?.parentToolCallId);
    if(!expected) {
      try { expected=restoreExpected(event); }
      catch(error) { console.warn('knowledge-core lifecycle restore refused: '+error.message); return; }
    }
    if(!expected) return;
    const {root,workflow}=expected;
    try {
      if(event.index!==0 || event.agent!==expected.role || typeof event.id!=='string' || !event.id)
        throw new Error('native lifecycle event differs from expected child identity');
      const ref=parentRef(workflow);
      const previous=read(root,ref,true)?.value;
      const owner=binding(root);
      if(!owner||owner.workflow_id!==workflow||owner.session_sha256!==expected.owner) throw new Error('native lifecycle binding differs from expected owner');
      if(event.status==='started') {
        const state=read(root,owner.state_ref).value;
        const k=pinnedPolicy(root,workflow,state);
        if(state.current_state!==expected.state||entryDigest(state)!==expected.entry||
           (expected.claim && (!samePointer(k.dispatch_claim,expected.claim)||
             !samePointer(k.outstanding_boundary||k.expected_review,expected.boundary)))) throw new Error('native started event differs from current stage/claim');
        if(expected.planWindow) {
          if(!samePointer(k.plan_control_window,expected.planWindow))
            throw new Error('planner start differs from pinned window');
          if(read(root,planLifecycleRef(workflow,expected.planWindow,'terminal'),true))
            throw new Error('planner start after terminal observation');
          planLifecycle(root,workflow,expected.planWindow,'started',{
            contract:'knowledge-plan-control-start/v1',admission:expected.planAdmission,
            child_id:event.id,session_sha256:sessionPathDigest(event.sessionFile)});
        }
        if(expected.claim) {
          if(lifecyclePointer(root,workflow,expected.boundary,'vetoed'))
            throw new Error('started event contradicts native pre-start veto');
          if(lifecyclePointer(root,workflow,expected.boundary,'terminal'))
            throw new Error('started event after terminal observation');
          writeLifecycle(root,workflow,expected.boundary,'started',{
            contract:'knowledge-core-native-start/v1',admission:expected.admission,
            child_id:event.id,session_sha256:sessionPathDigest(event.sessionFile)});
        }
        if(!PARENT_ROLES.has(expected.role)) return;
        const record={contract:'knowledge-core-parent/v1',workflow_id:workflow,owner:expected.owner,
          state:expected.state,role:expected.role,entry:expected.entry,claim:expected.claim,boundary:expected.boundary,
          id:event.id,session_sha256:sessionPathDigest(event.sessionFile),call_id:event.parentToolCallId};
        if(previous) {
          if(JSON.stringify(previous)!==JSON.stringify(record)) throw new Error('conflicting core parent lifecycle');
          return;
        }
        if(safeFile(root,ref,true)!==null) throw new Error('parent evidence already exists');
        const ignored=spawnSync('git',['check-ignore','-q','--',ref],{cwd:root,windowsHide:true});
        const tracked=spawnSync('git',['ls-files','--',ref],{cwd:root,encoding:'utf8',windowsHide:true});
        if(ignored.status!==0||tracked.status!==0||tracked.stdout.trim()!=='')
          throw new Error('parent lifecycle storage must be ignored and untracked');
        const file=path.join(root,ref);
        const fd=fs.openSync(file,'wx',0o600);
        try {fs.writeFileSync(fd,JSON.stringify(record)+'\n');fs.fsyncSync(fd);}
        finally {fs.closeSync(fd);}
      } else if(['completed','failed','aborted'].includes(event.status)) {
        const session=sessionPathDigest(event.sessionFile);
        if(expected.planWindow) {
          const state=read(root,owner.state_ref).value,k=pinnedPolicy(root,workflow,state);
          if(!samePointer(k.plan_control_window,expected.planWindow) ||
             state.current_state!==expected.state || entryDigest(state)!==expected.entry)
            throw new Error('planner terminal differs from current declared window');
          const startedRef=planLifecycleRef(workflow,expected.planWindow,'started');
          const started=read(root,startedRef);
          if(started.value.child_id!==event.id||started.value.session_sha256!==session||
             !samePointer(started.value.admission,expected.planAdmission))
            throw new Error('planner terminal differs from native start');
          planLifecycle(root,workflow,expected.planWindow,'terminal',{
            contract:'knowledge-plan-control-terminal/v1',admission:expected.planAdmission,
            started:{ref:startedRef,sha256:hash(started.raw)},child_id:event.id,session_sha256:session,status:event.status});
        }
        if(expected.claim) {
          const current=read(root,owner.state_ref).value;
          const k=pinnedPolicy(root,workflow,current);
          if(!samePointer(k.dispatch_claim,expected.claim) ||
             !samePointer(k.outstanding_boundary||k.expected_review,expected.boundary))
            throw new Error('terminal event differs from active core claim');
          const start=lifecyclePointer(root,workflow,expected.boundary,'started');
          if(!start) throw new Error('terminal without verified started event remains uncertain');
          const actual=evidence(root,workflow,start);
          if(actual.child_id!==event.id || actual.session_sha256!==session ||
             !samePointer(actual.admission,expected.admission))
            throw new Error('terminal child differs from started invocation');
          writeLifecycle(root,workflow,expected.boundary,'terminal',{
            contract:'knowledge-core-native-terminal/v1',admission:expected.admission,
            started:start,child_id:event.id,session_sha256:session,status:event.status});
        }
        if(previous?.call_id===event.parentToolCallId && previous.id===event.id &&
            previous.session_sha256===session)
          fs.unlinkSync(safeFile(root,ref));
        parentCalls.delete(event.parentToolCallId);
      }
    } catch(error) {
      // No parent authority is fabricated on missing/conflicting lifecycle.
      // Preserve the rejection as diagnostic, never as authority to retry.
      try {
        store(root,workflow,'lifecycle-rejected',{contract:'knowledge-core-lifecycle-rejection/v1',
          workflow_id:workflow,boundary:expected.boundary,claim:expected.claim,
          call_id:event.parentToolCallId,role:expected.role,status:event.status,
          child_id:event.id,reason:String(error.message).slice(0,500)});
      } catch(diagnosticError) {
        console.warn('knowledge-core-lifecycle diagnostic unavailable: '+diagnosticError.message);
      }
      console.warn('knowledge-core-parent: '+error.message);
    }
  }
  function bind(workflow, ctx) {
    if (!ID.test(workflow ?? '') || !ctx?.cwd) throw new Error('canonical workflow identity required');
    const root = fs.realpathSync(ctx.cwd), session = sessionIdentity(ctx);
    const existing = binding(root);
    if (existing && (existing.workflow_id !== workflow || existing.session_sha256 !== session))
      throw new Error('worktree already bound; never silently transfer ownership; requesting_session_sha256='+session);
    const current = read(root, ROOT + workflow + '.json');
    if (!liveCandidate(current.value) || current.value.workflow_id !== workflow)
      throw new Error('binding requires live v6 delivery candidate');
    if (existing) {
      pinnedPolicy(root,workflow,current.value);
      attach(ctx);
      return {status:'already_bound',workflow_id:workflow};
    }
    if (read(root, LEASE, true)) throw new Error('cannot bind over existing lease');
    const file = locate(root);
    bootstrap(root,workflow,current);
    pinnedPolicy(root,workflow,read(root,ROOT+workflow+'.json').value);
    const value = {contract:'knowledge-core-session-binding/v1',workflow_id:workflow,
      state_ref:ROOT+workflow+'.json',workspace:root,session_sha256:session};
    // Provision only at original bind from the operator's startup environment.
    const recoveryKey=process.env.KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY;
    if(recoveryKey) {
      verifyRetirement(recoveryKey,null);
      value.recovery_public_key_sha256=hash(Buffer.from(recoveryKey,'utf8'));
    }
    const fd=fs.openSync(file,'wx',0o600);
    try {fs.writeFileSync(fd,JSON.stringify(value)+'\n');fs.fsyncSync(fd);}
    finally {fs.closeSync(fd);}
    attach(ctx);
    return {status:'bound',workflow_id:workflow};
  }
  function release(workflow, ctx) {
    if (!ID.test(workflow ?? '') || !ctx?.cwd) throw new Error('canonical workflow identity required');
    const root=fs.realpathSync(ctx.cwd), owner=binding(root);
    if(!owner || owner.workflow_id!==workflow || owner.session_sha256!==sessionIdentity(ctx))
      throw new Error('only bound main session may release');
    const current=read(root,owner.state_ref);
    const state=current.value, k=pinnedPolicy(root,workflow,state);
    const statuses={COMPLETED:'completed',DEFERRED:'deferred',CANCELLED:'cancelled'};
    if(state.workflow_id!==workflow || state.workflow_definition_version!==6 || !DELIVERY.has(state.workflow_name) ||
       !TERMINAL.has(state.current_state) || state.status!==statuses[state.current_state] ||
       k.outstanding_boundary || k.expected_review || k.dispatch_claim || k.plan_control_window || read(root,LEASE,true) || read(root,parentRef(workflow),true) || read(root,writerRef(workflow),true))
      throw new Error('verified terminal state and no outstanding core work required');
    const file=locate(root), original=fs.readFileSync(file);
    if(safeFile(root,ROOT+workflow+'-bootstrap.lock',true)) throw new Error('retained bootstrap lock');
    audit(root,workflow);
    if(hash(read(root,owner.state_ref).raw)!==hash(current.raw) ||
        !fs.readFileSync(file).equals(original) || read(root,LEASE,true))
      throw new Error('binding or terminal state changed during release');
    // The shared Python publisher owns the OS advisory guard and CAS check.
    releaseBinding(root,workflow,hash(current.raw),{contract:'knowledge-core-binding-recovery/v1',
      workflow_id:workflow,state_sha256:hash(current.raw),
      binding:{ref:BINDING,sha256:hash(original)},owner:owner.session_sha256});
    if(read(root,BINDING,true)) throw new Error('binding release not durably observed');
    return {status:'released',workflow_id:workflow};
  }
  function guardWrite(event,ctx) {
    if (!ctx?.cwd) return undefined;
    try {
      const root=fs.realpathSync(ctx.cwd), owner=binding(root);
      if(!owner) return undefined;
      // Refuse executor invocations, not task prose or read/compile tools.
      // Same-OS callers can bypass this cooperating hook; it is not a sandbox.
      if(!['task','read','grep','glob','find','ls'].includes(event?.toolName)) {
        const input=event.input||{};
        const commands=[input.command,input.code,input.script,Array.isArray(input.args)?input.args.join(' '):null].filter(x=>typeof x==='string');
        if(commands.some(command=>/(?:^|[\s"'/\\])knowledge_operator_recovery(?:\.py)?["']?\s+["']?(?:recover|commit)(?=[\s"']|$)/.test(command)))
          return fail('local owner recovery requires the operator console command outside agent tools');
      }
      const recovery=read(root,owner.state_ref).value.execution?.project_knowledge?.owner_transfers;
      if(recovery?.length && ctx.agent?.kind==='main' && sessionIdentity(ctx)!==owner.session_sha256 &&
         !['read','grep','glob','find','ls'].includes(event?.toolName))
        return fail('retired main session cannot use mutating tools');
      const reservation=read(root,writerRef(owner.workflow_id),true);
      const writer=reservation?.value;
      if(reservation && (!writer || writer.contract!=='knowledge-core-delegated-writer/v1' ||
          writer.workflow_id!==owner.workflow_id || typeof writer.child_id!=='string' ||
          typeof writer.parent_id!=='string')) return fail('invalid delegated writer reservation');
      // During delegation, only the reserved child can use potentially
      // mutating tools; the existing nested guard further restricts its scope.
      // Unknown tools (including shell and MCP) are not assumed read-only.
      if(writer && !(ctx.agent?.kind==='sub' && ctx.agent.depth===2 &&
                     ctx.agent.id===writer.child_id && ctx.agent.parentId===writer.parent_id &&
                     ctx.agent.name==='worker') &&
          !['read','grep','glob','find','ls'].includes(event?.toolName))
        return fail('exclusive delegated writer active; other sessions are read-only');
      if(!['write','edit'].includes(event?.toolName) || typeof event.input?.path!=='string')
        return undefined;
      const ref=path.relative(root,path.resolve(root,event.input.path)).split(path.sep).join('/');
      if([owner.state_ref,BINDING,LEASE,ROOT+owner.workflow_id+'-core-update.lock',ROOT+owner.workflow_id+'-core-update.guard',parentRef(owner.workflow_id),writerRef(owner.workflow_id)].includes(ref) ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-plan-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-lifecycle-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-writer-terminal-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-intent-provenance-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-publication-rejected-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-artifact-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-transition-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-recovery-authority-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-operator-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-owner-'))
        return fail('bound runtime writes must use guarded publication, not direct write/edit');
    } catch(error) {return fail(error.message);}
    return undefined;
  }
  function before(event, ctx, {commit=true}={}) {
    if (event?.toolName !== 'task') return undefined;
    const items = Array.isArray(event.input?.tasks) ? event.input.tasks : [event.input];
    const marked = items.some(item => typeof item?.task === 'string' && item.task.includes(MARKER));
    if (!ctx?.cwd) return marked ? fail('explicit core task requires workspace identity') : undefined;
    try {
      const owner = binding(ctx.cwd);
      const entry = read(ctx.cwd, LEASE, true);
      if (!owner) {
        if (entry || marked || hasUnboundCandidate(ctx.cwd))
          return fail('live candidate or lease requires explicit core session binding');
        return undefined;
      }
      if (ctx.agent?.kind==='sub') {
        if(ctx.agent.depth!==1) return fail('only a live first-level core parent may delegate');
        const reason=coreNestedReason(ctx.cwd,ctx.agent,ctx.sessionManager?.getSessionFile?.());
        return reason ? fail(reason) : undefined;
      }
      if (ctx.agent?.kind !== 'main' || sessionIdentity(ctx) !== owner.session_sha256)
        return fail('task session is not the bound core owner');
      if(read(ctx.cwd,parentRef(owner.workflow_id),true) || read(ctx.cwd,writerRef(owner.workflow_id),true))
        return fail('another core parent or delegated writer remains live; wait for terminal lifecycle');
      const boundState = read(ctx.cwd,owner.state_ref).value;
      if (!liveCandidate(boundState) || boundState.workflow_id !== owner.workflow_id || boundState.status !== 'running')
        return fail('bound workflow is not running; explicit terminal/recovery review required');
      const boundKnowledge = pinnedPolicy(ctx.cwd,owner.workflow_id,boundState);
      if(owner.recovery_public_key_sha256 && (!boundKnowledge.recovery_authority || evidence(ctx.cwd,owner.workflow_id,boundKnowledge.recovery_authority).contract!=='knowledge-core-recovery-authority/v1'))
        return fail('operator-provisioned recovery authority must be enrolled before first task');
      if (['PRE_IMPLEMENT_TESTING','TESTING'].includes(boundState.current_state)) {
        if (items.length!==1 || items[0]?.agent!==boundState.active_agent)
          return fail('task role or state mismatch: expected '+boundState.active_agent+' for '+boundState.current_state);
        if (boundKnowledge.dispatch_claim)
          return fail('outstanding claimed tester boundary requires reconciliation before redispatch');
        const token=boundState.execution?.dispatch_return?.cycle_token;
        const stage=boundState.execution?.stage_clock;
        const envelope=read(ctx.cwd,ROOT+owner.workflow_id+'-evidence/tester-dispatch-envelope.json',true)?.value;
        if(!token || stage?.state!==boundState.current_state || stage.returned_at ||
           boundState.execution.dispatch_return.last_verdict==='delivered' ||
           envelope?.cycle_token!==token || envelope?.current_state!==boundState.current_state ||
           envelope?.workflow_id!==owner.workflow_id || envelope?.agent!=='tester')
          return fail('open the current tester stage before arm and claim');
      }
      if (CORE.has(boundState.current_state)) {
        const last=boundState.history?.at(-1);
        if(last?.to_state!==boundState.current_state || !last.ordinary_decision)
          return fail('core stage must enter through guarded transition publication');
        const decision=evidence(ctx.cwd,owner.workflow_id,last.ordinary_decision);
        if(decision?.contract!=='orchestrator-transition-decision/v1' || decision.workflow_id!==owner.workflow_id ||
           decision.to_state!==boundState.current_state || decision.from_state!==last.from_state ||
           decision.event!==last.event || decision.guard!==last.guard)
          return fail('ordinary transition decision differs from current stage');
      }
      if (!entry) {
        if (marked || CORE.has(boundState.current_state) || boundKnowledge.outstanding_boundary ||
            boundKnowledge.expected_review || boundKnowledge.dispatch_claim ||
            items.some(item=>['implementer','tester','code_reviewer','worker'].includes(item?.agent)))
          return fail('core dispatch requires armed boundary even without marker');
        if (items.length !== 1 || (items[0]?.agent !== boundState.active_agent &&
            !['thinker','uiux_designer'].includes(items[0]?.agent)) ||
            (boundKnowledge.intent && items[0]?.agent === 'explorer'))
          return fail('support task requires current stage owner and safe write scope');
        if(boundKnowledge.plan_control_window || (boundKnowledge.contract_profile==='knowledge-core/b4-v1' &&
            PLAN_STATES.has(boundState.current_state) && items[0]?.agent==='planner')) {
          const window=boundKnowledge.plan_control_window;
          if(!window||items[0]?.agent!=='planner') return fail('exact planner window required');
          const v=evidence(ctx.cwd,owner.workflow_id,window);
          if(v.contract!=='knowledge-plan-control-window/v1'||v.workflow_id!==owner.workflow_id||
             v.native_owner!==owner.session_sha256||v.declaration?.state!==boundState.current_state||
             v.declaration?.entry_sequence!==(boundState.history||[]).length||
             !samePointer(v.policy,boundKnowledge.policy)||
             !DISPATCH.test(v.dispatch_id??'')||
             typeof items[0].task!=='string'||
             items[0].task.split(/\r?\n/).filter(line=>line.startsWith(PLAN_MARKER)).join('\n')!==PLAN_MARKER+v.dispatch_id+' '+window.sha256)
            return fail('planner task differs from predeclared window');
          if(read(ctx.cwd,planLifecycleRef(owner.workflow_id,window,'admitted'),true))
            return fail('planner window already admitted; reconcile before another task');
          const current=read(ctx.cwd,owner.state_ref);
          if(!isDeepStrictEqual(current.value,boundState)) return fail('planner state changed during admission');
          verifyPlanner(ctx.cwd,owner.workflow_id,window,hash(current.raw),owner.session_sha256);
          if(hash(read(ctx.cwd,owner.state_ref).raw)!==hash(current.raw))
            return fail('planner state changed during writer validation');
        }
        if(commit && items[0]?.agent===boundState.active_agent) expectParent(event,ctx,owner,boundState);
        return undefined;
      }
      if (entry.value.workflow_id !== owner.workflow_id) return fail('lease belongs to another workflow');
      const lease = entry.value;
      if (lease?.contract !== 'knowledge-core-worktree-lease/v1' || !ID.test(lease.workflow_id ?? ''))
        return fail('unusable worktree lease');
      if (ctx.agent?.kind !== 'main' || !ctx.sessionManager?.getSessionFile?.() ||
          typeof event.toolCallId !== 'string' || !event.toolCallId.trim() || items.length !== 1)
        return fail('one identified main task required while worktree is leased');
      const workflow = lease.workflow_id;
      const boundary = evidence(ctx.cwd, workflow, lease.boundary);
      const current = read(ctx.cwd, ROOT + workflow + '.json');
      const state = current.value;
      const k = state?.execution?.project_knowledge;
      if (state?.workflow_id !== workflow || state.workflow_definition_version !== 6 ||
          !['wf_feature_development','wf_bug_resolving','wf_quick_update'].includes(state.workflow_name) ||
          state.status !== 'running' || k?.mode !== 'knowledge-v2' ||
          k.adoption_ref !== 'workflow-definition:6/default-knowledge-v2' ||
          Object.hasOwn(k, 'native_guard') || Object.hasOwn(k, 'native_adoption_ref') || k.dispatch_claim)
        return fail('candidate state or active claim unavailable');
      const key = boundary.contract === 'knowledge-core-review-boundary/v1' ? 'expected_review' : 'outstanding_boundary';
      const active = k[key];
      if (!['knowledge-core-boundary/v1','knowledge-core-review-boundary/v1'].includes(boundary.contract) ||
          active?.ref !== lease.boundary.ref || active?.sha256 !== lease.boundary.sha256 ||
          k[key === 'expected_review' ? 'outstanding_boundary' : 'expected_review'] ||
          boundary.workflow_id !== workflow || boundary.state !== state.current_state ||
          boundary.role !== state.active_agent || boundary.intent_digest !== k.intent?.sha256 ||
          (k.recovery_authority && (boundary.native_owner!==owner.session_sha256 || boundary.owner_epoch!==(k.owner_transfers||[]).length)) ||
          !DISPATCH.test(boundary.dispatch_id ?? ''))
        return fail('lease and current outstanding boundary differ');
      const item = items[0];
      const expected = MARKER + boundary.dispatch_id + ' ' + active.sha256;
      if (item?.agent !== boundary.role || typeof item.task !== 'string' ||
          item.task.split(/\r?\n/).filter(line => line.startsWith(MARKER)).join('\n') !== expected)
        return fail('task role or exact boundary marker mismatch');
      if(!commit) return undefined;
      const claim = store(ctx.cwd, workflow, 'claim', { contract: 'knowledge-core-dispatch-claim/v1',
        workflow_id: workflow, boundary: active, dispatch_id: boundary.dispatch_id,
        intent_digest: boundary.intent_digest });
      const request = store(ctx.cwd, workflow, 'request', { boundary: active, claim });
      try {
        run(ctx.cwd, workflow, hash(current.raw), request);
        const persisted = read(ctx.cwd, ROOT + workflow + '.json').value.execution?.project_knowledge?.dispatch_claim;
        if (!samePointer(persisted,claim)) throw new Error('durable claim publication unavailable');
        expectParent(event,ctx,owner,state,claim,active);
        return undefined;
      } catch(error) {
        // Only this synchronous admission veto is positive pre-start evidence.
        // A later hook denial or absent callback remains uncertain.
        try {
          const now=read(ctx.cwd,ROOT+workflow+'.json').value;
          const nk=pinnedPolicy(ctx.cwd,workflow,now);
          if(samePointer(nk.dispatch_claim,claim) && samePointer(nk.outstanding_boundary||nk.expected_review,active) &&
             !lifecyclePointer(ctx.cwd,workflow,active,'admitted') &&
             !lifecyclePointer(ctx.cwd,workflow,active,'started') &&
             !lifecyclePointer(ctx.cwd,workflow,active,'terminal')) {
            writeLifecycle(ctx.cwd,workflow,active,'vetoed',{
              contract:'knowledge-core-native-veto/v1',workflow_id:workflow,boundary:active,claim,
              dispatch_id:boundary.dispatch_id,role:boundary.role,state:boundary.state,
              owner:owner.session_sha256,tool_call_id:event.toolCallId,index:0,
              reason:String(error.message).slice(0,500)});
          }
          store(ctx.cwd,workflow,'claim-rejected',{contract:'knowledge-core-claim-rejection/v1',
            workflow_id:workflow,boundary:active,claim,reason:String(error.message).slice(0,500)});
        } catch(diagnosticError) {
          console.warn('knowledge-core claim diagnostic unavailable: '+diagnosticError.message);
        }
        return fail(error.message);
      }
    } catch (error) { return fail(error.message); }
  }
  return { before, bind, release, guardWrite, lifecycle, attach };
}
