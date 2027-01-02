/** External writer declarations (one `TARGETS:` line per writer item) are
 * separate from managed claims. No marker, agent name, model-supplied tool
 * list or absence of an attempt grants a write. */
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { digest, physical } from './advisor-session.mjs';
import { bashLevel, bashRefusal, policyWarning, requireInspectFields, requireInspectView } from './omp-bash-policy.mjs';

const inventoryScript=fileURLToPath(new URL('./knowledge_inventory.py',import.meta.url));
const adapterRoot=fileURLToPath(new URL('../../.omp/agents/',import.meta.url));
const testPath=/(^|\/)(tests?|__tests__|specs?)(\/|$)|(^|\/)test_[^/]+(?<!\.md)$|\.(test|spec)\.[^/]+$/i;
const support=new Set(['req_analyzer','explorer']);
const readTools=new Set(['read','grep','glob','find','ls','web_search','ast_grep','yield']);
const queries=new Set(['diagnostics','definition','references','hover','symbols','type_definition','implementation','status','capabilities']);
const readable=(tool,input)=>readTools.has(tool) || tool==='lsp' && queries.has(input?.action);
const requireScope=(ok,message)=>{ if(!ok) throw Error(message); };
const safeRole=role=>typeof role==='string' && /^[a-z][a-z0-9_-]*$/.test(role);
// Every line starting with the keyword counts, so a malformed or repeated line
// can never hide behind a valid one.
const targetsKeyword=/^\s*TARGETS\b/;
const declaredKinds={implementer:'production',worker:'production',tester:'test',planner:'plan'};
const runtimeRef=/(^|\/)\.agents\/orchestration\/runtime(?:\/|$)/i;
const EXPLORE='mcp__codegraph_explore';
const queryUsage=`only one literal ${EXPLORE} call is allowed in bash: -h, or 'query' or --query 'query' with optional --maxFiles N and --projectPath 'dir'; use --query instead of JSON, and no other flags, composition, expansion or tool fields`;
// One whole shell word: single-quoted, double-quoted without expansion, or bare.
const shellWord=/'([^'\x00-\x1f\x7f]*)'|"([^"$`\\!\x00-\x1f\x7f]*)"|([\w./:@,+-]+)/;
const exploreCommand=new RegExp(`^${EXPLORE}(?: +(?:${shellWord.source}))+$`);
const lines=text=>String(text??'').split(/\r?\n/);
const pathKind=ref=>/^\.agents\/plans\//i.test(ref)?'plan':testPath.test(ref)?'test':'production';

// Native task discovery can include bundled or installed agents with no
// project file. Only accept a host-advertised read-only definition; every
// actual call still passes the same allowlist (including additive tools).
function readerProfile(pi,root,role) {
  if(!safeRole(role) || support.has(role) || ['implementer','worker','tester','planner','main'].includes(role)) return;
  const local=path.join(root,'.omp','agents',role+'.md');
  const file=fs.existsSync(local)?local:path.join(adapterRoot,role+'.md');
  if(fs.existsSync(file)) {
    const text=fs.readFileSync(file,'utf8').replaceAll('\r\n','\n');
    const header=/^---\n([\s\S]*?)\n---(?:\n|$)/.exec(text)?.[1];
    if(!header || !header.split('\n').includes('name: '+role) || (header.match(/^tools:/gm)??[]).length!==1) return;
    const tools=/^tools:\n((?: +-[ ]+[a-z_]+(?:\n|$))+)(?=\S|$)/m.exec(header)?.[1].trim().split(/\s*- +/).filter(Boolean);
    if(!tools?.length || !tools.every(t=>readTools.has(t) || t==='lsp' || role==='code_reviewer' && t==='bash')) return;
    return digest(header);
  }
  const task=pi?.getAllTools?.().find(t=>t.name==='task');
  const props=task?.parameters?.properties??task?.parameters?.shape;
  const agent=props?.tasks?.items?.properties?.agent??props?.tasks?.element?.shape?.agent??props?.agent;
  const roles=agent?.options??agent?.enum??agent?.anyOf?.map(entry=>entry.const);
  const tagged=task?.description?.split('\n').find(line=>new RegExp('^\\s*[-*]?\\s*`?'+role+'`?(?:\\s|:).*?\\breadonly\\b','i').test(line.replace(/read[ -]only/ig,'readonly')));
  if(Array.isArray(roles) && roles.includes(role) && tagged) return digest(tagged);
}

function inventory(root) {
  const result=spawnSync('python',['-B',inventoryScript,'--inventory','--root',root],{cwd:root,encoding:'utf8',windowsHide:true,
    timeout:10000,killSignal:'SIGKILL',maxBuffer:4*1024*1024});
  requireScope(!result.error && result.status===0,
    `incomplete workflow inventory: python ${result.error?.code??'failed'}`);
  const raw=result.stdout;
  let report;
  try { report=JSON.parse(raw); }
  catch { throw Error('incomplete workflow inventory: invalid response'); }
  requireScope(typeof report?.unsettled==='boolean' && Array.isArray(report.workflows) &&
    Array.isArray(report.warnings) && report.warnings.every(name=>typeof name==='string' && name.length),
    'incomplete workflow inventory');
  return report;
}

// Unreadable states warn without overriding a readable workflow in this checkout.
function writerWindow(root,writers,ctx) {
  const report=inventory(root);
  for(const name of report.warnings) {
    const text=`Knowledge: unreadable workflow state: ${name}`;
    if(ctx.ui?.notify) ctx.ui.notify(text,'warning'); else console.warn(text);
  }
  requireScope(!report.unsettled || writers.every(row=>row.role==='planner'),
    'workflow conflict: only external planners may write while a workflow is running in this checkout');
}

function exactPath(root,ref,checked) {
  requireScope(typeof ref==='string' && ref.trim()===ref && !/[?*]/.test(ref) &&
    !/(^|\/)\.agents\/orchestration\/runtime(?:\/|$)/i.test(ref),'protected or ambiguous target');
  const file=checked(root,ref);
  let dir=root;
  for(const part of ref.split('/')) {
    if(fs.existsSync(dir)) requireScope(!fs.readdirSync(dir).some(p=>p!==part && p.toLowerCase()===part.toLowerCase()),'case-alias target');
    dir=path.join(dir,part);
  }
  return file;
}

// The writer's single declaration line, split into its comma-separated entries.
function declaration(text) {
  const found=lines(text).filter(line=>targetsKeyword.test(line));
  requireScope(found.length,'missing TARGETS: line (a DIRECT_SCOPE or PLAN_SCOPE marker is no declaration)');
  requireScope(found.length===1,`${found.length} TARGETS lines; declare exactly one`);
  const match=/^TARGETS: (.*)$/.exec(found[0]);
  requireScope(match,'malformed TARGETS line; start the line with "TARGETS: " and list paths after it');
  const refs=match[1].split(',').map(ref=>ref.trim());
  requireScope(refs.every(Boolean),'empty target (trailing, leading or doubled comma)');
  return refs;
}

// One `*` in the final component, expanded once over the files that exist now.
function declaredGlob(root,ref,checked) {
  const slash=ref.lastIndexOf('/'), dir=ref.slice(0,Math.max(slash,0)), name=ref.slice(slash+1);
  requireScope(!/[*?]/.test(dir) && !name.includes('?') && name.split('*').length===2,
    `unsupported glob pattern ${ref}; use one * in the final path component`);
  const [prefix,suffix]=name.split('*');
  const parent=dir?path.dirname(checked(root,dir+'/.glob')):root;
  const entries=fs.existsSync(parent)?fs.readdirSync(parent,{withFileTypes:true}):[];
  const files=entries.filter(e=>e.isFile() && e.name.length>=prefix.length+suffix.length &&
    e.name.startsWith(prefix) && e.name.endsWith(suffix)).map(e=>(dir?dir+'/':'')+e.name).sort();
  requireScope(files.length,`glob ${ref} matches no existing file`);
  return files;
}

// Checkout-relative, slash-only, role-kind files outside every runtime tree.
function declaredFiles(root,role,ref,checked,isRuntime) {
  requireScope(!path.isAbsolute(ref) && !/^[A-Za-z]:/.test(ref),
    `absolute path ${ref} is outside the checkout-relative form; declare a path relative to the checkout`);
  requireScope(!ref.includes('\\'),`${ref} uses a backslash; use forward slashes only`);
  requireScope(!ref.split('/').some(part=>part==='..' || part==='.'),`${ref} uses traversal that escapes the checkout`);
  requireScope(!runtimeRef.test(ref),`${ref} is a runtime path`);
  const files=/[*?]/.test(ref) ? declaredGlob(root,ref,checked) : [ref];
  const kind=declaredKinds[role];
  for(const file of files) {
    requireScope(pathKind(file)===kind,`${role} may target only ${kind} files, but ${file} is a ${pathKind(file)} path (wrong path kind for the role)`);
    exactPath(root,file,checked);
    requireScope(!isRuntime(root,path.join(root,file)),`${file} resolves to a runtime path`);
  }
  return files;
}

function exploreFields(input) {
  const {query,i,maxFiles,projectPath,...rest}=input??{};
  requireScope(!Object.keys(rest).length && typeof query==='string' && query.trim() && (i===undefined || typeof i==='string') &&
    (maxFiles==null || Number.isSafeInteger(maxFiles) && maxFiles>0) && (projectPath==null || typeof projectPath==='string'),
    `${EXPLORE} takes a nonblank string query, optional string i, positive integer maxFiles and string projectPath, and no other field`);
  return {projectPath};
}
// Match the original text in full: a dropped comment or quote could hide a second command.
// Returns undefined for help, which needs no index.
function exploreShell(input) {
  const {command,i,timeout,pty,...rest}=input??{};
  requireScope(typeof command==='string' && exploreCommand.test(command) && (i==null || typeof i==='string') &&
    (timeout==null || Number.isFinite(timeout)) && (pty==null || pty===false) && Object.values(rest).every(value=>value==null),queryUsage);
  const words=[...command.slice(EXPLORE.length).matchAll(new RegExp(shellWord,'g'))]
    .map(([,single,double,bare])=>({text:single??double??bare,bare:bare!==undefined}));
  if(words.length===1 && words[0].bare && /^(?:-h|--help)$/.test(words[0].text)) return;
  const args={};
  for(let at=0;at<words.length;at++) {
    const flag=words[at].bare && /^--(query|maxFiles|projectPath)$/.exec(words[at].text)?.[1];
    const name=flag||'query', value=words[flag?++at:at]?.text;
    // The CLI reads a leading @ or - as a file, stdin or option even when quoted.
    requireScope(value && !/^\s*[@-]/.test(value) && !Object.hasOwn(args,name),queryUsage);
    args[name]=value;
  }
  if(args.maxFiles!==undefined) {
    requireScope(/^[1-9]\d*$/.test(args.maxFiles),queryUsage);
    args.maxFiles=Number(args.maxFiles);
  }
  return exploreFields(args);
}
const asksExplore=input=>typeof input?.command==='string' && input.command.startsWith(EXPLORE);
function byPolicy(role,check) {
  try { return check(); }
  catch(error) { throw Error(bashRefusal(role,error.message)); }
}
// The server picks the nearest index, so an unsafe nearer one refuses instead of
// being skipped, and the search stops at the pinned root.
function requireIndex(root,dir,checked) {
  try {
    let parts=[];
    if(dir!=null) {
      const drive=file=>path.normalize(path.parse(file).root).toLowerCase();
      requireScope(path.isAbsolute(dir) && drive(dir)===drive(root) && !/(^|[\\/])\.\.?([\\/]|$)/.test(dir),'not an absolute path without traversal on the checkout drive');
      parts=path.relative(root,dir).split(path.sep).filter(Boolean);
      requireScope(parts[0]!=='..' && !runtimeRef.test(parts.join('/')),'outside the checkout or a runtime path');
      // path.relative folds case on Windows, but the server opens the caller's own
      // spelling. Prove each level, parents first, before any lookup passes through it.
      const prove=(given,own)=>{
        if(given!==path.dirname(given)) prove(path.dirname(given),path.dirname(own));
        const stat=fs.lstatSync(given,{throwIfNoEntry:false}), link=stat?.isSymbolicLink();
        requireScope(link || stat?.isDirectory(),'not an existing directory');
        requireScope(!link && !path.relative(own,physical(given)) && physical(given)===physical(own),'a link or a different directory than the checkout path it resembles');
      };
      prove(path.resolve(dir),path.join(root,...parts));
    }
    for(;;parts.pop()) {
      const index=checked(root,[...parts,'.codegraph','codegraph.db'].join('/'));
      if(fs.lstatSync(index,{throwIfNoEntry:false})) return;
      requireScope(parts.length,'no index in this checkout');
    }
  } catch(error) {
    throw Error(`${EXPLORE} needs a safe .codegraph/codegraph.db index and any projectPath inside this checkout (${error.message}); correct or omit projectPath, or ask main to initialize the index`);
  }
}
// `complete` marks a refusal that already names the tool and the next step.
function refusing(tool,next,check) {
  try { return check(); }
  catch(error) { throw Object.assign(Error(`${tool}: ${error.message}; ${next()}`),{complete:true}); }
}
const readerNext=()=>'use read or grep, or ask main for results';
// Judged after the refusal: a message to main needs the same live pin, which the
// refused call may just have lost.
function writerNext(child,ctx) {
  try { requireCurrent(child,ctx); }
  catch { return 'return the blocker to main in the final answer; read or grep may still work'; }
  return 'use read or grep, or ask main for results or corrected scope with a plain write to agent://Main';
}

// Factories are rebound per child. Only the actual native start joins that
// child to its main factory, never the prompt, its role, or its directory.
const children=new Map();
const childKey=(root,id)=>JSON.stringify([root,id]);
function identity(ctx) {
  const file=ctx.sessionManager?.getSessionFile?.();
  requireScope(path.isAbsolute(file) && fs.statSync(file).isFile(),'native session file required');
  return physical(file);
}
function currentChild(ctx) {
  if(!children.size || ctx.agent?.kind!=='sub') return;
  return children.get(childKey(physical(ctx.cwd),ctx.agent.id));
}
function requireCurrent(child,ctx) {
  requireScope(ctx.agent.depth===1 && child.item.role===ctx.agent.name && child.session===identity(ctx),'wrong scoped child identity');
  child.requireLive();
}
/** Whether a live pinned writer may run this bash call. False without a pin; a refused
 * call throws. Admission is not rechecked here: only the core hook refreshes the inventory. */
export function pinnedBash(event,ctx) {
  const child=currentChild(ctx);
  return Boolean(child) && refusing(event.toolName,()=>writerNext(child,ctx),()=>{
    requireCurrent(child,ctx);
    child.bash(event.input,ctx);
    return true;
  });
}
/** One call at level `inspect`, for a pinned writer or the unpinned reviewer. Throws the refusal. */
export function inspectBash(role,input,root,cwd,checked,shellRuntime) {
  const query=byPolicy(role,()=>{
    const explore=asksExplore(input);
    // The field check below judges cwd and async, which the query form itself excludes.
    const call=explore ? exploreShell({...input,cwd:null,async:null}) : undefined;
    requireInspectFields(input,root,cwd);
    if(!explore) requireInspectView(input.command);
    return call;
  });
  if(query) requireIndex(root,query.projectPath,checked);
  shellRuntime(role,input,cwd,root);
}

export function createScopeGuard(pi,getRoot,checked,mapTargets,isRuntime,shellRuntime) {
  // `pending` holds main's immutable task snapshot per call until the first
  // spawn judges the whole batch; a refusal stays recorded for later items.
  const dispatches=new Map(),pending=new Map();
  let creating=false;
  function finish(row) {
    row.status='closed';
    if(row.key && children.get(row.key)===row) children.delete(row.key);
  }
  function revokeRows(rows) {
    for(const row of rows) finish(row);
  }
  // A declared row lives from admission to its terminal event or a failed recheck.
  function liveDeclared(row) {
    if(row.status==='closed' || getRoot()!==row.root) {
      finish(row);
      throw Error('declared targets revoked');
    }
    requireScope(!creating,'workflow creation in progress');
  }
  function validateDeclared(row,ctx) {
    liveDeclared(row);
    try { writerWindow(row.root,[row],ctx); }
    catch(error) { finish(row); throw error; }
  }
  function literalQuery(role,root,input) {
    const query=byPolicy(role,()=>{
      if(!asksExplore(input)) throw Error('another command');
      return exploreShell(input);
    });
    if(query) requireIndex(root,query.projectPath,checked);
  }
  /** The configured bash right of a pinned writer. Throws the refusal. */
  function bash({root,item:{role}},input,ctx) {
    const level=bashLevel(role), cwd=typeof ctx.cwd==='string' && path.isAbsolute(ctx.cwd) ? ctx.cwd : root;
    if(level==='codegraph') {
      literalQuery(role,root,input);
      if(role==='tester') shellRuntime(role,input,cwd,root);
      return;
    }
    // A literal query may mention a runtime path, so it passes before the runtime scan;
    // any other call, a failed query included, is judged by its level below.
    if(role!=='tester') try { return literalQuery(role,root,input); } catch {}
    if(level==='inspect') inspectBash(role,input,root,cwd,checked,shellRuntime);
    // A configured `full` also reaches runtime state; the fallback `full` of a tester does not.
    else shellRuntime(role,input,cwd,root,!policyWarning);
  }
  // All items are judged before any reservation exists, so one bad item
  // starts nothing. Readers need no line; writers need exactly one.
  function admitBatch(batch,ctx) {
    const {root,items}=batch, owned=new Set();
    const rows=items.map(({agent:role,task,taskFile},index)=>{
      const kind=declaredKinds[role];
      if(!kind) {
        const profile=support.has(role)?'support':readerProfile(pi,root,role);
        requireScope(profile,`item ${index} (${role}): not a verified reader; only implementer, worker, tester and planner items take a TARGETS: line`);
        return {role,root,index,status:'reserved',profile};
      }
      try {
        const refs=declaration(task);
        requireScope(taskFile===undefined,'a taskFile hides the declaration; keep the task text inline');
        const targets=[...new Set(refs.flatMap(ref=>declaredFiles(root,role,ref,checked,isRuntime)))];
        for(const target of targets) {
          requireScope(!owned.has(target.toLowerCase()),`${target} is already declared by an earlier item`);
          owned.add(target.toLowerCase());
        }
        const row={role,root,index,status:'reserved',item:{role,targets}};
        row.requireLive=()=>liveDeclared(row);
        row.validate=ctx=>validateDeclared(row,ctx);
        row.bash=(input,ctx)=>bash(row,input,ctx);
        return row;
      } catch(error) {
        throw Error(`item ${index} (${role}): ${error.message}; correct it with exactly one line "TARGETS: <relative/path>, <dir/prefix*.ext>" naming ${kind} files`);
      }
    });
    if(rows.some(row=>row.item)) {
      requireScope(getRoot()===root,'attached main host required for external writers');
      const writers=rows.filter(row=>row.item);
      try { writerWindow(root,writers,ctx); }
      catch(error) { throw Error(`external writer batch refused before any start: ${error.message}`); }
    }
    return rows;
  }
  async function createWorkflow(request) {
    // Existing writers recheck admission on their next write; creation need not wait.
    requireScope(!creating,'workflow creation already in progress');
    creating=true;
    try { return await request(); } finally { creating=false; }
  }
  function before(event,ctx,items,managed) {
    // Read/support tasks can precede channel startup. They never reserve a
    // write; remember this physical root for the independent spawn check.
    const id=event.toolCallId,root=getRoot()??physical(ctx.cwd);
    requireScope(!dispatches.has(id) && !pending.has(id),'fresh matching claim or role required; task identity already consumed');
    // A managed claim keeps its own v6 allowed_paths; a TARGETS line never widens it.
    if(managed) return false;
    requireScope(ctx.agent?.kind==='main' && root===physical(ctx.cwd) && id &&
      !Object.hasOwn(event.input,'tools') && items.every(t=>!Object.hasOwn(t,'tools')),
      'main task identity required; no model-supplied tool list');
    // Main's text at tool_call is the declaration; later edits to the
    // caller's objects or a child's redeclaration cannot change it.
    pending.set(id,Object.freeze({root,refused:undefined,items:Object.freeze(items.map(({agent,task,taskFile})=>
      Object.freeze({agent,task:String(task??''),taskFile})))}));
    return true;
  }
  function spawn(event,ctx) {
    const id=event.parentToolCallId, batch=pending.get(id);
    if(batch) {
      requireScope(!batch.refused,batch.refused);
      if(!dispatches.has(id)) {
        try { dispatches.set(id,admitBatch(batch,ctx)); }
        catch(error) { pending.set(id,{...batch,refused:error.message}); throw error; }
      }
    }
    const rows=dispatches.get(id);
    if(!rows) return false;
    const row=rows[event.itemIndex],root=getRoot()??row?.root;
    try {
      requireScope(row && Number.isInteger(event.itemIndex) && row.status==='reserved' && row.role===event.agent && (!row.root || row.root===root) &&
        ctx.agent?.kind==='main' && physical(ctx.cwd)===root && event.invocationKind==='task','unreserved or substituted scoped spawn');
      row.status='admitted';
      if(row.profile && row.profile!=='support') requireScope(readerProfile(pi,root,row.role)===row.profile,'reader capability changed');
      return true;
    } catch(error) {
      revokeRows(rows);
      if(batch) pending.set(id,{...batch,refused:error.message});
      throw error;
    }
  }
  function lifecycle(event) {
    const rows=dispatches.get(event?.parentToolCallId);
    if(!rows) return false;
    const row=rows[event.index];
    if(!row?.item || row.status==='closed') return true;
    if(['completed','failed','aborted','cancelled','vetoed'].includes(event.status)) finish(row);
    if(event.status==='started') {
      try {
        requireScope(row.status==='admitted' && event.agent===row.role && event.id && path.isAbsolute(event.sessionFile) && fs.statSync(event.sessionFile).isFile(),'unmatched scope start');
        row.childId=event.id;
        row.key=childKey(getRoot(),event.id);
        requireScope(!children.has(row.key),'duplicate scoped child');
        row.session=physical(event.sessionFile);
        row.status='started';
        children.set(row.key,row);
      } catch(error) { finish(row); throw error; }
    }
    return true;
  }
  function route(root,targets,name) {
    requireScope(typeof name==='string' && !/(^|[\\/])\.\.?([\\/]|$)/.test(name),'ambiguous scoped path');
    const ref=path.isAbsolute(name)?path.relative(root,name).replaceAll('\\','/'):name;
    requireScope(targets.includes(ref),'outside the approved targets');
    return exactPath(root,ref,checked);
  }
  function guard(event,ctx) {
    const {toolName:tool,input}=event;
    const child=currentChild(ctx);
    if(!child) {
      const role=ctx.agent?.name;
      // Unscoped nested requests are admitted by the nested guard, which
      // verifies both the real parent role and its exact child envelope.
      if(tool==='task') return;
      if(ctx.agent?.kind==='sub' && !support.has(role) && !['implementer','tester','worker'].includes(role)) {
        // Native MCP/extension tools are additive even for a read-only profile.
        // The reviewer retains only its separate constrained Git/nesting policy.
        if(role==='code_reviewer' && tool==='bash') return;
        refusing(tool,readerNext,()=>
          requireScope(readable(tool,input),'read-only agent; this operation needs a declared writer'));
      }
      return;
    }
    return refusing(tool,()=>writerNext(child,ctx),()=>{
      requireCurrent(child,ctx);
      return guardPinned(child,event,ctx);
    });
  }
  function plainMessage({toolName:tool,input}) {
    const {path:target,content,i,...rest}=input??{};
    return tool==='write' && target==='agent://Main' && typeof content==='string' && (i===undefined || typeof i==='string') && !Object.keys(rest).length;
  }
  function guardPinned(child,event,ctx) {
    const {toolName:tool,input}=event, {item,root}=child;
    if(readable(tool,input)) return true;
    // A message changes no file, so it needs the live pin but no inventory refresh.
    if(plainMessage(event)) return true;
    // The host bridge was already denied before this check; edit/write stay pinned to the
    // declared files below. Bash at level full is not confined to them: under a valid policy
    // it also reaches runtime state, and only under fallback gets the literal runtime scan.
    if(tool==='bash') {
      // A restricted call the policy refuses must not revoke the pin.
      const full=bashLevel(item.role)==='full';
      if(full) child.validate(ctx);
      child.bash(input,ctx);
      if(!full) child.validate(ctx);
      return true;
    }
    if(tool===EXPLORE) {
      requireScope(item.role!=='tester','testers run this query through bash');
      requireIndex(root,exploreFields(input).projectPath,checked);
      child.validate(ctx);
      return true;
    }
    requireScope(tool==='write' || tool==='edit','use only declared edits; no other shell or delegation');
    requireScope(!/^[a-z][\w+.-]+:\/\//i.test(input?.path),'the only device target is a write with exactly path "agent://Main", string content and optional string i');
    child.validate(ctx);
    return {input:mapTargets(input,name=>{
      const target=route(root,item.targets,name);
      // A declared file pinned at dispatch can since have become a link into runtime.
      requireScope(!isRuntime(root,target),'declared target resolves to a runtime path');
      return target;
    })};
  }
  function scopeResult(event) {
    const rows=dispatches.get(event.toolCallId);
    if(!rows?.some(row=>row.item)) return;
    const results=event.details?.results;
    const failed=result=>result?.error || result?.aborted || result?.cancelled ||
      (typeof result?.exitCode==='number' && result.exitCode!==0) ||
      ['failed','aborted','cancelled','vetoed'].includes(result?.status);
    // Mixed async calls can report only the blocking items. Never use the
    // position within a partial result list as the original dispatch index.
    if(!Array.isArray(results) || !results.length) {
      if(event.isError || failed(event) || failed(event.details)) revokeRows(rows);
      return;
    }
    for(const [position,result] of results.entries()) {
      if(!failed(result)) continue;
      const byId=result.id && rows.find(r=>r.childId===result.id);
      const index=result.index??(results.length===rows.length?position:undefined);
      const row=byId || (Number.isInteger(index) && rows[index]);
      if(!row || result.agent && result.agent!==row.role || result.id && row.childId && result.id!==row.childId) continue;
      finish(row);
    }
  }
  function shutdown() {
    for(const rows of dispatches.values()) revokeRows(rows);
    dispatches.clear();
    pending.clear();
  }
  return {createWorkflow,before,spawn,lifecycle,guard,scopeResult,shutdown};
}
