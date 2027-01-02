/** An attempt grants one native launch. A child must still prove the current
 * phase, approval, scope and native start every time it targets a file. */
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { isDeepStrictEqual as equal } from 'node:util';
import { digest, physical } from './advisor-session.mjs';
import { createScopeGuard, inspectBash } from './knowledge-scope-guard.mjs';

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
// One live attachment `{request,live}` per physical root. Never export or publish it: `request`
// is the authenticated channel. Rows and pending starts keep the attachment that created them,
// so clearing `live` revokes them at once and a replacement never inherits them. An unsettled
// row stays behind on purpose: it refuses a second launch under the same child ID.
const delegates = new Map(), hosts = new Map(), starting = new Map();

const SUITE = 'self-agents:guard-suite';
/** Answer this session's installation probes with its own start event; returns the removal. */
export function announceSuite(pi,start) {
  // The prototype method keeps a lookalike probe from collecting the start event.
  const off=pi.events?.on?.(SUITE,probe=>{ if(probe instanceof WeakSet) WeakSet.prototype.add.call(probe,start); });
  return ()=>{ if(typeof off==='function') off(); };
}
/** For a sibling entry, whose module graph shares nothing with the gate: tells whether the gate
 * that composes every policy is installed in the very session of the call. The start event object
 * is the only proof; a gate in another session has another one. Any doubt answers false. */
export function localSuite(pi,onStart) {
  let start, manager;
  pi.on('session_start',(event,ctx)=>{ start=event; manager=ctx?.sessionManager; return onStart?.(event,ctx); });
  // Bus callbacks have no context and use the captured session.
  return (ctx={sessionManager:manager})=>{
    if(!start || !manager || ctx.sessionManager!==manager) return false;
    const probe=new WeakSet();
    pi.events?.emit?.(SUITE,probe);
    return WeakSet.prototype.has.call(probe,start);
  };
}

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
  if(evidence(root,id,k.intent).approval_ref!==a.approval_ref) throw Error('intent approval changed');
  if(state.status!=='running' || state.workflow_definition_version!==6 || a.status!=='open' ||
     a.workflow_id!==id || a.attempt_id!==attemptId || boundary.attempt_id!==attemptId || boundary.workflow_id!==id ||
     a.role!==boundary.role || a.role!==state.active_agent || phases[a.phase]!==a.role ||
     a.phase!==state.current_state || boundary.state!==a.phase || boundary.dispatch_id!==a.dispatch_id ||
     !equal(a.boundary,k.correction_boundary??k.outstanding_boundary??k.expected_review) ||
     !equal(a.claim,k.dispatch_claim) || !equal(claim.boundary,a.boundary) ||
     claim.workflow_id!==id || claim.dispatch_id!==a.dispatch_id || parent.intent_digest!==k.intent.sha256 ||
     parent.entry_sequence!==state.history.length || !equal(parent.approval_snapshot,state.approval) ||
     !['approved','granted'].includes(state.approval.status) || state.approval.knowledge_approval_ref!==a.approval_ref ||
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
  if(!a) throw Error('no matching approved child start');
  return active(root,a.workflow_id,a.attempt_id);
}
function delegateKey(root,id) { return JSON.stringify([key(root),id]); }
function nestedActor(root,agent,session) {
  const row=delegates.get(delegateKey(root,agent.id));
  if(!row?.workspace || !row.owner.live || row.params.parent_id!==agent.parentId || agent.name!=='worker' || !row.session || row.session!==physical(session))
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
/** `onEvent` gets the matching start and, once the host settled it, the terminal: whichever
 * session observes them, the reserving one learns of exactly these. */
export async function reserveCoreWriter(cwd,agent,session,envelope,childId,callId,index,onEvent) {
  const root=physical(cwd), reason=coreNestedReason(root,agent,session,envelope);
  if(reason) throw Error(reason);
  const {a}=actor(root,agent,session), id=delegateKey(root,childId);
  if(!callId || childId!==agent.id+'.'+envelope.delegation_id || delegates.has(id)) throw Error('duplicate or invalid delegated launch');
  const owner=hosts.get(root);
  if(!owner) throw Error('no live host attachment');
  const params={workflow_id:a.workflow_id,attempt_id:a.attempt_id,parent_id:agent.id,child_id:childId,
    parent_tool_call_id:callId,allowed_paths:envelope.mutation_boundary.allowed_paths};
  const row={owner,agent,sessionFile:session,params,index,onEvent};
  // A lost reply may have reserved durable work. Do not retry the launch.
  delegates.set(id,row);
  const {result}=await owner.request('delegated-writer',{...params,status:'reserve'});
  if(!owner.live) throw Error('host attachment ended during the reservation');
  if(!path.isAbsolute(result.workspace) || !same(physical(result.workspace),result.workspace) ||
     same(result.workspace,root) || same(result.workspace,a.workspace)) throw Error('ambiguous nested workspace');
  row.workspace=result.workspace;
  return row.workspace;
}
export function delegatedWorkspace(cwd,childId) { return delegates.get(delegateKey(physical(cwd),childId))?.workspace; }
/** The reserved root, only for its proven live child. Undefined without a reservation; throws on a mismatch. */
export function delegatedRoot(ctx) {
  if(!delegatedWorkspace(ctx.cwd,ctx.agent.id)) return;
  return nestedActor(physical(ctx.cwd),ctx.agent,ctx.sessionManager?.getSessionFile?.()).delegated.workspace;
}
export async function releaseCoreWriter(cwd,event) {
  const root=physical(cwd), row=delegates.get(delegateKey(root,event.id));
  if(!row?.workspace || row.params.parent_tool_call_id!==event.parentToolCallId || row.index!==event.index || event.agent!=='worker') return false;
  if(event.status==='started') {
    if(row.session && row.session!==physical(event.sessionFile)) throw Error('delegated child changed');
    row.session=physical(event.sessionFile);
    // Also after the attachment ended: the child runs, although it gets no authority.
    row.onEvent?.(event);
    return false;
  }
  if(!row.owner.live || !['completed','failed','aborted'].includes(event.status) || !row.session || row.session!==physical(event.sessionFile) || row.closing) return false;
  row.closing=true;
  const {result}=await row.owner.request('delegated-writer',{...row.params,status:event.status});
  delegates.delete(delegateKey(root,event.id));
  row.onEvent?.(event);
  if(!result.late && result.disposition!=='integrated') console.warn('Delegated handback rejected; inspect the preserved workspace',result.reasons);
  return true;
}

const hostTools=new Set(['create_workflow','put_evidence','inspect','submit','operation','tester_stage',
  'native_event','delegated_writer','knowledge_dispatch_arm']);
const mutationModule=/\b(?:knowledge_(?:operations|runtime|activation|bootstrap|delivery_revision|transition|core|worktree|snapshot|recovery|return_correction|return_rejection)|tester_stage|runtime_state_publication)\b/i;
const MCP_READ_VERBS=new Set(['callers','callees','check','compare','explore','fetch','files','find','get','impact','inspect',
  'list','lookup','node','query','read','retrieve','search','status','view']);
const MCP_MUTATION_VERBS=new Set(['accept','add','apply','approve','archive','assign','cancel','close','commit','create',
  'decline','delete','draft','edit','grant','label','mark','merge','move','patch','post','publish','push','remove','rename',
  'reopen','reply','request','resolve','respond','restore','revoke','send','set','share','star','submit','sync','trash',
  'unresolve','unstar','update','upload','write']);
/** Verb classification of an `mcp__server_tool` name: not_mcp, mutating,
 * read_only or unknown. Mutation wins over a read verb (get_and_update). */
export function classifyMcpToolName(toolName) {
  const normalized=String(toolName??'').trim().toLowerCase();
  if(!normalized.startsWith('mcp__')) return 'not_mcp';
  const words=normalized.slice(5).split(/[_-]+/).filter(Boolean);
  if(!words.length) return 'unknown';
  if(words.some(word=>MCP_MUTATION_VERBS.has(word))) return 'mutating';
  if(words.some(word=>MCP_READ_VERBS.has(word))) return 'read_only';
  return 'unknown';
}
// Servers that act remotely: they hold no local file authority to classify.
const remoteMcp=/^mcp__(?:mcp[_-])?(?:atlassian|github)[_-]/;
// IntelliJ adapters whose payload names the one file they change.
const namedMcpWrites=new Set(['mcp__intellij_create_new_file','mcp__intellij_replace_text_in_file']);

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
  if(module==='tester_stage') return ['open','close','abandon','skip-unit'].includes(words[i+1]);
  return mutationModule.test(module);
}

// Cooperative command inspection, not a shell sandbox. Quoted arguments stay
// one word so a search, documentation example or patch is not an invocation.
function* shellSegments(command) {
  const words=[];
  for(const [token] of command.matchAll(/#[^\n]*|[;&|\n()]|(?:[^\s;&|()'"]+|'[^']*'|"(?:\\.|[^"\\])*")+/g)) {
    if(token.startsWith('#')) continue;
    if(/^[;&|\n()]$/.test(token)) yield words.splice(0);
    else words.push(token.replace(/'([^']*)'|"((?:\\.|[^"\\])*)"/g,(_,single,double)=>single??double.replace(/\\(["\\$`])/g,'$1')));
  }
  yield words;
}

function shellBridge(command) {
  for(const words of shellSegments(command)) if(bridgeCommand(words,command)) return true;
  return false;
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

/** V1 main effect policy, shared by the core guard and the boundary hook so the
 * two `tool_call` hooks cannot drift. Pure: the caller delivers any warning.
 * Returns undefined for tools this policy does not classify; the caller keeps
 * its existing handling for them. Otherwise returns `{effect:'allow'}`,
 * `{effect:'warn',reason}` (allowed; a live workflow never vetoes main outside
 * runtime) or `{effect:'refuse',reason}` for the whole call. */
export function classifyMainEffect(toolCall,ctx) {
  const tool=String(toolCall?.toolName??''), input=toolCall?.input;
  // Registered host tools are main's legitimate route; raw entrypoints are not.
  if(!hostTools.has(tool.replaceAll('-','_')) && bridgeDenied(tool,input))
    return {effect:'refuse',reason:'main reaches the internal host only through registered host tools, not a bridge'};
  let root;
  try {
    const effect=mainEffect(tool,input);
    if(!effect) return;
    if(effect.read) return {effect:'allow'};
    root=attachedCoreRoot(ctx);
    if(effect.shell!==undefined) {
      if(tool!=='bash' || !checkpointCommand(input,root)) shellRuntime('main',effect,root,root);
      return {effect:'allow'};
    }
    const dirs=runtimeDirs(root);
    for(const name of effect.targets)
      if(runtimeHit(dirs,path.resolve(root,name),true))
        throw Error('main may not mutate workflow runtime state of any worktree; the whole batch is refused');
  } catch(error) { return {effect:'refuse',reason:error.message}; }
  const live=liveWorkflows(root);
  return live.length ? {effect:'warn',reason:`write proceeds beside live workflow(s) ${live.join(', ')}`} : {effect:'allow'};
}
/** What a main call does: undefined (unclassified), `{read}`, `{shell,cwd}` for
 * a literal scan, or `{targets}`. An effect no payload or bound preview
 * determines throws, refusing the call. */
function mainEffect(tool,input) {
  if(['bash','shell','exec','exec_command'].includes(tool)) {
    const command=input?.command??input?.cmd;
    const words=Array.isArray(command) ? command : typeof command==='string' && Array.isArray(input?.args) ? [command,...input.args] : undefined;
    if(!words && typeof command!=='string') return;
    return {shell:words??command,cwd:input?.cwd??input?.workdir};
  }
  if(['python','python_eval'].includes(tool)) {
    const code=input?.code??input?.script;
    return typeof code==='string' ? {shell:code,cwd:input?.cwd} : undefined;
  }
  if(tool.toLowerCase().startsWith('mcp__')) return mcpEffect(tool,input);
  if(['edit','write','apply_patch'].includes(tool) && typeof input?.path==='string' && input.path.startsWith('xd://')) {
    const device=input.path.slice(5);
    if(!device.toLowerCase().startsWith('mcp__')) return;
    let args;
    try { args=typeof input.content==='string' ? JSON.parse(input.content) : input.content; } catch {}
    return mcpEffect(device,args);
  }
  if(tool==='lsp' && input?.action!=='rename_file') {
    // Rename and an applied code action edit files only the language server
    // knows; without a bound preview their effect set is undetermined.
    if(input?.action==='rename' && input.apply!==false || input?.action==='code_actions' && input.apply===true)
      throw Error(`lsp ${input.action} applies an opaque workspace edit that no bound preview determines; preview with apply:false and make the edits explicitly`);
    return {read:true};
  }
  const targets=mainTargets(tool,input);
  return targets && {targets};
}
/** A direct, xd:// or shell-wrapped MCP call: undefined for remote servers,
 * read-only, the named target, or a refusal for an opaque local mutation. */
function mcpEffect(name,args) {
  const id=name.toLowerCase();
  if(remoteMcp.test(id)) return;
  if(namedMcpWrites.has(id)) {
    const file=args?.pathInProject, project=args?.projectPath;
    if(typeof file!=='string' || !file.trim()) throw Error(`${name} names no determinable target file`);
    // An explicit projectPath roots the file; otherwise the attached checkout does.
    return {targets:[typeof project==='string' && project && !path.isAbsolute(file) ? path.join(project,file) : file]};
  }
  if(classifyMcpToolName(id)==='read_only') return {read:true};
  throw Error(`main may not run opaque MCP mutation ${name}: its file effects are undetermined and no bound preview names them`);
}
// The closed set of read-only checkpoint commands main may run although they name runtime state
// (RUNTIME_CONTRACT, Main operations). Every flag is spelled in full; `!` marks a required one
// and `+` a repeatable one. Anything not listed fails closed.
const PREVIEWS='transition-publish|ordinary-publish|activation-plan|activation-intent|core-prepare|core-review-prepare';
const RUNTIME_PHASES={
  'scope-plan':{'--implementation-plan!':'path','--planned-path!+':'path','--control-path+':'path',
    '--verification-revision':'evidence'},
  'activation-plan':{'--core-request!':'evidence'}, 'activation-intent':{'--core-request!':'evidence'},
  'core-prepare':{'--core-request!':'evidence'}, 'core-review-prepare':{'--core-request!':'evidence'},
  'core-complete':{},
  'core-request-build':{'--core-request!':'evidence','--preflight-operation!':PREVIEWS,'--expected-state-sha256':'sha'},
  'core-request-preflight':{'--core-request!':'evidence','--preflight-operation!':PREVIEWS,'--expected-state-sha256':'sha'},
};
const CHECKPOINTS={
  'validate_runtime_state.py':{'--state!':'state'},
  'validate_subagent_dispatch.py':{'--root!':'.','--runtime!':'state','--dispatch!':'evidence'},
  'check_knowledge_targets.py':{'--contract!':'v2','--root!':'.','--workflow-id!':'workflow','--phase!':'result',
    '--intent!':'evidence','--intent-sha256!':'sha','--dispatch-id!':'id','--dispatch-baseline!':'evidence',
    '--dispatch-baseline-sha256!':'sha','--previous-result':'evidence','--previous-result-sha256':'sha'},
  'build_test_execution_plan.py':{'--root!':'.','--plan!':'file','--source-change-ref!':'file',
    '--testing-source-state!':'IMPLEMENTATION|REMEDIATION|TEST_REMEDIATION','--runtime-state!':'state',
    '--runtime-state-sha256!':'sha','--verification-plan-ref':'path','--impact-handoff':'evidence',
    '--trigger-evaluation':'evidence'},
};
const bashFields=new Set(['command','cwd','workdir','timeout','pty','i','description']);
/** Whether this whole bash call is exactly one checkpoint command at the attached checkout root.
 * It reads the raw text, before any segment or quote is discarded: bare or simply quoted literals
 * separated by spaces only. A cooperative classifier; identity and pins stay with the validators.
 * Generic operands are checked against every worktree's runtime tree: a nested worktree's runtime
 * lacks the attached prefix. A failed worktree inventory withholds the exception. */
function checkpointCommand(input,root) {
  const command=input.command;
  if(typeof command!=='string' || Object.keys(input).some(name=>!bashFields.has(name))) return false;
  const literal=/"([^"$`\\!\r\n]*)"|'([^'\r\n]*)'|[\w./:@+,=-]+/;
  if(!new RegExp(`^(?:${literal.source})(?: +(?:${literal.source}))*$`).test(command)) return false;
  const words=[...command.matchAll(new RegExp(literal,'g'))].map(match=>({text:match[1]??match[2]??match[0],bare:!/^["']/.test(match[0])}));
  const script=/^\.agents\/scripts\/([\w-]+\.py)$/.exec(words[1]?.text)?.[1];
  if(!words[0].bare || words[0].text!=='python' || !words[1]?.bare || !script) return false;
  let at=2;
  if(script==='check_knowledge_targets.py' && !(words[2]?.bare && words[at++].text==='reconcile')) return false;
  const given=new Map();
  for(;at<words.length;at++) {
    const {text:flag,bare}=words[at];
    if(!bare || !/^--[a-z][a-z0-9-]*$/.test(flag)) return false;
    const value=words[++at]?.text;
    if(value===undefined || value.startsWith('-')) return false;
    given.set(flag,[...given.get(flag)??[],value]);
  }
  const phase=given.get('--phase')?.[0];
  const form=script==='knowledge_runtime.py' ? Object.hasOwn(RUNTIME_PHASES,phase??'') &&
    {'--root!':'.','--state!':'state','--phase!':phase,...RUNTIME_PHASES[phase]} : Object.hasOwn(CHECKPOINTS,script) && CHECKPOINTS[script];
  if(!form) return false;
  const state=given.get('--state')??given.get('--runtime')??given.get('--runtime-state');
  const id=given.get('--workflow-id')?.[0]??state?.[0].slice(ROOT.length).replace(/\.json$/,'');
  if(!/^[A-Za-z0-9_-]{1,80}$/.test(id??'')) return false;
  const evidenceValue=value=>value.startsWith(evidenceRoot(id)) && Boolean(checked(root,value));
  let dirs;
  const pathValue=value=>!runtimePath(value) && !runtimeHit(dirs,checked(root,value),false);
  const kinds={state:value=>value===ROOT+id+'.json' && Boolean(checked(root,value)), workflow:value=>value===id,
    evidence:evidenceValue, path:pathValue, file:value=>evidenceValue(value) || pathValue(value),
    sha:value=>/^[0-9a-f]{64}$/.test(value), id:value=>/^[A-Za-z0-9][\w.:-]*$/.test(value)};
  const valid=(kind,value)=>Object.hasOwn(kinds,kind) ? kinds[kind](value) : kind.split('|').includes(value);
  const pinned=new Set();
  try {
    if(!same(physical(path.resolve(root,input.cwd??input.workdir??'.')),root) ||
       !fs.existsSync(checked(root,'.agents/scripts/'+script))) return false;
    dirs=runtimeDirs(root);
    for(const [entry,kind] of Object.entries(form)) {
      const flag=entry.replace(/[!+]+$/,''), values=given.get(flag)??[];
      if(!values.length && entry.includes('!') || values.length>1 && !entry.endsWith('+') ||
         !values.every(value=>valid(kind,value))) return false;
      given.delete(flag);
      // A pin is meaningless without the evidence it names, and that evidence never goes unpinned.
      if(kind==='sha' && flag!=='--expected-state-sha256' && Boolean(values.length)!==pinned.has(flag.slice(0,-7))) return false;
      if(values.length) pinned.add(flag);
    }
  } catch { return false; }
  return given.size===0;
}
/** The literal shell policy shared by main, the reviewer and pinned external writers,
 * except a writer whose level is `full` under a valid bash policy:
 * refuse a command naming runtime state of any worktree, or a mutating command
 * whose working directory (ctx.cwd plus the call's cwd) is runtime state.
 * `effect` is mainEffect's `{shell,cwd}`. Throws the refusal. */
function shellRuntime(who,effect,cwd,root) {
  const base=path.resolve(cwd,typeof effect.cwd==='string' ? effect.cwd : '.');
  const files=shellPaths(effect.shell,[base],[]);
  const dirs=runtimeDirs(root,true);
  if(files.some(file=>runtimeHit(dirs,file,false)))
    throw Error(`${who} commands may not name workflow runtime state of any worktree; the whole command is refused`);
  if(runtimeHit(dirs,base,false) && shellMutates(effect.shell))
    throw Error(`${who} may not run a mutating command from workflow runtime state; the whole command is refused`);
}
/** `runtimeAllowed` drops only the runtime-path refusals; opaque MCP wrappers stay refused. */
function childShellRuntime(role,input,cwd,root,runtimeAllowed=false) {
  const effect=mainEffect('bash',input);
  if(!effect) throw Error(`${role} bash needs a literal command`);
  if(runtimeAllowed) shellPaths(effect.shell,[cwd],[]);
  else shellRuntime(role,effect,cwd,root);
}
/** One `inspect` call of a depth-one reviewer, which has no pin. Throws the refusal. */
export function inspectReviewerBash(input,ctx) {
  const root=attachedCoreRoot(ctx);
  inspectBash('code_reviewer',input,root,root,checked,childShellRuntime);
}
// `>|` is one redirection, not a pipe that would start a new segment.
const shellWords=command=>typeof command==='string' ? shellSegments(command.replace(/>\|/g,'>')) : [command.map(String)];
const shellPrefix=/^(?:\w+=.*|env|exec|command|time|nohup|sudo)$/;
const readCommands=new Set(['[','cat','cd','dir','echo','file','find','grep','head','less','ls','md5sum','more','popd',
  'printf','pushd','pwd','rg','sha256sum','stat','tail','test','tree','true','type','wc','which']);
const readGit=new Set(['diff','log','ls-files','rev-parse','show','status']);
/** Fail closed: anything but a known reader, or any write redirection, mutates. */
function shellMutates(command) {
  for(const words of shellWords(command)) {
    if(words.some(word=>word.replace(/\d*>&(?:\d+|-)$/,'').includes('>'))) return true;
    let i=0;
    while(shellPrefix.test(words[i]??'')) i++;
    const exe=(words[i]??'').split(/[\\/]/).at(-1).toLowerCase().replace(/\.exe$/,'');
    if(!exe) continue;
    if(exe==='git') {
      if(!readGit.has(words.slice(i+1).find(word=>!word.startsWith('-')))) return true;
    } else if(!readCommands.has(exe) || exe==='find' && words.some(word=>/^-(?:delete|exec|execdir|ok|okdir|fprint\w*|fls)$/.test(word)))
      return true;
  }
  return false;
}
/** Cooperative literal scan, not a sandbox: every path-like word of every
 * segment, inner quoted commands (`bash -c "..."`) included, resolved against
 * the base and each directory a preceding `cd` may enter. Redirections attached
 * to a word (`x>f`, `2>>f`, `&>f`, `<f`) split off their target. Only a named
 * runtime path or its contents counts, not an ancestor. Variables, globs and
 * computed paths stay unseen. Also refuses opaque `mcp-<server>` wrappers. */
function shellPaths(command,cwds,files) {
  for(const words of shellWords(command)) {
    let i=0;
    while(shellPrefix.test(words[i]??'')) i++;
    mcpWrapper(words.slice(i));
    const target=/^(?:cd|pushd)$/.test(words[i]??'') ? words[i+1]==='--' ? words[i+2] : words[i+1] : undefined;
    // The shell finds a bare executable on PATH, never in the working directory.
    const exe=/[\\/<>]/.test(words[i]??'/') ? -1 : i;
    for(const [index,word] of words.entries()) {
      // A quoted word may be an inner command, inline code with its own literals, or one path with spaces.
      if(/[\s'"()]/.test(word)) shellPaths(word,cwds,files);
      if(index===exe) continue;
      for(const piece of word.split(/\d*[<>]+&?/)) for(const part of new Set([piece,...piece.split(/[=,]/)])) {
        if(!part || /^[a-z][\w+.-]*:\/\//i.test(part)) continue;
        const name=process.platform==='win32' ? part.replace(/^\/([a-z])(?=\/|$)/i,'$1:') : part;
        // A bare name resolves in every working directory, the base included.
        for(const cwd of cwds) files.push(path.resolve(cwd,name));
      }
    }
    if(target && target!=='-' && !target.startsWith('~') && cwds.length<16)
      cwds.push(...cwds.map(cwd=>path.resolve(cwd,target)));
  }
  return files;
}
function mcpWrapper(words) {
  if(words.some(word=>/^(?:-h|--help)$/.test(word))) return;
  const exe=(words[0]??'').split(/[\\/]/).at(-1).toLowerCase().replace(/\.(?:exe|cmd)$/,'');
  const server=/^mcp-([\w.-]+)$/.exec(exe)?.[1], sub=words[1];
  const name=exe.startsWith('mcp__') ? exe : server && sub && !sub.startsWith('-') ? `mcp__${server}_${sub}` : undefined;
  // A named-file wrapper's path is one of the literal words the scan checks.
  if(name && !namedMcpWrites.has(name.toLowerCase())) mcpEffect(name);
}
/** Every file a main mutation names, sources and destinations alike; undefined
 * for tools this policy does not classify. Child routing keeps `mapTargets`. */
function mainTargets(tool,input) {
  const targets=[];
  const add=name=>{
    if(typeof name!=='string' || !name.trim()) throw Error('explicit target path required');
    targets.push(name.startsWith('file:') ? fileURLToPath(name) : name);
    return name;
  };
  if(['edit','write','apply_patch'].includes(tool)) {
    if(!input || typeof input!=='object') throw Error('explicit target path required');
    if(/^(?:agent|proc|xd):\/\//.test(input.path)) return;
    // A batch without a top-level path names each member's file itself.
    if(input.path==null && typeof input.input!=='string' && Array.isArray(input.edits) && input.edits.length)
      for(const edit of input.edits) { add(edit?.path); if(edit.rename!=null) add(edit.rename); }
    else mapTargets(input,add);
  } else if(tool==='ast_edit') {
    const paths=Array.isArray(input?.paths) ? input.paths : [input?.path];
    if(!paths.length) throw Error('explicit target path required');
    // A glob reaches everything below its static prefix; an empty prefix is the checkout.
    for(const name of paths) {
      if(typeof name!=='string') { add(name); continue; }
      const parts=name.split(/[\\/]/), glob=parts.findIndex(part=>/[*?[\]{}]/.test(part));
      add((glob<0 ? parts : parts.slice(0,glob)).join('/')||'.');
    }
  } else if(tool==='notebook_edit') add(input?.path??input?.notebook_path);
  else if(tool==='lsp' && input?.action==='rename_file' && input.apply!==false) {
    add(input.file); add(input.new_name);
    // The destination may be read relative to the source's directory as well.
    if(!path.isAbsolute(input.new_name)) add(path.join(path.dirname(input.file),input.new_name));
  } else return;
  return targets;
}
// Runtime containment folds case everywhere: refusing a case alias on a
// case-sensitive filesystem only refuses a path that merely looks like runtime.
const fold=value=>value.toLowerCase();
// Inside a runtime tree or the tree itself, lexically or physically. `strict`
// (named file effects) also counts an ancestor whose move/delete carries a tree
// and refuses an unresolvable location; a scanned shell word then only misses.
function runtimeHit(dirs,file,strict) {
  const hit=spelling=>{
    const f=fold(spelling);
    return dirs.some(dir=>f===dir || f.startsWith(dir+path.sep) || strict && dir.startsWith(f+path.sep));
  };
  if(hit(file)) return true;
  let real;
  try { real=physicalOf(file); } catch(error) { if(strict) throw error; return false; }
  return hit(real);
}
// Every worktree's runtime tree, lexically and physically. Recomputed per call:
// worktrees and links can change between calls. `lenient` (cooperative shell
// scan) keeps the attached runtime when listing fails instead of refusing.
function runtimeDirs(root,lenient=false) {
  const listed=spawnSync('git',['worktree','list','--porcelain'],
    {cwd:root,encoding:'utf8',windowsHide:true,timeout:10000,killSignal:'SIGKILL',maxBuffer:1024*1024});
  const ok=!listed.error && listed.status===0;
  // Outside Git only the attached checkout can hold runtime state.
  if(!ok && !lenient && (listed.error || !/not a git repository/i.test(listed.stderr??'')))
    throw Error('runtime protection cannot list the repository worktrees');
  const trees=[root];
  if(ok)
    for(const line of listed.stdout.split(/\r?\n/)) if(line.startsWith('worktree ')) trees.push(line.slice(9));
  return [...new Set(trees.flatMap(tree=>{ const dir=path.resolve(tree,ROOT); return [dir,physicalOf(dir)]; }).map(fold))];
}
// Realpath of the deepest existing ancestor plus the missing suffix. A dangling
// link still decides where its missing children would land.
function physicalOf(file) {
  const suffix=[];
  for(let hops=0;;) {
    try { return path.join(fs.realpathSync.native(file),...suffix); }
    catch(error) { if(!['ENOENT','ENOTDIR'].includes(error.code)) throw error; }
    let link;
    try { link=fs.lstatSync(file); } catch {}
    if(link?.isSymbolicLink()) {
      if(++hops>40) throw Error('runtime protection found a link loop');
      file=path.resolve(path.dirname(file),fs.readlinkSync(file));
      continue;
    }
    const parent=path.dirname(file);
    if(parent===file) return path.join(file,...suffix);
    suffix.unshift(path.basename(file));
    file=parent;
  }
}
function liveWorkflows(root) {
  let ids;
  try { ids=workflowIds(root); }
  catch(error) { return [`runtime root (${error.message})`]; }
  // An unreadable state is reported as live: the warning errs toward visibility.
  return ids.filter(id=>{ try { return stateFor(root,id).status==='running'; } catch { return true; } });
}
function routeTarget(current,requested) {
  const {a,boundary,root,state,correction,delegated}=current;
  if(typeof requested!=='string' || !requested || requested.trim()!==requested || /(^|[\\/])\.\.?([\\/]|$)|[\r\n]/.test(requested)) throw Error('ambiguous path');
  const workspace=delegated?.workspace??a.workspace;
  const absolute=path.isAbsolute(requested);
  const local=absolute ? path.relative(root,requested) : requested;
  const control=local.replaceAll('\\','/');
  if(runtimePath(control)) {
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
  const allowed=delegated?.params.allowed_paths??boundary.allowed_paths;
  const matches=allowed.filter(p=>same(p,ref));
  const approved=state.approval;
  const has=fields=>fields.some(field=>approved[field]?.some(p=>same(p,ref)));
  const production=has(['approved_scope','approved_remediation_scope']);
  const tests=has(['approved_verification_scope','approved_remediation_verification_scope']);
  if(matches.length!==1 || runtimePath(ref) || production===tests || tests!==(state.active_agent==='tester') ||
     !a.allowed_paths.includes(matches[0]))
    throw Error('wrong role or path outside exact approved scope');
  return checked(workspace,matches[0]);
}
function commandAt(command,workspace) {
  const match=/^\s*cd\s+(?:--\s+)?(?:"([^"$`]+)"|'([^']+)'|([^\s;&|]+))\s*&&\s*\S/.exec(command??'');
  const cwd=match?.[1]??match?.[2]??match?.[3];
  return cwd && path.isAbsolute(cwd) && same(physical(cwd),workspace);
}
export function createCoreTaskGuard(pi) {
  const claims=new Map(), calls=new Map();
  let root, owner, bound;
  const scopes=createScopeGuard(pi,()=>root,checked,mapTargets,(base,file)=>runtimeHit(runtimeDirs(base),file,true),childShellRuntime);
  /** Grant the checkout to an authenticated channel; returns the revocation of this grant alone. */
  function attach(ctx,request) {
    const base=attachedCoreRoot(ctx);
    if(hosts.has(base)) throw Error('this checkout already has a live host attachment');
    const mine={request,live:true};
    root=base; owner=mine; hosts.set(base,mine);
    return ()=>{ if(owner===mine) shutdown(); };
  }
  function shutdown() {
    if(owner) { owner.live=false; hosts.delete(root); }
    scopes.shutdown();
    claims.clear();
    calls.clear();
    root=undefined;
    owner=undefined;
  }
  // A child keeps the attachment it started under, or none; it never borrows a later one.
  function keepAttachment(ctx) { bound=hosts.get(attachedCoreRoot(ctx))??{live:false}; }
  const attachmentLive=()=>!bound || bound.live;
  function remember(params,response) {
    if(!response.reservation || !owner) return;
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
      if(scopes.before(event,ctx,items,markers.length>0)) return;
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
    return owner.request('native-event',{workflow_id:a.workflow_id,attempt_id:a.attempt_id,event},extra);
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
      if(calls.get(id)!==call) return fail('host attachment ended during admission');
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
    const publication=notify(a,{tool_call_id:id,index:event.index,role:event.agent,status:event.status,child_id:event.id,session_file:event.sessionFile});
    if(event.status!=='started') return publication;
    // OMP's event bus need not await the callback before the child's first tool.
    const identity=delegateKey(root,event.id), pending={owner,publication};
    starting.set(identity,pending);
    return publication.finally(()=>{ if(starting.get(identity)===pending) starting.delete(identity); });
  }
  function guardWrite(event,ctx) {
    const {toolName:tool,input}=event;
    if(ctx.agent?.kind==='main') {
      // V1: main's effect policy runs before any declaration or role check.
      const verdict=classifyMainEffect(event,ctx);
      if(verdict?.effect==='refuse') return fail(verdict.reason);
      if(verdict?.effect==='warn') warnMain(ctx,verdict.reason);
      if(verdict) return;
    } else if(bridgeDenied(tool,input)) return fail('request the main host operation');
    try {
      // Once its attachment ended a child is unpinned: without its ID the lookup cannot reach a replacement's row.
      const scoped=scopes.guard(event,attachmentLive() ? ctx : {cwd:ctx.cwd,agent:{kind:ctx.agent.kind,name:ctx.agent.name}});
      if(scoped) return scoped===true ? undefined : scoped;
    } catch(error) { return error.complete ? {block:true,reason:`Knowledge: ${error.message}.`} : fail(error.message); }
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
      if(started) return started.publication.then(()=>started.owner.live ? guardWrite(event,ctx) : fail('native start was not retained'),
        ()=>fail('native start was not retained'));
      if(agent.depth===2 && agent.name==='worker' && !delegates.has(delegateKey(cwd,agent.id)) && !file)
        return; // No production reservation: the nested guard enforces the read-only envelope.
      if(agent.depth===2 && !attachmentLive()) throw Error('no matching delegated writer');
      const current=agent.depth===2 ? nestedActor(cwd,agent,session) : actor(cwd,agent,session);
      if(file) return {input:mapTargets(input,name=>routeTarget(current,name))};
      const workspace=current.delegated?.workspace??current.a.workspace;
      if(!workspace || !commandAt(input.command,workspace)) return fail(`run from the dispatched root with cd "${workspace}" && command`);
    } catch(error) { return fail(error.message); }
  }
  let warned;
  function warnMain(ctx,reason) {
    if(warned===reason) return; // one notice per distinct set of live workflows
    warned=reason;
    const text=`Knowledge: ${reason}; main is not fenced outside runtime.`;
    if(ctx.ui?.notify) ctx.ui.notify(text,'warning'); else console.warn(text);
  }
  const {scopeResult,createWorkflow}=scopes;
  return {attach,shutdown,keepAttachment,attachmentLive,remember,before,spawn,guardWrite,lifecycle,scopeResult,createWorkflow,
    attempt:id=>calls.get(id)?.a};
}
