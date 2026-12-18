# Workflow Runtime Contract

The orchestrator must read and apply this canonical contract when `ORCHESTRATOR.md` requires it.
Never validate against the backup archive.

## Select before acting

Use workflow and definition, legitimate pristine selection **before bind**, or the validated existing
`execution.project_knowledge.contract_profile`. Apply `workflow_definition.py` identity and capability relations,
current state, next transition and intended operation. Before creating data read every matching procedure in
full with this core. These are orchestrator-only. Never infer identity from current flags. Refuse unknown or
mixed identities; preserve evidence and hold on missing, uncertain or unreadable mandatory input.

- [Legacy and rehearsal](./RUNTIME_APPENDIX_LEGACY.md): Historical/v5 validation, pilot, requested preview, enforcement or consumption rehearsal, or pinned native H. Never enroll or execute a v5 pilot on v6.
- [Harness](./RUNTIME_APPENDIX_HARNESS.md): Pinned Harness, proposed admission or occupancy, observation or correction. No fresh enrollment. Harness correction limits do not apply to S.
- [S operations](./RUNTIME_APPENDIX_S.md): load before any attempt with an S pin, explicit S request or local `.s-rollout.local` control (including implicit default). Creation disabled as shipped. Keep raw gate results distinct from effective gates.
- [Advanced recovery](./RUNTIME_APPENDIX_RECOVERY.md): Before optional enrollment (even before bind), status/history investigation, interruption, no-start, partial work, unresolved claim, ambiguous publication, parent/lock repair, transfer, abnormal hold, quarantine or exceptional release. No automatic retry, release or transfer. Never infer cessation.

## Workflow and Runtime Contract Validation

After changing a workflow definition, state model, transition, approval state, runtime template, runtime-state
schema, or the supported-workflow catalog, run:

```bash
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_runtime_state.py
```

The read-only workflow validator checks identity, state/section parity, transition/event consistency,
reachability, approval guards, production mutation via `PRE_IMPLEMENT_TESTING` and `TESTING`, PRE ownership
and required rows, `baseline_ready` and `tests_passed` routing, and runtime-template alignment.

The runtime validator checks `.agents/orchestration/` JSON Schema Draft 2020-12 contracts, each workflow
schema against its Markdown model, all embedded templates and, on request, persisted states:

```bash
python .agents/scripts/validate_runtime_state.py --state .agents/orchestration/runtime/<workflow_id>.json
```

For persisted instances, schema validation is supplemented with state-model semantics: `current_state` and `previous_state` must be legal, `active_agent` must own the current state, `approval.required` must match the current state's approval gate, terminal states must carry the matching terminal status, `workflow_id` / `metadata.updated_at` must be materialized, a nonterminal record must carry the current `workflow_definition_version`, and `testing.pre_implementation.status: legacy_not_run` requires null PRE artifact slots.

Run the lifecycle smoke suite after changing transition semantics, approval handling, runtime persistence,
or resume behavior:

```bash
python -m unittest discover -s .agents/tests -p "test_workflow_lifecycle_smoke.py" -v
```

Test-only `WorkflowLifecycle` replays legal, illegal, ambiguous and guarded Markdown events including
persistence/resume. `validate_runtime_state.validate_model_state` checks model snapshots. This structural
evidence cannot prove core/native completion. Use active_v6 integration and full persisted validation for
bootstrap, binding, policy, provenance and terminal evidence. The harness neither dispatches nor runs production
workflows. Neither validator executes workflows, generates models or replaces manual semantic review.
None infer business guards. CI runs both validators, smoke and `validate_agent_contracts.py`.

### Contract maintenance checklist

- Identify actor, operation, default or trigger, current owner and mandatory pre-action load point.
- Replace rather than append authority. Update affected pins, references and validator. Compare raw cold-read costs and verify each actor still receives applicable rules before acting.

## Loading a Workflow

After selection:

1. Read the workflow Markdown file for intent and flow.
2. Load the referenced `state-model.md` as the authoritative state and transition definition and load that workflow's `runtime-state.schema.json`.
3. Create a runtime state instance from the embedded runtime-state template, preserving `runtime_schema_version`.
4. Assign a unique non-empty `workflow_id`, preserve the workflow `name` exactly, and set `metadata.updated_at`.
5. Ensure `active_agent`, `approval.required`, and `status` are consistent with the initial state.
6. Validate the initialized instance against the workflow runtime-state schema and state-model semantics. For v6 delivery only, the fresh template's null policy is a setup placeholder, not a valid persisted resume record.
7. Store the initial JSON at `.agents/orchestration/runtime/<workflow_id>.json`. For v6 delivery the path must be canonical, ignored and untracked. Invoke `knowledge_core_bind` before any child, then run `validate_runtime_state.py --state <path>` on the initialized bound record. No direct rewrite or manual substitute for failed bootstrap.
8. **F1 opt-in (new managed workflows only):** for explicit `execution.advisor_reconciliation.mode: checkpoint`, before first child dispatch persist canonical `ledger_ref`, then call `advisor_checkpoint_bind({workflow_id: '<id>'})` from the live OMP main session. Require `bound` or `already_bound`. Never supply a session path or user-written inventory manifest. Missing/failed bind blocks setup, not zero concerns. Native write/edit may auto-bind. Shell/Python/MCP writes require this bootstrap tool. DIRECT, existing `observe` and legacy workflows are unaffected. F1 stays opt-in pending F2/F3 and installed OMP smoke validation.
9. Before resume validate persisted state with `validate_runtime_state.py --state <path>` or equivalent. Schema/version/semantic mismatch (including missing/stale nonterminal `workflow_definition_version`) blocks until explicit migration or repair. Before definition-version resume or migration read and apply [Definition-version resume and migration](./TESTING_CONTRACT.md#definition-version-resume-and-migration).
10. Never change a running workflow's definition. Keep instance data only in runtime state and artifacts.

## PRE partition runtime trace (dormant)

Dormant [`PRE_TEST_PARTITIONER.md`](./PRE_TEST_PARTITIONER.md) and `validate_pre_partition_dispatch.py` own
`testing.pre_implementation.partition_dispatch` and Stage 3 guards. Unverified preflight/capability means
single-tester PRE. Partial returns authorize neither `baseline_ready` nor `tests_passed`; keep canonical
slots and guards.

## Runtime State Ownership

After every agent result, user decision, approval, failure and transition the orchestrator must update at least:

- `current_state`, `previous_state`, `active_agent`, request summary and classification.
- Agent artifact refs, approval status and approved scope.
- Retry and review-cycle counters, transition history and `metadata` for raw and additional context.

Validate each subagent proposal against the current state's events and guards (see Transition Evaluation).

Persisted `runtime_schema_version` is independent of Markdown `schema_version`. Never silently rewrite or
coerce versions. Explicit migration must preserve history, approvals, artifact refs and unresolved blockers.

## Advisor reconciliation and session escape

The canonical [advisor contract](./ADVISOR_RECONCILIATION.md) defines two-sided `workflow_session_detach`, durable independent session inventory, D1–D5/D5b warn-and-record routing, the raw checker, fresh-only `advisor-completion/v1` enrollment and exact completion/debt evidence. Detach changes selection only; it retains ownership, leases, callbacks and evidence. A detached unresolved workflow or uncertain binding still excludes a successor writer in this checkout.

All advisor dispatch diagnostics are non-veto; core/native/role/write checks remain independent and committed
core admission occurs once. Raw missing-proof detection stays intact. Stop never collects, writes a ledger/history
or returns an advisor veto: surface the question, persist its external pending-session notice, and expose
inventory on reopen. Installed visibility and continuation remain acceptance gates, not claims made by console
logging.

Fresh A creation is disabled operationally until coordinated reader deployment, writer quiescence, authorized
restart and installed acceptance. Only pristine definition-6 feature/bug/quick checkpoint/enforce enrollment
may pin it through bootstrap. Existing unprofiled, S, Harness and pinned-v5 records retain their old
completion proof. No migration, default flip or fresh S activation. Raw `check` and enforce certification
behavior are unchanged. A ordinary `advisor_decision` is exclusive to `review_accepted → COMPLETED` and validates
exact assessment, original eligibility, per-item recorded user approval, retained closure and final-report/state
debt parity. Silence or resolve intent leaves state unchanged without BLOCKED or a waiting lock. Deferred
never means passed.

## Read-only runtime exit inventory

At handoff, report a timestamped inventory, not a committed list or a recovery execution:

1. Enumerate **every** top-level runtime JSON, including dot-prefixed workspace lease, occupant or binding records. Record raw SHA-256, identity, definition/profile, state/status and evidence namespace; distinguish controls from workflow instances. Do not freeze a historical count.
2. Reconcile each workflow's retained evidence with workspace locks/guards, lease/occupant, original/effective binding owner, live parent/writer, pending review, active/correction boundary and claim, planner/partial recovery, dispatch-return token/verdict and blocker. Cite exact refs/hashes. Missing/unreadable proof is uncertainty, not absence.
3. Distinguish the active delivery, genuine unresolved holds and terminal residual blocker text. A terminal status alone never settles a retained claim or live marker. Read exact referenced evidence; do not infer owner, cessation or eligibility from filenames, PID age or timestamps.
4. For every row give inclusion/exclusion reason, uncertainty, next individually authorized action and prerequisites. PREPARE_CODEBASE/PRE_IMPLEMENT_TESTING/IMPLEMENTATION/TESTING may use their existing genuine operational blocker/resume. CODE_REVIEW/REMEDIATION have no direct BLOCKED resume: preserve the diagnostic, settle existing lifecycle/recovery, obtain fresh exact user confirmation at the settled frontier, then use existing `cancelled → CANCELLED`. Already BLOCKED uses only its legal recorded route.
5. If unsettled or uncertain, retain/quarantine, detach session selection if independently provable, and isolate a separately approved successor in another physical checkout. Never inherit unfinished changes, manufacture a rejected return, force resume, migrate a profile or execute old-instance exits as part of inventory.
6. Rehash snapshots at the end and reconcile changed rows. A waiting dispatch-return or old cancellation message is not fresh current-frontier proof. Report hold/unknown if settlement or lock reconciliation remains unproven.

See the three delivery state models and [settled cancellation](#admission-refusal-and-settled-cancellation)
for exact existing topology/evidence. The inventory is observation, not cancellation, retry, release, ownership-transfer
or migration authority.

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

Store original evidence or refs (prompt, issues, extracts, logs, tool output, handoffs) in `raw_context`.
Use `additional_context` for normalized or supplemental facts, rules, skills, constraints, assumptions and notes.
Prefer refs for large or sensitive payloads. Never persist secrets, credentials, private tokens or unnecessary
personal data. Separate facts, hypotheses and unresolved gaps. Each state defines its read/update keys.
Preserve metadata unless verified newer evidence explicitly supersedes it.

For legacy `result-contract/v1` results, append one index entry to `agent_outputs` after the check runs. Core finalization publishes ordinary indexes for unprofiled and Harness returns and protected indexes for S. Never append an S core entry directly. Entry shape and persisted files are in [`RESULT_CONTRACT.md`](./RESULT_CONTRACT.md). Any `result_contract` key takes precedence over Context Hub validation, even if both keys occur. Otherwise only the exact `context_hub: "explorer-evidence/v1"` discriminator selects the following kind; other objects and strings remain legacy unchecked entries. No runtime schema/version, registry or envelope changes.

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

For a `result-contract/v1` result, `check_result_contract.py` supplies the evidence for steps 1–3 as separate
outcomes: `schema` for step 1, `dispatch_boundary` (identity, receipt, boundary evidence) for steps 2–3.
Its `transition` outcome is always `not_evaluated` and its exit 0 is never a transition permission: steps
5–6 stay with the orchestrator. See [`RESULT_CONTRACT.md`](./RESULT_CONTRACT.md).

### Knowledge provenance and approval

Core v6 pins policy and intent. Index-based v1 diagnostics lack v6 authority. No knowledge state for v1
or excluded workflows; no silent in-flight upgrades. Runtime schema stays 1.
Policy has exactly one mode (`auto` by default, `disabled`, `opt_in`); reject malformed or duplicate keys,
unsupported fields, symlink/reparse paths, invalid ancestors and nonregular inputs. Disabled skips registry.
Preserve initialized mode and enablement despite drift. Removing a ready registry refuses; adding a missing
opt-in index cannot enable a workflow. Require approved initialization, not status, shape or supplied snapshots.

Preserve immutable intent, policy, approval, exact plan and cumulative scope, declarations/digest, baseline
and prospective registry maps, accuracy hashes and staging evidence. Pin raw returned bytes. Initial baseline
must be current outside verified controls; require the pinned initial registry. On revision keep original
baseline/policy, prior intents and results. Match current bytes to last accepted result even if pending;
its registry rows are the transition floor. Preserve fulfilled documents and obligations. Promote rationales
only with new explicit approval and prior normalized SHA-256 digests in plan and bind. No weaker decision,
target removal or destructive registry change. Recheck even if topology skips PLAN_REVIEW.

Only verified orchestrator-owned planning Markdown or canonical workflow state/evidence may be exact
`--control-path` exclusions. Never exempt directories, production, verification, policy, index or domain docs.
Pin exact refs; retain prior exclusions when adding verified refs by approved cumulative revision. Before
mutation persist only the `baseline` returned by `check_knowledge_targets.py baseline --contract v2 --root .`.
Sparse dirty/untracked entries map to SHA-256 and mode or null for absence. Compare executable modes where
supported; refuse hidden/unmerged index entries and nonregular changes. Ignored files, nested worktrees,
index/worktree differences and concurrent changes still need independent boundary evidence. Block on doubt.

Child-authored receipts, hashes or exclusions are never authority. Result/review/complete reconciliation
accepts only structured `passed`, `enabled_no_capture_required` or legitimate `not_enabled`; result alone
also accepts explicitly scheduled `pending`. Missing, malformed or unknown outcomes block even on exit 0.

Preserve checkpoint sequence and previous receipts. Never hide unauthorized writes by reverting them. Even
when pending, refuse unexpected registry rows, deleted registry, invalid changed documents or changed accuracy
evidence. Serialize one index writer per workflow, verifying ownership before and after; reject concurrent
changes. Partial rows must match last accepted or final approved mappings. No cross-process locking or
identical-edit detection is implied. Bind review readiness to the real accepted event and cycle; compare
aggregate bytes, modes, absence, registry and accuracy identities at completion. Changed intent or relevant
snapshot requires re-review, never a substitute receipt. Even inactive knowledge pins ordinary approved delta.
Receipts alone authorize nothing. Keep independent test, review, advisor and approval guards.

### Verified context consumption

The read-only resolver selection is a per-dispatch manifest, not a persistent capability registry, access grant,
or gate. Keep its raw JSON/hash with other orchestrator-owned dispatch evidence. After an actual agent handoff,
if a read report is present, preserve its exact JSON/hash and run:

```bash
python .agents/scripts/resolve_knowledge_context.py record --root . --contract v2 \
  --workflow-id <id> --role <role> --session-id <same-session> --dispatch-id <same-dispatch> \
  --selection <ref> --selection-sha256 <sha> --report <ref> --report-sha256 <sha>
```

Report exactly contract: knowledge-read-report/v1, binding (workflow_id, role, session_id, dispatch_id),
selection_sha256 and reads (exact path and sha256 per actual read). Record checks identity, membership and
digest against saved selection, then current registry/doc hashes. It distinguishes reported_reads, reused_reads,
unread_refs and reusable_reads. Output is agent_report_only, not proof of delivery or reading. Never infer
reads or capture from selection, prompt delivery, successful gates or silence.

- Missing/malformed reports or failed selection are optional gaps, not redispatch or blocking grounds.
  Invalid report/selection binding refuses recording (exit 2) and clears partial claims. Store only accepted receipts.
- If exact report and delivery binding pass but registry inspection fails, retain observations with
  `registry_unchanged: null` and `registry_unavailable`. No reuse. Stale, incomplete or unavailable requested
  freshness excludes affected reads even with matching hashes. `optional_action: defer_read_reuse` defers
  those reads. Select fresh advisory refs only as needed. All reuse checks still apply elsewhere.
- Jev shadow reduction retains independently verified baseline on service failure, abstention or staleness.
  Invalid anchors yield no effective action. Parent cancellation stops the caller. Advice never activates or authorizes dispatch.

Later select may use `--prior-receipt <ref> --prior-receipt-sha256 <sha>` only for the same verified native
session and role. Recompute exact scope, registry and selected doc hashes. Reuse only accepted current reads
matching workflow, role, session, scope, registry and documents. Never pass receipts across agents or new/resumed
sessions without proven identity and retained context, with unknown identity, after potentially lossy compaction
or relevant source mutation. Changed scope/doc/registry, stale or unavailable requested freshness, missing
receipts and unread refs require fresh selection. No persistent cache, model call or resolver evidence writes.
Keep mandatory context, project gate, result/dispatch assurance and Batch C enforcement independent. Report
gaps and bounded overhead in workflow evidence without new schema/state/version. The explicit pilot uses this
contract now. Default production activation requires installed proof and release acceptance.

## Approval Boundaries

At approval states the orchestrator obtains user approval before implementation. Record exact request,
known files/modules/artifacts, material migrations, dependencies, external effects or destructive actions,
user approval status and authorized writer scope. Writers verify current evidence without renewing covered
approval. Outside an approved workflow require explicit user approval before any workspace mutation.

Route accepted in-scope findings to the remediation owner. Implementation expansion returns to review or
approval. Expanding production or verification scope requires explicit remediation approval before mutation.

Apply implementer's risk-based documentation/comment policy to implementation and remediation. Before
advancement require `documentation_updates`, `comment_coverage` (justify `not_required`) and passing
`compile_validation` from implementer or explicitly delegated worker with accepted compatible handoff.
Implementer resolves worker validation gaps. Missing required context blocks. Avoid artificial comments.
Approve tester artifact scope. Missing mandatory evidence blocks completion.

## Failure, Timeout, and Blocked Handling

- Missing required agent context: clarify or block per workflow, never guess.
- Indexed MCP or specialized connector failure: use documented fallback and log limitation in metadata.
- Explorer timeout: parent continues targeted exploration without a replacement for that task.
- Out-of-scope implementer issue: preserve changes, record blocker and return control to orchestrator.
- If tester reports `environment_or_tooling`, `verification_plan_gap`, or `unknown`, route to the workflow's `BLOCKED` handling instead of guessing or mutating production code.
- Gather evidence before routing uncertain findings to remediation.
- Never enter `COMPLETED` with pending approvals, blocking findings, failed compile/build, failed or blocked mandatory tester verification, unresolved mandatory artifacts, incomplete documentation/comment assessment or outstanding required updates.

## Stage Clock and Wall-Clock SLO

The testing SLO exposes stalls. It never drops obligations, weakens guards, creates transitions or replaces
effort-based `design_budget`. Maintain optional `execution.stage_clock` while the tester stage is open:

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

Default `PRE_IMPLEMENT_TESTING` (including partition integration): 30 minutes. `TESTING`: 20 minutes.
Reset on every re-entry. Only materially larger approved verification scope or plans permit the orchestrator
to increase `slo_minutes`, with `slo_scope_reason` citing approval. Below-default values are invalid.
`check_stage_clock.py` enforces `max(default, recorded)` and warns on lower values or missing reasons.

Orchestrator duties:

1. Before PRE or TESTING spawn run `python .agents/scripts/tester_stage.py open --root <workspace> --workflow-id <id>` with assigned cases/requirements. Persist state, dispatch time, SLO (explicit default unless adjusted) and reason.
2. Whenever control returns while open run `python .agents/scripts/check_stage_clock.py --root <workspace> --workflow-id <id> --json`. On return run `python .agents/scripts/tester_stage.py close --root <workspace> --workflow-id <id>`; it checks and records `checked_at`, plus `returned_at`, `elapsed_minutes` and final `status` on delivery.
3. On `exceeded` append `{at, elapsed_minutes, slo_minutes, action: surfaced_to_user, decided_by: user}` and notify at next interaction. Only the user decides wait, abort or re-dispatch, never the clock.

Use ISO-8601 with explicit offset. Without `stage_clock` use latest history timestamp targeting current state;
absent means `unknown`, not pass/fail.

## Stage Return and Dispatch-Loss Guard

Always derive tester return status from durable files, never a live handle or poller. Resumed turns lack
a tracked task. Immediate `Nothing to wait for` proves neither completion nor failure. Bound every wait.
Maintain optional `execution.dispatch_return` while open (`runtime_schema_version` stays `1`):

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

Stage-return verdict — a pure function of durable files, computed by `python .agents/scripts/check_dispatch_return.py --root <workspace> --workflow-id <id> --json`,
with `T` the current `execution.dispatch_return.cycle_token`:

| Verdict | Condition |
|---|---|
| `delivered` | a canonical report slot (`test-report.json`, or the `pre-test-report.md` fenced YAML) carries `cycle_token == T`; the report wins over the sidecar |
| `in_progress` | the evidence-directory sidecar `cycle-state.json` carries `cycle_token == T` and no report carries `T` |
| `not_started` | neither the sidecar nor a report carries `T` |
| `stale_leftover` | the sidecar or a report carries a superseded token; readable history, never a wait-exit condition |

Only token equality proves delivery, never mtime or content similarity. The sole wait budget is the effective
stage SLO above. Extend scope only via `stage_clock.slo_minutes` and its reason rule, never a second field.

1. Before PRE or TESTING spawn, the same `tester_stage.py open` persists fresh clock and `{cycle_token, handle, wait_started_at}` without prior `triage` or `escalations`. Default to fresh `tracked_task` per `DISPATCH_CONTRACT.md`. Use `--handle resumed_turn` only for declared session reuse. Before redispatch open, record the user's decision in `history` or `metadata`. Generate a new token.
2. Run single-shot nonblocking `check_dispatch_return.py` whenever control returns while open and at least once per wait budget. `tester_stage.py close` runs it and records `checked_at` and `last_verdict` (exit 0 delivered, 3 otherwise). Repeated close for a delivered token preserves `returned_at`, `elapsed_minutes` and final `status`.
3. Exit wait only on `delivered`, then apply ordinary report and transition guards.
4. Immediate wait return without a result after any dispatch requires `status: handle_lost` and checker-only monitoring. Never poll in-band: process death can hide lost waits.
5. At budget without delivery, extend exactly once to the hard cap (2x budget) and append `triage` only for fresh sidecar `updated_at` within checker threshold. Otherwise probe the child channel once.
6. At cap with fresh sidecar, stop extending, append `triage` and notify the user. Only the user decides continue, re-dispatch or abort. Never abort on time alone or declare a live dispatch lost.
7. Stale/absent sidecar and silent probe: record `status: dispatch_lost` and `execution.blocker` as `{classification: environment_or_tooling, cause: dispatch_lost, detail: <evidence>, resume_target: TESTING | PRE_IMPLEMENT_TESTING}`. Enter `BLOCKED` via `testing_blocked` / `pre_testing_blocked` without relaxing obligations or guards. User decides `resume_testing` / `resume_pre_testing`.
8. Record late superseded reports (including after `dispatch_lost`) in metadata or report history. Never auto-apply or transition on them.

Both checkers are read-only. The orchestrator persists via `tester_stage.py`:
`tester_stage.py` writes only `execution.stage_clock`, `execution.dispatch_return`, and `metadata.updated_at`, plus protected S open/abandonment identity per the [retirement procedure](./RUNTIME_APPENDIX_S.md#waiting-tester-retirement).
The orchestrator alone decides and records `status: handle_lost | dispatch_lost`, `triage`, `escalations`
and transitions. If the script cannot run, record the same fields manually and validate with `validate_runtime_state.py --state`.

Core v6 close requires a valid canonical phase report, required PRE manifest, current cycle, approved inputs
and report evidence. Missing/stale reports stay undelivered. Diagnose expected artifact/token without success
or redispatch. Refuse wrong phase or inconsistent slot. Diagnose missing manifest evidence or identity mismatch
without alternate aliases or recovery bypass.

Fresh non-protected closes pin exact `delivery_dependencies` in core `dispatch_return` and content-addressed
storage. Finalization and transition must reproduce them. Repair may restore exact bytes under the same claim,
never silently change revisions. Protected S delivery revision authority and already sealed non-protected
receipt encodings without the pin stand. No historical rewrite or profile enablement.

Nested `stage_return.verdict` is read-only observation. Only successful close publication returns top-level
`delivered=true`. `runtime_updated=false` errors cannot exclude lost acknowledgment. Inspect persisted state
and publication diagnostics before retry or advancement.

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

Before `COMPLETED` the orchestrator writes a concise Markdown report following the discovered plan/report
convention. Verify its resolved path stays in the workspace. Store the relative path in `artifacts.final_report`.
Cite relevant artifacts/evidence per row or section. Mark each requirement `completed` only with full fulfillment
and required evidence, `not completed` if failed, deferred or omitted, or `open` if unresolved or awaiting decision.

After any production mutation, a passing mandatory `test_report`/verification coverage is required before completion.

For fresh `advisor-completion/v1` only, include the exact `advisor-completion-report/v1` machine-readable
projection and human-readable actual verdict, every open/deferred advisor obligation and its obligation,
impact, owner, revisit condition and verbatim user approval. The terminal state, immutable assessment/decision/report
closure and `debt` list publish atomically under runtime-then-ledger exclusion with a final evidence recheck.
Preserve non-pass raw diagnostics. This is advisor-only disposition, not a waiver of the passing final tester,
PRE, accepted reviewer, production-defect, approval, knowledge or settlement gates. Legacy completion keeps
its original proof.

## Runtime Artifact Retention

Pruning is manual and opt-in. The orchestrator may suggest it only after termination. Never delete automatically.

- Keep runtime JSON and referenced planning, slot and final artifacts (`pre_test_execution_plan`, `base_spec_test_manifest`, `pre_test_report`, `test_report`, final report). Keep runner evidence, logs and snapshots cited by final `test_report`, final report or final review, and referenced final-cycle dispatch and boundary records.
- Always keep `<workflow_id>-evidence/dispatch-metrics.jsonl` and `<workflow_id>-evidence/context-gaps.jsonl`, even unreferenced. Post-completion measurement needs no state reference and grants no authority. Never list dispatch telemetry for pruning. Full `handoff_ref` paths retain original handoffs via reference walk.
- Eligible within workflow evidence: superseded cycle intermediates (old selector logs, boundary audits, dispatch envelopes, report copies represented in final report) and environment residue (`.venv`, caches).
- Check all `runtime/*.json` references before applying. Never prune nonterminal artifacts or files referenced by live state, final reports or cross-workflow reuse.
- `.agents/scripts/prune_runtime_artifacts.py` defaults to dry-run, terminal-only and fail-closed. Print its summary without creating a runtime file.

## Default v6 core lifecycle

For every new definition-6 feature, bug or quick-update delivery, before first task run OMP
`knowledge_core_bind({workflow_id: '<id>'})`. Require `bound` or `already_bound` and persisted validation.
The tool checks bootstrap and retains actual main-session/workspace binding independently of advisor enrollment.
For a stopped owner, use [confirmed takeover](./RUNTIME_APPENDIX_RECOVERY.md#confirmed-main-session-takeover)
from an interactive main, not an automatic rebind. Checkpoint/enforce workflows cannot use this route.
If unavailable, fail closed. Never substitute pilot or raw legacy checks. No native v6 subpilot, DIRECT or
standalone review binding. Production adoption requires F05 installed acceptance and separate release approval.

After binding use only owner-specific CAS publishers. Before core stage entry complete checked scope, plan,
approval and intent, then use `knowledge_runtime.py --phase transition-publish --expected-state-sha256 <raw-state-sha> --core-request <ignored-request-ref>`.
Supply `event`, `target`, immutable `decision` pointer and, only for completion, `completion` pointer from core-complete.
The `orchestrator-transition-decision/v1` records workflow_id, from_state, event, to_state, guard, rationale,
evidence (nonempty immutable pointers) and approval_ref for explicit user approval. The orchestrator evaluates
semantics. Neither pointer nor result-contract exit proves a guard. Publisher checks topology, current evidence,
resolved return and current delivered tester report, validates candidate and replaces once by CAS. Publish
completion and terminal fields together. Normal validation uses the same evidence reader.

Use `tester_stage.py open|close` before arm and after claimed return respectively. Close requires the correct
canonical slot and pins report bytes. Never steal bindings. `knowledge_core_release` requires verified
terminal evidence, idle workflow markers and no outstanding publication lock.

Use the following phases with `python .agents/scripts/knowledge_runtime.py --root . --state <canonical-runtime-ref>`.
Store each returned artifact as immutable exact bytes in the workflow evidence directory, and use pointers
with exactly `ref` and raw SHA-256 `sha256`. For request-based phases save the JSON request and pass `--core-request <request-ref>`;
for publication also pass `--expected-state-sha256 <current raw state hash>` and the indicated `--publish-operation`
where applicable. Re-read state after each CAS; no exit code alone is approval.

| When | Required core operation |
|---|---|
| Before plan review | `scope-plan` with implementation plan, repeated exact `--planned-path`, approved control refs via `--control-path` and optional `--staging-ref`; save returned scope_check. `activation-plan` request `{scope_check: pointer}` (optional explicit opt-in proposal and superseded rationale digests). Retain the successful plan receipt for user review; include its pointer as `decision.plan_check` and in `decision.evidence` on the transition to PLAN_REVIEW. The later approval/bind must use this exact receipt; a changed plan returns through ordinary planning/review. |
| After approval | Record actual approval and exact role scopes through ordinary-publish; capture original aggregate v2 baseline. `activation-intent` request `{plan_check, baseline}`; save returned knowledge_intent. `activation-publish --publish-operation bind` with same pointers plus intent. Revisions reuse the original baseline and prior lineage. For scope-expanding remediation, while `REMEDIATION_APPROVAL` is pending, run scope-plan and activation-plan on the revised plan; publish its pointer in `approval.remediation_plan_check` through ordinary-publish **before presenting it for user approval**. A separate subsequent ordinary-publish records the actual remediation approval, matching knowledge/remediation approval refs and approved scopes. Bind and transition must use that exact pointer. A new remediation approval entry clears the old presented pointer. |
| Before mutation | Run ordinary dispatch preflight, and tester open for tester. `core-prepare` with `{dispatch, allowed_paths}`; save returned baseline and preflight, replace corresponding fields in returned boundary with their pointers, persist boundary. `activation-publish --publish-operation arm` with `dispatch`, exact `allowed_paths` list, and `baseline`, `preflight`, `boundary` pointers. |
| Before reviewer | `core-review-prepare` with dispatch pointer, save readiness and boundary (readiness pointer); publish `review-arm` with dispatch, readiness, boundary. |
| Actual dispatch | Include exact line `KNOWLEDGE_CORE_BOUNDARY <dispatch_id> <boundary_sha256>` in one native main task. The hook validates and publishes claim and native lifecycle; never issue a synthetic claim/admission/terminal. |
| After return | Publish ordinary artifact slots, close tester stage where applicable, then use `activation-publish --publish-operation finalize-return` with exact current boundary, raw return and ordinary evidence pointers; add review_report for completed reviewer and context_observation for Harness. No preliminary index/acceptance publication for new returns. For fresh supported core stages, deterministic metadata may be omitted only through the claim-bound normalized transport in [RESULT_CONTRACT.md](./RESULT_CONTRACT.md#versioned-finalization-projection); actual facts remain required. Complete raw envelopes remain supported. Already indexed returns require original acceptance and all retained original pointers; S uses protected candidate lineage. Core generates acceptance, receipt, resolution, journal and index in one state CAS. Existing low-level resolve/commit paths are compatibility/debug/recovery only; never bypass a prepared journal. |
| Completion | `core-complete` while still in CODE_REVIEW; save receipt and publish COMPLETED atomically via transition-publish with completion pointer. Run independent advisor check when enrolled. Normal persisted validation precedes `knowledge_core_release`. |

For same-state evidence updates use `knowledge_runtime.py --phase ordinary-publish --expected-state-sha256 <raw-state-sha>`
with immutable candidate evidence. Runtime schema, digest/provenance checks and per-record CAS remain mandatory.
Session-local workflow selection and exact workflow/boundary dispatch identity replace worktree-wide owner,
lease and writer exclusivity; unrelated native tasks are not blocked by retained bindings, leases or live-parent/writer
markers. Historical binding/lease fields remain readable. Concurrent writers may modify the same source file;
this is cooperating enforcement, not a sandbox.

Reviewer `finalize-return` or legacy `review-commit` advances `execution.review_cycle` exactly once with
resolution for verified `review_accepted` or `findings_found`. Retain dispatch_cycle and completed cycle
in the receipt. Never increment separately before advisor reconciliation. Blocked review is not acceptance.
Canonical report: exact structured `result` as JSON or one fenced JSON block in Markdown.

Tester open pins the canonical execution plan. Arm, claim, resolution, tests_passed and completion verify it.
Require fenced PRE YAML with flat fields and inline ID lists. Before CODE_REVIEW check final report refs,
selected IDs, passes and evidence paths. Ordinary guards own freshness and semantic adequacy. Record explicit
approval.design_approval_ref / approval.remediation_approval_ref independently of knowledge intent approval.
Resume requires execution.blocker.resume_target.

Historical v5 stays readable. Live v5 requires the pinned harness. Generic DIRECT tasks cannot identify
unbound legacy workflows to OMP. Validate persisted versions before selected/resumed dispatch. Default v6
terminal history requires the full immutable ordinary decision/provenance chain including reviewed plan checks
and pre-intent cancellation/defer decisions. Staged v6 fixtures from the pinned v5 harness are not production
history. Every core adapter phase requires an explicit canonical runtime ref and exclusive core/native identity.
Retained native journals prevent relabelling.

Core delegation correlates the exact native parent/child, stage, boundary, approved paths and baseline through
existing nested guards and immutable lifecycle evidence. Delegation observations do not reserve a worktree-wide
writer or exclude other sessions.

Before entering preparation or bypassing it at plan approval, the staged publisher checks the approved fenced
preparation declaration. `codebase_prepared` checks current manifest plan identity, target accounting, scoped
entries and executed compile projection. Cleanup-only semantic disposition remains the ordinary guard's responsibility.
Existing advisor `check` must acknowledge completed review before transition; material concerns route through
findings/remediation, not completion.

Restart OMP to load changed guards before relying on native dispatch. Throughout this contract, static,
contract and fixture checks do not certify installed OMP, independent cessation or exhaustive filesystem or
power-loss behavior. Cooperating guards provide neither sandboxing nor authenticated lifecycle provenance.

Workflow-scoped admission overrides historical recovery requirements for worktree-wide leases, owner-session
exclusion or single live writers. Validate historical identity and signed/local evidence without reserving the worktree.

Core write/preliminary checks precede advisor discovery. Native before/unbound checks remain independent.
Commit core admission once per independently permitted route. D1–D5b warns externally and skips unsafe
association without veto or pending-evidence replacement. Inventory reloads current bytes after admission.
Save failure leaves native/core lifecycle independent. Later external denial or interrupted publication means
uncertainty, not no-start. Advisor-only remediation requires exact `decision.advisor_check` and `advisor_concern_ids`.
A debt uses only its completion decision. Retain nested scope, testing inputs, PRE/final report dependencies,
counters and review limits.

Direct PRE revision (v6): before `activation-intent` / `activation-publish bind` with the same approval and
revised implementation-plan bytes, supply `revision_decision` as an immutable ordinary `plan_revision_ready`
decision pointer. Record the exact current history `entry_sequence`, prior approval_ref, authoritative guard,
rationale and evidence pointers to the prior intent, new plan-check, latest resolved PRE scope-change boundary
and preceding ordinary PRE revision decision. The binder verifies the actual PRE return/acceptance and current
route, permits only the changed content digest of the same implementation plan with unchanged scope, control
content/mode, policy and schedule, and rejects knowledge-declaration changes/supersession or required preparation.
Content-stable index membership is not identity. The later `transition-publish` must use the exact decision
pinned by the bind. This is recorded orchestrator semantic evaluation, not authenticated proof of unchanged
expected behavior or public contracts. A verification-plan revision is excluded from this same-approval route.

#### Operator diagnostics and producer discovery

The read-only `check_result_contract.py --describe-dispatch` mode derives the producer field template from
the actual dispatch and canonical result registry/schema (see [RESULT_CONTRACT.md](RESULT_CONTRACT.md#producer-discovery-read-only)).
No template or candidate authorizes a return, claim, transition or profile.

CLI failures retain `findings` and `operation_outcome`. Additive `diagnostics` describe observed field/state,
expected constraint, next investigation and retry type. Read-only planning/ownership refusals guide correction,
not edits to approved inputs. Tester open/close expose validation diagnostics. Delivery diagnostics identify
canonical slot/token, missing/mismatched report or manifest and same-cycle recovery. Missing never means success.
Diagnostics are not persisted evidence, retry grants or recovery commands. Existing errors, exits, schema,
journals and publisher guards control. Apply [publication safety](#request-diagnostics-and-publication-safety)
first for attempted/ambiguous publication, committed cleanup failure, stale CAS and retry stops.

### Content controls and explicitly approved revisions

New exact planning controls use `kind: worktree_plan`, `entry: {sha256, mode}`, `index_entry: null`. Eligible nonignored regular Markdown may be untracked, staged, partially staged or committed. Exact slot, spelling/case, symlink, location and protected-path checks remain. Only declared or verified pinned controls may be staged; staged non-controls still refuse with their path. No workflow context means no staged exemption. The v2 baseline wire format stays unchanged: verified content-stable controls are normalized across sparse index membership, never actual byte/mode mutations.

Digest-only legacy workspace pins retain their original sparse control membership, derived from the exact
immutable dispatch/correction baseline. Delivery, correction, impact and static-witness readers compare at
that pinned frontier. Never upgrade an old digest by adding every clean control. Content/mode,
non-control entries and HEAD remain identity. Preserve original metadata for supported
`tracked_plan`/`worktree_plan` controls. Ignored-runtime controls keep their existing exception.
Plan checks use `knowledge-plan-check/v2` and ordinary scope checks only. A retained planner
window blocks work but grants no registration, snapshot, recovery or publication authority.
A nonignored plan requires a relative planning-folder history link; an ignored plan requires the whole workflow-ID
token, classified by actual `git check-ignore`.

For fresh unprofiled logical unit staging v2, ordered two-owner production-file handover may enter the designated writer from an approved earlier unit, leave that writer to a later mandatory dependent unit, or transfer between two mandatory directly dependent units on the same side of the writer. A direct earlier-to-later transfer across the writer frontier is also permitted, provided the designated writer remains a separate required unit and the transferred production path does not belong to its scope. The later owner still cannot prepare, claim or settle before the accepted debt-free writer, even without a declared dependency on that writer; the predecessor file identity must remain fresh through the writer and any failed successor attempts. Knowledge target and registry paths are never shared. Earlier successors may retain only rederived approved debt; later units require the writer's accepted debt-free result and may not defer debt. Failed successor mutation retains its actual handover lineage but not completion; mandatory dependency receipts, live file freshness and aggregate exit remain enforced. Explicit PRE scope-change reapprovals may migrate actual outstanding logical debt before any implementation allocation, with the same approved schedule and declaration, exact closed predecessor prefix, retained pending/fulfilled obligations, registry and snapshot identity. A repeated migration additionally pins the immediate predecessor migration digest; readers iteratively rederive every earlier proof from the retained plan, approval, exact PRE prefix and actual result. Prefix intent blocks are contiguous and cannot revisit a superseded intent or include any implementation allocation. The first migration retains its original proof shape. The new intent's first preflight must match that frontier; its first result pins the migration proof digest. The new approval can revise unallocated unit mapping, not reset a consumed unit attempt. Historical readers rederive the old receipt and new authority. Post-allocation or changed-declaration/schedule migrations remain unsupported. The read-only core-recovery-status diagnostic may report knowledge-partial-unit-frontier/v1 for an idle, unfenced, original disjoint logical implementation with accepted units, unfinished mandatory work and actual pending debt. It derives consumed attempts from exact original slots and reconciled ordinary receipts, rechecks bound plan/dependencies, pending and fulfilled documents, registry and current aggregate snapshot, and pins the canonical state and closed prefix. The report is not revision, retry, approval or transition authority. No-start/interrupted, shared, repair-entry and profiled combinations are excluded from this diagnostic; ordinary recovery remains unchanged. After a successfully reconciled implementation using a verified PRE migration chain, the existing settled capture remediation route may preserve the final writer and aggregate across a new explicit disjoint production scope approval; prior PRE receipts remain in the immutable prefix and no implementation attempt is renewed. A fresh or checked PRE-migrated logical staging plan with explicit dependency revalidation opt-in (disjoint units or the bounded ordered pair below) can enter POST production repair only through the actual failed TESTING transition and retained debt-free implementation aggregate. A versioned unit_post_repair proof pins both transitions, accepted writer receipt and failed test receipt; live and historical readers rederive it. For a PRE-migrated intent the proof also pins the exact current migration digest after independently rederiving all PRE ancestors. The repair is still in the latest implementation intent, not a cross-intent repair or a renewed writer deadline. Repair allocations have distinct repair staging slots and no deferral or failed-writer pending authority. Prior completions may carry only while exact snapshot and dependency receipts remain valid; a superseded dependency requires fresh substantive delivery or approved zero-delta revalidation. Repair cannot supersede a dependent or later frontier already allocated in that entry; post-writer work requires current accepted writer and required earlier units. A fresh two-required-owner shared production plan with an opted-in successor may rerun both owners on actual POST repair, including fresh or checked PRE-migrated logical staging when the designated writer is one of the two owners. Zero-delta successor revalidation must match the current accepted predecessor's exact shared snapshot and unchanged prior nonshared bytes, retaining normal handover proof and, when staged, the debt-free repair authority. No shared completion is silently carried between entries. Cross-intent repair and larger shared repair graphs remain unsupported. More than two owners per path and parallel mutations remain prohibited.

With any bound schedule, every profile refuses an unscheduled pending PRE dispatch with `pending_schedule_missing` before baseline capture/allocation, at prepare/arm and again at claim. Reserve PRE retry IDs before plan approval. IMPLEMENTATION/REMEDIATION exceptions, no-schedule behavior (including harness refusal), writer ordering and all retry budgets remain unchanged. Pending is never final TESTING, review or completion success.

An amendment is a separate operation, not `extend-retry-budget`: read-only `core-request-preflight --preflight-operation amend-staging-schedule --core-request <request>`
and CAS `activation-publish --publish-operation amend-staging-schedule --expected-state-sha256 <sha> --core-request <request>`.
The request is exactly `{amendment: EvidencePointer}`; the existing request builder supports it. The immutable
`knowledge-staging-amendment/v1` record contains `workflow_id`, `intent`, `prior_schedule_digest`, `new_schedule`,
`previous_amendment` (pointer or null), `after_boundary_count`, `boundary_prefix_digest`, `entry_sequence`,
`history_digest`, `owner`, `reason`, `approval`, plus `contract`. `owner` is `{native_owner}` with `owner_epoch`
when enrolled. Approval is exactly `knowledge-staging-amendment-approval/v1`, `confirmed: true`, an actual
`user-approval:` reference, and `amendment` equal to that record without its approval pointer. This records
user approval; it does not independently authenticate the human.

Only nonempty unused ID additions are allowed, after the consumed prefix and before the unchanged writer; preserve every old ID's relative order. Existing/no-op, duplicate, allocated or writer IDs refuse. Any writer boundary, including failed/no-start, ends eligibility. No active boundary, claim, review, planner window or partial recovery may remain; parent must be idle. CAS appends only the immutable pointer to `execution.project_knowledge.staging_amendments`; absence means the original schedule. Original intent, scope, approval, controls, staging and baseline bytes remain fixed. Shared replay verifies approval, pointer chain, exact prior schedule, closed-boundary prefix and ordinary-history prefix at each boundary frontier: later amendments never authorize earlier dispatches. New reconciliation receipts retain effective schedule and `staging_amendment` head; old receipts without the head retain original-schedule meaning. A new approved intent must explicitly retain amended reservations. No slot, counter or retry ceiling resets.

For an explicitly versioned planning package, each authoritative artifact has one fenced JSON object with `planning_trace_version: 1`: spec owns `requirements` (REQ ID and disposition), implementation plan owns `change_map` (CHG ID, action, requirement_refs), tasks owns `tasks` (TASK ID, change_refs, verification_refs), and verification plan owns `verification_plan.cases` (VP ID, mandatory, requirement_refs) and exact `verification_mapping` (stable PRE-O ID, requirement_or_case_ids, expected_result). Each CHG declares exact writable `paths` (empty for inspect); each TASK declares `state`, `role`, exact writable `paths`, `change_refs`, `verification_refs` and `pre_obligation_refs` (explicit empty lists when not applicable). IMPLEMENTATION/REMEDIATION own each CHG once; PREPARE_CODEBASE may reference the same change only within its paths; PRE tester tasks own PRE obligations; TESTING tasks own VP cases. Mandatory VP coverage is POST coverage; PRE mappings must cover changed requirements when nonempty, or have an explicit approved zero-obligation rationale. Runtime checks current workflow topology, checked path membership, protected inputs and role-specific approved scope at bind. Preparation targets must resolve to actual PREPARE_CODEBASE task owners, exact paths and approved obligation IDs; every preparation task path is covered. W04 units must match exact TASK/CHG/path ownership, required mutation units, and cover all implementation tasks. Dispatch is bounded by phase task paths and existing unit/scope guards. Tester open/prepare/claim/close rederive exact PRE obligation IDs, references and expected results, or mandatory POST case selection against approved verification identity; actual result validation stays authoritative. Historical readers recheck scope ownership and retained execution plans for resolved tester returns. These are owner declarations, not an additional editable trace matrix. A requirement needs mandatory verification; change_required needs a mutation trace, while regression_only, unchanged and verification_only cannot authorize mutation. Changes, PRE obligations and all declared VP cases need accountable tasks. Checked delivery paths need declared task ownership (except an explicitly approved verification revision control). The draft execution-plan builder binds projected case fields and PRE mapping to the versioned owner declaration and cannot exclude a mandatory VP on impact/trigger grounds; it still never fabricates evidence or makes a draft dispatchable. Unknown IDs, duplicate IDs and partial versioned packages refuse. Existing PRE mapping references must resolve. `activation-plan` derives a non-authorizing graph digest and exact four source pointers; review and bind rederive, bind retains the original bytes, and core/historical readers verify retained projection. Live admission also compares the current semantic trace graph with the retained graph; existing controls still govern full byte/mode changes. The optional planning-artifact CLI uses the same trace checker for versioned packages. Existing packages without the marker remain compatible; an already approved trace cannot be silently removed at reapproval. Same-approval revision cannot introduce a trace, change its normalized graph or authoritative source paths, or change approved spec/verification bytes. The content-only direct PRE route may update implementation-plan prose while retaining exact trace semantics and existing control restrictions. A new explicit approval is required for graph changes. On the first debt-free disjoint post-unit remediation reapproval, existing graph rows, spec and verification identities remain unchanged; only new remediation CHG/TASK rows with exact newly approved production paths may be appended, never reassign completed implementation ownership. This bounded route accepts disabled knowledge or enabled no-capture intent with unchanged enablement and no capture obligations. It also accepts a first settled logical capture revision with unchanged knowledge declaration, exact fulfilled documents and registry transition, retaining the original aggregate and accepted writer receipt; the new intent has no staging schedule or deferral authority. If prior units used ordered shared ownership, the live retained snapshot is checked at the final verified handover frontier rather than the obsolete predecessor file identity. Only disjoint new production scope may be approved. This does not migrate outstanding staging debt or authorize new captures, repeated or profiled revisions, or implementation reruns. Historical readers enforce the same restrictions against both retained projections. Structural consistency does not prove semantic correctness or independently grant stage/path authority; existing W04, approval, actual-delta and result guards remain mandatory.

Scope-plan and activation-plan recheck treat implementation plan, spec, tasks and verification plan (including
case aliases) as read-only even if omitted from controls. References add neither scope nor baseline exemption.
Only exact `artifacts.verification_plan` qualifies for separately approved revision, not general tester writes.
Every profile's new successful plan receipt adds versioned `verification_revision_identity` (original pointer,
retained snapshot and mode). Older revisions require original snapshot/mode proof from retained
identity or dependencies, never the edited file.

`activation-plan` accepts optional `verification_revision: EvidencePointer`. Its `knowledge-verification-revision/v1`
record contains `workflow_id`, `prior_intent`, `prior_plan_check`, `path`, `original` (original approved
snapshot pointer), `proposed` (immutable proposed-byte pointer), `mode`, `diff_digest`, `approval`, `before_projection`,
`after_projection`, plus `contract`. Draft evidence with `approval: null` produces `verification_revision_approval_required`,
the full deterministic unified diff, before/after SHA-256/mode and added/removed/changed VP IDs; it is not
a successful receipt and grants no control exemption. Approval is `knowledge-verification-revision-approval/v1`
with `confirmed: true`, actual `user-approval:` reference and `proposal` equal to the exact revision record
without its approval pointer. Then pass its ref to `scope-plan --verification-revision <ref>` and its pointer
to activation-plan. For versioned verification owners, both revision projections must match the complete
declared case rows and PRE mapping (including expectation fields) from the exact before/after bytes; a source
hash alone is insufficient. Legacy unversioned projection semantics are unchanged. The successful receipt
carries that exact approved diff and evidence; ordinary PLAN_REVIEW and new plan approval still follow. Bind
rechecks presented bytes/mode. Only this validated delta is exempted; cumulative planned scope, unrelated
deltas and other verification paths remain protected.

The before/after projection pointers use the existing normalized JSON contract: `source: {path, sha256}`
and `verification_plan: {cases: [...], verification_mapping: [...]}`. Include every case field and mapping
field. Guard verifies exact authoritative VP path and source SHA against original/proposed bytes and rejects
duplicate/missing IDs. **The projection producer (orchestrator/planner) is responsible for faithfulness to
Markdown; the guard verifies source-byte binding, not semantic equivalence to Markdown.** No new YAML/Markdown
parser is used.

Protect evidence-bearing VP cases with indexed, resolved, accepted-lineage execution or legitimate reuse
success, even in mixed reports. Failed/expected-red PRE, skipped/not-executed, provisional/unresolved returns
and baseline-ready labels do not qualify. Later failure cannot erase success. Resolve VP IDs through retained
PRE manifest/obligation mappings including many-to-many links. Unresolved accepted successes fail closed.
Never remove protected IDs or change canonical cases or associated requirement/mapping projections, even
to strengthen them. Add a case instead. Ignore only presentation/whitespace and mapping-key order, never
guess semantics or rely on incomplete field blacklists.

Failed, draft or malformed plan receipts refuse explicitly before field access at PLAN_REVIEW, remediation
and bind; successful receipts still recompute exactly. Arm mismatch lists sorted differing top-level keys,
including missing/extra keys, never values. Revision-delta refusal lists sorted offending paths; an opaque
previous snapshot reports path detail unavailable unless independently verifiable per-path evidence exists.

Install compatible readers before enabling new writers as one coordinated unit. This self-hosted workflow
retains old control/index metadata, raw profile, unamended schedules and interrupted/closed boundaries without
migration. Orchestrator coordinates OMP restart only at a quiescent settled frontier. Static tests do not
prove installed hook acceptance. After new record publication, rollback must retain compatible readers until
drain/release or quarantine, never delete evidence.

### Mandatory and optional dependencies

Consequence is operation-local: **required** means the operation must fail closed when the dependency is
not proved; **optional** means the enrichment may be omitted with a recorded gap, without implying required
evidence is satisfied. Capture policy and registry state are not interchangeable with optional context retrieval.
A missing required business fact must still be obtained from authoritative source evidence or explicitly
clarified; inability to retrieve an optional document never makes that fact optional.

At bootstrap require the project policy and actual initial registry status/digest (disabled skips registry).
Refuse malformed policy/index, changed pins or unsupported profiles. Initialized bootstrap, scope-plan and core
context verify pinned policy bytes, version, adoption, profile and applicable S retry pin, not live registry.
Scope-plan also verifies canonical state, exact scope and controls.

Plan publication rechecks scope, plan, applicable live policy/registry, normalized declarations and prior
intent/result on revision. Validate even `not_enabled` and `enabled_no_capture_required`; never silently change
mode. Bind requires approved plan, scope, baseline, registry transition, declarations and any pending schedule.
Initial registry mismatch retains `registry_conflict` / `successor_reapproval`; never repin or fake binding.
Even disabled, bound operations verify immutable intent, scope, controls, role/stage/owner, provenance,
approval, baseline and profile gates independently of optional selection.

At preflight and again at claim compare exact Git delta, coverage, registry transition, accuracy pins, pending
obligations, plan and baseline. Preserve `actual_path_unapproved`, `actual_capability_uncovered` and
`accuracy_doc_changed` refusals. Result also checks dispatch baseline/delta and previous accepted result;
only authorized earlier scheduled dispatches can defer within deadline. Never synthesize a verdict or receipt.
Review and completion require the accepted result, actual aggregate snapshot and all obligations, including
approved registry and accuracy evidence. Missing or reverted capture, undeclared registry change, pending work
or mismatched result/snapshot blocks. Completion requires accepted review readiness; retain historical pins.
Approved deferral or no-capture rationale never erases prior obligations or bypasses scope/approval.

Optional selector or read-report failure permits mandatory-only handoff only if required facts are independently
proved. Omit unsupported references, explore required sources or clarify. Scoped audit/freshness uses bounded
Git evidence; refresh affected references on source/doc change or incomplete evidence. No automatic backfill,
admission or correctness proof. Quick-update Jev requires explicit opt-in and verified frozen baseline/payload,
mandatory guards first; unavailable, abstaining or stale advice leaves the deterministic baseline while the
parent is active. Preserve shadow-only and no-call conditions.

Optional fallback or defer must expose gap/status in existing evidence, not a fabricated completed capture
or verified read. If a compatible verified snapshot cannot be proved, omit the optional data. Required registry
cannot use the optional fallback.

Bound v6 `knowledge_core.reconcile` uses validated immutable intent/policy, not live policy for drift telemetry.
Emit `policy_drift: null` (unassessed), never false or error fallback. Standalone reconcile, v5/pilot,
bootstrap, prospective plan and intent binding keep existing inspections. At arm, claim, review, result,
completion and recovery verify retained digest first. Accept retained boolean drift against fresh null only
if all other fields match. Keep baseline, scope, approval, history and mandatory comparisons. Read actual
registry when enabled, not disabled. Inactive opt-in appearance still conflicts. Never mutate policy/config
outside approved scope. No-capture alone cannot establish registry, accuracy or review snapshot independence.

### Canonical state-model parsing

`wf_*/state-model.md` controls. Python structural and workflow validators and live transition selection
share `workflow_definition.py` table/name/template extraction. Keep static section/graph/guard checks and
live unique-edge, semantic, safe-read and CAS checks. Noncanonical rows grant no roles or edges. Refuse
duplicate matches. No generated topology, new persistence, cache or definition bump. Preserve schema and
terminal/version checks. Retain core stage/ownership maps and non-Python consumers until proven semantic and reader parity.

### Historical replay and mandatory evidence

Reduce only within a consumer, never as durable proof/cache. In `knowledge_core.context` check pointer
identity and ignored-untracked ownership before `load_intent` verifies SHA-256, strict JSON and receipt once.
Scope, plan, policy, approval and later checks stay independent. In terminal `historical` verify authority
and full retained transfer chain once per owner-epoch pass. Validate every ordinary history prefix and closed
boundary ordinal/epoch against that local chain. Never store or accept caller results as publication authority.

Separate audits, changed state/pins or retained bytes and new invocations require fresh mandatory byte reads.
Do not share views without separate equivalence proof across independent provenance/transition checks, S
reservation replay, tester delivery/freshness, pre/post CAS candidate validation or post-write revalidation.
Retain historical tamper and byte mismatch tests. No mtime, stat or unchecked digest shortcuts.

## Default v6 core recovery

<a id="f03-signed-and-local-cooperative-owner-recovery"></a>

Keyless startup requires no provisioning or enrollment. Missing events never imply no-start. Stop on uncertainty;
preserve all evidence. See [procedure selection](#select-before-acting) before recovery.

For every claimed first-level core child, independent of advisor enrollment, OMP writes no-clobber
`core-lifecycle-<boundary-sha>-admitted.json`, `-started.json`, `-terminal.json`:

- Admission binds actual main tool call, owner, claim and dispatch.
- Start binds actual child identity and session-path digest.
- Terminal binds that started child and status before clearing the live-parent marker.

Bound resolution requires this chain. Success requires completed native status. Unbound staged fixtures
without native evidence cannot attest installation. Historical audit checks native chain, exact predecessor
result and retry order without Git replay. Live v6 validates durable binding and current core evidence.

Authorized interruption records interrupted, never no-start or failed ordinary return. Consume one slot attempt
without transition authority. Unknown/partial mutations, lost parent/writer markers and retained locks
require explicit recovery review. Never infer cessation from missing files or timeouts. Live transfer
requires signed retirement, committed local operator recovery or confirmed main-session takeover.

Resolution publication retains content-addressed exact stage snapshots by reference. Audit copies, not mutable
report slots. Retain immutable ordinary transition provenance: history prefix, ordinary decision, exact resolution,
approval snapshot, blocker, actual advisor check and completion.

Recovered no-start/interruption has no ordinary return. An explicit ordinary decision may consume only the
latest exact recovery resolution on the original stage BLOCKED edge. Require original resume target and
recovery pointer in decision evidence. Preserve retry accounting without success. Existing cancellation allows
terminal binding cleanup if resume is impossible. Completed native work missing an ordinary return requires
the same exact no-index/idle/baseline checks for interrupted recovery.

Same-session callbacks may reconstruct correlation from immutable native admission and exact active claim
and owner. Hold missing callbacks or unverified cessation. Never synthesize terminal events. Configure
Windows publication lock and native fixture tests separately. Pruning apply holds the publication guard
through validation and deletion.

#### Staging, retry and rollout limits

Before approval reserve every early mutating dispatch ID (PRE tester and early producers) in execution order,
placing each likely bounded retry immediately after its first attempt. The designated writer comes last.
Pending knowledge is allowed only for named earlier IDs. Writer retries require explicit reapproval. Unreserved
post-writer retries also require reapproval except for qualified failed POST returns under
pinned Harness (attempt 2 only) or [S](./RUNTIME_APPENDIX_S.md#waiting-tester-retirement)
(capacity, not ordinal). A successful slot never renews.

Ship compatible readers with writers. Before any local enrollment, quiesce incompatible writers and restart
every OMP session in the worktree to load the new guard; old readers intentionally fail closed on local-enrolled
instances. Never auto-enroll or silently replace signed policy. Until the separate installed local-console
acceptance row is PASS and release approved, offer local mode only on explicit user request, disclosing NOT
RUN. No retroactive console enrollment. Rollback retains evidence and quarantines local
instances rejected by older readers.

## Request diagnostics and publication safety

Definition-6 unprofiled core reads/writes `knowledge-plan-check/v2`. No silent migration, other contract ID
or topology changes. Refuse unknown explicit profiles and mixed v2/v3 receipts.

Use read-only `--phase core-request-preflight --preflight-operation <operation> --core-request <ref>`
for transition-publish, ordinary-publish, activation-plan, activation-intent, core-prepare or core-review-prepare.
Run existing validators without CAS. Report operation, field path, expected shape and recovery hint. Neither
preflight nor build publishes, authorizes dispatch, transition or approval, or accepts stale supplied state SHA.
Revalidate at execution.

CLI refusals (errors or findings) may add `operation_outcome`, never replacing findings, schema, exits or
authority. Consequence and recovery disposition are independent. Unknown failures remain required. Prefer
`action` and `retry_safe` over legacy `retryable` correction hints. While `retry_safe` is false, never
automatically replay, redispatch, edit persisted SHA/JSON or restart based on diagnostics alone. Resolve the
indicated evidence/request prerequisite. Hold unchanged failures.

**State CAS versus immutable evidence.** Mutable state digest mismatch at publisher read, lock acquisition
or replacement is a state conflict, never grounds to repin. Read-side conflicts stay typed and compatible
with CheckError handlers. Refuse unsafe/missing state or immutable pointer failure. Preserve exact bytes
and diagnose the dependency. Attempted/observed SHA identify neither operation nor replay permission.
Only locked state replacement commits state, not external execution, artifact creation, directory sync or
cleanup. Successful transition/ordinary and activation writes report committed candidate SHA, not later reads.

Publication reports observed runtime JSON SHA and byte change, not workspace delta or native cessation.
Ambiguous post-CAS failure means unknown attribution. A stale precheck before publisher entry excludes only
this invocation's commit. After entry require durable reconciliation. Observed bytes alone prove neither
commit nor cleanup. Compare existing durable identities:

- Transition: workflow ID, history sequence/prefix and ordinary decision/provenance.
- Core execution: workflow, derived stage slot/intent, dispatch ID, boundary, claim and resolution pointers.
- Result publication: indexed candidate and delivery revision pointers.
- Tester: cycle token and stage/dispatch envelope.
- Transfer: exact committed retirement pointer and owner lineage.

Before new publication independently compare current owner/epoch, stage/cycle, approved scope and intent.
A same-state ordinary candidate pointer alone cannot prove later inclusion. Orphans grant no authority.
Hold without proven equivalence.

**Worktree and tool admission.** Retain SHA-256 of the session-file realpath as session identity.
Distinct workflows may share a primary or linked checkout, including after retained cancellation.
Do not inspect or delete legacy checkout controls. Preserve original state pins, source edits and
immutable evidence. Sharing provides neither isolation nor attribution. Keep one selection per session;
without proven identity refuse protected writes, marked tasks, bind/release/lifecycle and operator
recovery executors. Pure reads skip mutation checks, never independent access policy.

Resolve transferred owners from verified Python lineage. Reject retired sessions and stale children,
including cached selections and late callbacks. Alternate Windows directory spellings require actual
filesystem identity. Correction writes require selected or registered dispatch provenance, exact claim,
admission and started child session; no nested execution or writes beyond allocated artifacts.
Indexed-return diagnostics select ordinary reconciliation. Verify applicable protected S pins and original
legacy alias evidence. Hold ambiguous/stale cases or use explicit quarantine-successor. Never automatically
reindex, repin, delete, accept or redispatch.

**Owner/session reconciliation.** Keep signed and local cooperative enrollment distinct. Read-only
`core-recovery-status.owner_recovery` reports verified effective owner/epoch, retired owners, latest retirement
and enrolled route, not cessation or transfer permission. Require original binding for live enrolled provenance
and verify history and current epoch. Refuse conflicting boundaries, outstanding correction, indexed
returns, stop or finalization holds and unsupported lineage. For eligible foreign ownership,
`knowledge_core_bind` asks once whether the old session and all children have stopped. On yes, preserve
partial edits and record interruption, not delivery. A first late binding pin is not console enrollment.
Only the latest committed retirement at the unchanged frontier permits exact marker cleanup. Reconcile
ambiguous publication from the durable lineage. Keep the aggregate baseline, approval and retry charges;
the next authorized dispatch snapshots current bytes. Include retained changes in impact assessment.
PRE cannot satisfy fresh final TESTING. No automatic dispatch, retry, release, scope change or transition.

**Confirmed commit versus ambiguous failure.** Transition/ordinary, activation, bootstrap and owner publishers
record exact candidate SHA only after shared replacement returns successfully. Subsequent exceptions report
`publication_status: committed` and `committed_state_sha256`. `operation_outcome` distinguishes post-commit
failure, confirmed lock cleanup failure and unknown cleanup. No replay. Exit remains failure without acceptance,
transition or external execution success. Re-read and validate durable state against the identities above.
Perform only authorized cleanup. Missing process observations, orphans or differing observed SHA alone prove
neither commit nor safe retry. Never delete orphan evidence, repeat external work or repin immutable pointers.
Use `core-recovery-status`, existing resolution/commit, exact recovery or historical audit. Hold without equivalence.

**Logical-operation retry budget and no progress.** At most two automatic CAS retries after first attempt
per logical operation across helpers, invocations and sessions. Rejection observations cannot prove identity
and all retries across calls/crashes. Thus no automatic credit even for equivalent preimages within one call.
Transition/ordinary publication attempts once. On proven pre-commit CAS refusal reread only for classification
and hold:

- Unchanged, repeated or unobserved digest: `no_progress_or_unobserved_change`.
- Relevant change: `operation_preimage_changed`.
- Equivalent preimage without durable budget: `durable_retry_budget_unverified`. Only transition comparison
  may ignore its own regenerated timestamp, never ordinary comparison.
- Initial stale CLI check: `original_preimage_unavailable`.

`publication_retry_count` is invocation-local telemetry. `operation_outcome.retry_budget_verified: false`,
`retry_safe: false` and `action: hold_and_reconcile` prohibit automatic retry or reset. No new persisted
operation ID or retry ledger. Preserve exact request/evidence and orphan provenance. Reconcile durable
outcome and authority before separately justified publication. Never edit SHA/JSON, repin, replay external
work, consume dispatch attempts solely for CAS or start successors on exhaustion. Apply commit/uncertainty
rules above. Durable accounting requires separate review before automatic regeneration/retry.

Activation plan/intent entrypoints validate shape once per direct or preflight request before semantic checks.
Nested plan receipt revalidation remains a separate required request. Transition/ordinary publication requires
pre-lock shape checks and independent publisher validation. Prepare still checks stage, owner, Git safety,
intent, schedule and history. Never cache mutable evidence digests or approval checks. Failed preview grants
neither acceptance nor publication.

`--phase core-request-build --preflight-operation <operation> --core-request <ref>` constructs the same six
requests read-only from `{ "fields": {...}, "evidence_refs": {"field": "explicit workflow evidence path"} }`.
It hashes named evidence without choosing it. For transitions supply `event` and `target` in `fields` and
explicit orchestrator `rationale`, `evidence` and applicable `approval_ref`/ordinary fields in `decision_fields`.
Derive identity and guard from the model. Reject misplaced fields. Never generate approval or guard evidence.
`decision_draft` is not a receipt. Persist exact draft bytes as ordinary evidence, pass its pointer as `decision`,
then preflight and publish under guard/CAS.

## Admission refusal and settled cancellation

Bootstrap publication admits the retry-policy path from the locked proposal: only pristine records
use fresh selection; initialized records use the raw pin. Replay verifies canonical state, policy,
profile and required retry pin without re-enrollment or repinning. Follow the [S hold, local trial and drain](./RUNTIME_APPENDIX_S.md#s-flexible-guard-profile-creation-disabled).
Tester attempt/summary telemetry uses validated S reservations,
not raw strings. Mixed/invalid profiles produce accounting errors, never legacy counts or execution decisions.
Keep exact raw identity and field presence in bootstrap, intent and transition provenance. Separate S
reservations from Harness retry/correction/owner capabilities. Native allowlist, pinned evidence and
Python claim checks stay independent. Retired profiles fail as unknown, never as unprofiled.

Live prepare, claim and historical replay check retry predecessor and effective schedule. Before spawn claim
rechecks armed slot/entry, approval, enrolled owner epoch, unused dispatch ID, staging reservation and S
cycle pin. Keep S accounting, attempt limits and counters.

- Every fresh v6 profile with enabled target or registry obligations (including explicit opt-in bootstrap)
  needs enough earlier staging reservations for PRE and declared PREPARE_CODEBASE before plan review/approval.
  Repeat plan validation at activation-intent. No synthetic schedule for no-capture.
- At prepare/arm and claim before execution, all profiles require exact earlier reserved non-writer IDs
  for pending PREPARE_CODEBASE and PRE_IMPLEMENT_TESTING. Final TESTING always refuses pending. Default v6
  may use exact admission-refusal recovery for these pending refusals.
- At prepare and claim non-deferred IMPLEMENTATION/REMEDIATION (including designated writer) must cover every
  pending registry/doc path in approved role scope or refuse `pending_writer_scope_incomplete`. Earlier reserved
  IDs retain only existing deferrals. Path feasibility never replaces semantic result reconciliation.
- For revisions compute actual debt by read-only candidate preflight against original aggregate baseline
  before plan approval and again at bind. Fulfilled declarations add no debt. Pending PRE routes require
  unused ordered reservations after consumed prefix (one PRE plus declared preparation) and unused writer.
  Immediate remediation may reconcile without staging. Never reuse consumed writer for new debt or bypass debt
  via test-only remediation. Preserve profile approval and staging-amendment rules. Capacity does not prove
  task DAG. W04 owns unit mapping.

Bound direct write/edit to runtime evidence requires regular paths in the current workflow namespace,
actual ignored/untracked Git membership and role/protected-control checks. Use canonical workflow artifact
refs for preparation manifest, compile and optional reconciliation evidence, never delivery paths or core
control names. Keep tracked/nonignored changes in Git delta regardless of filename.

During dispatch ordinary publication may update only phase-owned protected evidence slots: preparation
manifest, PRE report/base-spec manifest, implementation/remediation report, final test report or review report.
Never repoint protected planning/test inputs or other-stage outputs, clear outputs or alias protected slots.
Validate canonical outputs as ignored/untracked own-workflow artifacts. Legacy implementation/remediation
reports retain physical ref rules. Slot protection is not an ancillary file allowlist. Keep task and mutation
guards and [content controls](#content-controls-and-explicitly-approved-revisions).

`core-admission-refusal` proposes an observation-bound refusal for the plan's eligible mutating stages/codes,
not a synthetic result. Transition requires the original BLOCKED edge and an already recorded blocker. Native/uncertainty
records are classified by contract and exact pointers, not only filenames. Under CAS, publication recomputes
state/history/intent/tail, dispatch records, markers, external lock, orphan arms and workspace digest.
Legacy identity and occupant fields remain part of historical observation hashes only.
Only its own exact `transition-publish` lock bytes with the held guard are excluded; any mismatch/uncertainty
retains the boundary and names no-start/interrupted/partial recovery. Historical validation checks immutable
hashes, the exact history index and no dispatch reuse, without replaying current Git. Non-cooperating writers
remain outside the CAS attribution guarantee.

For the default unprofiled v6 lane, an idle `IMPLEMENTATION` frontier also supports this same proof for reproducible
`retry_predecessor_invalid` or `slot_attempts_exhausted` refusals. Record `execution.blocker` with its original
resume target first, then persist the refusal and include its exact pointer in the transition decision's
`admission_refusal` and `evidence`. Publish only the original `blocked → BLOCKED` edge. This does not change
the accepted result, allocate an attempt, or authorize an implementation-ready event. Use the existing explicit
user cancellation decision from BLOCKED when stopping permanently; release still requires a verified terminal
state and no outstanding core work. Other unprofiled stages and refusal codes remain outside this narrow
recovery lane.

**Operational BLOCKED at an idle frontier.** For PREPARE_CODEBASE, PRE_IMPLEMENT_TESTING, IMPLEMENTATION
and TESTING, an observed environment/tooling failure outside the ordinary return or admission-refusal path
may use the existing stage-specific BLOCKED edge with a separate immutable `knowledge-core-operational-blocker/v1`
record. First ordinary-publish the blocker with its original resume target and nonblank reason. Record the
actual diagnostic bytes (not a synthetic agent result), then store the operational record with exactly `contract`,
`workflow_id`, `from_state`, `classification: "environment_or_tooling"`, `reason` (matches blocker), `state_sha256`
(current raw runtime digest after blocker publication), `history_digest` (canonical digest), `intent` (current
pointer), `boundary_history_digest` (canonical digest of ordered resolution pointers), and `diagnostic` (immutable
nonempty evidence pointer). The ordinary decision includes `operational_blocker` and both pointers in `evidence`;
no admission-refusal, recovery-resolution, cancellation or advisor override may mix with it. Core rechecks
the settled frontier under normal transition CAS and pins the exact historical resolution prefix. This is
cooperating orchestrator observation, not independent external-failure attestation, no-start evidence, or
retry-credit authority. No additional dispatch, success event, attempt, reset, release or rollback is authorized.
Resume uses the original existing BLOCKED resume edge and existing retry/return checks. CODE_REVIEW and REMEDIATION
have no corresponding direct resume edge; do not use this operational route for them. Use explicit idle user
cancellation or existing recovery policy instead.

**User cancellation at a settled core frontier (definition 6).** The three delivery state models allow `cancelled → CANCELLED` from PREPARE_CODEBASE, PRE_IMPLEMENT_TESTING, IMPLEMENTATION, TESTING, CODE_REVIEW and REMEDIATION. Only the orchestrator may propose it after an actual explicit user decision; never infer cancellation from an agent return, generic exit request, or timeout. Persist a separate `knowledge-core-user-cancellation/v1` JSON with exactly `contract`, `workflow_id`, `from_state`, `decision: "cancel"`, `state_sha256` (raw current runtime SHA-256), `history_digest` (canonical digest), `intent` (current pointer), `boundary_history_tail` (last pointer or empty list) and `user_message` (actual explicit confirmation). Put its exact immutable pointer in the ordinary decision's `cancel_confirmation` and `evidence`. Use guard `user_cancelled_at_idle_frontier`, the normal transition-publish CAS and current source digest. This records the user's decision through the cooperating orchestrator; it is not independent authentication of chat origin. The publisher refuses outstanding boundary/claim/correction/partial/planner work, live parent/writer, retained bootstrap lock and stale confirmation; history replay verifies the exact retained decision/frontier without replaying Git. Cancellation preserves prior return/index/receipts and testing verdict, does not assert success, and does not roll back mutations. The effective binding owner uses the existing verified terminal release protocol after cancellation. No force release, active-task cancellation or owner transfer is introduced; reconcile outstanding work or follow existing recovery policy first.

Failed canonical unsealed PRE validation may expose `preseal_recovery` via `tester_stage.py close`.
Retain identifiable original report/manifest bytes in immutable artifact storage only with exact current
claimed tester boundary/plan/cycle, completed native lifecycle and bounded delta. Failure leaves state,
claim, cycle, index and execution result intact. Infer no seal, acceptance, profile enrollment, correction
authority, receipt or result. After authorized correction use ordinary close/resolve/commit on the same
parent. Never rerun solely for format. Indexed returns require ordinary reconciliation. Hold unprofiled
cases without authorized correction. S redelivery requires a verified current sealed revision, never a first seal.

## Finalization and indexed holds

**Prepared finalization (default unprofiled implementer lane).** Use `knowledge_runtime.py --phase activation-publish --publish-operation finalize-return --state <canonical-state-ref> --expected-state-sha256 <current-raw-digest> --core-request <immutable-request-ref>`.
First publish canonical slots under their guards. Request exactly immutable `boundary`, `return` and
`ordinary_evidence` pointers, subject to indexed and lane rules below. Validate original boundary, claim,
intent/owner, terminal lifecycle, ordinary return, actual Git delta, scope and reconciliation. Generate checker
acceptance, receipt and resolution. The in-memory index stays provisional.

Under state lock one immutable `knowledge-core-finalization-journal/v1` per boundary pins request, preimage,
claim, owner/epoch, native lifecycle, receipt and proposed resolution digest. Journal alone is not acceptance.
Immediately before replacement revalidate original state, claim, intent, owner/lifecycle, live reconciliation
and all journaled evidence. One state CAS publishes index and resolution and closes the boundary. History
pins and validates the journal. Stage transition stays separate.

Outstanding prepared journals block competing core and tester stage publication, owner retirement, ordinary
publication bypass and legacy commit bypass. Exact replay and existing lock/marker cleanup remain available.
Use exact lock recovery for retained publication locks. `core-recovery-status` reports prepared/conflicting
journals without execution authority. Pre-CAS replay revalidates identical inputs. Refuse changed input,
preimage or projection without overwrite. Hold drift for authorized recovery. Never edit journals or redispatch.
No automatic source restoration, release or supersession.

**Finalization recovery.** After a lost acknowledgment, reload the current runtime digest and replay the exact original request.
Only verified state-linked journaled resolution with original index row and matching current owner/epoch
permits `already_committed`, without state replacement or redispatch.

Existing unprofiled implementer indexes additionally require original immutable `acceptance`, return and
ordinary evidence pointers. Verify exact index and checker output without regenerating acceptance or appending
or replacing the row. Journal this supplemental reconciliation with all live and historical checks.
Legacy aliases lack original digests. Obtain original retained pins, never hash current aliases as originals.
Missing or contradictory pins require retaining boundary/claim/index under hold/quarantine-successor policy.
No automatic abort, release, rebind or rollback. This neither proves index-time provenance nor changes
retirement or other lanes.

**Audited indexed hold.** For an exact live unprofiled implementer boundary and current state digest,
`activation-publish --publish-operation record-indexed-hold` accepts only `boundary` and nonblank `reason`.
Under state lock check current claim/intent/owner and idle markers. Retain no-clobber `knowledge-core-indexed-hold/v1`
with exact index rows, observed alias digests (not originals), native lifecycle, retained markers, delta
paths or explicit unknown, pending obligations and declared reason. Exact repeats preserve state bytes.
Changed inputs cannot replace the audit. Leave boundary and owner intact for exact original reconciliation.
Apply cross-lane restrictions below.

**Retained indexed-hold lineage.** New holds capture v2 baseline-format identity (path, SHA-256, mode),
original HEAD and matching observed delta. Record unknown for unavailable/inconsistent capture. This is
neither byte backup nor cessation proof. Replay older holds without retrofit. New indexed reconciliation
journals pin matching holds by immutable pointer and verify profile, boundary, claim, intent, owner/epoch,
baseline and index. Committed/historical checks verify pinned audit and snapshot without current Git.
Never rewrite prepared journals for later holds. Retirement rejects indexed returns and requires exact
baseline restoration. Retain unresolved ownership if originals are unavailable. No rollback authority.

**Unprofiled tester finalization.** Admit `tester.pre` / `tester.verify` only on matching PRE_IMPLEMENT_TESTING
/ TESTING mutation boundaries. Apply the same claim/owner/intent fence, ordinary checker, exact indexed
reconciliation or provisional index, artifact snapshots, immutable journal and pre-CAS checks. Resolve checks
cycle token, plan, canonical report/manifest and delivery. Keep independent stage open/close. Never synthesize
delivery or success. Committed/historical readers accept matching journaled tester mutations and old journal
format. Apply cross-lane holds. In this lane unsupported review or profiled finalization is explicitly refused.
Low-level paths stand. No stage transition or agent retry.

**Unprofiled reviewer finalization.** Require exact CODE_REVIEW / code_reviewer boundary. Add immutable
`review_report` pointer only for completed review. Incomplete blocked returns lack report and receipt and
cannot increment cycle. Keep readiness, native completion or advisor marker, canonical projection and cycle
guards. Journal exact request and reviewer resolution digest with artifact snapshots. Immediately before CAS
compare fresh review projection, receipt and completed cycle to proposal. Commit resolution, index, review
projection and completed cycle together. Findings are not ordinary success. Exact lost-ack replay acknowledges
retained resolution without cycle increment or advisor changes. Settlement neither consumes advisor checkpoint
nor authorizes transition. Preserve legacy mutation journal shape and separate profile and installed routing guards.

**Profile adapter and publication fencing.** Keep pinned writer gates. Unprofiled and Harness returns use ordinary indexes.
Harness requires exact evidenced context observation and correction lineage. S applies protected ingestion
in memory with immutable snapshots, delivery revision and retry accounting. New returns need no separate
index CAS. Journal contract profile and exact candidate row. Historical readers verify retained candidate,
not aliases. Already indexed returns require exact original evidence, never rehashed acceptance. Use the prepared
journal fence above. CLI remains publication entrypoint. Installed OMP certification remains a release gate.

**Cross-lane hold.** `record-indexed-hold` supports any exact eligible outstanding mutation/reviewer boundary.
`record-finalization-hold` also permits an unindexed prepared journal. Both use one immutable audit slot,
exact state digest and claim/owner/intent checks. Preserve index, state and worktree. Ordinary publication
cannot delete or replace active unprofiled implementer or tester rows. Reviewer holds retain exact readiness,
never invented baselines. Apply retained lineage above. Hold status proves neither original hashes, cessation
nor acceptance. No terminal resolution, state-linked retirement, release, rebind, retry, transition or successor
authority. Retain/quarantine unrecoverable workflows without bypassing independent cessation/retirement
or successor approval.
