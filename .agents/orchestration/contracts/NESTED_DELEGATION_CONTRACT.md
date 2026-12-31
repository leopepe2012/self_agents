# OMP Nested Delegation Contract

> Scope: OMP implementation first. Claude Code / Codex CLI are deferred. This contract extends, not replaces, DISPATCH_CONTRACT.md, CONTEXT_GATE.md and existing role instructions. Runtime certification is deferred by user decision.

## Policy

- Allowed parent-to-child pairs: `planner → explorer`, `code_reviewer → explorer`, and `implementer → explorer | worker` only. Other nested pairs are denied, including every child-of-child delegation.
- At most **two** reserved/active children in total **per parent invocation**, shared by explorer and worker (not two per child type). The third is **rejected** (never queued or automatically retried from stale authorization); root orchestrator dispatch is not subject to this nested quota. Native OMP session maxConcurrency stays independently effective.
- Parent owns the plan, final review verdict, or implementation handoff. Explorer only supplies factual source evidence; worker supplies bounded read-only support or explicitly approved, exact-target mechanical production changes. No workflow state, approval, testing/implementation ownership or review judgment is delegated.
- No planning files are required before explorer or read-only worker support runs; write-capable worker requires the current four planning artifacts. The current user request/normalized requirements or exact review scope is sufficient source authority. Explicit artifact references, when supplied, must point to existing safe nonempty workspace files.
- The child runs independent `CONTEXT_GATE.md`/`SOURCE_TRUST.md` preflight and returns `context_preflight`, verified findings, references and unknowns.

## OMP task invocation

Use the built-in task tool with a **unique named** item using a permitted child role (explorer or worker), `solutionSpace`, `task` containing the five standard section headings (Assignment, References, Scope and constraints, Completion and verification, Handoff), and **no `tools` field** in the invocation. OMP's `task.tools` is reserved for **parent eval-kernel-defined custom tools**, not the child's built-in tools. **OMP `task.batch` is enabled:** every nested `task` call MUST contain a nonempty shared top-level `context` and nonempty `tasks[]`, including calls spawning exactly one child. Put `name`, `agent`, `solutionSpace` and `task` under each `tasks[]` item, never at the top level. The nested guard rejects the legacy flat shape before OMP reports `Missing tasks`. The mandatory embedded JSON envelope is surrounded by the exact marker strings below.

```text
NESTED_DELEGATION_ENVELOPE_BEGIN
{
  "protocol": "nested-delegation/v1",
  "delegation_id": "nd-explore-consumers-01",
  "parent": { "role": "planner", "id": "<actual ctx.agent.id>" },
  "child": { "role": "explorer" },
  "source": { "kind": "request", "reference": "Current user request/normalized requirement source" },
  "context": {
    "repository_root": ".",
    "requirements": ["Trace confirmed consumer dependencies"],
    "artifact_refs": []
  },
  "mutation_boundary": {
    "ownership": "workspace_write",
    "write_intent": "none",
    "baseline_required": false,
    "allowed_paths": []
  },
  "handoff": { "context_preflight": true, "evidence_refs": true }
}
NESTED_DELEGATION_ENVELOPE_END
```

**OMP batch invocation example (replace the placeholder task with all five sections and the complete JSON envelope):**

```json
{
  "context": "Original request, repository root and shared constraints. Independent context preflight required.",
  "tasks": [
    {
      "name": "inspect_consumers",
      "agent": "explorer",
      "solutionSpace": "Trace consumers and dependencies within assigned scope",
      "task": "Assignment: ... References: ... Scope and constraints: ... Completion and verification: ... Handoff: ... NESTED_DELEGATION_ENVELOPE_BEGIN ... NESTED_DELEGATION_ENVELOPE_END"
    }
  ]
}
```

The JSON envelope must appear as raw text in **each item's** actual `task` prompt (not inside a Markdown code fence). Shared `context` is additional background and does not replace the per-child envelope. For reviewer tasks use `source.kind: review`, `parent.role: code_reviewer`, the actual parent invocation ID (supplied in a hidden `before_agent_start` identity reminder) and a concrete diff/review scope. The task `name` must equal `delegation_id` (the short requested name); OMP assigns the actual depth-2 runtime ID as `<parent.id>.<delegation_id>`. Admission `spawnKey`, child `ctx.agent.id`, and lifecycle `id` must match that **prefixed** ID. Reusing a name may cause OMP to append `-2`; such collisions are rejected and require a new unique delegation name. Built-in tools such as `read`, `grep`, `glob`, `bash`, `edit`, `write`, and hidden `yield` are configured on the child's `.omp/agents/<role>.md` adapter; never list them in `task.tools`. The guard checks actual child tool calls against `mutation_boundary` (including write scope). The prompt itself carries exact questions and constraints; do not copy the entire conversation.

### Mutation boundary

**Explorer:** `none` is the default. For a scoped support write, the parent may explicitly set `write_intent: support_artifacts`, `baseline_required: true`, `workspace_baseline_ref` pointing to an **existing nonempty workspace-local baseline evidence file**, and `allowed_paths: [".agents/orchestration/runtime/nested-support/<delegation_id>"]`. The guard verifies each workspace-relative path component with `lstat`/`realpath` **before creating** the isolated support directory, rejects symlink ancestors and symlink output targets, and allows writes only to verified descendants. Nested directories must exist and pass checks before a file write. These path checks are not a filesystem-level sandbox and a malicious concurrent process can still introduce a time-of-check/time-of-use race. Nested bash remains inspection-only, and mutating MCP is not authorized. Parent must verify trustworthy pre-dispatch baseline or equivalent isolation evidence and compare actual output to authorization; a declared boolean alone is not baseline proof. New production/test/planning/review artifacts are not allowed.

Before allocating the explorer directory, the guard records its parent, host process instance and
status in the sibling `nested-support/<delegation_id>.delegation.json`, outside the explorer's writable
scope. A veto or terminal result finishes the record; a record without a directory is valid.
Support records govern explorer writes, not checkout admission.

### Implementer → Worker (OMP only)

A nested **read-only** worker uses `agent: worker`, `child.role: worker`, parent role `implementer`, and `mutation_boundary: {ownership: read_only, write_intent: none, baseline_required: false, allowed_paths: []}`. No pre-existing planning artifacts are necessary for these read-only supporting tasks. Bash remains read-only inspection.

Production writes require current **orchestrator-issued** worker dispatch evidence; the implementer cannot self-authorize. The task envelope must additionally include `worker_dispatch_ref` and `runtime_state_ref` (both safe existing workspace-local JSON files). The latter is the canonical `.agents/orchestration/runtime/<workflow_id>.json`. The nested envelope must use:

```json
{
  "child": {"role":"worker"},
  "worker_dispatch_ref": ".agents/orchestration/runtime/dispatch/worker-001.json",
  "runtime_state_ref": ".agents/orchestration/runtime/wf-1.json",
  "mutation_boundary": {
    "ownership": "approved_production",
    "write_intent": "production",
    "baseline_required": true,
    "approved_scope_ref": "path/to/approved-plan.md",
    "workspace_baseline_ref": "path/to/workspace-baseline.json",
    "allowed_paths": ["src/exact-file.ts"],
    "operation": "update",
    "expected_change": "Precisely bounded mechanical change"
  }
}
```

The JSON above illustrates *additional/changed fields* in the **full** nested envelope, not a standalone valid envelope. The referenced worker dispatch must match the same `worker_scope` and boundary, have exact assigned task/requirement IDs, contain the four current artifact references and preserve `runtime.active_agent: implementer`. The guard invokes `.agents/scripts/validate_subagent_dispatch.py` to enforce the current approved scope, execution mode, state and baseline. If Python or valid evidence is unavailable, **production spawn is denied**, while no-write worker support remains usable. The guard checks the exact path allowlist again before each `edit/write`. Restricted compile/inspection bash remains subject to existing worker shell policy and postflight remains compulsory.

Write-capable worker is allowed only for low-risk mechanical updates; migration, dependency, security, infrastructure, schema, concurrency, architectural or behavior-sensitive changes remain with implementer. Worker must not mutate tests, review verdicts, Git history, external systems, or expand scope. Parent implementer is solely responsible for resulting code quality and implementer-compatible handoff.

## Admission, lifecycle and acceptance

1. Parent task `tool_call` validates **parent-child role pair**, unique name, envelope, five prompt sections, root, source-linked requirements, optional artifact references, the role adapter's built-in tool policy and the declared mutation boundary. It rejects a supplied `task.tools` instead of allowing OMP to interpret built-in tool names as unregistered eval tools. Worker production additionally requires a passing current dispatch validator and matching runtime state.
2. `before_subagent_spawn` checks the caller is a depth-1 planner, reviewer or implementer, validates the task spawn key, and **synchronously** reserves at most two slots in its session-local ledger. All other nested paths, including eval and unvalidated names, are denied.
3. OMP `task:subagent:lifecycle` started marks the slot active; matching completed/failed/aborted with the **same parent task toolCallId** releases the named slot once. For a production worker the host must first settle that terminal; until then the slot stays taken. [Core admission](../../domain/harness/core-admission.md) gives its reservation and pre-start rules. Missing or mismatched identity retains the slot. For nonproduction children, `agent`, `index` and `sessionFile` may be absent but must not contradict known values. Unknown/missing events never free it by assumption. Terminal event `id` must match the **parent-prefixed** runtime child ID; runtime integration remains to be verified.
4. A conclusive synchronous `task` failure releases matching reservations and can also finish an active **support** allocation. The original `toolCallId` must match, along with the failed child ID for per-item results. Running or unknown async jobs and ambiguous tool errors never release a slot. Other started children require a lifecycle terminal.
5. The nested explorer/worker tool guard enforces each child role's own mutation boundary. Each support write requires the same active host record the explorer received at start, even if output files survive completion. Worker production tools are restricted to exact approved file targets and permitted compile/inspection shell. The parent independently checks the returned `context_preflight`, exact evidence refs, material gaps and actual mutations before accepting a handoff.

The structured prompt is authorization input, not independent confirmation of delivery or safe execution. Missing/inconsistent context or mutation evidence requires correction or a gap report, never an invented pass.

## Tests and runtime verification

Static: `node --test .omp/extensions/nested-delegation-guard.test.mjs`; `python .agents/scripts/validate_agent_contracts.py`; existing OMP config and workflow validators.

Deferred runtime proof: actual OMP parent ID and child name correlation, concurrent batch admission, third-spawn denial **before provider launch**, complete/fail/cancel/resume, lost terminal events, separate parent quotas, tool boundaries and support-path postflight. If the installed OMP build differs from the inspected upstream, fix the integration before claiming certification.

Revived or already-finished nested child turns do not inherit their former tool authorization: the extension clears the accepted child envelope on `agent_end` or `before_agent_start(reason: revive)`. A new task requires a fresh named parent dispatch and quota admission. This restricts tool calls; it does not prove all possible OMP resume interfaces are intercepted, which remains a runtime verification case.
