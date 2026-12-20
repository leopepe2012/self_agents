/** OMP adapter. Only the main factory opens the private host channel. The
 * capability protects that channel; it does not authenticate other launchers. */
import fs from 'node:fs';
import path from 'node:path';
import { randomBytes } from 'node:crypto';
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { attachedCoreRoot, createCoreTaskGuard, workflowIds } from '../../.agents/scripts/knowledge-core-task-guard.mjs';
import { createKnowledgeGuard } from '../../.agents/scripts/knowledge-native-guard.mjs';
import { recordWarning, retryWarnings, recordQuestion, workflowInventory } from '../../.agents/scripts/advisor-session.mjs';
import { findBoundChildLedger, loadLedger, ledgerPath, loadWorkflowRuntime, saveLedger, recordNativeDispatches,
  recordNativeChildLifecycle, recordReviewerLifecycle } from '../../.agents/scripts/advisor-reconciliation-core.mjs';
import { completionAssessment, dispatchCheckpointVerdict, advisorEnrollmentIssues } from '../../.agents/scripts/advisor-reconciliation-enforcement.mjs';

const script=fileURLToPath(new URL('../../.agents/scripts/knowledge_runtime.py',import.meta.url));
const reviewStates=new Set(['CODE_REVIEW','DIFF_REVIEW','RE_REVIEW']);
const terminalStates=new Set(['COMPLETED','CANCELLED','DEFERRED']);
const failure=message=>({block:true,reason:`${message}; inspect the workflow before retrying.`});
const toolResult=(details,isError=false)=>({details,content:[{type:'text',text:JSON.stringify(details)}],...(isError?{isError:true}:{})});

function openChannel(root) {
  const capability=randomBytes(32).toString('hex');
  const child=spawn('python',['-u',script,'--host-server'],{cwd:root,windowsHide:true,stdio:['pipe','pipe','ignore']});
  const queue=[];
  const exited=new Promise(resolve=>child.once('close',resolve));
  let closed=false;
  const disconnect=()=>{
    closed=true;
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
    if(reply.ready!==true || reply.host?.pid!==process.pid || !reply.host.start_utc_ticks) {
      disconnect(); throw Error('Host identity unavailable');
    }
  });
  async function request(method,params,privateFields={}) {
    await ready;
    return exchange(JSON.stringify({capability,root,actor:{kind:'main'},method,params,...privateFields}));
  }
  function close() {
    child.ref();
    child.stdin.end();
    return exited;
  }
  return {root,ready,request,close};
}

// Consent must originate in the actual host UI, not a flag in the model payload.
// The publisher re-probes and compares the retained decision under exclusion.
async function interruptedRequest(ctx,host,params,signal) {
  const {workflow_id,operation_id,expected_revision,payload}=params;
  if(!payload?.attempt_id || payload.consent!=null || Object.keys(payload).some(k=>!['attempt_id','consent'].includes(k)))
    throw Error('Supply attempt_id only. The host obtains consent directly from the user.');
  const {attempt_id}=payload;
  let consent=null, fresh=false;
  // Re-submit known IDs for public fingerprint comparison. The publisher
  // restores its own recorded decision on replay, including prior refusals.
  try { await host.request('operation',{operation_id}); }
  catch(error) {
    if(error.detail?.code==='operation_not_found') fresh=true;
    else if(error.detail?.operation_id!==operation_id) throw error;
  }
  if(fresh) {
    const {result:view}=await host.request('inspect',{workflow_id});
    const probe=view.attempts.find(a=>a.attempt_id===attempt_id && a.outstanding && !a.terminal)?.probe;
    const matches=probe?.scan?.matches;
    if(view.revision===expected_revision && matches?.length) {
      if(!ctx.hasUI || typeof ctx.ui?.confirm!=='function') throw Error('Stop the listed descendants or retry from an interactive main host after inspecting the workflow.');
      if(signal?.aborted || await ctx.ui.confirm('Proceed despite possible live descendants?',
          JSON.stringify({workflow_id,attempt_id,matches})+'\nProceeding does not stop any process.')!==true || signal?.aborted)
        throw Error('Interruption not confirmed. Stop the listed processes and inspect again.');
      consent=(await host.request('record-decision',{workflow_id,kind:'interrupted',subject:{attempt_id},
        value:{decision:'proceed',matches}})).result;
    }
  }
  return {...params,payload:{attempt_id,consent}};
}

function enrolled(root) {
  const result=[];
  for(const id of workflowIds(root)) {
    if(!fs.existsSync(ledgerPath(root,id))) continue;
    const runtime=loadWorkflowRuntime(root,id);
    const block=runtime.execution?.advisor_reconciliation;
    if(block?.mode==='checkpoint' && block.ledger_ref===`.agents/orchestration/runtime/${id}-evidence/advisor-concerns.json` ||
       !runtime.workflow_definition_version && !block) result.push(runtime);
  }
  return result;
}

export default function advisorReconciliationGate(pi) {
  const core=createCoreTaskGuard(pi), pilot=createKnowledgeGuard(pi), tasks=new Map();
  let channel;
  function main(ctx) {
    if(ctx?.agent?.kind!=='main') throw Error('Use the actual main host');
    const root=attachedCoreRoot(ctx);
    if(!channel) {
      channel=openChannel(root);
      core.attach(ctx,channel.request);
    }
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
  pi.on('session_start',async (_event,ctx)=>{
    if(ctx?.agent?.kind!=='main') return;
    await main(ctx).ready;
    retryWarnings(ctx.cwd);
    for(const runtime of enrolled(ctx.cwd)) {
      const inventory=workflowInventory(ctx.cwd,runtime.workflow_id);
      if(inventory.records.length || inventory.diagnostics.length) visible(ctx,inventory);
    }
  });
  pi.on('session_shutdown',(_event,ctx)=>{
    if(ctx?.agent?.kind!=='main') return;
    const previous=channel;
    channel=undefined;
    core.shutdown();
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
            if(name==='verify_scope') return toolResult(await core.verifyScope(ctx,params,signal));
            const host=main(ctx);
            if(name==='authorize_scope') {
              await host.ready;
              return toolResult(await core.authorizeScope(ctx,params,signal));
            }
            if(name==='submit' && params.action==='interrupted') params=await interruptedRequest(ctx,host,params,signal);
            if(signal?.aborted) throw Error('Cancelled');
            const request=()=>host.request(name.replaceAll('_','-'),params);
            const reply=name==='create_workflow' ? await core.createWorkflow(request) : await request();
            if(name==='submit') core.remember(params,reply);
            return toolResult(reply.result,name==='tester_stage' && reply.result.exit_code!==0);
          } catch(error) {
            const detail=error.detail??{message:error.message};
            if(detail.code==='descendants_detected') detail.remedy='Inspect the changed process list and use a fresh revision and operation ID.';
            return toolResult(detail,true);
          }
        }});
    }
    const targets=z.array(z.string()), argv=z.array(z.string());
    register('authorize_scope','Confirm exact targets for 15 minutes. Use DIRECT_SCOPE <id> <index> or PLAN_SCOPE <id> <index> once per ordered task item. Main coordination files need no task.',
      {mode:z.enum(['direct','coordination','planning']),root:z.string(),workflow_id:workflow_id.optional(),
       revision:z.string().optional(),package:z.string().optional(),
       items:z.array(z.object({role:z.string(),operation:z.enum(['production','mechanical','test-edit','verify','read','planning','coordination']),
         targets,argv:argv.optional()}))});
    register('verify_scope','Run the exact approved tester verification argument vector at the granted root, without a shell.',{argv,targets});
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
    if(!checkpoint && (!reviewer || runtime.workflow_definition_version)) return;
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
  pi.on('tool_call',(event,ctx)=>{
    const write=core.guardWrite(event,ctx);
    if(write || event.toolName!=='task') return write;
    let id,verdict,reviews;
    try {
      id=pilot.pending(event,ctx);
      if(id) {
        if((event.input.tasks??[event.input]).some(item=>/^(DIRECT|PLAN)_SCOPE\b/m.test(item?.task??'')))
          return failure('finish the pending native pilot before a scoped dispatch');
        const native=pilot.before(event,ctx,loadLedger(ctx.cwd,id),loadWorkflowRuntime(ctx.cwd,id));
        if(native) return native;
      } else {
        verdict=core.before(event,ctx);
        if(verdict?.block) return verdict;
        id=core.attempt(event.toolCallId)?.workflow_id;
        if(!id && ctx.agent.kind==='main' && (event.input.tasks??[event.input]).some(item=>item.agent==='code_reviewer')) {
          reviews=enrolled(ctx.cwd).filter(r=>r.status==='running' && reviewStates.has(r.current_state));
          if(reviews.some(r=>r.execution?.project_knowledge?.native_guard))
            return failure('arm the exact enrolled pilot review before dispatch');
        }
      }
    } catch(error) { return failure(error.message); }
    try { capture(event,ctx,id,reviews); }
    catch { warn(ctx,event,'D4','dispatch_inventory_not_saved',id); }
    return verdict;
  });
  pi.on('tool_result',(event,ctx)=>{
    if(ctx.agent?.kind==='main' && event.toolName==='task') core.scopeResult(event);
  });
  pi.on('before_subagent_spawn',async (event,ctx)=>{
    try {
      if(ctx.agent?.kind==='main') await main(ctx).ready;
      const native=pilot.spawn(event,ctx);
      return native===null ? await core.spawn(event,ctx) : native;
    } catch(error) { return failure(error.message); }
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
  pi.events?.on?.('task:subagent:lifecycle',async event=>{
    try {
      const publication=core.lifecycle(event);
      if(publication && (await publication).result.late) return;
      reviewerEvent(event);
    } catch(error) { console.warn('Native lifecycle unresolved; inspect the original attempt: '+error.message); }
    finally { pilot.lifecycle(event); }
  });
  pi.on('session_stop',(_event,ctx)=>{
    if(ctx.agent?.kind!=='main') return;
    const blocked=pilot.uncertainJournals(ctx,[],{terminalOnly:true});
    if(blocked) return {decision:'block',reason:blocked.reason};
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
