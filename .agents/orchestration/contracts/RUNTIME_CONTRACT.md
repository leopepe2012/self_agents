# Workflow Runtime Contract

The orchestrator must read and apply this canonical contract when `ORCHESTRATOR.md` requires it.
Never validate against the backup archive.

## Select before acting

Use workflow and definition, legitimate pristine profile choice before bootstrap, or the validated existing
`execution.project_knowledge.contract_profile`. Apply `workflow_definition.py` identity and capability relations,
current state, next transition and intended operation. Before creating data read every matching procedure in
full with this core. These are orchestrator-only. Never infer identity from current flags. Refuse unknown or
mixed identities; preserve evidence and hold on missing, uncertain or unreadable mandatory input.

S, Harness, legacy v5 execution and pilot/native enrollment profiles are retired: their records are
read-only history and fail closed. Never enroll, pin, resume, correct or redeliver them.

- [Recovery and correction](./RUNTIME_RECOVERY_CORRECTION.md): Before status/history investigation, interruption, no-start, partial work, unresolved claim, attempt budget or grant, non-delivery, integration debt, successor correction, cancellation, fence, damaged ref, multi-unit PRE, ambiguous publication, marker/lock repair, abnormal hold or quarantine. Never infer cessation or retry automatically.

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
bootstrap, attempts, policy, provenance and terminal evidence. The harness neither dispatches nor runs production
workflows. Neither validator executes workflows, generates models or replaces manual semantic review.
None infer business guards. CI runs both validators, smoke and `validate_agent_contracts.py`.

### Contract maintenance checklist

- Identify actor, operation, default or trigger, current owner and mandatory pre-action load point.
- Replace rather than append authority. Update affected pins, references and validator. Compare raw cold-read costs and verify each actor still receives applicable rules before acting.

## Loading a Workflow

After selection:

1. Read the workflow Markdown file for intent and flow.
2. Load the referenced `state-model.md` as the authoritative state and transition definition and load that workflow's `runtime-state.schema.json`.
3. For definition-6 delivery follow [the host lifecycle](#default-v6-core-lifecycle). `create_workflow` materializes the embedded template with fresh ID and timestamp in `.agents/orchestration/runtime/<workflow_id>.json` (ignored, untracked). The null policy is only a setup placeholder. Submit `bootstrap-publish` with `{}` and the returned revision before any child. Validate the initialized record with `validate_runtime_state.py --state <path>`. Missing capability or failed bootstrap blocks setup; no manual substitute.
4. For other workflows preserve the embedded template's schema version, unique ID, workflow name, initial state, active agent, approval requirements, status and timestamp. Validate schema and semantics before use.
5. Before resume inspect by ID and validate persisted state. Follow [definition-version rules](./TESTING_CONTRACT.md#definition-version-resume-and-migration); never change a running definition. The sessionless cutover requires fresh records, not migration or reinterpretation of old runtime bytes.

## PRE partition runtime trace (dormant)

Dormant [`PRE_TEST_PARTITIONER.md`](./PRE_TEST_PARTITIONER.md) and `validate_pre_partition_dispatch.py` own
`testing.pre_implementation.partition_dispatch` and Stage 3 guards. Unverified preflight/capability means
active [multi-unit PRE](./RUNTIME_RECOVERY_CORRECTION.md#multi-unit-pre): sequential tester-owned units.
Partial returns authorize neither `baseline_ready` nor `tests_passed`; keep canonical slots and guards.

## Runtime State Ownership

After every agent result, user decision, approval, failure and transition the orchestrator must update at least:

- `current_state`, `previous_state`, `active_agent`, request summary and classification.
- Agent artifact refs, approval status and approved scope.
- Retry and review-cycle counters, transition history and `metadata` for raw and additional context.

Validate each subagent proposal against the current state's events and guards (see Transition Evaluation).

Persisted `runtime_schema_version` is independent of Markdown `schema_version`. Never silently rewrite or
coerce versions. Explicit migration must preserve history, approvals, artifact refs and unresolved blockers.

## Advisor reconciliation

Only explicit `advisor_mode: checkpoint` at creation opts in. Bootstrap pins the canonical workflow ledger
and completion policy. Follow the [advisor contract](./ADVISOR_RECONCILIATION.md) for warnings, original
review attribution, assessment and individual debt. Stop surfaces pending questions without changing workflow
history or vetoing on advisor grounds. Reopen by workflow ID. Silence or resolve intent is not disposition;
deferred never means passed. Keep independent core, native, role, approval and write guards.

## Read-only runtime exit inventory

`knowledge_runtime.py --inventory --root <checkout>` reads each linked worktree without taking locks.
Each occurrence reports its physical root, workflow ID, revision, state, status, planner permission,
settlement reasons and `warnings`. The default fresh control scan leaves `warnings` empty. Add `--audit`
for historical terminal diagnostics. Duplicate IDs remain separate. A partial or unreadable inventory
is not clearance. The legacy `.advisor-sessions` store, standalone `review-evidence` directory and
finished [nested support](./NESTED_DELEGATION_CONTRACT.md#mutation-boundary) allocations appear under
`ignored`. Active support blocks the owning workflow or, for request/review parents, appears in checkout
`controls` until finished or the host is proven exited. Unknown entries make the inventory incomplete.

Only COMPLETED or CANCELLED workflows without live controls are settled. Locks, markers, stop fences,
open attempts or claims, pending publication or interruption cleanup, unmatched writer reservations,
unresolved journals, holds and other active controls block settlement independently of audit results.
A terminal history error is a warning, not a live control or permission to skip completion evidence.

At handoff, report a timestamped inventory, not a committed list or a recovery execution:

1. Enumerate **every** top-level runtime JSON, including dot-prefixed controls. Record raw SHA-256, identity, definition/profile, state/status and evidence namespace; distinguish controls from workflow instances.
2. Compare `inspect` with retained attempts, operation results, snapshot dispositions, publication locks, live parent/writer, pending review, active/correction boundary and claim, planner/partial recovery, dispatch-return token/verdict and blockers. Cite exact refs/hashes. Missing or unreadable proof is uncertainty, not absence.
3. Distinguish active delivery, genuine unresolved holds and terminal residual text. Neither terminal workflow status nor timestamps settle a retained claim or live marker.
4. For every row give inclusion/exclusion reason, uncertainty, next individually authorized action and prerequisites. PREPARE_CODEBASE/PRE_IMPLEMENT_TESTING/IMPLEMENTATION/TESTING may use their existing genuine operational blocker/resume. CODE_REVIEW/REMEDIATION have no direct BLOCKED resume: preserve the diagnostic and stop only through the user-consented host [`cancel`](./RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action) action. Already BLOCKED uses only its legal recorded route.
5. Preserve uncertain work. Isolate any separately approved successor in another physical checkout. Never inherit unfinished changes, manufacture a rejected return, force resume, migrate a profile or execute exits as part of inventory.
6. Rehash snapshots at the end and reconcile changed rows. A waiting dispatch-return or old cancellation message is not fresh current-frontier proof. Report hold/unknown if settlement or lock reconciliation remains unproven.

See the three delivery state models and [settled cancellation](#admission-refusal-and-settled-cancellation)
for topology and evidence. Inventory is observation, not cancellation, retry or migration authority.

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

For legacy `result-contract/v1` results, append one index entry to `agent_outputs` after the check runs. Core finalization publishes ordinary indexes for core returns; never append a core entry directly. Entry shape and persisted files are in [`RESULT_CONTRACT.md`](./RESULT_CONTRACT.md). Any `result_contract` key takes precedence over Context Hub validation, even if both keys occur. Otherwise only the exact `context_hub: "explorer-evidence/v1"` discriminator selects the following kind; other objects and strings remain legacy unchecked entries. No runtime schema/version, registry or envelope changes.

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

1. Before PRE or TESTING spawn use `tester_stage` with `argv` starting `["open","--workflow-id","<id>"]` and assigned cases/requirements. Persist state, dispatch time, SLO (explicit default unless adjusted) and reason.
2. Whenever control returns while open run `python .agents/scripts/check_stage_clock.py --root <workspace> --workflow-id <id> --json`. Normally integrate the terminal snapshot and publish the report before `tester_stage` with `close` and the same workflow ID. Close records `checked_at`, plus `returned_at`, `elapsed_minutes` and final `status` on delivery.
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

Both checkers are read-only. In all v6 procedures, `tester_stage.py open|close|abandon` denotes the
`tester_stage` host tool with those arguments in `argv`, omitting `--root`, never standalone CLI writes.
`tester_stage.py` writes only `execution.stage_clock`, `execution.dispatch_return`, and `metadata.updated_at`.
The orchestrator alone decides and records `status: handle_lost | dispatch_lost`, `triage`, `escalations`
and transitions. Missing host capability blocks v6; there is no manual fallback.

Core v6 close requires a valid canonical phase report, required PRE manifest, current cycle, approved inputs
and report evidence. Missing/stale reports stay undelivered. Diagnose expected artifact/token without success
or redispatch. Refuse wrong phase or inconsistent slot. Diagnose missing manifest evidence or identity mismatch
without alternate aliases or recovery bypass.

Fresh closes pin exact `delivery_dependencies` in core `dispatch_return` and content-addressed
storage. Finalization and transition must reproduce them. Repair may restore exact bytes under the same claim,
never silently change revisions. Already sealed receipt encodings without the pin stand. No historical
rewrite or profile enablement.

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

Any actual main may continue a workflow from its canonical checkout. The ID locates state; it grants
no permission. Check current phase, role, approval, evidence, holds and scope at each operation.
Standalone review and DIRECT are not core deliveries. No pilot fallback.

### Host adapter contract

The Python core is runtime-neutral. Only OMP implements this adapter here. At main `session_start`
launch `python -u .agents/scripts/knowledge_runtime.py --host-server` as a direct child at the canonical
root. Hold its private pipe. The server derives the parent PID, start and process observation domain.
Its exclusive `knowledge-host-<pid>-<start_utc_ticks>-core-update.guard` is in `tempfile.gettempdir()`,
not the checkout. Windows uses a native snapshot and pins a process handle, rechecking the domain, parent PID and
handle before requests. Linux (`/proc`) and macOS (`ps`, not verified natively) require a FIFO or socket
and recheck the parent PID and liveness. Linux starts are boot-relative, not UTC. macOS cannot clear
a descendant scan. Cross-domain observation cannot authorize interruption; see
[platform limits](./RUNTIME_RECOVERY_CORRECTION.md#host-liveness-and-one-way-descendant-scan).

Send a random 32-byte capability as one lowercase hex line. The server replies
`{ready:true,host:{pid,start_utc_ticks,domain}}`; OMP checks readiness, PID and start presence. Then send NDJSON
`{capability,root,actor,method,params}` with private `reservation` only where required. Verify capability
before dispatch; keep both secrets in memory, never in prompts, argv, logs or workflow state. Consume
`{result,reservation}` privately or surface `{error}`. Close on shutdown; after channel loss inspect
durable outcomes instead of reconnecting and replaying effects.

The adapter derives actual main versus child from native context. The core Host supplies `actor()`
(`{kind:"main"}` or `{kind:"sub",role,child_id}`), `host_pid()`, platform process `rows()` and
`decision(ptr)` for adapter-authenticated UI choices. Do not accept these as model inputs. Deny non-main
use of main-only tools and child shell access to the server, alternate bridge entrypoints and mutation imports.
The hooks enforce that cooperative boundary. The capability protects **one channel, not launcher identity**:
no parent-image authentication; an independent launcher can start its own server with a different parent,
lock and capability and submit as main. Shell, build hooks, MCP and same-user direct file writes are not
sandboxed. Never edit runtime JSON or forge evidence, even from main.

### Main operations

- `create_workflow({workflow_name, advisor_mode?})` accepts the three delivery names. Follow [setup](#loading-a-workflow).
- `inspect(workflow_id)` returns the raw state SHA-256 `revision`, phase, attempts, outstanding IDs,
  blockers and possible actions. This read-only view is not approval. Reinspect after publication or refusal.
- `put_evidence({workflow_id,name_hint,content})` saves immutable canonical JSON and returns `{ref,sha256}`.
  For exact UTF-8 reports use `content_text` instead with a `.md` or `.txt` hint. Supply a simple filename,
  not a path. Retain actual user approval and ordinary decision evidence here, not host receipts or
  interruption consent. A pointer alone proves no guard.
  After terminal publication only the exact current `core-recover-lock` diagnostic can be retained;
  the server independently derives it under the OS guard. `recover-lock` also covers a retained
  `delegated-writer` lock. Cleanup does not settle an attempt or a pending Git effect.
- `submit(workflow_id, expected_revision, operation_id, action, payload)` publishes a validated request by
  CAS. Use `<workflow_id>:<unique-component>` (start alphanumeric, then alphanumeric, `.`, `_` or `-`).
  Retained requests compare workflow, input revision, ID, action and public payload before freshness:
  identical replay returns the recorded outcome, changed content conflicts, a fresh stale request fails.
  A recorded refusal may change the revision without advancing business state.
- `operation(operation_id)` looks up the original result and revision, not the latest state. On lost reply
  check this first. `pending` needs reconciliation, `operation_not_found` is not proof of no execution.
  Neither lookup, replay nor restart issues another launch reservation.
- `tester_stage({argv})` opens, closes or abandons through the server with fixed root; inspect `exit_code`
  and `output`. The adapter maps underscores to hyphens. `native-event`, `delegated-writer` and
  `record-decision` are private methods, never public actions.

All v6 publishers require the current authenticated host request. Importing a publisher or constructing
an adapter with the right actor and revision never grants publication authority.
`_scaffold_authority` is a cooperative test seam for low-level fixture publishers only, not a security boundary. It grants no host dispatch or attempt authority; setup-only `claim` and `interrupted` do not create synthetic receipts.

Use `python .agents/scripts/knowledge_runtime.py --root . --state <canonical-runtime-ref> --phase <phase>`
only for read-only checks and proposals; pass `--core-request <ref>` where required. Retain exact evidence
through `put_evidence`. Publish via `submit`, not by CLI. `ordinary-publish` takes `{candidate: pointer}`;
`transition-publish` takes `{event,target,decision}` plus `completion` only at completion. Retain
`orchestrator-transition-decision/v1` with workflow_id, from_state, event, to_state, guard, rationale,
nonempty immutable evidence and approval_ref for explicit approval. Check topology, return, tester delivery
and candidate validity; the orchestrator evaluates semantics. No exit code alone is approval.

| When | Required core operation |
|---|---|
| Before plan review | `scope-plan` with implementation plan, repeated exact `--planned-path`, approved control refs via `--control-path` and optional `--staging-ref`; save returned scope_check. `activation-plan` request `{scope_check: pointer}` (optional explicit opt-in proposal and superseded rationale digests). Retain the successful plan receipt for user review; include its pointer as `decision.plan_check` and in `decision.evidence` on the transition to PLAN_REVIEW. The later approval/bind must use this exact receipt; a changed plan returns through ordinary planning/review. |
| After approval | Submit `ordinary-publish` with actual approval, exact role scopes and plan pins below. Capture the original aggregate v2 baseline. Run `activation-intent` with `{plan_check,baseline}`; retain knowledge_intent. Submit `bind` with the same pointers plus intent. This action pins **knowledge intent only**. Revisions retain the original baseline and lineage. |
| Expanded remediation | During `REMEDIATION_APPROVAL` run scope-plan and activation-plan; publish `approval.remediation_plan_check` via ordinary-publish **before presentation**. Separately publish actual remediation approval, matching knowledge/remediation refs and scopes. Use that exact receipt for intent and transition; a new entry clears the old presentation. |
| Before mutation | Run ordinary dispatch preflight and tester open where applicable. Run `core-prepare` with `{dispatch,allowed_paths}`; retain baseline and preflight and put their pointers in the boundary. Submit `arm` with dispatch, allowed_paths, baseline, preflight and boundary. |
| Before reviewer | Run `core-review-prepare` with dispatch pointer, retain readiness and boundary with readiness pointer; submit `review-arm` with dispatch, readiness and boundary. |
| Dispatch | Submit `claim` with `{boundary,claim}` pointers. Only the fresh claimant can issue one native main task with exact line `KNOWLEDGE_CORE_BOUNDARY <dispatch_id> <boundary_sha256>`. Follow [attempt handling](#attempts-and-writer-routing). |
| After return | Normally reconcile (integrate), publish ordinary artifact slots, close tester stage where applicable, then submit `finalize-return` with original boundary, raw return and ordinary evidence pointers; add review_report for a completed reviewer ([persistence](#review-report-persistence)). Only the [versioned transport](./RESULT_CONTRACT.md#versioned-finalization-projection) may omit deterministic fields. Actual facts remain mandatory. No preliminary index for fresh returns; preserve original acceptance for indexed returns. Never bypass a prepared journal. |
| Completion | In CODE_REVIEW run `core-complete`, retain its receipt, check applicable advisor obligations and publish COMPLETED atomically with `transition-publish` and the completion pointer. Validate persisted state and `core-history`. |

**Approved plans.** Planner writes only its declared plan files under `.agents/plans/**` in the target checkout,
without an attempt or linked writer root. Reject path escapes and runtime aliases. Set
`approval.approved_plan_artifacts: [{path, sha256}]` to cover exactly the distinct declared implementation
plan, spec, tasks and verification plan. Only a sole implementation plan may omit the list and use `plan_check`.
Its path and digest must match the check. Missing coverage (`invalid_plan_artifacts`, `details.missing_paths`)
or changed approved bytes must be corrected before proceeding. The host publishes just those approved bytes
to the checked-out branch via a private Git index and expected-old-OID update; no unrelated staging.
Verify the published baseline before dispatch. Identical content needs no additional commit.
The plan check pins every declared slot's path and digest under one `.agents/plans/<package>/`.
Publication refuses aliases, protected or non-planning paths, wrong slots and substitutions after review.
Before updating refs the host reserves the approval operation with its manifest, target, original base,
publication OID, marker, index identity and proposed state. `operation` reports `pending` until confirmed.
After a crash use the same action and payload with a fresh ID at the inspected revision. Recovery checks
the original reservation and exact marker, ref, approved bytes and index, never a new baseline. The new
receipt identifies the original operation; replay of the original ID still reports its recorded result.

### OMP scoped admission

An external writer is an `implementer`, `worker`, `tester` or `planner` item that main dispatches without a
managed claim. Its inline task text carries exactly one declaration line naming the files it may write:

```text
TARGETS: src/refund.py, src/handlers/refund*.py
```

- The line starts with `TARGETS: ` (exact case, one space) and lists comma-separated entries, each trimmed;
  inner spaces stay part of a name. No quotes, escapes, commas in names, empty entries or continuation
  lines. LF and CRLF both work. Every line starting with `TARGETS` counts, so a repeated or malformed
  line refuses. A `taskFile` hides the line and refuses. No marker, role name or tool list is a declaration.
- Entries are checkout-relative with forward slashes only: no absolute or drive paths, backslashes, `.` or
  `..`, runtime paths, case aliases or a file already declared by an earlier item of the batch.
- The path kind follows the role: `tester` names test files; `implementer` and `worker` production files;
  `planner` files under `.agents/plans/`.
- One `*` is allowed in the final path component only. It expands once at dispatch over existing files
  and must match at least one; a later file needs its exact path.

The first spawn of a batch validates every item atomically, before any child starts. One bad item refuses
the whole batch with its index, cause and a correction hint; later spawns of that batch also fail. Correct
the task text and dispatch a new batch.

Each admitted item is pinned to its actual started child (native id and session). Every edit or write
rechecks the pinned targets, role, the [whole checkout inventory](#read-only-runtime-exit-inventory) and the
physical path, including a target that has since become a link into runtime. Failure, veto, any terminal
status or restart revokes the pin. Writers get only declared edits: no other shell and no nested
delegation. An admitted tester may run its tests through ordinary `bash` while its declaration is live;
host-bridge denial still applies and edits stay pinned to the declared test files. A tester that only
executes tests still declares the test files it covers.

Incomplete inventory, a checkout-level control or any unsettled v6 workflow across linked worktrees,
including idle, blocked and approval-waiting work, refuses an external writer batch. So does an in-progress
`create_workflow`; a writer already running is refused at its next write once the new workflow exists.

Exceptions:

- **Readers** need no line. `req_analyzer` and `explorer` keep unmarked support admission: writes only to
  `.analysis/**` and `.codegraph/**`, plus explicitly allocated nested explorer support under the nested
  contract. Support is not DIRECT production or runtime authority. Any other reader needs a verified
  installed read-only profile, rechecked at spawn; a role name is not evidence, a task-supplied tool list
  refuses and unknown capabilities fail closed.
- **v6 managed writers** dispatched with a `KNOWLEDGE_CORE_BOUNDARY` or `KNOWLEDGE_CORE_CORRECTION` line
  keep their claim's `allowed_paths`. A `TARGETS:` line never widens them and is not unioned with them.
- **Planner window.** While exactly one v6 workflow is unsettled, a batch whose only writers are planners
  (readers allowed) is admitted when that workflow's v6 state has a matching revision, reports
  `planner_permitted` with only `nonterminal` reasons and no controls, all targets lie in one
  `.agents/plans/<package>/`, and every already-named artifact slot matches the declared file of that name.
  Every write rechecks the window; once it changes, the write is refused and the pin revoked, so later
  writes by that child get the generic read-only `needs a declared writer` refusal.

Main declares nothing for its own effects. The core guard's single main-effect classifier allows main's
edits and commands outside runtime, warns beside a live workflow and refuses any call that names
workflow runtime state of any worktree, inline code included. The only exception is the closed set of
[main checkpoint commands](#main-checkpoint-commands). Main reaches the host only through registered host tools.

#### Main checkpoint commands

Main `bash` may run exactly one of these read-only commands per call, from the attached checkout root. Every other
call that names runtime state is refused whole. Children and external testers gain nothing, and the bridge refusal
always comes first.

- `python .agents/scripts/knowledge_runtime.py --root . --state <canonical-ref> --phase <phase>` with:
  - `scope-plan`: `--implementation-plan`, one or more `--planned-path`, optional repeated `--control-path`,
    `--staging-ref` and `--verification-revision`
  - `activation-plan`, `activation-intent`, `core-prepare`, `core-review-prepare`: one `--core-request`
  - `core-complete`, `core-history`: nothing more
  - `core-request-build`, `core-request-preflight`: `--core-request`, `--preflight-operation` and optional
    `--expected-state-sha256`. Both accept `transition-publish`, `ordinary-publish`, `activation-plan`,
    `activation-intent`, `core-prepare` and `core-review-prepare`; only preflight also accepts
    `amend-staging-schedule`.
- `python .agents/scripts/validate_runtime_state.py --state <canonical-ref>`
- `python .agents/scripts/validate_subagent_dispatch.py --root . --runtime <canonical-ref> --dispatch <evidence-ref>`
- `python .agents/scripts/check_knowledge_targets.py reconcile --contract v2 --root . --workflow-id <id> --phase result`
  with intent, dispatch baseline and `--dispatch-id`; optional `--allow-pending` and paired previous-result or
  schedule-state ref and SHA
- `python .agents/scripts/build_test_execution_plan.py --root .` with values for `--plan`, `--source-change-ref`,
  `--testing-source-state`, `--runtime-state` and `--runtime-state-sha256`; optional `--verification-plan-ref`,
  `--impact-handoff` and `--trigger-evaluation`; never `--output`

Write flags in full, as separate words, with literal values; simple quotes around a value are allowed. Wrappers,
redirections, pipes, compounds, substitutions, comments, unknown or duplicate flags, aliased or absolute paths and
evidence of another workflow refuse. The commands only print proposals or verdicts: retain them with `put_evidence`
and publish with `submit`. This is a cooperative literal check, not a sandbox.

### Attempts and writer routing

The claim evidence is `knowledge-core-dispatch-claim/v1` with workflow_id, boundary pointer, dispatch_id
and intent_digest. A committed claim records workflow, logical slot, dispatch and unique attempt, operation,
boundary, claim, phase, role, approval, allowed paths, baseline, host PID/start and workspace where applicable.
Competing open attempts on overlapping paths block even across workflows. The reservation is not delivery.
At `tool_call` match exactly one task and role; consume the private reservation once at
`before_subagent_spawn`. Publish `admitted` or a positive synchronous `vetoed` through `native-event`
with original workflow, attempt, call ID, index and role. Map `task:subagent:lifecycle` started and
completed/failed/aborted to start and terminal with actual child ID and session file. Retain child session
path SHA-256 as evidence. Missing or substituted chain cannot certify a return. Late callbacks stay on
the original attempt. Never infer no-start from silence.

Each mutation attempt gets its own linked branch and absolute workspace. Use that root in dispatch and
start commands with `cd "<workspace>" &&`. Relative edit/write paths route there; absolute paths must
resolve there. Check every target, physical ancestry, Windows aliases, active start, phase, role and exact
approval. Implementer writes production, tester tests, reviewer is read-only. Only allocated artifacts
belong under the original runtime root. Refuse uncertain routing; never fall back to target writes.

For approved nested implementer → worker production, the private `delegated-writer` reserve checks a
subset of the live parent's paths and provisions a separate root. Starting bytes (including absence)
must match the parent on reserved paths or `parent_path_dirty` blocks. At completed/failed/aborted handback
recheck scope and parent bytes. Apply only verified changes to the parent's files without advancing its
branch or replacing unrelated edits. An unresolved writer marker blocks ordinary parent settlement.

**Two closures for launched work:**

1. Native terminal **and** reconciled delta. Non-workspace attempts record `no_delta`. For a writer,
   terminal freezes a commit, even for empty changes. Submit `reconcile-snapshot` with
   `{attempt_id,oid,expected_old_oid,decision:"integrate"|"reject"}` using that snapshot and base.
   No host exit is required. Validate the whole frozen diff against current scope, role and path kinds;
   refuse unsafe or out-of-scope deltas as a whole. Integrate only the checked OID by target-ref CAS.
   If terminal retention outlived the callback, inspection exposes the retained snapshot or an exact
   `recovery` payload for `reconcile-snapshot`. Without a saved snapshot only explicit non-delivery
   rejection is possible for a writer; no recovery reads later edits as terminal work. Read-only attempts
   can finish `no_delta` from their exact terminal. See [publication repair](./RUNTIME_RECOVERY_CORRECTION.md#publication-and-marker-repair).
   Later workspace edits cannot enter. A moved ref, dirty or untracked target paths intersecting allowed
   paths or the delta, or changed approved plan bytes require recheck. Preserve unrelated staged,
   unstaged and untracked work. Target dirtiness follows normal Git conversion rules; a clean CRLF checkout
   of an LF blob is not by itself drift. Host-managed worktrees preserve exact bytes across CRLF settings
   and Git filters; never normalize approved hashes. Drift or refusal leaves work open; explicit rejection retires
   without delivery. Integration retires the workspace but does not accept the ordinary return.
2. Without terminal only a committed [interrupted operation](./RUNTIME_RECOVERY_CORRECTION.md#interrupted-work-and-retained-evidence)
   retires uncertain execution. Preserve the workspace and evidence without delivery or integration.

A positively vetoed spawn is nonexecution, not a third way to certify launched work. Completion audits
committed claims against attempts, lifecycle and retained history, PRE before final TESTING and accepted
review, approval, advisor obligations, idle markers and absence of outstanding work, stops or publication
holds. PRE cannot substitute for final evidence. There is no post-terminal authority step.
Historical replay verifies retained host operation and reservation records by digest without requiring
Git membership. Live operations and completion retain their normal validation checks.

Reviewer `finalize-return` advances `execution.review_cycle` exactly once with
resolution for verified `review_accepted` or `findings_found`. Retain dispatch_cycle and completed cycle
in the receipt. Never increment separately before advisor reconciliation. Blocked review is not acceptance.
Canonical report: exact structured `result` as JSON or one fenced JSON block in Markdown.

Tester open pins the canonical execution plan. Arm, claim, resolution, tests_passed and completion verify it.
Require fenced PRE YAML with flat fields and inline ID lists. Before CODE_REVIEW check final report refs,
selected IDs, passes and evidence paths. Ordinary guards own freshness and semantic adequacy. Record explicit
approval.design_approval_ref / approval.remediation_approval_ref independently of knowledge intent approval.
Resume requires execution.blocker.resume_target.

Historical v5 requires the pinned harness. Validate persisted versions before dispatch. Default v6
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

Core write/preliminary checks precede advisor discovery. Native checks remain independent.
Commit core admission once per independently permitted route. D1–D5b warns externally and skips unsafe
association without veto or pending-evidence replacement. Inventory reloads current bytes after admission.
Save failure leaves native/core lifecycle independent. Later external denial or interrupted publication means
uncertainty, not no-start. Advisor-only remediation requires exact `decision.advisor_check` and `advisor_concern_ids`.
A debt uses only its completion decision. Retain nested scope, testing inputs, PRE/final report dependencies,
counters and review limits.

Direct PRE revision (v6): before `activation-intent` / `submit` action `bind` with the same approval and
revised implementation-plan bytes, supply `revision_decision` as an immutable ordinary `plan_revision_ready`
decision pointer. Record the exact current history `entry_sequence`, prior approval_ref, authoritative guard,
rationale and evidence pointers to the prior intent, new plan-check, latest resolved PRE scope-change boundary
and preceding ordinary PRE revision decision. The binder verifies the actual PRE return/acceptance and current
route, permits only the changed content digest of the same implementation plan with unchanged scope, control
content/mode, policy and schedule, and rejects knowledge-declaration changes/supersession or required preparation.
Content-stable index membership is not identity. The later `transition-publish` must use the exact decision
pinned by the bind. This is recorded orchestrator semantic evaluation, not authenticated proof of unchanged
expected behavior or public contracts. A verification-plan revision is excluded from this same-approval route.

**Direct plan digest.** That bind also replaces the implementation plan's `sha256` in
`approval.approved_plan_artifacts` with the newly checked digest, in the same reservation and CAS as the intent.
The old manifest must still equal the previously checked package. Path, other entries, approval, scope and
schedule stay unchanged. `ordinary-publish` never substitutes a digest, even while the direct revision is pending.
Intent provenance keeps the manifest from before the bind. Replay holds it to the slots of the previous plan check,
derives the later one, and holds that to the new slots and every dispatch snapshot, through successive revisions.
Only an absent field with a sole implementation plan falls back; null or a missing or changed sibling refuses.
A later explicit approval starts a new package.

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
immutable dispatch baseline. Delivery, impact and static-witness readers compare at
that pinned frontier. Never upgrade an old digest by adding every clean control. Content/mode,
non-control entries and HEAD remain identity. Preserve original metadata for supported
`tracked_plan`/`worktree_plan` controls. Ignored-runtime controls keep their existing exception.
Plan checks use `knowledge-plan-check/v2` and ordinary scope checks only. A retained planner
window blocks work but grants no registration, snapshot, recovery or publication authority.
A nonignored plan requires a relative planning-folder history link; an ignored plan requires the whole workflow-ID
token, classified by actual `git check-ignore`.

For fresh unprofiled logical unit staging v2, ordered two-owner production-file handover may enter the designated writer from an approved earlier unit, leave that writer to a later mandatory dependent unit, or transfer between two mandatory directly dependent units on the same side of the writer. A direct earlier-to-later transfer across the writer frontier is also permitted, provided the designated writer remains a separate required unit and the transferred production path does not belong to its scope. The later owner still cannot prepare, claim or settle before the accepted debt-free writer, even without a declared dependency on that writer; the predecessor file identity must remain fresh through the writer and any failed successor attempts. Knowledge target and registry paths are never shared. Earlier successors may retain only rederived approved debt; later units require the writer's accepted debt-free result and may not defer debt. Failed successor mutation retains its actual handover lineage but not completion; mandatory dependency receipts, live file freshness and aggregate exit remain enforced. Explicit PRE scope-change reapprovals may migrate actual outstanding logical debt before any implementation allocation, with the same approved schedule and declaration, exact closed predecessor prefix, retained pending/fulfilled obligations, registry and snapshot identity. A repeated migration additionally pins the immediate predecessor migration digest; readers iteratively rederive every earlier proof from the retained plan, approval, exact PRE prefix and actual result. Prefix intent blocks are contiguous and cannot revisit a superseded intent or include any implementation allocation. The first migration retains its original proof shape. The new intent's first preflight must match that frontier; its first result pins the migration proof digest. The new approval can revise unallocated unit mapping, not reset a consumed unit attempt. Historical readers rederive the old receipt and new authority. Post-allocation or changed-declaration/schedule migrations remain unsupported. The read-only core-recovery-status diagnostic may report knowledge-partial-unit-frontier/v1 for an idle, unfenced, original disjoint logical implementation with accepted units, unfinished mandatory work and actual pending debt. It derives consumed attempts from exact original slots and reconciled ordinary receipts, rechecks bound plan/dependencies, pending and fulfilled documents, registry and current aggregate snapshot, and pins the canonical state and closed prefix. The report is not revision, retry, approval or transition authority. No-start/interrupted, shared, repair-entry and profiled combinations are excluded from this diagnostic; ordinary recovery remains unchanged. After a successfully reconciled implementation using a verified PRE migration chain, the existing settled capture remediation route may preserve the final writer and aggregate across a new explicit disjoint production scope approval; prior PRE receipts remain in the immutable prefix and no implementation attempt is renewed. A fresh or checked PRE-migrated logical staging plan with explicit dependency revalidation opt-in (disjoint units or the bounded ordered pair below) can enter POST production repair only through the actual failed TESTING transition and retained debt-free implementation aggregate. A versioned unit_post_repair proof pins both transitions, accepted writer receipt and failed test receipt; live and historical readers rederive it. For a PRE-migrated intent the proof also pins the exact current migration digest after independently rederiving all PRE ancestors. The repair is still in the latest implementation intent, not a cross-intent repair or a renewed writer deadline. Repair allocations have distinct repair staging slots and no deferral or failed-writer pending authority. Prior completions may carry only while exact snapshot and dependency receipts remain valid; a superseded dependency requires fresh substantive delivery or approved zero-delta revalidation. Repair cannot supersede a dependent or later frontier already allocated in that entry; post-writer work requires current accepted writer and required earlier units. A fresh two-required-owner shared production plan with an opted-in successor may rerun both owners on actual POST repair, including fresh or checked PRE-migrated logical staging when the designated writer is one of the two owners. Zero-delta successor revalidation must match the current accepted predecessor's exact shared snapshot and unchanged prior nonshared bytes, retaining normal handover proof and, when staged, the debt-free repair authority. No shared completion is silently carried between entries. Cross-intent repair and larger shared repair graphs remain unsupported. More than two owners per path and parallel mutations remain prohibited.

With any bound schedule, every profile refuses an unscheduled pending PRE dispatch with `pending_schedule_missing` before baseline capture/allocation, at prepare/arm and again at claim. Reserve PRE retry IDs before plan approval. IMPLEMENTATION/REMEDIATION exceptions, no-schedule behavior, writer ordering and all retry budgets remain unchanged. Pending is never final TESTING, review or completion success.

An amendment is a separate operation, never a retry-budget extension: read-only `core-request-preflight --preflight-operation amend-staging-schedule --core-request <request>`
and CAS `submit` action `amend-staging-schedule`.
The request is exactly `{amendment: EvidencePointer}`; the existing request builder supports it. The immutable
`knowledge-staging-amendment/v1` record contains `workflow_id`, `intent`, `prior_schedule_digest`, `new_schedule`,
`previous_amendment` (pointer or null), `after_boundary_count`, `boundary_prefix_digest`, `entry_sequence`,
`history_digest`, `intent_provenance`, `authorization` (`operation_id`, `revision`), `reason`, `approval`, plus `contract`.
Approval is exactly `knowledge-staging-amendment-approval/v1`, `confirmed: true`, an actual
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

Cut over compatible readers, publishers and hooks together after review and writer quiescence. Restart
OMP from the project root and use fresh IDs; do not migrate old records. Preserve diagnostics and user work.
Rollback requires a matching reviewed set and restart, not mixed readers. Static tests do not certify installation.

### Mandatory and optional dependencies

Consequence is operation-local: **required** means the operation must fail closed when the dependency is
not proved; **optional** means the enrichment may be omitted with a recorded gap, without implying required
evidence is satisfied. Capture policy and registry state are not interchangeable with optional context retrieval.
A missing required business fact must still be obtained from authoritative source evidence or explicitly
clarified; inability to retrieve an optional document never makes that fact optional.

At bootstrap require the project policy and actual initial registry status/digest (disabled skips registry).
Refuse malformed policy/index, changed pins or unsupported profiles. Initialized bootstrap, scope-plan and core
context verify pinned policy bytes, version, adoption and profile, not live registry.
Scope-plan also verifies canonical state, exact scope and controls.

Plan publication rechecks scope, plan, applicable live policy/registry, normalized declarations and prior
intent/result on revision. Validate even `not_enabled` and `enabled_no_capture_required`; never silently change
mode. Bind requires approved plan, scope, baseline, registry transition, declarations and any pending schedule.
Initial registry mismatch retains `registry_conflict` / `successor_reapproval`; never repin or fake binding.
Even disabled, intent-pinned operations verify immutable intent, scope, controls, role/stage, provenance,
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
Emit `policy_drift: null` (unassessed), never false or error fallback. Standalone reconcile,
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
Scope, plan, policy, approval and later checks stay independent. In terminal `historical` verify ordinary
history prefixes, committed claims, attempts and retained boundary chains. Caller results are not authority.
For pre-cutover terminal records without attempt identity, replay the retained native owner, original
workflow, claim, lifecycle and provenance against their pinned evidence. This is read-only compatibility:
never infer a live owner, substitute a session for the original workflow and attempt, or rewrite history.

Separate audits, changed state/pins or retained bytes and new invocations require fresh mandatory byte reads.
Do not share views without separate equivalence proof across independent provenance/transition checks,
reservation replay, tester delivery/freshness, pre/post CAS candidate validation or post-write revalidation.
Retain historical tamper and byte mismatch tests. No mtime, stat or unchecked digest shortcuts.

## Default v6 core recovery

<a id="f03-signed-and-local-cooperative-owner-recovery"></a>

**F03 release evidence is historical.** Its operator procedures and certification claims do not apply
to new workflows. Do not provision recovery credentials or operate on old records. Use the workflow ID
and original attempt below.

Preserve exact lifecycle, stage snapshots, ordinary decisions, approval, blocker and completion evidence.
Before recovery load the [interruption procedure](./RUNTIME_RECOVERY_CORRECTION.md#interrupted-work-and-retained-evidence).
A missing event, timeout or absent marker is neither a terminal nor proof of nonexecution. A completed
child missing a return needs reconciliation, never an invented delivery or interruption. A genuine recovery
resolution on a legal BLOCKED edge must be the latest exact one, with original resume target and decision
evidence. Keep retry accounting. Never infer success or transition permission from recovery.

#### Staging, retry and rollout limits

Before approval reserve every early mutating dispatch ID (PRE tester and early producers) in execution order,
placing each likely bounded retry immediately after its first attempt. The designated writer comes last.
Pending knowledge is allowed only for named earlier IDs. Writer retries require explicit reapproval. Unreserved
post-writer retries also require reapproval. A successful slot never renews.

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
`action` and `retry_safe` over legacy `retryable` hints. While `retry_safe` is false, never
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
- Host: original operation ID, request, attempt, native chain, snapshot and disposition.

Compare current stage/cycle, approved scope, intent and attempt. A candidate pointer alone cannot prove
inclusion. Preserve orphans and hold without equivalence. Indexed returns require
original evidence, never automatic reindexing, repinning or redispatch.

**Confirmed commit versus ambiguous failure.** Transition/ordinary, activation and bootstrap publishers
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
`retry_safe: false` and `action: hold_and_reconcile` prohibit automatic retry or reset. Host operation
records are not retry grants. Preserve exact request/evidence and orphan provenance. Reconcile durable
outcome and authority before separately justified publication. Never edit SHA/JSON, repin, replay external
work, consume dispatch attempts solely for CAS or start successors on exhaustion. Apply commit/uncertainty
rules above. Durable accounting requires separate review before automatic regeneration/retry.

Activation plan/intent entrypoints validate shape once per direct or preflight request before semantic checks.
Nested plan receipt revalidation remains a separate required request. Transition/ordinary publication requires
pre-lock shape checks and independent publisher validation. Prepare still checks stage, role, Git safety,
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
use fresh selection; initialized records use the raw pin. Replay verifies canonical state, policy and
profile without re-enrollment or repinning. Tester attempt/summary telemetry uses validated reservations,
not raw strings. Mixed/invalid profiles produce accounting errors, never legacy counts or execution decisions.
Keep exact raw identity and field presence in bootstrap, intent and transition provenance. Native allowlist,
pinned evidence and Python claim checks stay independent. Retired profiles fail as unknown, never as unprofiled.

Live prepare, claim and historical replay check retry predecessor and effective schedule. Before spawn claim
rechecks armed slot/entry, approval, attempt identity, unused dispatch ID and staging reservation.
Keep accounting, attempt limits and counters.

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

Allocated child write/edit to runtime evidence requires regular paths in the current workflow namespace,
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
the accepted result, allocate an attempt, or authorize an implementation-ready event. Exhaustion exits are a
user grant, host `cancel` or a successor per the [attempt budget](./RUNTIME_RECOVERY_CORRECTION.md#attempt-budget-and-no-start).
Other unprofiled stages and refusal codes remain outside this narrow recovery lane.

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
retry-credit authority. No additional dispatch, success event, attempt, reset or rollback is authorized.
Resume uses the original existing BLOCKED resume edge and existing retry/return checks. CODE_REVIEW and REMEDIATION
have no corresponding direct resume edge; do not use this operational route for them. Use host `cancel` or
existing recovery policy instead.

**User cancellation (definition 6).** Cancellation is the user-consented host [`cancel`](./RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action) action from every nonterminal state, including a null policy; its controls, fences and settlement follow [cancellation and maintenance](./RUNTIME_RECOVERY_CORRECTION.md#cancellation-and-maintenance). A regular `transition-publish` cannot cancel. The legacy settled-frontier record below is historical replay only: the three delivery state models allowed `cancelled → CANCELLED` from PREPARE_CODEBASE, PRE_IMPLEMENT_TESTING, IMPLEMENTATION, TESTING, CODE_REVIEW and REMEDIATION. Only the orchestrator may propose it after an actual explicit user decision; never infer cancellation from an agent return, generic exit request, or timeout. Persist a separate `knowledge-core-user-cancellation/v1` JSON with exactly `contract`, `workflow_id`, `from_state`, `decision: "cancel"`, `state_sha256` (raw current runtime SHA-256), `history_digest` (canonical digest), `intent` (current pointer), `boundary_history_tail` (last pointer or empty list) and `user_message` (actual explicit confirmation). Put its exact immutable pointer in the ordinary decision's `cancel_confirmation` and `evidence`. Use guard `user_cancelled_at_idle_frontier`, the normal transition-publish CAS and current source digest. This records the user's decision through the cooperating orchestrator; it is not independent authentication of chat origin. The publisher refuses outstanding boundary/claim/correction/partial/planner work, live parent/writer, retained bootstrap lock and stale confirmation; history replay verifies the exact retained decision/frontier without replaying Git. Cancellation preserves prior return/index/receipts and testing verdict, does not assert success, and does not roll back mutations. The effective binding owner uses the existing verified terminal release protocol after cancellation. Legacy records never force release or transfer ownership; host `cancel` over active work follows its [writer fences](./RUNTIME_RECOVERY_CORRECTION.md#writer-fences) and [blocking controls](./RUNTIME_RECOVERY_CORRECTION.md#blocking-controls).

Failed canonical unsealed PRE validation may expose `preseal_recovery` via `tester_stage.py close`.
Retain identifiable original report/manifest bytes in immutable artifact storage only with exact current
claimed tester boundary/plan/cycle, completed native lifecycle and bounded delta. Failure leaves state,
claim, cycle, index and execution result intact. Infer no seal, acceptance, profile enrollment, receipt or
result. Never rerun solely for format. Indexed returns require ordinary reconciliation; otherwise hold.

## Finalization and indexed holds

**Prepared finalization (default unprofiled implementer lane).** Submit `finalize-return`.
First publish canonical slots under their guards. Request exactly immutable `boundary`, `return` and
`ordinary_evidence` pointers, subject to indexed and lane rules below. Validate original boundary, claim,
intent, attempt, terminal lifecycle, ordinary return, actual Git delta, scope and reconciliation. Generate checker
acceptance, receipt and resolution. The in-memory index stays provisional.

Under state lock one immutable `knowledge-core-finalization-journal/v1` per boundary pins request, preimage,
claim, native lifecycle, receipt and proposed resolution digest. Journal alone is not acceptance.
Immediately before replacement revalidate original state, claim, intent, attempt lifecycle, live reconciliation
and all journaled evidence. One state CAS publishes index and resolution and closes the boundary. History
pins and validates the journal. Stage transition stays separate.

Outstanding prepared journals block competing core and tester stage publication, interruption, ordinary
publication bypass and legacy commit bypass. Exact replay and existing lock/marker cleanup remain available.
Use exact lock recovery for retained publication locks. `core-recovery-status` reports prepared/conflicting
journals without execution authority. Pre-CAS replay revalidates identical inputs. Refuse changed input,
preimage or projection without overwrite. Hold drift for authorized recovery. Never edit journals or redispatch.
No automatic source restoration or supersession.

**Finalization recovery.** After a lost acknowledgment, look up the operation before exact reconciliation.
Only verified state-linked journaled resolution with original index row and matching attempt
permits `already_committed`, without state replacement or redispatch.

Existing unprofiled implementer indexes additionally require original immutable `acceptance`, return and
ordinary evidence pointers. Verify exact index and checker output without regenerating acceptance or appending
or replacing the row. Journal this supplemental reconciliation with all live and historical checks.
Legacy aliases lack original digests. Obtain original retained pins, never hash current aliases as originals.
Missing or contradictory pins require retaining boundary/claim/index under hold/quarantine-successor policy.
No automatic abort or rollback. This neither proves index-time provenance nor changes
retirement or other lanes.

**Audited indexed hold.** For an exact live unprofiled implementer boundary and current state digest,
Submit `record-indexed-hold` with only `boundary` and nonblank `reason`.
Under state lock check current claim/intent/attempt and idle markers. Retain no-clobber `knowledge-core-indexed-hold/v1`
with exact index rows, observed alias digests (not originals), native lifecycle, retained markers, delta
paths or explicit unknown, pending obligations and declared reason. Exact repeats preserve state bytes.
Changed inputs cannot replace the audit. Leave boundary and claim intact for exact original reconciliation.
Apply cross-lane restrictions below.

**Retained indexed-hold lineage.** New holds capture v2 baseline-format identity (path, SHA-256, mode),
original HEAD and matching observed delta. Record unknown for unavailable/inconsistent capture. This is
neither byte backup nor cessation proof. Replay older holds without retrofit. New indexed reconciliation
journals pin matching holds by immutable pointer and verify profile, boundary, claim, intent,
baseline and index. Committed/historical checks verify pinned audit and snapshot without current Git.
Never rewrite prepared journals for later holds. Keep indexed returns under hold if originals are
unavailable. No rollback authority.

**Unprofiled tester finalization.** Admit `tester.pre` / `tester.verify` only on matching PRE_IMPLEMENT_TESTING
/ TESTING mutation boundaries. Apply the same claim/attempt/intent fence, ordinary checker, exact indexed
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

### Review report persistence

The reviewer returns only and main writes no runtime file, so on OMP main stores a completed review in this order:

1. `put_evidence` with `name_hint: "review-report"` and `content` set to the `result` object of the actual return,
   not its envelope. Identical bytes return the same pointer.
2. `ordinary-publish` with that `ref` as `artifacts.review_report`, before indexing or finalization.
3. `finalize-return` with the original raw return, ordinary evidence and the same pointer as `review_report`.

Only an active CODE_REVIEW reviewer boundary admits `core-input-review-report-<sha256>.json`, and only in this slot;
every other `core-` name stays refused. Slot, resolution and replay require the canonical object its name digests;
resolution and replay also require exactly the bytes of the returned `result`. The file alone grants nothing. An
incomplete review stores no report. After an interruption inspect the operation and the slot, then repeat identical
bytes; once a journal is prepared, resume its exact request and never republish the slot. An allocated
`review-report.json` or one fenced JSON projection stays valid.

### Publication and holds

**Publication fencing.** Keep pinned writer gates. Core returns use ordinary indexes. New returns need no separate
index CAS. Journal contract profile and exact candidate row. Historical readers verify retained candidate,
not aliases. Already indexed returns require exact original evidence, never rehashed acceptance. Use the prepared
journal fence above. Use host publication. Installed OMP certification remains a release gate.

**Cross-lane hold.** `record-indexed-hold` supports any exact eligible outstanding mutation/reviewer boundary.
`record-finalization-hold` also permits an unindexed prepared journal. Both use one immutable audit slot,
exact state digest and claim/attempt/intent checks. Preserve index, state and worktree. Ordinary publication
cannot delete or replace active unprofiled implementer or tester rows. Reviewer holds retain exact readiness,
never invented baselines. Apply retained lineage above. Hold status proves neither original hashes, cessation
nor acceptance. No terminal resolution, retry, transition or successor authority. Quarantine unrecoverable
work without bypassing attempt settlement or successor approval.
