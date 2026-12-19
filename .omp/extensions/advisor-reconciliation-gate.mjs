/** V3.1 Stage 3 — one reviewer marker, one existing ledger, two narrow runtime guards.
 * No periodic transcript collection, independent workflow engine or broad shell parsing. */
import path from 'node:path';
import fs from 'node:fs';
import { bindingIdentity, digest, sessionIdentity, selectionHead, selectionRequest, publishSelection,
  recordWarning, retryWarnings, sessionInventory, recordQuestion } from '../../.agents/scripts/advisor-session.mjs';
import { createKnowledgeGuard } from '../../.agents/scripts/knowledge-native-guard.mjs';
import { createCoreTaskGuard } from '../../.agents/scripts/knowledge-core-task-guard.mjs';
import {
  bindCheckpointMainSession, findBoundLedger, findBoundChildLedger, loadWorkflowRuntime,
  recordNativeDispatches, recordNativeChildLifecycle, recordReviewerLifecycle, saveLedger,
  discoverSessionLedgers, loadLedger, ledgerPath
} from '../../.agents/scripts/advisor-reconciliation-core.mjs';
import {
  advisorEnrollmentIssues, completionAssessment, dispatchCheckpointVerdict
} from '../../.agents/scripts/advisor-reconciliation-enforcement.mjs';

const REVIEW_STATES = new Set(['CODE_REVIEW', 'DIFF_REVIEW', 'RE_REVIEW']);
const targetsReviewer = input => input?.agent === 'code_reviewer' ||
  (Array.isArray(input?.tasks) && input.tasks.some(task => task?.agent === 'code_reviewer'));
const onlyReviewer = input => input?.agent === 'code_reviewer' ||
  (Array.isArray(input?.tasks) && input.tasks.length &&
    input.tasks.every(task => task?.agent === 'code_reviewer'));

function savedRuntimeId(root, rawPath) {
  if (typeof rawPath !== 'string' || !rawPath.trim()) return null;
  const rel = path.relative(path.resolve(root), path.resolve(root, rawPath)).replaceAll('\\', '/');
  const match = /^\.agents\/orchestration\/runtime\/([A-Za-z0-9_-]{1,80})\.json$/.exec(rel);
  return match?.[1] || null;
}

export default function advisorReconciliationGate(pi) {
  // Main and verified nested child tool calls share one bounded correlation map.
  const taskCalls = new Map();
  const visible = (ctx, value) => {
    const text = JSON.stringify(value);
    // No interactive wait or stop veto. Installed visibility is a deployment gate.
    try {
      if (typeof ctx?.ui?.notify === 'function') { ctx.ui.notify(text, 'warning'); return; }
    } catch { /* Fall back to the structured headless sink, never veto a task. */ }
    try { console.warn('advisor-reconciliation: ' + text); } catch { /* Durable/in-process inventory remains available. */ }
  };
  const actionableInventory=(ctx,inventory)=>{
    const assessments=new Map();
    return {...inventory,records:inventory.records.filter(record=>{
      if(record.contract!=='advisor-pending-question/v1' || !record.workflow_id) return true;
      if(!assessments.has(record.workflow_id))
        assessments.set(record.workflow_id,completionAssessment(ctx.cwd,record.workflow_id));
      const current=assessments.get(record.workflow_id);
      return record.assessment.unanswered_keys.some(key=>current.unanswered_keys.includes(key));
    })};
  };
  const warn = (ctx, event, fields) => {
    const value = recordWarning(ctx.cwd, ctx.sessionManager?.getSessionFile?.(), {
      ...fields, actor: {kind:ctx.agent.kind,id:ctx.agent.id??null},
      correlation:{call_id:event?.toolCallId??event?.parentToolCallId??null,
        child_id:event?.id??null,index:event?.index??null,lifecycle:event?.status??'attempted'}
    });
    visible(ctx, value);
    return value;
  };

  // F1: explicit, session-authenticated bootstrap for workflow JSON persisted via
  // bash/Python/MCP. An LLM supplies only workflow_id, never a session file/path.
  // This lives in the existing extension and reuses its native write/edit binder.
  if (typeof pi.registerTool === 'function' && pi.zod) {
    pi.registerTool({
      name: 'advisor_checkpoint_bind',
      label: 'Bind Advisor Checkpoint',
      description: 'Bind this main OMP session to an existing checkpoint-enabled managed workflow. Call after persisting its runtime JSON and before the first child dispatch. Idempotent; does not scan transcripts.',
      loadMode: 'essential',
      approval: 'exec',
      parameters: pi.zod.object({
        workflow_id: pi.zod.string().regex(/^[A-Za-z0-9_-]{1,80}$/)
      }),
      async execute(_id, params, signal, _onUpdate, ctx) {
        const fail = message => ({
          isError: true,
          content: [{ type: 'text', text: `advisor_checkpoint_bind: ${message}` }]
        });
        if (signal?.aborted) return fail('cancelled');
        if (ctx?.agent?.kind !== 'main' || !ctx.cwd)
          return fail('main OMP session context required');
        const sessionFile = ctx.sessionManager?.getSessionFile?.();
        if (!sessionFile) return fail('native_main_session_file_unavailable');
        try {
          coreTask.detachProof(params?.workflow_id,ctx);
          const enrollment=advisorEnrollmentIssues(ctx.cwd,loadWorkflowRuntime(ctx.cwd,params?.workflow_id));
          if(enrollment.length) throw Error(enrollment.join(','));
          const result = bindCheckpointMainSession(ctx.cwd, params?.workflow_id, sessionFile);
          if (!['bound', 'already_bound'].includes(result.status))
            return fail('workflow_not_checkpoint_enabled: opt in in the persisted runtime before binding');
          const value = { status: result.status, workflow_id: result.workflow_id };
          return {
            content: [{ type: 'text', text: JSON.stringify(value) }],
            details: value
          };
        } catch (error) {
          return fail(error?.message || 'binding_unavailable');
        }
      }
    });
  }

  const knowledge = createKnowledgeGuard(pi);
  const coreTask = createCoreTaskGuard();
  pi.on('session_start', (_event,ctx) => {
    coreTask.attach(ctx);
    if(ctx?.agent?.kind!=='main' || !ctx.cwd || !ctx.sessionManager?.getSessionFile?.()) return;
    try {
      const session=sessionIdentity(ctx.cwd,ctx.sessionManager.getSessionFile());
      retryWarnings(ctx.cwd);
      const inventory=actionableInventory(ctx,sessionInventory(ctx.cwd,{session_sha256:session.session_sha256}));
      if(inventory.records.length || inventory.diagnostics.length) visible(ctx,inventory);
    } catch { visible(ctx,{status:'session_inventory_unavailable'}); }
  });
  if (typeof pi.registerTool === 'function' && pi.zod) {
    pi.registerTool({
      name: 'knowledge_core_bind', label: 'Bind Knowledge Core Workflow',
      description: 'Bind this main session to a staged v6 delivery workflow. To take over, confirm in the UI that the old session and all its children have stopped. Partial edits are kept. No checkpoint/enforce takeover.',
      loadMode: 'essential', approval: 'exec',
      parameters: pi.zod.object({workflow_id:pi.zod.string().regex(/^[A-Za-z0-9_-]{1,80}$/)}),
      async execute(_id,params,signal,_onUpdate,ctx) {
        try {
          if (signal?.aborted) throw new Error('cancelled');
          const value=await coreTask.interactiveBind(params?.workflow_id,ctx,signal);
          return {content:[{type:'text',text:JSON.stringify(value)}],details:value};
        } catch(error) {
          return {isError:true,content:[{type:'text',text:'knowledge_core_bind: '+error.message}]};
        }
      }
    });
  }

  if (typeof pi.registerTool === 'function' && pi.zod) {
    pi.registerTool({
      name:'knowledge_core_release',label:'Release Knowledge Core Binding',
      description:'Release only this main session binding after verified terminal core history and no unresolved workflow controls. Does not erase evidence.',
      loadMode:'essential',approval:'exec',
      parameters:pi.zod.object({workflow_id:pi.zod.string().regex(/^[A-Za-z0-9_-]{1,80}$/)}),
      async execute(_id,params,signal,_onUpdate,ctx) {
        try {
          if(signal?.aborted) throw new Error('cancelled');
          const value=coreTask.release(params?.workflow_id,ctx);
          return {content:[{type:'text',text:JSON.stringify(value)}],details:value};
        } catch(error) {
          return {isError:true,content:[{type:'text',text:'knowledge_core_release: '+error.message}]};
        }
      }
    });
  }

  if (typeof pi.registerTool === 'function' && pi.zod) pi.registerTool({
    name:'workflow_session_detach',label:'Detach Workflow Session',
    description:'Detach this actual main session from both proven workflow selections. Retains ownership, holds, history and evidence; never releases authority.',
    loadMode:'essential',approval:'exec',
    parameters:pi.zod.object({workflow_id:pi.zod.string().regex(/^[A-Za-z0-9_-]{1,80}$/)}),
    async execute(_id,params,signal,_update,ctx) {
      try {
        if(signal?.aborted || ctx?.agent?.kind!=='main' || !ctx.cwd) throw Error('actual_main_session_required');
        const file=ctx.sessionManager?.getSessionFile?.(), identity=sessionIdentity(ctx.cwd,file);
        const head=selectionHead(ctx.cwd,identity.session_sha256);
        if(typeof _id!=='string' || !_id.trim()) throw Error('actual_detach_call_identity_required');
        const request_sha256=digest(_id);
        const previous=selectionRequest(ctx.cwd,identity.session_sha256,request_sha256);
        if(previous) {
          if(previous.value.workflow_id!==params.workflow_id || previous.value.action!=='detach') throw Error('detach_request_identity_reused');
          const value={...previous.value,sha256:previous.sha256,
            current_selection_generation:head?.value.generation??null,
            still_detached:head?.sha256===previous.sha256};
          return {content:[{type:'text',text:JSON.stringify(value)}],details:value};
        }
        const core=coreTask.detachProof(params.workflow_id,ctx);
        const discovery=discoverSessionLedgers(ctx.cwd,file);
        if(discovery.diagnostics.length) throw Error('advisor_proof_uncertain_use_session_inventory');
        const active=discoverSessionLedgers(ctx.cwd,file,{active:true}).matches;
        if(active.some(l=>l.workflow_id!==params.workflow_id)) throw Error('conflicting_advisor_selection');
        const matches=discovery.matches.filter(l=>l.workflow_id===params.workflow_id);
        if(matches.length>1) throw Error('ambiguous_advisor_selection');
        const advisor=matches.length ? {side:'advisor',
          identity:bindingIdentity('advisor',params.workflow_id,identity.session_sha256),
          evidence:{ref:`.agents/orchestration/runtime/${params.workflow_id}-evidence/advisor-concerns.json`,
            sha256:digest(fs.readFileSync(ledgerPath(ctx.cwd,params.workflow_id)))}} : null;
        const bindings=[core,advisor].filter(Boolean);
        if(head?.value.action==='detach' && head.value.workflow_id===params.workflow_id) {
          if(bindings.some(b=>!head.value.bindings.some(old=>old.side===b.side && old.identity===b.identity)))
            throw Error('detached_association_changed');
          const value=publishSelection(ctx.cwd,file,params.workflow_id,'detach',head.value.bindings,head.sha256,{request_sha256});
          return {content:[{type:'text',text:JSON.stringify(value)}],details:value};
        }
        if(head?.value.action==='bind' && head.value.bindings.some(b=>!bindings.some(p=>p.side===b.side && p.identity===b.identity)))
          throw Error('selected_side_proof_unavailable');
        const value=publishSelection(ctx.cwd,file,params.workflow_id,'detach',bindings,head?.sha256??null,{request_sha256});
        coreTask.detached(ctx);
        return {content:[{type:'text',text:JSON.stringify(value)}],details:value};
      } catch {
        // A failed acknowledgment/cleanup after the no-clobber commit is not
        // a rollback. Recover the exact request's committed selection first.
        try {
          const file=ctx.sessionManager?.getSessionFile?.(),identity=sessionIdentity(ctx.cwd,file);
          const committed=selectionRequest(ctx.cwd,identity.session_sha256,digest(_id));
          if(committed?.value.workflow_id===params.workflow_id && committed.value.action==='detach') {
            const head=selectionHead(ctx.cwd,identity.session_sha256);
            if(head?.sha256===committed.sha256) coreTask.detached(ctx);
            const value={...committed.value,sha256:committed.sha256,publication_status:'committed',
              cleanup_state:'unknown',still_detached:head?.sha256===committed.sha256};
            return {content:[{type:'text',text:JSON.stringify(value)}],details:value};
          }
        } catch { /* Unknown outcome cannot grant detach or retry authority. */ }
        return {isError:true,content:[{type:'text',text:'workflow_session_detach: no confirmed detach; inspect session-inventory and durable head before retry. Original ownership and evidence remain authoritative; use original recovery or a separate session/checkout.'}]};
      }
    }
  });

  // Bind main session immediately after the native write/edit of a workflow runtime succeeded.
  // Other transports must use existing explicit inventory registration; no guessed workflow.
  pi.on('tool_result', (event, ctx) => {
    if (ctx?.agent?.kind !== 'main' || !['write', 'edit'].includes(event?.toolName) ||
        event.isError !== false || !ctx.cwd) return undefined;
    const workflowId = savedRuntimeId(ctx.cwd, event.input?.path);
    if (!workflowId) return undefined;
    const mainFile = ctx.sessionManager?.getSessionFile?.();
    if (!mainFile) {
      console.warn('advisor-reconciliation: runtime_written_but_main_session_unknown');
      return undefined;
    }
    try {
      coreTask.detachProof(workflowId,ctx);
      const enrollment=advisorEnrollmentIssues(ctx.cwd,loadWorkflowRuntime(ctx.cwd,workflowId));
      if(enrollment.length) throw Error(enrollment.join(','));
      const result = bindCheckpointMainSession(ctx.cwd, workflowId, mainFile, { automatic:true });
      if (result.status === 'bound') console.info(`advisor-reconciliation: checkpoint main session bound to ${workflowId}`);
    } catch (error) {
      console.warn(`advisor-reconciliation: checkpoint_binding_unavailable: ${error.message}`);
    }
    return undefined;
  });

  pi.on('tool_call', (event, ctx) => {
    const writeVerdict=coreTask.guardWrite(event,ctx);
    if(writeVerdict) return writeVerdict;
    if (event?.toolName !== 'task') return undefined;
    // Core lease guard deliberately runs without an advisor ledger or enrollment.
    const coreVerdict = coreTask.before(event, ctx, {commit:false});
    if (coreVerdict) return coreVerdict;
    const admitCore = () => coreTask.before(event,ctx);
    if (!['main', 'sub'].includes(ctx?.agent?.kind)) return admitCore();
    const sessionFile = ctx.sessionManager?.getSessionFile?.();
    if (!sessionFile || !ctx.cwd) {
      const nativeVerdict=knowledge.unbound(event,ctx);
      return nativeVerdict||admitCore();
    }
    try { retryWarnings(ctx.cwd); } catch { /* A diagnostic sink cannot veto independent admission. */ }
    let ledger, runtime, discovered=[], uncertain=false;
    const isMain=ctx.agent.kind==='main', isReviewer=isMain && targetsReviewer(event.input);
    try {
      const discovery=discoverSessionLedgers(ctx.cwd,sessionFile,
        isMain ? {active:true} : {childId:ctx.agent.id});
      discovered=discovery.matches;
      uncertain=discovery.diagnostics.length>0 || discovery.matches.length>1;
      for(const issue of discovery.diagnostics) warn(ctx,event,issue);
      if(discovery.matches.length>1) warn(ctx,event,{category:'D5',reason:'ambiguous_session_binding'});
      else ledger=discovery.matches[0];
      if(ledger) {
        try { runtime=loadWorkflowRuntime(ctx.cwd,ledger.workflow_id); }
        catch { uncertain=true;warn(ctx,event,{category:'D5',reason:'runtime_unreadable_or_wrong_identity',
          workflow_id:ledger.workflow_id}); }
      }
    } catch { uncertain=true;warn(ctx,event,{category:'D5',reason:'session_discovery_unavailable'}); }

    // Check every positively proved native candidate, without assigning an
    // ambiguous advisor owner. Retained uncertain journals cannot admit a writer.
    const known_workflows=[];
    for(const candidate of discovered) {
      let candidateRuntime=runtime;
      if(candidate!==ledger) {
        try { candidateRuntime=loadWorkflowRuntime(ctx.cwd,candidate.workflow_id); }
        catch { uncertain=true;candidateRuntime=null; }
      }
      if(!candidateRuntime) continue;
      const verdict=knowledge.before(event,ctx,candidate,candidateRuntime);
      if(verdict) return verdict;
      known_workflows.push(candidate.workflow_id);
    }
    const nativeVerdict=knowledge.unbound(event,ctx,{uncertain,known_workflows});
    if(nativeVerdict) return nativeVerdict;
    let safe=Boolean(ledger && runtime?.status==='running');
    const fields={workflow_id:ledger?.workflow_id,stage:runtime?.current_state,
      main_session_sha256:(()=>{try{
        const main=ledger?.inventory.sessions.find(s=>s.kind==='main');
        return main?sessionIdentity(ctx.cwd,path.join(ledger.inventory.sessions_root,main.session_file)).session_sha256:null;
      }catch{return null;}})(),
      evidence:ledger ? {ledger_sha256:(()=>{try{return digest(fs.readFileSync(ledgerPath(ctx.cwd,ledger.workflow_id)));}catch{return 'unavailable';}})()} : 'unavailable'};
    if(ledger && runtime?.status!=='running') {
      warn(ctx,event,{...fields,category:'D1',reason:'inactive_workflow'}); safe=false;
    }
    if(typeof event.toolCallId!=='string' || !event.toolCallId.trim()) {
      warn(ctx,event,{...fields,category:'D1',reason:'native_call_identity_unavailable'}); safe=false;
    }
    if(safe && isMain && runtime.execution?.advisor_reconciliation?.mode==='checkpoint') {
      if(isReviewer && (!onlyReviewer(event.input) || !REVIEW_STATES.has(runtime.current_state) ||
          ['pending','conflict'].includes(ledger.pending_review?.state))) {
        warn(ctx,event,{...fields,category:'D3',reason:'reviewer_batch_state_or_pending_conflict'}); safe=false;
      } else if(!isReviewer) {
        try {
          const verdict=dispatchCheckpointVerdict(ctx.cwd,ledger,runtime);
          if(verdict.status==='blocked') {
            warn(ctx,event,{...fields,category:'D2',reason:'reviewer_reconciliation_unverified',
              evidence:{...fields.evidence,problems:verdict.problems}}); safe=false;
          }
        } catch { warn(ctx,event,{...fields,category:'D2',reason:'reviewer_check_unavailable'}); safe=false; }
      }
    }
    const admitted=admitCore();
    if(admitted) return admitted;
    const items=Array.isArray(event.input?.tasks)?event.input.tasks:[event.input];
    const tasks=items.map(item=>({agent:typeof item?.agent==='string'?item.agent:'task'}));
    if(!safe) return undefined;
    const checkpoint=runtime.execution?.advisor_reconciliation?.mode==='checkpoint';
    if(!checkpoint && (!isReviewer || !REVIEW_STATES.has(runtime.current_state))) return undefined;
    let inventorySaved=!checkpoint;
    if(checkpoint) {
      try {
        // Reload after admission; an intervening CLI edit must win.
        const fresh=loadLedger(ctx.cwd,ledger.workflow_id);
        const now=loadWorkflowRuntime(ctx.cwd,ledger.workflow_id);
        if(now.status!=='running' || now.current_state!==runtime.current_state ||
            JSON.stringify(fresh.pending_review)!==JSON.stringify(ledger.pending_review)) throw Error('changed');
        const registered=recordNativeDispatches(fresh,event.toolCallId,tasks);
        if(registered.changed) saveLedger(ctx.cwd,fresh);
        inventorySaved=true;
      } catch { warn(ctx,event,{...fields,category:'D4',reason:'dispatch_inventory_not_saved',
        evidence:{...fields.evidence,tasks}}); }
    }
    taskCalls.set(event.toolCallId,{root:ctx.cwd,workflowId:ledger.workflow_id,sessionFile,
      ctx,parentKind:ctx.agent.kind,parentAgentId:ctx.agent.id,tasks,
      legacyReviewer:!checkpoint,inventorySaved,
      selection:selectionHead(ctx.cwd,sessionIdentity(ctx.cwd,sessionFile).session_sha256)?.sha256??null,
      reviewState:runtime.current_state,reviewCycle:runtime.execution?.review_cycle});
    return undefined;
  });

  pi.events?.on?.('task:subagent:lifecycle', event => {
    coreTask.lifecycle(event);
    try {
    if (!['started', 'completed', 'failed', 'aborted'].includes(event?.status)) return;
    const binding = taskCalls.get(event.parentToolCallId);
    if (!binding) return;
    // Native/core lifecycle is independent of diagnostic persistence.
    const currentRuntime=(()=>{try{return loadWorkflowRuntime(binding.root,binding.workflowId);}catch{return null;}})();
    const head=selectionHead(binding.root,sessionIdentity(binding.root,binding.sessionFile).session_sha256);
    if(currentRuntime?.status!=='running' || currentRuntime.current_state!==binding.reviewState ||
        (head?.sha256??null)!==binding.selection || !binding.inventorySaved) {
      warn(binding.ctx,event,{category:'D4',reason:'late_or_unpersisted_lifecycle_not_associated',
        workflow_id:binding.workflowId,stage:currentRuntime?.current_state});
      return;
    }
    if (binding.legacyReviewer) {
      if (event.agent !== 'code_reviewer' ||
          !['completed', 'failed', 'aborted'].includes(event.status)) return;
      try {
        const ledger = findBoundLedger(binding.root, binding.sessionFile);
        if (!ledger || ledger.workflow_id !== binding.workflowId)
          throw new Error('workflow_binding_changed');
        const review = recordReviewerLifecycle(ledger, binding.reviewState, event, binding.reviewCycle);
        if (review.changed) saveLedger(binding.root, ledger);
      } catch (error) {
        console.warn(`advisor-reconciliation: reviewer_marker_not_saved: ${error.message}`);
      }
      return;
    }
    const expected = binding.tasks[event.index];
    if (!expected || expected.agent !== event.agent) {
      // Expected dispatch remains in ledger and will report missing_dispatch.
      console.warn('advisor-reconciliation: native_child_identity_mismatch');
      return;
    }
    try {
      const owner = binding.parentKind === 'main'
        ? findBoundLedger(binding.root, binding.sessionFile)
        : findBoundChildLedger(binding.root, binding.parentAgentId, binding.sessionFile);
      if (!owner || owner.workflow_id !== binding.workflowId) throw new Error('workflow_binding_changed');
      const ledger = owner;
      let changed = false;
      const native = recordNativeChildLifecycle(ledger, event);
      changed = native.changed;
      if (binding.parentKind === 'main' && event.agent === 'code_reviewer' &&
          ['completed', 'failed', 'aborted'].includes(event.status)) {
        try {
          const review = recordReviewerLifecycle(ledger, binding.reviewState, event, binding.reviewCycle);
          changed ||= review.changed;
          if (review.status === 'conflict' || review.status === 'failed')
            console.warn(`advisor-reconciliation: reviewer_${review.status} workflow=${binding.workflowId}`);
        } catch (error) {
          // Even without a valid reviewer marker, preserve the known native gap.
          const gap = `native_reviewer_marker_unavailable:${native.dispatch_id}:${error.message}`;
          ledger.inventory.native_gaps ||= [];
          if (!ledger.inventory.native_gaps.includes(gap)) {
            ledger.inventory.native_gaps.push(gap);
            changed = true;
          }
          console.warn(`advisor-reconciliation: reviewer_marker_not_saved: ${error.message}`);
        }
      }
      if (changed) saveLedger(binding.root, ledger);
    } catch (error) {
      warn(binding.ctx,event,{category:'D4',reason:'native_child_not_recorded',workflow_id:binding.workflowId});
    }
    } catch {
      const owner=taskCalls.get(event?.parentToolCallId);
      if(owner) warn(owner.ctx,event,{category:'D4',reason:'advisor_lifecycle_association_unavailable',workflow_id:owner.workflowId});
    } finally { knowledge.lifecycle(event); }
  });

  pi.on('session_stop', async (_event, ctx) => {
    if(ctx?.agent?.kind!=='main' || !ctx.cwd) return undefined;
    const file=ctx.sessionManager?.getSessionFile?.();
    if(!file) return undefined;
    // Historical discovery, not active selection: detach cannot erase native
    // terminal obligations or make an old advisor problem disappear.
    let discovery;
    try { discovery=discoverSessionLedgers(ctx.cwd,file); }
    catch { discovery={matches:[],diagnostics:[{category:'D5',reason:'stop_discovery_unavailable'}]}; }
    const known_workflows=[];
    for(const ledger of discovery.matches) {
      let runtime;
      try { runtime=loadWorkflowRuntime(ctx.cwd,ledger.workflow_id); } catch { continue; }
      const nativeVerdict=knowledge.terminal(ctx,ledger,runtime);
      if(nativeVerdict) return nativeVerdict;
      known_workflows.push(ledger.workflow_id);
    }
    const nativeUnbound=knowledge.terminalUnbound(ctx,{
      uncertain:discovery.diagnostics.length>0 || discovery.matches.length>1,known_workflows});
    if(nativeUnbound) return nativeUnbound;
    try {
    for(const issue of discovery.diagnostics) warn(ctx,_event,issue);
    const identity=sessionIdentity(ctx.cwd,file);
    const inventory=actionableInventory(ctx,sessionInventory(ctx.cwd,{session_sha256:identity.session_sha256}));
    const unassigned=sessionInventory(ctx.cwd,{unassigned:true});
    for(const ledger of discovery.matches) {
      const assessment=completionAssessment(ctx.cwd,ledger.workflow_id,{session_sha256:identity.session_sha256});
      if(assessment.decision_required) {
        try { recordQuestion(ctx.cwd,file,assessment); }
        catch { visible(ctx,{status:'not_persisted',reason:'pending_question_store_unavailable'}); }
        visible(ctx,assessment);
      }
    }
    if(inventory.records.length || unassigned.records.length || inventory.diagnostics.length)
      visible(ctx,{inventory,unassigned,action:'inspect_session_inventory_and_resolve_or_exit'});
    } catch { visible(ctx,{decision_required:true,reason:'advisor_stop_assessment_unavailable',
      question:'Resolve now, or defer these eligible items individually?',available_actions:['resolve_now','detach','isolated_successor']}); }
    return undefined;
  });
}
