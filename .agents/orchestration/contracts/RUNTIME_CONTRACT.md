# Workflow Runtime Contract

This is a mandatory workflow contract. The orchestrator must read and apply it when the condition in `ORCHESTRATOR.md` requires it. It is canonical active guidance; the backup archive is never a validator input.

## Workflow and Runtime Contract Validation

After changing a workflow definition, state model, transition, approval state, runtime template, runtime-state schema, or the supported-workflow catalog, run:

```bash
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_runtime_state.py
```

The workflow validator is structural and read-only. It checks workflow identity, state/section parity, transition/event consistency, reachability, approval guards, production-mutation routing through `PRE_IMPLEMENT_TESTING` and `TESTING`, PRE ownership and its required transition rows, `baseline_ready` and `tests_passed` routing, and runtime-template alignment.

The runtime-state validator checks the JSON Schema Draft 2020-12 contracts under `.agents/orchestration/`, verifies each workflow schema against its Markdown state model, validates every embedded runtime template, and can validate persisted runtime-state instances:

```bash
python .agents/scripts/validate_runtime_state.py --state .agents/orchestration/runtime/<workflow_id>.json
```

For persisted instances, schema validation is supplemented with state-model semantics: `current_state` and `previous_state` must be legal, `active_agent` must own the current state, `approval.required` must match the current state's approval gate, terminal states must carry the matching terminal status, `workflow_id` / `metadata.updated_at` must be materialized, a nonterminal record must carry the current `workflow_definition_version`, and `testing.pre_implementation.status: legacy_not_run` requires null PRE artifact slots.

Run the lifecycle smoke suite after changing transition semantics, approval handling, runtime persistence, or resume behavior:

```bash
python -m unittest discover -s .agents/tests -p "test_workflow_lifecycle_smoke.py" -v
```

The smoke harness is test-only. It checks model snapshots through `validate_runtime_state.validate_model_state` and replays legal, illegal, ambiguous and guarded events through its existing `WorkflowLifecycle` against the Markdown transition table, including persistence and resume. This is model/structural evidence, not core or native runtime completion evidence. Real bootstrap, binding, policy, provenance and terminal evidence belongs to active_v6 integration and the full persisted-state validator. The harness does not dispatch agents, infer whether natural-language guards are true, or act as a production workflow engine.

Neither validator executes workflows, infers business guards, generates state models, or replaces manual review of workflow semantics. CI runs the validators and lifecycle smoke suite together with `validate_agent_contracts.py`.

## Loading a Workflow

After selection:

1. Read the workflow Markdown file for intent and flow.
2. Load the referenced `state-model.md` as the authoritative state and transition definition and load that workflow's `runtime-state.schema.json`.
3. Create a runtime state instance from the embedded runtime-state template, preserving `runtime_schema_version`.
4. Assign a unique non-empty `workflow_id`, preserve the workflow `name` exactly, and set `metadata.updated_at`.
5. Ensure `active_agent`, `approval.required`, and `status` are consistent with the initial state.
6. Validate the initialized instance against the workflow runtime-state schema and state-model semantics. For v6 delivery only, the fresh template's null policy is a setup placeholder, not a valid persisted resume record.
7. Store the initial JSON at `.agents/orchestration/runtime/<workflow_id>.json`. For v6 delivery the path must be canonical, ignored and untracked. Invoke `knowledge_core_bind` before any child, then run `validate_runtime_state.py --state <path>` on the initialized bound record. No direct rewrite or manual substitute for failed bootstrap.
8. **F1 checkpoint opt-in (new managed workflows only):** if the instance explicitly selects `execution.advisor_reconciliation.mode: checkpoint`, persist its canonical `ledger_ref` before the first child dispatch, then call the existing OMP tool `advisor_checkpoint_bind({workflow_id: '<id>'})` from the main session and require `bound` or `already_bound`. It uses the live OMP session identity; never supply a session path or a user-written inventory manifest. A failed/missing bind is a setup blocker for that checkpoint workflow; do not count it as zero advisor concerns. Native write/edit may have already bound automatically. For shell/Python/MCP writes, this explicit tool is the bootstrap path. DIRECT, existing `observe` and legacy workflows are unaffected. F1 is opt-in pending F2/F3 and installed OMP smoke validation.
9. Before resuming a persisted workflow, validate the stored instance with `validate_runtime_state.py --state <path>` or an equivalent implementation. A schema/version/semantic mismatch, including a missing or stale `workflow_definition_version` on a nonterminal record, blocks resume until explicitly migrated or repaired. Before any definition-version resume or migration, also read and apply [Definition-version resume and migration](./TESTING_CONTRACT.md#definition-version-resume-and-migration).
10. Do not modify the workflow definition while a workflow instance is running. Record instance-specific data only in runtime state and artifacts.

## PRE partition runtime trace (dormant)

The optional `testing.pre_implementation.partition_dispatch` trace and its Stage 3 guards belong to the dormant partitioned-PRE tooling in [`PRE_TEST_PARTITIONER.md`](./PRE_TEST_PARTITIONER.md), whose machine-readable checks are owned by `validate_pre_partition_dispatch.py`. Unverified preflight or runtime capability means normal single-tester PRE; no partial worker result authorizes `baseline_ready` or `tests_passed`, and the canonical PRE slots and approval/transition guards stay unchanged.

## Runtime State Ownership

The orchestrator must update runtime state after every agent result, user decision, approval, failure, and transition.

At minimum, maintain:

- `current_state`, `previous_state`, and `active_agent`.
- Request summary and classification.
- Artifact references produced by agents.
- Approval status and approved scope.
- Retry and review-cycle counters.
- Transition history.
- `metadata` for raw and additional context.

Subagents may propose a transition event, but the orchestrator must validate that the event exists for the current state and that its guard is satisfied.

`runtime_schema_version` versions persisted runtime-state instances independently from the Markdown workflow definition's `schema_version`. Never silently rewrite or coerce a persisted instance from one runtime schema version to another. When a future schema version is introduced, migration must be explicit and preserve workflow history, approvals, artifact references, and unresolved blockers.

## Advisor Reconciliation Checkpoint (Batch C — Guarded Enforcement)

The shared [ADVISOR_RECONCILIATION.md](./ADVISOR_RECONCILIATION.md) contract governs an **event-driven, exactly-once-per-review-cycle** checkpoint, not a new workflow state. The optional, standalone offline `advisor-reconciliation-report.html` is atomically regenerated after completed/incomplete `reconcile`, `decide`, or diagnostic `collect`; `report` explicitly rebuilds HTML without collection/ledger mutation, while `report --format md` exports legacy Markdown on demand. The HTML embeds an allowlisted `advisor-reconciliation-report/v1` snapshot and permits only read-only filtering and user-triggered raw-file selection. It is never a completion gate or schema slot, cannot attest native OMP coverage, and cannot certify approval or a current `check` verdict. Report export errors after ledger persistence are diagnostic and preserve the core CLI outcome; the latest canonical HTML survives terminal prune. Immediately after a completed reviewer result is accepted and persisted, and before routing the review result, the orchestrator runs one `advisor-reconcile.mjs reconcile` invocation. It atomically collects main/sub advisor notes into the workflow ledger and binds the current review-cycle artifact; duplicate calls with the same review identity neither rescan nor rewrite. The `session_stop` extension performs **no collection, polling, or ledger persistence**—it read-only checks both opted-in terminal `checkpoint` and `enforce` workflows when the main session is verified bound. The existing OMP `task` pre-dispatch hook likewise checks only the latest known review receipt/routing, never rescans transcripts. Unrelated/DIRECT and `observe` sessions are unaffected. A new reviewer completion advances the review cycle and gets a new checkpoint. Missing/stale receipts block an opted-in terminal `checkpoint` or `enforce` completion; no ledger field proves native OMP settlement without trusted runtime attestation.

New workflow instances may opt into the additive `execution.advisor_reconciliation: {mode: checkpoint, ledger_ref: <canonical workflow evidence path>}` structure only after a real-runtime smoke test confirms the chosen binding surface; `observe` remains the default. For opted-in workflows, F2 now persists native expected dispatch IDs at the bound main/child `task` boundary and tracks correlated OMP lifecycle sessions in the existing inventory. Child artifacts can have a separate canonical `source_root` validated against native lifecycle evidence. This is known-source coverage only, not an exhaustive OMP lineage certificate. F3 now makes incomplete native collection non-acknowledgeable: the CLI exits nonzero, persists known gaps but leaves the current native reviewer marker `pending`. A successful known-source collection atomically writes the receipt and acknowledges the marker. `check` reports mode, collection status and `coverage_certified: false`; old completed receipts without collection proof do not pass. Do not enable checkpoint by default until installed-runtime smoke. Runtime schema version and definition version remain unchanged. Historical/in-flight instances are not implicitly opted in. The persisted-state validator checks path/mode shape. For an opted-in terminal `checkpoint` or `enforce` runtime it invokes the shared JS `check` CLI once, read-only, without a shell, and refuses a missing, stale or non-pass **existing review-event receipt**; it never triggers reconciliation. `observe` remains non-blocking. **Production `enforce` activation remains prohibited until real OMP ancestry, accepted-advice delivery and async-drain certification is implemented**; this release deliberately always refuses an uncertified pass. Source inventory derived from `result-contract/v1` is a partial hint, not proof of exhaustive child-session coverage. See the dedicated contract for CLI and failure policy.

## Metadata Contract

Every runtime state contains:

```yaml
metadata:
  raw_context:
    user_prompt: null
    source_snapshots: []
    agent_outputs: []
  additional_context:
    user_clarifications: []
    repository_rules: []
    project_skills: []
    constraints: []
    notes: []
    workflow_selection: {}
  tags: []
  correlation: {}
  updated_at: null
```

Use `raw_context` for unnormalized evidence or references to it, such as the original prompt, issue payloads, document extracts, logs, tool output, and full agent handoffs.

Use `additional_context` for normalized or supplemental context, such as user clarifications, applicable repository rules, inherited skill instructions, approved constraints, assumptions, and orchestrator notes.

Prefer references or artifact paths over duplicating large or sensitive payloads. Never persist secrets, credentials, private tokens, or unnecessary personal data. Label facts, hypotheses, and unresolved gaps separately.

Each state definition lists the metadata keys it expects to read or update. Preserve prior metadata unless it is explicitly superseded by verified newer evidence.

For a legacy/unprofiled or B1 `result-contract/v1` result, append one index entry to `agent_outputs` after the check runs. Pinned B2 core returns instead use the guarded `index-result` operation after canonical artifacts and tester close, as described below; never append a B2 core entry directly. Entry shape and persisted files are in [`RESULT_CONTRACT.md`](./RESULT_CONTRACT.md). Any `result_contract` key takes precedence over Context Hub validation, even if both keys occur. Otherwise only the exact `context_hub: "explorer-evidence/v1"` discriminator selects the following kind; other objects and strings remain legacy unchecked entries. No runtime schema/version, registry or envelope changes.

### Context Hub Lite P1 evidence

P1 supplies evidence persistence and measurement only, with no optional prompt delivery in P1 itself. Phase 2 optional delivery is governed by [DISPATCH_CONTRACT.md](./DISPATCH_CONTRACT.md#context-hub-lite-optional-planner-delivery). Formal acceptance does not certify truth, authorize access or changes, satisfy an independent child gate, or grant transition authority. Nested explorers and forwarded nested results never establish selectable root evidence.

Before a root explorer call, the orchestrator generates a fresh opaque safe token and stable nonempty question ID, retains its dispatch context, and requests the optional metadata block defined in [`explorer.md`](../../agent_instructions/explorer.md#optional-root-context-hub-metadata). Supply `workflow_id`, `producer_role: explorer`, and `dispatch: {token, question_id, origin: root, state}`. The state is the nonempty dispatched state; token need not be the runtime task ID. Do not reconstruct lost bindings from the returned payload or from task names/timestamps. No new result-contract dispatch record is created.

The accepted object in `metadata.raw_context.agent_outputs` has these required fields:

| Field | Shape |
|---|---|
| `context_hub` | Exactly `explorer-evidence/v1`. |
| `record_id`, `workflow_id` | Safe segments `[A-Za-z0-9_-]{1,80}`; record ID equals dispatch token and is unique within the workflow; workflow ID equals enclosing state. |
| `producer_role`, `dispatch` | Role `explorer`; dispatch object with `token`, nonempty `question_id`, `origin: root`, nonempty `state`. |
| `handoff_ref` | Exactly `.agents/orchestration/runtime/<workflow_id>-evidence/handoffs/<record_id>.md`. |
| `handoff_sha256`, `head_commit` | Lowercase 64-hex SHA-256 of original handoff bytes; lowercase 40- or 64-hex Git HEAD at acceptance. Unavailable HEAD means fallback. |
| `cited_sources` | Array of unique `{path, sha256}` objects: workspace-relative POSIX regular-file path and lowercase 64-hex digest; empty allowed. |
| `accepted_by` | `orchestrator`. |
| `supersedes` | Array of earlier accepted record IDs of the same workflow, question ID and producer role; no self, duplicate or forward references; initially empty. |
| `producer_gaps` | Array of strings retained verbatim; empty allowed. |

Unknown record keys are ignored, never authoritative. Paths forbid absolute, drive, URI, backslash, empty, `.` or `..` segments; resolved paths must stay inside the root, with no symlink/reparse traversal. The pure `context_hub_record_errors` helper in `validate_runtime_state.py` checks shape without live file reads. Persisted validation additionally checks identity and supersession relations, not source freshness.

Acceptance requires all four formal checks: (1) required receipt present and independently verified under ordinary gate rules, (2) exactly one well-formed metadata block, (3) every cited file safe, inside workspace, readable and regular, (4) exact equality to the tuple retained for this very root call. Actual root-call provenance and check 1 remain orchestrator judgments. Another call's matching-looking or forwarded result is not proof.

Invoke the read-only helper with independently retained trusted values:

```text
python .agents/scripts/accept_context_handoff.py --root <workspace> --handoff <workspace-relative-file> --dispatch-json <inline-JSON>
```

The trusted JSON has exactly `workflow_id`, `producer_role: explorer`, and `dispatch` with exactly `token`, `question_id`, `origin: root`, `state`. The helper strictly decodes UTF-8, rejects duplicate JSON keys and malformed/multiple/unbalanced blocks, verifies checks 2–4 and anchors, and reuses the pure record-shape helper. Success exits 0 with one stdout object `{record, handoff_base64}` and no writes. The candidate has `accepted_by: orchestrator` and empty `supersedes`, but helper success is not acceptance: it cannot verify receipt, actual call provenance, truth or approval. Producer-supplied acceptance/anchor/supersession fields cannot override it. Exit 1 means optional intake failure, including missing/unreadable handoff or unavailable HEAD; exit 2 means malformed CLI/trusted tuple. Both have stderr diagnostics, no candidate JSON, and require legacy fallback plus one fallback measurement, never redispatch or a Hub-induced BLOCKED transition.

Prepare received text before invoking the unchanged accept helper. When the known transport value is exactly one JSON string, decode the outer string exactly once and strict UTF-8 encode its value without whitespace/newline normalization. Retain the original serialized transport evidence separately, byte-identical, and write the decoded value bytes to a separate named intake evidence file supplied to the helper. This is transport decoding, not metadata reserialization or reconstruction. Plain received text stays byte-identical. Objects, arrays, invalid JSON/encoding, nested or double encodings, and unavailable original values gain no reconstruction path: retain the existing fallback. Never recursively decode or infer trusted source identity from the payload; a once-decoded value without standalone markers fails ordinary intake. Do not rerun or retroactively accept the previously failed intake.

Save the received handoff verbatim: decode `handoff_base64` and write exactly `record.handoff_ref`, without whitespace/newline normalization. The helper hashes and returns the exact intake bytes, with no new flag or automatic transport heuristic. Recheck destination ancestors/resolution before writing, verify stored SHA-256, complete the manual judgments using the independently retained tuple, set any valid supersession relations, and validate the staged candidate state before publishing it. The orchestrator alone writes handoff/state. Unsafe destination, failed storage, hash or candidate validation leaves prior state intact and publishes no dangling record; an unreferenced handoff may remain prune-eligible. Successful same-question acceptance alone supersedes predecessors; failed redispatch leaves prior accepted evidence eligible. Keep all originals. Transport or intake rejection records one existing fallback measurement and continues with mandatory references, never redispatch or helper-success-as-approval.

Withdraw an existing invalid Hub-only entry only when the validator reports that specific entry: preserve its original JSON text as a legacy string in `agent_outputs`, append one fallback measurement, validate the repaired candidate, then publish. Never repair dual-key result-contract entries or hide unrelated errors. No proactive scan on resume or before each stage operation is added. Existing stage candidate validation remains unchanged: retain a refusal diagnostic, reconcile the reported entry, then resume the normal operation without a second successful open. Validation refusal is diagnostic, not a Hub-induced workflow BLOCKED transition; unrelated corruption or unavailable state writes remain genuine errors. The later selector may diagnose/skip but never repair.

### Context-gap measurement

Append immediate per-dispatch lines to `.agents/orchestration/runtime/<workflow_id>-evidence/context-gaps.jsonl`; no runtime state reference points to this file. No guard, runtime validator, transition, verdict or authorization reads it; human analysis has no workflow authority. Log write failures affect measurement completeness only, never legacy workflow processing.

Gap minimum: `{dispatch: <planner dispatch label>, type: "a"|"b"|"c", quote: <verbatim string>}`. Type `"a"` is a gap declared by the child under known gaps; `"b"` is an orchestrator redispatch or clarification of the same assignment; `"c"` is a reviewer or tester finding caused by evidence that existed but was not given to the child. Each counts only when attributable to missing context. Ordinary uncertainty, new requirements and implementation defects are not gaps. Count each incident once at its earliest documented a/b/c evidence; separate later incidents remain separate. Assign planner dispatch labels for baseline and pilot alike without a result-contract record. Apply identical classification to both groups. Historical classification is allowed but must be labeled retrospective, not immediate.

Fallback minimum: `{dispatch: <affected dispatch label>, type: "fallback", quote: <exact diagnostic or missing-block observation>}`. `fallback_count` counts those lines and is never included in the gap numerator. Do not add a runtime counter or separate fallback file. Missing, malformed, incomplete or unwritable logs mean unknown/incomplete, never zero. This measurement introduces no workflow gate or transition.

## Transition Evaluation

After a state completes:

1. Verify that the agent returned the required outputs.
2. Verify the `context_preflight` receipt or equivalent runtime gate evidence. A project-gate bootstrap is supporting context only: it identifies a bounded entrypoint and never replaces the child's independent authoritative/deeper gate resolution.
3. Validate the agent's mutation boundary using the declared baseline policy: compare against the pre-dispatch baseline when `baseline_required: true`; otherwise validate the no-write/isolation contract from runtime/tool evidence and the child handoff without running repository-wide Git status/diff solely for this check.
4. Save raw output, boundary evidence, and normalized artifacts.
5. Evaluate the proposed event against the transition list.
6. Check the transition guard using verified state data.
7. Update `previous_state`, `current_state`, `active_agent`, `history`, and `metadata.updated_at`; set `approval.required` from the target state's approval metadata and set terminal `status` when entering `COMPLETED`, `DEFERRED`, or `CANCELLED`.
8. Validate the updated runtime state against its schema and state-model semantics before persisting it or dispatching the target state.
9. Stop at approval states until explicit user approval is received.
10. Do not treat silence, tool approval, partial feedback, or an agent recommendation as user approval.

For a `result-contract/v1` result, `check_result_contract.py` supplies the evidence for steps 1–3 as separate outcomes: `schema` for step 1, `dispatch_boundary` (identity, receipt, boundary evidence) for steps 2–3. Its `transition` outcome is always `not_evaluated` and its exit 0 is never a transition permission: steps 5–6 stay with the orchestrator. See [`RESULT_CONTRACT.md`](./RESULT_CONTRACT.md).

### Project knowledge checkpoints

The v1 procedure in this subsection is retained for the pinned v5 harness only; it is not authority for definition 6. See [Default v6 core lifecycle](#default-v6-core-lifecycle).

For v1 instances of `wf_feature_development`, `wf_bug_resolving`, and `wf_quick_update`, use the exit code of the planning contract's `check_knowledge_targets.py plan` call as evidence for `knowledge_declaration_valid`. Before `COMPLETED`, run `python .agents/scripts/check_knowledge_targets.py complete --root . --implementation-plan <path> --baseline <pre-implementation-baseline> --workflow-id <id>` for `knowledge_targets_reconciled`. Use the aggregate baseline captured before the first mutating dispatch after plan approval, not the latest dispatch's baseline. A zero exit satisfies the predicate (including `not_enabled`); a nonzero exit forbids the transition, and exit 2 is a blocker. For an undeclared capability in the aggregate, return through plan revision and user approval.

The v1 `result` and `complete` baselines must each be a JSON object with `head` (a commit the repository resolves) and `hashes` (an object mapping every modified or untracked, non-ignored file at capture to the lowercase SHA-256 of its raw bytes, including pre-existing dirty files). Other shapes, such as the `pre-baseline.json` array, are invalid. If comparison needs a configured clean or process filter, the checker refuses (exit 2) rather than running it.

The final report records whether knowledge was enabled, the knowledge outcome, each capability's decision, docs created or updated, deviations, and the aggregate baseline path.

### Project knowledge v2 runtime pilot

Historical/pinned-v5 protocol only. Do not enroll or execute this pilot on definition 6.

Batch E integrates a mandatory checkpoint path for explicitly enrolled new delivery instances, not a default production release. Only opt in on an explicit user decision before the first child dispatch; use a disposable or isolated project for installed-runtime smoke. Never enroll an in-flight v1 instance. The three delivery workflows are eligible; DIRECT and wf_code_review are excluded. Runtime schema 1 and definition 5 remain unchanged because enrollment is additive, default routing and topology are unchanged. Default-v2 activation and definition-version migration require separate release approval after installed OMP smoke. Do not claim fixture execution is installed-runtime certification.

Pin the policy via status, store the returned snapshot JSON with raw SHA-256, and persist one notes entry `project_knowledge=v2_pilot; approval_ref=<user decision ref>` plus `execution.project_knowledge`:

```json
{
  "mode": "knowledge-v2-pilot",
  "adoption_ref": "<user decision ref>",
  "policy": {"ref": "<workflow evidence path>", "sha256": "<sha>"},
  "plan_check": null,
  "intent": null,
  "results": [],
  "review": null,
  "completion": null
}
```

All receipt pointers are exactly ref/sha256, with immutable JSON under .agents/orchestration/runtime/<workflow_id>-evidence/. The orchestrator owns the state, pinning, sequence and approval provenance. Persisted runtime validation checks enrolled shape and referenced evidence; missing/contradictory markers block. This is not a native sandbox or proof of the user decision. Do not remove enrollment to bypass a failed check. The pre-existing v1 guard predicates remain the topology authority, but use the following v2 adapter for their evidence in a pilot, never the v1 exit-code shortcut.

1. Before presenting plan review (including supplied plans), set the current implementation_plan artifact and run `python .agents/scripts/knowledge_runtime.py --root . --state <runtime> --phase plan --implementation-plan <plan> --planned-path <exact-path> ...`. Pin the successful JSON as plan_check. This also rehearses additive revision against the original intent, discarding candidate approval data. Include --propose-opt-in-bootstrap only for an explicit missing opt-in proposal. Resolve findings before approval. Changed declaration/scope requires normal explicit approval; do not bypass it with plan_revision_ready.
2. After approval, use the intent command below with the exact checked plan digest, original pinned policy and approved paths. Persist the returned intent object and hash in intent. Record the actual approved event reference as approval.knowledge_approval_ref; it must equal intent.approval_ref. The exact union of runtime approved production, verification and remediation paths must equal the intent paths. Use exact path strings in these pilot approval lists. For revisions retain the previous immutable intent, original baseline and prior result history. Before routing any mutation on the revision, rebind and run preflight. Clear review/completion on a new intent or mutating dispatch. Never substitute a candidate-only intent for real approval.
3. For manual pilots, before each mutating dispatch run `knowledge_runtime.py --root . --state <runtime> --phase preflight`. Require ready or legitimate not_enabled. After each mutating return (including preparation, PRE, test-only changes, delegated production and remediation), run the adapter with --phase result --dispatch-id <actual unique dispatch> --dispatch-baseline <ref> --dispatch-baseline-sha256 <sha>. Append an accepted result as {dispatch_id, evidence: {ref, sha256}} to results. Pass --allow-pending only under the previously approved staging rule. The adapter derives latest accepted result for the current intent automatically. Preserve prior revision receipts; do not fabricate returns. Before rebind, reconcile all prior accepted mutations; after rebind do not erase previously fulfilled obligations.
4. For manual pilots, before the reviewer dispatch run --phase review; pin the successful readiness receipt. After the real review returns and is accepted, set review to {cycle: <current execution.review_cycle>, evidence: {ref, sha256}, report_ref: <actual artifacts.review_report>, report_sha256: <raw report hash>}. Use the actual accepted review event/cycle, not a new synthetic readiness receipt. Invalidate it when any later mutation or intent revision occurs.
5. For both pilot modes, before COMPLETED while still in CODE_REVIEW, run --phase complete. Require a successful structured terminal outcome and a non-pending current result; pin the returned receipt as completion in the same state update that records COMPLETED. The persisted-state validator rejects a completed pilot missing matching plan/intent/result/review/completion evidence. Historical validation is receipt-based and does not rerun Git against later unrelated workflows. Live completion must run immediately before the terminal update. Ordinary test/review/advisor and approval guards remain independent.

For every eligible assignment with known scope, use the selective resolver below with the pinned policy/intent before dispatch (fallback is optional context only). Preserve actual selected/read/gap evidence in existing workflow evidence. For review or completion, selected/read evidence is not a substitute for semantic review. Do not turn an unavailable optional resolver into a knowledge enforcement waiver. On adapter error, nonzero exit, malformed output or unexpected outcome, block the relevant route; do not use v1 instead.


### Project knowledge v2 preview (inactive)

Batch A/B/C provide read-only primitives; Batch E's explicitly enrolled pilot uses the runtime adapter above. For the prospective declaration and exact-path preview, see [Planning Contract](./PLANNING_CONTRACT.md#knowledge-v2-capture-and-prospective-planning-inactive). Run `python .agents/scripts/check_knowledge_targets.py status --root . --contract v2` only when explicitly inspecting v2. The optional project-owned `.agents/project-knowledge.json` must contain exactly one `mode` (`auto`, `disabled`, or `opt_in`); absent config resolves to `auto` for the preview and future adopted v2 workflows. The default does not apply to v1. Invalid JSON, duplicate keys and unsupported fields/modes fail. Policy files and registry inspection reject symlink/reparse-point paths, non-regular files and invalid ancestors. `disabled` does not inspect the registry. No config or index is created by the checker.

The preview emits `knowledge_contract`, `policy_mode`, `policy_origin` (`v2_default` or `project_config`), `enabled`, `registry_status` (`missing`, `ready`, `invalid`, `not_inspected`; null if unavailable), `registry_digest` (raw SHA-256 when read), `initialization_required` (`conditional`, `explicit_approval`, `not_needed`; null on incomplete inspection), `policy_snapshot`, `policy_drift`, `outcome` and `findings`. Structural readiness does not establish capability coverage or doc correctness. An enabled malformed index is not disabled. Exit 0 means status was resolved, never plan or transition authorization; exit 1 denotes invalid config/index/snapshot or removed pinned registry; exit 2 denotes unusable input/path/I/O. If policy cannot be resolved, `enabled` is unknown, not an opt-out.

For inspection or pilot enrollment, save the returned `policy_snapshot` object as JSON under a workspace-local evidence path and pass `--policy-snapshot <relative-path>` to status. The snapshot has exactly `contract: v2`, `policy_mode`, `policy_origin`, `initial_registry_status`, `initial_registry_digest`; only successful initialization can produce one. The preview preserves its original effective mode and enablement, flags a changed resolved config mode as `policy_drift: true` without changing policy, reports current registry readiness separately, and rejects removal of a previously ready registry. An initially missing `opt_in` registry appearing later does not implicitly enable the pinned workflow. Explicit opt-in initialization requires an approved intent; status alone does not authorize it. Snapshot shape validation is not provenance, workflow binding, or approval evidence; a caller-supplied snapshot is never a trusted gate receipt.

Definition 6 delivery pins policy/intent through the default core protocol; the retained Batch E pilot uses the old receipt shape on its pinned v5 harness. Do not populate knowledge state in v1 or excluded workflows. Standalone v1 `plan`, `result`, `complete`, and `stale` are index-based diagnostics, not v6 authority. Runtime schema remains 1. No silent in-flight upgrade.

### Project knowledge v2 enforcement rehearsal (inactive)

The Batch C `intent` and `reconcile` primitives are read-only. Enrolled Batch E pilots must use the runtime adapter for live checkpoints; the raw commands alone are not gate evidence. The orchestrator owns provenance: obtain real approval, retain the approved plan digest and exact product/verification/knowledge paths from that approval, and capture/pin the aggregate Git baseline before the first mutating dispatch (including preparation). Never accept a child-authored receipt, hash or exclusion as authority. Save the successful status `policy_snapshot` object and its raw SHA-256 in workflow-owned evidence. Config changes do not silently change pinned enablement; invalid config blocks.

Example bind (all refs workspace-relative; SHA values supplied from trusted evidence, not recomputed from a changed file to make a check pass):

```bash
python .agents/scripts/check_knowledge_targets.py intent --root . --contract v2 \
  --workflow-id <id> --implementation-plan <plan> --approved-plan-sha256 <sha> \
  --approval-ref <approved-event-id> --policy-snapshot <snapshot> --policy-snapshot-sha256 <sha> \
  --baseline <aggregate-baseline> --baseline-sha256 <sha> --planned-path <exact-path> ...
```

Persist only the returned `knowledge_intent` object and pin its raw file SHA-256 in orchestrator-owned runtime evidence (`execution.project_knowledge.intent` for the pilot). It includes original policy, workflow/approval/plan identity, exact cumulative scope, normalized declaration/digest, baseline/prospective registry maps, baseline reference/digest, accuracy-doc hashes and optional staging evidence. The initial baseline must be current outside declared control artifacts; the initial registry must match its pinned identity. An explicit approved opt-in initialization uses `--propose-opt-in-bootstrap`; disabled stays inactive. Revision uses `--previous-intent <ref> --previous-intent-sha256 <sha>` and the original aggregate baseline and policy. Preserve earlier scope, document and registry obligations. Revisions with prior mutations supply the last accepted result via `--previous-result <ref> --previous-result-sha256 <sha>`. The original aggregate baseline stays fixed; current bytes must match the accepted result (including pending results), and the last accepted registry row becomes the transition floor. Prior fulfilled docs cannot revert. Use immutable prior intent refs and result refs for lineage/retention. Only explicit rationale-to-capture promotions are permitted: pass each prior normalized rationale's canonical SHA-256 via `--supersede-rationale` in both plan and bind, with new explicit approval. No weaker decisions, target removal or destructive registry change. Re-run even when the existing topology skips PLAN_REVIEW. Store prior receipts for audit; do not rewrite them.

Use `--control-path <exact-ref>` only for verified orchestrator-owned planning Markdown or workflow runtime/evidence files, never production/verification paths, policy, index or domain docs. No directory-wide exemption. The tool restricts these to the plan folder and canonical workflow evidence/state paths; the orchestrator must independently verify artifact ownership. Pin the exact control refs in intent; later calls default to them and cannot change them. A cumulative approved revision may add verified refs while retaining prior exclusions. For v2 use the read-only `check_knowledge_targets.py baseline --contract v2 --root .` command and persist only its returned `baseline` object before mutation. Its sparse entries map dirty/untracked paths to SHA-256 and mode, or null for absence. Legacy v1 baseline format is unchanged. The v2 comparator detects Git executable-mode changes where supported and refuses hidden/unmerged index entries and nonregular changed entries. Ignored files, nested worktrees, staged-versus-working-tree distinctions and concurrent mutations remain subject to existing boundary evidence; it is not exhaustive filesystem monitoring. If mutation ownership or baseline completeness is uncertain, block, not skip.

```bash
python .agents/scripts/check_knowledge_targets.py reconcile --root . --contract v2 \
  --workflow-id <id> --intent <ref> --intent-sha256 <sha> --phase result \
  --dispatch-baseline <ref> --dispatch-baseline-sha256 <sha>
```

Before each mutating dispatch run the same command with `--phase preflight` (no dispatch baseline); `ready` or legitimate `not_enabled` is the expected outcome, not a transition permission. Run after every relevant accepted mutating return (preparation, implementation, delegated production, tester including PRE, remediation) with that dispatch's verified baseline and the pinned aggregate baseline. An explicit approved multi-dispatch schedule is bound via `intent --staging-ref <approved-schedule.json>`, exactly `{"writer_dispatch_id":"<id>","before_writer_dispatch_ids":["<id>"]}`. Reserve distinct orchestrator dispatch IDs before approval. Raw reconcile requires `--dispatch-id` when allowing pending; only named earlier returns are eligible. The pilot also checks stage and accepted writer deadline; no pending in final TESTING, review or completion. The designated writer must have an accepted result before review when a schedule exists. For the explicit OMP native subpilot, the existing advisor session binding and native task hook correlate the reserved logical ID with the native ID; other runners retain manual evidence and are not certified. Outstanding rows/docs are reported individually; unauthorized paths, unexpected registry rows, deleted existing registry, invalid changed docs and changed accuracy evidence are failures even when pending is permitted. After the first accepted result for an intent, supply its latest hash-pinned receipt via `--previous-result <ref> --previous-result-sha256 <sha>` at later checkpoints; this catches fulfilled obligations reverting to pending and raw registry-only changes. The orchestrator owns the checkpoint sequence and must preserve previous receipts across revision. One designated index writer per workflow; serialize index mutations, verify pre/post ownership and reject concurrent changes. A partially applied registry may contain last accepted transition rows or final approved rows only; no unapproved intermediate mappings. The checker does not supply cross-process locking or distinguish simultaneous edits with identical approved semantics.

Before code review run the same reconcile command with `--phase review` (no dispatch baseline or pending flag). Store the exact successful review-readiness JSON and pin its SHA; the orchestrator must associate it with the actual accepted review event and cycle. The review snapshot covers aggregate changed file bytes/mode/absence, raw registry and accuracy-doc identities. Before completion run `--phase complete --review-receipt <accepted-readiness-ref> --review-receipt-sha256 <sha>`; a changed relevant snapshot or intent needs normal re-review, not a newly generated receipt masquerading as accepted review. Inactive knowledge also pins the ordinary approved delta for review and completion; existing review/approval guards remain required. No result or review receipt is authorization by itself.

Structured outcomes: result accepts only passed, enabled_no_capture_required, legitimate not_enabled, or explicitly scheduled pending; review/complete accept only passed, enabled_no_capture_required, or legitimate not_enabled. Exit 1 is findings; exit 2 unusable evidence; missing/malformed output or an unrecognized outcome blocks. Exit 0 alone never establishes v2 guard success. In addition to per-call checks, the orchestrator must retain accepted dispatch evidence and ensure no completed operation is rolled back, no unauthorized write is hidden by a later revert, and all pending work is due before review. Do not replace independent testing/review/advisor guards.

Historical pilot compatibility: Batch G changes live pilot evidence shape and requires the v2 baseline; do not resume pre-G nonterminal pilot records with the new checker or reconstruct past baselines. Finish them with their pinned previous harness or restart an explicitly approved isolated pilot. Historical completed records retain receipt-based validation. Use v1/pilot calls only on their pinned v5 harness. Installed-runtime proof and explicit release acceptance remain separate gates for the v6 candidate.

### Project knowledge v2 consumption rehearsal (inactive)

The read-only resolver selection is a per-dispatch manifest, not a persistent capability registry, access grant, or gate. Keep its raw JSON/hash with other orchestrator-owned dispatch evidence. After an actual agent handoff, if a read report is present, preserve its exact JSON/hash and run:

```bash
python .agents/scripts/resolve_knowledge_context.py record --root . --contract v2 \
  --workflow-id <id> --role <role> --session-id <same-session> --dispatch-id <same-dispatch> \
  --selection <ref> --selection-sha256 <sha> --report <ref> --report-sha256 <sha>
```

The report object has exactly contract: knowledge-read-report/v1, binding (workflow_id, role, session_id, dispatch_id), selection_sha256, reads (exact path and sha256 for each actual read). Record verifies identity, membership and digest against the saved selection; it distinguishes reported_reads, reused_reads, unread_refs and reusable_reads. Current registry/doc hashes are checked again. The result is explicitly agent_report_only, not independent proof of provider delivery or read execution. Do not infer actual reads from selection, prompt delivery, a successful gate, or missing output. Missing/malformed report or context selection failure is an optional context gap, not a reason for redispatch or new blocking state. Store only accepted receipts in workflow evidence.

Within the same verified native session and role, a later select may take `--prior-receipt <ref> --prior-receipt-sha256 <sha>`. Recompute exact scope, current registry and selected doc hashes; reuse only accepted current reads when workflow, role, session, scope, registry and document identities still match. Do not pass prior receipts across agents or new/resumed sessions without proven identity/retained context, after compaction that may discard the read, after relevant source mutation, or when the actual identity is unknown. Changed scope/doc/registry, stale or unavailable requested freshness, missing receipts or unread references require ordinary fresh selection; no persistent cache or model call. A repeated reference is cheap relative to an unverified reuse. The resolver never writes the evidence itself. Mandatory context, project gate, result/dispatch assurance and Batch C enforcement stay independent. Report selection/consumption gaps and bounded overhead in existing workflow evidence; no new runtime schema/state/version. Default production activation requires installed-runtime proof and release acceptance; the explicit pilot uses these consumption contracts now.

### OMP native knowledge subpilot (Batch H)

Only for a new explicitly approved OMP v2 pilot with independently approved advisor checkpoint enrollment. Add `execution.project_knowledge.native_guard` equal to `.agents/orchestration/runtime/<id>-evidence/knowledge-native.json`. Use the existing `advisor_checkpoint_bind` to bind the main session; then call `knowledge_dispatch_arm` with workflow_id, reserved logical dispatch_id and role before the first child dispatch (initializes the journal). Arm again before each implementer, tester or code_reviewer task; this is not approval. For the native subpilot, replace manual pilot steps 3–4 with this boundary procedure. The native hook checks state/role and runs preflight with baseline capture or review readiness, saves immutable evidence and the correlated native ID before allowing the single task. It observes terminal child lifecycle through the existing advisor inventory. No parallel or nested tasks in this serialized subpilot. Do not enable advisor checkpoint implicitly or change routing. Missing binding is not a certified pilot; do not proceed without explicit successful bind/arm.

After a mutating return, accept the ordinary role result and run `knowledge_runtime.py --root . --state <runtime> --phase result --dispatch-id <reserved-id>` (add --allow-pending only when approved). The adapter derives the boundary baseline, rejects mismatched caller baselines, and requires the matching terminal native event. Pin result as usual. Before another task or completion outstanding native mutations must be reconciled. For review, use the exact readiness pointer stored in the native journal; accept only the actual completed reviewer result. The terminal validator verifies native result and reviewer lineage. Failed/aborted mutation returns still require reconciliation, not a successful task verdict. A missing lifecycle event blocks; repair evidence through explicit runtime review, never invent a completion. Manual/non-OMP pilot remains available but not native-certified. No provider attestation or exhaustive shell/mutation interception is claimed. Do not resume an in-flight manual pilot as native.

For optional context use `--runtime-state <runtime>` on select and record; the accepted mutation epoch invalidates reuse after any accepted mutation (conservative, not capability-specific). For byte-assured dispatch record also takes `--assurance-dir <dir> --assurance-input <input> --binding-sha256 <caller-held-hash>`. This verifies active frozen refs, bundle and binding identities and exact bound prompt; where native journal is enabled it also checks the observed task prompt hash and terminal event. Without verified delivery/epoch do not reuse reported reads in enrolled native pilots. Selection remains advisory; record failure does not waive enforcement. This does not prove provider delivery or agent read execution.


## Approval Boundaries

The orchestrator is the workflow approval owner. Write-owning agents verify authoritative approval evidence supplied by the orchestrator; they must not independently re-request approval when a still-valid approved scope already covers the intended mutation. A write-owning agent invoked directly outside an approved workflow must obtain explicit user approval before its first workspace mutation.

User approval is required before implementation when the selected workflow reaches an approval state. Approval is scope-bound: accepted review findings that stay within the already approved production and verification scopes may proceed to the appropriate remediation owner, while findings that expand either scope must return to an explicit remediation approval state before mutation.

The orchestrator must record:

- The exact requested scope.
- The files, modules, or artifacts expected to change when known.
- Material migrations, dependencies, external effects, or destructive operations.
- The user's approval status.
- The approved scope that write-enabled agents may act within.

If implementation expands beyond the approved scope, return to the relevant review or approval state.

Every implementation or remediation scope must account for the risk-based documentation/comment policy in the canonical implementer instructions. The accountable implementer—or an explicitly delegated worker with an accepted implementer-compatible handoff—must supply `documentation_updates`, a `comment_coverage` assessment including justified `not_required` entries where appropriate, and successful `compile_validation` before the workflow can advance. A worker validation gap must be resolved by the accountable owner, never counted as a pass. Missing documentation or intent context blocks handoff only when the policy requires it; trivial/self-evident logic does not require artificial comments. The approved verification scope must cover tester-owned artifacts required by the verification plan; missing mandatory tester evidence blocks completion.

## Failure, Timeout, and Blocked Handling

- If an agent is missing required context, move to the workflow's clarification or blocked state instead of guessing.
- If an indexed MCP or specialized connector fails, use the documented fallback and record the limitation in metadata.
- If a spawned explorer times out, the parent continues targeted exploration and does not spawn a replacement explorer for the same task.
- If an implementer finds an out-of-scope issue, preserve the current changes, record the blocker, and return control to the orchestrator.
- If tester reports `environment_or_tooling`, `verification_plan_gap`, or `unknown`, route to the workflow's `BLOCKED` handling instead of guessing or mutating production code.
- If a review finding is uncertain, gather evidence before routing it to remediation.
- Never transition to `COMPLETED` while a required approval, blocking finding, failed compile/build, failed or blocked mandatory tester verification, unresolved mandatory artifact, incomplete documentation/comment assessment, or a required documentation/comment update remains.

## Stage Clock and Wall-Clock SLO

Testing stages carry a wall-clock SLO so a stalled dispatch becomes visible instead of silently consuming hours. The clock is advisory telemetry: it never drops obligations, weakens a guard, creates a transition, or replaces the effort-based `design_budget`.

Maintain an optional `execution.stage_clock` object while a tester-owned stage is open:

```yaml
stage_clock:
  state: PRE_IMPLEMENT_TESTING | TESTING
  dispatched_at: <ISO-8601 timestamp recorded before spawning the tester child>
  returned_at: null            # set when the child returns
  slo_minutes: null            # null = default; may only exceed the default
  slo_scope_reason: null       # required by contract when slo_minutes is set
  checked_at: null             # last check_stage_clock.py run
  elapsed_minutes: null        # final elapsed recorded at child return
  status: within_slo | exceeded | unmonitored | unknown
  escalations: []              # {at, elapsed_minutes, slo_minutes, action, decided_by}
```

Default SLOs: `PRE_IMPLEMENT_TESTING` 30 minutes, `TESTING` 20 minutes. The clock resets on every re-entry of the state (each remediation/retest cycle is a fresh clock), and partitioned PRE integration stays covered by the PRE clock.

Scope adjustment: when the approved verification scope or plan is materially larger than a default cycle, the orchestrator may record `slo_minutes` greater than the default, with `slo_scope_reason` pointing at the approved scope evidence. A value below the default is invalid; `check_stage_clock.py` enforces `max(default, recorded)` and warns on a below-default or reason-less recording.

Orchestrator duties:

1. Before spawning a tester child in `PRE_IMPLEMENT_TESTING` or `TESTING`, run `python .agents/scripts/tester_stage.py open --root <workspace> --workflow-id <id>` with the assigned case and requirement IDs; it records `{state, dispatched_at, slo_minutes, slo_scope_reason}` (the phase default explicitly when no scope adjustment is passed) and persists the updated runtime state.
2. Run `python .agents/scripts/check_stage_clock.py --root <workspace> --workflow-id <id> --json` whenever control returns to the orchestrator while the stage is open; when the child returns, run `python .agents/scripts/tester_stage.py close --root <workspace> --workflow-id <id>`, which runs this checker and records `checked_at` and, at a delivered return, `returned_at`, `elapsed_minutes`, and the final `status`.
3. On `exceeded`, append an escalation entry `{at, elapsed_minutes, slo_minutes, action: surfaced_to_user, decided_by: user}` and surface the exceedance to the user at the next interaction point; the user decides whether to keep waiting, abort, or re-dispatch. The orchestrator never aborts a child on the clock alone.

Timestamps are ISO-8601 with an explicit timezone offset. Legacy records without `stage_clock` fall back to the newest `history` entry timestamp whose target equals the current state; a missing fallback yields `unknown`, not a pass or fail.

## Stage Return and Dispatch-Loss Guard

A tester-owned stage must always have a computable return status derived from durable files, never from a live wait handle or an in-process poller. When a dispatch runs as a resumed turn of an existing agent session, the runtime wait primitive has no tracked task and returns immediately (`Nothing to wait for`); that is a mechanism property, never evidence that the stage finished or failed. This guard makes cycle delivery testable by identity and bounds every wait.

Maintain an optional `execution.dispatch_return` object while a tester-owned stage is open (additive; `runtime_schema_version` stays `1`):

```yaml
dispatch_return:
  cycle_token: <nonempty string generated by the orchestrator for this dispatch>
  handle: tracked_task | resumed_turn
  wait_started_at: <ISO-8601 timestamp recorded before spawning the tester child>
  status: waiting | handle_lost | dispatch_lost
  checked_at: null            # last check_dispatch_return.py run
  last_verdict: null          # delivered | in_progress | not_started | stale_leftover | unknown | unmonitored
  triage: []                  # {at, evidence, action, decided_by}
```

Stage-return verdict — a pure function of durable files, computed by `python .agents/scripts/check_dispatch_return.py --root <workspace> --workflow-id <id> --json`, with `T` the current `execution.dispatch_return.cycle_token`:

| Verdict | Condition |
|---|---|
| `delivered` | a canonical report slot (`test-report.json`, or the `pre-test-report.md` fenced YAML) carries `cycle_token == T`; the report wins over the sidecar |
| `in_progress` | the evidence-directory sidecar `cycle-state.json` carries `cycle_token == T` and no report carries `T` |
| `not_started` | neither the sidecar nor a report carries `T` |
| `stale_leftover` | the sidecar or a report carries a superseded token; readable history, never a wait-exit condition |

Delivery is defined by token equality only. A report whose `cycle_token` differs from the current token belongs to a superseded cycle regardless of file mtime or content similarity: it stays readable history and never satisfies the current cycle's return check.

Orchestrator duties:

1. Before spawning a tester child in `PRE_IMPLEMENT_TESTING` or `TESTING`, the same `tester_stage.py open` run generates a fresh `cycle_token`, takes the declared return handle (`tracked_task` for a fresh tracked dispatch — the default per `DISPATCH_CONTRACT.md`; `--handle resumed_turn` only for an explicitly declared session-reuse dispatch), records `{cycle_token, handle, wait_started_at}` beside the stage clock, and persists the runtime state.
2. Run `check_dispatch_return.py` whenever control returns to the orchestrator while the stage is open, and at least once per wait budget while waiting; `tester_stage.py close` runs it and records `checked_at` and `last_verdict` (exit 0 delivered, exit 3 not delivered). The checker is a single-shot read-only checker, not a blocking waiter.
3. Treat `delivered` as the only wait-exit condition, then apply the normal report and transition guards.
4. If a wait primitive returns immediately without a result after any dispatch, record `status: handle_lost` and switch entirely to the checker protocol. Improvised in-band polling (for example a Python loop watching `test-report.json` change) is prohibited: it holds wait state in a fragile process whose death is unobservable.
5. At the budget boundary (the wait budget) with a non-`delivered` verdict: if the sidecar is fresh (`updated_at` within the checker's staleness threshold), extend exactly once to the hard cap (2x the budget) and append a `triage` entry; otherwise probe the child channel once.
6. At the hard cap with a still-fresh sidecar, stop extending and surface the exceedance to the user with a `triage` entry; the user decides continue, re-dispatch, or abort. The orchestrator never aborts a child on the clock alone, and a live dispatch is never recorded as lost.
7. On a stale or absent sidecar with a silent probe, record `status: dispatch_lost`, record `execution.blocker` as `{classification: environment_or_tooling, cause: dispatch_lost, detail: <evidence>, resume_target: TESTING | PRE_IMPLEMENT_TESTING}`, and route through the existing `testing_blocked` / `pre_testing_blocked` event into `BLOCKED`. The user decides resume via `resume_testing` / `resume_pre_testing`; this routing drops no obligations and weakens no guard.
8. A report arriving after its cycle token was superseded (including after `dispatch_lost`) is late evidence: record it in metadata or report history, never auto-apply it, and never let it create a transition. A re-dispatch generates a new token.

The guard composes with the stage clock: the wait budget is the effective stage-clock SLO (`max(default, recorded)` — a longer wait is a scope adjustment recorded through `stage_clock.slo_minutes` with its reason rule, never a second budget field), the hard cap is 2x that budget, escalation and abort decisions stay with the user, and the read-only checkers `check_stage_clock.py` and `check_dispatch_return.py` never mutate runtime state. The orchestrator persists these blocks by running `tester_stage.py`; `tester_stage.py` writes only `execution.stage_clock`, `execution.dispatch_return`, and `metadata.updated_at`. `status: handle_lost | dispatch_lost`, `triage`, `escalations`, and every transition remain orchestrator decisions that the orchestrator records itself.

The field lists in the duties above define what is recorded. When the script cannot run, the orchestrator records the same fields by hand and validates the state with `validate_runtime_state.py --state`.

`tester_stage.py open` starts both blocks fresh for the new attempt and does not carry the prior attempt's `triage` or `escalations` entries over; before a re-dispatch `open`, the orchestrator records any user re-dispatch decision in `history` or `metadata`. A delivered return is recorded once: a repeated `close` for the same token keeps `returned_at`, `elapsed_minutes`, and the final `status`.

### Dispatch telemetry

`tester_stage.py close` appends one JSON record per delivered tester dispatch attempt to `<workflow_id>-evidence/dispatch-metrics.jsonl`, and `tester_stage.py open` appends one `superseded_unclosed` record for a prior attempt that was never closed. A record carries the attempt identity (`workflow_id`, `phase`, `cycle`, `attempt`, `cycle_token`), `dispatched_at`, `returned_at`, `elapsed_minutes`, the declared intake size, `usage`, and `interruptions`. Token usage comes only from the orchestrator's `--usage-json`; a value the runtime cannot supply is recorded as `null`, never `0`. Telemetry is measurement only: no guard, verdict, transition, or exit code reads it, a write failure changes none of them, and `tester_stage.py summary` aggregates the records for a later user decision.

## Completion

A workflow is complete only when its terminal-state guard is satisfied and the runtime state contains:

- Final outcome summary.
- Relevant artifact references.
- Compile/build, tester verification, and review status when applicable.
- Documentation updates and risk-based comment coverage assessment, including justified `not_required` entries.
- Deferred issues or residual risks.
- Final metadata and transition history.

The orchestrator writes a concise Markdown final report before entering `COMPLETED`, verifies that its resolved path is within the workspace and follows the discovered plan/report convention, stores its workspace-relative path in `artifacts.final_report`, and reports every requirement as `completed`, `not completed`, or `open`. Each row or section must include relevant artifact/evidence references. Use `completed` only for a requirement with its required evidence; use `not completed` for a requirement that failed, was deferred, or was intentionally left out; use `open` when the requirement remains unresolved or needs a decision. Never summarize an open or partial requirement as completed.

After any production mutation, a passing mandatory `test_report`/verification coverage is required before completion.

## Runtime Artifact Retention

Runtime artifacts are working evidence, not permanent storage. Retention is manual and opt-in: the orchestrator may suggest pruning after a workflow reaches a terminal state, and nothing is deleted automatically.

- Keep set (per terminal workflow): the runtime-state JSON; the planning, slot, and final-report artifacts it references (`pre_test_execution_plan`, `base_spec_test_manifest`, `pre_test_report`, `test_report`, final report); runner evidence, logs, and snapshots referenced by the final `test_report`, the final report, or a final review; and dispatch and boundary records of the final cycle that remain referenced.
- Also keep `<workflow_id>-evidence/dispatch-metrics.jsonl`: per-attempt dispatch telemetry is read after the workflow ends and no runtime state references it, so `prune_runtime_artifacts.py` always keeps it and never lists it as a prune candidate.
- Also keep `<workflow_id>-evidence/context-gaps.jsonl` even when unreferenced: measurement is read after completion and is never a runtime authority input. Full `handoff_ref` paths retain original handoffs through the existing reference walk; no telemetry state reference is required.
- Prune-eligible: superseded per-cycle intermediates (old selector logs, boundary audits, dispatch envelopes, report copies already represented in the final report) and environment residue (`.venv`, caches) inside the workflow evidence directory.
- Never prune: artifacts of a nonterminal workflow, or any file still referenced by a live runtime state, final report, or a cross-workflow reuse chain (check all `runtime/*.json` references before applying).
- The supported tool is `.agents/scripts/prune_runtime_artifacts.py` (dry-run by default, terminal-only, fail-closed); its summary is printed, not persisted as a new runtime file.


### Default v6 core lifecycle

For all new definition-6 feature, bug and quick-update deliveries, use `knowledge_core_bind({workflow_id: '<id>'})` in OMP before the first task; require `bound` or `already_bound` and normal persisted-state validation. If the runtime cannot provide this tool, fail closed; do not substitute a pilot or raw legacy check. Definition 6 is the activation candidate; production adoption requires F05 installed acceptance and separate release approval. Code review and DIRECT do not use core binding. Native v6 subpilot remains unavailable. It performs checked initial bootstrap and retains the actual main-session/worktree binding independently of advisor enrollment. The orchestrator retains ordinary semantic guard decisions. Before entering a core stage, complete the checked scope/plan/approval/intent sequence and use `knowledge_runtime.py --phase transition-publish --expected-state-sha256 <raw-state-sha> --core-request <ignored-request-ref>`. Request fields: `event`, `target`, `decision` (immutable pointer); only completion also carries `completion` (immutable pointer from core-complete). The decision is `orchestrator-transition-decision/v1` with workflow_id, from_state, event, to_state, guard, rationale, evidence (nonempty immutable evidence pointers) and approval_ref for explicit-user approval. It records the actual orchestrator's evaluation, not machine proof of semantic predicates. The publisher checks topology/current evidence, resolved return and current delivered tester report, validates the candidate and performs one CAS replace; completion and terminal fields publish together. Do not use a result-contract exit code as ordinary guard approval. Use ordinary `tester_stage.py open|close` before arm and after claimed return respectively; close requires the correct canonical report slot and pins delivered report bytes. Use `knowledge_core_release` only after terminal evidence verification and no retained lease; never steal a binding. The normal validator enforces the same evidence reader. This is not installed certification or a sandbox for arbitrary direct writes. All updates after binding must use the owner-specific CAS publishers.

Use the following phases with `python .agents/scripts/knowledge_runtime.py --root . --state <canonical-runtime-ref>`. Store each returned artifact as immutable exact bytes in the workflow evidence directory, and use pointers with exactly `ref` and raw SHA-256 `sha256`. For request-based phases save the JSON request and pass `--core-request <request-ref>`; for publication also pass `--expected-state-sha256 <current raw state hash>` and the indicated `--publish-operation` where applicable. Re-read state after each CAS; no exit code alone is approval.

| When | Required core operation |
|---|---|
| Before plan review | `scope-plan` with implementation plan, repeated exact `--planned-path`, approved control refs via `--control-path` and optional `--staging-ref`; save returned scope_check. `activation-plan` request `{scope_check: pointer}` (optional explicit opt-in proposal and superseded rationale digests). Retain the successful plan receipt for user review; include its pointer as `decision.plan_check` and in `decision.evidence` on the transition to PLAN_REVIEW. The later approval/bind must use this exact receipt; a changed plan returns through ordinary planning/review. |
| After approval | Record actual approval and exact role scopes through ordinary-publish; capture original aggregate v2 baseline. `activation-intent` request `{plan_check, baseline}`; save returned knowledge_intent. `activation-publish --publish-operation bind` with same pointers plus intent. Revisions reuse the original baseline and prior lineage. For scope-expanding remediation, while `REMEDIATION_APPROVAL` is pending, run scope-plan and activation-plan on the revised plan; publish its pointer in `approval.remediation_plan_check` through ordinary-publish **before presenting it for user approval**. A separate subsequent ordinary-publish records the actual remediation approval, matching knowledge/remediation approval refs and approved scopes. Bind and transition must use that exact pointer. A new remediation approval entry clears the old presented pointer. |
| Before mutation | Run ordinary dispatch preflight, and tester open for tester. `core-prepare` with `{dispatch, allowed_paths}`; save returned baseline and preflight, replace corresponding fields in returned boundary with their pointers, persist boundary. `activation-publish --publish-operation arm` with `dispatch`, exact `allowed_paths` list, and `baseline`, `preflight`, `boundary` pointers. |
| Before reviewer | `core-review-prepare` with dispatch pointer, save readiness and boundary (readiness pointer); publish `review-arm` with dispatch, readiness, boundary. |
| Actual dispatch | Include exact line `KNOWLEDGE_CORE_BOUNDARY <dispatch_id> <boundary_sha256>` in one native main task. The hook validates and publishes claim and native lifecycle; never issue a synthetic claim/admission/terminal. |
| After return | Check actual ordinary result-contract evidence and publish ordinary artifact updates. For tester, close the current stage. For pinned B2 use `activation-publish --publish-operation index-result` after native terminal and close; for older profiles retain ordinary index publication. B2 index is provisional only. `core-resolve` or `core-review-resolve` with return, ordinary_evidence, acceptance and review_report where required; persist returned receipt (mutation) and resolution with receipt pointer. Publish `commit` or `review-commit` with the same inputs and resolution pointer. |
| Completion | `core-complete` while still in CODE_REVIEW; save receipt and publish COMPLETED atomically via transition-publish with completion pointer. Run independent advisor check when enrolled. Normal persisted validation precedes `knowledge_core_release`. |

For same-state evidence updates use `knowledge_runtime.py --phase ordinary-publish --expected-state-sha256 <raw-state-sha>` with immutable candidate evidence. Runtime schema, digest/provenance checks and per-record CAS remain mandatory. Session-local workflow selection and exact workflow/boundary dispatch identity replace worktree-wide owner, lease and writer exclusivity; unrelated native tasks are not blocked by retained bindings, leases or live-parent/writer markers. Historical binding/lease fields remain readable. Concurrent writers may modify the same source file; this is cooperating enforcement, not a sandbox.

Core reviewer `review-commit` advances `execution.review_cycle` exactly once for a verified completed review (`review_accepted` or `findings_found`), atomically with its resolution. The receipt retains dispatch_cycle and completed cycle; do not separately increment it before advisor reconciliation. A blocked review does not establish accepted review evidence. The canonical reviewer report includes the exact structured `result` projection as JSON or one fenced JSON block in Markdown. Core tester open pins the canonical execution plan; arm, claim, resolution, tests_passed and completion check this identity. The PRE report remains fenced YAML (flat fields and inline ID lists); unsupported shapes fail closed. Final report references, selected IDs, pass results and evidence paths are checked before CODE_REVIEW. Evidence freshness and semantic adequacy remain ordinary guard responsibilities. Explicit design/remediation approval refs are recorded in approval.design_approval_ref / approval.remediation_approval_ref, independent of the current knowledge intent approval. Resume requires execution.blocker.resume_target. Historical v5 remains readable; live v5 must use the pinned harness. The OMP hook cannot infer an unbound legacy session's workflow identity from a generic DIRECT task; explicitly selected or resumed workflows must pass persisted version validation before dispatch. Default v6 terminal history requires the complete immutable ordinary decision/provenance chain, including reviewed plan checks and pre-intent cancellation/defer decisions. Staged v6 fixtures from the pinned v5 development harness are not production historical records. An explicit canonical runtime reference and mutually exclusive core/native identity are required for every core adapter phase; retained native journals block relabelling.

Core delegation correlates the exact native parent/child, stage, boundary, approved paths and baseline through existing nested guards and immutable lifecycle evidence. Delegation observations do not reserve a worktree-wide writer or exclude other sessions.

Before entering preparation or bypassing it at plan approval, the staged publisher checks the approved fenced preparation declaration. `codebase_prepared` checks current manifest plan identity, target accounting, scoped entries and executed compile projection. Cleanup-only semantic disposition remains the ordinary guard's responsibility. Existing advisor `check` must acknowledge completed review before transition; material concerns route through findings/remediation, not completion.

OMP must be restarted to load changed guard closures before native dispatch reflects this contract. No installed-runtime verification is implied by static or contract tests.

The workflow-scoped admission contract above supersedes historical recovery descriptions below wherever they require worktree-wide leases, owner-session exclusion or a single live writer. Historical identity and signed/local recovery evidence remain validated; they do not reserve the worktree.

F02 admission ordering: read-only core precheck precedes advisor admission; claim CAS runs only after deterministic advisor/inventory admission. A later external hook denial or inverse inventory/claim publication interruption remains uncertain and is a recovery concern. Advisor-only remediation records the fresh `check` result as `decision.advisor_check` and `advisor_concern_ids` in returned order; the immutable original reviewer event remains unchanged. Existing nested guards still check worker scope. Tester open pins verification plan and source evidence; successful resolution pins PRE manifest, preparation manifest/compile and final case evidence, rechecked before transition/completion. `ordinary-publish` cannot change review or testing limits/counters; review admission enforces max_review_cycles. No universal shell sandbox or authenticated lifecycle provenance claimed.

Direct PRE revision (v6): before `activation-intent` / `activation-publish bind` with the same approval and revised tracked implementation-plan bytes, supply `revision_decision` as an immutable ordinary `plan_revision_ready` decision pointer. Record the exact current history `entry_sequence`, prior approval_ref, authoritative guard, rationale and evidence pointers to the prior intent, new plan-check, latest resolved PRE scope-change boundary and preceding ordinary PRE revision decision. The binder verifies the actual PRE return/acceptance and current route, permits only the changed content digest of the same tracked implementation plan with unchanged scope, controls, tracking/mode/index, policy and schedule, and rejects knowledge-declaration changes/supersession or required preparation. The later `transition-publish` must use the exact decision pinned by the bind. This is recorded orchestrator semantic evaluation, not authenticated proof of unchanged expected behavior or public contracts. The standalone bind CLI retains strict new-approval behavior; ordinary plan changes outside this narrow route still require a new approval.

### Default v6 core recovery

The cooperating OMP core hook emits no-clobber `core-lifecycle-<boundary-sha>-admitted.json`, `-started.json`, `-terminal.json` records for every claimed first-level core child, independent of advisor enrollment. Admission binds actual main tool call, owner, claim and dispatch; start binds actual child identity and session-path digest; terminal binds the same started child and status. Terminal is persisted before clearing the live-parent marker. Bound core resolution requires this chain, and success requires completed native status. An unbound staged fixture without native evidence is not installed attestation. `--phase core-recovery-status` classifies an outstanding claim as unclaimed, unknown, admitted, started or terminal; missing events never imply no-start. `--phase core-interrupted` proposes a diagnostic (empty request object), then a resolution when supplied its exact immutable diagnostic pointer. `--phase activation-publish --publish-operation interrupted` accepts the exact diagnostic and resolution pointers under shared CAS, only for observed started/failed-or-aborted child with no indexed result, no live delegation, unchanged workspace or review readiness, and no independently enrolled unresolved reviewer checkpoint. It records interrupted (not no-start or failed ordinary return), consumes a slot attempt, releases the lease after state CAS and grants no transition authority. Unknown/partial mutations, lost parent/writer markers and retained locks remain blocked for explicit recovery review. Historical audit checks retained native chain, exact predecessor result, retry attempt order without replaying Git; normal v6 live validation checks the durable binding and current core evidence. No automatic ownership transfer or timeout recovery; transfer requires committed signed or local-operator recovery below.

A crash after native terminal publication but before deleting the matching parent marker can be recovered with `core-recover-parent` (empty request proposes diagnostic), then `activation-publish --publish-operation recover-parent` with the exact persisted diagnostic pointer. The operation checks current active claim/lease and the marker against the immutable native admission/start/terminal chain, refuses a retained delegated writer, and removes only the matching parent marker under the state lock. It does not release the lease or consume the claim. Observed lifecycle rejection diagnostics remain unlinked retained evidence, never authority. Other retained-marker/lock recovery still requires explicit evidence and review.

Historical F03 checks now also compare immutable dispatch role/ownership and approved scope, ordinary return identity, verified acceptance event, unique persisted result index, preflight/result/readiness identities and predecessor digest, actual mutation scope, pending deadline, and the current completion snapshot/report lineage. Checks do not replay Git, current source files or today's schema registry. An adversarial fixture rehashes substituted acceptance/receipt/resolution pointers and is still refused for semantic inconsistency. This is retained-evidence validation, not authentication of the original user approval or a new ordinary decision.


F03 recovery follow-up: `core-no-start` accepts a claimed boundary only when the cooperating main task guard itself recorded a durable exact synchronous pre-start veto before returning a blocked admission (no admission/start/terminal receipt); absence or a later external veto is not evidence. Use empty request to propose the native diagnostic, persist it, propose resolution, then CAS publish `no-start`. `core-recover-writer` proposes exact recovery diagnostic only when the parent is terminal and an independent matching writer-terminal receipt supersedes the retained reservation; publish `recover-writer` under the state lock with the persisted diagnostic. This clears only the reservation, never the lease or claim. Recovery status includes unreconciled paths for mutation boundaries. Publication rejection diagnostics are observations only. Unknown execution, partial mutations, orphan locks and foreign live sessions remain fail-closed; no force release or automated rollback.


Staged F03 explicit recovery: `core-record-partial` proposes immutable terminal failed/aborted mutation capture (original baseline, current path/mode/hash snapshot, delta, claim/native chain); `activation-publish record-partial` pins it under the exact lease without changing workflow state. Operator preserves needed content separately and explicitly restores the original workspace baseline; `core-interrupted` then verifies exact original capture before resolution and retains the partial diagnostic in history. No automatic rollback, no success or retry reset. `core-recover-lock` proposes exact structured publication-record/state/lease observation only when the same OS advisory guard is acquirable; `activation-publish recover-lock` rechecks and deletes only the original lock. `core-recover-orphan-arm` and `recover-orphan-arm` require that diagnostic, unchanged pre-CAS state, exact unclaimed lease/boundary, no indexed/native execution and recomputed baseline/readiness; release that unpublished lease only. `core-recover-binding` / `recover-binding` require verified terminal historical state, free lease, idle markers, and exact binding/owner/state digest, and remove only that binding under shared guard. Normal bound-owner release uses the same publisher. Live stale sessions must resume the original session or obtain a committed signed retirement or local operator recovery; do not silently rebind. Legacy empty/unsafe guards and missing/contradictory execution evidence remain fail-closed. Persistent guard files are not pruning residue. This is cooperating runtime integrity, not installed or cryptographic attestation.


F03 closure follow-up: stage-artifact snapshots are content-addressed exact bytes captured under resolution publication and retained by resolution references; historical audit verifies the copies rather than mutable canonical report slots. Ordinary transition publication retains immutable transition provenance (history prefix, ordinary decision, exact resolution, approval snapshot, blocker, actual advisor check and completion). Recovered no-start/interrupted attempts have no ordinary return; an explicit ordinary decision may consume only the exact latest recovery resolution on the existing original stage BLOCKED edge, with the original resume target and recovery pointer in decision evidence. It grants no success and preserves slot retry accounting; existing cancellation permits terminal binding cleanup when the original workflow cannot resume. Completed native execution with missing ordinary return is eligible for interrupted recovery only after the same exact no-index/idle/baseline checks. Same-session lifecycle callbacks may reconstruct correlation from immutable native admission plus exact active claim and lease; missing callbacks or unverified cessation remain quarantined, not synthetic terminal events. Live binding transfer is prohibited unless a signed retirement or committed local operator recovery below succeeds; do not infer cessation from absent files or process timeouts. Windows publication lock and native fixture tests are separately configured. Candidate pruning apply holds the publication guard across validation and deletion.


### F03 signed and local cooperative owner recovery

Keyless startup is the supported default, requiring no provisioning or enrollment. Signed recovery is optional: before original bind, the operator may supply `KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY` (base64 Ed25519 DER SPKI); the binding pins its SHA-256. Before any transition, intent, boundary history or output, publish `enroll-recovery-authority` with `{"public_key":"<same public key>"}`. No private key or signing service belongs in the workspace. A key pin always means signed-only.

Fresh keyless bindings can instead explicitly enroll with `{"mode":"local_operator_cooperative","trust_choice":<immutable evidence pointer>}` under normal CAS while the worktree is free, parent idle and original binding present. The per-workflow recorded choice must have `answer.recovery_mode: local_operator_cooperative` and nonblank `accepted_assurance_limit`; its pointer is audit provenance, not authentication. No mixed, repeated, late or retroactive enrollment. Unenrolled instances remain quarantine-only without blocking startup.

For signed mode, independently stop and prevent restart of the original main, children and detached writers and retain independent source evidence. Compute the new actual main identity as SHA-256 of its session-file UTF-8 realpath. `core-observe-owner-recovery` with `{"new_owner":"<sha256>"}` returns the exact state/owner/claim/lease/native/marker/history/workspace observation. Preserve partial mutation before restoring the exact baseline. The independent authority appends `reason`, nonempty immutable `cessation_evidence`, `all_execution_stopped: true`, `restart_prevented: true` and signs the exact JSON bytes outside the harness with Ed25519. Persist `{"statement":"<base64 bytes>","signature":"<base64 signature>"}`; publish `recover-owner` with its `retirement` pointer. Never ask an agent to sign or invent cessation evidence. Signature verification authenticates that declaration, not the process tree or user identity.

For local mode, start the replacement OMP session and attempt bind; its refusal reports `requesting_session_sha256=<digest>`. In the operator's own terminal run `python .agents/scripts/knowledge_operator_recovery.py status --root . --workflow <id> [--new-owner <digest>]`, then `recover --root . --workflow <id> --new-owner <digest> [--evidence <path> ...]`. Console input comes only from `/dev/tty` or Windows `CONIN$`/`CONOUT$`, never stdin, argv, environment, JSON or tool grants. Type `<workflow> <observation-sha-prefix-12>`, `STOPPED`, `NO-RESTART`, a nonblank reason and `declared_by`; commit confirmation is `<workflow> <declaration-sha-prefix-12>`. The audit retains OS user, host, PID, UTC times and transcript. A delta captures the declaration and exits 3 without changing state: preserve content, restore the exact baseline, then `commit --root . --workflow <id> --declaration <ref>`. Wrong confirmations/refusals before writes leave no records; no console exits 2, other refusals 1, committed recovery 0. An agent-facing API, `confirm`/`approval` fields or exec approval never commits a local transfer; cooperating executor guards refuse recover/commit invocations, not reads or compilation.

Local records use `assurance: local_operator_cooperative` and `independently_attested: false`. It does not protect against a same-OS agent or process that deliberately forges declarations, drives the console, or bypasses guards. The user accepted this limit. It is not external attestation, host fencing or native proof of cessation. B3 infrastructure evidence and B4 planner-window cessation remain signed-only via `authority()` and signature verification; local authority and `operator_cessation` are ineligible.

Both modes verify the original binding, exact observation, absence of indexed ordinary return and restored baseline. One state CAS appends `owner_transfers`; claimed work records only `interrupted`, consuming one slot attempt (B2 `not_delivered`), never success/no-start/native terminal or transition authority. Idle transfer changes no workflow history. Signed lineage uses the signed envelope and `external_cessation`; local lineage uses `knowledge-core-operator-commit/v1` pinning `knowledge-core-operator-retirement/v1` and `operator_cessation`. Local authority has distinct contract `knowledge-core-recovery-authority/local-operator-v1`; mixed lineages fail closed. Retired owners lose admission, mutation and bind; their children lose live-parent ownership. New boundaries carry `owner_epoch = len(owner_transfers)`.

Records are no-clobber and precede CAS; only the state-published pointer grants authority. A pre-CAS refusal/conflict leaves unreferenced orphans, unchanged effective owner and surviving-process output listing orphan paths. Never automatically remove orphans. After CAS the transfer is committed, never reported unchanged or rolled back. Cleanup removes only the exact retained markers/lease; re-read state and replay `recover-owner-cleanup` with the latest committed pointer and current SHA after a crash or cleanup failure. Ambiguous publication is reported unknown: reconcile durable `owner_transfers` and state SHA before retry or cleanup. No cross-file atomicity is promised. Retain original `core-owner-binding-<sha>.bin`, `core-owner-state-<sha>.bin` and operator records as immutable evidence; historical validation checks exact authority, observation, history and boundary prefixes without rewriting bytes.

#### Legacy and historical disposition

Classify read-only using `core-recovery-status`, `core-history` and operator `status`. Idle enrolled workflows may transfer. Claimed enrolled work without an indexed return may transfer after exact baseline restoration (review readiness unchanged), retaining any observed delta first. Indexed ordinary returns require ordinary reconciliation by the original session, otherwise quarantine-and-successor. Known native veto uses `core-no-start`; retained publication locks use `core-recover-lock`; exact native-terminal parent/writer markers use `core-recover-parent`/`core-recover-writer`. Foreign markers remain blockers. Retained bootstrap lock, planner window, partial_recovery and advisor checkpoint/enforce are typed blockers; resolve only through their existing routes (planner cessation stays signed-only).

Unenrolled legacy, indexed-return deadlocks (archive A), invalid immutable historical decisions (archive B) and retained bootstrap locks use **quarantine-and-successor**: leave binding, state, evidence and worktree bytes untouched; start a successor in a separate Git worktree and record a `legacy-disposition` note. Never rehash history, synthesize a transition or label the original repaired/completed. Archive A's moved-aside binding was a historical non-canonical operator action, not a supported recovery.

#### Staging, retry and rollout limits

Before approval reserve every early mutating dispatch ID (PRE tester and early producers) in execution order, placing each likely bounded retry immediately after its first attempt. The designated writer comes last. Pending knowledge is allowed only for named earlier IDs. Writer retries and every post-writer retry require explicit reapproval because one logical slot admits one success per state entry. B3 reservation behavior and ceilings are unchanged.

Ship compatible readers with writers. Before any local enrollment, quiesce incompatible writers and restart every OMP session in the worktree to load the new guard; old readers intentionally fail closed on local-enrolled instances. Never auto-enroll or silently replace signed policy. Until the separate installed local-console acceptance row is PASS and release approved, offer local mode only on explicit user request, disclosing NOT RUN. No B1–B4 activation, migration or retroactive authority. Rollback retains evidence and quarantines local instances rejected by older readers.


### B1 reader-first profile and request diagnostics

The existing definition-6 unprofiled core continues to read/write `knowledge-plan-check/v2`; no active instance is silently migrated. The supported explicit `execution.project_knowledge.contract_profile` value `knowledge-core/b1-v1` pins strict history and `knowledge-plan-check/v3`. V3 includes the normalized preparation declaration, canonical declaration digest and checked scope digest alongside the original plan SHA and scope-check pointer. Live check/bind/context verify current plan bytes and projection; historical replay verifies retained receipts rather than replaying today's mutable plan. Transition and intent provenance carry the pinned profile for B1 instances. Other contract IDs and topology remain unchanged. Unknown explicit profiles and mixed v2/v3 receipt combinations fail closed.

Fresh B1 enrollment is guarded by the source release switch `B1_PROFILE_WRITER_ENABLED` (off in this patch). Enable only after regression and verified quiescence of incompatible older sessions/writers; old software cannot be assumed to respect a new profile field. Disabling future enrollment never downgrades initialized B1 instances. Keep B1-capable readers after any B1 record exists; no migration/downgrade operation or historical H1 repair is enabled here. Existing explicit terminal cleanup rules remain unchanged.

The runtime CLI supports read-only `--phase core-request-preflight --preflight-operation <operation> --core-request <ref>` for transition-publish, ordinary-publish, activation-plan, activation-intent, core-prepare and core-review-prepare. It runs existing validators without CAS publication. Its result and typed recovery hints do not authorize dispatch, transition or approval; always revalidate at the actual operation. Request-field diagnostics include operation, field path, expected shape and recovery hint. Publication reports observed runtime JSON SHA and whether bytes changed; an ambiguous post-CAS failure reports unknown mutation attribution, not an assertion that nothing changed. This is not a workspace delta or native cessation proof.

`--phase core-request-build --preflight-operation <operation> --core-request <ref>` is a read-only constructor for the same six operations. Input is `{ "fields": {...}, "evidence_refs": {"field": "explicit workflow evidence path"} }`; the constructor hashes exact named evidence without choosing it. For a transition draft, pass `event` and `target` in `fields`, and `decision_fields` containing the orchestrator's explicit `rationale`, `evidence`, and applicable `approval_ref`/other ordinary fields. The builder derives identity and guard from the existing model and rejects misplaced fields; it never generates approval or guard evidence. A `decision_draft` is not a receipt: persist exact draft bytes as ordinary evidence, supply its pointer as `decision`, then preflight and publish through the existing guard/CAS. Both build and preflight reject a supplied stale expected state SHA. Neither publishes state nor grants authority.

### B2 rollout and rejected-return routing

The independent pinned `knowledge-core/b2-v1` profile inherits the B1 plan-check v3 contract and adds protected indexing, immutable tester delivery revisions and resolution v2 with explicit accepted/rejected/not_delivered disposition. Existing B1/unprofiled readers remain supported. Fresh B2 enrollment is disabled (`B2_PROFILE_WRITER_ENABLED = False`); require regression, compatible old-writer quiescence and review of accounting before release. Rejected return uses the existing stage-specific BLOCKED event, exact latest resolution and logical slot, and explicit blocker; no ordinary payload is fabricated. CODE_REVIEW and REMEDIATION have no matching direct BLOCKED resume; do not invent one. Same-slot retry retains existing two-attempt and schedule/review limits; correction charges derive from sealed successors and retry after rejection. B3 owns broader category reservation and settlement. For a sealed B2 tester boundary without an indexed ordinary return, `core-interrupted` / `activation-publish --publish-operation interrupted` require positive native terminal evidence, explicit `return_unavailable_reason`, idle delegation, and exact original baseline restoration (retain partial-mutation evidence where recorded). The diagnostic and resolution pin the same delivery revision and claim; `not_delivered` refers only to ordinary return, not to the report seal. Prefer normal resolution if a valid ordinary return exists, or exact rejection if invalid; do not use interruption to bypass an indexed result. Without native terminal, owner retirement requires either the existing pre-provisioned signed authority with independent cessation/restart-prevention assertion, or a committed explicitly enrolled local operator declaration; both retain exact pre-retirement state, require no indexed result and restored baseline. The state SHA binds the revision without changing the signed retirement format. A seal cannot prove native cessation. Existing no-start veto and unknown-lifecycle refusal remain outside those committed recovery routes. `recover-lease` checks the exact latest committed boundary, releases only its matching lease, and repeated cleanup with an already-free worktree is a state-byte no-op; owner cleanup remains replayable in either mode. No additional automatic recovery for foreign identity, missing retained bytes, unresolved mutation, integrity or advisor obligations is granted.

## Harness profile admission and correction

`knowledge-core/harness-v1` is a separate raw profile, never a B1–B4 capability alias. `HARNESS_ENROLLMENT_ENABLED` remains false in this code stage; no B-family switch changes. Fresh workflows stay unprofiled. Existing pinned harness instances continue every prepare/arm/claim/resolve/commit/correction/refusal/transition/complete/release/recovery operation when enrollment is off. R0 readers/diagnostics are staged only: installed acceptance/restart (TASK-013) and explicit default activation/restart (TASK-017) need separate authorization. Rollback switches enrollment off and drains/releases existing instances before downgrading below this reader. Never delete old evidence to downgrade.

Harness bootstrap requires a linked worktree and no other nonterminal runtime of any kind. Under the state lock it writes exact immutable Git identity, creates the exclusive occupant, then CAS-publishes the fragment. Crash after identity/occupant is resumed by the same pristine workflow and identical bytes; pristine reservation has no cancellation or timeout takeover. Bind, prepare and settlement recheck identity/occupant. Release compares exact diagnostic-pinned bytes, removes occupant then binding, and tolerates already absent expected records; replaced occupants refuse without deletion. Terminal no-binding cleanup uses `core-recover-occupant`. Non-owners keep reads and thinker/UIUX tasks, not writes or other tasks. Missing session identity stays fail-closed on protected/occupied writes, marked tasks, bind/release/lifecycle and operator-recovery executors; reads remain lazy. Canonical path digest is retained, not replaced by a weaker owner guess.

Harness POST tester attempt 2 may use an unreserved ID only in TESTING after an accepted designated writer and valid same-slot/intent/role/state unsuccessful predecessor. Existing attempt limits, counters and pending rules remain. Enabled nonempty v2 targets without a staging ref produce `staging_schedule_required`; pending non-writer/unreserved admission outside implementation/remediation refuses `pending_schedule_missing`.

`core-admission-refusal` proposes an observation-bound refusal for the plan's eligible mutating stages/codes, not a synthetic result. Transition requires the original BLOCKED edge and an already recorded blocker. Native/uncertainty records are classified by contract and exact pointers, not only filenames. Under CAS, publication recomputes state/history/intent/tail, dispatch records, markers, external lock, orphan arms and worktree identity/occupant. Only its own exact `transition-publish` lock bytes with the held guard are excluded; any mismatch/uncertainty retains the boundary and names no-start/interrupted/partial recovery. Historical validation checks immutable hashes, the exact history index and no dispatch reuse, without replaying current Git. Non-cooperating writers remain outside the CAS attribution guarantee.

`core-correction-prepare` requires the completed parent native chain, original bytes, bounded unchanged delta, no indexed/sealed/delivered result, and a recoverable mechanical failure. `correction-arm` atomically sets `correction_boundary` and appends a charged unresolved lineage index; `HARNESS_CORRECTION_LIMIT` is two per parent attempt. Exact arm/commit replay is idempotent; no counter resets. The guard claims one exact same-role correction dispatch. It allows reads and canonical artifact writes only. PRE artifacts are `pre-test-report.md` and the base-spec manifest, TESTING is `test-report.json`, ordinary return is its result file. Original status/conclusion, cases/obligations, results, classifications, measurements, expected-result refs and evidence digests stay equal. Ref repair uses only the original proposal's exact existing-file/digest pin; a missing reason must already occur verbatim in pinned originals/evidence. Receipt/context failure, source changes, identity/dependency drift or uncertain lifecycle is never repairable.

`core-correction-resolve` proposes `corrected`, `correction_failed` or `correction_not_started`; `correction-commit` settles the charged index and clears the correction boundary. Completed bounded invalid output, invalid context or forbidden execution is a certain failed correction. Exact pre-start veto or claim-less no-start requires an empty correction delta. Missing terminal, lifecycle conflict, foreign delta or changed remaining workspace stays held for existing parent interrupted/partial/quarantine-successor recovery. Tester close, new arm and `core-uncorrectable` refuse while held. A successful correction resumes ordinary flow under the same parent claim, slot, attempt and tester cycle; the resolution carries full lineage. Exhaustion/certain ineligibility after completed parent execution may consume that attempt as `uncorrectable_return`, only for its stage BLOCKED edge with the blocker recorded. No B2 result index/revision or fabricated native terminal is created.

Parent implementation decision for this plan: correction applies only to mutation boundaries. Review boundaries have no baseline/allowed paths; `core-correction-prepare` refuses `correction_not_applicable_review_boundary` and preserves existing review/rejected-return routes. No reviewer boundary schema is widened.

