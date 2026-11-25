/** V3.1 Stage 3 — one reviewer marker, one existing ledger, two narrow runtime guards.
 * No periodic transcript collection, independent workflow engine or broad shell parsing. */
import path from 'node:path';
import { createKnowledgeGuard } from '../../.agents/scripts/knowledge-native-guard.mjs';
import { createCoreTaskGuard } from '../../.agents/scripts/knowledge-core-task-guard.mjs';
import {
  bindCheckpointMainSession, findBoundLedger, findBoundChildLedger, loadWorkflowRuntime,
  recordNativeDispatches, recordNativeChildLifecycle, recordReviewerLifecycle, saveLedger
} from '../../.agents/scripts/advisor-reconciliation-core.mjs';
import {
  checkpointVerdict, completionVerdict, dispatchCheckpointVerdict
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
  pi.on('session_start', (_event,ctx) => { coreTask.attach(ctx); });
  if (typeof pi.registerTool === 'function' && pi.zod) {
    pi.registerTool({
      name: 'knowledge_core_bind', label: 'Bind Knowledge Core Workflow',
      description: 'Initialize and bind this actual main session to a fresh staged v6 delivery workflow before its first child. Independent of advisor checkpoint.',
      loadMode: 'essential', approval: 'exec',
      parameters: pi.zod.object({workflow_id:pi.zod.string().regex(/^[A-Za-z0-9_-]{1,80}$/)}),
      async execute(_id,params,signal,_onUpdate,ctx) {
        try {
          if (signal?.aborted) throw new Error('cancelled');
          const value=coreTask.bind(params?.workflow_id,ctx);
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
      description:'Release only this main session binding after verified terminal core history and no unresolved lease. Does not erase evidence.',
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
      const result = bindCheckpointMainSession(ctx.cwd, workflowId, mainFile);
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
    if (!sessionFile || !ctx.cwd) return admitCore(); // DIRECT/unbound: do not infer.
    let ledger, runtime;
    try {
      ledger = ctx.agent.kind === 'main'
        ? findBoundLedger(ctx.cwd, sessionFile)
        : findBoundChildLedger(ctx.cwd, ctx.agent.id, sessionFile);
      if (!ledger) {
        const nativeVerdict = knowledge.unbound(event, ctx);
        if (nativeVerdict) return nativeVerdict;
        if (ctx.agent.kind === 'main' && targetsReviewer(event.input))
          console.warn('advisor-reconciliation: reviewer_workflow_binding_unknown');
        return admitCore();
      }
      runtime = loadWorkflowRuntime(ctx.cwd, ledger.workflow_id);
    } catch (error) {
      console.warn(`advisor-reconciliation: native_workflow_binding_unknown: ${error.message}`);
      if (ledger || error.message === 'ambiguous_main_session_binding' ||
          error.message === 'ambiguous_native_child_binding') return {
        block: true, reason: `Advisor checkpoint: workflow binding cannot be verified: ${error.message}`
      };
      return admitCore();
    }
    const isMain = ctx.agent.kind === 'main';
    const isReviewer = isMain && targetsReviewer(event.input);
    if (runtime.execution?.advisor_reconciliation?.mode !== 'checkpoint') {
      const knowledgeVerdict = knowledge.before(event, ctx, ledger, runtime);
      if (knowledgeVerdict) return knowledgeVerdict;
      // Preserve the original Stage 1 observe-only reviewer marker semantics.
      // F2 native inventory is exclusively for explicitly opted-in checkpoint workflows.
      if (!isReviewer || runtime.status !== 'running' || !REVIEW_STATES.has(runtime.current_state))
        return admitCore();
      if (typeof event.toolCallId !== 'string' || !event.toolCallId.trim()) {
        console.warn('advisor-reconciliation: reviewer_dispatch_identity_unknown');
        return admitCore();
      }
      const admitted=admitCore();
      if(admitted) return admitted;
      taskCalls.set(event.toolCallId, {
        root: ctx.cwd, workflowId: ledger.workflow_id, sessionFile,
        parentKind: 'main', tasks: [], legacyReviewer: true,
        reviewState: runtime.current_state, reviewCycle: runtime.execution?.review_cycle
      });
      if (taskCalls.size > 128) taskCalls.delete(taskCalls.keys().next().value);
      return undefined;
    }
    if (isMain) {
      if (isReviewer && !onlyReviewer(event.input)) return {
        block: true, reason: 'Advisor checkpoint: do not batch code_reviewer with downstream agents.'
      };
      if (isReviewer) {
        if (runtime.status !== 'running' || !REVIEW_STATES.has(runtime.current_state)) return {
          block: true, reason: 'Advisor checkpoint: code_reviewer dispatch requires an active review state.'
        };
        if (['pending', 'conflict'].includes(ledger.pending_review?.state)) return {
          block: true, reason: 'Advisor checkpoint: previous reviewer completion is still pending/conflicted. Accept and reconcile it before redispatch.'
        };
      } else {
        const verdict = dispatchCheckpointVerdict(ctx.cwd, ledger, runtime);
        if (verdict.status === 'blocked') return {
          block: true, reason: `Advisor checkpoint: ${verdict.problems.slice(0, 4).join(', ')}. Run advisor-reconcile reconcile/decide or repair the review evidence.`
        };
      }
    }
    const knowledgeVerdict = knowledge.before(event, ctx, ledger, runtime);
    if (knowledgeVerdict) return knowledgeVerdict;
    const items = Array.isArray(event.input?.tasks)
      ? event.input.tasks : [event.input];
    const tasks = items.map(item => ({
      agent: typeof item?.agent === 'string' && item.agent.trim() ? item.agent : 'task'
    }));
    if (typeof event.toolCallId !== 'string' || !event.toolCallId.trim() ||
        runtime.status !== 'running') return {
      block: true, reason: 'Advisor inventory: native task identity or active workflow unavailable.'
    };
    try {
      const registered = recordNativeDispatches(ledger, event.toolCallId, tasks);
      if (registered.changed) saveLedger(ctx.cwd, ledger);
    } catch (error) {
      return { block: true, reason: `Advisor inventory: cannot persist expected task dispatch: ${error.message}` };
    }
    const admitted=admitCore();
    if(admitted) return admitted;
    taskCalls.set(event.toolCallId, {
      root: ctx.cwd, workflowId: ledger.workflow_id, sessionFile,
      parentKind: ctx.agent.kind, parentAgentId: ctx.agent.id,
      tasks, reviewState: runtime.current_state, reviewCycle: runtime.execution?.review_cycle
    });
    if (taskCalls.size > 128) taskCalls.delete(taskCalls.keys().next().value);
    return undefined;
  });

  pi.events?.on?.('task:subagent:lifecycle', event => {
    coreTask.lifecycle(event);
    if (!['started', 'completed', 'failed', 'aborted'].includes(event?.status)) return;
    const binding = taskCalls.get(event.parentToolCallId);
    if (!binding) {
      console.warn('advisor-reconciliation: native_child_lifecycle_unmatched_parent_call');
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
      // Mark the knowledge boundary only after the existing native inventory
      // corroborates the child session and terminal event.
      if (native.status === 'registered') knowledge.lifecycle(event);
    } catch (error) {
      console.warn(`advisor-reconciliation: native_child_not_recorded: ${error.message}`);
    }
  });

  pi.on('session_stop', async (_event, ctx) => {
    if (ctx?.agent?.kind !== 'main') return undefined;
    const sessionFile = ctx.sessionManager?.getSessionFile?.();
    if (!sessionFile || !ctx.cwd) return undefined;
    let terminalMode = null;
    try {
      const ledger = findBoundLedger(ctx.cwd, sessionFile);
      if (!ledger) return undefined;
      const runtime = loadWorkflowRuntime(ctx.cwd, ledger.workflow_id);
      const knowledgeVerdict = knowledge.terminal(ctx, ledger, runtime);
      if (knowledgeVerdict) return knowledgeVerdict;
      const mode = runtime.execution?.advisor_reconciliation?.mode;
      if ((mode !== 'enforce' && mode !== 'checkpoint') ||
          (runtime.status !== 'completed' && runtime.current_state !== 'COMPLETED')) return undefined;
      terminalMode = mode;
      const verdict = mode === 'checkpoint'
        ? checkpointVerdict(ctx.cwd, ledger, runtime)
        : completionVerdict(ctx.cwd, ledger, runtime);
      if (verdict.status !== 'pass') return {
        decision: 'block',
        reason: `Advisor reconciliation ${verdict.status} [${mode}]: ${[...verdict.problems, ...verdict.outstanding].slice(0, 6).join(', ') || 'unverified'}. Check the persisted review receipt, without rescanning.`
      };
    } catch (error) {
      console.warn(`advisor-reconciliation terminal check failure: ${error.message}`);
      if (terminalMode || error.message === 'ambiguous_main_session_binding') return {
        decision: 'block', reason: `Advisor ${terminalMode || 'checkpoint'} terminal verification unavailable: ${error.message}`
      };
    }
    return undefined;
  });
}
