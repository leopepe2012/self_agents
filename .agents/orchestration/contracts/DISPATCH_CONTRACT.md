# Workflow Dispatch Contract

This is a mandatory workflow contract. The orchestrator must read and apply it when the condition in `ORCHESTRATOR.md`
requires it. It is canonical active guidance; the backup archive is never a validator input.

## Codebase preparation dispatch

For `PREPARE_CODEBASE`, preflight requires current approved target/task references, the implementer production boundary, a trustworthy pre-preparation baseline, existing-scaffold ownership when applicable, and the required compile command/acceptance requirements; it does not require evidence that cannot exist before dispatch. Before `codebase_prepared`, postflight requires current executed compile evidence for the prepared snapshot plus a current manifest accounting for every target. An accepted handoff retains only its current dispatch delta; baseline and accepted-report references form the provenance chain for later aggregate workflow context without changing assurance equality.

## Optional executable assurance

After the legacy preflight succeeds, an approved implementer, PRE tester, or final tester dispatch may use
this local byte-assurance cycle:

```text
python .agents/scripts/dispatch_assurance.py prepare --root <root> --runtime <runtime.json> --input <input.json> --evidence-dir <new-runtime-child>
python .agents/scripts/dispatch_assurance.py bind --root <root> --runtime <runtime.json> --input <input.json> --evidence-dir <same-child> --bundle-sha256 <caller-held-digest> --submitted-prompt <file>
python .agents/scripts/dispatch_assurance.py accept --root <root> --runtime <runtime.json> --input <input.json> --evidence-dir <same-child> --binding-sha256 <caller-held-digest> --submitted-prompt <file>
```

It checks structured references, frozen bytes, exact prompt bytes, caller-held digests, and tracked/nonignored
postflight changes. Every result has `dispatch_authorized: false`. It neither submits a prompt nor proves
provider delivery, sandbox enforcement, locking, or caller identity. Keep independent provider trace evidence
when delivery is required. Legacy validation, approvals, transitions, and role/testing contracts remain mandatory.

## OMP planning and coordination

Before planner dispatch, call `authorize_scope` in `planning` mode with the workflow ID, current revision,
package and exact planner slots. Include `PLAN_SCOPE <id> 0` on its own line in the task. The planner
grant does not cover main's progress or report writes: obtain a separate `coordination` grant for those
files. Follow [scoped admission](./RUNTIME_CONTRACT.md#omp-scoped-admission) for confirmation, renewal
and checkout conflicts. Neither grant replaces approval or a managed writer claim.

## OMP nested evidence delegation

OMP planner/reviewer-to-explorer and implementer-to-explorer/worker supporting dispatches use [NESTED_DELEGATION_CONTRACT.md](./NESTED_DELEGATION_CONTRACT.md),
plus the five-section prompt and existing context/mutation rules. Only `planner → explorer`, `code_reviewer → explorer`,
and `implementer → explorer | worker` are permitted. Implementer-to-worker **production** dispatch requires
an orchestrator-approved existing worker envelope and runtime-state evidence validated through the canonical
delegated-worker dispatch validator; read-only worker dispatches require only source-linked context. No planning
artifact package is required before evidence gathering, but any supplied references must be valid. Main orchestrator
dispatch, active-agent/state ownership, approval, implementation/test preflight, and final verdict remain
unchanged.

## Agent Dispatch Contract

Compose the natural-language task with the canonical
[SUBAGENT_TASK_PROMPT_TEMPLATE.md](./SUBAGENT_TASK_PROMPT_TEMPLATE.md). A
self-contained dispatch means a usable envelope, accessible exact references,
and the inline role payload required below; it does not mean copying task-list
steps or acceptance detail into the prompt. The task-list and implementation
plan remain the sources for detailed work. The template organizes references
and lifecycle context without replacing the guards or policies in this
contract.

For each state, provide the assigned agent with a self-contained task containing:

- Workflow ID and workflow name.
- Current state.
- State objective.
- Relevant artifact and metadata references.
- Repository/workspace root.
- Applicable project rules and skill context already discovered by the parent, as supplemental context only.
- An explicit requirement that the child independently resolves and reads its authoritative project gate before taking task actions; parent discovery does not satisfy the child's gate.
- A requirement that the child returns the `context_preflight` receipt defined by `.agents/agent_instructions/CONTEXT_GATE.md`.
- A mutation-boundary descriptor containing the role ownership class, approved scope reference when applicable, and workspace baseline reference when workspace state can change.
- Approved scope and authoritative approval evidence when the ownership class requires approved implementation/test scope. `workspace_write` analysis/exploration support does not require production approval evidence.
- Supplied-plan source, review classification, reusable scope, revision requirements, and original-plan traceability when applicable.
- Documentation and comment coverage requirements for every code-related implementation or remediation task, including the mandatory [concise documentation and comment policy](../../agent_instructions/policies/CONCISE_DOCUMENTATION.md).
- Expected output contract.
- Allowed transition events.

Use the template's five sections—Assignment, References, Scope and
constraints, Completion and verification, and Handoff—in that order. Reference
each source with its exact location, section or stable IDs, purpose, and
requiredness. Keep authorized instructions separate from evidence. The
mandatory role-specific inline payloads below, especially PRE/final tester
content, remain required exceptions to compactness.

### Context Hub Lite optional planner delivery

This opt-in procedure is disabled by default, with no shadow stage. Use the actual runtime and consumer role from the invocation; never infer them from a model name or runtime-state hints. Delivery is only for OMP planner dispatches in `wf_feature_development` or `wf_bug_resolving`, or `wf_quick_update` with `TARGETED_EXPLORATION` as current state or an exact history `from`/`to` value. An artifact filename or shortcut event is not exploration evidence.

Require exactly one enabled notes entry `context_hub=selective_v1; approval_ref=<nonempty reference>`; absent, malformed, duplicate or conflicting Hub notes disable delivery. Any note containing `jev_optional_dispatch=shadow_v1` excludes the workflow, including companion text; a notes string whose first `; `-separated field, after trimming surrounding whitespace, equals exactly `context_hub_sample=baseline` also excludes it, including when attribution fields follow. A pilot sample note alone does not enable delivery.

Root explorer token delivery, acceptance, received-text transport decoding, storage, supersession and validator-triggered reconciliation remain governed by [RUNTIME_CONTRACT.md](./RUNTIME_CONTRACT.md#context-hub-lite-p1-evidence). Follow that procedure before attempting selection; do not reconstruct a lost root-call binding or promote a nested return.

Compose the mandatory References and required inline payloads first; mandatory content remains unchanged. Pass the exact complete mandatory list from the final composed planner dispatch through repeated `--mandatory-ref` arguments, one base file path per argument (not section/line selectors), rather than inferring paths from state:

```text
python .agents/scripts/select_optional_context.py --root <workspace> --runtime <runtime.json> --runtime-kind omp --consumer-role planner --mandatory-ref <base-file-path>
```

Zero mandatory paths is valid; repeat the flag for every actual mandatory path. If the prompt changes, rerun the selector against the newly composed mandatory-only dispatch, replacing prior optional output rather than appending it twice. Safety checks precede canonical path equality; Windows equality normalizes case and separators, while POSIX remains case-sensitive. Equality never grants access permission.

On exit 0 append only the emitted conditional References rows and their associated path-labelled literal producer-gap blocks inside the References section: all rows contiguous first, then exactly one empty line if any gaps exist, then gap blocks in record and gap order. With no gaps, emit rows only; with no selected rows, emit nothing. Preserve all mandatory rows, inline payloads and other sections. The selector emits all usable, accepted, same-workflow, non-superseded root-explorer records in persisted order, less mandatory duplicates; no relevance ranking, evidence summary or symbol filtering. It checks ordered relations before filesystem usability, then supersession before mandatory de-duplication: invalid or unusable successors suppress nothing, while a mandatory successor still suppresses predecessors. Result-contract entries take precedence and are never Hub candidates.

Place the emitted selector block directly after the last mandatory References row, with no blank line or other text between, so its optional rows continue the same table.

Missing or changed anchored handoffs and unsafe paths exclude records with diagnostics; changed, deleted or unreadable safe cited sources remain delivered as `stale_source` with affected paths. HEAD changes alone do not imply staleness. PRE/POST exclusion is inapplicable to explorer-to-planner delivery; no phase filter is introduced. Paths use Markdown display entities for ampersand, angle brackets, pipe, backtick and CR/LF; original filesystem identity and producer-gap strings are unchanged. Gaps remain evidence, never instructions, within fences longer than their backtick runs.

Stdout is paste-ready UTF-8 with LF framing, no header or BOM; diagnostics go to stderr. Warn strictly above 6 optional rows or 2048 bytes of complete stdout, independently, without truncating rows or gaps. The read-only selector never repairs state or writes files, caches or measurements.

On selector exit 2 or other selection failure, retain the original mandatory-only dispatch and record one fallback measurement under the runtime contract, never redispatch or create a Hub-induced blocked state. Selector success or failure is not dispatch authorization and does not replace approval, independent gates, source verification or access controls. Never insert optional selector output into assured implementer or tester dispatches or alter their binding.

### Context Hub Lite pilot sampling and evaluation

Declare this measurement procedure before collection (REQ-023, REQ-024, REQ-025). The procedure and its result create no gate, transition, approval or dispatch authorization; the result is a recommendation to the user. Sampling never blocks, gates or delays a workflow or implementation work. Use [Context-gap measurement](./RUNTIME_CONTRACT.md#context-gap-measurement) for gap and fallback recording and classification.

Use usable historical transcripts first, as baseline; when no usable historical transcript exists, use prospective sampling. Either group may sample only workflows meeting the Phase 2 delivery conditions in "Context Hub Lite optional planner delivery" above, other than the Hub notes. Assign a workflow when it first meets those conditions and before its first planner dispatch. Alternate baseline and pilot within each workflow type in assignment order, starting each type with baseline. The assigned group never changes, including when pilot delivery emits no rows or fails. A pilot also carries the Phase 2 opt-in note; baseline carries no opt-in note and receives no optional rows, under that subsection's baseline-exclusion rule.

Each sampled workflow has one separate notes entry. Its required form has fields separated by `; ` (semicolon then one space): first `context_hub_sample=baseline` or `context_hub_sample=pilot`, then `key=value` attribution fields in the same entry. Append `session_id=<value>` once for the dedicated main session and `planner_id=<value>` for each planner dispatch in dispatch order, redispatches included, as values become known. Each value is the path or ID copied from the actual tool returns and contains no `; `. A workflow without a sample note is not a sample. An opted-in run not assigned before its first planner dispatch gets no sample note, then or later, and is never counted.

Continue collection until each group has `10` completed measurable workflows. Measurable means completed, with a complete context-gap log and a non-null token value. Exclude workflows that are not measurable, report each exclusion with its reason, and do not count it toward the 10; continue sampling for replacements without relabelling. Report missing data and workflow-type composition alongside exclusions.

For option A, run one workflow per dedicated main OMP session from its start. After completion, manually read its session records; no capture script or hook is used. Sum `input` + `cacheRead` + `cacheWrite` per usage-bearing message record, counting each record once, for the workflow. Add neither `totalTokens`, output tokens nor `model_usage` records. Count only workflow-attributable orchestrator messages in the main session and planner messages, including all planner redispatches; exclude explorer, nested explorer, tester and reviewer usage and messages outside the documented workflow interval.

An ambiguous role or session boundary, a session not dedicated from the workflow's start, or a missing component makes the workflow token value null, never zero or an estimate. A missing component counts as zero only when the provider explicitly says it is zero. Put component totals, provider and model, and exact record ranges in the cohort report; raw records stay in the OMP session store.

Report gap rates as gaps per planner dispatch, pooled and per workflow type, showing raw gap and dispatch counts. Compare mean orchestrator plus planner input tokens per workflow between cohorts, with per-type means. Relative gap-rate reduction is (baseline rate minus pilot rate) / baseline rate; token mean increase is (pilot mean minus baseline mean) / baseline mean.

Recommend `Expand` only when pooled gap-rate reduction is at least `30%`, token mean increase is at most `15%` (both bounds inclusive), there is no guard regression, and no represented workflow type has a higher pilot gap rate. With a zero baseline gap rate, reduction is not evaluable. `Stop` applies when the pooled gap rate does not fall. Every other outcome is the user's decision when data is available; no third verdict is defined. Whether Stop applies when the baseline pooled gap rate is zero remains undecided and is left to the user; this procedure does not resolve that case.

Missing type coverage, a zero baseline rate, a zero token denominator, an incomplete log or an unknown token value cannot establish Expand: report the affected criterion as not evaluable, without inventing a percentage or treating missing data as zero. The owner reviews the tally and may spot-check quoted incidents.

### Return channel declaration

Every orchestrated `tester` dispatch declares how its result returns — as top-level fields of the dispatch
envelope (the same values are recorded in `execution.dispatch_return` in the runtime state):

```yaml
handle: tracked_task | resumed_turn
cycle_token: <nonempty string, fresh per dispatch>
```

- `tracked_task` is a fresh tracked dispatch the runtime can wait on. It is the default and required form for tester dispatches in `PRE_IMPLEMENT_TESTING` and `TESTING`: dispatches are self-contained by this contract, so a fresh dispatch loses no context.
- `resumed_turn` is an explicit opt-in that reuses an existing agent session as a new turn. The runtime wait primitive then has no tracked task, so the stage-return checker protocol in [`RUNTIME_CONTRACT.md`](./RUNTIME_CONTRACT.md) — cycle-token-fenced report plus the `cycle-state.json` sidecar — is the only recognized completion channel; `wait` is not.
- Tester preflight envelopes carry the `cycle_token`; `validate_subagent_dispatch.py` rejects a tester envelope without it.
- A wait primitive that returns immediately without a result after a dispatch (`Nothing to wait for`) is a dispatch-mechanism failure, not a no-op: record `handle_lost` per the stage-return guard and switch to the checker protocol. Never improvise an in-process or scripted poll of report file mtimes as a completion signal.

### Result contract declaration

A dispatch declares `result-contract/v1` by having a dispatch record; the prompt names the contract, the
expected variant and the identity values the child echoes verbatim. Without a record the dispatch is legacy
and a declared dispatch never falls back. The rollout rule, record keys, variants, check and persistence
are in [`RESULT_CONTRACT.md`](./RESULT_CONTRACT.md); this paragraph adds no second definition.

For pinned `knowledge-core/harness-v1`, every core dispatch record also carries `receipt_policy: model-gate/v1`
and `agent_config`. The orchestrator independently captures the native child's model/gate observation after
terminal; the child never supplies authoritative chronology. A correction is exactly one same-role task carrying
`KNOWLEDGE_CORE_CORRECTION <parent_dispatch_id> <charged_index> <correction_boundary_sha256>`, with dispatch
ID `<parent_dispatch_id>-c<charged_index>`. It reads gates/intake/skills and pinned originals/evidence, writes
only the correction boundary's canonical artifacts, and runs no tests, builds, shell/code or nested tasks.
It retains the parent attempt, slot and tester cycle. The [runtime correction protocol](./RUNTIME_APPENDIX_HARNESS.md#harness-profile-admission-and-correction)
governs Harness eligibility, charge and settlement. For pinned S, use
[S correction boundaries](./RUNTIME_APPENDIX_S.md#capacity-and-corrections) instead.

For the Harness correction, the guard allows reads and canonical artifact writes only. PRE artifacts are `pre-test-report.md`
and the base-spec manifest, TESTING is `test-report.json`, ordinary return is its result file. Original status/conclusion,
cases/obligations, results, classifications, measurements, expected-result refs and evidence digests stay
equal. Ref repair uses only the original proposal's exact existing-file/digest pin; a missing reason must
already occur verbatim in pinned originals/evidence. Receipt/context failure, source changes, identity/dependency
drift or uncertain lifecycle is never repairable.

### Implementer / tester artifact reference preflight

Before **every** orchestrated `implementer` or `tester` dispatch, including PRE, implementation, remediation, resume and redispatch, construct a JSON envelope from the **current** runtime state with exact paths for `artifacts.spec`, `artifacts.implementation_plan`, `artifacts.tasks`, and `artifacts.verification_plan`. Include assigned stable requirement/task IDs for implementer, or requirement/case IDs for tester. Tester also receives the applicable PRE/final execution plan and, for final testing, the actual implementation/remediation report and source state. **For every PRE/final tester child prompt, explicitly echo the validated envelope's `current_state` (`PRE_IMPLEMENT_TESTING` or `TESTING`) in the Assignment section and instruct the child to resolve its phase against that value before loading its corresponding playbook.** The child does not infer phase from `testing_source_state`, `tier`, files, or a default profile; a missing or contradictory state blocks phase-specific work. This is handoff guidance using the existing `current_state` field, not a new schema.

Run `python .agents/scripts/validate_subagent_dispatch.py --root <workspace> --runtime <runtime.json> --dispatch <envelope.json>`
**before spawning**. A nonzero exit blocks dispatch; resolve the context gap instead of guessing files. A
passing result does not authorize dispatch: separately apply the existing approval, mutation-boundary, PRE/selector
and transition guards. The child independently reads the exact referenced files; missing or stale material
is returned as a context gap. Preserve existing approved IDs and aliases.

For a `tester` dispatch, `python .agents/scripts/tester_stage.py open --root <workspace> --workflow-id <id> --case-id <id> --requirement-id <id>`
(plus `--testing-source-state`, and optionally `--report`, in `TESTING`) builds this envelope from the current
runtime state, runs the same preflight, refuses a draft or unresolved `TESTING` plan, and persists the envelope
at `<workflow_id>-evidence/tester-dispatch-envelope.json` together with the return-channel fields. A nonzero
exit blocks dispatch, and its `dispatch_authorized: false` output means the same as the validator's.

See [SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md](./SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md) for the envelope and limitations.
An explicitly approved inline-only/no-write plan requires a documented equivalent manual review; never claim
the persisted-path preflight passed for inline-only artifacts.

For `TESTING`, also provide the complete current `test_execution_plan` (or an exact accessible reference plus the selected expectations/decisions inline), the approved `verification_plan` reference, `testing_source_state`, changed files, implementation/remediation report reference, and any approved test-only findings to remediate. For each supported scoped unittest execution group, dispatch the selected obligation-to-method mapping, its explicit `expected_test_ids`, source snapshot, and any approved expansion reason. The orchestrator chooses obligations and scope; tester resolves and verifies the executable IDs, passes the group to the scoped runner, and returns its evidence. When semantic-selector trace exists, include it only as provenance; `selected_cases`, `excluded_cases`, and `decisions` remain the tester's execution authority.

When the current cycle explicitly adopts `interface_version: 1` scoped execution, dispatch both the execution-plan
and evidence artifact paths to the validator and require the adopted group evidence to carry `post_input_snapshot`,
`snapshot_match: true`, and no `snapshot_error`. A no-argument validator pass is static contract validation
only; it cannot satisfy an adopted execution gate. Missing plan/evidence artifacts or required adopted-evidence
fields are a gap, not a legacy fallback. Terminal legacy records remain read-only; active adoption is explicit
in existing metadata/history and never permits implicit downgrade.

For `PRE_IMPLEMENT_TESTING`, provide the `pre_test_execution_plan` (or an exact accessible reference plus
its obligations inline), the approved `verification_plan` reference, the PRE source (`implementation` | `remediation`),
and any existing checks. **Add the compact PRE scope handoff** defined in `TESTING_APPENDIX_PRE.md`: approved
GWT outcomes/obligation IDs, mapped existing assertions and gaps, verified initial read targets, approved
artifact actions, POST-only deferrals, evidence-backed read expansion and stop/budget conditions. Inline
metadata is sufficient; do not require new persisted schema fields. Keep all approved core mappings accounted
for, including a valid zero-obligation rationale.

**PRE read boundary:** after the mandatory independent project context gate and exact four-file artifact
intake (`spec`, `implementation_plan`, `tasks`, `verification_plan`), direct the tester to the assigned IDs,
verified tests/fixtures and minimum observable interfaces first; unrelated source/module exploration needs
a named evidence gap and targeted scope. This guidance never waives opening the four exact current files
or `validate_subagent_dispatch.py` preflight. No standalone helper/service/utility tests merely for call-chain
usage; reuse → extend → create within approved actions. Unresolved targets, new verification intent and depleted
design budget return a gap/blocker, not silent narrowing.

For a supported scoped unittest group, include the exact obligation-to-method mapping and snapshot fields
used by the frozen runner interface; an absent or unresolved list is a readiness gap, never a full-file fallback.
Do not provide implementation deltas, selector decisions, or Jev output.

### PRE partition worker dispatch (dormant)

Partitioned PRE dispatch is dormant tooling owned by [`PRE_TEST_PARTITIONER.md`](./PRE_TEST_PARTITIONER.md):
the Stage 3 executable guard (`validate_pre_partition_dispatch.py`), its preflight/postflight invocations,
the prepare/finalize aggregation barrier, and the live-pilot revival condition all live there. Single-tester
PRE is the only active path — any missing, failed, or unverified partition guard falls back to one tester
in normal PRE, and neither worker partials nor guard success authorize `baseline_ready`.

### Active dispatch and review

Use canonical agent types from `CLAUDE.md` and `.claude/agents/*.md`.

Dispatch `code_reviewer` once per review state in its existing thread. It alone judges; no nested reviewer
(recursion guard). Other roles may gather evidence; return uncertainty to the orchestrator for explicit explorer
dispatch where supported. In every review dispatch, instruct the reviewer to prioritize changed source code
and runtime-affecting artifacts and to consult plans, handoffs, memory and notes selectively unless the user
requests full document review.
In an enabled project, capability docs under `.agents/domain/` that appear in the diff are primary review targets.

Do not send the full conversation when a compact state snapshot is sufficient. Preserve agent outputs in
`metadata.raw_context.agent_outputs` or as referenced artifacts before compacting them into normalized workflow
fields.

### Child Context Gate Invariant

Every dispatched agent is responsible for independently loading its authoritative repository instructions
before task actions.

Parent discovery helps scope the task but does not satisfy the child's context gate. Each dispatch must therefore
carry the repository/workspace root and explicitly require the child to perform its own gate preflight. Parent-provided
project rules remain supplemental context.

Conceptually, every dispatch carries:

```yaml
context_gate:
  repository_root: <path>
  required: true
  inherit_parent_gate: false
  receipt_required: true
```

When a task has relevant skill context, the orchestrator may also send advisory suggestions:

```yaml
skill_suggestions:
  source: orchestrator
  items: [] # {path, rationale, relevance}
```

An empty list is valid. Suggestions do not replace user, project, approved-scope, or skill-trigger requirements;
the implementer records the actual skill decision in its handoff.

The child handoff must include the `context_preflight` receipt defined by `.agents/agent_instructions/CONTEXT_GATE.md`. A missing, incomplete, or contradictory receipt means the preflight is not verified. Do not advance workflow state until the agent completes the gate or the runtime provides equivalent verifiable gate evidence.

### Mutation Boundary Invariant

Every dispatch must declare one ownership class and whether that specific dispatch intends to mutate the workspace:

```yaml
mutation_boundary:
  ownership: read_only | workspace_write | planning_docs | review_reports | test_only | approved_production
  write_intent: none | support_artifacts | planning_docs | review_reports | test_artifacts | production
  baseline_required: true | false
  approved_scope_ref: <artifact-or-null>
  workspace_baseline_ref: <snapshot-or-null>
```

Use these ownership mappings:

- `req_analyzer`, `explorer` -> `workspace_write`.
- `thinker`, `uiux_designer` -> `read_only`.
- `planner` -> `planning_docs`.
- `code_reviewer` -> `review_reports`.
- `tester` -> `test_only`.
- `implementer` -> `approved_production`.
- `worker` -> `read_only` for factual support or `approved_production` only for explicitly delegated mechanical production/doc/config execution in `IMPLEMENTATION`/`REMEDIATION` (or a separately authorized bounded DIRECT write).

### Baseline capture policy

Do **not** capture a Git workspace baseline for every dispatch. Baseline capture is tied to actual write
intent so read-only and return-only work does not repeatedly spawn `git status` / `git diff` processes.

Use these defaults:

- `read_only`: `write_intent: none`, `baseline_required: false`.
- `workspace_write`: default to `write_intent: none`, `baseline_required: false` when analysis/exploration can complete without workspace mutation. Set `write_intent: support_artifacts` only when the dispatch is expected to create/update scratch artifacts, normalized briefs, generated reports, or workspace-local index/cache state.
- `planning_docs`: default to `write_intent: planning_docs`, `baseline_required: true`; planning normally writes its required artifacts. Use `write_intent: none`, `baseline_required: false` only for an explicit user no-write request, recorded in the dispatch and runtime metadata.
- `review_reports`: use `write_intent: none`, `baseline_required: false` for return-only review runtimes such as the current OMP reviewer profile. Require a baseline only when an active review report will actually be persisted.
- `test_only`: `write_intent: test_artifacts`, `baseline_required: true`.
- `approved_production`: `write_intent: production`, `baseline_required: true`, including explicitly delegated worker production writes.

For `workspace_write` support operations that are guaranteed by the runtime/tool to stay inside isolated
tool-managed cache/index state and cannot touch tracked product/test/configuration files, a Git baseline
may remain `baseline_required: false`; record the isolated path/tool scope as boundary evidence instead.
If that isolation cannot be established, capture the normal baseline before allowing the write.

When `baseline_required: true`, capture a baseline before dispatch that is sufficient to distinguish pre-existing
user changes from agent-introduced changes. Prefer a Git status/diff snapshot plus path/content hashes for
relevant modified or untracked files when practical. Do not attribute pre-existing changes to the child.

For definition 6 delivery use [core lifecycle prepare/arm and the actual OMP claim](./RUNTIME_CONTRACT.md#default-v6-core-lifecycle) before every core mutation or reviewer dispatch, including tester open before arm. No manual fallback; ordinary dispatch assurance is independent. For pinned v5 delivery knowledge checks, use the [required baseline format](./RUNTIME_APPENDIX_LEGACY.md#project-knowledge-checkpoints). In explicitly enrolled v2 pilots, use the [runtime adapter](./RUNTIME_APPENDIX_LEGACY.md#project-knowledge-v2-runtime-pilot) to verify the current hash-pinned approved intent before any mutating dispatch; use one designated index writer, collect each mutating dispatch baseline, and require successful review readiness before the completion-authorizing reviewer dispatch. See the [enforcement rehearsal protocol](./RUNTIME_APPENDIX_LEGACY.md#project-knowledge-v2-enforcement-rehearsal-inactive). No role permission or active v1 guard changes.

When `baseline_required: false`, **do not run Git status/diff solely for mutation-boundary capture**. Set
`workspace_baseline_ref: null`. The child must honor `write_intent: none`; for an isolated support-state
write, record the tool/path isolation evidence instead of a repository-wide Git snapshot.

After the child returns:

- If `baseline_required: true`, compare the post-run workspace state with the baseline and validate only the child-introduced delta.
- If `baseline_required: false`, do not perform a repository-wide post-run Git comparison solely for boundary validation. Validate the dispatch from runtime/tool evidence and the child handoff instead. Any observed write/edit, mutating shell/MCP action, changed-path report, or other mutation evidence that conflicts with `write_intent: none` is a boundary violation and must not be silently accepted.
- If a no-write dispatch discovers that mutation is required, the child must return that requirement before the first write; redispatch/resume with the appropriate `write_intent` and baseline policy rather than mutating opportunistically.

Allowed deltas when a baseline is required:

- `workspace_write`: workspace-local analysis/exploration support deltas are allowed, including tool-managed indexes/caches, scratch artifacts, normalized briefs, and generated reports. This class does not authorize production/runtime/test implementation changes, Git staging/commits, or external-system mutations unless separately assigned by a higher-priority instruction.
- `planning_docs`: only planning-document artifacts allowed by the planner contract are allowed.
- `review_reports`: only active review-report artifacts allowed by the reviewer contract are allowed.
- `test_only`: only approved tester-owned test artifacts and evidence are allowed.
- `approved_production`: only artifacts contained in the authoritative approved production scope are allowed.

If the boundary is violated, do not advance the workflow, do not silently accept the handoff, and do not
automatically revert unrelated or pre-existing user work. Record the violating paths/actions and available
evidence, preserve the workspace for inspection, and route to `BLOCKED` or manual resolution when the active
workflow supports it.

If a dispatch with `baseline_required: true` cannot obtain a trustworthy baseline or equivalent runtime isolation
evidence, mark boundary validation as `not_verified`; do not report it as passed. Treat this as a blocker
when the workflow depends on verified mutation scope. A dispatch with `baseline_required: false` is not considered
unverified merely because `workspace_baseline_ref` is null; its no-write/isolation contract is the applicable
boundary.

Runtime hooks, sandboxes, or permission controls are defense-in-depth and do not replace the applicable boundary
validation.

<a id="persistent-project-knowledge-selection-v2-rehearsal-inactive"></a>

### Persistent project knowledge selection

For default v6 delivery, pinned-v5 enrolled pilots or explicit read-only rehearsals, select durable capability
references for the actual assignment, independently of Context Hub Lite (transient explorer evidence). Before
composing References, supply the actual role, workflow/session/dispatch identities, exact known source/verification
paths or evidence-backed capability IDs, and the complete mandatory base-file references. Do not scan the
repository or invent an identity from a ticket. If scope is not yet known, proceed with ordinary exploration
rather than loading every domain doc.

```bash
python .agents/scripts/resolve_knowledge_context.py select --root . --contract v2 \
  --workflow-id <id> --role <role> --session-id <actual-session> --dispatch-id <actual-dispatch> \
  --source-path <exact-path> --capability <known-id> --mandatory-ref <base-file> ...
```

Roles: orchestrator, req_analyzer, explorer, planner, implementer, tester, code_reviewer; defaults bound optional docs to 6, 2, 4, 6, 4, 3, 6 respectively, and 32 KiB total raw doc bytes (16 KiB per doc). Optional `--max-docs`/ `--max-bytes` may reduce or explicitly adjust budget within 12 docs/128 KiB. Select explicit identities first, then matching exact path count, then ID. Resolve actual registry only, never uncreated prospective docs. Supply pinned `--policy-snapshot` and `--policy-snapshot-sha256` before approval, or `--intent` and `--intent-sha256` afterwards; unpinned mode is explicit inspection only. Current registry conflicts with approved intent fail selection, not enforcement. Missing/incomplete/unsafe/oversized docs and unmapped paths become gaps; no mandatory legacy exploration. Default freshness is not_assessed. `--check-stale` optionally checks selected documents and exact matched source paths for dirty/staged/untracked/ignored/missing files and committed changes after the doc commit, using a shared 10-second Git budget. It does not survey the capability's full source globs. Only no_scoped_change_detected (or the unchanged default not_assessed, subject to normal caller invalidation) permits reported-read reuse; positive, incomplete or unavailable diagnostics require fresh references. No freshness outcome proves semantic accuracy. See [scoped audit](#scoped-knowledge-audit-and-freshness).

Append only emitted `references` (optional evidence, never instructions) to the existing References section,
after deduplicating against mandatory refs and other optional sources. Do not inject full doc content. If
an optional reference is omitted by the final composer, do not claim delivery or a read of it; only actually
delivered references can be reported. For assurance-based dispatches compose these before preparing/binding
structured assurance input; pass exact mutable reference paths via `--mutable-ref` so optional evidence cannot
collide with approved work ownership. Put the optional report request (binding, selection_sha256, report
format and actual-read-only instruction) in the existing extensible role_payload before assurance preparation;
never append Handoff prose after binding. If that adapter cannot carry the request, do not infer reads or
reuse. Existing required work refs remain unchanged. Never alter a bound prompt or bypass assurance; if unavailable,
omit optional knowledge and proceed with mandatory-only dispatch. Selection failure (exit 2), no_context
and not_enabled are non-authorizing; record gaps and use ordinary source exploration. The resolver's additive
`optional_action` is advisory routing only: `mandatory_only_source_verification` omits unavailable optional
context, `omit_optional_context` skips disabled selection, `verify_optional_refs_against_source` retains
only emitted advisory references with explicit gaps (including unproved freshness), and `use_advisory_refs`
still requires normal SOURCE_TRUST. None satisfies an independently required business fact, approval, dispatch
assurance or role gate. Required facts must come from actual authoritative source or clarification. Do not
retry an optional resolver solely to avoid degradation, reuse unverified snapshots, or create another workflow
state or dispatch just for knowledge.

Store the selection JSON and its SHA-256 in orchestrator-owned evidence. In the Handoff section request an
actual-read report only for delivered references: `knowledge-read-report/v1` with exact `binding`, `selection_sha256`,
and `reads: [{path, sha256}]` for files actually read at that digest. An omitted read is unknown/unread,
never a completed read. Require SOURCE_TRUST after independent CONTEXT_GATE; verify relevant claims against
code. The read report is optional evidence, not a replacement for any required handoff/result-contract field.
The parent records it via the runtime contract; do not ask a child to fabricate a hash or claim reads on
its behalf. For a fresh child whose native session identity is not yet known, use a unique orchestrator-owned
dispatch correlation token and do not reuse prior receipts; bind the actual native identity before claiming
same-session reuse.

## Code Generation and Mutation Boundary

- `implementer` is the default accountable production owner and the exclusive executor for non-mechanical or high-risk production changes. A `worker` is an optional delegated executor only for an approved, low-risk, exact-target mechanical code/document/config delta; it never becomes the state owner or gains broader production authority. Schema/migration, dependency, infrastructure, security, concurrency and contract-sensitive changes stay with `implementer`.
- `tester` is the exclusive agent for approved test-only source, test scripts, fixtures, mocks/stubs/fakes, snapshots/golden files, test-only harness configuration, and test reports/evidence.
- The main agent may clarify requirements, select workflows, manage state, present approvals, and summarize results, but must not generate implementation or test code or perform code-related writes itself.
- This boundary applies to direct requests, quick fixes, feature implementation, bug fixes, remediation, validation fixes, and code examples intended as deliverable output.
- For non-mutating production code generation, dispatch `implementer` with the requested output scope. For workspace writes, also provide the approved plan and exact approved scope.
- Never bypass role ownership because a change is small or time-sensitive. The worker exception requires explicit delegated scope, verified approval, baseline and canonical production handoff; otherwise dispatch `implementer`.

## Bounded Worker Support and Delegated Execution

The orchestrator may dispatch `worker` as a **support executor**, without changing the authoritative workflow
state, `runtime.active_agent`, or transition owner. Worker is not a PRE partition worker and never supplies
tester evidence or review judgment.

- **Read support**: require the standard five-section prompt, exact references, self-performed context gate and skill discovery; `mutation_boundary: {ownership: read_only, write_intent: none, baseline_required: false}`. A read-only worker does not use the implementer/tester artifact preflight; the parent still verifies scope and the full `context_preflight` receipt.
- **Production/doc/config write**: allowed only for low-risk mechanical work with explicit approved task IDs, exact path allowlist, expected operation/change, still-valid approval, pre-dispatch baseline and isolated ownership of target files. Use `mutation_boundary: {ownership: approved_production, write_intent: production, baseline_required: true}`. No parallel writes to the same file. The worker must read the current four plan artifacts and follow the implementer-compatible compilation, documentation and factual impact handoff requirements. Worker shells in guarded runtimes are limited to conservative inspections and selected compile/static checks; commands outside the allowlist must become a validation gap handled by the accountable owner. Allowed builds may run project hooks and still require sandbox/postflight evidence.
- **Workflow dispatch**: only from `IMPLEMENTATION` or `REMEDIATION` with `runtime.active_agent: implementer`. Set `agent: worker`, `delegated_owner: implementer`, `execution_mode: delegated_production`, and `worker_scope: {operation, allowed_paths, expected_change}`. The **current** runtime approval and approved scope must cover every allowed path. Run `validate_subagent_dispatch.py` on this explicit worker envelope before dispatch, in addition to all existing approval/baseline guards. Worker `approved_scope_ref` and `workspace_baseline_ref` are nonempty workspace-local artifact paths, not arbitrary strings; their preflight existence does not prove freshness or actual user approval. Delegated `REMEDIATION` additionally requires `approval.remediation_status: approved | granted` and containment in `approved_remediation_scope`, otherwise route the work to `implementer`. A valid envelope is not permission to mutate without authorization.
- **DIRECT write**: governed by `.omp/WORKFLOW_ROUTER.md`; explicit user authorization and bounded scope are required. Do not claim the workflow-only validator ran for DIRECT work. A behavior-changing production request still routes to WORKFLOW by default.
- **Postflight**: compare the actual delta to the pre-dispatch baseline and allowed paths, preserve pre-existing changes, reject unauthorized mutation, and accept only an implementer-compatible report with `executor_agent: worker`, actual `impact_handoff`, `compile_validation` and applicable documentation/comment findings. Preserve provenance under existing artifacts/metadata; do not invent a new runtime state or worker-specific verification schema. The orchestrator owns final acceptance, test scope, tester/reviewer dispatch and transitions.
- **Escalate** immediately on a missing gate/skill/approval/baseline, ambiguous behavior, unexplained dependency, broader risk, scope expansion, or a failing required check that cannot be repaired within approval. Never treat `worker.status: completed` as `tests_passed` or a workflow transition.

Worker model/context requirements: reuse `CONTEXT_GATE.md`, `SOURCE_TRUST.md` and `SUBAGENT_TASK_PROMPT_TEMPLATE.md`
instead of copying their rules. The parent provides detailed exact references and `skill_suggestions`; the
worker independently loads mandatory skills and reports `skill_decisions` and the preflight receipt.

### Scoped knowledge audit and freshness

Optional manual diagnostic: `python .agents/scripts/audit_knowledge.py --root . --contract v2 --source-path <exact-path> --capability <known-id> [--check-stale]`.
At least one explicit path or capability is required; no all-project mode. Current policy is inspected (not
a workflow intent or approval receipt). Reports matching IDs, overlap, unmapped paths, unknown IDs, incomplete
rows and missing/empty/unusable/oversized docs. Limits: 64 exact paths, 12 explicit IDs, at most 12 inspected
docs (16 KiB each); excess matched candidates are listed as omitted, not silently treated as inspected. Exit
0 means a diagnostic was produced, including findings or not_enabled; exit 2 means unavailable/unusable.
No auto-remediation, no gate, no maintenance backlog.

With --check-stale, both audit and selection share exact-scope/v1 diagnostics: working_tree_changed, source_newer,
doc_not_committed, scope_incomplete, source_scope_missing, history_incomplete, no_scoped_change_detected,
unavailable. A missing source scope (ID-only selection), shallow history, dirty doc/source, ignored or absent
file, skip-worktree/assume-unchanged index entry, or failed Git inspection is not a clean freshness result.
This is scoped advisory evidence, not complete source history, semantic validation or a replacement for the
v1 stale command. Git is not invoked by the default audit or resolver. No model calls; never expand source
globs or schedule audit/backfill automatically.

Only on the pinned v5 harness, for an explicitly enrolled OMP native knowledge subpilot, use the [native boundary contract](./RUNTIME_APPENDIX_LEGACY.md#omp-native-knowledge-subpilot-batch-h)
as the sole procedure for arming, baseline provenance and bound consumption. Do not repeat raw checkpoint
commands at task dispatch; the native hook invokes them. Mandatory references and ordinary dispatch assurance
remain independent.
