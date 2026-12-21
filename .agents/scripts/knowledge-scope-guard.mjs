/** External writer declarations (one `TARGETS:` line per writer item) are
 * separate from managed claims. No marker, agent name, model-supplied tool
 * list or absence of an attempt grants a write. */
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { digest, physical } from './advisor-session.mjs';

const runtime=fileURLToPath(new URL('./knowledge_runtime.py',import.meta.url));
const adapterRoot=fileURLToPath(new URL('../../.omp/agents/',import.meta.url));
const testPath=/(^|\/)(tests?|__tests__|specs?)(\/|$)|(^|\/)test_[^/]+$|\.(test|spec)\.[^/]+$/i;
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
const lines=text=>String(text??'').split(/\r?\n/);
const pathKind=ref=>/^\.agents\/plans\//i.test(ref)?'plan':testPath.test(ref)?'test':'production';
// Planning artifact slots of a v6 workflow state and the file names each accepts.
const slots={spec:['spec.md'],tasks:['tasks.md'],
  implementation_plan:['implementation-plan.md','implementation_plan.md','implementation.md','plan.md'],
  verification_plan:['verification-plan.md','verification_plan.md','verification.md']};
const slotFor=name=>Object.keys(slots).find(slot=>slots[slot].includes(name));
const planPackage=ref=>{
  const parts=ref.split('/');
  return parts.length>3 && parts[0]==='.agents' && parts[1]==='plans' ? parts.slice(0,3).join('/') : undefined;
};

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

// The host inventory of the checkout; any checkout-level control refuses every writer.
function inventory(root) {
  const result=spawnSync('python',['-B',runtime,'--inventory','--root',root],{cwd:root,encoding:'utf8',windowsHide:true,
    timeout:10000,killSignal:'SIGKILL',maxBuffer:4*1024*1024});
  requireScope(!result.error && result.status===0,
    `incomplete workflow inventory: python ${result.error?.code??'failed'}`);
  const raw=result.stdout;
  let report;
  try { report=JSON.parse(raw); }
  catch { throw Error('incomplete workflow inventory: invalid response'); }
  requireScope(report?.complete===true && Array.isArray(report.roots) && report.roots.some(r=>path.normalize(r)===root) &&
    Array.isArray(report.workflows) && Array.isArray(report.controls) &&
    typeof report.unsettled==='boolean','incomplete workflow inventory');
  requireScope(report.controls.length===0,'workflow conflict: active checkout-level controls');
  return report;
}

// External writers run only while every workflow of the checkout is settled.
// The one exception keeps phase 1 (design §6.5(1)): planner items may write a
// single plan package inside the planning window of the one unsettled workflow,
// whose id is returned; undefined means everything is settled. There is no
// workflow selector: the host infers the owner from the inventory alone.
function writerWindow(root,writers,checked) {
  const report=inventory(root);
  if(!report.unsettled && report.workflows.every(w=>w.settled===true)) return;
  const outsider=writers.find(row=>row.role!=='planner');
  requireScope(!outsider,`settle every workflow before external writers run; item ${outsider?.index} (${outsider?.role}) is not a planner, and only planner items write inside the planning window of a live workflow`);
  const owners=report.workflows.filter(w=>w.settled!==true);
  requireScope(owners.length===1,`settle every workflow before external writers run; a planning window needs exactly one unsettled workflow, found ${owners.length}`);
  const [owner]=owners, id=owner.workflow_id;
  requireScope(typeof owner.root==='string' && path.normalize(owner.root)===root,`workflow conflict: unsettled workflow ${id} belongs to another checkout root`);
  requireScope(Array.isArray(owner.reasons) && owner.reasons.length>0 && owner.reasons.every(reason=>reason==='nonterminal'),
    `workflow conflict: ${id} is unsettled for ${Array.isArray(owner.reasons)?owner.reasons.join(', '):'unknown reasons'}; planner items write only while it is merely nonterminal`);
  requireScope(owner.planner_permitted===true,`workflow conflict: ${id} is not in a planning state; planner items write only inside its planning window`);
  // Pin the state to the inventoried bytes so a concurrent transition cannot slip in.
  const bytes=fs.readFileSync(checked(root,`.agents/orchestration/runtime/${id}.json`));
  requireScope(digest(bytes)===owner.revision,`wrong workflow revision: ${id} changed after the inventory; retry`);
  const state=JSON.parse(bytes);
  requireScope(state?.workflow_id===id && state.workflow_definition_version===6,`wrong workflow revision: ${id} is not a v6 workflow state`);
  const targets=writers.flatMap(row=>row.item.targets.map(target=>({index:row.index,target})));
  const pkg=planPackage(targets[0].target);
  const stray=targets.find(({target})=>!pkg || planPackage(target)!==pkg);
  requireScope(!stray,`item ${stray?.index} (planner): ${stray?.target} is outside the one plan package ${pkg??'.agents/plans/<package>'}; declare every planner target under a single .agents/plans/<package>/`);
  for(const [slot,names] of Object.entries(slots)) {
    const ref=state.artifacts?.[slot];
    if(!ref) continue;
    requireScope(names.some(name=>ref===pkg+'/'+name),`wrong planning package or slot: ${id} names its ${slot} as ${ref}, outside ${pkg}`);
    const wrong=targets.find(({target})=>slotFor(path.posix.basename(target))===slot && target!==ref);
    requireScope(!wrong,`item ${wrong?.index} (planner): planning slot differs from workflow; ${wrong?.target} is the ${slot} file, but ${id} names ${ref}`);
  }
  return id;
}

function exactPath(root,ref,checked) {
  requireScope(typeof ref==='string' && ref.trim()===ref && !/[?*\[\]]/.test(ref) &&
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
  requireScope(!/[*?\[\]]/.test(dir) && !/[?\[\]]/.test(name) && name.split('*').length===2,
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
  const files=ref.includes('*') || /[?\[\]]/.test(ref) ? declaredGlob(root,ref,checked) : [ref];
  const kind=declaredKinds[role];
  for(const file of files) {
    requireScope(pathKind(file)===kind,`${role} may target only ${kind} files, but ${file} is a ${pathKind(file)} path (wrong path kind for the role)`);
    exactPath(root,file,checked);
    requireScope(!isRuntime(root,path.join(root,file)),`${file} resolves to a runtime path`);
  }
  return files;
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
  const child=children.get(childKey(physical(ctx.cwd),ctx.agent.id));
  if(!child) return;
  requireScope(ctx.agent.depth===1 && child.item.role===ctx.agent.name && child.session===identity(ctx),'wrong scoped child identity');
  child.requireLive();
  return child;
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
  function validateDeclared(row) {
    liveDeclared(row);
    // Repeat the admission rule; a writer never crosses into another window.
    try {
      const window=writerWindow(row.root,[row],checked);
      requireScope(window===row.window,`workflow conflict: writer admitted ${row.window?`in the planning window of ${row.window}`:'while every workflow was settled'}, but the checkout is now ${window?`in the planning window of ${window}`:'settled'}`);
    }
    catch(error) { finish(row); throw error; }
  }
  // All items are judged before any reservation exists, so one bad item
  // starts nothing. Readers need no line; writers need exactly one.
  function admitBatch(batch) {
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
        row.validate=()=>validateDeclared(row);
        return row;
      } catch(error) {
        throw Error(`item ${index} (${role}): ${error.message}; correct it with exactly one line "TARGETS: <relative/path>, <dir/prefix*.ext>" naming ${kind} files`);
      }
    });
    if(rows.some(row=>row.item)) {
      requireScope(getRoot()===root,'attached main host required for external writers');
      const writers=rows.filter(row=>row.item);
      let window;
      try { window=writerWindow(root,writers,checked); }
      catch(error) { throw Error(`external writer batch refused before any start: ${error.message}`); }
      for(const row of writers) row.window=window;
    }
    return rows;
  }
  async function createWorkflow(request) {
    // Live declared writers are not awaited: each next write rechecks the
    // inventory and is refused once the new workflow exists.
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
        try { dispatches.set(id,admitBatch(batch)); }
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
    const {toolName:tool,input}=event, file=tool==='write' || tool==='edit';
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
        if(!readable(tool,input)) throw Error('read-only agent; this operation needs a declared writer');
      }
      return;
    }
    const {item,root}=child;
    if(readable(tool,input)) return true;
    // An admitted tester runs its test commands through ordinary bash while
    // its declaration is live. The host bridge was already denied before
    // this check; edit/write stay pinned to the declared test files below.
    // Bash gets main's literal runtime classifier only: writes to other
    // non-runtime paths stay cooperative, not exact-target enforcement.
    if(tool==='bash' && item.role==='tester') {
      child.validate();
      shellRuntime(input,typeof ctx.cwd==='string' && path.isAbsolute(ctx.cwd) ? ctx.cwd : root,root);
      return true;
    }
    requireScope(file,'use only declared edits; no other shell or delegation');
    child.validate();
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
