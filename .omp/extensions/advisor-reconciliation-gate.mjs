/** V3.1 Stage 3 — one reviewer marker, one existing ledger, two narrow runtime guards.
 * No periodic transcript collection, independent workflow engine or broad shell parsing. */
import path from 'node:path';
import {
  bindCheckpointMainSession, findBoundLedger, loadWorkflowRuntime,
  recordReviewerLifecycle, saveLedger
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
  // Only correlate reviewer completion with a verified main-session task dispatch.
  const reviewerCalls = new Map();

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
    if (ctx?.agent?.kind !== 'main' || event?.toolName !== 'task') return undefined;
    const mainFile = ctx.sessionManager?.getSessionFile?.();
    if (!mainFile || !ctx.cwd) return undefined; // DIRECT/unbound: do not guess.
    let ledger, runtime;
    try {
      ledger = findBoundLedger(ctx.cwd, mainFile);
      if (!ledger) {
        if (targetsReviewer(event.input)) console.warn('advisor-reconciliation: reviewer_workflow_binding_unknown');
        return undefined;
      }
      runtime = loadWorkflowRuntime(ctx.cwd, ledger.workflow_id);
    } catch (error) {
      console.warn(`advisor-reconciliation: reviewer_workflow_binding_unknown: ${error.message}`);
      // A corrupt known workflow or two contenders for the same main session are
      // not equivalent to a DIRECT/unbound session.
      if (ledger || error.message === 'ambiguous_main_session_binding') return {
        block: true, reason: `Advisor checkpoint: workflow binding cannot be verified: ${error.message}`
      };
      return undefined;
    }
    const isReviewer = targetsReviewer(event.input);
    const mode = runtime.execution?.advisor_reconciliation?.mode;
    if (mode === 'checkpoint') {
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
        // Cheap proof check only. Never collect, fingerprint Git, or mutate the ledger.
        const verdict = dispatchCheckpointVerdict(ctx.cwd, ledger, runtime);
        if (verdict.status === 'blocked') return {
          block: true, reason: `Advisor checkpoint: ${verdict.problems.slice(0, 4).join(', ')}. Run advisor-reconcile reconcile/decide or repair the review evidence.`
        };
      }
    }
    if (!isReviewer) return undefined;
    if (typeof event.toolCallId !== 'string' || !event.toolCallId.trim()) {
      console.warn('advisor-reconciliation: reviewer_dispatch_identity_unknown');
      return undefined;
    }
    if (runtime.status !== 'running' || !REVIEW_STATES.has(runtime.current_state)) {
      console.warn('advisor-reconciliation: reviewer_workflow_binding_unknown: review_state_not_active');
      return undefined;
    }
    reviewerCalls.set(event.toolCallId, {
      root: ctx.cwd, workflowId: ledger.workflow_id, mainFile,
      reviewState: runtime.current_state, reviewCycle: runtime.execution?.review_cycle
    });
    if (reviewerCalls.size > 64) reviewerCalls.delete(reviewerCalls.keys().next().value);
    return undefined;
  });

  pi.events?.on?.('task:subagent:lifecycle', event => {
    if (event?.agent !== 'code_reviewer' || !['completed', 'failed', 'aborted'].includes(event.status)) return;
    const binding = reviewerCalls.get(event.parentToolCallId);
    if (!binding) {
      console.warn('advisor-reconciliation: reviewer_completion_unmatched_parent_call');
      return;
    }
    try {
      const ledger = findBoundLedger(binding.root, binding.mainFile);
      if (!ledger || ledger.workflow_id !== binding.workflowId) throw new Error('workflow_binding_changed');
      const result = recordReviewerLifecycle(ledger, binding.reviewState, event, binding.reviewCycle);
      if (result.changed) saveLedger(binding.root, ledger);
      if (result.status === 'conflict' || result.status === 'failed')
        console.warn(`advisor-reconciliation: reviewer_${result.status} workflow=${binding.workflowId}`);
    } catch (error) {
      console.warn(`advisor-reconciliation: reviewer_marker_not_saved: ${error.message}`);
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
