/** OMP adapter. Only the main factory opens the private host channel. The
 * capability protects that channel; it does not authenticate other launchers.
 *
 * OMP gives each extension entry its own copy of the shared modules. This entry
 * therefore composes core, boundary and nested policy in one graph; the sibling
 * entries abstain only where this suite is installed. */
import fs from 'node:fs';
import path from 'node:path';
import { randomBytes } from 'node:crypto';
import { spawn, execFileSync } from 'node:child_process';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { announceSuite, attachedCoreRoot, createCoreTaskGuard, workflowIds } from '../../.agents/scripts/knowledge-core-task-guard.mjs';
import { policyWarning } from '../../.agents/scripts/omp-bash-policy.mjs';
import { boundaryToolCall } from './enforce-agent-boundaries.mjs';
import { nestedDelegationHandlers } from './nested-delegation-guard.mjs';
import { recordWarning, retryWarnings, recordQuestion, workflowInventory } from '../../.agents/scripts/advisor-session.mjs';
import { findBoundChildLedger, loadLedger, ledgerPath, loadWorkflowRuntime, saveLedger, recordNativeDispatches,
  recordNativeChildLifecycle, recordReviewerLifecycle } from '../../.agents/scripts/advisor-reconciliation-core.mjs';
import { completionAssessment, dispatchCheckpointVerdict, advisorEnrollmentIssues } from '../../.agents/scripts/advisor-reconciliation-enforcement.mjs';

const script=fileURLToPath(new URL('../../.agents/scripts/knowledge_runtime.py',import.meta.url));
const reviewStates=new Set(['CODE_REVIEW','DIFF_REVIEW','RE_REVIEW']);
const terminalStates=new Set(['COMPLETED','CANCELLED','DEFERRED']);
const failure=message=>({block:true,reason:`${message}; inspect the workflow before retrying.`});
const toolResult=(details,isError=false)=>({details,content:[{type:'text',text:JSON.stringify(details)}],...(isError?{isError:true}:{})});

/** `attach(request)` grants authority after the handshake and returns its revocation. */
function openChannel(root,attach) {
  const capability=randomBytes(32).toString('hex');
  // The WindowsApps alias re-launches the interpreter as a child, so getppid() would name the alias, not OMP.
  const python=process.platform==='win32'
    ? execFileSync('python',['-c','import sys;print(sys._base_executable)'],{encoding:'utf8',windowsHide:true}).trim()
    : 'python';
  const child=spawn(python,['-u',script,'--host-server'],{cwd:root,windowsHide:true,stdio:['pipe','pipe','ignore']});
  const queue=[];
  const exited=new Promise(resolve=>child.once('close',resolve));
  let closed=false, revoke;
  const disconnect=()=>{
    closed=true;
    revoke?.();
    for(const entry of queue.splice(0)) entry.reject(Error('Host channel unavailable; inspect operation status, never repeat a launch'));
    child.stdin.destroy();
  };
  child.once('error',disconnect);
  child.once('exit',disconnect);
  child.stdin.on('error',disconnect);
  child.stdout.on('error',disconnect);
  const lines=createInterface({input:child.stdout,crlfDelay:Infinity});
  lines.on('close',disconnect);
  lines.on('line',line=>{
    let reply;
    try { reply=JSON.parse(line); } catch { disconnect(); return; }
    const entry=queue.shift();
    if(!entry) { disconnect(); return; }
    if(reply.error) entry.reject(Object.assign(Error(reply.error.message),{detail:reply.error}));
    else entry.resolve(reply);
    // An idle adapter must not keep a departing host alive. EOF releases the
    // per-host lock. Never auto-reconnect after an uncertain publication.
    if(!queue.length) child.stdout.unref?.();
  });
  child.unref(); child.stdin.unref?.();
  function exchange(line) {
    return new Promise((resolve,reject)=>{
      if(closed) throw Error('Host channel closed; restart the host and inspect outstanding work');
      child.stdout.ref?.();
      queue.push({resolve,reject});
      child.stdin.write(line+'\n');
    });
  }
  const ready=exchange(capability).then(reply=>{
    if(closed || reply.ready!==true || reply.host?.pid!==process.pid || !reply.host.start_utc_ticks) {
      disconnect(); throw Error('Host identity unavailable');
    }
    try { revoke=attach(request); }
    catch(error) { disconnect(); throw error; }
  });
  async function request(method,params,privateFields={}) {
    await ready;
    return exchange(JSON.stringify({capability,root,actor:{kind:'main'},method,params,...privateFields}));
  }
  function close() {
    closed=true; // a handshake still in flight must not attach afterwards
    child.ref();
    child.stdin.end();
    return exited;
  }
  return {root,ready,request,close};
}

// Checkpoint is the only advisor enrollment. `boundReviewer` additionally admits a
// pre-v6 runtime without an advisor block whose ledger already exists, solely so a
// main reviewer dispatch keeps its pending_review obligation; it never enrolls the
// workflow for dispatch checkpoints or session_stop assessment.
function enrolled(root,{boundReviewer=false}={}) {
  const result=[];
  for(const id of workflowIds(root)) {
    if(!fs.existsSync(ledgerPath(root,id))) continue;
    const runtime=loadWorkflowRuntime(root,id);
    const block=runtime.execution?.advisor_reconciliation;
    if(block?.mode==='checkpoint' && block.ledger_ref===`.agents/orchestration/runtime/${id}-evidence/advisor-concerns.json` ||
       boundReviewer && !runtime.workflow_definition_version && !block)
      result.push(runtime);
  }
  return result;
}

export default function advisorReconciliationGate(pi) {
  const core=createCoreTaskGuard(pi), nested=nestedDelegationHandlers(core.attachmentLive), tasks=new Map();
  let channel, withdraw;
  function main(ctx) {
    if(ctx?.agent?.kind!=='main') throw Error('Use the actual main host');
    const root=attachedCoreRoot(ctx);
    channel??=openChannel(root,request=>core.attach({cwd:root},request));
    if(root!==channel.root) throw Error('Use the checkout that started this host');
    return channel;
  }
  const visible=(ctx,value)=>{
    const text=JSON.stringify(value);
    if(ctx.ui?.notify) ctx.ui.notify(text,'warning'); else console.warn('advisor-reconciliation: '+text);
  };
  function warn(ctx,event,category,reason,workflow_id,details) {
    const value=recordWarning(ctx.cwd,{category,reason,workflow_id,evidence:details,
      actor:{kind:ctx.agent.kind,id:ctx.agent.id??null},correlation:{call_id:event.toolCallId??event.parentToolCallId??null,
        child_id:event.id??null,index:event.index??null,lifecycle:event.status??'attempted'}});
    visible(ctx,value);
  }
  pi.on('session_start',async (event,ctx)=>{
    withdraw?.();
    withdraw=announceSuite(pi,event);
    nested.session_start(event,ctx);
    if(ctx?.agent?.kind==='sub') core.keepAttachment(ctx);
    if(ctx?.agent?.kind!=='main') return;
    if(policyWarning) visible(ctx,{reason:policyWarning});
    await main(ctx).ready;
    retryWarnings(ctx.cwd);
    for(const runtime of enrolled(ctx.cwd)) {
      const inventory=workflowInventory(ctx.cwd,runtime.workflow_id);
      if(inventory.records.length || inventory.diagnostics.length) visible(ctx,inventory);
    }
  });
  pi.on('session_shutdown',(event,ctx)=>{
    withdraw?.();
    let previous;
    if(ctx?.agent?.kind==='main') {
      previous=channel;
      channel=undefined;
      core.shutdown();
    }
    nested.session_shutdown(event,ctx);
    return previous?.close();
  });
  const z=pi.zod;
  if(z && pi.registerTool) {
    const workflow_id=z.string().regex(/^[A-Za-z0-9_-]{1,80}$/);
    const operation_id=z.string().regex(/^[A-Za-z0-9][A-Za-z0-9._-]*:[A-Za-z0-9][A-Za-z0-9._-]*$/);
    function register(name,description,shape) {
      pi.registerTool({name,label:name,description,parameters:z.object(shape),loadMode:'essential',approval:'exec',
        async execute(_id,params,signal,_update,ctx) {
          try {
            if(signal?.aborted) throw Error('Cancelled');
            const host=main(ctx);
            if(signal?.aborted) throw Error('Cancelled');
            const request=()=>host.request(name.replaceAll('_','-'),params);
            const reply=name==='create_workflow' ? await core.createWorkflow(request) : await request();
            // A reply that outlived its channel must not become a claim of the next one.
            if(name==='submit' && channel===host) core.remember(params,reply);
            return toolResult(reply.result,name==='tester_stage' && reply.result.exit_code!==0);
          } catch(error) {
            const detail=error.detail??{message:error.message};
            return toolResult(detail,true);
          }
        }});
    }
    register('create_workflow','Materialize a fresh workflow template; optionally opt into advisor checkpoint at creation.',
      {workflow_name:z.enum(['wf_feature_development','wf_bug_resolving','wf_quick_update']),advisor_mode:z.literal('checkpoint').optional()});
    register('put_evidence','Retain immutable evidence and return its pointer. Supply either content (JSON) or content_text (UTF-8 with a .md or .txt hint). User consent is handled separately.',
      {workflow_id,name_hint:z.string(),content:z.unknown().optional(),content_text:z.string().optional()});
    register('inspect','Inspect one workflow by ID, including its revision, attempts and blockers.',{workflow_id});
    register('submit','Submit an approved workflow action with its expected revision and workflow-qualified operation ID. A replay cannot launch a child.',
      {workflow_id,expected_revision:z.string().regex(/^[0-9a-f]{64}$/),operation_id,action:z.string(),payload:z.record(z.string(),z.unknown())});
    register('operation','Look up the original workflow operation outcome without repeating it.',{operation_id});
    register('tester_stage','Open, close or abandon a tester stage using tester_stage arguments without --root.',{argv:z.array(z.string())});
  }

  function capture(event,ctx,id,reviews) {
    const items=event.input.tasks??[event.input];
    const reviewer=items.every(t=>t.agent==='code_reviewer');
    // An unmarked review may match exactly one explicit review frontier. Never
    // guess from a transcript, directory timestamp or previously used workflow.
    let runtime;
    if(!id && ctx.agent.kind==='sub')
      id=findBoundChildLedger(ctx.cwd,ctx.agent.id,ctx.sessionManager?.getSessionFile?.())?.workflow_id;
    if(id) runtime=loadWorkflowRuntime(ctx.cwd,id);
    else if(reviewer && ctx.agent.kind==='main') {
      const candidates=reviews.filter(r=>!r.execution?.project_knowledge?.expected_review);
      if(candidates.length>1) return warn(ctx,event,'D5','ambiguous_review_workflow');
      [runtime]=candidates;
    }
    if(!runtime) return;
    const workflow=runtime.workflow_id;
    const checkpoint=runtime.execution?.advisor_reconciliation?.mode==='checkpoint';
    // Without checkpoint, only a bound pre-v6 reviewer dispatch is tracked (pending_review lifecycle).
    if(!checkpoint && (!reviewer || runtime.workflow_definition_version || runtime.execution?.advisor_reconciliation)) return;
    if(checkpoint && runtime.execution.advisor_reconciliation.ledger_ref!==`.agents/orchestration/runtime/${workflow}-evidence/advisor-concerns.json`)
      throw Error('canonical checkpoint ledger required');
    if(runtime.status!=='running' || !event.toolCallId || tasks.has(event.toolCallId) || (reviewer && !reviewStates.has(runtime.current_state)))
      return warn(ctx,event,'D1','inactive_or_ambiguous_dispatch',workflow);
    if(!fs.existsSync(ledgerPath(ctx.cwd,workflow))) throw Error('checkpoint ledger unavailable');
    const ledger=loadLedger(ctx.cwd,workflow);
    if(checkpoint) {
      const issues=advisorEnrollmentIssues(ctx.cwd,runtime);
      if(issues.length) return warn(ctx,event,'D5','invalid_enrollment',workflow,{problems:issues});
      if(!reviewer) {
        const verdict=dispatchCheckpointVerdict(ctx.cwd,ledger,runtime);
        if(verdict.status==='blocked') warn(ctx,event,'D2','reviewer_reconciliation_unverified',workflow,{problems:verdict.problems});
      }
      if(recordNativeDispatches(ledger,event.toolCallId,items).changed) saveLedger(ctx.cwd,ledger);
    }
    tasks.set(event.toolCallId,{ctx,workflow,checkpoint,items:items.map(t=>t.agent),reviewState:runtime.current_state,cycle:runtime.execution?.review_cycle});
  }
  // Core decides first. Every check gets the original input; the core revision survives later allows.
  function remaining(decided,event,ctx) {
    if(decided?.block) return decided;
    return boundaryToolCall(event,ctx) ?? nested.tool_call(event,ctx) ?? decided;
  }
  pi.on('tool_call',(event,ctx)=>{
    const decided=coreToolCall(event,ctx);
    // Stay synchronous unless core waits for a pending start: a caller may not await the refusal.
    return typeof decided?.then==='function' ? decided.then(value=>remaining(value,event,ctx)) : remaining(decided,event,ctx);
  });
  function coreToolCall(event,ctx) {
    const write=core.guardWrite(event,ctx);
    if(write || event.toolName!=='task') return write;
    let id,verdict,reviews;
    try {
      verdict=core.before(event,ctx);
      if(verdict?.block) return verdict;
      id=core.attempt(event.toolCallId)?.workflow_id;
      if(!id && ctx.agent.kind==='main' && (event.input.tasks??[event.input]).some(item=>item.agent==='code_reviewer'))
        reviews=enrolled(ctx.cwd,{boundReviewer:true}).filter(r=>r.status==='running' && reviewStates.has(r.current_state));
    } catch(error) { return failure(error.message); }
    try { capture(event,ctx,id,reviews); }
    catch { warn(ctx,event,'D4','dispatch_inventory_not_saved',id); }
    return verdict;
  }
  pi.on('tool_result',(event,ctx)=>{
    if(ctx.agent?.kind==='main' && event.toolName==='task') core.scopeResult(event);
    return nested.tool_result(event,ctx);
  });
  pi.on('before_agent_start',nested.before_agent_start);
  pi.on('agent_end',nested.agent_end);
  pi.on('before_subagent_spawn',async (event,ctx)=>{
    try {
      if(ctx.agent?.kind==='main') await main(ctx).ready;
      const refused=await core.spawn(event,ctx);
      if(refused) return refused;
    } catch(error) { return failure(error.message); }
    return nested.before_subagent_spawn(event,ctx);
  });
  function reviewerEvent(event) {
    const call=tasks.get(event.parentToolCallId);
    if(!call || !['started','completed','failed','aborted'].includes(event.status)) return;
    const {ctx,workflow,checkpoint,items,reviewState,cycle}=call;
    try {
      if(items[event.index]!==event.agent) throw Error('wrong dispatch');
      const ledger=loadLedger(ctx.cwd,workflow);
      const native=checkpoint && recordNativeChildLifecycle(ledger,event);
      let changed=Boolean(native?.changed);
      try {
        if(ctx.agent.kind==='main' && event.agent==='code_reviewer' && event.status!=='started') {
          const review=recordReviewerLifecycle(ledger,reviewState,event,cycle);
          changed ||= review.changed;
        }
      } finally {
        // Missing reviewer identity must not discard the observed native source gap.
        if(changed) saveLedger(ctx.cwd,ledger);
      }
    } catch { warn(ctx,event,'D4','native_child_not_recorded',workflow); }
  }
  async function nativeLifecycle(event) {
    try {
      const publication=core.lifecycle(event);
      if(publication && (await publication).result.late) return;
      reviewerEvent(event);
    } catch(error) { console.warn('Native lifecycle unresolved; inspect the original attempt: '+error.message); }
  }
  // Both consumers must see the event before this returns: the child may call its first tool right after.
  pi.events?.on?.('task:subagent:lifecycle',event=>
    Promise.all([nativeLifecycle(event),nested['task:subagent:lifecycle'](event)]));
  pi.on('session_stop',(_event,ctx)=>{
    if(ctx.agent?.kind!=='main') return;
    try {
      for(const runtime of enrolled(ctx.cwd)) {
        if(terminalStates.has(runtime.current_state)) continue;
        if(runtime.execution?.advisor_reconciliation?.mode!=='checkpoint') continue;
        const assessment=completionAssessment(ctx.cwd,runtime.workflow_id);
        if(assessment.decision_required) { recordQuestion(ctx.cwd,assessment); visible(ctx,assessment); }
      }
      const unassigned=workflowInventory(ctx.cwd,null);
      if(unassigned.records.length || unassigned.diagnostics.length) visible(ctx,unassigned);
    } catch { visible(ctx,{reason:'advisor_assessment_unavailable',action:'inspect workflow inventory'}); }
  });
}
