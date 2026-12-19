/** Workflow/boundary-scoped admission with durable session selection.
 * Detach never transfers authority. These are cooperating guards, not a sandbox.
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { isDeepStrictEqual } from 'node:util';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { verifyRetirement } from './knowledge_recovery_signature.mjs';
import { selectionHead, associationSelected, bindingIdentity, publishSelection, reserveBinding, checkBindingSelection, unsettledSelection, detachedHolds } from './advisor-session.mjs';
import { findBoundLedger } from './advisor-reconciliation-core.mjs';
import { advisorEnrollmentIssues } from './advisor-reconciliation-enforcement.mjs';

const ROOT = '.agents/orchestration/runtime/';
const LEASE = ROOT + '.knowledge-core-worktree-lease.json';
const BINDING = ROOT + '.knowledge-core-session-binding.json';
const OCCUPANT = ROOT + '.knowledge-core-worktree-occupant.json';
const DELIVERY = new Set(['wf_feature_development','wf_bug_resolving','wf_quick_update']);
const TERMINAL = new Set(['COMPLETED','DEFERRED','CANCELLED']);
const CORRECTION_MARKER = 'KNOWLEDGE_CORE_CORRECTION ';
const S_PROFILE = 'knowledge-core/flex-v2';
const CORRECTION_BOUNDARY = 'knowledge-core-correction-boundary/v1';
const CORE = new Set(['PREPARE_CODEBASE','PRE_IMPLEMENT_TESTING','IMPLEMENTATION','TESTING','REMEDIATION','CODE_REVIEW']);
const liveCandidate = state => state?.workflow_definition_version === 6 && DELIVERY.has(state.workflow_name) && !TERMINAL.has(state.current_state);
function sessionPathDigest(file) {
  if (typeof file !== 'string' || !path.isAbsolute(file))
    throw new Error('actual session file required');
  let canonical;
  // Expand 8.3 short names like Python os.path.realpath.
  try { canonical = fs.realpathSync.native(file); }
  catch { throw new Error('session file unavailable'); }
  if (!fs.statSync(canonical).isFile()) throw new Error('session file unavailable');
  return hash(Buffer.from(canonical));
}
function sessionIdentity(ctx) {
  const file = ctx.sessionManager?.getSessionFile?.();
  if (ctx.agent?.kind !== 'main' || typeof file !== 'string' || !path.isAbsolute(file))
    throw new Error('actual main session file required');
  return sessionPathDigest(file);
}
function bindingRef(workflow) { return ROOT+workflow+'-evidence/core-session-binding.json'; }
function retainedBinding(root,workflow) {
  const own=read(root,bindingRef(workflow),true);
  if(own) return own;
  const legacy=read(root,BINDING,true);
  return legacy?.value.workflow_id===workflow ? legacy : null;
}
const selectedWorkflows = new Map();
function workflowOwner(root, workflow, session) {
  return {workflow_id:workflow,state_ref:ROOT+workflow+'.json',session_sha256:session};
}
// A binding verification error is skipped only when the retained binding itself proves the
// workflow unrelated: a readable, well-formed, explicit foreign `session_sha256` digest and no
// owner-transfer/recovery lineage that could move ownership. A missing or malformed identity,
// unreadable bytes, this session's own digest or any transferable lineage refuses.
function potentiallyOwned(root, workflow, session) {
  try {
    const retained=retainedBinding(root,workflow);
    if(!retained) return false;
    const owner=retained.value?.session_sha256;
    if(typeof owner!=='string' || !SHA.test(owner) || owner===session) return true;
    // hasLineage applies the authoritative shape validation: malformed lineage (including
    // falsy values such as `recovery_authority: null`) throws and is treated as owned below.
    return hasLineage(workflow,read(root,ROOT+workflow+'.json').value.execution?.project_knowledge);
  } catch { return true; }
}
// `tolerant` is used for selection reconstruction (see potentiallyOwned).
function coreAssociations(root, ctx, tolerant = false) {
  const session = sessionIdentity(ctx), matches = [];
  const dir = path.join(root, ROOT);
  if (!fs.existsSync(dir)) return matches;
  for (const name of fs.readdirSync(dir)) {
    if (!/^[A-Za-z0-9_-]{1,80}\.json$/.test(name)) continue;
    const workflow = name.slice(0,-5);
    try {
      const retained = retainedBinding(root, workflow);
      if (!retained) continue;
      const state = read(root, ROOT+name).value;
      if (verifiedBindingOwner(root, workflow, state) !== session) continue;
      matches.push({ ...workflowOwner(root,workflow,session), root:fs.realpathSync(root),
        raw_session_path:ctx.sessionManager.getSessionFile(), terminal:TERMINAL.has(state.current_state),
        proof:{side:'core',identity:bindingIdentity('core',workflow,session),
          evidence:{ref:read(root,bindingRef(workflow),true)?bindingRef(workflow):BINDING,sha256:hash(retained.raw)}} });
    } catch(error) {
      if(!tolerant || potentiallyOwned(root,workflow,session)) throw error;
    }
  }
  return matches;
}
// Owner lineage is verified by the Python reader, which also reads authority, trust-choice,
// retirement, retained-snapshot and transfer evidence whose complete dependency set is not
// derivable here, so ownership and terminal-audit results are never memoized: every
// discovery, owner check and release audit re-verifies from current bytes.
// A missing binding alone does not establish verified release.
// Owners rebuilt from legacy provenance (not published by an explicit bind in this process).
const reconstructedOwners = new WeakSet();
function releaseSettled(root, workflow, state, audit) {
  if(!TERMINAL.has(state.current_state)) return false;
  if(pendingControls(root,workflow)) return false;
  try { audit(root,workflow); } catch { return false; }
  return true;
}
function needsTakeoverBind(root,owner,binding) {
  const latest=read(root,owner.state_ref).value.execution?.project_knowledge?.owner_transfers?.at(-1);
  if(!latest || evidence(root,owner.workflow_id,latest).contract!=='knowledge-core-bind-takeover/v1') return false;
  if(binding!==owner.workflow_id || pendingControls(root,owner.workflow_id))
    throw new Error('committed takeover requires cleanup and explicit rebind');
  return true;
}
function selectedOwnerWith(root, ctx, audit, {releasing=false,binding=null}={}) {
  if(ctx?.agent?.kind!=='main'||!ctx.sessionManager?.getSessionFile?.()) return null;
  // An unavailable actual session file selects nothing (as before slice 2); protected
  // operations and marked tasks still fail closed on their own identity checks.
  let session;
  try { session=sessionIdentity(ctx); } catch { return null; }
  const publishedCore=new Set();
  const head=selectionHead(root,session,publishedCore),key=fs.realpathSync(root)+'\0'+session,cached=selectedWorkflows.get(key)??null;
  if(!head) {
    if(cached && reconstructedOwners.has(cached)) return cached;
    // No durable head (legacy binding, or process restart): reconstruct only from a uniquely
    // proven core binding owned by this exact session. Never derive it from cwd; ambiguity
    // refuses rather than guesses.
    // Every unreleased match counts (a terminal workflow with a retained binding is unreleased).
    const candidates=coreAssociations(root,ctx,true);
    if(!candidates.length) return null;
    if(candidates.length>1) throw new Error('ambiguous legacy core association; explicit detach or recovery required');
    const {proof,terminal,...owner}=candidates[0];
    // A takeover CAS can outlive its process before cleanup or selection.
    if(needsTakeoverBind(root,owner,binding)) return null;
    selectedWorkflows.set(key,owner);
    reconstructedOwners.add(owner);
    return owner;
  }
  if(head.value.action!=='bind' || !head.value.bindings.some(b=>b.side==='core')) {
    selectedWorkflows.delete(key);
    // A detach or advisor-only head can predate the takeover CAS. Distinguish
    // that crash window from a deliberate detach after a successful bind.
    for(const owner of coreAssociations(root,ctx,true))
      if(!publishedCore.has(owner.workflow_id)) needsTakeoverBind(root,owner,binding);
    return null;
  }
  const workflow=head.value.workflow_id;
  const owner=cached?.workflow_id===workflow ? cached
    : {...workflowOwner(root,workflow,session),root:fs.realpathSync(root),raw_session_path:ctx.sessionManager.getSessionFile()};
  if(!releasing && !retainedBinding(root,workflow)) {
    const current=read(root,owner.state_ref);
    if(releaseSettled(root,workflow,current.value,audit)) {
      selectedWorkflows.delete(key);
      return null;
    }
  }
  selectedWorkflows.set(key,owner);
  return owner;
}
const selectedOwner = (root, ctx) => selectedOwnerWith(root, ctx, verifyTerminal);
function rawSelection(root, ctx) {
  const raw = ctx.sessionManager?.getSessionFile?.();
  return [...selectedWorkflows.values()].find(value => value.root === fs.realpathSync(root) && value.raw_session_path === raw) ?? null;
}
function pendingControls(root,workflow) {
  return [ROOT+workflow+'-bootstrap.lock',ROOT+workflow+'-core-update.lock',parentRef(workflow),writerRef(workflow)]
    .some(ref=>safeFile(root,ref,true));
}
function sameDirectory(a,b) {
  if(typeof a!=='string'||typeof b!=='string'||!path.isAbsolute(a)||!path.isAbsolute(b)) return false;
  if(a===b) return true;
  if(process.platform!=='win32') return false;
  try {
    const left=fs.statSync(a,{bigint:true}),right=fs.statSync(b,{bigint:true});
    return left.isDirectory()&&right.isDirectory()&&left.ino!==0n&&
      left.ino===right.ino&&left.dev===right.dev;
  } catch { return false; }
}
// Reuse the authoritative Python owner-lineage reader only for enrolled
// workflows. Never derive a new owner from a cached selection or a raw transfer.
// Returns whether the knowledge block carries owner lineage. Malformed lineage (non-array
// owner_transfers, a non-pointer entry, or a present but non-pointer recovery_authority)
// throws so callers fail closed instead of treating it as "no lineage".
function hasLineage(workflow, k) {
  if(k===undefined || k===null) return false;
  if(typeof k!=='object' || Array.isArray(k)) throw new Error('invalid project knowledge');
  const pointer=v=>v!==null && typeof v==='object' && !Array.isArray(v) &&
    Object.keys(v).sort().join()==='ref,sha256' && typeof v.ref==='string' &&
    v.ref.startsWith(ROOT+workflow+'-evidence/') && SHA.test(v.sha256);
  const transfers=Object.hasOwn(k,'owner_transfers');
  if(transfers && (!Array.isArray(k.owner_transfers) || !k.owner_transfers.every(pointer)))
    throw new Error('invalid owner transfer lineage');
  const authority=Object.hasOwn(k,'recovery_authority');
  if(authority && !pointer(k.recovery_authority))
    throw new Error('invalid recovery authority lineage');
  return authority || (transfers && k.owner_transfers.length>0);
}
function verifiedBindingOwner(root, workflow, state) {
  const k=state.execution?.project_knowledge;
  const lineage=hasLineage(workflow,k);
  const advisorIssues=advisorEnrollmentIssues(root,state);
  if(advisorIssues.length) throw new Error(advisorIssues.join(','));
  const retained=retainedBinding(root,workflow);
  if(!retained) throw new Error('original durable binding required');
  const identity=retained.value;
  if(identity.contract!=='knowledge-core-session-binding/v1'||identity.workflow_id!==workflow||
     identity.state_ref!==ROOT+workflow+'.json'||!sameDirectory(identity.workspace,root)||!SHA.test(identity.session_sha256??''))
    throw new Error('invalid per-workflow session provenance');
  if(!lineage) return identity.session_sha256;
  const current=read(root,ROOT+workflow+'.json');
  if(!isDeepStrictEqual(current.value,state)) throw new Error('owner state changed during admission');
  const scripts=path.dirname(fileURLToPath(import.meta.url));
  const code='import sys,json; from pathlib import Path; sys.path.insert(0,sys.argv[1]); from knowledge_lifecycle import current_binding; r=current_binding(Path(sys.argv[2]),sys.argv[3]); print(json.dumps(r["session_sha256"]))';
  const args=['-B','-c',code,scripts,root,workflow];
  let result=spawnSync('python',args,{cwd:root,encoding:'utf8',windowsHide:true,timeout:45000});
  if(result.error?.code==='ENOENT' && process.platform!=='win32')
    result=spawnSync('python3',args,{cwd:root,encoding:'utf8',timeout:45000});
  if(result.error||result.status!==0) throw new Error('verified owner lineage unavailable');
  const owner=JSON.parse(result.stdout);
  if(!SHA.test(owner??'')||hash(read(root,ROOT+workflow+'.json').raw)!==hash(current.raw))
    throw new Error('owner state changed during admission');
  return owner;
}
function requireCurrentOwner(root, workflow, state, session) {
  const k=state.execution?.project_knowledge;
  if(k?.contract_profile!=='knowledge-core/harness-v1' && !hasLineage(workflow,k))
    return;
  if(verifiedBindingOwner(root,workflow,state)!==session)
    throw new Error('foreign or retired owner; use knowledge_core_bind from an eligible main session');
}
function boundaryOwner(root, items, session) {
  const lines=items.flatMap(item=>typeof item?.task==='string'?item.task.split(/\r?\n/).filter(line=>line.startsWith(MARKER)):[]);
  if(lines.length!==1) throw new Error('one exact core boundary marker required');
  const match=/^KNOWLEDGE_CORE_BOUNDARY ([A-Za-z0-9][A-Za-z0-9._:-]{0,127}) ([a-f0-9]{64})$/.exec(lines[0]);
  if(!match) throw new Error('invalid core boundary marker');
  const dir=path.join(fs.realpathSync(root),ROOT),matches=[];
  for(const item of fs.readdirSync(dir,{withFileTypes:true})) {
    if(!item.isFile()||!/^[A-Za-z0-9_-]{1,80}\.json$/.test(item.name)) continue;
    let state;
    try {state=read(root,ROOT+item.name).value;} catch {continue;}
    const k=state.execution?.project_knowledge,active=k?.outstanding_boundary||k?.expected_review;
    if(!liveCandidate(state)||active?.sha256!==match[2]) continue;
    const b=evidence(root,state.workflow_id,active);
    if(b.dispatch_id!==match[1]) continue;
    matches.push(workflowOwner(root,state.workflow_id,b.native_owner??session));
  }
  if(matches.length!==1) throw new Error('exact workflow boundary unavailable or ambiguous');
  return matches[0];
}
function parentOwner(root,agent) {
  if(agent?.kind!=='sub') return null;
  let owner=null;
  const dir=path.join(fs.realpathSync(root),ROOT);
  if(!fs.existsSync(dir)) return null;
  for(const item of fs.readdirSync(dir,{withFileTypes:true})) {
    if(!item.isDirectory()||!item.name.endsWith('-evidence')) continue;
    let record;
    try {record=read(root,ROOT+item.name+'/core-parent-live.json',true)?.value;} catch {continue;}
    if(record && (agent.id===record.id || agent.parentId===record.id || agent.id?.startsWith(record.id+'.'))) {
      if(owner || item.name!==record.workflow_id+'-evidence') throw new Error('ambiguous core parent identity');
      owner=workflowOwner(root,record.workflow_id,record.owner);
    }
  }
  return owner;
}
// A tester is never a delegation parent. Discover its workflow from native
// start evidence, not from the requested path (which could be foreign).
function testerArtifactOwner(root,ctx) {
  const dir=path.join(root,ROOT);
  if(!fs.existsSync(dir)) return null;
  let owner=null;
  for(const item of fs.readdirSync(dir,{withFileTypes:true})) {
    if(!item.isFile() || !/^[A-Za-z0-9_-]{1,80}\.json$/.test(item.name)) continue;
    let state;
    try {state=read(root,ROOT+item.name).value;} catch {continue;}
    const workflow=item.name.slice(0,-5),active=state?.execution?.project_knowledge?.outstanding_boundary;
    if(!liveCandidate(state) || state.active_agent!=='tester' || !evidencePointer(active)) continue;
    const start=read(root,lifecycleRef(workflow,active,'started'),true)?.value;
    if(!start || start.child_id!==ctx.agent.id ||
       start.session_sha256!==sessionPathDigest(ctx.sessionManager?.getSessionFile?.())) continue;
    if(owner) throw new Error('ambiguous native tester identity');
    owner=workflowOwner(root,workflow,evidence(root,workflow,active).native_owner);
  }
  return owner;
}
function evidencePointer(ptr) {
  return ptr && Object.keys(ptr).sort().join()==='ref,sha256' &&
    typeof ptr.ref==='string' && ptr.ref.trim() && typeof ptr.sha256==='string' && SHA.test(ptr.sha256);
}

function pinnedPolicy(root, workflow, state) {
  const k = state.execution?.project_knowledge;
  if (k && Object.hasOwn(k,'contract_profile') && !['knowledge-core/harness-v1',S_PROFILE].includes(k.contract_profile))
    throw new Error('unsupported explicit core contract profile; compatible reader required');
  if (k?.mode !== 'knowledge-v2' || k.adoption_ref !== 'workflow-definition:6/default-knowledge-v2' ||
      Object.hasOwn(k,'native_guard') || Object.hasOwn(k,'native_adoption_ref') ||
      k.policy?.ref !== ROOT + workflow + '-evidence/knowledge-policy.json')
    throw new Error('checked core bootstrap required');
  evidence(root, workflow, k.policy);
  if (['plan_control_window','plan_control_registration','plan_control_history','plan_control_snapshots','plan_control_recoveries'].some(key=>Object.hasOwn(k,key)))
    throw new Error('unsupported planning control evidence');
  if (k.contract_profile!==S_PROFILE) {
    if (['tester_open','tester_abandonments'].some(key=>Object.hasOwn(k,key)))
      throw new Error('tester retirement evidence requires explicit S profile');
    if (['correction_head','deferred_obligations'].some(key=>Object.hasOwn(k,key)))
      throw new Error('correction head and deferred obligations require explicit S profile');
    if (['retry_policy','retry_policy_ref','retry_extensions'].some(key=>Object.hasOwn(k,key)))
      throw new Error('retry accounting cannot mix with legacy profiles');
  } else {
    if (Object.hasOwn(k,'worktree_identity'))
      throw new Error('S profile cannot mix with Harness or native ownership');
    if (Object.hasOwn(k,'correction_head') && !evidencePointer(k.correction_head))
      throw new Error('correction head must be an evidence pointer');
    if (Object.hasOwn(k,'deferred_obligations') && (!k.correction_head || !Array.isArray(k.deferred_obligations) ||
        k.deferred_obligations.some(row=>!evidencePointer(row?.boundary)||!evidencePointer(row?.proof))))
      throw new Error('invalid deferred obligations projection');
    if (Object.hasOwn(k,'retry_extensions') && (!Array.isArray(k.retry_extensions) || !k.retry_extensions.every(evidencePointer)))
      throw new Error('invalid retry extension pointers');
    const pin=k.retry_policy;
    if (pin?.contract!=='knowledge-core-retry-policy/v2' || pin.profile!==S_PROFILE || pin.workflow_id!==workflow ||
        pin.workflow_name!==state.workflow_name || !samePointer(pin.knowledge_policy,k.policy))
      throw new Error('missing or foreign pinned retry policy');
    if (k.retry_policy_ref?.ref!==ROOT+workflow+'-evidence/core-retry-policy.json')
      throw new Error('missing canonical S policy snapshot');
    if (!isDeepStrictEqual(evidence(root,workflow,k.retry_policy_ref),pin))
      throw new Error('S policy differs from immutable bootstrap snapshot');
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
const stopFenceRef = workflow => ROOT+workflow+'-evidence/core-stop-fence-'+hash(workflow)+'.json';
const STAGE_ARTIFACT_NAMES = {
  PREPARE_CODEBASE:['codebase-preparation.json','compile-validation.json','reconciliation-report.json'],
  PRE_IMPLEMENT_TESTING:['pre-test-report.md','base-spec-test-manifest.json'],
  IMPLEMENTATION:['implementation-report.json'],
  TESTING:['test-report.json'],
  CODE_REVIEW:['review-report.json'],
  REMEDIATION:['remediation-report.json','implementation-report.json'],
};
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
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

function requireOrdinaryEntry(root,workflow,state) {
  const last=state.history?.at(-1);
  if(last?.to_state!==state.current_state || !last.ordinary_decision)
    throw new Error('core stage must enter through guarded transition publication');
  const decision=evidence(root,workflow,last.ordinary_decision);
  if(decision?.contract!=='orchestrator-transition-decision/v1' || decision.workflow_id!==workflow ||
     decision.to_state!==state.current_state || decision.from_state!==last.from_state ||
     decision.event!==last.event || decision.guard!==last.guard)
    throw new Error('ordinary transition decision differs from current stage');
}

function openTesterCycle(root,workflow,state) {
  const returned=state.execution?.dispatch_return,token=returned?.cycle_token;
  const stage=state.execution?.stage_clock;
  const envelope=read(root,ROOT+workflow+'-evidence/tester-dispatch-envelope.json',true)?.value;
  if(typeof token!=='string' || !token.trim() || stage?.state!==state.current_state || stage.returned_at!=null ||
     returned.last_verdict==='delivered' || envelope?.cycle_token!==token ||
     envelope?.current_state!==state.current_state || envelope?.workflow_id!==workflow || envelope?.agent!=='tester')
    throw new Error('open the current tester stage before arm and claim');
  return token;
}

function liveTester(root,owner,state,claim) {
  const workflow=owner.workflow_id,k=pinnedPolicy(root,workflow,state);
  const active=k.outstanding_boundary,boundary=evidence(root,workflow,active);
  if(!liveCandidate(state) || state.workflow_id!==workflow || k.expected_review || k.correction_boundary ||
     k.correction_claim || !['PRE_IMPLEMENT_TESTING','TESTING'].includes(state.current_state) ||
     boundary.contract!=='knowledge-core-boundary/v1' || boundary.workflow_id!==workflow ||
     boundary.role!=='tester' || typeof boundary.dispatch_id!=='string' || !DISPATCH.test(boundary.dispatch_id) ||
     !SHA.test(boundary.intent_digest??'') || boundary.intent_digest!==k.intent?.sha256 ||
     !Array.isArray(state.history) || boundary.entry_sequence!==state.history.length ||
     (k.recovery_authority && boundary.owner_epoch!==(k.owner_transfers||[]).length) ||
     !isDeepStrictEqual(claim,{contract:'knowledge-core-dispatch-claim/v1',workflow_id:workflow,
       boundary:active,dispatch_id:boundary.dispatch_id,intent_digest:boundary.intent_digest}))
    throw new Error('ordinary tester claim differs from current dispatch');
  requireOrdinaryEntry(root,workflow,state);
  if(k.contract_profile===S_PROFILE && (k.tester_open?.entry_sequence!==boundary.entry_sequence ||
     k.tester_open.native_owner!==boundary.native_owner || !isDeepStrictEqual(k.tester_open.intent,k.intent) ||
     !isDeepStrictEqual(k.tester_open.intent_provenance,boundary.intent_provenance) ||
     !isDeepStrictEqual(k.tester_open.approval,state.approval) ||
     !isDeepStrictEqual(k.correction_head??null,boundary.correction_head)))
    throw new Error('tester dispatch differs from current S frontier');
  if(state.execution.dispatch_return?.status!=='waiting' ||
     openTesterCycle(root,workflow,state)!==boundary.tester_cycle_token ||
     (boundary.tester_plan && !isDeepStrictEqual(boundary.tester_plan,state.execution.dispatch_return.plan)))
    throw new Error('tester dispatch differs from open cycle');
  if(lifecyclePointer(root,workflow,active,'terminal') || lifecyclePointer(root,workflow,active,'vetoed'))
    throw new Error('tester dispatch already terminal or vetoed');
  const admission=lifecyclePointer(root,workflow,active,'admitted');
  const a=evidence(root,workflow,admission);
  const start=read(root,lifecycleRef(workflow,active,'started')).value;
  if(typeof a.tool_call_id!=='string' || !a.tool_call_id.trim() ||
     !isDeepStrictEqual(a,{contract:'knowledge-core-native-admission/v1',workflow_id:workflow,
       boundary:active,claim:k.dispatch_claim,dispatch_id:boundary.dispatch_id,role:boundary.role,
       state:boundary.state,owner:owner.session_sha256,tool_call_id:a.tool_call_id,index:0}) ||
     typeof start.child_id!=='string' || !start.child_id.trim() ||
     !isDeepStrictEqual(start,{contract:'knowledge-core-native-start/v1',admission,
       child_id:start.child_id,session_sha256:start.session_sha256}))
    throw new Error('tester native admission or start differs from current claim');
  return {boundary,record:{id:start.child_id,role:boundary.role,session_sha256:start.session_sha256}};
}

function requireDispatchArtifactAllocation(root,owner,ref,ctx) {
  const state=read(root,owner.state_ref).value;
  const workflow=owner.workflow_id, k=state.execution?.project_knowledge;
  const active=k?.outstanding_boundary||k?.expected_review;
  if(!active || !k?.dispatch_claim || state.status!=='running')
    throw new Error('runtime artifact write requires an active claimed dispatch');
  // Native first-level execution identity, not merely the workflow owner or
  // a descendant of the parent ID, grants the dispatch's output allocation.
  const claim=evidence(root,workflow,k.dispatch_claim);
  const {record,boundary}=state.active_agent==='tester'
    ? liveTester(root,owner,state,claim) : liveParent(root,owner,state);
  if(ctx.agent?.kind!=='sub' || ctx.agent.depth!==1 ||
     ctx.agent.id!==record.id || ctx.agent.name!==record.role ||
     sessionPathDigest(ctx.sessionManager?.getSessionFile?.())!==record.session_sha256)
    throw new Error('runtime artifact write requires exact live dispatch actor');
  if(claim.contract!=='knowledge-core-dispatch-claim/v1' ||
     claim.workflow_id!==workflow || !samePointer(claim.boundary,active) ||
     claim.dispatch_id!==boundary.dispatch_id || boundary.state!==state.current_state ||
     boundary.role!==state.active_agent || boundary.native_owner!==owner.session_sha256)
    throw new Error('artifact dispatch/claim/owner identity differs');
  const prefix=ROOT+workflow+'-evidence/';
  const names=STAGE_ARTIFACT_NAMES[boundary.state];
  if(!names) throw new Error('unknown artifact stage');
  const a=boundary.artifact_allocation;
  // Rebuild only the pinned version: retained tester v1 never gains the sidecar.
  const sidecar=boundary.role==='tester' && a?.contract==='knowledge-core-dispatch-artifact-allocation/v2';
  const expected=(sidecar?[...names,'cycle-state.json']:names).map(name=>prefix+name).sort();
  const scratch=prefix+'dispatch-'+hash(Buffer.from(boundary.dispatch_id))+'/';
  if(!a || (!sidecar && a.contract!=='knowledge-core-dispatch-artifact-allocation/v1') ||
     a.workflow_id!==workflow || a.dispatch_id!==boundary.dispatch_id ||
     a.state!==boundary.state || a.role!==boundary.role ||
     !Array.isArray(a.exact_paths) || JSON.stringify(a.exact_paths)!==JSON.stringify(expected) ||
     a.scratch_namespace!==scratch ||
     Object.keys(a).sort().join(',')!=='contract,dispatch_id,exact_paths,role,scratch_namespace,state,workflow_id')
    throw new Error('missing or mismatched immutable artifact allocation');
  if(!expected.includes(ref) && !ref.startsWith(scratch))
    throw new Error('runtime artifact not allocated to active dispatch');
}

function requireRuntimeArtifactMembership(root,workflow,ref) {
  // Path ownership and Git membership only: not authorization to mutate any
  // particular artifact. Existing role, correction and protected-write checks
  // remain authoritative. Use literal pathspec for tracked membership.
  if(!ref.startsWith(ROOT+workflow+'-evidence/'))
    throw new Error('runtime artifact must belong to the bound workflow');
  safeFile(root,ref,true);
  const ignored=spawnSync('git',['check-ignore','-q','--',ref],{cwd:root,windowsHide:true});
  const tracked=spawnSync('git',['ls-files','-z','--',':(literal)'+ref],{cwd:root,encoding:'utf8',windowsHide:true});
  if(ignored.status!==0 || tracked.status!==0 || tracked.stdout!=='')
    throw new Error('runtime artifact storage must be ignored and untracked: '+ref);
}

function read(root, ref, missing = false) {
  const file = safeFile(root, ref, missing);
  if (file === null) return null;
  const raw = fs.readFileSync(file);
  return { raw, value: JSON.parse(raw.toString('utf8')) };
}

function evidence(root, workflow, ptr) {
  if (!evidencePointer(ptr) || !ptr.ref.startsWith(ROOT + workflow + '-evidence/'))
    throw new Error('invalid evidence pointer');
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

function publish(root, workflow, expected, request, operation='claim') {
  const args = ['.agents/scripts/knowledge_runtime.py', '--root', '.', '--state', ROOT + workflow + '.json',
    '--phase', 'activation-publish', '--publish-operation', operation, '--expected-state-sha256', expected,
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

const PARENT_ROLES = new Set(['planner','implementer','code_reviewer']);
function lifecycleRef(workflow,boundary,phase) {
  if(!SHA.test(boundary?.sha256??'') || !['admitted','started','terminal','vetoed'].includes(phase))
    throw new Error('invalid core lifecycle identity');
  return ROOT+workflow+'-evidence/core-lifecycle-'+boundary.sha256+'-'+phase+'.json';
}
function sNative(root,workflow,operation,value,phase=null) {
  const current=read(root,ROOT+workflow+'.json');
  if(pinnedPolicy(root,workflow,current.value).contract_profile!==S_PROFILE) return null;
  const owner=verifiedBindingOwner(root,workflow,current.value);
  const request={workflow_id:workflow,state_sha256:hash(current.raw),owner,operation,phase,value,
    raw:JSON.stringify(value)+'\n'};
  const code='import sys,json; from pathlib import Path; sys.path.insert(0,sys.argv[1]); from knowledge_worktree import publish_flex_native; print(json.dumps(publish_flex_native(Path(sys.argv[2]),json.load(sys.stdin))))';
  const args=['-c',code,path.dirname(fileURLToPath(import.meta.url)),root];
  let result=spawnSync('python',args,{cwd:root,input:JSON.stringify(request),encoding:'utf8',windowsHide:true,timeout:45000});
  if(result.error?.code==='ENOENT'&&process.platform!=='win32')
    result=spawnSync('python3',args,{cwd:root,input:JSON.stringify(request),encoding:'utf8',timeout:45000});
  if(result.error||result.status!==0) throw new Error('serialized native publication refused: '+(result.stderr||result.error?.message||'').slice(-800));
  const receipt=JSON.parse(result.stdout);
  if (operation==='parent-terminal' ? typeof receipt?.published!=='boolean' :
      receipt?.published!==true || !evidencePointer(receipt.pointer))
    throw new Error('invalid serialized native publication receipt');
  return receipt;
}
function writeLifecycle(root,workflow,boundary,phase,value) {
  return sNative(root,workflow,'lifecycle',value,phase)?.pointer ??
    writeImmutable(root,lifecycleRef(workflow,boundary,phase),value);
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
  requireCurrentOwner(root,owner.workflow_id,state,record.owner);
  if(record.claim) {
    if(!samePointer(k.dispatch_claim,record.claim) ||
        !samePointer(k.outstanding_boundary||k.expected_review,record.boundary))
      throw new Error('parent claim no longer active');
    const claim=evidence(root,owner.workflow_id,record.claim);
    const boundary=evidence(root,owner.workflow_id,record.boundary);
    if(claim.contract!=='knowledge-core-dispatch-claim/v1' || claim.workflow_id!==owner.workflow_id ||
        !samePointer(claim.boundary,record.boundary) || claim.dispatch_id!==boundary.dispatch_id ||
        boundary.role!==record.role || boundary.state!==record.state)
      throw new Error('parent claim identity differs');
    return {record,boundary};
  }
  if(k.dispatch_claim || k.outstanding_boundary || k.expected_review || record.role!=='planner')
    throw new Error('support parent no longer owns its stage');
  return {record,boundary:null};
}
// Used by the existing nested-delegation extension at admission, spawn and
// each depth-two tool call. Native context, not an LLM-supplied ID, identifies
// the parent. No advisor ledger dependency; no new child permissions.
export function coreNestedReason(root,agent,session,envelope=null) {
  try {
    const owner=parentOwner(root,agent);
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
      return undefined; // existing worker dispatch validator and exact path tool guard still apply
    }
    throw new Error('nested write is not inside live parent ownership');
  } catch(error) {return 'Knowledge core delegation: '+error.message;}
}

// Record delegation without reserving a worktree-wide writer.
export function reserveCoreWriter(root,agent,session,envelope,childId,callId) {
  if(envelope?.mutation_boundary?.write_intent!=='production') return false;
  const owner=parentOwner(root,agent);
  if(!owner) return false;
  const reason=coreNestedReason(root,agent,session,envelope);
  if(reason) throw new Error(reason);
  if(typeof callId!=='string'||!callId.trim()||childId!==agent.id+'.'+envelope.delegation_id)
    throw new Error('actual nested spawn identity required');
  const state=read(root,owner.state_ref).value;
  const {record}=liveParent(root,owner,state);
  const value={contract:'knowledge-core-delegated-writer/v1',workflow_id:owner.workflow_id,
    parent_id:record.id,child_id:childId,parent_tool_call_id:callId,claim:record.claim,
    allowed_paths:envelope.mutation_boundary.allowed_paths};
  if(!sNative(root,owner.workflow_id,'writer',value))
    writeImmutable(root,ROOT+owner.workflow_id+'-evidence/core-writer-'+hash(Buffer.from(childId))+'.json',value);
  return true;
}
export function releaseCoreWriter(root,event) {
  if(!['completed','failed','aborted'].includes(event?.status)||event.agent!=='worker') return false;
  if(typeof event.id!=='string') return false;
  const dir=path.join(fs.realpathSync(root),ROOT);
  if(!fs.existsSync(dir)) return false;
  const folders=fs.readdirSync(dir,{withFileTypes:true}).filter(item=>item.isDirectory()&&item.name.endsWith('-evidence')&&
    read(root,ROOT+item.name+'/core-writer-'+hash(Buffer.from(event.id))+'.json',true)?.value.parent_tool_call_id===event.parentToolCallId);
  if(folders.length>1) throw new Error('ambiguous delegated writer');
  const [folder]=folders;
  if(!folder) return false;
  const ref=ROOT+folder.name+'/core-writer-'+hash(Buffer.from(event.id))+'.json';
  const owner=workflowOwner(root,folder.name.slice(0,-9),null);
  const value=read(root,ref,true)?.value;
  if(value?.contract!=='knowledge-core-delegated-writer/v1'||value.workflow_id!==owner.workflow_id||
     value.child_id!==event.id||value.parent_tool_call_id!==event.parentToolCallId) return false;
  const state=read(root,owner.state_ref).value;
  if(hasLineage(owner.workflow_id,state.execution?.project_knowledge)) {
    if(!samePointer(state.execution.project_knowledge.dispatch_claim,value.claim)) return false;
    const boundary=evidence(root,owner.workflow_id,evidence(root,owner.workflow_id,value.claim).boundary);
    requireCurrentOwner(root,owner.workflow_id,state,boundary.native_owner);
  }
  const raw=read(root,ref).raw;
  const marker={ref,sha256:hash(raw)};
  const terminalRef=ROOT+owner.workflow_id+'-evidence/core-writer-terminal-'+marker.sha256+'.json';
  const terminal={contract:'knowledge-core-writer-terminal/v1',
    workflow_id:owner.workflow_id,marker,reservation:value,status:event.status};
  if(!sNative(root,owner.workflow_id,'writer-terminal',terminal))
    writeImmutable(root,terminalRef,terminal);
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
  const outcomes=['binding_recovered','binding_already_recovered'];
  if(!outcomes.includes(output.outcome)||output.transition_authorized!==false)
    throw new Error('unexpected binding release result');
}

function takeoverBridge(root,workflow,session,expected,options={}) {
  const scripts=path.dirname(fileURLToPath(import.meta.url));
  const code='import sys,json; from pathlib import Path; sys.path.insert(0,sys.argv[1]); from knowledge_owner_recovery import interactive_bind; print(json.dumps(interactive_bind(Path(sys.argv[2]),*sys.argv[3:],**json.load(sys.stdin))))';
  const args=['-B','-c',code,scripts,root,workflow,session,expected];
  const opts={cwd:root,input:JSON.stringify(options),encoding:'utf8',windowsHide:true,timeout:45000};
  let result=spawnSync('python',args,opts);
  if(result.error?.code==='ENOENT' && process.platform!=='win32') result=spawnSync('python3',args,opts);
  const uncertain=`publication_status: unknown for ${workflow}; reconcile state SHA and owner_transfers before retrying knowledge_core_bind`;
  if((options.confirmation || options.resume) && (result.error || result.signal))
    throw new Error(uncertain);
  if(result.error || result.status!==0)
    throw new Error('takeover unavailable: '+(result.error?.message||result.stderr.trim().split('\n').at(-1)).slice(0,500));
  try { return JSON.parse(result.stdout); }
  catch(error) {
    if(options.confirmation || options.resume) throw new Error(uncertain);
    throw error;
  }
}

export function attachedCoreRoot(ctx) {
  if(ctx?.agent?.kind!=='main'||!ctx.cwd) return null;
  const root=fs.realpathSync(ctx.cwd);
  return selectedOwner(root,ctx) ? root : null;
}

export function createCoreTaskGuard(run = publish, bootstrap = invokeBootstrap, locate = null, audit = verifyTerminal, releaseBinding = publishBindingRelease) {
  const selectedOwner = (root, ctx) => selectedOwnerWith(root, ctx, audit);
  const parentCalls=new Map();
  let attached=null;
  function correctionFor(root,ctx) {
    const agent=ctx.agent;
    if(agent?.kind!=='sub') return null;
    // A restarted host may have no attached parent, or another selection.
    // Discover candidates by retained starts, never grant by child name alone.
    const dir=path.join(root,ROOT);
    if(!fs.existsSync(dir)) return null;
    let found=null,session;
    const related=id=>typeof id==='string' && (agent.id===id || agent.parentId===id || agent.id?.startsWith(id+'.'));
    for(const name of fs.readdirSync(dir)) {
      if(!/^[A-Za-z0-9_-]{1,80}\.json$/.test(name)) continue;
      const workflow=name.slice(0,-5);
      let state;
      try { state=read(root,ROOT+name).value; }
      catch(error) {
        if(attached?.owner?.workflow_id===workflow ||
           [...parentCalls.values()].some(c=>c.root===root && c.workflow===workflow && c.correction)) throw error;
        continue;
      }
      const k=state?.execution?.project_knowledge,active=k?.correction_boundary;
      if(!active) continue;
      const started=lifecyclePointer(root,workflow,active,'started');
      if(!started) {
        const parent=read(root,parentRef(workflow),true)?.value;
        if(related(parent?.id) && samePointer(parent.boundary,active))
          throw new Error('correction child lacks native start');
        continue;
      }
      const start=evidence(root,workflow,started),child=start.child_id;
      if(!related(child) && !ctx.sessionManager?.getSessionFile?.()) continue;
      session??=sessionPathDigest(ctx.sessionManager?.getSessionFile?.());
      if(!related(child) && session!==start.session_sha256) continue;
      if(found || agent.id!==child || start.session_sha256!==session)
        throw new Error('ambiguous or foreign correction child');
      const admission=evidence(root,workflow,start.admission),boundary=evidence(root,workflow,active);
      const claim=evidence(root,workflow,k.correction_claim),call=parentCalls.get(admission.tool_call_id);
      // Discovery imposes restrictions, not authority. Without the original
      // registered dispatch require the actual parent to still select this work.
      const owner=verifiedBindingOwner(root,workflow,state);
      if(!call && (attached?.root!==root || !attached.ctx ||
          attached.owner?.workflow_id!==workflow || attached.owner.session_sha256!==owner ||
          sessionIdentity(attached.ctx)!==owner || selectedOwner(root,attached.ctx)?.workflow_id!==workflow))
        throw new Error('correction requires an exact registered call or matching selected parent');
      // Only a registered first-level dispatch can supply missing host metadata.
      // On restart the child context must independently corroborate both fields.
      if((agent.depth??(call && 1))!==1 || (agent.name??call?.role)!==boundary.role ||
         !liveCandidate(state)||state.workflow_id!==workflow||state.status!=='running'||
         start.contract!=='knowledge-core-native-start/v1'||lifecyclePointer(root,workflow,active,'terminal')||
         !samePointer(start.admission,lifecyclePointer(root,workflow,active,'admitted'))||
         admission.contract!=='knowledge-core-native-admission/v1'||admission.workflow_id!==workflow||
         admission.owner!==owner||admission.index!==0||admission.dispatch_id!==boundary.dispatch_id||
         admission.state!==state.current_state||admission.role!==boundary.role||
         !samePointer(admission.boundary,active)||!samePointer(admission.claim,k.correction_claim)||
         (call && (call.root!==root||call.workflow!==workflow||call.owner!==owner||call.role!==boundary.role||
           !call.correction||!samePointer(call.boundary,active)||
           !samePointer(call.claim,k.correction_claim)||!samePointer(call.admission,start.admission)))||
         claim.contract!=='knowledge-core-dispatch-claim/v1'||claim.workflow_id!==workflow||
         !samePointer(claim.boundary,active)||claim.dispatch_id!==boundary.dispatch_id||
         claim.intent_digest!==boundary.intent_digest||boundary.contract!==CORRECTION_BOUNDARY||
         boundary.workflow_id!==workflow||boundary.state!==state.current_state||
         (boundary.native_owner!=null && boundary.native_owner!==owner)||
         !samePointer(boundary.parent_boundary,k.outstanding_boundary||k.expected_review)||
         !samePointer(boundary.parent_claim,k.dispatch_claim))
        throw new Error('correction dispatch provenance differs');
      pinnedPolicy(root,workflow,state);
      found=boundary;
    }
    return found;
  }
  function attach(ctx) {
    if(ctx?.agent?.kind!=='main') return;
    attached=null;
    try {
      const root=fs.realpathSync(ctx.cwd);
      attached={root,owner:selectedOwner(root,ctx),ctx};
    } catch(error) { console.warn('knowledge-core attach refused: '+error.message); }
  }
  function restoreExpected(event) {
    if(!attached) return null;
    const {root,ctx}=attached;
    let owner=attached.owner;
    if(!owner && ctx) {
      const matches=coreAssociations(root,ctx).filter(candidate=>{
        const state=read(root,candidate.state_ref).value,k=state.execution?.project_knowledge;
        const boundary=k?.correction_boundary||k?.outstanding_boundary||k?.expected_review;
        const admission=boundary?lifecyclePointer(root,candidate.workflow_id,boundary,'admitted'):null;
        return admission && evidence(root,candidate.workflow_id,admission).tool_call_id===event?.parentToolCallId;
      });
      if(matches.length>1) throw new Error('ambiguous detached lifecycle admission');
      owner=matches[0];
    }
    if(!owner) return null;
    const workflow=owner.workflow_id,state=read(root,owner.state_ref).value;
    const k=pinnedPolicy(root,workflow,state);
    let boundary=k.correction_boundary||k.outstanding_boundary||k.expected_review,claim=k.correction_boundary?k.correction_claim:k.dispatch_claim;
    const currentAdmission=boundary && claim ? lifecyclePointer(root,workflow,boundary,'admitted') : null;
    if(!currentAdmission || evidence(root,workflow,currentAdmission).tool_call_id!==event?.parentToolCallId) {
      // A settled correction's terminal callback can be replayed after its
      // claim is cleared while the original parent remains claimed.
      boundary=null; claim=null;
      const folder=path.join(root,ROOT+workflow+'-evidence');
      for(const item of fs.readdirSync(folder,{withFileTypes:true})) {
        if(!item.isFile() || !/^core-lifecycle-[a-f0-9]{64}-admitted\.json$/.test(item.name)) continue;
        const record=read(root,ROOT+workflow+'-evidence/'+item.name).value;
        if(record.tool_call_id===event?.parentToolCallId) {
          if(boundary && claim) throw new Error('ambiguous retained lifecycle admission');
          boundary=record.boundary; claim=record.claim;
        }
      }
    }
    if(!boundary||!claim) return null;
    const admission=lifecyclePointer(root,workflow,boundary,'admitted');
    if(!admission) return null;
    const a=evidence(root,workflow,admission),b=evidence(root,workflow,boundary);
    if(a.tool_call_id!==event?.parentToolCallId) return null;
    const expected={contract:'knowledge-core-native-admission/v1',workflow_id:workflow,boundary,claim,
      dispatch_id:b.dispatch_id,role:b.role,state:b.state,owner:owner.session_sha256,tool_call_id:event.parentToolCallId,index:0};
    try {
      if(Object.keys(a).length!==Object.keys(expected).length ||
          Object.entries(expected).some(([key,value])=>key==='boundary'||key==='claim' ? !samePointer(a[key],value) : a[key]!==value))
        throw new Error('retained admission differs from current claim or owner');
      return {root,workflow,owner:owner.session_sha256,state:b.state,role:b.role,entry:entryDigest(state),claim,boundary,admission,
        correction:b.contract==='knowledge-core-correction-boundary/v1'};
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
    attached={root,owner};
    const expected={root,workflow:owner.workflow_id,owner:owner.session_sha256,
      state:state.current_state,role:state.active_agent,entry:entryDigest(state),claim,boundary};
    if(claim) {
      const b=evidence(root,owner.workflow_id,boundary);
      expected.correction=b.contract==='knowledge-core-correction-boundary/v1';
      expected.admission=writeLifecycle(root,owner.workflow_id,boundary,'admitted',{
        contract:'knowledge-core-native-admission/v1',workflow_id:owner.workflow_id,
        boundary,claim,dispatch_id:b.dispatch_id,role:b.role,state:b.state,
        owner:owner.session_sha256,tool_call_id:event.toolCallId,index:0});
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
      requireCurrentOwner(root,workflow,read(root,ROOT+workflow+'.json').value,expected.owner);
    } catch(error) { console.warn('knowledge-core lifecycle owner refused: '+error.message); return; }
    try {
      if(event.index!==0 || event.agent!==expected.role || typeof event.id!=='string' || !event.id)
        throw new Error('native lifecycle event differs from expected child identity');
      if(expected.claim && ['started','completed','failed','aborted'].includes(event.status)) {
        const session=sessionPathDigest(event.sessionFile);
        const start=lifecyclePointer(root,workflow,expected.boundary,'started');
        const terminal=lifecyclePointer(root,workflow,expected.boundary,'terminal');
        const candidate=event.status==='started' ? {
          contract:'knowledge-core-native-start/v1',admission:expected.admission,
          child_id:event.id,session_sha256:session
        } : {contract:'knowledge-core-native-terminal/v1',admission:expected.admission,
          started:start,child_id:event.id,session_sha256:session,status:event.status};
        const existing=event.status==='started' ? start : terminal;
        if(existing) {
          if(!isDeepStrictEqual(evidence(root,workflow,existing),candidate))
            throw new Error('conflicting native lifecycle replay');
          return;
        }
      }
      const ref=parentRef(workflow);
      const previous=read(root,ref,true)?.value;
      const owner=workflowOwner(root,workflow,expected.owner);
      if(event.status==='started') {
        const state=read(root,owner.state_ref).value;
        const k=pinnedPolicy(root,workflow,state);
        if(state.current_state!==expected.state||entryDigest(state)!==expected.entry||
           (expected.claim && (!samePointer(expected.correction?k.correction_claim:k.dispatch_claim,expected.claim)||
             !samePointer(expected.correction?k.correction_boundary:(k.outstanding_boundary||k.expected_review),expected.boundary)))) throw new Error('native started event differs from current stage/claim');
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
        if(sNative(root,workflow,'parent',record)) return;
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
        if(expected.claim) {
          const current=read(root,owner.state_ref).value;
          const k=pinnedPolicy(root,workflow,current);
          if(!samePointer(expected.correction?k.correction_claim:k.dispatch_claim,expected.claim) ||
             !samePointer(expected.correction?k.correction_boundary:(k.outstanding_boundary||k.expected_review),expected.boundary))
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
            previous.session_sha256===session) {
          if(!sNative(root,workflow,'parent-terminal',previous))
            fs.unlinkSync(safeFile(root,ref));
        }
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
  async function interactiveBind(workflow,ctx,signal) {
    if(signal?.aborted) throw new Error('cancelled');
    if(!ID.test(workflow??'') || !ctx?.cwd) throw new Error('canonical workflow identity required');
    const root=fs.realpathSync(ctx.cwd),session=sessionIdentity(ctx),ref=ROOT+workflow+'.json';
    const current=read(root,ref),state=current.value,original=retainedBinding(root,workflow);
    if(!liveCandidate(state)||state.workflow_id!==workflow) throw new Error('binding requires live v6 delivery candidate');
    if(!original) return bind(workflow,ctx);
    const effective=verifiedBindingOwner(root,workflow,state);
    const k=pinnedPolicy(root,workflow,state);
    if(effective===session) {
      const latest=k.owner_transfers?.at(-1);
      if(latest && !k.outstanding_boundary && !k.expected_review && pendingControls(root,workflow) &&
         evidence(root,workflow,latest).contract==='knowledge-core-bind-takeover/v1') {
        takeoverBridge(root,workflow,session,hash(current.raw),{resume:true});
        if(pendingControls(root,workflow)) throw new Error('committed takeover cleanup pending');
      }
      return bind(workflow,ctx);
    }
    if(ctx.hasUI!==true || typeof ctx.ui?.confirm!=='function' ||
       ['checkpoint','enforce'].includes(state.execution.advisor_reconciliation?.mode))
      throw new Error('foreign owner requires interactive main recovery without checkpoint/enforce');
    const publishedCore=new Set();
    const head=selectionHead(root,session,publishedCore),expected=hash(current.raw);
    function checkSelection() {
      if(signal?.aborted || ctx.hasUI!==true || fs.realpathSync(ctx.cwd)!==root || sessionIdentity(ctx)!==session)
        throw new Error('takeover cancelled or main session changed');
      const file=ctx.sessionManager.getSessionFile();
      checkBindingSelection(root,file,workflow,head?.sha256??null);
      const advisor=findBoundLedger(root,file,{active:true});
      if((head?.value.action==='bind' && head.value.workflow_id!==workflow) ||
         (advisor && advisor.workflow_id!==workflow) || unsettledSelection(root,session).some(id=>id!==workflow))
        throw new Error('session_bound_to_other_workflow');
      // The head is pinned across the prompt, but another transfer CAS can
      // commit without changing it. Re-read effective associations each time.
      for(const owner of coreAssociations(root,ctx,true)) {
        if(owner.workflow_id===workflow || publishedCore.has(owner.workflow_id)) continue;
        needsTakeoverBind(root,owner,workflow);
        if(!head) throw new Error('session_bound_to_other_workflow');
      }
    }
    checkSelection();
    const assessment=takeoverBridge(root,workflow,session,expected);
    if(!SHA.test(assessment.digest) || typeof assessment.prompt!=='string') throw new Error('invalid takeover assessment');
    if(signal?.aborted || await ctx.ui.confirm('Knowledge Core',assessment.prompt)!==true)
      throw new Error('takeover not confirmed');
    checkSelection();
    if(hash(read(root,ref).raw)!==expected || hash(retainedBinding(root,workflow).raw)!==hash(original.raw))
      throw new Error('state or binding changed during confirmation');
    const result=takeoverBridge(root,workflow,session,expected,{confirmation:assessment.digest});
    if(result.publication_status!=='committed'||result.new_owner!==session)
      throw new Error('takeover not committed');
    try {
      if(result.cleanup_pending || pendingControls(root,workflow)) throw new Error('cleanup pending');
      checkSelection();
      const latest=read(root,ref);
      if(hash(latest.raw)!==result.state_sha256 || verifiedBindingOwner(root,workflow,latest.value)!==session)
        throw new Error('owner changed after publication');
      return bind(workflow,ctx);
    } catch(error) {
      throw new Error(`takeover committed for ${workflow} owner ${session}; cleanup or selection pending: ${error.message}`);
    }
  }
  function bind(workflow, ctx) {
    if (!ID.test(workflow ?? '') || !ctx?.cwd) throw new Error('canonical workflow identity required');
    const root = fs.realpathSync(ctx.cwd), session = sessionIdentity(ctx);
    const key=root+'\0'+session,selection=selectionHead(root,session);
    let existing=selectedOwnerWith(root,ctx,audit,{binding:workflow});
    // A reconstructed legacy selection still blocks a competing workflow below; an explicit
    // bind of the same workflow re-verifies and publishes it through the normal path.
    if(existing && reconstructedOwners.has(existing) && existing.workflow_id===workflow) {
      selectedWorkflows.delete(key);
      existing=null;
    }
    const advisor=findBoundLedger(root,ctx.sessionManager.getSessionFile(),{active:true});
    if((existing && existing.workflow_id!==workflow) || (advisor && advisor.workflow_id!==workflow))
      throw new Error('session_bound_to_other_workflow');
    const current = read(root, ROOT + workflow + '.json');
    if (!liveCandidate(current.value) || current.value.workflow_id !== workflow)
      throw new Error('binding requires live v6 delivery candidate');
    if (existing?.workflow_id===workflow) {
      const k=pinnedPolicy(root,workflow,current.value);
      requireCurrentOwner(root,workflow,current.value,session);
      // Refresh only the derived in-memory selection for the same session.
      if(k.recovery_authority) existing.session_sha256=session;
      attach(ctx);
      return {status:'already_bound',workflow_id:workflow};
    }
    const priorProvenance=retainedBinding(root,workflow);
    if(priorProvenance && verifiedBindingOwner(root,workflow,current.value)!==session)
      throw new Error('foreign or retired owner; use knowledge_core_bind from an eligible main session');
    if(!priorProvenance && detachedHolds(root).includes(workflow))
      throw new Error('detached workflow requires original durable provenance');
    reserveBinding(root,ctx.sessionManager.getSessionFile(),workflow,'core',selection?.sha256??null);
    if(!current.value.execution?.project_knowledge?.policy) bootstrap(root,workflow,current);
    const knowledge=pinnedPolicy(root,workflow,read(root,ROOT+workflow+'.json').value);
    let retained=retainedBinding(root,workflow);
    if(!retained) {
      if(hasLineage(workflow,knowledge))
        throw new Error('original durable binding required for enrolled workflow');
      const value={contract:'knowledge-core-session-binding/v1',workflow_id:workflow,
        state_ref:ROOT+workflow+'.json',workspace:root,session_sha256:session};
      const key=process.env.KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY;
      if(key) {verifyRetirement(key,null);value.recovery_public_key_sha256=hash(Buffer.from(key,'utf8'));}
      writeImmutable(root,bindingRef(workflow),value);
      retained=retainedBinding(root,workflow);
    }
    const identity=retained.value;
    if(identity.contract!=='knowledge-core-session-binding/v1'||identity.workflow_id!==workflow||
       identity.state_ref!==ROOT+workflow+'.json'||!sameDirectory(identity.workspace,root)||!SHA.test(identity.session_sha256??''))
      throw new Error('invalid per-workflow session provenance');
    const effective=verifiedBindingOwner(root,workflow,read(root,ROOT+workflow+'.json').value);
    if((knowledge.contract_profile==='knowledge-core/harness-v1'||hasLineage(workflow,knowledge)) && effective!==session)
      throw new Error('foreign or retired owner; use knowledge_core_bind from an eligible main session');
    const value={...workflowOwner(root,workflow,effective),root,raw_session_path:ctx.sessionManager.getSessionFile()};
    const head=selection;
    const proof=coreAssociations(root,ctx).find(item=>item.workflow_id===workflow)?.proof;
    if(!proof) throw new Error('exact core binding proof unavailable');
    publishSelection(root,ctx.sessionManager.getSessionFile(),workflow,'bind',
      [...(head?.value.action==='bind' && head.value.workflow_id===workflow
        ? head.value.bindings.filter(b=>b.side!=='core') : []),proof],head?.sha256??null);
    selectedWorkflows.set(key,value);
    attach(ctx);
    return {status:'bound',workflow_id:workflow};
  }
  function detachProof(workflow,ctx) {
    const root=fs.realpathSync(ctx.cwd);
    const matches=coreAssociations(root,ctx);
    const selected=matches.filter(m=>associationSelected(root,sessionIdentity(ctx),m.workflow_id,m.proof.identity));
    if(selected.some(m=>m.workflow_id!==workflow)) throw new Error('conflicting core selection');
    const proof=matches.find(m=>m.workflow_id===workflow)?.proof;
    if(proof) return proof;
    const head=selectionHead(root,sessionIdentity(ctx));
    const prior=head?.value.workflow_id===workflow?head.value.bindings.find(b=>b.side==='core'):null;
    if(prior && !retainedBinding(root,workflow)) {
      const current=read(root,ROOT+workflow+'.json');
      if(!TERMINAL.has(current.value.current_state)) throw new Error('core provenance unavailable');
      audit(root,workflow);
      return {...prior,evidence:{ref:ROOT+workflow+'.json',sha256:hash(current.raw)},released:true};
    }
    return null;
  }
  function detached(ctx) {
    selectedWorkflows.delete(fs.realpathSync(ctx.cwd)+'\0'+sessionIdentity(ctx));
    attached={root:fs.realpathSync(ctx.cwd),owner:null,ctx};
  }
  function release(workflow, ctx) {
    if (!ID.test(workflow ?? '') || !ctx?.cwd) throw new Error('canonical workflow identity required');
    // An explicit replay still needs the selected head for its terminal audit,
    // even when automatic discovery would already consider it settled.
    const root=fs.realpathSync(ctx.cwd),owner=selectedOwnerWith(root,ctx,audit,{releasing:true});
    if(!owner || owner.workflow_id!==workflow) throw new Error('select the workflow before release');
    const current=read(root,owner.state_ref);
    const state=current.value, k=pinnedPolicy(root,workflow,state);
    // Terminal cleanup can follow a completed binding unlink. The existing
    // audit, terminal state and locked release checks still apply.
    if(retainedBinding(root,workflow) || !TERMINAL.has(state.current_state))
      requireCurrentOwner(root,workflow,state,sessionIdentity(ctx));
    const statuses={COMPLETED:'completed',DEFERRED:'deferred',CANCELLED:'cancelled'};
    if(state.workflow_id!==workflow || state.workflow_definition_version!==6 || !DELIVERY.has(state.workflow_name) ||
       !TERMINAL.has(state.current_state) || state.status!==statuses[state.current_state] ||
       k.outstanding_boundary || k.expected_review || k.dispatch_claim || k.plan_control_window ||
       k.correction_boundary || k.correction_claim || k.partial_recovery)
      throw new Error('verified terminal state and no outstanding core work required');
    const legacy=retainedBinding(root,workflow);
    if(pendingControls(root,workflow)) throw new Error('retained publication lock or live marker');
    audit(root,workflow);
    if(hash(read(root,owner.state_ref).raw)!==hash(current.raw))
      throw new Error('terminal state changed during release');
    if(legacy) {
      const ref=read(root,bindingRef(workflow),true)?bindingRef(workflow):BINDING;
      releaseBinding(root,workflow,hash(current.raw),{contract:'knowledge-core-binding-recovery/v1',
        workflow_id:workflow,state_sha256:hash(current.raw),
        binding:{ref,sha256:hash(legacy.raw)},owner:verifiedBindingOwner(root,workflow,state)});
    }
    selectedWorkflows.delete(root+'\0'+sessionIdentity(ctx));
    return {status:'released',workflow_id:workflow};
  }
  function guardWrite(event,ctx) {
    if (!ctx?.cwd) return undefined;
    try {
      // Only this mutation guard is bypassed. Independent read/access and
      // agent-role guards still apply.
      if(['read','grep','glob','find','ls'].includes(event?.toolName)) return undefined;
      if(event?.toolName==='task' && ctx.agent?.kind==='main') {
        const items=Array.isArray(event.input?.tasks)?event.input.tasks:[event.input];
        if(items.length && items.every(item=>['thinker','uiux_designer'].includes(item?.agent) &&
            !(typeof item?.task==='string' && (item.task.includes(MARKER)||item.task.includes(CORRECTION_MARKER)))))
          return undefined; // same read-only support-task gate as before()
      }
      const root=fs.realpathSync(ctx.cwd);
      if(event?.toolName==='workflow_session_detach' ||
         (event?.toolName==='knowledge_core_bind' && ctx.agent?.kind==='main')) return undefined;
      const ref=['write','edit'].includes(event?.toolName) && typeof event.input?.path==='string'
        ? path.relative(root,path.resolve(root,event.input.path)).split(path.sep).join('/') : null;
      const testerWrite=ctx.agent?.kind==='sub' && ctx.agent.name==='tester' &&
        ref?.toLowerCase().startsWith(ROOT.toLowerCase());
      const owner=(testerWrite && ctx.agent.depth===1 && testerArtifactOwner(root,ctx)) ||
        selectedOwner(root,ctx) || parentOwner(root,ctx.agent);
      const correction=correctionFor(root,ctx);
      if(correction) {
        if(['write','edit'].includes(event?.toolName)) {
          const ref=path.relative(root,path.resolve(root,event.input?.path??'')).split(path.sep).join('/');
          if(!correction.allowed_paths.includes(ref)) return fail('correction writes only canonical allowed artifacts');
          safeFile(root,ref,true);
          return undefined;
        }
        return fail('correction_execution_forbidden: correction permits reads and allowed artifact writes only');
      }
      // Refuse executor invocations, not task prose or read/compile tools.
      // Same-OS callers can bypass this cooperating hook; it is not a sandbox.
      if(!['task','read','grep','glob','find','ls'].includes(event?.toolName)) {
        const input=event.input||{};
        const commands=[input.command,input.code,input.script,Array.isArray(input.args)?input.args.join(' '):input.args].filter(x=>typeof x==='string');
        if([...commands,commands.join(' ')].some(command=>/(?:^|[\s"'/\\])knowledge_operator_recovery(?:\.py)?["']?\s+["']?(?:recover|commit)(?=[\s"']|$)/.test(command))) {
          let unavailable=false;
          try { sessionIdentity(ctx); } catch { unavailable=true; }
          if(owner || unavailable) return fail('local owner recovery requires the operator console command outside agent tools');
        }
      }
      if(owner) {
        const state=read(root,owner.state_ref).value;
        const k=state.execution?.project_knowledge;
        if(k?.contract_profile==='knowledge-core/harness-v1'||hasLineage(owner.workflow_id,k)) {
          pinnedPolicy(root,owner.workflow_id,state);
          const session=ctx.agent?.kind==='main'?sessionIdentity(ctx):owner.session_sha256;
          requireCurrentOwner(root,owner.workflow_id,state,session);
        } else if(testerWrite && verifiedBindingOwner(root,owner.workflow_id,state)!==owner.session_sha256) {
          return fail('tester dispatch differs from current binding owner');
        }
      }
      if(ref===null) return undefined;
      if(owner && read(root,stopFenceRef(owner.workflow_id),true) && !ref.startsWith(ROOT+owner.workflow_id+'-evidence/'))
        return fail('durable stop fence prohibits new source mutation');
      if(!owner) {
        if(!ref.toLowerCase().startsWith(ROOT.toLowerCase())) return undefined;
        const tail=ref.slice(ROOT.length);
        if([OCCUPANT,BINDING,LEASE].some(p=>p.toLowerCase()===ref.toLowerCase()) ||
           rawSelection(root,ctx) || /^\.advisor-sessions\//i.test(tail) ||
           /^[a-z0-9_-]{1,80}-(?:core-update\.(?:guard|lock)|bootstrap\.lock|evidence\/core-)/i.test(tail))
          return fail('guarded publication required; protected runtime write refused');
        const target=tail.match(/^([a-z0-9_-]{1,80})(?:-evidence\/|\.json$)/i);
        if(!target) return undefined;
        const state=read(root,ROOT+target[1]+'.json',true)?.value;
        if(state?.workflow_definition_version===6 && DELIVERY.has(state.workflow_name))
          return fail('session or live dispatch identity unavailable; protected runtime write refused');
        // A main can still create the original workflow state before bind.
        if(!state && !tail.includes('/')) sessionIdentity(ctx);
        return undefined;
      }
      if([OCCUPANT,owner.state_ref,bindingRef(owner.workflow_id),BINDING,LEASE,ROOT+owner.workflow_id+'-core-update.lock',ROOT+owner.workflow_id+'-core-update.guard',parentRef(owner.workflow_id),writerRef(owner.workflow_id)].includes(ref) ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-plan-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-lifecycle-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-writer-terminal-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-intent-provenance-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-publication-rejected-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-artifact-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-finalization-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-stop-fence-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-correction-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-worktree-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-admission-refusal-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-transition-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-recovery-authority-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-operator-') ||
         ref.startsWith(ROOT+owner.workflow_id+'-evidence/core-owner-'))
        return fail('bound runtime writes must use guarded publication, not direct write/edit');
      if(ref.toLowerCase().startsWith(ROOT.toLowerCase())) {
        // The selected main owns preparation/transition/recovery requests
        // before, during and after claims. Do not impose child output slots on
        // it; keep the protected-path and ignored/untracked membership checks.
        if(ctx.agent?.kind!=='main')
          requireDispatchArtifactAllocation(root,owner,ref,ctx);
        requireRuntimeArtifactMembership(root,owner.workflow_id,ref);
      }
    } catch(error) {return fail(error.message);}
    return undefined;
  }
  function before(event, ctx, {commit=true}={}) {
    if (event?.toolName !== 'task') return undefined;
    const items = Array.isArray(event.input?.tasks) ? event.input.tasks : [event.input];
    const correctionMarked=items.some(item=>typeof item?.task==='string' && item.task.includes(CORRECTION_MARKER));
    const marked = correctionMarked || items.some(item => typeof item?.task === 'string' && item.task.includes(MARKER));
    if (!ctx?.cwd) return marked ? fail('explicit core task requires workspace identity') : undefined;
    try {
      const readonly=items.length>0 && items.every(item=>['thinker','uiux_designer'].includes(item?.agent));
      // Main read-only support tasks do not depend on mutation controls.
      // Subagent/correction delegation restrictions still apply below.
      if(!marked && readonly && ctx.agent?.kind==='main') return undefined;
      const root=fs.realpathSync(ctx.cwd);
      if(ctx.agent?.kind==='sub' && correctionFor(root,ctx))
        return fail('correction_execution_forbidden: nested tasks are not allowed');
      if(!marked && readonly) return undefined;
      const selectedSession=selectedOwner(root,ctx);
      // An unavailable session file skips this check so the selected-identity diagnostic below
      // (or the later identity requirement) reports it, as before slice 2.
      let mainSession=null;
      if(ctx.agent?.kind==='main') { try { mainSession=sessionIdentity(ctx); } catch { /* reported below */ } }
      if(mainSession && unsettledSelection(root,mainSession).length)
        return fail('interrupted session binding requires exact explicit rebind');
      if(!selectedSession && rawSelection(root,ctx))
        return fail('selected session identity unavailable');
      if(ctx.agent?.kind==='sub') {
        const reason=coreNestedReason(ctx.cwd,ctx.agent,ctx.sessionManager?.getSessionFile?.());
        return reason ? fail(reason) : undefined;
      }
      const selection=marked && !correctionMarked ? boundaryOwner(ctx.cwd,items,sessionIdentity(ctx)) : selectedSession;
      if(!selection) return correctionMarked ? fail('correction task requires selected workflow') : undefined;
      if(selectedSession && selection.workflow_id!==selectedSession.workflow_id) return fail('session_bound_to_other_workflow');
      const owner={...selection};
      const boundState = read(ctx.cwd,owner.state_ref).value;
      if (!liveCandidate(boundState) || boundState.workflow_id !== owner.workflow_id || boundState.status !== 'running')
        return fail('bound workflow is not running; explicit terminal/recovery review required');
      const boundKnowledge = pinnedPolicy(ctx.cwd,owner.workflow_id,boundState);
      if(read(ctx.cwd,stopFenceRef(owner.workflow_id),true))
        return fail("durable stop fence prohibits new task admission; reconcile exact boundary");
      const session=sessionIdentity(ctx);
      requireCurrentOwner(root,owner.workflow_id,boundState,session);
      if(boundKnowledge.recovery_authority || boundKnowledge.contract_profile==='knowledge-core/harness-v1')
        owner.session_sha256=session; // derived selection, never a binding rewrite
      if(boundKnowledge.correction_boundary) {
        const active=boundKnowledge.correction_boundary;
        const boundary=evidence(ctx.cwd,owner.workflow_id,active);
        const exact=CORRECTION_MARKER+boundary.parent_dispatch_id+' '+boundary.index+' '+active.sha256;
        if(!correctionMarked || items.length!==1 || items[0]?.agent!==boundary.role ||
           typeof items[0].task!=='string' || items[0].task.split(/\r?\n/).filter(line=>line.startsWith(CORRECTION_MARKER)).join('\n')!==exact ||
           boundKnowledge.correction_claim || boundary.contract!=='knowledge-core-correction-boundary/v1')
          return fail('exact single correction task required; outstanding correction stays held');
        sessionIdentity(ctx);
        if(!commit) return undefined;
        const current=read(ctx.cwd,owner.state_ref);
        const claim=store(ctx.cwd,owner.workflow_id,'correction-claim',{contract:'knowledge-core-dispatch-claim/v1',
          workflow_id:owner.workflow_id,boundary:active,dispatch_id:boundary.dispatch_id,intent_digest:boundary.intent_digest});
        const request=store(ctx.cwd,owner.workflow_id,'correction-request',{boundary:active,claim});
        run(ctx.cwd,owner.workflow_id,hash(current.raw),request,'correction-claim');
        const persisted=read(ctx.cwd,owner.state_ref).value.execution?.project_knowledge?.correction_claim;
        if(!samePointer(persisted,claim)) throw new Error('durable correction claim publication unavailable');
        expectParent(event,ctx,owner,boundState,claim,active);
        return undefined;
      }
      if(correctionMarked) return fail('no armed correction boundary');
      const selected=boundKnowledge.outstanding_boundary||boundKnowledge.expected_review;
      if(selected) {
        const pinnedOwner=evidence(ctx.cwd,owner.workflow_id,selected).native_owner;
        if((boundKnowledge.recovery_authority||boundKnowledge.contract_profile==='knowledge-core/harness-v1') &&
           pinnedOwner!=null && pinnedOwner!==sessionIdentity(ctx))
          return fail('armed boundary differs from current authorized owner');
        owner.session_sha256=pinnedOwner??owner.session_sha256;
      }
      if (['PRE_IMPLEMENT_TESTING','TESTING'].includes(boundState.current_state)) {
        if (items.length!==1 || items[0]?.agent!==boundState.active_agent)
          return fail('task role or state mismatch: expected '+boundState.active_agent+' for '+boundState.current_state);
        if (boundKnowledge.dispatch_claim)
          return fail('outstanding claimed tester boundary requires reconciliation before redispatch');
        openTesterCycle(root,owner.workflow_id,boundState);
      }
      if (CORE.has(boundState.current_state)) requireOrdinaryEntry(root,owner.workflow_id,boundState);
      const activeBoundary=boundKnowledge.outstanding_boundary||boundKnowledge.expected_review;
      if (!activeBoundary) {
        if (marked || CORE.has(boundState.current_state) || boundKnowledge.outstanding_boundary ||
            boundKnowledge.expected_review || boundKnowledge.dispatch_claim ||
            items.some(item=>['implementer','tester','code_reviewer','worker'].includes(item?.agent)))
          return fail('core dispatch requires armed boundary even without marker');
        if (items.length !== 1 || (items[0]?.agent !== boundState.active_agent &&
            !['thinker','uiux_designer'].includes(items[0]?.agent)) ||
            (boundKnowledge.intent && items[0]?.agent === 'explorer'))
          return fail('support task requires current stage owner and safe write scope');
        if(commit && items[0]?.agent===boundState.active_agent) expectParent(event,ctx,owner,boundState);
        return undefined;
      }
      if (ctx.agent?.kind !== 'main' || !ctx.sessionManager?.getSessionFile?.() ||
          typeof event.toolCallId !== 'string' || !event.toolCallId.trim() || items.length !== 1)
        return fail('one identified main task required for core boundary');
      const workflow = owner.workflow_id;
      const boundary = evidence(ctx.cwd, workflow, activeBoundary);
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
          !samePointer(active,activeBoundary) ||
          k[key === 'expected_review' ? 'outstanding_boundary' : 'expected_review'] ||
          boundary.workflow_id !== workflow || boundary.state !== state.current_state ||
          boundary.role !== state.active_agent || boundary.intent_digest !== k.intent?.sha256 ||
          (k.recovery_authority && boundary.owner_epoch!==(k.owner_transfers||[]).length) ||
          !DISPATCH.test(boundary.dispatch_id ?? ''))
        return fail('current outstanding boundary differs from dispatch');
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
  return { before, bind, interactiveBind, release, guardWrite, lifecycle, attach, detachProof, detached };
}
