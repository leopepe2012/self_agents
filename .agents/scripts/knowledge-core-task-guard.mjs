/** Candidate core task admission, independent of advisor/native enrollment.
 * An active worktree lease excludes all task calls except the exact one main
 * mutation/reviewer task. This is a cooperating OMP hook, not a sandbox or
 * installed-runtime certification. Explicit durable session binding is required.
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawnSync } from 'node:child_process';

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
      value.state_ref !== ROOT + value.workflow_id + '.json')
    throw new Error('invalid durable core session binding');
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
  evidence(root, workflow, k.policy);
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

const PARENT_ROLES = new Set(['planner','implementer','code_reviewer']);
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
  fs.unlinkSync(safeFile(root,ref));
  return true;
}

export function createCoreTaskGuard(run = publish, bootstrap = invokeBootstrap, locate = bindingLocation, audit = verifyTerminal) {
  const parentCalls=new Map();
  function expectParent(event,ctx,owner,state,claim=null,boundary=null) {
    if(!PARENT_ROLES.has(state.active_agent)) return;
    if(typeof event.toolCallId!=='string' || !event.toolCallId.trim()) throw new Error('parent tool call identity required');
    const root=fs.realpathSync(ctx.cwd);
    parentCalls.set(event.toolCallId,{root,workflow:owner.workflow_id,owner:owner.session_sha256,
      state:state.current_state,role:state.active_agent,entry:entryDigest(state),claim,boundary});
  }
  function lifecycle(event) {
    const expected=parentCalls.get(event?.parentToolCallId);
    if(!expected || event.index!==0 || event.agent!==expected.role || typeof event.id!=='string' || !event.id) return;
    const {root,workflow}=expected;
    try {
      const ref=parentRef(workflow);
      const previous=read(root,ref,true)?.value;
      const owner=binding(root);
      if(!owner||owner.workflow_id!==workflow||owner.session_sha256!==expected.owner) return;
      if(event.status==='started') {
        const state=read(root,owner.state_ref).value;
        const k=pinnedPolicy(root,workflow,state);
        if(state.current_state!==expected.state||entryDigest(state)!==expected.entry||
           (expected.claim && (!samePointer(k.dispatch_claim,expected.claim)||
             !samePointer(k.outstanding_boundary||k.expected_review,expected.boundary)))) return;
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
        if(previous?.call_id===event.parentToolCallId && previous.id===event.id &&
            previous.session_sha256===sessionPathDigest(event.sessionFile))
          fs.unlinkSync(safeFile(root,ref));
        parentCalls.delete(event.parentToolCallId);
      }
    } catch(error) {
      // No parent authority is fabricated on missing/conflicting lifecycle.
      console.warn('knowledge-core-parent: '+error.message);
    }
  }
  function bind(workflow, ctx) {
    if (!ID.test(workflow ?? '') || !ctx?.cwd) throw new Error('canonical workflow identity required');
    const root = fs.realpathSync(ctx.cwd), session = sessionIdentity(ctx);
    const existing = binding(root);
    if (existing && (existing.workflow_id !== workflow || existing.session_sha256 !== session))
      throw new Error('worktree already bound; never silently transfer ownership');
    const current = read(root, ROOT + workflow + '.json');
    if (!liveCandidate(current.value) || current.value.workflow_id !== workflow)
      throw new Error('binding requires live v6 delivery candidate');
    if (existing) {
      pinnedPolicy(root,workflow,current.value);
      return {status:'already_bound',workflow_id:workflow};
    }
    if (read(root, LEASE, true)) throw new Error('cannot bind over existing lease');
    const file = locate(root);
    bootstrap(root,workflow,current);
    pinnedPolicy(root,workflow,read(root,ROOT+workflow+'.json').value);
    const value = {contract:'knowledge-core-session-binding/v1',workflow_id:workflow,
      state_ref:ROOT+workflow+'.json',workspace:root,session_sha256:session};
    const fd=fs.openSync(file,'wx',0o600);
    try {fs.writeFileSync(fd,JSON.stringify(value)+'\n');fs.fsyncSync(fd);}
    finally {fs.closeSync(fd);}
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
       k.outstanding_boundary || k.expected_review || k.dispatch_claim || read(root,LEASE,true) || read(root,parentRef(workflow),true) || read(root,writerRef(workflow),true))
      throw new Error('verified terminal state and no outstanding core work required');
    const file=locate(root), original=fs.readFileSync(file);
    const lock=path.join(root,ROOT+workflow+'-core-update.lock');
    const fd=fs.openSync(lock,'wx',0o600);
    try {
      if(safeFile(root,ROOT+workflow+'-bootstrap.lock',true)) throw new Error('retained bootstrap lock');
      audit(root,workflow);
      if(hash(read(root,owner.state_ref).raw)!==hash(current.raw) ||
          !fs.readFileSync(file).equals(original) || read(root,LEASE,true))
        throw new Error('binding or terminal state changed during release');
      fs.unlinkSync(file);
    } finally {fs.closeSync(fd);fs.unlinkSync(lock);}
    return {status:'released',workflow_id:workflow};
  }
  function guardWrite(event,ctx) {
    if (!ctx?.cwd) return undefined;
    try {
      const root=fs.realpathSync(ctx.cwd), owner=binding(root);
      if(!owner) return undefined;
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
      if([owner.state_ref,BINDING,LEASE,ROOT+owner.workflow_id+'-core-update.lock',parentRef(owner.workflow_id),writerRef(owner.workflow_id)].includes(ref))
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
      if (['PRE_IMPLEMENT_TESTING','TESTING'].includes(boundState.current_state)) {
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
      run(ctx.cwd, workflow, hash(current.raw), request);
      // Verify publication independently, not only the subprocess outcome.
      const persisted = read(ctx.cwd, ROOT + workflow + '.json').value.execution?.project_knowledge?.dispatch_claim;
      if (persisted?.ref !== claim.ref || persisted?.sha256 !== claim.sha256)
        return fail('durable claim publication unavailable');
      expectParent(event,ctx,owner,state,claim,active);
      return undefined;
    } catch (error) { return fail(error.message); }
  }
  return { before, bind, release, guardWrite, lifecycle };
}
