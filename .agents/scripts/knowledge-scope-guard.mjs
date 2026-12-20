/** Short-lived UI grants are separate from managed claims. No marker, agent
 * name, model-supplied tool list or absence of an attempt grants a write. */
import fs from 'node:fs';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { execFile, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { promisify, isDeepStrictEqual as equal } from 'node:util';
import { digest, physical } from './advisor-session.mjs';

const runtime=fileURLToPath(new URL('./knowledge_runtime.py',import.meta.url));
const adapterRoot=fileURLToPath(new URL('../../.omp/agents/',import.meta.url));
const execute=promisify(execFile);
const ttl=15*60*1000;
const slots={spec:['spec.md'],tasks:['tasks.md'],
  implementation_plan:['implementation-plan.md','implementation_plan.md','implementation.md','plan.md'],
  verification_plan:['verification-plan.md','verification_plan.md','verification.md']};
const slotFor=name=>Object.keys(slots).find(slot=>slots[slot].includes(name));
const testPath=/(^|\/)(tests?|__tests__|specs?)(\/|$)|(^|\/)test_[^/]+$|\.(test|spec)\.[^/]+$/i;
const validator=/^\.agents\/scripts\/validate_[a-z0-9_]+\.py$/;
const support=new Set(['req_analyzer','explorer']);
const readTools=new Set(['read','grep','glob','find','ls','web_search','ast_grep','yield']);
const queries=new Set(['diagnostics','definition','references','hover','symbols','type_definition','implementation','status','capabilities']);
const readable=(tool,input)=>readTools.has(tool) || tool==='lsp' && queries.has(input?.action);
const requireScope=(ok,message)=>{ if(!ok) throw Error(message); };
const safeRole=role=>typeof role==='string' && /^[a-z][a-z0-9_-]*$/.test(role);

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

// Inventory reports the presence, not the count, of open attempts. Resolve
// the pinned records before exempting one ordinary claim for progress only.
function ownClaim(root,state,reasons,checked) {
  const workflow=state.workflow_id, k=state.execution.project_knowledge;
  const field=state.active_agent==='code_reviewer'?'expected_review':'outstanding_boundary';
  const expected=['nonterminal','outstanding_attempt','dispatch_claim',field];
  if(state.status!=='running' || !equal([...reasons].sort(),expected.sort())) return false;
  function pinned(ptr) {
    requireScope(ptr?.ref?.startsWith(`.agents/orchestration/runtime/${workflow}-evidence/`),'wrong coordination evidence root');
    const raw=fs.readFileSync(checked(root,ptr.ref));
    requireScope(digest(raw)===ptr.sha256,'coordination evidence changed');
    return JSON.parse(raw);
  }
  let active;
  for(const [id,ptr] of Object.entries(k.attempts)) {
    const attempt=pinned(ptr);
    if(attempt.workflow_id!==workflow || attempt.attempt_id!==id) return false;
    if(['integrated','rejected','interrupted'].includes(attempt.status)) continue;
    if(active || attempt.status!=='open') return false;
    active=attempt;
  }
  if(!active || active.role!==state.active_agent || active.phase!==state.current_state ||
     !equal(active.claim,k.dispatch_claim) || !equal(active.boundary,k[field])) return false;
  const boundary=pinned(active.boundary);
  return boundary.workflow_id===workflow && boundary.attempt_id===active.attempt_id &&
    boundary.dispatch_id===active.dispatch_id && boundary.state===active.phase && boundary.role===active.role &&
    !boundary.parent_boundary && equal(pinned(active.claim),{contract:'knowledge-core-dispatch-claim/v1',
      workflow_id:workflow,boundary:active.boundary,dispatch_id:active.dispatch_id,intent_digest:boundary.intent_digest});
}

function inventoryOutput(root,program,args) {
  const result=spawnSync(program,args,{cwd:root,encoding:'utf8',windowsHide:true,
    timeout:10000,killSignal:'SIGKILL',maxBuffer:4*1024*1024});
  requireScope(!result.error && result.status===0,
    `incomplete workflow inventory: ${program} ${result.error?.code??'failed'}`);
  return result.stdout;
}

function inventory(scope,checked) {
  const {root,workflow_id,revision,mode}=scope;
  const raw=inventoryOutput(root,'python',['-B',runtime,'--inventory','--root',root]);
  let report;
  try { report=JSON.parse(raw); }
  catch { throw Error('incomplete workflow inventory: invalid response'); }
  requireScope(report?.complete===true && Array.isArray(report.roots) && report.roots.some(r=>path.normalize(r)===root) &&
    Array.isArray(report.workflows) && Array.isArray(report.controls) &&
    typeof report.unsettled==='boolean','incomplete workflow inventory');
  requireScope(report.controls.length===0,'workflow conflict: active checkout-level controls');
  const owners=report.workflows.filter(w=>w.settled!==true);
  if(!workflow_id) {
    requireScope(!report.unsettled && !owners.length,'settle every workflow before requesting direct scope');
    return;
  }
  const matches=report.workflows.filter(w=>w.workflow_id===workflow_id && path.normalize(w.root)===root);
  const [owner]=matches;
  requireScope(matches.length===1 && owner.revision===revision && owners.every(w=>w===owner) &&
    Array.isArray(owner.reasons) &&
    (!report.unsettled || owners.length===1) && (mode!=='planning' || owner.planner_permitted===true),'workflow conflict, revision or planning state changed');
  const bytes=fs.readFileSync(checked(root,`.agents/orchestration/runtime/${workflow_id}.json`));
  const state=JSON.parse(bytes);
  requireScope(digest(bytes)===revision && state.workflow_id===workflow_id && state.workflow_definition_version===6,'wrong workflow revision');
  requireScope(owner.reasons.every(reason=>reason==='nonterminal') ||
    mode==='coordination' && ownClaim(root,state,owner.reasons,checked),'workflow conflict or unmatched coordination claim');
  for(const slot of Object.keys(slots)) {
    const ref=state.artifacts?.[slot];
    if(!ref) continue;
    requireScope(slots[slot].some(name=>ref===scope.package+'/'+name),'wrong planning package or slot');
    if(mode==='planning') requireScope(scope.items[0].targets.every(t=>slotFor(path.posix.basename(t))!==slot || t===ref),'planning slot differs from workflow');
  }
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

function expand(root,ref,item,checked) {
  if(!ref.includes('*')) return [ref];
  const match=/^([^*?\[\]]+)\/([^/*?\[\]]*)\*([^/*?\[\]]*)$/.exec(ref);
  requireScope(match && (match[2] || match[3]) && ['production','test-edit','verify'].includes(item.operation),'use a bounded file glob or literal target');
  const [,dir,prefix,suffix]=match;
  const parent=path.dirname(checked(root,dir+'/.glob'));
  const files=fs.readdirSync(parent,{withFileTypes:true}).filter(e=>e.isFile() && e.name.startsWith(prefix) && e.name.endsWith(suffix));
  requireScope(files.length>0,'glob must resolve to existing files');
  return files.map(e=>dir+'/'+e.name).sort();
}

function verification(root,{argv,targets}) {
  requireScope(Array.isArray(argv) && argv.length>1 && argv.every(s=>typeof s==='string' && s && !s.includes('\0')),'supply an exact verification argv');
  const [program,first,second]=argv;
  const name=path.basename(program).toLowerCase().replace(/\.exe$/,'');
  const node=name==='node' && first==='--test';
  const python=/^python(?:3(?:\.\d+)?)?$/.test(name);
  const script=python && validator.test(first);
  requireScope(node || python && (script || first==='-m' && ['unittest','pytest'].includes(second)),'use node --test, Python unittest/pytest or a repository validator');
  if(script) {
    requireScope(equal(targets,[first]),'verify only the exact validator');
    for(let i=2;i<argv.length;i++) {
      const arg=argv[i];
      requireScope(!/^(?:-c|-e|--eval)(?:=|$)/.test(arg),'inline code is not verification');
      if(arg==='--root' || arg.startsWith('--root=')) {
        const value=arg==='--root'?argv[++i]:arg.slice(7);
        requireScope(value && physical(path.resolve(root,value))===root,'use the granted validator root');
      }
    }
  } else {
    const files=[];
    for(let i=node?2:3;i<argv.length;i++) {
      const arg=argv[i];
      if(!node && arg==='-v' || node && arg.startsWith('--test-name-pattern=')) continue;
      if(arg===(node?'--test-name-pattern':'-k')) { requireScope(++i<argv.length && !argv[i].startsWith('-'),'missing test selector'); continue; }
      requireScope(!arg.startsWith('-') && testPath.test(arg),'use exact test files and selector flags');
      files.push(arg);
    }
    requireScope(equal(files,targets),'verification targets must match argv in order');
  }
  for(const file of targets) requireScope(fs.existsSync(path.join(root,file)),'verification targets must exist');
  const suffix=process.platform==='win32' && !program.toLowerCase().endsWith('.exe')?'.exe':'';
  const paths=(process.env.PATH??'').split(path.delimiter).filter(d=>path.isAbsolute(d)).map(d=>path.join(d,path.basename(program)+suffix));
  const found=paths.find(p=>fs.statSync(p,{throwIfNoEntry:false})?.isFile());
  requireScope(found && (path.basename(program)===program || path.isAbsolute(program) && physical(program)===physical(found)),'use a runner installed on PATH');
  return physical(found);
}

function resolveScope(pi,root,params,checked) {
  const scope=structuredClone(params);
  const {items,mode,workflow_id,revision}=scope;
  requireScope(path.isAbsolute(scope.root) && !/(^|[\\/])\.\.?([\\/]|$)/.test(scope.root) &&
    path.normalize(scope.root)===root && physical(scope.root)===root,'use the physical checkout root');
  scope.root=root;
  requireScope(Array.isArray(items) && items.length && ['direct','planning','coordination'].includes(mode),'supply the complete ordered scope');
  requireScope(workflow_id===undefined && revision===undefined || mode!=='direct' && /^[A-Za-z0-9_-]{1,80}$/.test(workflow_id??'') && /^[a-f0-9]{64}$/.test(revision??''),'supply the exact workflow and revision');
  if(mode!=='direct') requireScope(items.length===1 && /^\.agents\/plans\/[a-zA-Z0-9][\w.-]*$/.test(scope.package),'one planning package required');
  else requireScope(scope.package===undefined,'direct tasks cannot target planning packages');
  const assigned=new Set(),profiles=[],executables=[];
  for(const [index,item] of items.entries()) {
    const {role,operation,targets,argv}=item;
    requireScope(safeRole(role) && Array.isArray(targets) && (operation==='verify' || argv===undefined),'invalid role, targets or command');
    if(mode==='direct' && operation==='read') {
      profiles[index]=readerProfile(pi,root,role);
      requireScope(!targets.length && profiles[index],'verified reader with no targets required');
      continue;
    }
    const pair=role+':'+operation;
    requireScope(targets.length && (mode==='direct' ? ['implementer:production','worker:mechanical','tester:test-edit','tester:verify'].includes(pair) :
      pair===(mode==='planning'?'planner:planning':'main:coordination')),'role and operation differ');
    item.targets=targets.flatMap(t=>expand(root,t,item,checked));
    const named=new Set();
    for(const ref of item.targets) {
      exactPath(root,ref,checked);
      requireScope(!assigned.has(ref.toLowerCase()),'duplicate target ownership');
      assigned.add(ref.toLowerCase());
      const base=path.posix.basename(ref), slot=slotFor(base);
      if(mode==='direct') {
        requireScope(!/(^|\/)\.agents\/plans(?:\/|$)/i.test(ref) && !slotFor(base.toLowerCase()) && base.toLowerCase()!=='progress.md' &&
          (role==='tester' ? testPath.test(ref) || operation==='verify' && validator.test(ref) : !testPath.test(ref)),'wrong target kind');
      } else {
        requireScope(path.posix.dirname(ref)===scope.package,'outside the declared package');
        if(mode==='planning') {
          requireScope(slot && !named.has(slot),'assign each planning slot once');
          named.add(slot);
        } else requireScope(/^(?:progress|(?:coordination|status)-report(?:-[\w-]+)?)\.md$/.test(base),'main may write progress or coordination reports only');
      }
    }
    if(operation==='verify') executables[index]=verification(root,item);
  }
  requireScope(assigned.size,'read-only batches need no grant');
  return {scope,profiles,executables};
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

// A backward wall-clock adjustment must never prolong authorization.
export function createScopeGuard(pi,getRoot,checked,mapTargets,now) {
  const grants=new Map(),dispatches=new Map();
  let creating=false, generation=0;
  function finish(row) {
    row.status='closed';
    if(row.key && children.get(row.key)===row) children.delete(row.key);
    if(row.grant.rows.every(r=>r.status==='closed')) grants.delete(row.grant.id);
  }
  function revoke(grant) {
    for(const row of grant.rows) finish(row);
    grants.delete(grant.id);
  }
  function requireLive(grant) {
    if(creating || getRoot()!==grant.scope.root || grants.get(grant.id)!==grant || now()>=grant.expires) {
      revoke(grant);
      throw Error('scope expired or revoked');
    }
  }
  function validate(grant) {
    requireLive(grant);
    try {
      const {scope}=grant;
      inventory(scope,checked);
      // A deleted tracked file can still have a differently cased alias,
      // even when there is no current directory entry to compare against.
      const targets=scope.items.flatMap(item=>item.targets);
      for(const ref of targets) exactPath(scope.root,ref,checked);
      const listed=inventoryOutput(scope.root,'git',['ls-files','-z','--',...targets.map(p=>':(icase,literal)'+p)]);
      requireScope(listed.split('\0').every(p=>!p || targets.includes(p)),'tracked path alias');
      requireScope(now()<grant.expires,'scope expired during validation');
    } catch(error) { revoke(grant); throw error; }
  }
  async function authorizeScope(ctx,params,signal) {
    const root=getRoot(),host=generation;
    requireScope(root && ctx.agent?.kind==='main' && root===physical(ctx.cwd) && ctx.hasUI && typeof ctx.ui?.confirm==='function','interactive main host required');
    const resolved=resolveScope(pi,root,params,checked);
    inventory(resolved.scope,checked);
    const display=JSON.stringify({scope:resolved.scope,executables:resolved.executables},null,2);
    requireScope(!signal?.aborted && await ctx.ui.confirm('Authorize these exact targets for 15 minutes?',display)===true && !signal?.aborted,'scope not confirmed');
    requireScope(host===generation,'host changed during confirmation');
    const grant={...resolved,id:randomUUID(),expires:now()+ttl,rows:[]};
    grants.set(grant.id,grant);
    validate(grant);
    const requested=new Set(grant.scope.items.flatMap(item=>item.targets.map(t=>t.toLowerCase())));
    const superseded=[];
    for(const prior of grants.values()) {
      if(prior===grant) continue;
      if(now()>=prior.expires) { revoke(prior); continue; }
      const previous=prior.scope;
      if(!previous.items.some(item=>item.targets.some(t=>requested.has(t.toLowerCase())))) continue;
      // Only a newly confirmed main grant can supersede coordination. A
      // different revision must itself have passed the current inventory.
      if(previous.mode==='coordination' && grant.scope.mode==='coordination' &&
         (!previous.workflow_id || previous.revision!==grant.scope.revision)) {
        superseded.push(prior);
        continue;
      }
      revoke(grant);
      throw Error('target already granted');
    }
    for(const prior of superseded) revoke(prior);
    return {id:grant.id,scope:structuredClone(grant.scope)};
  }
  async function createWorkflow(request) {
    // Main-only coordination has no child terminal. Creating a workflow
    // ends those grants instead of making the operator wait for expiry.
    for(const grant of grants.values())
      if(grant.scope.mode==='coordination' || now()>=grant.expires) revoke(grant);
    requireScope(!creating && !grants.size,'finish or expire live scopes before creating a workflow');
    creating=true;
    try { return await request(); } finally { creating=false; }
  }
  function before(event,ctx,items,managed) {
    const lines=items.map(item=>String(item?.task??'').split(/\r?\n/).filter(line=>/^(?:DIRECT|PLAN)_SCOPE\b/.test(line)));
    const marked=lines.some(row=>row.length);
    // Read/support tasks can precede channel startup. They never acquire a
    // grant; remember this physical root for the independent spawn check.
    const id=event.toolCallId,root=getRoot()??physical(ctx.cwd);
    requireScope(!dispatches.has(id),'fresh matching claim or role required; task identity already consumed');
    if(!marked && managed) return false;
    requireScope(!managed && ctx.agent?.kind==='main' && root===physical(ctx.cwd) && id &&
      !Object.hasOwn(event.input,'tools') && items.every(t=>!Object.hasOwn(t,'tools') && (!marked || !t.taskFile)),
      'main task identity and unmixed scope required');
    if(!marked) {
      const readers=items.map(({agent})=>({role:agent,root,status:'reserved',profile:support.has(agent)?'support':readerProfile(pi,root,agent)}));
      requireScope(readers.every(r=>r.profile),'request a scoped grant or managed claim for this role');
      dispatches.set(id,readers);
      return true;
    }
    const grant=grants.get(lines[0][0]?.split(' ')[1]);
    requireScope(grant && !grant.rows.length && grant.scope.mode!=='coordination' && grant.scope.items.length===items.length,'one unused grant for the complete batch required');
    validate(grant);
    const marker=grant.scope.mode==='planning'?'PLAN_SCOPE':'DIRECT_SCOPE';
    const revised=items.map((item,i)=>{
      const approved=grant.scope.items[i];
      requireScope(equal(lines[i],[`${marker} ${grant.id} ${i}`]) && item.agent===approved.role,'wrong scope marker, order or role');
      return {...item,task:item.task+`\nApproved scope at ${root}: ${JSON.stringify(approved)}. No shell or delegation. Use verify_scope for approved verification.`};
    });
    grant.rows=grant.scope.items.map((item,i)=>({grant,item,role:item.role,index:i,status:'reserved',
      requireLive:()=>requireLive(grant),validate:()=>validate(grant)}));
    dispatches.set(id,grant.rows);
    return {input:event.input.tasks?{...event.input,tasks:revised}:revised[0]};
  }
  function spawn(event,ctx) {
    const rows=dispatches.get(event.parentToolCallId);
    if(!rows) return false;
    const row=rows[event.itemIndex],root=getRoot()??row?.root;
    try {
      requireScope(row && Number.isInteger(event.itemIndex) && row.status==='reserved' && row.role===event.agent && (!row.root || row.root===root) &&
        ctx.agent?.kind==='main' && physical(ctx.cwd)===root && event.invocationKind==='task','unreserved or substituted scoped spawn');
      row.status='admitted';
      if(row.grant) row.validate();
      const profile=row.grant?.profiles[row.index]??row.profile;
      if(profile && profile!=='support') requireScope(readerProfile(pi,root,row.role)===profile,'reader capability changed');
      return true;
    } catch(error) {
      if(rows[0].grant) revoke(rows[0].grant);
      throw error;
    }
  }
  function lifecycle(event) {
    const rows=dispatches.get(event?.parentToolCallId);
    if(!rows) return false;
    const row=rows[event.index];
    if(!row?.grant || row.status==='closed') return true;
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
    if(ctx.agent?.kind==='main' && file && !/^(?:agent|proc|xd):\/\//.test(input?.path)) {
      const root=getRoot();
      let matches=[...grants.values()].filter(g=>g.scope.mode==='coordination' && now()<g.expires);
      if(!matches.length) return;
      requireScope(root===physical(ctx.cwd),'wrong coordination root');
      const mapped=mapTargets(input,name=>{
        const ref=path.isAbsolute(name)?path.relative(root,name).replaceAll('\\','/'):name;
        matches=matches.filter(g=>g.scope.items[0].targets.includes(ref));
        requireScope(matches.length,'one coordination scope must cover every target');
        return route(root,matches[0].scope.items[0].targets,name);
      });
      validate(matches[0]);
      return {input:mapped};
    }
    const child=currentChild(ctx);
    if(!child) {
      if(tool==='verify_scope') throw Error('exact live tester verification grant required');
      const role=ctx.agent?.name;
      // Unscoped nested requests are admitted by the nested guard, which
      // verifies both the real parent role and its exact child envelope.
      if(tool==='task') return;
      if(ctx.agent?.kind==='sub' && !support.has(role) && !['implementer','tester','worker'].includes(role)) {
        // Native MCP/extension tools are additive even for a read-only profile.
        // The reviewer retains only its separate constrained Git/nesting policy.
        if(role==='code_reviewer' && tool==='bash') return;
        if(!readable(tool,input)) throw Error('read-only agent; request an exact grant for this operation');
      }
      return;
    }
    const {item,grant}=child;
    if(readable(tool,input)) return true;
    // Verification has its own execution boundary. Check the exact request
    // here, but inspect live controls only at execution, never from a cache.
    if(tool==='verify_scope' && item.operation==='verify' && equal(input,{argv:item.argv,targets:item.targets})) return true;
    requireScope(file && !['read','verify'].includes(item.operation),'use only approved edits or exact verification; no delegation');
    child.validate();
    return {input:mapTargets(input,name=>route(grant.scope.root,item.targets,name))};
  }
  async function verifyScope(ctx,params,signal) {
    const child=currentChild(ctx);
    requireScope(child?.item.operation==='verify' && equal(params,{argv:child.item.argv,targets:child.item.targets}),'exact live verification grant required');
    child.validate();
    const {grant,item,index}=child,root=grant.scope.root;
    const binary=verification(root,item);
    requireScope(binary===grant.executables[index],'verification executable changed');
    return execute(binary,item.argv.slice(1),{cwd:root,windowsHide:true,signal,shell:false});
  }
  function scopeResult(event) {
    const rows=dispatches.get(event.toolCallId);
    if(!rows?.[0]?.grant) return;
    const results=event.details?.results;
    const failed=result=>result?.error || result?.aborted || result?.cancelled ||
      (typeof result?.exitCode==='number' && result.exitCode!==0) ||
      ['failed','aborted','cancelled','vetoed'].includes(result?.status);
    // Mixed async calls can report only the blocking items. Never use the
    // position within a partial result list as the original dispatch index.
    if(!Array.isArray(results) || !results.length) {
      if(event.isError || failed(event) || failed(event.details)) revoke(rows[0].grant);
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
    generation++;
    for(const grant of grants.values()) revoke(grant);
    dispatches.clear();
  }
  return {authorizeScope,createWorkflow,before,spawn,lifecycle,guard,verifyScope,scopeResult,shutdown};
}
