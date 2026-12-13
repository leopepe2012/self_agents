/** Workflow/boundary-scoped admission with durable session selection.
 * Detach never transfers authority; unresolved detached work still excludes a
 * successor writer in this checkout. These are cooperating guards, not a sandbox.
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { isDeepStrictEqual } from 'node:util';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { verifyRetirement } from './knowledge_recovery_signature.mjs';
import { selectionHead, associationSelected, bindingIdentity, publishSelection, reserveBinding, unsettledSelection, detachedHolds } from './advisor-session.mjs';
import { findBoundLedger } from './advisor-reconciliation-core.mjs';
import { advisorEnrollmentIssues } from './advisor-reconciliation-enforcement.mjs';

const ROOT = '.agents/orchestration/runtime/';
const LEASE = ROOT + '.knowledge-core-worktree-lease.json';
const BINDING = ROOT + '.knowledge-core-session-binding.json';
const OCCUPANT = ROOT + '.knowledge-core-worktree-occupant.json';
const DELIVERY = new Set(['wf_feature_development','wf_bug_resolving','wf_quick_update']);
const TERMINAL = new Set(['COMPLETED','DEFERRED','CANCELLED']);
const CORRECTION_MARKER = 'KNOWLEDGE_CORE_CORRECTION ';
const F_PROFILE = 'knowledge-core/flex-v1';
const S_PROFILE = 'knowledge-core/flex-v2';
const CORRECTION_BOUNDARY = 'knowledge-core-correction-boundary/v1';
const isFlex = k => k?.contract_profile===F_PROFILE || k?.contract_profile===S_PROFILE;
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
// A terminal workflow without a binding is released only after verified terminal history and
// no remaining occupant or lease for it; otherwise selection is kept so release can finish.
// Owners rebuilt from legacy provenance (not published by an explicit bind in this process).
const reconstructedOwners = new WeakSet();
function releaseSettled(root, workflow, state, audit) {
  if(!TERMINAL.has(state.current_state)) return false;
  // Any retained occupant keeps the selection (release verifies its identity; an explicit
  // detach remains the exit for a successor's occupant); so does this workflow's lease.
  if(occupantOwner(root) || read(root,LEASE,true)?.value?.workflow_id===workflow) return false;
  try { audit(root,workflow); } catch { return false; }
  return true;
}
function selectedOwnerWith(root, ctx, audit) {
  if(ctx?.agent?.kind!=='main'||!ctx.sessionManager?.getSessionFile?.()) return null;
  // An unavailable actual session file selects nothing (as before slice 2); protected
  // operations and marked tasks still fail closed on their own identity checks.
  let session;
  try { session=sessionIdentity(ctx); } catch { return null; }
  const head=selectionHead(root,session),key=fs.realpathSync(root)+'\0'+session,cached=selectedWorkflows.get(key)??null;
  if(!head) {
    if(cached) return cached;
    // No durable head (legacy binding, or process restart): reconstruct only from a uniquely
    // proven core binding owned by this exact session. Never derive it from cwd; ambiguity
    // refuses rather than guesses.
    // Every unreleased match counts (a terminal workflow with a retained binding is unreleased).
    const candidates=coreAssociations(root,ctx,true);
    if(!candidates.length) return null;
    if(candidates.length>1) throw new Error('ambiguous legacy core association; explicit detach or recovery required');
    const {proof,terminal,...owner}=candidates[0];
    selectedWorkflows.set(key,owner);
    reconstructedOwners.add(owner);
    return owner;
  }
  if(head.value.action!=='bind' || !head.value.bindings.some(b=>b.side==='core')) {
    selectedWorkflows.delete(key);
    return null;
  }
  const workflow=head.value.workflow_id;
  const owner=cached?.workflow_id===workflow ? cached
    : {...workflowOwner(root,workflow,session),root:fs.realpathSync(root),raw_session_path:ctx.sessionManager.getSessionFile()};
  if(!retainedBinding(root,workflow)) {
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
function occupantOwner(root) {
  return read(root, OCCUPANT, true)?.value ?? null;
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
function verifyWorktree(root, workflow, k) {
  if(k.contract_profile !== 'knowledge-core/harness-v1') return;
  if(k.worktree_identity?.ref!==ROOT+workflow+'-evidence/core-worktree-identity.json')
    throw new Error('worktree_identity_mismatch: missing canonical pinned identity');
  const identity=evidence(root,workflow,k.worktree_identity);
  if(!identity||Object.keys(identity).sort().join(',')!=='common_dir,git_dir,worktree')
    throw new Error('worktree_identity_mismatch: invalid pinned identity shape');
  const git = flag => {
    const result=spawnSync('git',['rev-parse',flag],{cwd:root,encoding:'utf8',windowsHide:true});
    if(result.status!==0) throw new Error('worktree_identity_mismatch');
    return fs.realpathSync.native(path.resolve(root,result.stdout.trim()));
  };
  // Python's Path.resolve and Node's realpath may use different spelling
  // (drive/case/short names) on Windows. Require the same existing directory,
  // not a case-folded string or a guessed path; the evidence digest and
  // occupant pointer are still exact.
  const mismatch=[
    !sameDirectory(identity.worktree,git('--show-toplevel'))?'worktree':null,
    !sameDirectory(identity.git_dir,git('--absolute-git-dir'))?'git_dir':null,
    !sameDirectory(identity.common_dir,git('--git-common-dir'))?'common_dir':null,
    sameDirectory(identity.git_dir,identity.common_dir)?'linked_worktree_required':null,
    !isDeepStrictEqual(occupantOwner(root),{workflow_id:workflow,identity:k.worktree_identity})?'occupant':null
  ].filter(Boolean);
  if(mismatch.length)
    throw new Error('worktree_identity_mismatch ('+mismatch.join(', ')+'); retain bytes and use partial or quarantine-successor recovery');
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
    throw new Error('foreign or retired owner; use a separate linked worktree or authorized recovery');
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
  const dir=path.join(fs.realpathSync(root),ROOT);
  if(!fs.existsSync(dir)) return null;
  for(const item of fs.readdirSync(dir,{withFileTypes:true})) {
    if(!item.isDirectory()||!item.name.endsWith('-evidence')) continue;
    let record;
    try {record=read(root,ROOT+item.name+'/core-parent-live.json',true)?.value;} catch {continue;}
    if(record && (agent?.id===record.id || agent?.parentId===record.id || agent?.id?.startsWith(record.id+'.')))
      return workflowOwner(root,record.workflow_id,record.owner);
  }
  return null;
}
function pinnedPolicy(root, workflow, state) {
  const k = state.execution?.project_knowledge;
  if (k?.mode !== 'knowledge-v2' || k.adoption_ref !== 'workflow-definition:6/default-knowledge-v2' ||
      Object.hasOwn(k,'native_guard') || Object.hasOwn(k,'native_adoption_ref') ||
      k.policy?.ref !== ROOT + workflow + '-evidence/knowledge-policy.json')
    throw new Error('checked core bootstrap required');
  if (Object.hasOwn(k,'contract_profile') && !['knowledge-core/b1-v1','knowledge-core/b2-v1','knowledge-core/b3-v1','knowledge-core/b4-v1','knowledge-core/harness-v1',F_PROFILE,S_PROFILE].includes(k.contract_profile))
    throw new Error('unsupported explicit core contract profile; compatible reader required');
  evidence(root, workflow, k.policy);
  const flex=isFlex(k);
  if(!flex && ['tester_open','tester_abandonments'].some(key=>Object.hasOwn(k,key)))
    throw new Error('tester retirement evidence requires explicit F profile');
  if(k.contract_profile!==S_PROFILE && ['correction_head','deferred_obligations'].some(key=>Object.hasOwn(k,key)))
    throw new Error('correction head and deferred obligations require explicit S profile');
  if(k.contract_profile===S_PROFILE && Object.hasOwn(k,'correction_head') &&
     !(k.correction_head && Object.keys(k.correction_head).sort().join()==='ref,sha256' && typeof k.correction_head.ref==='string' && SHA.test(k.correction_head.sha256)))
    throw new Error('correction head must be an evidence pointer');
  if(flex && ['worktree_identity','native_guard','native_adoption_ref'].some(key=>Object.hasOwn(k,key)))
    throw new Error('F profile cannot mix with Harness or native ownership');
  if (k.contract_profile!=='knowledge-core/b4-v1' && ['plan_control_window','plan_control_registration','plan_control_history','plan_control_snapshots','plan_control_recoveries'].some(key=>Object.hasOwn(k,key)))
    throw new Error('planning controls require explicit B4 profile');
  const typedRetry=['knowledge-core/b3-v1','knowledge-core/b4-v1',S_PROFILE].includes(k.contract_profile);
  if (!typedRetry && ['retry_policy','retry_policy_ref','retry_extensions'].some(key=>Object.hasOwn(k,key)))
    throw new Error('retry accounting cannot mix with legacy profiles');
  const retryContract=k.contract_profile===S_PROFILE?'knowledge-core-retry-policy/v2':'knowledge-core-retry-policy/v1';
  if (typedRetry && (k.retry_policy?.contract!==retryContract || k.retry_policy.workflow_id!==workflow || k.retry_policy.workflow_name!==state.workflow_name || !samePointer(k.retry_policy.knowledge_policy,k.policy)))
    throw new Error('missing or foreign pinned retry policy');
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

function requireDispatchArtifactAllocation(root,owner,ref,ctx) {
  const state=read(root,owner.state_ref).value;
  const workflow=owner.workflow_id, k=state.execution?.project_knowledge;
  const active=k?.outstanding_boundary||k?.expected_review;
  if(!active || !k?.dispatch_claim || state.status!=='running')
    throw new Error('runtime artifact write requires an active claimed dispatch');
  // Native first-level execution identity, not merely the workflow owner or
  // a descendant of the parent ID, grants the dispatch's output allocation.
  const {record,boundary}=liveParent(root,owner,state);
  if(ctx.agent?.kind!=='sub' || ctx.agent.depth!==1 ||
     ctx.agent.id!==record.id || ctx.agent.name!==record.role ||
     sessionPathDigest(ctx.sessionManager?.getSessionFile?.())!==record.session_sha256)
    throw new Error('runtime artifact write requires exact live dispatch actor');
  const claim=evidence(root,workflow,k.dispatch_claim);
  if(claim.contract!=='knowledge-core-dispatch-claim/v1' ||
     claim.workflow_id!==workflow || !samePointer(claim.boundary,active) ||
     claim.dispatch_id!==boundary.dispatch_id || boundary.state!==state.current_state ||
     boundary.role!==state.active_agent || boundary.native_owner!==owner.session_sha256)
    throw new Error('artifact dispatch/claim/owner identity differs');
  const prefix=ROOT+workflow+'-evidence/';
  const names=STAGE_ARTIFACT_NAMES[boundary.state];
  if(!names) throw new Error('unknown artifact stage');
  const expected=names.map(name=>prefix+name).sort();
  const scratch=prefix+'dispatch-'+hash(Buffer.from(boundary.dispatch_id))+'/';
  const a=boundary.artifact_allocation;
  if(!a || a.contract!=='knowledge-core-dispatch-artifact-allocation/v1' ||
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
     !samePointer(obs?.window,window)||obs.state_sha256!==stateHash)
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
function flexNative(root,workflow,operation,value,phase=null) {
  const current=read(root,ROOT+workflow+'.json');
  if(!isFlex(current.value.execution?.project_knowledge)) return null;
  const owner=verifiedBindingOwner(root,workflow,current.value);
  const request={workflow_id:workflow,state_sha256:hash(current.raw),owner,operation,phase,value,
    raw:JSON.stringify(value)+'\n'};
  const code='import sys,json; from pathlib import Path; sys.path.insert(0,sys.argv[1]); from knowledge_worktree import publish_flex_native; print(json.dumps(publish_flex_native(Path(sys.argv[2]),json.load(sys.stdin))))';
  const args=['-c',code,path.dirname(fileURLToPath(import.meta.url)),root];
  let result=spawnSync('python',args,{cwd:root,input:JSON.stringify(request),encoding:'utf8',windowsHide:true,timeout:45000});
  if(result.error?.code==='ENOENT'&&process.platform!=='win32')
    result=spawnSync('python3',args,{cwd:root,input:JSON.stringify(request),encoding:'utf8',timeout:45000});
  if(result.error||result.status!==0) throw new Error('serialized native publication refused: '+(result.stderr||result.error?.message||'').slice(-800));
  return JSON.parse(result.stdout);
}
function writeLifecycle(root,workflow,boundary,phase,value) {
  return flexNative(root,workflow,'lifecycle',value,phase)?.pointer ??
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
  if(!flexNative(root,owner.workflow_id,'writer',value))
    writeImmutable(root,ROOT+owner.workflow_id+'-evidence/core-writer-'+hash(Buffer.from(childId))+'.json',value);
  return true;
}
export function releaseCoreWriter(root,event) {
  if(!['completed','failed','aborted'].includes(event?.status)||event.agent!=='worker') return false;
  if(typeof event.id!=='string') return false;
  const dir=path.join(fs.realpathSync(root),ROOT);
  if(!fs.existsSync(dir)) return false;
  const folder=fs.readdirSync(dir,{withFileTypes:true}).find(item=>item.isDirectory()&&item.name.endsWith('-evidence')&&
    safeFile(root,ROOT+item.name+'/core-writer-'+hash(Buffer.from(event.id))+'.json',true));
  if(!folder) return false;
  const ref=ROOT+folder.name+'/core-writer-'+hash(Buffer.from(event.id))+'.json';
  const owner=workflowOwner(root,folder.name.slice(0,-9),null);
  const value=read(root,ref,true)?.value;
  if(value?.contract!=='knowledge-core-delegated-writer/v1'||value.workflow_id!==owner.workflow_id||
     value.child_id!==event.id||value.parent_tool_call_id!==event.parentToolCallId) return false;
  const raw=read(root,ref).raw;
  const marker={ref,sha256:hash(raw)};
  const terminalRef=ROOT+owner.workflow_id+'-evidence/core-writer-terminal-'+marker.sha256+'.json';
  const terminal={contract:'knowledge-core-writer-terminal/v1',
    workflow_id:owner.workflow_id,marker,reservation:value,status:event.status};
  if(!flexNative(root,owner.workflow_id,'writer-terminal',terminal))
    writeImmutable(root,terminalRef,terminal);
  return true;
}

function publishBindingRelease(root,workflow,expected,diagnostic,operation='recover-binding') {
  const ptr=store(root,workflow,operation==='recover-occupant'?'occupant-recovery':'binding-recovery',diagnostic);
  const request=store(root,workflow,'request',{diagnostic:ptr});
  const args=['.agents/scripts/knowledge_runtime.py','--root','.','--state',ROOT+workflow+'.json',
    '--phase','activation-publish','--publish-operation',operation,
    '--expected-state-sha256',expected,'--core-request',request.ref];
  let result=spawnSync('python',args,{cwd:root,encoding:'utf8',windowsHide:true,timeout:45000});
  if(result.error?.code==='ENOENT' && process.platform!=='win32')
    result=spawnSync('python3',args,{cwd:root,encoding:'utf8',timeout:45000});
  if(result.error||result.status!==0) throw new Error('terminal binding release refused: '+(result.stdout||result.error?.message||'').slice(0,800));
  const output=JSON.parse(result.stdout);
  const outcomes=operation==='recover-occupant' ?
    ['occupant_recovered','occupant_already_recovered'] : ['binding_recovered','binding_already_recovered'];
  if(!outcomes.includes(output.outcome)||output.transition_authorized!==false)
    throw new Error('unexpected binding release result');
}

export function attachedCoreRoot(ctx) {
  if(ctx?.agent?.kind!=='main'||!ctx.cwd) return null;
  const root=fs.realpathSync(ctx.cwd);
  return selectedOwner(root,ctx) ? root : null;
}

export function createCoreTaskGuard(run = publish, bootstrap = invokeBootstrap, locate = null, audit = verifyTerminal, releaseBinding = publishBindingRelease, verifyPlanner = verifyPlannerWindow) {
  const selectedOwner = (root, ctx, event = null) => selectedOwnerWith(root, ctx, audit, event);
  // S has no worktree occupant: resolve exactly one live workflow whose armed, claimed correction
  // boundary belongs to the selected parent and whose started native child is this agent.
  function selectedCorrectionFor(root, agent) {
    if(agent?.kind!=='sub') return null;
    const dir=path.join(fs.realpathSync(root),ROOT);
    if(!fs.existsSync(dir)) return null;
    const found=[];
    for(const item of fs.readdirSync(dir,{withFileTypes:true})) {
      if(!item.isFile()||!/^[A-Za-z0-9_-]{1,80}\.json$/.test(item.name)) continue;
      let state;
      try {state=read(root,ROOT+item.name).value;} catch {continue;}
      const k=state.execution?.project_knowledge;
      if(!liveCandidate(state)||k?.contract_profile!==S_PROFILE||!k.correction_boundary||!k.correction_claim) continue;
      const started=lifecyclePointer(root,state.workflow_id,k.correction_boundary,'started');
      if(!started) continue;
      const record=evidence(root,state.workflow_id,started),boundary=evidence(root,state.workflow_id,k.correction_boundary);
      const admission=record.admission?evidence(root,state.workflow_id,record.admission):null;
      if(boundary.contract!==CORRECTION_BOUNDARY||!samePointer(boundary.parent_boundary,k.outstanding_boundary||k.expected_review)||
         !admission||!samePointer(admission.boundary,k.correction_boundary)||!samePointer(admission.claim,k.correction_claim)) continue;
      const child=record.child_id;
      if(agent.id===child||agent.parentId===child||agent.id?.startsWith(child+'.')) found.push({...boundary,workflow_id:state.workflow_id});
    }
    if(found.length>1) throw new Error('ambiguous selected correction child');
    return found[0]??null;
  }
  function correctionFor(root, agent) {
    const occupant=occupantOwner(root);
    if(!occupant) return selectedCorrectionFor(root,agent);
    const state=read(root,ROOT+occupant.workflow_id+'.json').value;
    const active=state.execution?.project_knowledge?.correction_boundary;
    if(!active) return null;
    const started=lifecyclePointer(root,occupant.workflow_id,active,'started');
    if(!started) return null;
    const child=evidence(root,occupant.workflow_id,started).child_id;
    return (agent?.id===child || agent?.parentId===child || agent?.id?.startsWith(child+'.')) ? evidence(root,occupant.workflow_id,active) : null;
  }
  const parentCalls=new Map();
  // One tool_call reaches guardWrite and then before() twice with the same event
  // object. Used only for the worktree identity check, and only within that single event:
  // the fingerprint covers the workflow state, bindings, occupant and pinned identity file,
  // not git topology, so it is never a cross-event cache. Remember only a success, only for
  // that event; a failure, an unreadable input or any byte change re-verifies. Owner
  // lineage is never routed through here.
  const eventVerified=new WeakMap();
  function verifiedOnce(event,kind,root,workflow,state,session,verify) {
    const fingerprint=()=>{
      try {
        const current=read(root,ROOT+workflow+'.json');
        if(!isDeepStrictEqual(current.value,state)) return null; // verified object must be these bytes
        const part=ref=>{ const file=safeFile(root,ref,true); return file===null?'absent':hash(fs.readFileSync(file)); };
        const identityRef=state.execution?.project_knowledge?.worktree_identity?.ref;
        return JSON.stringify([kind,fs.realpathSync(root),workflow,session??null,hash(current.raw),
          part(bindingRef(workflow)),part(BINDING),part(OCCUPANT),typeof identityRef==='string'?part(identityRef):'absent']);
      } catch { return null; }
    };
    if(event===null || typeof event!=='object') return verify();
    const key=fingerprint();
    if(key===null) return verify();
    let seen=eventVerified.get(event);
    if(seen?.has(key)) return undefined;
    verify();
    if(fingerprint()===key) {
      if(!seen) { seen=new Set(); eventVerified.set(event,seen); }
      seen.add(key);
    }
    return undefined;
  }
  let attached=null;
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
    if(!boundary||!claim) {
      const window=k.plan_control_window;
      if(!window) return null;
      const v=evidence(root,workflow,window);
      const ref=planLifecycleRef(workflow,window,'admitted');
      const data=read(root,ref,true);
      if(!data||data.value.tool_call_id!==event?.parentToolCallId) return null;
      const a=data.value;
      if(v.contract!=='knowledge-plan-control-window/v1'||v.workflow_id!==workflow||
         v.declaration?.state!==state.current_state||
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
        if(flexNative(root,workflow,'parent',record)) return;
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
          if(!flexNative(root,workflow,'parent-terminal',previous))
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
  function bind(workflow, ctx) {
    if (!ID.test(workflow ?? '') || !ctx?.cwd) throw new Error('canonical workflow identity required');
    const root = fs.realpathSync(ctx.cwd), session = sessionIdentity(ctx);
    const key=root+'\0'+session,selection=selectionHead(root,session);
    let existing=selectedOwner(root,ctx);
    // A reconstructed legacy selection still blocks a competing workflow below; an explicit
    // bind of the same workflow re-verifies and publishes it through the normal path.
    if(existing && reconstructedOwners.has(existing) && existing.workflow_id===workflow) {
      selectedWorkflows.delete(key);
      existing=null;
    }
    const advisor=findBoundLedger(root,ctx.sessionManager.getSessionFile(),{active:true});
    if((existing && existing.workflow_id!==workflow) || (advisor && advisor.workflow_id!==workflow))
      throw new Error('session_bound_to_other_workflow');
    if(detachedHolds(root).some(id=>id!==workflow)) throw new Error('detached unresolved worktree; use isolated checkout');
    const current = read(root, ROOT + workflow + '.json');
    if (!liveCandidate(current.value) || current.value.workflow_id !== workflow)
      throw new Error('binding requires live v6 delivery candidate');
    if (existing?.workflow_id===workflow) {
      const k=pinnedPolicy(root,workflow,current.value);
      verifyWorktree(root,workflow,k);
      requireCurrentOwner(root,workflow,current.value,session);
      // Refresh only the derived in-memory selection for the same session.
      if(k.recovery_authority) existing.session_sha256=session;
      attach(ctx);
      return {status:'already_bound',workflow_id:workflow};
    }
    const priorProvenance=retainedBinding(root,workflow);
    if(priorProvenance && verifiedBindingOwner(root,workflow,current.value)!==session)
      throw new Error('foreign or retired owner; use original recovery or isolated checkout');
    if(!priorProvenance && detachedHolds(root).includes(workflow))
      throw new Error('detached workflow requires original durable provenance');
    reserveBinding(root,ctx.sessionManager.getSessionFile(),workflow,'core',selection?.sha256??null);
    if(!current.value.execution?.project_knowledge?.policy) bootstrap(root,workflow,current);
    const knowledge=pinnedPolicy(root,workflow,read(root,ROOT+workflow+'.json').value);
    verifyWorktree(root,workflow,knowledge);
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
      throw new Error('foreign or retired owner; use a separate linked worktree');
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
    const root=fs.realpathSync(ctx.cwd),owner=selectedOwner(root,ctx);
    if(!owner || owner.workflow_id!==workflow) throw new Error('select the workflow before release');
    const current=read(root,owner.state_ref);
    const state=current.value, k=pinnedPolicy(root,workflow,state);
    // Terminal cleanup can follow a completed binding unlink. The existing
    // audit, terminal state, occupant and locked release checks still apply.
    if(retainedBinding(root,workflow) || !TERMINAL.has(state.current_state))
      requireCurrentOwner(root,workflow,state,sessionIdentity(ctx));
    const statuses={COMPLETED:'completed',DEFERRED:'deferred',CANCELLED:'cancelled'};
    if(state.workflow_id!==workflow || state.workflow_definition_version!==6 || !DELIVERY.has(state.workflow_name) ||
       !TERMINAL.has(state.current_state) || state.status!==statuses[state.current_state] ||
       k.outstanding_boundary || k.expected_review || k.dispatch_claim || k.plan_control_window ||
       k.correction_boundary || k.correction_claim || k.partial_recovery)
      throw new Error('verified terminal state and no outstanding core work required');
    const legacy=retainedBinding(root,workflow);
    if(safeFile(root,ROOT+workflow+'-bootstrap.lock',true)) throw new Error('retained bootstrap lock');
    audit(root,workflow);
    if(hash(read(root,owner.state_ref).raw)!==hash(current.raw))
      throw new Error('terminal state changed during release');
    const harness=k.contract_profile==='knowledge-core/harness-v1';
    let occupant=null;
    if(harness) {
      const retained=read(root,OCCUPANT,true);
      if(retained) {
        // Never derive deletion authority from a successor's current occupant.
        verifyWorktree(root,workflow,k);
        occupant={ref:OCCUPANT,sha256:hash(retained.raw)};
      }
    }
    if(legacy) {
      const ref=read(root,bindingRef(workflow),true)?bindingRef(workflow):BINDING;
      releaseBinding(root,workflow,hash(current.raw),{contract:'knowledge-core-binding-recovery/v1',
        workflow_id:workflow,state_sha256:hash(current.raw),
        binding:{ref,sha256:hash(legacy.raw)},owner:legacy.value.session_sha256,
        ...(harness ? {occupant} : {})});
    } else if(occupant) {
      // Binding unlink may already have completed. Do not report release
      // while leaving a retained occupant stranded.
      releaseBinding(root,workflow,hash(current.raw),{
        contract:'knowledge-core-occupant-recovery/v1',workflow_id:workflow,
        state_sha256:hash(current.raw),occupant,identity:k.worktree_identity},'recover-occupant');
    }
    selectedWorkflows.delete(root+'\0'+sessionIdentity(ctx));
    return {status:'released',workflow_id:workflow};
  }
  function guardWrite(event,ctx) {
    if (!ctx?.cwd) return undefined;
    try {
      // Only this mutation guard is bypassed. Independent read/access and
      // agent-role guards still apply; do not inspect occupant for pure reads.
      if(['read','grep','glob','find','ls'].includes(event?.toolName)) return undefined;
      if(event?.toolName==='task' && ctx.agent?.kind==='main') {
        const items=Array.isArray(event.input?.tasks)?event.input.tasks:[event.input];
        if(items.length && items.every(item=>['thinker','uiux_designer'].includes(item?.agent) &&
            !(typeof item?.task==='string' && (item.task.includes(MARKER)||item.task.includes(CORRECTION_MARKER)))))
          return undefined; // same read-only support-task gate as before()
      }
      const root=fs.realpathSync(ctx.cwd);
      if(event?.toolName==='workflow_session_detach') return undefined;
      const owner=selectedOwner(root,ctx,event)||parentOwner(root,ctx.agent);
      const holds=detachedHolds(root);
      if(ctx.agent?.kind==='main' && ['knowledge_core_bind','advisor_checkpoint_bind'].includes(event?.toolName) &&
          holds.length===1 && holds[0]===event.input?.workflow_id) return undefined;
      if(holds.some(id=>id!==owner?.workflow_id) && !['read','grep','glob','find','ls'].includes(event?.toolName))
        return fail('detached unresolved worktree; use isolated checkout or original recovery');
      const correction=correctionFor(root,ctx.agent);
      if(correction) {
        if(['write','edit'].includes(event?.toolName)) {
          const state=read(root,ROOT+correction.workflow_id+'.json').value;
          const policy=pinnedPolicy(root,correction.workflow_id,state);
          verifiedOnce(event,'worktree',root,correction.workflow_id,state,null,()=>verifyWorktree(root,correction.workflow_id,policy));
          if(policy.contract_profile!==S_PROFILE) requireCurrentOwner(root,correction.workflow_id,state,correction.native_owner);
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
          const policy=pinnedPolicy(root,owner.workflow_id,state);
          verifiedOnce(event,'worktree',root,owner.workflow_id,state,null,()=>verifyWorktree(root,owner.workflow_id,policy));
          const session=ctx.agent?.kind==='main'?sessionIdentity(ctx):owner.session_sha256;
          requireCurrentOwner(root,owner.workflow_id,state,session);
        }
      }
      if(!['write','edit'].includes(event?.toolName) || typeof event.input?.path!=='string')
        return undefined;
      const ref=path.relative(root,path.resolve(root,event.input.path)).split(path.sep).join('/');
      if(owner && read(root,stopFenceRef(owner.workflow_id),true) && !ref.startsWith(ROOT+owner.workflow_id+'-evidence/'))
        return fail('durable stop fence prohibits new source mutation');
      const occupant=occupantOwner(root);
      if(occupant && owner?.workflow_id!==occupant.workflow_id)
        return fail('occupied worktree; use a separate linked worktree');
      if(!owner) {
        if(ref===OCCUPANT || ref===BINDING || ref===LEASE || (ref.startsWith(ROOT) && rawSelection(root,ctx)))
          return fail('selected session identity unavailable; protected runtime write refused');
        let unavailable=false;
        try { sessionIdentity(ctx); } catch { unavailable=true; }
        if(unavailable && ref.startsWith(ROOT)) {
          const tail=ref.slice(ROOT.length),workflow=tail.split('/')[0].replace(/-evidence$/,'').replace(/\.json$/,'');
          if(ID.test(workflow) && liveCandidate(read(root,ROOT+workflow+'.json',true)?.value) &&
             (tail===workflow+'.json' || tail.startsWith(workflow+'-evidence/core-') ||
              (ctx.agent?.kind==='sub' && tail.startsWith(workflow+'-evidence/'))))
            return fail('session or live dispatch identity unavailable; protected runtime write refused');
        }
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
      const root=fs.realpathSync(ctx.cwd),occupant=occupantOwner(root);
      if(ctx.agent?.kind==='sub' && correctionFor(root,ctx.agent))
        return fail('correction_execution_forbidden: nested tasks are not allowed');
      if(!marked && readonly) return undefined;
      const selectedSession=selectedOwner(root,ctx,event);
      // An unavailable session file skips this check so the selected-identity diagnostic below
      // (or the later identity requirement) reports it, as before slice 2.
      let mainSession=null;
      if(ctx.agent?.kind==='main') { try { mainSession=sessionIdentity(ctx); } catch { /* reported below */ } }
      if(mainSession && unsettledSelection(root,mainSession).length)
        return fail('interrupted session binding requires exact explicit rebind');
      if(detachedHolds(root).some(id=>id!==selectedSession?.workflow_id))
        return fail('detached unresolved worktree; use isolated checkout or original recovery');
      if(occupant && selectedSession?.workflow_id!==occupant.workflow_id && ctx.agent?.kind!=='sub')
        return fail('occupied worktree; use a separate linked worktree');
      if(!selectedSession && rawSelection(root,ctx))
        return fail('selected session identity unavailable');
      if(ctx.agent?.kind==='sub') {
        if(correctionFor(root,ctx.agent)) return fail('correction_execution_forbidden: nested tasks are not allowed');
        const reason=coreNestedReason(ctx.cwd,ctx.agent,ctx.sessionManager?.getSessionFile?.());
        return reason ? fail(reason) : undefined;
      }
      const selection=marked && !correctionMarked ? boundaryOwner(ctx.cwd,items,sessionIdentity(ctx)) : selectedOwner(ctx.cwd,ctx,event);
      if(!selection) return correctionMarked ? fail('correction task requires selected workflow') : undefined;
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
      verifiedOnce(event,'worktree',root,owner.workflow_id,boundState,null,()=>verifyWorktree(root,owner.workflow_id,boundKnowledge));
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
      const selected=boundKnowledge.outstanding_boundary||boundKnowledge.expected_review||boundKnowledge.plan_control_window;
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
        if(boundKnowledge.plan_control_window || (boundKnowledge.contract_profile==='knowledge-core/b4-v1' &&
            PLAN_STATES.has(boundState.current_state) && items[0]?.agent==='planner')) {
          const window=boundKnowledge.plan_control_window;
          if(!window||items[0]?.agent!=='planner') return fail('exact planner window required');
          const v=evidence(ctx.cwd,owner.workflow_id,window);
          if(v.contract!=='knowledge-plan-control-window/v1'||v.workflow_id!==owner.workflow_id||
             v.declaration?.state!==boundState.current_state||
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
  return { before, bind, release, guardWrite, lifecycle, attach, detachProof, detached };
}
