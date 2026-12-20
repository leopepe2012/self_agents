/** An attempt grants one native launch. A child must still prove the current
 * phase, approval, scope and native start every time it targets a file. */
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { isDeepStrictEqual as equal } from 'node:util';
import { digest, physical } from './advisor-session.mjs';
import { pilotChild } from './knowledge-native-guard.mjs';
import { createScopeGuard } from './knowledge-scope-guard.mjs';

const ROOT = '.agents/orchestration/runtime/';
const writers = new Set(['implementer','tester','worker']);
const phases = {IMPLEMENTATION:'implementer', REMEDIATION:'implementer', PREPARE_CODEBASE:'implementer',
  PRE_IMPLEMENT_TESTING:'tester', TESTING:'tester', CODE_REVIEW:'code_reviewer'};
const fail = reason => ({block:true,reason:`Knowledge: ${reason}; inspect the exact attempt or request corrected approval and scope.`});
const key = value => process.platform === 'win32' ? value.toLowerCase() : value;
const same = (a,b) => key(a)===key(b);
const runtimePath = ref => ref.toLowerCase().startsWith(ROOT);
const evidenceRoot = workflow => ROOT+workflow+'-evidence/';
const lifecycleRef = (a,phase) => evidenceRoot(a.workflow_id)+'core-lifecycle-'+a.boundary.sha256+'-'+phase+'.json';
const delegates = new Map(), hosts = new Map(), starting = new Map();

export function attachedCoreRoot(ctx) {
  if(!ctx?.cwd || !path.isAbsolute(ctx.cwd)) throw Error('canonical checkout root required');
  return physical(ctx.cwd);
}

// Reject ambiguous Windows spellings, link traversal and hard-linked leaves,
// including when only a prefix exists. Never normalize an escape into scope.
function checked(root, ref) {
  if(typeof ref!=='string' || !ref || ref.includes('\\')) throw Error('invalid path');
  let file=root;
  const parts=ref.split('/');
  for(const [index,part] of parts.entries()) {
    if(!part || /[:\x00-\x1f]|[. ]$/.test(part) || /^\.git$/i.test(part) || /^(con|prn|aux|nul|com\d|lpt\d)(\.|$)/i.test(part))
      throw Error('ambiguous or protected path');
    file=path.join(file,part);
    const stat=fs.lstatSync(file,{throwIfNoEntry:false});
    if(stat && (stat.isSymbolicLink() || !same(physical(file),file) ||
       (index===parts.length-1 ? !stat.isFile() || stat.nlink!==1 : !stat.isDirectory()))) throw Error('unsafe physical path');
  }
  return file;
}
function read(root,ref) {
  const raw=fs.readFileSync(checked(root,ref));
  return {value:JSON.parse(raw),ptr:{ref,sha256:digest(raw)}};
}
function evidence(root,workflow,ptr) {
  if(!/^[A-Za-z0-9_-]{1,80}$/.test(workflow) || !ptr?.ref?.startsWith(evidenceRoot(workflow))) throw Error('workflow-local pointer required');
  const data=read(root,ptr.ref);
  if(!equal(data.ptr,ptr)) throw Error('evidence digest mismatch');
  return data.value;
}
export function workflowIds(root) {
  const dir=path.join(root,ROOT);
  if(!fs.existsSync(dir)) return [];
  if(!same(physical(dir),path.resolve(dir))) throw Error('unsafe runtime root');
  return fs.readdirSync(dir).filter(name=>/^[A-Za-z0-9_-]{1,80}\.json$/.test(name)).map(name=>name.slice(0,-5));
}
function stateFor(root,id) {
  if(!/^[A-Za-z0-9_-]{1,80}$/.test(id)) throw Error('invalid workflow');
  const state=read(root,ROOT+id+'.json').value;
  if(state.workflow_id!==id) throw Error('workflow mismatch');
  return state;
}
function active(root,id,attemptId) {
  const state=stateFor(root,id), k=state.execution.project_knowledge;
  const a=evidence(root,id,k.attempts[attemptId]), boundary=evidence(root,id,a.boundary);
  const correction=Boolean(boundary.parent_boundary);
  const parent=correction ? evidence(root,id,boundary.parent_boundary) : boundary;
  const claim=evidence(root,id,a.claim);
  const intent=evidence(root,id,k.intent), provenance=evidence(root,id,parent.intent_provenance);
  const pinned=boundary.parent_boundary??a.boundary;
  if(!equal(parent.intent_provenance,k.intent_provenance?.at(-1)) || intent.approval_ref!==a.approval_ref ||
     !equal(provenance.intent,k.intent) || !equal(provenance.plan_check,k.plan_check) ||
     ['journal','indexed-hold'].some(kind=>fs.existsSync(path.join(root,evidenceRoot(id)+`core-finalization-${kind}-${pinned.sha256}.json`))) ||
     fs.existsSync(path.join(root,ROOT+id+'-core-update.lock'))) throw Error('approval provenance changed or publication held');
  if(state.status!=='running' || state.workflow_definition_version!==6 || a.status!=='open' ||
     a.workflow_id!==id || a.attempt_id!==attemptId || boundary.attempt_id!==attemptId || boundary.workflow_id!==id ||
     a.role!==boundary.role || a.role!==state.active_agent || phases[a.phase]!==a.role ||
     a.phase!==state.current_state || boundary.state!==a.phase || boundary.dispatch_id!==a.dispatch_id ||
     !equal(a.boundary,k.correction_boundary??k.outstanding_boundary??k.expected_review) ||
     !equal(a.claim,correction?k.correction_claim:k.dispatch_claim) || !equal(claim.boundary,a.boundary) ||
     claim.workflow_id!==id || claim.dispatch_id!==a.dispatch_id || parent.intent_digest!==k.intent.sha256 ||
     parent.entry_sequence!==state.history.length || !equal(parent.approval_snapshot,state.approval) ||
     !['approved','granted'].includes(state.approval.status) || state.approval.knowledge_approval_ref!==a.approval_ref ||
     k.partial_recovery || fs.existsSync(path.join(root,evidenceRoot(id)+'core-stop-fence-'+digest(id)+'.json')) ||
     ['vetoed','terminal'].some(phase=>fs.existsSync(path.join(root,lifecycleRef(a,phase))))) throw Error('phase, role or approval changed');
  if((boundary.contract==='knowledge-core-boundary/v1')!==Boolean(a.workspace) ||
     !equal(a.allowed_paths,boundary.allowed_paths??[]) || claim.intent_digest!==boundary.intent_digest ||
     (correction && (!equal(boundary.parent_claim,k.dispatch_claim) || !equal(boundary.parent_boundary,k.outstanding_boundary??k.expected_review))))
    throw Error('attempt differs from the approved boundary');
  if(a.workspace) verifyWorkspace(root,a.workspace_record,a.workspace,attemptId);
  return {root,state,a,boundary,correction};
}

function verifyWorkspace(root,record,workspace,attemptId) {
  if(!record || record.attempt_id!==attemptId || workspace!==record.path || !path.isAbsolute(workspace) ||
     same(root,workspace) || !same(physical(workspace),workspace) || !fs.lstatSync(path.join(workspace,'.git')).isFile())
    throw Error('ambiguous writer workspace');
  const dir=path.dirname(workspace), stem=digest(attemptId);
  const snapshot=read(dir,stem+'.json').value;
  if(!same(workspace,path.join(dir,stem)) || snapshot.retired || snapshot.snapshot || !equal(snapshot.workspace,record))
    throw Error('workspace is not the live linked candidate');
}

// After restart only a durable admission can identify a callback. Never recover
// a launch token or associate a late callback with the latest workflow/claim.
function correlated(root,match) {
  const found=[];
  for(const id of workflowIds(root)) {
    const state=read(root,ROOT+id+'.json').value;
    for(const [aid,ptr] of Object.entries(state.execution?.project_knowledge?.attempts??{})) {
      const a=evidence(root,id,ptr);
      if(!fs.existsSync(path.join(root,lifecycleRef(a,'admitted')))) continue;
      const admission=read(root,lifecycleRef(a,'admitted'));
      const v=admission.value;
      if(v.workflow_id!==id || v.attempt_id!==aid || !equal(v.claim,a.claim) || !equal(v.boundary,a.boundary) ||
         v.role!==a.role || v.index!==0 || v.dispatch_id!==a.dispatch_id) throw Error('invalid admission');
      if(match(a,admission)) found.push(a);
    }
  }
  if(found.length>1) throw Error('ambiguous attempt correlation');
  return found[0];
}
function actor(root,agent,session,{optional=false}={}) {
  if(agent?.kind!=='sub' || !agent.id || !session || !path.isAbsolute(session) || !fs.lstatSync(session).isFile()) throw Error('actual child required');
  const child=digest(physical(session));
  const a=correlated(root,(row,admission)=>{
    if(row.status!=='open' || row.role!==agent.name || !fs.existsSync(path.join(root,lifecycleRef(row,'started')))) return false;
    const started=read(root,lifecycleRef(row,'started')).value;
    return started.child_id===agent.id && started.session_sha256===child && equal(started.admission,admission.ptr);
  });
  if(!a && optional) return;
  if(!a) {
    const pilots=workflowIds(root).filter(id=>fs.existsSync(path.join(root,evidenceRoot(id)+'knowledge-native.json')))
      .map(id=>pilotChild(root,id,agent,session)).filter(Boolean);
    if(pilots.length!==1) throw Error('no matching approved child start');
    const [state]=pilots, workflow=state.workflow_id;
    const intent=evidence(root,workflow,state.execution.project_knowledge.intent);
    if(intent.approval_ref!==state.approval.knowledge_approval_ref) throw Error('pilot approval differs');
    return {root,state,pilot:true,paths:intent.planned_paths};
  }
  return active(root,a.workflow_id,a.attempt_id);
}
function delegateKey(root,id) { return JSON.stringify([key(root),id]); }
function nestedActor(root,agent,session) {
  const row=delegates.get(delegateKey(root,agent.id));
  if(!row?.workspace || row.params.parent_id!==agent.parentId || agent.name!=='worker' || !row.session || row.session!==physical(session))
    throw Error('no matching delegated writer');
  const current=actor(root,row.agent,row.sessionFile);
  if(current.a.attempt_id!==row.params.attempt_id || !same(physical(row.workspace),row.workspace)) throw Error('delegation changed');
  const marker=read(root,evidenceRoot(current.a.workflow_id)+'core-delegated-writer-live.json').value;
  if(row.closing || marker.workspace!==row.workspace || marker.child_id!==agent.id || marker.parent_tool_call_id!==row.params.parent_tool_call_id || !equal(marker.claim,current.a.claim) ||
     !equal(marker.allowed_paths,row.params.allowed_paths)) throw Error('delegated scope changed');
  verifyWorkspace(root,marker.workspace_record,row.workspace,marker.workspace_record.attempt_id);
  return {...current,delegated:row};
}
// Corrections may return only their allocated artifacts. A read-only child
// would still be another execution, even without a delegated workspace.
function delegationParent(cwd,agent,session) {
  if(agent.depth===2 || !['implementer','tester','code_reviewer'].includes(agent.name)) return;
  const parent=actor(physical(cwd),agent,session,{optional:agent.name==='code_reviewer'});
  if(parent?.correction) throw Error('correction_execution_forbidden: nested tasks are not allowed');
  return parent;
}

// Never take a workflow or attempt identity from a nested prompt. A
// standalone planner/reviewer can legitimately have no managed parent.
export function supportParent(cwd,agent,session) {
  const parent=delegationParent(cwd,agent,session);
  return {workflow_id:parent?.a?.workflow_id??null,attempt_id:parent?.a?.attempt_id??null};
}

function nestedExecution(ctx) {
  try {
    delegationParent(ctx.cwd,ctx.agent,ctx.sessionManager?.getSessionFile?.());
  } catch(error) { return fail(error.message); }
}

export function coreNestedReason(cwd,agent,session,envelope) {
  try {
    const current=delegationParent(cwd,agent,session);
    const boundary=envelope?.mutation_boundary;
    if(!boundary || !['none','support_artifacts','production'].includes(boundary.write_intent)) throw Error('invalid nested boundary');
    if(boundary.write_intent!=='production') return;
    const writer=agent.depth===2 ? nestedActor(physical(cwd),agent,session) : current;
    if(!writer?.a || writer.correction) throw Error('approved non-correction parent required');
    const {a,boundary:parent}=writer;
    if(a.role!=='implementer' || !a.workspace || !['IMPLEMENTATION','REMEDIATION'].includes(a.phase) ||
       envelope.child.role!=='worker' || envelope.parent.id!==(agent.depth===2?agent.parentId:agent.id) ||
       envelope.runtime_state_ref!==ROOT+a.workflow_id+'.json' || boundary.workspace_baseline_ref!==parent.baseline.ref ||
       !boundary.allowed_paths?.length || !boundary.allowed_paths.every(p=>parent.allowed_paths.includes(p))) throw Error('delegated scope exceeds parent');
  } catch(error) { return fail(error.message).reason; }
}
export async function reserveCoreWriter(cwd,agent,session,envelope,childId,callId,index) {
  const root=physical(cwd), reason=coreNestedReason(root,agent,session,envelope);
  if(reason) throw Error(reason);
  const {a}=actor(root,agent,session), id=delegateKey(root,childId);
  if(!callId || childId!==agent.id+'.'+envelope.delegation_id || delegates.has(id)) throw Error('duplicate or invalid delegated launch');
  const params={workflow_id:a.workflow_id,attempt_id:a.attempt_id,parent_id:agent.id,child_id:childId,
    parent_tool_call_id:callId,allowed_paths:envelope.mutation_boundary.allowed_paths};
  const row={agent,sessionFile:session,params,index};
  // A lost reply may have reserved durable work. Do not retry the launch.
  delegates.set(id,row);
  const {result}=await hosts.get(root)('delegated-writer',{...params,status:'reserve'});
  if(!path.isAbsolute(result.workspace) || !same(physical(result.workspace),result.workspace) ||
     same(result.workspace,root) || same(result.workspace,a.workspace)) throw Error('ambiguous nested workspace');
  row.workspace=result.workspace;
  return row.workspace;
}
export function delegatedWorkspace(cwd,childId) { return delegates.get(delegateKey(physical(cwd),childId))?.workspace; }
export async function releaseCoreWriter(cwd,event) {
  const root=physical(cwd), row=delegates.get(delegateKey(root,event.id));
  if(!row?.workspace || row.params.parent_tool_call_id!==event.parentToolCallId || row.index!==event.index || event.agent!=='worker') return false;
  if(event.status==='started') {
    if(row.session && row.session!==physical(event.sessionFile)) throw Error('delegated child changed');
    row.session=physical(event.sessionFile);
    return false;
  }
  if(!['completed','failed','aborted'].includes(event.status) || !row.session || row.session!==physical(event.sessionFile) || row.closing) return false;
  row.closing=true;
  const {result}=await hosts.get(root)('delegated-writer',{...row.params,status:event.status});
  delegates.delete(delegateKey(root,event.id));
  if(result.disposition!=='integrated') console.warn('Delegated handback rejected; inspect the preserved workspace',result.reasons);
  return true;
}

const hostTools=new Set(['authorize_scope','create_workflow','put_evidence','inspect','submit','operation','tester_stage',
  'record_decision','native_event','delegated_writer','knowledge_dispatch_arm']);
const mutationModule=/\b(?:knowledge_(?:operations|runtime|activation|bootstrap|transition|core|worktree|snapshot|recovery(?:_control)?|return_correction|return_rejection|artifact_history|finalization|staging_schedule)|tester_stage|runtime_state_publication)\b/i;

function mutationImport(code) {
  // Match Python statements, not quoted examples or comments in inline code.
  const tokens=code.matchAll(/#[^\n]*|"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:__import__|import_module|run_module|run_path)\s*\(\s*["']([^"']+)["']|\b(?:from|import)\s+([\w., \t]+)/g);
  for(const [,dynamic,statement] of tokens)
    if(mutationModule.test(dynamic??statement??'')) return true;
  return false;
}

function bridgeCommand(words,command) {
  let i=0;
  while(/^(?:\w+=|(?:env|exec|command|time|uv|run)$)/.test(words[i])) i++;
  const executable=(words[i++]??'').split(/[\\/]/).at(-1);
  if(/^(?:bash|sh|zsh)$/i.test(executable) && /^-\w*c$/.test(words[i])) return shellBridge(words[i+1]??'');
  if(/^(?:python(?:\d+(?:\.\d+)*)?|py|pypy\d*)(?:\.exe)?$/i.test(executable)) {
    while(i<words.length && words[i].startsWith('-')) {
      const flag=words[i++];
      if(flag==='-m') break;
      if(flag==='-' || flag==='--') break;
      if(flag==='-W' || flag==='-X') { i++; continue; }
      const inline=/^-[BEsISuOq]*c(.*)$/s.exec(flag);
      if(inline) return mutationImport(inline[1]||words[i]||'');
    }
    if(!words[i] || words[i].startsWith('<')) return mutationImport(command);
  } else if(/\.py$/i.test(executable)) i--;
  else return false;
  const module=words[i].split(/[\\/]/).at(-1).replace(/\.py$/i,'').split('.').at(-1);
  if(module==='knowledge_runtime') return words.some(arg=>/^--host-(?:server|operation)(?:=|$)/i.test(arg));
  if(module==='tester_stage') return ['open','close','abandon'].includes(words[i+1]);
  return mutationModule.test(module);
}

function shellBridge(command) {
  // Cooperative command inspection, not a shell sandbox. Keep quoted arguments
  // together so a search, documentation example or patch is not an invocation.
  const words=[];
  for(const [token] of command.matchAll(/#[^\n]*|[;&|\n()]|(?:[^\s;&|()'"]+|'[^']*'|"(?:\\.|[^"\\])*")+/g)) {
    if(token.startsWith('#')) continue;
    if(/^[;&|\n()]$/.test(token)) {
      if(bridgeCommand(words,command)) return true;
      words.length=0;
    } else words.push(token.replace(/'([^']*)'|"((?:\\.|[^"\\])*)"/g,(_,single,double)=>single??double.replace(/\\(["\\$`])/g,'$1')));
  }
  return bridgeCommand(words,command);
}

export function bridgeDenied(tool,input) {
  if(hostTools.has(tool.replaceAll('-','_'))) return true;
  if(['bash','shell','exec','exec_command'].includes(tool)) {
    const command=input?.command??input?.cmd;
    if(Array.isArray(command)) return bridgeCommand(command,command.join(' '));
    if(typeof command==='string' && Array.isArray(input?.args)) return bridgeCommand([command,...input.args],command);
    return typeof command==='string' && shellBridge(command);
  }
  return ['python','python_eval'].includes(tool) && mutationImport(input?.code??input?.script??'');
}

/** Rewrite every target, not just the first header. Unknown encodings fail closed. */
export function mapTargets(input,route) {
  const revised={...input};
  if(typeof input.path==='string') revised.path=route(input.path);
  if(input.rename!=null) revised.rename=route(input.rename);
  if(input.edits) revised.edits=input.edits.map(e=>{
    if(e.path==null && e.rename==null) return e;
    return {...e,...(e.path==null?{}:{path:route(e.path)}),...(e.rename==null?{}:{rename:route(e.rename)})};
  });
  if(typeof input.input==='string') {
    if(/^(?:\*\*\* Begin Patch\r?\n)?\[[^\r\n]+#[A-F0-9]{4}\]/.test(input.input)) {
      revised.input=input.input.replace(/^\[([^\r\n]+)(#[A-F0-9]{4}\])\r?$/gm,(_,name,tag)=>'['+route(name)+tag)
        .replace(/^MV[ \t]+([^\r\n]+)/gm,(_,name)=>'MV '+JSON.stringify(route(name.startsWith('"')?JSON.parse(name):name)));
      return revised;
    }
    const pattern=input.input.startsWith('@@:open ') ? /^(@@:open[ \t]+)([^\r\n]*)/gm :
      input.input.startsWith('*** Begin Patch') ? /^(\*\*\* (?:Add File|Update File|Delete File|Move to):[ \t]*)([^\r\n]*)/gm : null;
    if(!pattern || !input.input.match(pattern)) throw Error('use explicit edit paths or canonical @@:open headers');
    revised.input=input.input.replace(pattern,(_,header,name)=>header+route(name.startsWith('"')?JSON.parse(name):name));
  } else if(!input.path) throw Error('explicit target path required');
  return revised;
}
function routeTarget(current,requested) {
  const {a,boundary,root,state,correction,delegated}=current;
  if(typeof requested!=='string' || !requested || requested.trim()!==requested || /(^|[\\/])\.\.?([\\/]|$)|[\r\n]/.test(requested)) throw Error('ambiguous path');
  const workspace=current.pilot ? root : delegated?.workspace??a.workspace;
  const absolute=path.isAbsolute(requested);
  const local=absolute ? path.relative(root,requested) : requested;
  const control=local.replaceAll('\\','/');
  if(runtimePath(control)) {
    if(current.pilot) throw Error('pilot cannot write core runtime');
    const alloc=boundary.artifact_allocation;
    if(delegated || !control.startsWith(evidenceRoot(a.workflow_id)) ||
       !(correction ? boundary.allowed_paths.includes(control) : alloc?.workflow_id===a.workflow_id && alloc.dispatch_id===a.dispatch_id &&
         alloc.role===a.role && alloc.state===a.phase && (alloc.exact_paths.includes(control) || control.startsWith(alloc.scratch_namespace))))
      throw Error('runtime path is not an allocated artifact');
    const file=checked(root,control);
    const ignored=spawnSync('git',['check-ignore','-q','--',control],
      {cwd:root,windowsHide:true,timeout:10000,killSignal:'SIGKILL',maxBuffer:1024*1024});
    if(ignored.error) throw Error('incomplete workflow inventory: cannot check artifact tracking');
    if(ignored.status!==0) throw Error('artifact must be ignored and untracked');
    return file;
  }
  if(!workspace || correction) throw Error('no writer workspace');
  const ref=(absolute?path.relative(workspace,requested):requested).replaceAll('\\','/');
  const allowed=current.pilot ? current.paths : delegated?.params.allowed_paths??boundary.allowed_paths;
  const matches=allowed.filter(p=>same(p,ref));
  const approved=state.approval;
  const has=fields=>fields.some(field=>approved[field]?.some(p=>same(p,ref)));
  const production=has(['approved_scope','approved_remediation_scope']);
  const tests=has(['approved_verification_scope','approved_remediation_verification_scope']);
  if(matches.length!==1 || runtimePath(ref) || production===tests || tests!==(state.active_agent==='tester') ||
     (!current.pilot && !a.allowed_paths.includes(matches[0])))
    throw Error('wrong role or path outside exact approved scope');
  return checked(workspace,matches[0]);
}
function commandAt(command,workspace) {
  const match=/^\s*cd\s+(?:--\s+)?(?:"([^"$`]+)"|'([^']+)'|([^\s;&|]+))\s*&&\s*\S/.exec(command??'');
  const cwd=match?.[1]??match?.[2]??match?.[3];
  return cwd && path.isAbsolute(cwd) && same(physical(cwd),workspace);
}
export function createCoreTaskGuard(pi,{now=()=>performance.now()}={}) {
  const claims=new Map(), calls=new Map();
  let root, send;
  const scopes=createScopeGuard(pi,()=>root,checked,mapTargets,now);
  function attach(ctx,request) {
    root=attachedCoreRoot(ctx); send=request; hosts.set(root,request);
  }
  function shutdown() {
    if(hosts.get(root)===send) hosts.delete(root);
    scopes.shutdown();
    claims.clear();
    calls.clear();
    root=undefined;
    send=undefined;
  }
  function remember(params,response) {
    if(!response.reservation) return;
    const {attempt_id,dispatch_id}=response.result.result;
    const {a,boundary}=active(root,params.workflow_id,attempt_id);
    const marker=boundary.parent_boundary ? `KNOWLEDGE_CORE_CORRECTION ${boundary.parent_dispatch_id} ${boundary.index} ${a.boundary.sha256}` :
      `KNOWLEDGE_CORE_BOUNDARY ${dispatch_id} ${a.boundary.sha256}`;
    claims.set(marker,{a,reservation:response.reservation});
  }
  function before(event,ctx) {
    const items=event.input?.tasks??[event.input];
    if(!Array.isArray(items) || !items.length) return fail('missing task role');
    if(ctx.agent?.kind==='sub') return nestedExecution(ctx);
    const markers=items.flatMap(item=>String(item?.task??'').split(/\r?\n/).filter(line=>/^KNOWLEDGE_CORE_(BOUNDARY|CORRECTION)\b/.test(line)));
    try {
      if(calls.has(event.toolCallId)) throw Error('dispatch already consumed');
      const scoped=scopes.before(event,ctx,items,markers.length>0);
      if(scoped) return scoped===true ? undefined : scoped;
    } catch(error) { return fail(error.message); }
    const claim=claims.get(markers[0]);
    if(!claim || items.length!==1 || markers.length!==1 || ctx.agent?.kind!=='main' || !event.toolCallId ||
       calls.has(event.toolCallId) || attachedCoreRoot(ctx)!==root || claim.a.role!==items[0].agent) return fail('one fresh matching claim and role required');
    try {
      const {a}=active(root,claim.a.workflow_id,claim.a.attempt_id);
      claims.delete(markers[0]); calls.set(event.toolCallId,claim);
      if(a.workspace) {
        const item={...items[0],task:items[0].task+`\nWriter root: ${a.workspace}\nUse absolute paths there and start commands with cd "${a.workspace}" &&. Only allocated runtime artifacts belong under ${root}.`};
        return {input:event.input.tasks?{...event.input,tasks:[item]}:item};
      }
    } catch(error) { return fail(error.message); }
  }
  function notify(a,event,extra={}) {
    return send('native-event',{workflow_id:a.workflow_id,attempt_id:a.attempt_id,event},extra);
  }
  async function spawn(event,ctx) {
    if(ctx.agent?.kind==='sub') return nestedExecution(ctx);
    const id=event.parentToolCallId, call=calls.get(id);
    if(!call) {
      try {
        if(!scopes.spawn(event,ctx)) return fail('unreserved spawn; use an admitted task');
        return;
      } catch(error) { return fail(error.message); }
    }
    if(!call.reservation) return fail('launch already consumed');
    const {a,reservation}=call;
    delete call.reservation; // consume before awaiting I/O; uncertainty never authorizes retry
    try {
      let invalid=ctx.agent?.kind!=='main' || attachedCoreRoot(ctx)!==root || event.agent!==a.role || event.itemIndex!==0 || event.invocationKind!=='task';
      let reason='native role, task kind or index differs from reservation';
      try { active(root,a.workflow_id,a.attempt_id); }
      catch(error) { invalid=true; reason=error.message; }
      await notify(a,{tool_call_id:id,index:0,role:a.role,status:invalid?'vetoed':'admitted',...(invalid?{reason}:{})},{reservation});
      if(invalid) return fail(reason);
      call.admitted=true;
    } catch(error) { return fail(error.message); }
  }
  function lifecycle(event) {
    if(scopes.lifecycle(event)) return;
    if(!root || !event?.parentToolCallId || event.index!==0 || !['started','completed','failed','aborted'].includes(event.status)) return;
    const id=event.parentToolCallId, call=calls.get(id);
    if(call && !call.admitted) return;
    const a=call?.a??correlated(root,(_,record)=>record.value.tool_call_id===id && record.value.role===event.agent);
    if(!a || a.role!==event.agent) return;
    const publication=notify(a,{tool_call_id:id,index:event.index,role:event.agent,status:event.status,child_id:event.id,session_file:event.sessionFile,
      ...(event.infrastructureEvidence?{infrastructure_evidence:event.infrastructureEvidence}:{})});
    if(event.status!=='started') return publication;
    // OMP's event bus need not await the callback before the child's first tool.
    const identity=delegateKey(root,event.id);
    starting.set(identity,publication);
    return publication.finally(()=>{ if(starting.get(identity)===publication) starting.delete(identity); });
  }
  function guardWrite(event,ctx) {
    const {toolName:tool,input}=event;
    if(ctx.agent?.kind!=='main' && bridgeDenied(tool,input)) return fail('request the main host operation');
    try {
      const scoped=scopes.guard(event,ctx);
      if(scoped) return scoped===true ? undefined : scoped;
    } catch(error) { return fail(error.message); }
    if(ctx.agent?.kind==='sub' && tool==='task') return nestedExecution(ctx);
    if(['ast_edit','apply_patch','notebook_edit'].includes(tool) || tool==='lsp' && ['rename','rename_file','code_actions'].includes(input?.action) && input.apply!==false)
      return fail('use scoped edit/write for changes');
    const file=['edit','write'].includes(tool);
    if(file && /^(?:agent|proc|xd):\/\//.test(input?.path)) return;
    if(!file && tool!=='bash') return;
    try {
      const agent=ctx.agent;
      if(agent?.kind==='sub' && ['explorer','req_analyzer'].includes(agent.name)) {
        if(!file) return;
        const base=attachedCoreRoot(ctx);
        return {input:mapTargets(input,name=>{
          if(/(^|[\\/])\.\.?([\\/]|$)/.test(name)) throw Error('ambiguous support path');
          const ref=(path.isAbsolute(name)?path.relative(base,name):name).replaceAll('\\','/');
          if(ref.startsWith(ROOT+'nested-support/') && /\.delegation\.json(?:\.tmp)?$/i.test(ref))
            throw Error('nested delegation record is host-owned');
          if(!/^\.(analysis|codegraph)\//.test(ref) && !(agent.depth===2 && agent.name==='explorer' && ref.startsWith(ROOT+'nested-support/')))
            throw Error('wrong support path kind');
          return checked(base,ref);
        })};
      }
      if(agent?.kind!=='sub' || !writers.has(agent.name)) {
        if(!file) return;
        return fail('assign writes to an approved writer role');
      }
      const cwd=attachedCoreRoot(ctx), session=ctx.sessionManager?.getSessionFile?.();
      const started=starting.get(delegateKey(cwd,agent.id));
      if(started) return started.then(()=>guardWrite(event,ctx),()=>fail('native start was not retained'));
      if(agent.depth===2 && agent.name==='worker' && !delegatedWorkspace(cwd,agent.id) && !file)
        return; // The nested guard enforces the read-only envelope.
      const current=agent.depth===2 ? nestedActor(cwd,agent,session) : actor(cwd,agent,session);
      if(file) return {input:mapTargets(input,name=>routeTarget(current,name))};
      const workspace=current.pilot ? cwd : current.delegated?.workspace??current.a.workspace;
      if(!workspace || !commandAt(input.command,workspace)) return fail(`run from the dispatched root with cd "${workspace}" && command`);
    } catch(error) { return fail(error.message); }
  }
  const {authorizeScope,verifyScope,scopeResult,createWorkflow}=scopes;
  return {attach,shutdown,remember,before,spawn,guardWrite,lifecycle,authorizeScope,verifyScope,scopeResult,createWorkflow,
    attempt:id=>calls.get(id)?.a};
}
