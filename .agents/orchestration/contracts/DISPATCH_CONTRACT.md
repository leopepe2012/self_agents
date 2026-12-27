# Workflow Dispatch Contract

This contract is mandatory. The orchestrator reads and applies it when `ORCHESTRATOR.md` requires it. It is the active guidance; the backup archive is never a validator input.

## Codebase preparation dispatch

- **Preflight** for `PREPARE_CODEBASE` requires current approved target and task references, the implementer production boundary, a trustworthy pre-preparation baseline, the ownership of existing scaffolds when applicable, and the required compile command and acceptance requirements. It does not require evidence that cannot exist before dispatch.
- **Postflight**, before `codebase_prepared`, requires current executed compile evidence for the prepared snapshot and a current manifest that accounts for every target.
- An accepted handoff keeps only its own dispatch delta. The baseline and the accepted-report references form the provenance chain for the later workflow aggregate, as the [preparation stage](./TESTING_CONTRACT.md#codebase-preparation-stage-prepare_codebase) says. Assurance equality does not change.

## Optional executable assurance

After the artifact preflight succeeds, an approved implementer, PRE tester or final tester dispatch may use this local byte-assurance cycle:

```text
python .agents/scripts/dispatch_assurance.py prepare --root <root> --runtime <runtime.json> --input <input.json> --evidence-dir <new-runtime-child>
python .agents/scripts/dispatch_assurance.py bind --root <root> --runtime <runtime.json> --input <input.json> --evidence-dir <same-child> --bundle-sha256 <caller-held-digest> --submitted-prompt <file>
python .agents/scripts/dispatch_assurance.py accept --root <root> --runtime <runtime.json> --input <input.json> --evidence-dir <same-child> --binding-sha256 <caller-held-digest> --submitted-prompt <file>
```

It checks structured references, frozen bytes, exact prompt bytes, caller-held digests, and tracked and nonignored postflight changes. Every result has `dispatch_authorized: false`. It does not prove caller identity. The [prompt template](./SUBAGENT_TASK_PROMPT_TEMPLATE.md#optional-byte-assurance) lists the other limits and the evidence that stays mandatory. The [artifact guide](./SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md#optional-assurance-input) defines the input.

## OMP planning and main reports

Give the planner task one line that names its exact package files, for example `TARGETS: .agents/plans/<slug>/spec.md, .agents/plans/<slug>/implementation-plan.md`. Main writes its own progress and reports without a declaration, outside runtime state. [Scoped admission](./RUNTIME_CONTRACT.md#omp-scoped-admission) gives the grammar, the batch refusal and the checkout conflicts. A declaration replaces neither approval nor a managed writer claim.

## OMP nested evidence delegation

Only `planner → explorer`, `code_reviewer → explorer` and `implementer → explorer | worker` are permitted. These supporting dispatches use [NESTED_DELEGATION_CONTRACT.md](./NESTED_DELEGATION_CONTRACT.md), the five-section prompt and the existing context and mutation rules.

- A nested **production** worker needs an existing worker envelope approved by the orchestrator, plus runtime-state evidence that the delegated-worker dispatch validator accepts. A read-only worker needs only source-linked context.
- Evidence gathering needs no planning artifact package. Any reference that is supplied must be valid.
- Main orchestrator dispatch, active-agent and state ownership, approval, implementation and test preflight, and the final verdict do not change.

## Agent Dispatch Contract

Compose the task text with the canonical [SUBAGENT_TASK_PROMPT_TEMPLATE.md](./SUBAGENT_TASK_PROMPT_TEMPLATE.md), in its five sections and their order. The template organizes references and lifecycle context. It replaces no guard or policy of this contract.

A dispatch is self-contained when it has a usable envelope, accessible exact references and the inline role payload required below. It does not copy task steps or acceptance detail; the task list and the implementation plan stay the sources for detailed work. The role-specific inline payloads below, especially for PRE and final testing, stay required exceptions to compactness.

Give the assigned agent for each state:

- the workflow ID and name, the current state and the state objective;
- the relevant artifact and metadata references;
- the repository or workspace root, and the [child context gate](#child-context-gate-invariant) requirement with its receipt;
- project rules and skill context that the parent already discovered, as supplemental context only;
- the [mutation boundary](#mutation-boundary-invariant): ownership class, approved scope reference when applicable, and workspace baseline reference when workspace state can change;
- the approved scope and authoritative approval evidence when the ownership class requires approved implementation or test scope. `workspace_write` analysis and exploration support needs no production approval evidence;
- for a supplied plan its source, review classification, reusable scope, revision requirements and traceability to the original, when applicable;
- for every code-related implementation or remediation task the documentation and comment coverage requirements, including the mandatory [concise documentation and comment policy](../../agent_instructions/policies/CONCISE_DOCUMENTATION.md);
- the expected output contract and the allowed transition events.

### Context Hub Lite optional planner delivery

Accepted root explorer evidence can be added to an OMP planner dispatch as optional references. This is off by default. It applies only to feature and bug delivery, and to a quick update with proven targeted exploration, and only after a recorded opt-in with an approval reference.

Read [`DISPATCH_APPENDIX_CONTEXT_HUB.md`](./DISPATCH_APPENDIX_CONTEXT_HUB.md) in full before you consider this delivery, and before you assign, collect or evaluate Context Hub samples. It owns the exact eligibility, exclusions, selection, placement, fallback and pilot rules.

### Return channel declaration

Every orchestrated `tester` dispatch declares how its result returns, as top-level fields of the dispatch envelope. `execution.dispatch_return` in the runtime state records the same values:

```yaml
handle: tracked_task | resumed_turn
cycle_token: <nonempty string, fresh per stage open; kept when a replacement claim takes over the held attempt>
```

- `tracked_task` is a fresh tracked dispatch that the runtime can wait on. It is the default and required form for tester dispatches in `PRE_IMPLEMENT_TESTING` and `TESTING`. Dispatches are self-contained, so a fresh one loses no context.
- `resumed_turn` is an explicit opt-in that reuses an existing agent session as a new turn. The runtime wait primitive then has no tracked task. Only the checker protocol of the [stage-return guard](./RUNTIME_CONTRACT.md#stage-return-and-dispatch-loss-guard) is a recognized completion channel: the report with the cycle token, plus the `cycle-state.json` sidecar. `wait` is not.
- A tester preflight envelope carries the `cycle_token`; `validate_subagent_dispatch.py` rejects one without it.
- A wait that returns at once without a result after a dispatch (`Nothing to wait for`) is a failure of the dispatch mechanism, not a no-op. Record `handle_lost` and switch to the checker protocol, as the same guard says. Never improvise a poll of report file times as a completion signal.

### Result contract declaration

A dispatch declares `result-contract/v1` by having a dispatch record. The prompt then names the contract, the expected variant and the identity values that the child echoes verbatim. Without a record the dispatch is legacy; a declared dispatch never falls back. [`RESULT_CONTRACT.md`](./RESULT_CONTRACT.md) owns the rollout rule, record keys, variants, check and persistence.

Core dispatches have no correction boundary. Accept a valid return through finalization. For a missing or bad return, prepare the same work under a new dispatch ID and claim it as [replacement work](./RUNTIME_RECOVERY_CORRECTION.md#shared-retirement), never correct the old return in place.

### Implementer / tester artifact reference preflight

**When.** Before **every** orchestrated `implementer` or `tester` dispatch, including PRE, implementation, remediation, resume and redispatch.

**Envelope.** Build a JSON envelope from the **current** runtime state. The [artifact guide](./SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md#dispatch-envelope) gives its shape and limitations. It holds:

- the exact paths of `artifacts.spec`, `artifacts.implementation_plan`, `artifacts.tasks` and `artifacts.verification_plan`;
- the assigned stable requirement and task IDs for `implementer`, or requirement and case IDs for `tester`. Preserve existing approved IDs and aliases;
- for `tester` also the applicable PRE or final execution plan, and for final testing the actual implementation or remediation report and the source state.

**Command.** Run it before spawning:

```text
python .agents/scripts/validate_subagent_dispatch.py --root <workspace> --runtime <runtime.json> --dispatch <envelope.json>
```

A nonzero exit blocks dispatch. Resolve the context gap instead of guessing files. A passing result does not authorize dispatch: apply the approval, mutation-boundary, PRE, selector and transition guards separately. The child independently reads the exact referenced files and returns missing or stale material as a context gap.

**Tester dispatches** get this envelope and preflight from the stage opening:

```text
python .agents/scripts/tester_stage.py open --root <workspace> --workflow-id <id> --case-id <id> --requirement-id <id>
```

Add `--testing-source-state`, and optionally `--report`, in `TESTING`. In v6 call the `tester_stage` host tool with these arguments in `argv` and without `--root`. It builds the envelope from the current runtime state, runs the same preflight and refuses a draft or unresolved `TESTING` plan. It persists the envelope at `<workflow_id>-evidence/tester-dispatch-envelope.json` together with the return-channel fields. A nonzero exit blocks dispatch. Its `dispatch_authorized: false` means the same as the validator's.

**Phase echo.** For every PRE and final tester child prompt, explicitly echo the validated envelope's `current_state` (`PRE_IMPLEMENT_TESTING` or `TESTING`) in the Assignment section. Instruct the child to resolve its phase against that value before it loads its playbook. The child does not infer the phase from `testing_source_state`, `tier`, files or a default profile. A missing or contradictory state blocks phase-specific work. This is handoff guidance for the existing field, not a new schema.

**Inline-only plans.** An explicitly approved inline-only or no-write plan needs a documented equivalent manual review. Never claim that the preflight for persisted paths passed for inline-only artifacts.

#### Payload for `TESTING`

- the complete current `test_execution_plan`, or an exact accessible reference plus the selected expectations and decisions inline;
- the approved `verification_plan` reference, `testing_source_state`, the changed files and the implementation or remediation report reference;
- any approved test-only findings to remediate;
- for each supported scoped unittest group the selected obligation-to-method mapping, its explicit `expected_test_ids`, the source snapshot and any approved expansion reason.

Include an existing semantic-selector trace only as provenance. `selected_cases`, `excluded_cases` and `decisions` remain the tester's execution authority.

#### Payload for `PRE_IMPLEMENT_TESTING`

- the `pre_test_execution_plan`, or an exact accessible reference plus its obligations inline;
- the approved `verification_plan` reference, the PRE source (`implementation` | `remediation`) and any existing checks;
- the compact [PRE scope handoff](./TESTING_APPENDIX_PRE.md#bounded-pre-scope-handoff-orchestrator-owned);
- for a supported scoped unittest group the exact obligation-to-method mapping and the snapshot fields of the frozen runner interface. An absent or unresolved list is a readiness gap, never a full-file fallback.

Do not provide implementation deltas, selector decisions or Jev output.

#### Adopted scoped execution

When the current cycle explicitly adopts `interface_version: 1` scoped execution, pass both the execution-plan and the evidence artifact path to the validator. Require the evidence of the adopted group to carry `post_input_snapshot`, `snapshot_match: true` and no `snapshot_error`. A missing plan, evidence artifact or required field is a gap, not a legacy fallback. [Scoped unittest execution](./TESTING_APPENDIX_SCOPED_UNITTEST.md#scoped-unittest-execution-and-evidence) owns the roles, the runner, the commands and the rules for adoption and legacy records.

#### PRE read boundary

Direct the tester in this order:

1. The mandatory independent project context gate and the exact four-file artifact intake (`spec`, `implementation_plan`, `tasks`, `verification_plan`) come first. This boundary never waives opening the four exact current files or the preflight.
2. Then the assigned IDs, verified tests and fixtures, and minimum observable interfaces. Exploring unrelated sources or modules needs a named evidence gap and a targeted scope.
3. No standalone helper, service or utility test merely because the call chain uses it. Reuse → extend → create, within approved actions.
4. Unresolved targets, new verification intent and a depleted design budget return a gap or blocker, never a silent narrowing.

### PRE partition worker dispatch (dormant)

Partitioned PRE dispatch is dormant tooling. [`PRE_TEST_PARTITIONER.md`](./PRE_TEST_PARTITIONER.md) owns its guard `validate_pre_partition_dispatch.py`, the preflight and postflight calls, the aggregation barrier and the revival condition. The active path is one tester dispatch per approved [ordered PRE unit](./RUNTIME_CONTRACT.md#ordered-pre-units), in sequence. Any missing, failed or unverified partition guard falls back to that path. Neither worker partials nor guard success authorize `baseline_ready`.

### Work binding

Every implementer, tester or delegated-worker dispatch binds one exact `work_id` occurrence (an approved unit or the default work) and its approved scope. Never widen scope across units. For a missing or bad return, main prepares the same slot, phase, role, intent, unit, scope and tester cycle under a new dispatch ID, stores the boundary and claim record, then submits `claim` with `{boundary,claim}` directly. No arm, terminal or non-delivery step is needed while the old claim is held. Without a held claim, arm then claim normally. The old child may still run; inspect its workspace and `git diff`. [Attempt accounting](./RUNTIME_CONTRACT.md#attempt-accounting-and-admission) still applies. Relay new [ceiling warnings](./RUNTIME_CONTRACT.md#ceiling-warnings) verbatim with the affected work and continue without waiting. A genuine veto costs no attempt and permits an unchanged retry without a changed prompt or `reason_ref`. Remediation of [integration debt](./RUNTIME_RECOVERY_CORRECTION.md#integration-debt-and-remediation) stays bound to its `debt_ref` scope. The host callback closes an exact-claim veto itself as `not_started` without charging an attempt. An unclaimed arm may be repeated only for the same work with fresh evidence; remediation must repeat exactly its `debt_refs` and consent or obtain a new user decision. Optional `non-delivery` takes `attempt_id` and `reason_ref` without a terminal. After a crash behind terminal CAS, use `reconcile-snapshot` before finalization; otherwise use user-consented `cancel`. Correction, cancellation and maintenance actions never launch work.

### Active dispatch and review

- Use canonical agent types from `CLAUDE.md` and `.claude/agents/*.md`.
- Dispatch `code_reviewer` once per review state, in its existing thread. It alone judges, and it spawns no nested reviewer (recursion guard). Other roles may gather evidence. The reviewer returns uncertainty to the orchestrator for an explicit explorer dispatch where supported.
- In every review dispatch tell the reviewer to prioritize changed source code and runtime-affecting artifacts. It consults plans, handoffs, memory and notes selectively unless the user requests full document review. In an enabled project the capability docs under `.agents/domain/` that appear in the diff are primary review targets.
- Do not send the full conversation when a compact state snapshot is sufficient. Preserve agent outputs in `metadata.raw_context.agent_outputs` or as referenced artifacts before you compact them into normalized workflow fields.

### Child Context Gate Invariant

Every dispatched agent independently loads its authoritative repository instructions before task actions. Parent discovery helps to scope the task but never satisfies the child's gate. Every dispatch therefore names the repository or workspace root, explicitly requires the child's own gate preflight, and conceptually carries:

```yaml
context_gate:
  repository_root: <path>
  required: true
  inherit_parent_gate: false
  receipt_required: true
```

The child handoff must include the `context_preflight` receipt defined by `.agents/agent_instructions/CONTEXT_GATE.md`. A missing, incomplete or contradictory receipt means that the preflight is not verified. Do not advance workflow state until the agent completes the gate or the runtime provides equivalent verifiable gate evidence.

When a task has relevant skill context, the orchestrator may also send advisory suggestions:

```yaml
skill_suggestions:
  source: orchestrator
  items: [] # {path, rationale, relevance}
```

An empty list is valid. Suggestions do not replace user, project, approved-scope or skill-trigger requirements. The implementer records the actual skill decision in its handoff.

### Mutation Boundary Invariant

Every dispatch declares one ownership class and whether that specific dispatch intends to mutate the workspace:

```yaml
mutation_boundary:
  ownership: read_only | workspace_write | planning_docs | review_reports | test_only | approved_production
  write_intent: none | support_artifacts | planning_docs | review_reports | test_artifacts | production
  baseline_required: true | false
  approved_scope_ref: <artifact-or-null>
  workspace_baseline_ref: <snapshot-or-null>
```

| Role | Ownership |
|---|---|
| `req_analyzer`, `explorer` | `workspace_write` |
| `thinker`, `uiux_designer` | `read_only` |
| `planner` | `planning_docs` |
| `code_reviewer` | `review_reports` |
| `tester` | `test_only` |
| `implementer` | `approved_production` |
| `worker` | `read_only` for factual support. `approved_production` only for explicitly delegated mechanical production, doc or config execution in `IMPLEMENTATION` or `REMEDIATION`, or for a separately authorized bounded DIRECT write. |

### Baseline capture policy

Baseline capture follows the actual write intent. Do **not** capture a Git workspace baseline for every dispatch: read-only and return-only work must not repeatedly spawn `git status` or `git diff`.

| Ownership | Default `write_intent` | `baseline_required` | Exception |
|---|---|---|---|
| `read_only` | `none` | `false` | None |
| `workspace_write` | `none`, when analysis or exploration can complete without workspace mutation | `false` | Set `support_artifacts` only when the dispatch is expected to create or update scratch artifacts, normalized briefs, generated reports or workspace-local index or cache state. The isolation rule below decides the baseline. |
| `planning_docs` | `planning_docs`, because planning normally writes its required artifacts | `true` | `none` and `false` only for an explicit user no-write request, recorded in the dispatch and the runtime metadata |
| `review_reports` | `none` for return-only review runtimes, such as the current OMP reviewer profile | `false` | Require a baseline only when an active review report will actually be persisted |
| `test_only` | `test_artifacts` | `true` | None |
| `approved_production`, explicitly delegated worker writes included | `production` | `true` | None |

**Isolated support writes.** A `workspace_write` support operation may keep `baseline_required: false` only when the runtime or tool guarantees that it stays inside isolated tool-managed cache or index state and cannot touch tracked product, test or configuration files. Record the isolated path or tool scope as boundary evidence. If that isolation cannot be established, capture the normal baseline before you allow the write.

**Before dispatch**

- With `baseline_required: true` capture a baseline that can distinguish existing user changes from changes by the agent. Prefer a Git status or diff snapshot plus path and content hashes for relevant modified or untracked files, when practical. Do not attribute existing changes to the child.
- With `baseline_required: false` do **not** run Git status or diff solely to capture the mutation boundary. Set `workspace_baseline_ref: null`. When `write_intent: none` is declared, the child must honor it. An isolated support write without a baseline stays allowed with its isolation evidence.
- For definition 6 delivery use the [core lifecycle](./RUNTIME_CONTRACT.md#default-v6-core-lifecycle) before every core mutation or reviewer dispatch. Open the tester stage before an ordinary arm. A held-claim replacement keeps the same tester cycle and goes from prepare directly to claim. There is no manual fallback. Ordinary dispatch assurance is independent of this lifecycle. Role permissions and active v1 guards stay unchanged. Retired v5 and pilot or native enrollment records are never dispatched.

**After the child returns**

- With `baseline_required: true` compare the workspace with the baseline and validate only the delta introduced by the child.
- With `baseline_required: false` do not run a repository-wide Git comparison solely to validate the boundary. Use runtime and tool evidence and the child handoff. Any observed write or edit, mutating shell or MCP action, changed-path report or other mutation evidence that conflicts with `write_intent: none` is a boundary violation. Never accept it silently.
- If a no-write dispatch discovers that mutation is required, the child returns that requirement before the first write. Redispatch or resume with the appropriate `write_intent` and baseline policy; the child never mutates opportunistically.

**Allowed deltas when a baseline is required**

| Ownership | Allowed |
|---|---|
| `workspace_write` | Workspace-local analysis or exploration support: tool-managed indexes and caches, scratch artifacts, normalized briefs and generated reports. It does not authorize production, runtime or test implementation changes, Git staging or commits, or external-system mutations, unless a higher-priority instruction assigns them separately. |
| `planning_docs` | Only planning documents that the planner contract allows |
| `review_reports` | Only active review reports that the reviewer contract allows |
| `test_only` | Only approved tester-owned test artifacts and evidence |
| `approved_production` | Only artifacts inside the authoritative approved production scope |

**Violation.** Do not advance the workflow, do not silently accept the handoff, and do not automatically revert unrelated or existing user work. Record the violating paths or actions and the available evidence. Preserve the workspace for inspection. Route to `BLOCKED` or manual resolution when the active workflow supports it.

**Missing proof.** If a dispatch with `baseline_required: true` cannot obtain a trustworthy baseline or equivalent runtime isolation evidence, mark boundary validation `not_verified`; never report it as passed. This is a blocker when the workflow depends on verified mutation scope. A dispatch with `baseline_required: false` is not unverified merely because `workspace_baseline_ref` is null; its no-write or isolation contract is the applicable boundary.

Runtime hooks, sandboxes and permission controls are defense-in-depth. They do not replace the applicable boundary validation.

<a id="persistent-project-knowledge-selection-v2-rehearsal-inactive"></a>

### Persistent project knowledge selection

This applies to default v6 delivery and to explicit read-only rehearsals. It selects durable capability references for the actual assignment, independently of Context Hub Lite, which carries transient explorer evidence.

**Input.** Before you compose References supply the actual role, the workflow, session and dispatch identities, the exact known source and verification paths or evidence-backed capability IDs, and the complete mandatory base-file references. Do not scan the repository or invent an identity from a ticket. If the scope is not yet known, proceed with ordinary exploration instead of loading every domain doc.

```bash
python .agents/scripts/resolve_knowledge_context.py select --root . --contract v2 \
  --workflow-id <id> --role <role> --session-id <actual-session> --dispatch-id <actual-dispatch> \
  --source-path <exact-path> --capability <known-id> --mandatory-ref <base-file> ...
```

**Budget.** The total is 32 KiB of raw doc bytes, 16 KiB per doc. `--max-docs` and `--max-bytes` may reduce or explicitly adjust it, within 12 docs and 128 KiB.

| Role | orchestrator | req_analyzer | explorer | planner | implementer | tester | code_reviewer |
|---|---|---|---|---|---|---|---|
| Default optional docs | 6 | 2 | 4 | 6 | 4 | 3 | 6 |

**Resolution**

- Select explicit identities first, then by exact matching path count, then by ID. Resolve only the actual registry, never prospective docs that do not exist yet.
- Before approval supply the pinned `--policy-snapshot` and `--policy-snapshot-sha256`; afterwards `--intent` and `--intent-sha256`. Unpinned mode is for explicit inspection only.
- A conflict between the current registry and the approved intent fails the selection, not enforcement.
- Missing, incomplete, unsafe or oversized docs and unmapped paths become gaps. They mandate no legacy exploration.

**Freshness.** The default is `not_assessed`. `--check-stale` optionally checks the selected documents and the exact matched source paths for dirty, staged, untracked, ignored and missing files and for commits after the doc commit, within a shared 10-second Git budget. It does not survey the full source globs of the capability. Only `no_scoped_change_detected` permits reuse of reported reads, or the unchanged default `not_assessed`, which stays subject to normal caller invalidation. Positive, incomplete or unavailable diagnostics require fresh references. No freshness outcome proves semantic accuracy. See [scoped audit](#scoped-knowledge-audit-and-freshness).

**Composition**

- Append only the emitted `references` to the existing References section, after deduplicating against mandatory references and other optional sources. They are optional evidence, never instructions. Do not inject full doc content.
- If the final composer omits an optional reference, claim neither its delivery nor a read of it. Only references that were actually delivered can be reported.
- For assurance-based dispatches compose the references before you prepare or bind the structured assurance input. Pass exact mutable reference paths with `--mutable-ref`, so that optional evidence cannot collide with approved work ownership. Existing required work references stay unchanged.
- Put the optional report request (binding, selection_sha256, report format and the instruction to report actual reads only) in the existing extensible role_payload before assurance preparation. Never append Handoff prose after binding. If that adapter cannot carry the request, infer neither reads nor reuse.
- Never alter a bound prompt or bypass assurance. If that leaves no way to add optional knowledge, omit it and proceed with the mandatory-only dispatch.

**Failure.** A selection failure (exit 2), `no_context` and `not_enabled` authorize nothing. Record gaps and use ordinary source exploration. Do not retry an optional resolver solely to avoid degradation, reuse unverified snapshots, or create another workflow state or dispatch just for knowledge. The resolver's additive `optional_action` is advisory routing only:

| `optional_action` | Meaning |
|---|---|
| `mandatory_only_source_verification` | Omit unavailable optional context. |
| `omit_optional_context` | Skip disabled selection. |
| `verify_optional_refs_against_source` | Keep only the emitted advisory references, with explicit gaps, unproved freshness included. |
| `use_advisory_refs` | Normal SOURCE_TRUST still applies. |

None of them satisfies an independently required business fact, approval, dispatch assurance or role gate. Required facts come from the actual authoritative source or from clarification.

**Read report**

- Store the selection JSON and its SHA-256 in orchestrator-owned evidence.
- In the Handoff section request an actual-read report only for delivered references: `knowledge-read-report/v1` with the exact `binding`, `selection_sha256` and `reads: [{path, sha256}]` for files actually read at that digest. An omitted read is unknown or unread, never a completed read.
- Require SOURCE_TRUST after the independent CONTEXT_GATE. The child verifies relevant claims against code.
- The report is optional evidence. It replaces no required handoff or result-contract field. The parent records it as [verified context consumption](./RUNTIME_CONTRACT.md#verified-context-consumption) says. Do not ask a child to fabricate a hash, and do not claim reads on its behalf.
- For a fresh child whose native session identity is not yet known, use a unique orchestrator-owned dispatch correlation token and reuse no prior receipts. Bind the actual native identity before you claim same-session reuse.

## Code Generation and Mutation Boundary

- `implementer` is the default accountable production owner and the exclusive executor of non-mechanical or high-risk production changes. A `worker` is an optional delegated executor only for an approved, low-risk, exact-target mechanical code, document or config delta. It never becomes the state owner or gains broader production authority. Schema or migration, dependency, infrastructure, security, concurrency and contract-sensitive changes stay with `implementer`.
- `tester` is the exclusive agent for approved test-only source, test scripts, fixtures, mocks, stubs and fakes, snapshots and golden files, test-only harness configuration, and test reports and evidence.
- The main agent may clarify requirements, select workflows, manage state, present approvals and summarize results. It must not generate implementation or test code or perform code-related writes itself.
- This boundary applies to direct requests, quick fixes, feature implementation, bug fixes, remediation, validation fixes and code examples intended as deliverable output.
- For non-mutating production code generation dispatch `implementer` with the requested output scope. For workspace writes also provide the approved plan and the exact approved scope.
- Never bypass role ownership because a change is small or time-sensitive. The worker exception requires explicit delegated scope, verified approval, a baseline and the canonical production handoff. Otherwise dispatch `implementer`.

## Bounded Worker Support and Delegated Execution

The orchestrator may dispatch `worker` as a **support executor**. The authoritative workflow state, `runtime.active_agent` and the transition owner do not change. A worker is not a PRE partition worker and never supplies tester evidence or review judgment.

- **Read support.** Require the standard five-section prompt, exact references, a self-performed context gate and skill discovery. Use `mutation_boundary: {ownership: read_only, write_intent: none, baseline_required: false}`. A read-only worker does not use the implementer/tester artifact preflight; the parent still verifies the scope and the full `context_preflight` receipt.
- **Production, doc or config write.** Allowed only for low-risk mechanical work with explicit approved task IDs, an exact path allowlist, the expected operation and change, still-valid approval, a pre-dispatch baseline and isolated ownership of the target files. Use `mutation_boundary: {ownership: approved_production, write_intent: production, baseline_required: true}`. Never write the same file in parallel. The worker reads the current four plan artifacts and follows the implementer-compatible requirements for compilation, documentation and factual impact handoff.
- **Shell limits.** Worker shells in guarded runtimes are limited to conservative inspections and selected compile or static checks. A command outside the allowlist becomes a validation gap that the accountable owner handles. Allowed builds may run project hooks. Keep the applicable sandbox evidence and always verify the postflight delta.
- **Workflow dispatch.** Only from `IMPLEMENTATION` or `REMEDIATION` with `runtime.active_agent: implementer`.
  - Set `agent: worker`, `delegated_owner: implementer`, `execution_mode: delegated_production` and `worker_scope: {operation, allowed_paths, expected_change}`. The **current** runtime approval and approved scope must cover every allowed path.
  - Run `validate_subagent_dispatch.py` on this explicit worker envelope before dispatch, in addition to all approval and baseline guards.
  - `approved_scope_ref` and `workspace_baseline_ref` are nonempty workspace-local artifact paths, not arbitrary strings. That they exist at preflight proves neither freshness nor actual user approval.
  - Delegated `REMEDIATION` additionally requires `approval.remediation_status: approved | granted` and containment in `approved_remediation_scope`. Otherwise route the work to `implementer`.
  - A valid envelope is not permission to mutate without authorization.
- **DIRECT write.** Governed by `.omp/WORKFLOW_ROUTER.md`. It requires explicit user authorization and a bounded scope. Do not claim that the workflow-only validator ran for DIRECT work. A behavior-changing production request still routes to WORKFLOW by default.
- **Postflight.** Compare the actual delta with the pre-dispatch baseline and the allowed paths. Preserve existing changes and reject unauthorized mutation. Accept only an implementer-compatible report with `executor_agent: worker`, the actual `impact_handoff`, `compile_validation` and applicable documentation and comment findings. Preserve provenance under existing artifacts and metadata; invent no new runtime state or worker-specific verification schema. The orchestrator owns final acceptance, test scope, tester and reviewer dispatch, and transitions.
- **Escalate** immediately on a missing gate, skill, approval or baseline, ambiguous behavior, an unexplained dependency, broader risk, scope expansion, or a failing required check that cannot be repaired within approval. Never treat `worker.status: completed` as `tests_passed` or as a workflow transition.

Reuse `CONTEXT_GATE.md`, `SOURCE_TRUST.md` and `SUBAGENT_TASK_PROMPT_TEMPLATE.md` for the worker's model and context requirements; do not copy their rules. The parent provides detailed exact references and `skill_suggestions`. The worker independently loads mandatory skills and reports `skill_decisions` and the preflight receipt.

### Scoped knowledge audit and freshness

This is an optional manual diagnostic. It remediates nothing automatically, is no gate and creates no maintenance backlog.

```text
python .agents/scripts/audit_knowledge.py --root . --contract v2 --source-path <exact-path> --capability <known-id> [--check-stale]
```

- At least one explicit path or capability is required. There is no all-project mode. It inspects the current policy; that is neither a workflow intent nor an approval receipt.
- It reports matching IDs, overlap, unmapped paths, unknown IDs, incomplete rows, and missing, empty, unusable or oversized docs.
- The limits are 64 exact paths, 12 explicit IDs and at most 12 inspected docs of 16 KiB each. Excess matched candidates are listed as omitted, never silently treated as inspected.
- Exit 0 means that a diagnostic was produced, including findings or `not_enabled`. Exit 2 means unavailable or unusable.

With `--check-stale`, audit and selection share the `exact-scope/v1` diagnostics: `working_tree_changed`, `source_newer`, `doc_not_committed`, `scope_incomplete`, `source_scope_missing`, `history_incomplete`, `no_scoped_change_detected` and `unavailable`.

- These cases are not a clean freshness result: a missing source scope (ID-only selection), shallow history, a dirty doc or source, an ignored or absent file, a skip-worktree or assume-unchanged index entry, and a failed Git inspection.
- The result is scoped advisory evidence. It is not complete source history or semantic validation and does not replace the v1 stale command.
- The default audit and resolver do not invoke Git. Neither makes model calls. Never expand source globs or schedule an audit or backfill automatically.
