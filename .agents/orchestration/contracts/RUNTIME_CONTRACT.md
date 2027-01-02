# Workflow Runtime Contract

This is the canonical runtime contract. The orchestrator reads and applies it when `ORCHESTRATOR.md` requires it. Never validate against the backup archive. Scripts named without a path are in `.agents/scripts/`. "Evidence directory" means `.agents/orchestration/runtime/<workflow_id>-evidence/`.

## Select before acting

- Determine identity from the workflow and its definition. Where a profile applies, also use a legitimate pristine profile choice before bootstrap or the validated existing `execution.project_knowledge.contract_profile`. A default v6 record without a profile is valid. Apply the `workflow_definition.py` identity and capability relations, the current state, the next transition and the intended operation.
- Before creating data read every matching procedure in full, together with this contract. These procedures are for the orchestrator only.
- Never infer identity from current flags. Refuse unknown or mixed identities. When mandatory input is missing, uncertain or unreadable, preserve evidence and hold.
- S, Harness, legacy v5 execution and pilot/native enrollment profiles are retired. Their records are read-only history and fail closed. Never enroll, pin, resume, correct, redeliver or dispatch them. Missing metrics or envelopes prove nothing. Abandonment grants no retry credit or budget reset.

### When to read the recovery contract

[Recovery and correction](./RUNTIME_RECOVERY_CORRECTION.md) owns the exceptional procedures. Read it in full before you act on any of these exceptions:

| Area | Exceptions that require it |
|---|---|
| Attempts | A veto; an uncertain or abandoned claim; repeating an unclaimed arm; any further attempt for a work that already has one, including re-entry after a failure, a finding or `BLOCKED` |
| Refusals | An actual admission refusal; an operational `BLOCKED` |
| Results | A launched attempt without acceptable delivery; a lost terminal callback or recovery from a retained terminal snapshot; open integration debt |
| Routes | Publishing any route that withdraws an existing accepted head, including `production_failure` and `findings_found` (see the [route table](./RUNTIME_RECOVERY_CORRECTION.md#effective-work)): read it before you publish the route |
| User decisions | Successor correction; cancellation |
| Controls | Damaged or missing evidence that an action needs |
| Publication | An ambiguous publication, or one that stays pending after a crash; a confirmed post-commit failure; a lost finalization acknowledgment |
| History | Investigation of an abnormal status or history |
| PRE | More than one declared PRE unit; a stale, skipped or failed PRE unit; a PRE revision |
| Units and knowledge | POST repair; post-unit remediation reapproval; an open missing-knowledge repair |

These ordinary situations are not exceptions:

- a claim that is executing normally;
- ordinary progress between accepted units, such as an accepted first unit that waits for the second;
- a first forward transition that has no earlier accepted head to withdraw;
- the waiting debt between integration and valid finalization.

Ordinary delivery needs only this contract for its runtime rules: inspection, first admission, one declared PRE unit, an approved [ordered handover](./PLANNING_CONTRACT.md#ordered-shared-path-handover), a successful return, completion and the exit inventory. A link to a recovery section inside an ordinary rule is not a trigger by itself. If you cannot tell whether a case is exceptional, read the recovery contract. A wider loading condition in `ORCHESTRATOR.md` also applies. Never infer that a process stopped, and never retry automatically.

## Loading a Workflow

After selection:

1. Read the workflow Markdown file for intent and flow.
2. Load its `state-model.md`, the authority for states and transitions, and its `runtime-state.schema.json`.
3. For definition-6 delivery follow [the host lifecycle](#default-v6-core-lifecycle). `create_workflow` creates `.agents/orchestration/runtime/<workflow_id>.json` (ignored, untracked) from the embedded template with a fresh ID and timestamp. Its null policy is only a setup placeholder. Before any child submit `bootstrap-publish` with `{}` and the returned revision. Then validate the record with `validate_runtime_state.py --state <path>`. Missing capability or a failed bootstrap blocks setup. There is no manual substitute.
4. For other workflows keep the embedded template's schema version, unique ID, workflow name, initial state, active agent, approval requirements, status and timestamp. Validate schema and semantics before use.
5. Before resuming, `inspect` by ID and validate the persisted state. Follow the [definition-version rules](./TESTING_CONTRACT.md#definition-version-resume-and-migration). Never change a running definition. Never migrate or reinterpret old runtime bytes; use a fresh record.

## PRE partition runtime trace (dormant)

[`PRE_TEST_PARTITIONER.md`](./PRE_TEST_PARTITIONER.md) and `validate_pre_partition_dispatch.py` are dormant. They own `testing.pre_implementation.partition_dispatch` and its guards. While their preflight or capability is unverified, PRE runs as sequential tester-owned units (see [ordered PRE units](#ordered-pre-units)). A partial return authorizes neither `baseline_ready` nor `tests_passed`. Keep the canonical slots and guards.

## Runtime State Ownership

After every agent result, user decision, approval, failure and transition the orchestrator updates at least:

- `current_state`, `previous_state`, `active_agent`, request summary and classification;
- agent artifact refs, approval status and approved scope;
- retry and review-cycle counters, transition history, and `metadata` for raw and additional context.

Check each subagent proposal against the current state's events and guards (see [Transition Evaluation](#transition-evaluation)).

The persisted `runtime_schema_version` stays `1` and is independent of the Markdown `schema_version`. Never silently rewrite or coerce a version. An explicit migration must preserve history, approvals, artifact refs and unresolved blockers.

## Advisor reconciliation

Only an explicit `advisor_mode: checkpoint` at creation opts in. Bootstrap pins the canonical workflow ledger and the completion policy. Follow the [advisor contract](./ADVISOR_RECONCILIATION.md) for the ledger, warnings, review attribution, assessment and individual debt. The checkpoint's workspace fingerprint covers the approved file list; without one it only warns `file_freshness_not_checked_no_approved_paths`. A stop shows pending questions; it changes no workflow history and vetoes nothing on advisor grounds. Reopen by workflow ID. Silence or an intent to resolve is not a disposition, and deferred never means passed. The independent core, native, role, approval and write guards still apply.

## Read-only runtime exit inventory

`python -B .agents/scripts/knowledge_inventory.py --inventory --root <checkout>` reads only non-dot `*.json` files directly under that checkout's `.agents/orchestration/runtime/`. A missing directory is empty. The scan does not consult Git, linked worktrees, history or controls.

### Inventory classification and admission

- `workflows` lists `file`, `current_state` and `settled` in filename order. Only `COMPLETED`, `CANCELLED` and `DEFERRED` are settled. Any other nonblank state string sets `unsettled` to true, including `BLOCKED` and approval waits.
- Unreadable or unsafe files, invalid JSON and missing or invalid states appear by filename in `warnings` instead of `workflows`. They set `complete` to false independently of `unsettled`. The [external writer guard](#omp-scoped-admission) reports each warning but still uses the readable states. A failed scan or unusable response refuses admission.
- `create_workflow` serializes the scan and publication under the checkout's `.workflow-create` guard. A running workflow or any warning causes `operation_conflict` without creating state. The error identifies the occupying workflow or names unreadable files to move out of the runtime directory before creation.
- Terminal [maintenance obligations](./RUNTIME_RECOVERY_CORRECTION.md#inventory) stay with their workflow. Claims and Git publication do not check other workflows' attempts or pending effects.

### Exit inventory report

Every handoff contains a fresh, timestamped inventory report, not a committed list. This deeper report is separate from the admission scan. It authorizes no cancellation, retry, migration or recovery.

1. List **every** top-level runtime JSON, including dot-prefixed controls. Record raw SHA-256, identity, definition or profile, state and status, and evidence namespace. Distinguish controls from workflow instances.
2. Compare `inspect` with the retained attempts, operation results, snapshot dispositions, live parent and writer, pending review, active and correction boundaries, claims, planner, dispatch-return token and verdict, and blockers. Cite exact refs and hashes. Missing or unreadable proof is uncertainty, not absence.
3. Classify each row as active delivery, a genuine unresolved hold or terminal residual text. Neither a terminal status nor a timestamp settles a retained claim or live marker. A waiting dispatch-return or an old cancellation message is not fresh proof either.
4. For every row give the inclusion or exclusion reason, the uncertainty, the next individually authorized action and its prerequisites:
   - PREPARE_CODEBASE, PRE_IMPLEMENT_TESTING, IMPLEMENTATION and TESTING may use their existing genuine operational blocker and resume.
   - CODE_REVIEW and REMEDIATION have no direct BLOCKED resume. Preserve the diagnostic and stop only through the user-consented host [`cancel`](./RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action).
   - A workflow that is already BLOCKED uses its legal recorded resume route or user-consented host cancellation.
5. Preserve uncertain work. An approved successor uses a separate physical checkout and inherits no unfinished changes. As part of the inventory never manufacture a rejected return, force a resume, migrate a profile or execute an exit.
6. Rehash the snapshots at the end and reconcile changed rows. Report hold or unknown while settlement is unproven. Such uncertainty does not block a user-consented cancellation.

Each workflow's state model owns its topology. [Host cancellation](./RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action) records observations without settling outstanding work.

## Metadata Contract

Every runtime state has `metadata` with `raw_context` (`user_prompt`, `source_snapshots`, `agent_outputs`), `additional_context` (`user_clarifications`, `repository_rules`, `project_skills`, `constraints`, `notes`, `workflow_selection`), `tags`, `correlation` and `updated_at`. The template in each `state-model.md` gives the exact shape.

- Keep original evidence or refs (prompt, issues, extracts, logs, tool output, handoffs) in `raw_context`. Keep normalized or supplemental facts, rules, skills, constraints, assumptions and notes in `additional_context`.
- Prefer refs for large or sensitive payloads. Never persist secrets, credentials, private tokens or unnecessary personal data. Separate facts, hypotheses and unresolved gaps.
- Each state defines the keys it reads and updates. Preserve metadata unless verified newer evidence explicitly supersedes it.
- **`agent_outputs` entries:** for a legacy `result-contract/v1` result append one index entry after its check runs. [`RESULT_CONTRACT.md`](./RESULT_CONTRACT.md) gives its shape and files. Core finalization publishes the entries for core returns; never append a core entry directly.
- **Entry kind:** any `result_contract` key takes precedence over Context Hub validation, even if both keys occur. Otherwise only the exact `context_hub: "explorer-evidence/v1"` selects the kind below. Other objects and strings remain legacy, unchecked entries. The kind changes no registry or envelope.

### Context Hub Lite P1 evidence

This section covers only how root explorer evidence is accepted, stored and measured. Optional delivery to a planner follows [DISPATCH](./DISPATCH_CONTRACT.md#context-hub-lite-optional-planner-delivery). Acceptance proves no truth, authorizes no access or change, satisfies no child gate and grants no transition. Nested explorers and forwarded nested results never become selectable root evidence.

**Before the root explorer call** generate a fresh opaque safe token and a stable nonempty question ID. Retain the dispatch context. Request the [metadata block](../../agent_instructions/explorer.md#optional-root-context-hub-metadata) with `workflow_id`, `producer_role: explorer` and `dispatch: {token, question_id, origin: root, state}`. `state` is the nonempty dispatched state. The token need not be the runtime task ID. Never reconstruct a lost binding from the returned payload, task names or timestamps. No result-contract dispatch record is created.

The accepted object in `metadata.raw_context.agent_outputs` has these required fields. Unknown keys are ignored and never authoritative.

| Field | Shape |
|---|---|
| `context_hub` | Exactly `explorer-evidence/v1` |
| `record_id`, `workflow_id` | Safe segments `[A-Za-z0-9_-]{1,80}`. The record ID equals the dispatch token and is unique in the workflow. The workflow ID equals that of the enclosing state. |
| `producer_role`, `dispatch` | Role `explorer`; `token`, nonempty `question_id`, `origin: root`, nonempty `state` |
| `handoff_ref` | Exactly `.agents/orchestration/runtime/<workflow_id>-evidence/handoffs/<record_id>.md` |
| `handoff_sha256`, `head_commit` | Lowercase 64-hex SHA-256 of the original handoff bytes; lowercase 40- or 64-hex Git HEAD at acceptance |
| `cited_sources` | Array of unique `{path, sha256}`: a workspace-relative POSIX path of a regular file and its lowercase 64-hex digest; may be empty |
| `accepted_by` | `orchestrator` |
| `supersedes` | Array of earlier accepted record IDs with the same workflow, question ID and producer role; no self, duplicate or forward reference; initially empty |
| `producer_gaps` | Array of strings kept verbatim; may be empty |

A path may not be absolute or a URI. It may not contain a drive, a backslash, or an empty, `.` or `..` segment. It must resolve inside the root without symlink or reparse traversal. Persisted validation checks shape, identity and supersession, not source freshness.

**Intake:**

1. All four checks must hold:
   - (1) The required receipt is present and you verified it under the ordinary gate rules.
   - (2) There is exactly one well-formed metadata block.
   - (3) Every cited file is safe, inside the workspace, readable and regular.
   - (4) The block equals the tuple you retained for this very root call.

   You judge check 1 and the actual provenance of the call. A matching or forwarded result of another call proves nothing.
2. Prepare the received text. Retain the original serialized transport evidence byte for byte.
   - If the known transport value is exactly one JSON string, decode the outer string exactly once. Encode its value as strict UTF-8 without changing whitespace or newlines, and write it to a separate named intake file.
   - Plain received text stays byte-identical.
   - Objects, arrays, invalid JSON or encoding, nested or double encodings and unavailable originals have no reconstruction path; use the fallback.
   - Never decode recursively or infer the trusted source identity from the payload. A decoded value without standalone markers fails intake. Never rerun or retroactively accept a failed intake.
3. Run the read-only helper with your independently retained values:

   ```text
   python .agents/scripts/accept_context_handoff.py --root <workspace> --handoff <workspace-relative-file> --dispatch-json <inline-JSON>
   ```

   The JSON has exactly `workflow_id`, `producer_role: explorer` and `dispatch` with exactly `token`, `question_id`, `origin: root` and `state`. The helper decodes strict UTF-8 and rejects duplicate JSON keys and malformed, multiple or unbalanced blocks. It verifies checks 2 to 4 and the anchors. Exit 0 prints one object `{record, handoff_base64}` and writes nothing. That is a candidate, not acceptance: the helper cannot verify the receipt, the call provenance, truth or approval. Acceptance, anchor or supersession fields supplied by the producer cannot override it. Exit 1 is an intake failure, including a missing or unreadable handoff or an unavailable HEAD. Exit 2 is a malformed CLI or trusted tuple. Both print a diagnostic to stderr and no candidate.
4. Save the handoff. Recheck the destination's ancestors and resolution. Decode `handoff_base64` and write exactly those bytes to `record.handoff_ref`. Verify the stored SHA-256. Complete your manual judgments, set any valid supersession, validate the candidate state and only then publish it. Only the orchestrator writes the handoff and the state. An unsafe destination or a failed write, hash or validation keeps the prior state and publishes no dangling record.
5. On any rejection or failure keep the diagnostic, record one fallback measurement and continue with the mandatory references. Never redispatch, treat helper success as approval or create a Hub-induced BLOCKED transition.

Only a successful acceptance for the same question supersedes predecessors. After a failed redispatch the earlier accepted evidence stays eligible. Keep all originals.

**Withdrawal.** Withdraw an invalid Hub-only entry only when the validator reports that specific entry. Keep the refusal diagnostic. Replace the entry in `agent_outputs` with its original JSON text as a legacy string, append one fallback measurement, validate the repaired candidate and publish it. Then resume the refused operation without a second successful open. Do not scan proactively. Never repair entries that also have a `result_contract` key, and never hide unrelated errors. Unrelated corruption or an unavailable state write remains a genuine error. A selector may diagnose or skip an entry but never repairs it.

### Context-gap measurement

Append each line immediately, per dispatch, to `context-gaps.jsonl` in the evidence directory. No runtime state refers to this file. No guard, validator, transition, verdict or authorization reads it. A failed write affects only the completeness of the measurement.

- **Gap line:** `{dispatch: <planner dispatch label>, type: "a"|"b"|"c", quote: <verbatim string>}`.
  - `a`: a gap the child declared under its known gaps.
  - `b`: an orchestrator redispatch or clarification of the same assignment.
  - `c`: a reviewer or tester finding caused by evidence that existed but was not given to the child.
- Count a gap only when it is attributable to missing context. Ordinary uncertainty, new requirements and implementation defects are not gaps. Count each incident once, at its earliest documented evidence. Separate later incidents stay separate.
- **Fallback line:** `{dispatch: <affected dispatch label>, type: "fallback", quote: <exact diagnostic or missing-block observation>}`. `fallback_count` counts these lines and never enters the gap numerator. Add no runtime counter or separate fallback file.
- Assign planner dispatch labels to baseline and pilot alike, without a result-contract record, and classify both groups identically. Mark a historical classification as retrospective, not immediate.
- A missing, malformed, incomplete or unwritable log means unknown, never zero.

## Transition Evaluation

After a state completes:

1. Verify that the agent returned the required outputs.
2. Verify the `context_preflight` receipt or equivalent runtime gate evidence. An injected gate bootstrap is only a pointer. It never replaces the child's own resolution of the authoritative and deeper gates.
3. Validate the mutation boundary with the declared [baseline policy](./DISPATCH_CONTRACT.md#baseline-capture-policy). Compare with the pre-dispatch baseline when `baseline_required: true`. Otherwise check the no-write or isolation contract from tool evidence and the handoff, without a repository-wide Git status or diff just for this check.
4. Save the raw output, boundary evidence and normalized artifacts.
5. Evaluate the proposed event against the transition list.
6. Check the transition guard with verified state data.
7. Update `previous_state`, `current_state`, `active_agent`, `history` and `metadata.updated_at`. Take `approval.required` from the target state. Set the terminal `status` when entering `COMPLETED`, `DEFERRED` or `CANCELLED`.
8. Validate the updated state against its schema and state-model semantics before persisting it or dispatching the target state.
9. Stop at approval states until you have explicit user approval. Silence, tool approval, partial feedback or an agent recommendation is not user approval.

For a `result-contract/v1` result `check_result_contract.py` supplies evidence for steps 1 to 3: `schema` for step 1 and `dispatch_boundary` for steps 2 and 3. Its `transition` outcome is always `not_evaluated`, and exit 0 is never a transition permission. Steps 5 and 6 stay with you. See [`RESULT_CONTRACT.md`](./RESULT_CONTRACT.md).

### Knowledge provenance and approval

**Policy and identity**

- Core v6 pins policy and intent. Index-based v1 diagnostics have no v6 authority. V1 and excluded workflows get no knowledge state. There is no silent in-flight upgrade.
- The policy has exactly one mode: `auto` (the default), `disabled` or `opt_in`. Reject malformed or duplicate keys, unsupported fields, symlink or reparse paths, invalid ancestors and nonregular inputs. `disabled` skips the registry.
- Initialized mode and enablement survive drift. Removing a ready registry refuses. Adding a missing opt-in index does not enable a workflow. Require approved initialization, not a status, a shape or supplied snapshots.

**What stays pinned**

- Intent, policy, approval, the exact plan and cumulative scope, declarations and their digest, baseline and prospective registry maps and accuracy hashes are immutable. Pin the raw returned bytes.
- For the approved paths, the initial baseline must be current apart from verified controls. The pinned initial registry is required.
- A revision keeps the original baseline and policy, prior intents and prior results. Match the current approved files and declared `inputs` to the last accepted result. Its registry rows are the transition floor.
- Promote a rationale only with new explicit approval, and give the prior normalized SHA-256 digests in plan and bind. A revision never weakens a decision, removes a target or changes the registry destructively. Repeat these checks even if the topology skips PLAN_REVIEW.

**Controls and baseline**

- `--control-path` exempts only exact, verified, orchestrator-owned planning Markdown or canonical workflow state and evidence. It never exempts directories, production, verification, policy, index or domain docs. Pin the exact refs. An approved cumulative revision keeps earlier exclusions when it adds verified refs.
- Before mutation persist only the `baseline` returned by `python .agents/scripts/check_knowledge_targets.py baseline --contract v2 --root .`. It maps changed paths to SHA-256 and mode, or to null when absent. Executable modes are compared where supported.
- **Freshness** covers only the approved paths and, once declared, the PRE `inputs`: added, missing and changed files and modes. Outside these paths, a moved HEAD and staged, dirty, untracked, linked or submodule changes do not invalidate freshness. [Capture limitations](../../domain/harness/core-admission.md#known-pitfalls) and writer-authority checks still apply. An approved path that is hidden, unmerged, linked, inside a submodule or staged (verified controls excepted) refuses. A sparse checkout always refuses.
- **Write authority** judges the writer's whole delta: a host attempt by its integration receipt, a shared checkout by its whole tree since dispatch. A path outside the approval refuses. The integration CAS and its HEAD check stay.
- Ignored files and concurrent changes inside the approved scope still need independent boundary evidence. Block on doubt.

**Outcomes**

- Child-authored receipts, hashes or exclusions are never authority. Authoritative reconciliation at result, review and completion accepts only structured `passed`, `enabled_no_capture_required` or a legitimate `not_enabled`. Missing, malformed or unknown outcomes block even on exit 0. For a host attempt, `finalize-return` performs the result reconciliation; the exit of the [standalone CLI audit](#core-return-finalization) is not its acceptance condition.
- Every phase refuses unapproved paths in the delta it judges, undeclared documents, unexpected registry rows, a deleted registry and changed accuracy evidence. Only [unfinished approved knowledge](#knowledge-completeness) waits until completion.
- Index bytes that change while the rows stay the same refuse at once. The comparison covers the intent's transition registry, the previous result and the dispatch's own preflight, also for a failed return. The code depends on the comparison, and core reconciliation may wrap the finding in its own refusal. A return refused this way is not published and its boundary stays open.
- Preserve the checkpoint sequence and previous receipts. Never hide an unauthorized write by reverting it.
- Allow one index writer per workflow and verify ownership before and after. Reject concurrent changes. Partial rows must match the last accepted or the final approved mappings. This implies no cross-process locking and no detection of identical edits.
- Bind review readiness to the actual accepted event and cycle. At completion compare aggregate bytes, modes, absence, registry and accuracy identities. A changed intent or relevant snapshot needs a new review, never a substitute receipt.
- Inactive knowledge still pins the ordinary approved delta. Receipts alone authorize nothing. Independent test, review, advisor and approval guards remain.

### Verified context consumption

A resolver selection is evidence for one dispatch. It is not a capability registry, access grant or gate. Keep its raw JSON and hash with the other dispatch evidence. If an actual agent handoff includes a read report, keep the report's exact JSON and hash, then run:

```bash
python .agents/scripts/resolve_knowledge_context.py record --root . --contract v2 \
  --workflow-id <id> --role <role> --session-id <same-session> --dispatch-id <same-dispatch> \
  --selection <ref> --selection-sha256 <sha> --report <ref> --report-sha256 <sha>
```

- The report has exactly `contract: knowledge-read-report/v1`, `binding` (`workflow_id`, `role`, `session_id`, `dispatch_id`), `selection_sha256` and `reads` (the exact `path` and `sha256` of each actual read).
- `record` checks identity, membership and digests against the saved selection, then the current registry and doc hashes. It separates `reported_reads`, `reused_reads`, `unread_refs` and `reusable_reads`. The result is `agent_report_only`: it proves neither delivery nor reading. Never infer reads or capture from a selection, prompt delivery, successful gates or silence.
- A missing or malformed report or a failed selection is an optional gap. It justifies neither redispatch nor blocking. An invalid report or selection binding refuses (exit 2) and clears partial claims. Store only accepted receipts.
- If the report and its delivery binding pass but registry inspection fails, keep the observations with `registry_unchanged: null` and `registry_unavailable`, and reuse nothing. Stale, incomplete or unavailable requested freshness excludes the affected reads even when hashes match. `optional_action: defer_read_reuse` defers those reads; select fresh advisory refs only as needed.
- Jev shadow reduction keeps the independently verified baseline on service failure, abstention or staleness. Invalid anchors yield no action. Parent cancellation stops the caller. Advice never activates or authorizes a dispatch.

**Reuse.** A later selection may pass `--prior-receipt <ref> --prior-receipt-sha256 <sha>` only for the same verified native session and role. Recompute the exact scope, registry and selected doc hashes. Reuse only accepted current reads that match workflow, role, session, scope, registry and documents. Never pass a receipt across agents, to a new or resumed session without proven identity and retained context, with an unknown identity, after potentially lossy compaction or after a relevant source mutation. A changed scope, doc or registry, stale or unavailable freshness, a missing receipt or an unread ref requires a fresh selection. Reuse adds no persistent cache and no model call, and the resolver writes no evidence.

Mandatory context, the project gate, result and dispatch assurance and enforcement stay independent of this evidence. Report gaps and bounded overhead in workflow evidence without a new schema, state or cache. The explicit pilot uses this contract now. Default production activation requires installed proof and release acceptance.

## Approval Boundaries

- At approval states obtain user approval before implementation. Record the exact request, the known files, modules and artifacts, material migrations, dependencies, external effects or destructive actions, the approval status and the authorized writer scope. Writers verify current evidence without renewing covered approval.
- Outside an approved workflow every workspace mutation requires explicit user approval first.
- Route accepted in-scope findings to the remediation owner. An implementation expansion returns to review or approval. Expanded production or verification scope requires explicit remediation approval before mutation.
- Apply the implementer's risk-based documentation and comment policy to implementation and remediation. Before advancing require `documentation_updates`, `comment_coverage` (with a justification for `not_required`) and a passing `compile_validation`, from the implementer or from an explicitly delegated worker with an accepted compatible handoff. The implementer resolves worker validation gaps. Missing required context blocks. Avoid artificial comments.
- Approve the tester's artifact scope. Missing mandatory evidence blocks completion.

## Failure, Timeout, and Blocked Handling

- Missing required agent context: clarify or block as the workflow says. Never guess.
- A failed indexed MCP or specialized connector: use the documented fallback and record the limitation in metadata.
- Explorer timeout: the parent continues targeted exploration without a replacement for that task.
- An out-of-scope issue found by the implementer: preserve changes, record a blocker and return control to the orchestrator.
- Tester failures in PRE and TESTING follow the [failure routing](./TESTING_CONTRACT.md#handoff-pass-bar-and-failure-routing). Never guess a cause or mutate production code.
- Gather evidence before routing uncertain findings to remediation.
- Never enter `COMPLETED` with pending approvals, blocking findings, failed compile or build, failed, blocked or missing mandatory tester verification, unresolved mandatory artifacts, an incomplete documentation or comment assessment, or outstanding required updates.

## Stage Clock and Wall-Clock SLO

The testing SLO exposes stalls. It never drops obligations, weakens guards, creates transitions or replaces the effort-based `design_budget`. `execution.stage_clock` is optional in the schema. Maintain it while a tester stage is open:

| Field | Meaning |
|---|---|
| `state` | `PRE_IMPLEMENT_TESTING` or `TESTING` |
| `dispatched_at`, `returned_at` | Recorded before the tester spawn and when the child returns |
| `slo_minutes`, `slo_scope_reason` | Null means the default. Tester open records the default explicitly. Any other value is an approved increase: it must exceed the default and requires the reason. |
| `checked_at`, `elapsed_minutes` | Last `check_stage_clock.py` run; final elapsed time at the return |
| `status` | `within_slo`, `exceeded`, `unmonitored` or `unknown` |
| `escalations[]` | `{at, elapsed_minutes, slo_minutes, action, decided_by}` |

- Defaults are 30 minutes for `PRE_IMPLEMENT_TESTING`, partition integration included, and 20 minutes for `TESTING`. The clock resets on every re-entry.
- Only a materially larger approved verification scope or plan permits a larger `slo_minutes`, with `slo_scope_reason` citing the approval. Values below the default are invalid. The checker enforces `max(default, recorded)` and warns on lower values or a missing reason.
- Whenever control returns while the stage is open run `python .agents/scripts/check_stage_clock.py --root <workspace> --workflow-id <id> --json`.
- On `exceeded` append `{at, elapsed_minutes, slo_minutes, action: surfaced_to_user, decided_by: user}` and tell the user at the next interaction. Only the user decides to wait, abort or re-dispatch, never the clock.
- Use ISO-8601 timestamps with an explicit offset. Without `stage_clock` use the latest history timestamp that targets the current state. If there is none the status is `unknown`, which is neither pass nor fail.

## Stage Return and Dispatch-Loss Guard

Always derive the tester's return status from durable files, never from a live handle or poller. A resumed turn has no tracked task. An immediate `Nothing to wait for` proves neither completion nor failure. Bound every wait. `execution.dispatch_return` is optional in the schema. Maintain it while the stage is open:

| Field | Values |
|---|---|
| `cycle_token` | Nonempty string, fresh per stage open; kept when a replacement claim takes over the held attempt |
| `handle` | `tracked_task` or `resumed_turn` |
| `wait_started_at` | Recorded before the tester spawn |
| `status` | `waiting`, `handle_lost` or `dispatch_lost` |
| `checked_at`, `last_verdict` | Last checker run and its verdict: one of those below, `unknown` or `unmonitored` |
| `triage[]` | `{at, evidence, action, decided_by}` |

`python .agents/scripts/check_dispatch_return.py --root <workspace> --workflow-id <id> --json` computes the verdict, with `T` the current `cycle_token`:

| Verdict | Condition |
|---|---|
| `delivered` | A canonical report (`test-report.json`, or the fenced YAML of `pre-test-report.md`) carries `T`. The report wins over the sidecar. |
| `in_progress` | The sidecar `cycle-state.json` carries `T` and no report does. |
| `not_started` | Neither the sidecar nor a report carries `T`. |
| `stale_leftover` | The sidecar or a report carries a superseded token. This is readable history, never a reason to end the wait. |

Token equality supports only the checker verdict, never acceptance; a file time or similar content proves neither. Acceptance also requires the current boundary, claim, attempt and child evidence, so a replaced child cannot be accepted by reusing the token. The effective stage SLO is the only wait budget. Extend it only through `stage_clock.slo_minutes` and its reason rule.

1. **Open.** Before an ordinary PRE or TESTING spawn call `tester_stage` with `argv` starting `["open","--workflow-id","<id>"]` plus the assigned cases and requirements. It persists stage state, dispatch time, SLO and reason, a fresh token, handle and `wait_started_at`, without earlier `triage` or `escalations`. Default to a fresh `tracked_task`; use `--handle resumed_turn` only for declared session reuse. A held-claim replacement keeps the same tester cycle and does not open another one. After non-delivery or a genuine veto, normal arm may reuse a still-open cycle; a cycle already closed as delivered needs a new open. Before a redispatch open record the user's decision in `history` or `metadata`.
2. **Check.** Run the checker once, without blocking, whenever control returns while the stage is open and at least once per wait budget. `delivered` permits the ordinary report checks, not acceptance. Core v6 may instead replace a missing or bad return under the same-work rule; waiting is not a replacement prerequisite.
3. **Close.** Normally integrate the terminal snapshot and publish the report first. Then call `tester_stage` with `close` and the same workflow ID. It records `checked_at` and `last_verdict` and exits 0 when delivered, otherwise 3. On delivery it also records `returned_at`, `elapsed_minutes` and the final `status`. Repeating close for a delivered token keeps them.
4. **Lost handle.** If a wait returns immediately without a result after any dispatch, record `status: handle_lost` and monitor only with the checker. Never poll in-band, because the death of a process can hide a lost wait.
5. **Budget reached without delivery.** If the sidecar's `updated_at` is fresh within the checker threshold, extend exactly once, to the hard cap of twice the budget, and append `triage`. Otherwise probe the child channel once.
6. **Cap reached with a fresh sidecar.** Stop extending, append `triage` and notify the user. Core v6 still permits same-work replacement for a missing or bad return, without proof that the child stopped. Otherwise the user decides whether to continue, re-dispatch or abort. Never abort on time alone or declare a live dispatch lost.
7. **Stale or absent sidecar and a silent probe.** In core v6 a missing return permits [same-work replacement](./RUNTIME_RECOVERY_CORRECTION.md#shared-retirement) under a new dispatch ID in the same tester cycle. No terminal, non-delivery or BLOCKED transition is required. Otherwise retain the existing dispatch-loss route: record `status: dispatch_lost` and the actual environment/tooling blocker, use the phase's BLOCKED edge where its guards hold, and let the user decide the resume.
8. **Late reports.** Never apply a superseded report or transition on it. Callbacks of a replaced core attempt return `{"late": true}` and write nothing, including metadata or evidence. Other superseded reports may remain in metadata or report history.

Both checkers are read-only. In v6 procedures `tester_stage.py open|close|abandon` means the `tester_stage` host tool with those arguments in `argv` and without `--root`, never a CLI write. Missing host capability blocks v6. There is no manual fallback. `tester_stage.py` writes only `execution.stage_clock`, `execution.dispatch_return`, and `metadata.updated_at`. You alone decide and record `status: handle_lost | dispatch_lost`, `triage`, `escalations` and transitions.

**Close evidence.** A core v6 close needs a valid canonical phase report, the required PRE manifest, the current cycle, approved inputs and report evidence.

- A missing or stale report stays undelivered. Diagnose the expected artifact and token without claiming success. Core v6 permits same-work replacement in the same cycle. A wrong phase or inconsistent slot still refuses. Missing manifest evidence or identity mismatch grants no alias or acceptance bypass.
- A fresh close pins the digests of the report and its `delivery_dependencies` in `dispatch_return`. It keeps no copy, and the next cycle overwrites the slots. Finalization and transition must reproduce the pinned digests. A repair may restore the exact bytes under the same claim but never silently change a revision. Receipts already sealed without this pin stay valid. This rewrites no history and enables no profile.
- A held tester claim can be replaced after report close or handle loss. Replacement keeps its cycle token and unit, reopens delivery as `waiting`, clears the old verdict, delivered report, dependencies and that PRE unit's sealed result, and restarts the full stage budget. Prepare previews this without writing. Result-free tester retirement pins the canonical report digest; a later attempt must produce different valid report bytes, whether admitted by direct replacement or normal arm in the still-open cycle.
- A nested `stage_return.verdict` is only an observation. Only a successful close publication returns top-level `delivered=true`. An error with `runtime_updated=false` cannot exclude a lost acknowledgment. Inspect the persisted state and the publication diagnostics before any retry or advancement.

### Dispatch telemetry

`tester_stage.py close` appends one record per delivered tester attempt to `dispatch-metrics.jsonl` in the evidence directory. `tester_stage.py open` appends one `superseded_unclosed` record for an earlier attempt that was never closed. A record has the attempt identity (`workflow_id`, `phase`, `cycle`, `attempt`, `cycle_token`), `dispatched_at`, `returned_at`, `elapsed_minutes`, the declared intake size, `usage` and `interruptions`. Token usage comes only from your `--usage-json`; a value the runtime cannot supply is recorded as `null`, never `0`. Telemetry is measurement only. No guard, verdict, transition or exit code reads it, and a failed write changes none of them. `tester_stage.py summary` aggregates the records for a later user decision.

## Completion

A workflow is complete only when its terminal guard holds and the runtime state contains:

- the final outcome summary and relevant artifact references;
- compile/build, tester verification and review status when applicable;
- documentation updates and the risk-based comment assessment, including justified `not_required` entries;
- deferred issues or residual risks;
- final metadata and transition history.

Before `COMPLETED` write a concise Markdown report in the project's plan and report convention. Verify that its resolved path stays in the workspace and store the relative path in `artifacts.final_report`. Cite evidence per row or section. Mark each requirement `completed` only with full fulfillment and the required evidence, `not completed` if it failed or was deferred or omitted, and `open` if it is unresolved or awaits a decision.

After any production mutation completion requires a passing mandatory `test_report` and verification coverage.

A fresh `advisor-completion/v1` workflow also needs its [report projection, debt and atomic publication](./ADVISOR_RECONCILIATION.md#terminal-publication). Preserve raw non-pass diagnostics. That disposition concerns advisor items only and waives no tester, PRE, review, production-defect, approval, knowledge or settlement gate. Legacy completion keeps its original proof.

## Runtime Artifact Retention

Pruning is manual and opt-in. Suggest it only after termination. Never delete automatically.

- Keep the runtime JSON and referenced planning, slot and final artifacts (`pre_test_execution_plan`, `base_spec_test_manifest`, `pre_test_report`, `test_report`, final report). Keep runner evidence, logs and snapshots cited by the final `test_report`, final report or final review. Keep referenced dispatch and boundary records of the final cycle, and original handoffs named by a `handoff_ref`.
- Always keep `dispatch-metrics.jsonl` and `context-gaps.jsonl`, even unreferenced. Never list dispatch telemetry for pruning. Measurement after completion needs no state reference and grants no authority.
- Eligible, only within workflow evidence: superseded cycle intermediates (old selector logs, boundary audits, dispatch envelopes, report copies represented in the final report), handoffs that a failed Hub intake left unreferenced, and environment residue (`.venv`, caches).
- Check every `runtime/*.json` reference before applying. Never prune artifacts of a nonterminal workflow or files referenced by live state, final reports or another workflow.
- `python .agents/scripts/prune_runtime_artifacts.py` defaults to a fail-closed dry-run for terminal workflows only. Print its summary without creating a runtime file.

## Default v6 core lifecycle

Any actual main may continue a workflow from its canonical checkout. The ID locates state and grants no permission. Check the current phase, role, approval, evidence and scope at each operation. Standalone review and DIRECT are not core deliveries. Definition-6 standalone review permits inspection, saving user-decision evidence, operation lookup and host cancellation only; this grants no creation, bootstrap, dispatch or knowledge-write capability. There is no pilot fallback.

State writers share one short-lived OS publication lock and `expected_revision` checks, including a final check before replacement. The OS releases the lock when its owner dies. Legacy state-update and bootstrap `.lock` files are inert: do not create, inspect, remove or repair them. This does not change checkout-creation, host, snapshot or advisor-ledger locks.

### Host adapter contract

Only OMP implements the host adapter. It starts the host server at main `session_start` and derives main versus child from the native context; you perform no start step.

Before you change the adapter, the host server or the native hooks, read [Host adapter protocol](../../domain/harness/core-admission.md#host-adapter-protocol) in full. Operating a workflow does not need it.

- Never pass actor, host identity, process rows or user-interface decisions as inputs. `native-event` and `delegated-writer` are private methods, never public actions. Never put channel secrets in prompts, arguments, logs or workflow state.
- Children get no main-only tools, no shell access to the server or alternate bridge entrypoints, and no mutation imports. Importing a publisher or building an adapter with the right actor and revision grants no publication authority. Every v6 publisher needs the current authenticated host request.
- The capability protects one channel, not the identity of its launcher. An independent launcher can start its own server and submit as main. Shell, build hooks, MCP and direct file writes by the same user are not sandboxed. The cooperating guards do not authenticate where lifecycle evidence comes from.
- Never edit runtime JSON, or forge or reconstruct evidence, even from main.
- After channel loss inspect the durable outcomes. Do not reconnect and replay effects.
- Restart OMP to load changed guards before relying on native dispatch. Static, contract and fixture checks do not certify the installed OMP, independent cessation, or exhaustive filesystem or power-loss behavior.

### Main operations

- `create_workflow({workflow_name, advisor_mode?})` accepts the three delivery names and enforces [one running workflow per checkout](#inventory-classification-and-admission). Continue with [setup](#loading-a-workflow).
- `inspect(workflow_id)` returns the raw state SHA-256 as `revision`, plus phase, attempts, outstanding IDs, blockers and possible actions. It is read-only and not approval. If it cannot read a source it needs in a live workflow, it returns `degraded: true`, names the first fault in `blockers` and offers only `cancel`. An optional `remediation_hint` (`{action: "arm", debt_refs}`) advises one initial [debt remediation](./RUNTIME_RECOVERY_CORRECTION.md#integration-debt-and-remediation) of all open debt; it is not approval or an allowed action. Inspect again after a publication or refusal.
- `put_evidence({workflow_id,name_hint,content})` saves immutable canonical JSON and returns `{ref,sha256}`. For exact UTF-8 text use `content_text` with a `.md` or `.txt` hint. The hint is a simple filename, not a path. Keep actual user approval and ordinary decision evidence here, not host receipts. A pointer alone proves no guard.
- `submit(workflow_id, expected_revision, operation_id, action, payload)` publishes a validated request by CAS. The ID is `<workflow_id>:<unique-component>`; the component starts with a letter or digit and may then also contain `.`, `_` or `-`.
  - A retained request is compared by workflow, input revision, ID, action and public payload before freshness is checked. An identical replay returns the recorded outcome. Changed content conflicts. A fresh stale request fails.
  - A recorded refusal may change the revision without advancing business state.
- `operation(operation_id)` returns the original result and revision, not the latest state. **After a lost reply call it first.** `pending` needs reconciliation. `operation_not_found` does not prove that nothing ran. No lookup, replay or restart issues another launch.
- `tester_stage({argv})` opens, closes or abandons a tester stage with a fixed root. Check `exit_code` and `output`.

`python .agents/scripts/knowledge_runtime.py --root . --state <canonical-runtime-ref> --phase <phase>` only checks and proposes. Pass `--core-request <ref>` where required. Retain its exact output with `put_evidence` and publish with `submit`, never through the CLI. `ordinary-publish` takes `{candidate: pointer}`. `transition-publish` takes `{event,target,decision}`, plus `completion` at completion or for [missing knowledge](#knowledge-completeness).

The decision is an `orchestrator-transition-decision/v1` with `workflow_id`, `from_state`, `event`, `to_state`, `guard`, `rationale`, nonempty immutable `evidence`, and `approval_ref` for an explicit approval. Topology, return, tester delivery and candidate validity are checked. You evaluate the semantics. No exit code alone is approval.

| When | Required core operation |
|---|---|
| Before plan review | Run `scope-plan` with the implementation plan, one `--planned-path` per exact path and approved control refs as `--control-path`. Save its scope_check. Run `activation-plan` with `{scope_check: pointer}`, plus an explicit opt-in proposal or superseded rationale digests if they apply. Keep the successful plan receipt for user review. Put its pointer in `decision.plan_check` and in `decision.evidence` of the transition to PLAN_REVIEW. The later approval and bind use this exact receipt. A changed plan returns through ordinary planning and review. |
| After approval | Submit `ordinary-publish` with the actual approval, exact role scopes and plan pins (see approved plans). Capture the original aggregate v2 baseline. Run `activation-intent` with `{plan_check,baseline}` and retain the knowledge_intent. Submit `bind` with the same pointers plus the intent. Bind pins **knowledge intent only**. Revisions keep the original baseline and lineage. |
| Expanded remediation | In `REMEDIATION_APPROVAL` run scope-plan and activation-plan. Publish `approval.remediation_plan_check` through `ordinary-publish` **before presentation**. Publish the actual remediation approval separately, with matching knowledge and remediation refs and scopes. Use that exact receipt for intent and transition. A new entry clears the old presentation. |
| Before mutation | Run the ordinary dispatch preflight. Open the tester stage for an ordinary dispatch; keep the existing cycle for a held-claim replacement. Run `core-prepare` with `{dispatch,allowed_paths}`; an initial [debt remediation](./RUNTIME_RECOVERY_CORRECTION.md#integration-debt-and-remediation) adds `debt_refs` here and in `arm`. Retain baseline and preflight and put their pointers in the boundary. Without a held claim, submit `arm` with dispatch, allowed_paths, baseline, preflight and boundary. With one, go directly to replacement `claim`. |
| Before reviewer | Run `core-review-prepare` with the dispatch pointer. Retain readiness and a boundary containing its pointer. Without a held claim, submit `review-arm` with dispatch, readiness and boundary. With one, go directly to same-work replacement `claim`. |
| Dispatch | Submit `claim` with `{boundary,claim}` pointers. Normally prepare, arm and claim once. For a held claim with a missing or bad return, prepare the same work under a new dispatch ID and claim directly, without another arm. Only the fresh claimant issues one native main task, with the exact line `KNOWLEDGE_CORE_BOUNDARY <dispatch_id> <boundary_sha256>`. Then follow [attempt handling](#attempts-and-writer-routing). |
| After return | Normally reconcile the snapshot (integrate), publish the ordinary artifact slots, close the tester stage where applicable and submit [`finalize-return`](#core-return-finalization). A completed review also needs its [stored report](#review-report-persistence). |
| Completion | In CODE_REVIEW run `core-complete` and retain its receipt. If it exits 1, follow [Knowledge completeness](#knowledge-completeness). Otherwise check applicable advisor obligations. Publish COMPLETED with `transition-publish` and the completion pointer. Then validate the persisted state. |

**Approved plans.** The planner writes only its declared plan files under `.agents/plans/**` in the target checkout, without an attempt or linked writer root. Path escapes and runtime aliases refuse.

- `approval.approved_plan_artifacts: [{path, sha256}]` covers exactly the distinct declared implementation plan, spec, tasks and verification plan. Only a sole implementation plan may omit the list and use `plan_check`, whose path and digest must match. Correct missing coverage (`invalid_plan_artifacts`, `details.missing_paths`) or changed approved bytes before you proceed.
- The plan check pins the path and digest of every declared slot under one `.agents/plans/<package>/`. Publication refuses aliases, protected or non-planning paths, wrong slots, substitutions after review and a [different package under the bound approval](#direct-pre-revision).
- The host publishes just those approved bytes to the checked-out branch through a private Git index and an expected-old-OID ref update, without staging anything else. Before it updates refs it reserves the approval operation with its manifest, target, original base, publication OID, marker, index identity and proposed state. Identical content needs no additional commit. Verify the published baseline before dispatch.
- `operation` reports `pending` until the publication is confirmed. After a crash follow [pending publication](./RUNTIME_RECOVERY_CORRECTION.md#pending-publication); never set a new baseline. Cancellation reports the pending reservation without settling it or running Git.

### OMP scoped admission

An external writer is an `implementer`, `worker`, `tester` or `planner` item that main dispatches without a managed claim. Its inline task text carries exactly one declaration line naming the files it may write:

```text
TARGETS: src/refund.py, src/handlers/refund*.py
```

- The line starts with `TARGETS: ` (exact case, one space) and lists comma-separated entries. Each entry is trimmed; inner spaces belong to the name. Quotes, escapes, commas in names, empty entries and continuation lines are not allowed. LF and CRLF both work.
- Every line starting with `TARGETS` counts, so a repeated or malformed line refuses. A `taskFile` hides the line and refuses. No marker, role name or tool list is a declaration.
- Entries are checkout-relative with forward slashes only. Absolute or drive paths, backslashes, `.` or `..`, runtime paths, case aliases and a file already declared by an earlier item of the batch refuse.
- `tester` names test files, `implementer` and `worker` production files, and `planner` files under `.agents/plans/`. Each exact or expanded file gets its kind case-insensitively, plans first. A test file has a `test`, `tests`, `__tests__`, `spec` or `specs` path segment, `.test.` or `.spec.` in its name, or a name that starts with `test_` and does not end in `.md`. Every other file is production.
- One `*` is allowed, in the final path component only. It expands once at dispatch over existing files and must match at least one. A later file needs its exact path. `?` refuses. `[` and `]` are literal, so `src/app/[id]/page.tsx` names exactly that file.

The first spawn of a batch validates every item before any child starts. One bad item refuses the whole batch with its index, cause and a correction hint. Later spawns of that batch also fail. Correct the task text and dispatch a new batch.

Each admitted item is pinned to its actual started child, by native ID and session. Every edit or write rechecks the pinned targets, the role, the [checkout inventory](#read-only-runtime-exit-inventory) and the physical path, including a target that has since become a link into runtime. Each allowed `bash` call also rechecks admission. Failure, veto, any terminal status or a restart revokes the pin.

Writers get only declared edits, `bash` at their configured level, the two exceptions below and no nested delegation. Denial of the host bridge comes first, and `edit`/`write` stay pinned to the declared files. A tester that only executes tests still declares the test files it covers and needs level `full`.

**Bash level.** [`.omp/bash-policy.json`](../../../.omp/README.md#bash-rights-by-role) gives each role one level; that section has the shipped values, the fallback and the restart rule.

- `codegraph`: only the `bash` form of the query below.
- `inspect`: also one `git`, `cat`, `head`, `tail`, `ls`, `wc`, `grep`, `rg` or `pwd` command of plain or quoted words. `$`, backticks, `!` and backslashes need single quotes. Composition, redirection, braces and control characters refuse; for Git also quoted `;`, `&`, `|`, `<` and `>`. Only string `i`, a finite `timeout`, `pty: false`, `async: false`, a `cwd` inside the checkout and null fields are allowed.
- `inspect` refuses these options, also when quoted or abbreviated: Git `-C`, `--git-dir`, `--work-tree` and `--paginate` before the subcommand, `--help` directly after it, `--output`, `--ext-diff`, `--textconv`, and `-O`/`--open-files-in-pager` of `git grep`; for `git log` and `git show` also `--show-signature`, a `%G` placeholder in `--format`/`--pretty`, and `--remerge-diff` or `--diff-merges=remerge`, which run merge drivers; for `rg` `--pre`, `--hostname-bin`, `-z` and `--search-zip`. For Git and `rg` an unquoted `*` in a word that starts with `-` or `*` needs a preceding `--` that is certainly not the value of an option.
- `full`: ordinary `bash`. It is not confined to the declared files and under a valid policy also reaches the runtime state of any worktree. Git ignores those files and cannot restore them.
- `inspect`, a tester at `codegraph` and the fallback `full` refuse a command that names runtime state. A literal query by a planner, implementer or worker is exempt, because its text is no path.

A `code_reviewer` started by main has no pin. It keeps `pwd` and its older Git inspection check, which ignores the tool fields and the option list above, and under a valid policy gets `inspect` for everything else.

**CodeGraph query.** A live pinned `planner`, `implementer` or `worker` may call `mcp__codegraph_explore` directly, and no other MCP tool or `xd://` transport. Testers and the reviewer use the `bash` form. Each query, help included, rechecks admission like an edit; a workflow conflict therefore revokes the pin.

- Apart from help, both forms need a nonblank query. An optional `maxFiles` is a positive safe integer (at most 2^53 - 1).
- Direct: string `query`, optional string `i`, number `maxFiles` and string `projectPath`. The last two may be null. No other field.
- Through `bash`: the whole command is `mcp__codegraph_explore` with `-h` or `--help` alone, or with one query (positional or `--query VALUE`) plus optional `--maxFiles N` and `--projectPath DIR`, each once and separated by spaces. A value is a bare word of letters, digits and `_./:@,+-`, or is quoted. `$`, backticks, `!` and backslashes need single quotes. `N` is written in decimal digits without leading zeros. A value may not start with `@` or `-`, even when quoted or after leading whitespace. JSON flags, `=` forms, abbreviations, wrappers, composition, redirection, comments, globs, expansion and line breaks refuse. Beside `command` only string `i`, a finite `timeout`, `pty: false` and null fields are allowed; `inspect` adds its own fields. At `full` any other form is ordinary `bash`.
- An explicit `projectPath` is an existing absolute directory at or below the pinned checkout, without traversal, links, `.git` or runtime. Use the canonical checkout path. An ordinary case variant of it is accepted when it is the same unlinked directory; a different directory whose name differs only in case refuses. Short names, mapped or substituted drives and other aliases may refuse. The nearest `.codegraph/codegraph.db` from there up to the checkout root must be a safe regular file; an unsafe nearer one refuses. Without `projectPath` the root index is required and the call stays unchanged: the guard **assumes** that the session server defaults to this checkout and cannot enforce it. Help needs no index. In a fresh checkout ask main to initialize the index or supply results.
- The query grants no file authority. The server may refresh its ignored `.codegraph/` index as a side effect; writers below `full` get no sync command such as `codegraph sync`, and `edit`/`write` of an undeclared index file stays refused.

**Message to main.** A live pinned writer of any of the four roles may `write` string `content` to exactly `agent://Main`, with optional string `i` and nothing else. It needs the live pin but no admission recheck, so it still works after a workflow starts, until another call fails the recheck. An `edit`, any other device, a suffix or a second target refuses.

Each exception needs an eligible role with a live pin; a role or task text alone grants nothing. The host bridge is denied first. Existing direct `mcp__codegraph_explore` access stays, also under `write_intent: none`: nested workers and explorers, and explorers and `req_analyzer` agents started by main. Revocation ends the pin, not direct MCP or device routes that never needed one.

A running workflow in this checkout refuses the whole batch with `workflow conflict` if any external writer is not a planner. File warnings alone do not refuse the batch. During creation the same host suspends declared writes and both exceptions; once a workflow exists, non-planners fail their next admission check.

Exceptions:

- **Readers** need no line. `req_analyzer` and `explorer` may write only to `.analysis/**` and `.codegraph/**`, plus explicitly allocated nested explorer support under the nested contract. This support is not DIRECT production or runtime authority. Any other reader needs a verified installed read-only profile, rechecked at spawn. A role name is not evidence, a task-supplied tool list refuses and unknown capabilities fail closed.
- **v6 managed writers** with a `KNOWLEDGE_CORE_BOUNDARY` or `KNOWLEDGE_CORE_CORRECTION` line keep their claim's `allowed_paths`. A `TARGETS:` line never widens them and is not combined with them.
- **Planners** may write their declared targets under `.agents/plans/` in any phase, across multiple directories. Readers may join a planner-only writer batch.

Main declares nothing for its own effects. Its edits and commands outside runtime are allowed, with a warning beside a live workflow. Any main call that names workflow runtime state of any worktree refuses, inline code included, except the commands below. Main reaches the host only through the registered host tools.

#### Main checkpoint commands

Main `bash` may run exactly one of these read-only commands per call, from the attached checkout root. Every other call that names runtime state is refused whole. This list gives children and external writers nothing; a writer at [level `full`](#omp-scoped-admission) does not need it. The refusal of host-bridge access always comes first.

- `python .agents/scripts/knowledge_runtime.py --root . --state <canonical-ref> --phase <phase>` with:
  - `scope-plan`: `--implementation-plan`, one or more `--planned-path`, optional repeated `--control-path` and optional `--verification-revision`
  - `activation-plan`, `activation-intent`, `core-prepare`, `core-review-prepare`: one `--core-request`
  - `core-complete`: nothing more
  - `core-request-build`, `core-request-preflight`: `--core-request`, `--preflight-operation` and optional `--expected-state-sha256`. Both accept `transition-publish`, `ordinary-publish`, `activation-plan`, `activation-intent`, `core-prepare` and `core-review-prepare`.
- `python .agents/scripts/validate_runtime_state.py --state <canonical-ref>`
- `python .agents/scripts/validate_subagent_dispatch.py --root . --runtime <canonical-ref> --dispatch <evidence-ref>`
- `python .agents/scripts/check_knowledge_targets.py reconcile --contract v2 --root . --workflow-id <id> --phase result` with intent, dispatch baseline and `--dispatch-id`; optional paired previous-result ref and SHA
- `python .agents/scripts/build_test_execution_plan.py --root .` with values for `--plan`, `--source-change-ref`, `--testing-source-state`, `--runtime-state` and `--runtime-state-sha256`; optional `--verification-plan-ref`, `--impact-handoff` and `--trigger-evaluation`; never `--output`

Write flags in full, as separate words, with literal values. Simple quotes around a value are allowed. Wrappers, redirections, pipes, compounds, substitutions, comments, unknown or duplicate flags, aliased or absolute paths and evidence of another workflow refuse. The commands only print proposals or verdicts. This is a cooperative check of the literal command, not a sandbox.

### Attempts and writer routing

#### Attempt accounting and admission

A dispatch uses one attempt for one occurrence of one work.

- **Work.** `work_id = (workflow, role, phase, unit_id|default, generation)` is immutable and issued by approval. Each implementation unit and each PRE unit is one work. A phase without units has one default work per role and phase. `generation` increases only when a new approval declares genuinely new work for the same key with `new_generation: true`. A changed intent digest alone does not increase it.
- **Occurrence.** `occurrence_id = (work_id, ordinal)`. The ordinal increases monotonically per work. An occurrence has at most one effective head, that is, one current accepted result.
- **Spent attempts.** Count every claimed attempt, including one replaced as `not_delivered`. An evidenced synchronous veto (`not_started`) does not count and permits an unchanged retry without a changed prompt or `reason_ref`.
- **Ceilings warn.** `slot_attempts` defaults to five per work. `execution.max_review_cycles` defaults to three. Exceeding either does not refuse work or require another user decision.
- **No reset.** Rewording, a new occurrence, cycle, dispatch ID or intent, or missing metrics never resets spent attempts.

Admit an occurrence only when all of this holds:

1. The work has no effective head.
2. The nearest predecessor attempt, if any, is retired, or the same-work replacement claim retires it atomically.
3. The workflow has no pending Git effect requiring reconciliation.
4. No integration debt blocks the work.

Prepare and claim also check the retry predecessor. Claim rechecks slot, entry, approval, attempt identity and unused dispatch ID before any spawn. For [same-work replacement](./RUNTIME_RECOVERY_CORRECTION.md#shared-retirement), read-only prepare computes `prior` as if the held attempt had closed without delivery and refuses a different slot. Claim checks the same slot, phase, role, intent, unit, scope and tester cycle. A refused claim preserves the held claim, boundary and attempt; the host may record the refusal. If admission refuses, or the work already has an attempt, that is an [exception](#when-to-read-the-recovery-contract).

#### Ceiling warnings

Successful `arm`, `review-arm`, `claim` (replacement included) and `finalize-return` results include `warnings` only when a ceiling is exceeded. `inspect` puts the same warnings at top level for the held boundary, even before claim. Use the boundary's attempt and, for a reviewer, `boundary.cycle + 1`. Keep attempt before review:

- `Attempt 6 exceeds slot_attempts=5.`
- `Review cycle 4 exceeds max_review_cycles=3.`

Use the actual numbers. Omit `warnings` when neither ceiling is exceeded. Never write warnings into a boundary, claim, receipt or resolution.

A valid transition into a new TESTING cycle increases `testing.cycle` once, even above `testing.max_cycles`. Only that `transition-publish` result includes `Testing cycle 4 exceeds testing.max_cycles=3.` with the actual numbers when above the ceiling. Resume from BLOCKED neither increases the cycle nor repeats the warning. `inspect` does not report this transition warning. Ordinary updates cannot change either testing cycle field or `testing.source_state`. Only transitions write the source state, which decides where a failed test returns.

Exact replay and `operation` return the recorded result and warnings without another state write. Main relays each new warning verbatim to the user with the work it concerns, then continues without waiting for a reply. Do not repeat it when re-reading the same attempt or transition. Read the original operation after reply loss. A warning proves no execution, dispatch authority, test pass or review acceptance.

#### Claim and lifecycle evidence

- The claim evidence is `knowledge-core-dispatch-claim/v1` with `workflow_id`, the boundary pointer, `dispatch_id` and `intent_digest`. A committed claim records workflow, slot, dispatch, unique attempt, operation, boundary, phase, role, approval, allowed paths, baseline, host PID/start and any workspace. It is a reservation, not delivery. Exactly one native task and role must match it. The adapter consumes the fresh reservation once before spawn and privately publishes `admitted` or a synchronous `vetoed`; main never publishes either. A held claim can be replaced only by the same work. A replaced or wrong reservation cannot launch.
- Never transition over unresolved work. A missing or bad return permits [same-work replacement](./RUNTIME_RECOVERY_CORRECTION.md#shared-retirement), not reuse of the old dispatch or reservation.
- Only the matching native chain certifies a return: admitted, started and terminal, bound to the original workflow, attempt, call ID, index and role, with the actual child ID and session. Retain the SHA-256 of the child session path as evidence. A missing or substituted chain cannot certify a return. Match callbacks to the original attempt and claim, never the slot. Start, terminal and handback callbacks of a replaced attempt return `{"late": true}` without writing state, snapshot, markers or evidence files.
- A positive synchronous veto proves nonexecution only when it is bound to the same workflow, attempt, call ID, index and role. In the same CAS the host callback closes that attempt as `rejected/not_started`, records its boundary-history resolution and clears claim and boundary without charging an attempt. If the host dies after the veto file but before CAS, replacement claim or `non-delivery` closes it by the same exact-claim rule. A veto of another item never retires this attempt.
- Silence, a later external denial or an unconfirmed publication is uncertainty, never veto evidence.
- Core write and preliminary checks run before advisor discovery. Commit core admission once per independently permitted route. An unsafe advisor association is skipped; it neither vetoes nor replaces pending evidence. The inventory reloads current bytes after admission. A failed inventory save changes neither the native nor the core lifecycle.

#### Workspaces

- Each mutation attempt gets its own linked branch and absolute workspace. Name that root in the dispatch and start commands with `cd "<workspace>" &&`. Relative edit and write paths route there; absolute paths must resolve there.
- Check every target, its physical ancestry and Windows aliases, the active start, the phase, the role and the exact approval. The implementer writes production, the tester writes tests and the reviewer is read-only. Only allocated artifacts belong under the original runtime root. Refuse uncertain routing; never fall back to writes in the target checkout.
- Nested implementer → worker production needs a subset of the live parent's paths and gets a separate root. Its starting bytes, including absence, must match the parent on the reserved paths or `parent_path_dirty` blocks.
- When the worker completes, fails or aborts, scope and parent bytes are rechecked. Only verified changes go into the parent's files. The parent's branch does not advance and unrelated edits stay. An unresolved writer marker blocks ordinary settlement of the parent.
- Immutable lifecycle evidence binds a delegation to the exact native parent and child, stage, boundary, approved paths and baseline. Delegation observations reserve no worktree-wide writer and exclude no other session.

#### Two closures for launched work

For a missing or bad return, main need not wait for either closure below. Run `core-prepare` or `core-review-prepare` for the same work with a new dispatch ID, retain its boundary and claim record, then submit `claim` with `{boundary,claim}` directly. Without a held claim, use normal arm then claim.

Replacement uses one state CAS, one operation, one fresh reservation and `publication_seq + 1` to close the old attempt and claim the new one. The old resolution has outcome and delivery `not_delivered`, or `not_started` only when the exact claim's native chain is vetoed, with no return, acceptance or delivery receipt. An unintegrated attempt becomes `rejected` without importing its snapshot. An integrated attempt stays `integrated` with its Git receipt, OID and bytes. It creates no failure, debt, pending work, pass or unit closure. Real integrated failure and withdrawal of an accepted delivery still create debt.

The replacement starts at current HEAD with a fresh baseline and its own workspace. Under the lock remove only parent and delegated markers whose recorded identity matches the replaced attempt. Its own live markers do not block prepare or claim. Keep other markers and the old workspace. The old child may still run; inspect its workspace and `git diff`. Reconcile pending snapshot, plan or revert Git CAS first; never guess an outcome.

The existing closures remain available when no immediate replacement is wanted:

1. A native terminal **and** a reconciled delta. Non-workspace attempts record `no_delta`.
   - A writer's terminal freezes a commit, even without changes. Submit `reconcile-snapshot` with `{attempt_id,oid,expected_old_oid,decision:"integrate"|"reject"}` for that snapshot and base. No host exit is required.
   - The whole frozen diff is validated against current scope, role and path kinds. An unsafe or out-of-scope delta refuses as a whole. Only the checked OID is integrated, by CAS on the target ref. Later workspace edits cannot enter.
   - A moved ref, dirty or untracked target paths that intersect the allowed paths or the delta, or changed approved plan bytes require a recheck. Preserve unrelated staged, unstaged and untracked work. Target dirtiness follows normal Git conversion rules, so a clean CRLF checkout of an LF blob is not drift. Host-managed worktrees preserve exact bytes across CRLF settings and Git filters; never normalize approved hashes.
   - Drift or refusal leaves the work open. An explicit rejection retires it without delivery.
   - Integration retires the workspace but does not accept the return. While finalization is pending, it is waiting debt and blocks forward transition or completion. Same-work replacement or optional `non-delivery` closes that wait without new debt. A real integrated failure still opens debt, unless its return [settles it](./RUNTIME_RECOVERY_CORRECTION.md#integration-debt-and-remediation).
   - If the callback was lost, `inspect` shows the retained snapshot or an exact `recovery` payload. Follow [snapshot reconciliation](./RUNTIME_RECOVERY_CORRECTION.md#snapshot-reconciliation). After a crash behind the terminal CAS, collect the exact attempt's markers regardless of native lifecycle evidence; keep pin-recovery checks, live delegated-writer exclusion and foreign-marker/OID refusal. A reviewer releases its exact parent marker under the lock after retaining terminal evidence and before its `integrated/no_delta` CAS; after CAS finalize directly, and before CAS reconcile the retained terminal.
2. `non-delivery` with the exact `attempt_id` and `reason_ref` closes without a terminal or immediate replacement. It preserves workspace and evidence without importing an unintegrated delta. The next eligible attempt needs no extra permission for exceeding a ceiling. Late callbacks write nothing.

A spawn with a positive veto [bound to this attempt](#claim-and-lifecycle-evidence) is nonexecution, not a third closure for launched work.

An arm without a claim is not an attempt. Prepare fresh baseline/preflight or review readiness for the same work, then repeat `arm` or `review-arm`; one CAS replaces the unclaimed boundary without creating or charging an attempt. Use the same slot, phase, role, intent, unit, scope and tester-cycle comparison as claim. Different work, stale revision or a claimed boundary refuses without changing the old boundary. A debt remediation repeats exactly its `debt_refs`.

#### Checks before transitions and completion

- Validate persisted versions before dispatch. Every core phase needs an explicit canonical runtime ref and an exclusive core or native identity.
- Before entering preparation, or bypassing it at plan approval, the approved fenced preparation declaration is checked. `codebase_prepared` checks the current manifest's plan identity, target accounting, scoped entries and executed compile projection. You still judge cleanup-only dispositions under the ordinary guard.
- Tester open pins the canonical execution plan. Arm, claim, resolution and the stage exit verify it. The PRE report uses the [restricted grammar](./TESTING_CONTRACT.md#restricted-pre-report-grammar).
- Before CODE_REVIEW check final report refs, selected IDs, passes and evidence paths. The ordinary guards own semantic adequacy.
- Review preparation refuses when approved files or declared `inputs` differ from the accepted TESTING snapshot. It changes no state and reruns nothing. Restore that snapshot, or use an approved [successor correction](./RUNTIME_RECOVERY_CORRECTION.md#successor-correction) to TESTING when eligible; otherwise `cancel`.
- Record an explicit approval in `approval.design_approval_ref` or `approval.remediation_approval_ref`, independently of the knowledge intent approval. A resume requires `execution.blocker.resume_target`.
- With the advisor checkpoint, `check` must acknowledge the completed review before the transition. Material concerns go through findings and remediation, not completion. Advisor-only remediation requires the exact `decision.advisor_check` and `advisor_concern_ids`. Debt uses only its completion decision.
- Completion requires, among results still in effect, PRE before final TESTING before the accepted review. It also requires approval, settled advisor obligations, idle markers and no outstanding work, debt, stop or publication hold. The delivered report of the last effective test pass must have exactly its received bytes and cycle; the host reads it again immediately before the CAS. PRE cannot substitute for final evidence. There is no authority step after the terminal state.

#### Evidence is judged once

A return, its evidence and its native chain are judged when the return is received or the attempt closes. Later operations compute current work, spent attempts, debt and scope from the facts recorded then. They verify the digest of each record they read, but do not prove closed work again. No command certifies a terminal record.

- **Accepted limit.** A later change to intermediate evidence that no action reads goes unnoticed. An action that needs missing or changed evidence refuses; see [Damaged data](./RUNTIME_RECOVERY_CORRECTION.md#damaged-data).
- **Still checked live.** Every core operation checks the current approved package, scope, policy, intent and approval. The rules for open attempts, freshness, review and completion above and below also stay.
- A result supplied by a caller is not authority. Use no mtime, stat or unchecked digest shortcut.

An abnormal or old record follows [Historical disposition](./RUNTIME_RECOVERY_CORRECTION.md#historical-disposition).

### Ordered PRE units

These rules apply when the approved verification plan declares PRE units, even just one. A plan without a declaration runs one default PRE unit and needs none of the unit records below. PRE units use role `tester` in `PRE_IMPLEMENT_TESTING`. TESTING stays a single unit.

**Declaration**

- The plan pins an ordered list. Each unit has `unit_id` (it also identifies the work), vector or check IDs, a selector, `inputs` (optional: files, directories and globs it reads, shared helpers included; only `*` and `?` are wildcards, `[` and `]` are literal), `test_write_scope` (exact paths, may be empty) and `required` or `optional`. Approval publication refuses a vector that is in more than one unit.
- The planner reuses existing tests by selector and adds tests only for new behavior or named edge cases. Keep a unit to about 8 vectors or 3 files.

**Dispatch**

- Dispatch only the first unit in order that has neither an effective fresh result nor `skipped`.
- Name exactly the unit's `test_write_scope`; `[]` permits no write. A declaration outside the approved tester scope refuses whole. It is never reduced to its approved part.
- The boundary carries `pre_unit`: the declaration and its digest, the occurrence, and the pre-arm observations of the ordered prefix through the selected unit. An observation is the prior result or skip pointer and the unit's current fingerprint. Claim makes the observations again.

**Result and freshness**

- The result records the baseline observed at run time: the checkout OID and the fingerprint of `test_write_scope` plus `inputs`, both after the unit's own integrated delta. That delta never makes the result stale.
- The result is fresh while that fingerprint matches; the OID is provenance only. Changes outside `test_write_scope` and `inputs` do not invalidate it. Missing or empty `inputs` adds nothing. For a regular file the fingerprint covers its bytes and executable bit, not its full mode.
- A link counts as itself and is never read through. A submodule is entered only when a pattern names it.
- Tester close seals the first observation as `knowledge-pre-unit-observation/v1`. It becomes a head only when the accepted delivery pins it.

**Aggregate**

- The aggregate holds the vector IDs of all required units plus the selected optional units, each vector exactly once with a fresh result. `baseline_ready` depends only on this aggregate.
- A zero-obligation PRE still needs one tester attempt with an empty report and manifest. An empty aggregate is not a delivery by itself.
- `baseline_ready` checks the complete aggregate against the ordered declaration of the closing boundary. Its history entry keeps only the skip decisions; later reads take the declaration and `inputs` from that boundary. A named ledger without these records proves no result.

More than one declared unit, a stale, skipped or failed unit, and a changed declaration also follow [Multi-unit PRE](./RUNTIME_RECOVERY_CORRECTION.md#multi-unit-pre).

### Content controls and explicitly approved revisions

- New planning controls use `kind: worktree_plan`, `entry: {sha256, mode}`, `index_entry: null`. They are eligible nonignored regular Markdown files and may be untracked, staged, partially staged or committed. The checks for exact slot, spelling and case, symlink, location and protected path remain.
- Among approved paths only declared or verified pinned controls may be staged; any other refuses and is named. Without workflow context there is no staged exemption. Verified content-stable controls are normalized across index membership only. A byte or mode change always counts. Preserve the original metadata of `tracked_plan` and `worktree_plan` controls. Ignored-runtime controls keep their existing exception.
- Plan checks use `knowledge-plan-check/v2` and ordinary scope checks only. A nonignored plan requires a relative history link to its planning folder. An ignored plan, as reported by `git check-ignore`, requires the whole workflow-ID token.
- A retained planner window blocks work. It grants no registration, snapshot, recovery or publication authority.
- `scope-plan` and `activation-plan` treat the implementation plan, spec, tasks and verification plan, case aliases included, as read-only even if they are omitted from the controls. A reference adds neither scope nor a baseline exemption.
- A failed, draft or malformed plan receipt refuses at PLAN_REVIEW, remediation and bind, before any of its fields is used. A successful receipt is still recomputed exactly. An arm mismatch lists the differing top-level keys in sorted order, missing and extra keys included, never values. A revision refusal lists the offending paths in sorted order, or says that path detail is unavailable when no verifiable per-path evidence exists.

#### Knowledge completeness

Only `core-complete` judges whether the approved knowledge is finished. Unfinished documents or registry rows block no earlier dispatch, result, unit, transition or review.

- **Owed.** A target document is owed when a source that really changed maps to its capability, or when a registry operation is declared for that capability. It must be in the aggregate delta, nonempty and linked to its plan history. Every declared registry operation is owed too. A planned source that did not change owes nothing.
- **Not needed.** Only a `no_knowledge_rationale` in the approved plan, for the exact capability and path, says so ([format](./PLANNING_CONTRACT.md#knowledge-v2-capture-and-prospective-planning)). A chat answer or a child's statement is no exception. Another decision needs a plan revision and approval, and an approved target never becomes a rationale.
- **Missing.** `core-complete` exits 1 with `phase: complete`, `outcome: failed` and one finding per gap: `code`, `capability`, `path` and `detail`. A refusal without these fields is not a receipt. Main then:
  1. removes only the top-level `operation_outcome` and `diagnostics` and saves the remaining JSON with `put_evidence`;
  2. writes the decision for `findings_found` to REMEDIATION. Its `rationale` names the missing files. Its `evidence` contains the receipt pointer and the pointer of the final review resolution;
  3. submits `transition-publish` with the receipt pointer as `completion`. The host recomputes the receipt. After a refusal, inspect, run `core-complete` again and submit current evidence under a new operation ID;
  4. dispatches the implementer under [Missing-knowledge repair](./RUNTIME_RECOVERY_CORRECTION.md#missing-knowledge-repair).

Examples, for a change of `src/payment/refund/a.py` with the approved target `.agents/domain/payment/refund.md`:

- **Complete.** The document was updated and links the plan. `core-complete` returns `passed`. Publish `review_accepted` to COMPLETED with that receipt.
- **Missing.** The document was not touched. `core-complete` exits 1 with `target_doc_pending`, `payment.refund` and the document path. The implementer writes that document only. TESTING and a new review follow, then `core-complete` runs again.

#### Direct PRE revision

**One approval covers one package:** the same slots, paths and bytes of all declared planning artifacts, normally four, with or without a trace. Any later edit needs a new approval, also a status change in `tasks`. Once a bind under another approval replaced an approval, never use the old one again, even for the identical package: get a new approval. Record progress, blockers and evidence outside the package. The only exception is `plan_revision_ready`: it may change the bytes of the implementation plan and nothing else.

**The orchestrator classifies the edit** against what the user approved:

| Edit | Decision |
|---|---|
| The package is right and only a command or another detail of the execution plan is wrong | Correct the execution plan within the approved scope. The package does not change. |
| The implementation plan gives a wrong runtime instruction. Behavior, logic, requirements, scope, expected results, contracts and write authority stay the same. | Decide yourself, if the route below admits the edit and it needs no preparation or reconciliation. |
| A changed formula or other logic, fewer or weaker checks, wider write authority, an edit that the route does not admit, or any doubt | Ask the user. Then use plan review and a new approval. |

Record the reason in the decision. In the final report list each revision that you decided yourself, with its reason. The host checks the route and the bytes, not your judgment.

**Standalone review.** `wf_code_review` goes from `REMEDIATION_PLANNING` to `REMEDIATION` instead of PRE. Decide yourself only while the remediation approval is still valid and the workflow has just entered planning from PRE through `spec_or_scope_change_required`, never from `REVIEW_TRIAGE` or after `changes_requested`. Only old resumed records reach PRE there; new reviews never do. The machine checks only that the edge exists; it does not verify the decision, and the bind rules below do not apply.

**Delivery workflows** return to PRE. A PRE revision is an exception, so read the recovery contract first. Before `activation-intent` and `bind` with the same approval and the revised implementation-plan bytes, supply `revision_decision`: a pointer to an immutable ordinary `plan_revision_ready` decision. The decision records the exact current history `entry_sequence`, the prior approval_ref, the authoritative guard, the rationale, and evidence pointers to the prior intent, the new plan check, the latest resolved PRE scope-change boundary and the preceding ordinary PRE revision decision.

- Bind verifies the latest resolved PRE return, its `spec_or_scope_change_required` event and the current route. Only the content digest of the same implementation plan may change. The planning graph, the paths of each role, control content and mode, and policy stay unchanged. A changed or superseded knowledge declaration or required preparation refuses. Content-stable index membership is not identity. A verification-plan revision cannot use this route.
- Bind replaces the implementation plan's `sha256` in `approval.approved_plan_artifacts` in the same reservation and CAS as the intent. The old manifest must still equal the previously checked package; path, other entries, approval and scope stay. `ordinary-publish` never substitutes a digest and refuses a different package under the bound approval before any Git effect. Only an absent field with a sole implementation plan falls back. Null or a missing or changed sibling refuses.
- The later `transition-publish` must use the exact decision pinned by the bind, which it consumes. A later explicit approval starts a new package.

#### Verification-plan revision

Only the exact `artifacts.verification_plan` qualifies. This is not a general permission for tester writes. Never edit the file first.

1. Run the read-only `activation-plan` phase with `verification_revision: EvidencePointer`. The `knowledge-verification-revision/v1` record has `contract`, `workflow_id`, `prior_intent`, `prior_plan_check`, `path`, `original` (pointer to the original approved snapshot), `proposed` (pointer to the immutable proposed bytes), `mode`, `diff_digest`, `approval`, `before_projection` and `after_projection`. With `approval: null` it returns `verification_revision_approval_required` with the full deterministic unified diff, SHA-256 and mode before and after, and the added, removed and changed VP IDs. That is not a successful receipt and exempts nothing.
2. Show the user that exact diff and obtain separate consent. The approval is `knowledge-verification-revision-approval/v1` with `confirmed: true`, an actual `user-approval:` reference, and `proposal` equal to the exact record without its approval pointer.
3. Pass its ref to `scope-plan --verification-revision <ref>` and its pointer to `activation-plan`. The successful receipt carries that exact approved diff and evidence. Ordinary PLAN_REVIEW and a new plan approval still follow. Bind rechecks the presented bytes and mode. Only this validated delta is exempt; cumulative scope, unrelated deltas and other verification paths stay protected.

- **Projections.** `before_projection` and `after_projection` are pointers to normalized JSON with `source: {path, sha256}` and `verification_plan: {cases: [...], verification_mapping: [...]}`. Include every case and mapping field. For versioned verification owners both must match the complete declared case rows and PRE mapping, expectation fields included, from the exact before and after bytes; a source hash alone is not enough. Unversioned packages keep their existing projection rules. Duplicate or missing IDs refuse. The producer (orchestrator or planner) is responsible for faithfulness to the Markdown. The guard compares the exact authoritative verification-plan path and the source SHA-256 with the original and the proposed bytes. It checks only this binding, not the meaning.
- **Identity.** Every new successful plan receipt carries `verification_revision_identity`: the original pointer, retained snapshot and mode. A revision needs that identity in the prior plan check; the edited file never proves the original.
- **Protected cases.** A VP case is protected once a finalized tester return delivered a report that shows it passing, even in a failed report. A later failure or withdrawal does not erase that. The receipt keeps these passes, for PRE with their manifest mappings, many-to-many links included. Failed or expected-red PRE, skipped or not executed cases, unresolved returns and baseline-ready labels do not qualify. A missing, duplicate or unresolvable mapping refuses the revision. Protection is not a current pass.
- Never remove a protected ID or change its case, requirement or mapping projection, even to strengthen it. Add a case instead. Ignore only presentation, whitespace and mapping-key order. Never guess semantics or rely on an incomplete field blacklist.

#### Versioned planning trace

In a versioned planning package each authoritative artifact has one fenced JSON object with `planning_trace_version: 1`:

| Artifact | Object |
|---|---|
| Spec | `requirements`: REQ ID, disposition |
| Implementation plan | `change_map`: CHG ID, action, `requirement_refs`, exact writable `paths` (empty for inspect) |
| Tasks | `tasks`: TASK ID, `state`, `role`, exact writable `paths`, `change_refs`, `verification_refs`, `pre_obligation_refs`; give an explicit empty list when one does not apply |
| Verification plan | `verification_plan.cases`: VP ID, mandatory, `requirement_refs`; and exact `verification_mapping`: stable PRE-O ID, `requirement_or_case_ids`, `expected_result` |

These are declarations of the owners, not another trace matrix to edit.

- **Ownership.** IMPLEMENTATION and REMEDIATION tasks own each CHG once. PREPARE_CODEBASE may reference the same change only within its paths. PRE tester tasks own PRE obligations; TESTING tasks own VP cases. Every change, PRE obligation and declared VP case needs an accountable task. Every checked delivery path needs one too, except an explicitly approved verification revision control.
- **Preparation targets** resolve to actual PREPARE_CODEBASE task owners, exact paths and approved obligation IDs. Every preparation task path is covered.
- **Execution units** match exact task, change and path ownership and cover all implementation tasks. Mutation units must be required. The phase's task paths, and the existing unit and scope guards, bound each dispatch.
- **Coverage.** Every requirement needs mandatory verification, and mandatory VP coverage means POST coverage. PRE mappings cover the changed requirements, or an explicit approved zero-obligation rationale applies. `change_required` needs a mutation trace. `regression_only`, `unchanged` and `verification_only` cannot authorize mutation.
- **Checks.** Bind checks the workflow topology, checked paths, protected inputs and role-specific approved scope. Tester open, prepare, claim and close rederive the exact PRE obligation IDs, references and expected results, or the mandatory POST case selection, against the approved verification identity. Validation of the actual result stays authoritative. The optional planning-artifact CLI uses the same trace checker.
- **Draft execution plan.** The builder binds projected case fields and the PRE mapping to the versioned declaration. It cannot exclude a mandatory VP on impact or trigger grounds, fabricate evidence or make a draft dispatchable.
- **Refusals.** Unknown or duplicate IDs, partial versioned packages and unresolved PRE mapping references refuse.
- **Provenance.** `activation-plan` derives a graph digest and the exact four source pointers. They authorize nothing. Review and bind rederive them. Bind retains the original bytes. Each core operation compares the current package and its normalized graph with the bound ones.
- **Changes.** Packages without the marker stay valid, but a reapproval cannot silently remove an approved trace. A same-approval revision can neither introduce a trace nor change the normalized graph; [Direct PRE revision](#direct-pre-revision) gives its other limits.
- A consistent structure proves no semantic correctness and grants no stage or path authority. The unit, approval, actual-delta and result guards remain mandatory.

### Mandatory and optional dependencies

**Required** means the operation fails closed when the dependency is not proved. **Optional** means the enrichment may be omitted with a recorded gap. That gap never satisfies required evidence. Capture policy and registry state are not interchangeable with optional context retrieval. An unavailable optional document never makes a required business fact optional: get the fact from its authoritative source or clarify it.

**When policy and registry are read**

- Bootstrap requires the project policy and the actual initial registry status and digest. `disabled` skips the registry. A malformed policy or index, changed pins and unsupported profiles refuse.
- Initialized bootstrap, scope-plan and core context verify the pinned policy bytes, version, adoption and profile, not the live registry. Scope-plan also verifies canonical state, exact scope and controls.
- Plan publication rechecks scope, plan, the applicable live policy and registry, normalized declarations and, on revision, the prior intent and result. It also validates `not_enabled` and `enabled_no_capture_required`. Never silently change the mode.
- Read the actual registry when knowledge is enabled, not when it is disabled. An inactive opt-in registry that appears still conflicts.
- Bound v6 reconciliation uses the validated immutable intent and policy, not the live policy. It reports `policy_drift: null`, which means unassessed, not false. Standalone reconcile, bootstrap, prospective plan and intent binding keep their own policy inspections. Arm, claim, review, result, completion and recovery verify the retained digest first. They accept a retained boolean drift against a fresh null only if all other fields match. Baseline, scope and approval comparisons stay mandatory.

**What each step needs**

- Bind requires the approved plan, scope, baseline, registry transition and declarations. Intent-pinned operations verify immutable intent, scope, controls, role and stage, approval, baseline and profile even when knowledge is disabled.
- Preflight and claim compare the delta of the approved paths, coverage, registry transition, accuracy pins, plan and baseline. Keep the refusals `actual_path_unapproved`, `actual_capability_uncovered` and `accuracy_doc_changed`.
- Result also checks the dispatch baseline, the writer's whole delta and the previous accepted result. Never synthesize a verdict or receipt.
- Review and completion require the accepted result, the matching actual aggregate snapshot and unchanged accuracy evidence. An undeclared registry change or a mismatched result or snapshot blocks. Completion also requires accepted review readiness and [complete knowledge](#knowledge-completeness).
- An approved rationale, legacy or no-capture, never erases a prior obligation or bypasses scope or approval. No-capture alone does not make registry, accuracy or review snapshot checks unnecessary.

**`registry_conflict` / `successor_reapproval`.** An initial registry mismatch retains this result. Preserve the original workflow, policy, plan, approval and candidate evidence. Hold binding and approval publication. Explain the expected versus the observed registry. Only explicit user approval permits a linked-worktree successor with a fresh bootstrap, plan check and approval. Never repin, fake a binding or create a successor automatically. Malformed, unsafe or unverified evidence gets its own refusal.

**Optional degradation**

- A failed optional selector or read report permits a mandatory-only handoff only if the required facts are independently proved. Omit unsupported references, explore the required sources or clarify. Show the gap in existing evidence, never as a completed capture or verified read.
- Scoped audit and freshness use bounded Git evidence. Refresh affected references after a source or doc change or on incomplete evidence. There is no automatic backfill, admission or proof of correctness.
- If a compatible verified snapshot cannot be proved, omit the optional data. A required registry cannot use the optional fallback.
- Quick-update Jev needs explicit opt-in, a verified frozen baseline and payload, and the mandatory guards first. Unavailable, abstaining or stale advice leaves the deterministic baseline while the parent is active. Its shadow-only and no-call conditions stay.
- Never change policy or config outside approved scope.

### Canonical state-model parsing

`wf_*/state-model.md` controls the topology. Validators and live transition selection read it through `workflow_definition.py`. Noncanonical rows grant no roles or edges, and duplicate matches refuse. Do not generate a topology, new persistence, a cache or a definition bump. When changing a reader keep the static section, graph and guard checks, the live unique-edge, semantic, safe-read and CAS checks, and the schema, terminal and version checks. Keep the core stage and ownership maps and the non-Python consumers until semantic and reader parity is proven.

## Default v6 core recovery

<a id="f03-signed-and-local-cooperative-owner-recovery"></a>

**F03 release evidence is historical.** Its operator procedures and certification claims do not apply to new workflows. Do not provision recovery credentials or operate on old records. Use the workflow ID and the original attempt.

- Preserve exact lifecycle, snapshots, decisions, approval, blocker and completion evidence. Missing or bad returns use [same-work replacement](./RUNTIME_RECOVERY_CORRECTION.md#shared-retirement) or `non-delivery` without a terminal. A veto closes itself; repeat an unclaimed arm only for the same work. An open attempt with a terminal needs `reconcile-snapshot` before finalization; an already `integrated/no_delta` reviewer finalizes directly. Otherwise use user-consented `cancel`.
- A missing event, timeout or absent marker is neither a terminal nor proof of nonexecution. Main must inspect the old child's workspace and `git diff`; it may still be writing.
- On a legal BLOCKED edge, the decision's `recovery_resolution` must cite the latest exact `not_started` or `not_delivered` resolution, with the original resume target and evidence. This includes review and creates no new resume edge.
- Keep retry accounting. Recovery implies neither success nor transition permission.

## Request diagnostics and publication safety

Definition-6 unprofiled core reads and writes `knowledge-plan-check/v2`. Refuse unknown explicit profiles and mixed v2/v3 receipts. There is no silent migration. Do not change other contract IDs or the topology.

**Preflight.** `--phase core-request-preflight --preflight-operation <operation> --core-request <ref>` runs the validators without CAS for the [listed operations](#main-checkpoint-commands). It reports operation, field path, expected shape and a recovery hint.

**Build.** `--phase core-request-build` constructs the same six requests read-only from `{ "fields": {...}, "evidence_refs": {"field": "explicit workflow evidence path"} }`. It hashes the named evidence and never chooses it.

- For a transition put `event` and `target` in `fields`. Put your explicit `rationale`, `evidence` and any applicable `approval_ref` or ordinary fields in `decision_fields`. Identity and guard come from the model. Misplaced fields refuse.
- Never generate approval or guard evidence. `decision_draft` is not a receipt. Persist its exact bytes as ordinary evidence, pass the pointer as `decision`, run preflight and publish under CAS.

Neither command publishes, authorizes a dispatch, transition or approval, or accepts a stale state SHA. Validation runs again at execution. A failed preview grants nothing. Never cache mutable evidence digests or approval checks.

These checks stay independent of each other:

- A nested plan receipt is revalidated as its own required request.
- Transition and ordinary publication check the shape before the lock, and the publisher validates independently again.
- Prepare checks stage, role, Git safety, intent and history.
- `activation-plan` and `activation-intent` validate the request shape once per direct or preflight request, before the semantic checks.

**On a refusal** follow `operation_outcome.action` and `retry_safe`, not the legacy `retryable` hint. The outcome is additive. A CLI failure keeps both `findings` and `operation_outcome`; the outcome never replaces findings, schema, exit codes or authority. A missing outcome is no permission to retry. Consequence and recovery disposition are independent.

- `retry_safe` defaults to false. While it is false, or the outcome is missing or ambiguous, hold. Never automatically replay, redispatch, edit a persisted SHA or JSON, or restart on diagnostics alone.
- Resolve the named evidence or request prerequisite. Unknown failures count as required. Hold unchanged failures.
- `diagnostics` describe the observed and expected field or state, the next investigation and the retry type. Tester open and close expose validation diagnostics. Delivery diagnostics name the canonical slot and token, the missing or mismatched report or manifest, and the recovery in the same cycle. Diagnostics are not persisted evidence, a retry grant or a recovery command. Missing never means success. Read-only planning refusals guide a correction, not an edit of approved inputs.

**State conflict or damaged evidence.** A mismatch of the mutable state digest at read, lock or replacement is a state conflict, never a reason to repin. A conflict on the read side stays typed and compatible with `CheckError` handlers. An unsafe or missing state, or a failed immutable pointer, refuses: preserve the exact bytes and diagnose the dependency. An attempted or observed SHA identifies neither an operation nor permission to replay. Only the locked state replacement commits state. It does not commit external execution, artifact creation, directory sync or cleanup.

**What a reported SHA means.** A successful transition, ordinary or activation publication reports the SHA-256 of the committed candidate, not of a later read. The digest of a stored evidence artifact identifies only that artifact. An observed SHA-256 or byte change describes only the runtime JSON. It shows neither a workspace delta nor that a native process stopped.

**Retry limit.** At most two automatic CAS retries are allowed after the first attempt per logical operation, across helpers, invocations and sessions. The attempts cannot be proved durably, so there is no automatic credit even for an equivalent preimage. Durable accounting needs its own review before any automatic retry is introduced. A new call, ID or tool resets nothing.

- Transition and ordinary publication attempt once. After a proven refusal before the commit, reread only to classify it, then hold:

  | Classification | Meaning |
  |---|---|
  | `no_progress_or_unobserved_change` | The digest is unchanged, repeated or was not observed. |
  | `operation_preimage_changed` | A relevant change happened. |
  | `durable_retry_budget_unverified` | The preimage is equivalent but there is no durable budget. Only the transition comparison may ignore its own regenerated timestamp. |
  | `original_preimage_unavailable` | The first CLI check was already stale. |

- `retry_budget_verified: false`, `retry_safe: false` and `action: hold_and_reconcile` forbid an automatic retry or reset. They are not a request to reload the SHA and repeat. `publication_retry_count` covers only the current invocation. Host operation records are not retry grants.
- Keep the exact request, evidence and orphan provenance. Reconcile the durable outcome and authority before any separately justified publication. Never edit SHA or JSON, repin, replay external work, spend a dispatch attempt only for CAS or start a successor on exhaustion.

**After the commit point.** `publication_status: committed` means the state was committed although a later step failed. Never replay it and never claim success. Any other failure after publisher entry has unknown attribution. For both read [Ambiguous publication](./RUNTIME_RECOVERY_CORRECTION.md#ambiguous-publication) before you act.

**Failed PRE close.** State, claim, cycle and execution result stay as they were. The host keeps no copy of the refused report or manifest, so a later attempt may overwrite them. Infer no seal, acceptance, receipt or result. Never rerun only to repair the format. Reconcile pending Git first. Then follow [unresolved work](./RUNTIME_RECOVERY_CORRECTION.md#unresolved-work). The refusal itself permits no other test run.

`check_result_contract.py --describe-dispatch` derives the [producer template](./RESULT_CONTRACT.md#producer-discovery-read-only) from the actual dispatch. No template or candidate authorizes a return, claim, transition or profile.

## Admission refusal and settled cancellation

**Child runtime evidence**

- A child may write runtime evidence only as regular files in its current workflow namespace, actually ignored and untracked in Git, and within role and protected-control checks. Core control names are refused.
- Use canonical workflow artifact refs for the preparation manifest, compile evidence and optional reconciliation evidence, never delivery paths. Tracked or nonignored changes stay in the Git delta, whatever the filename.
- During a dispatch ordinary publication may update only the slots of that phase: preparation manifest, PRE report and base-spec manifest, implementation or remediation report, final test report, or review report. Never repoint protected planning or test inputs or outputs of another stage, clear an output or alias a protected slot.
- Canonical outputs are ignored, untracked artifacts of the same workflow. Legacy implementation and remediation reports keep their physical ref rules. Slot protection does not allow additional files. The task and mutation guards and [content controls](#content-controls-and-explicitly-approved-revisions) remain.

**Profiles.** Bootstrap publication takes the retry-policy path from the locked proposal. Only a pristine record uses a fresh selection; an initialized record uses its raw pin. Replay verifies canonical state, policy and profile without enrolling or repinning again. The native allowlist, pinned evidence and Python claim checks stay independent. Tester telemetry counts validated reservations only. Mixed or invalid profiles produce accounting errors, never legacy counts or execution decisions. A retired profile fails as unknown, never as unprofiled.

**A refusal is not a result.** Before you publish BLOCKED for a refused admission or an operational failure, read [Admission refusal and operational BLOCKED](./RUNTIME_RECOVERY_CORRECTION.md#admission-refusal-and-operational-blocked). In a core stage an idle frontier reaches BLOCKED on exactly one basis: an ordinary return, a genuine latest [recovery resolution](#default-v6-core-recovery), or one of the two routes there. Never mix them. Neither of the two routes changes the accepted result, allocates an attempt, proves a veto, gives retry credit or permits a success event. CODE_REVIEW and REMEDIATION have no direct resume edge from BLOCKED: preserve the diagnostic and use host `cancel` or the existing recovery policy.

**User cancellation (definition 6).** In all four workflows use the user-consented host [`cancel`](./RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action) from every nonterminal state, including `BLOCKED` and before bootstrap. A regular transition-publish cannot cancel. An actual explicit user decision, correct workflow identity, readable/writable state, authenticated main and current revision remain required. Never infer consent from an agent return, a generic exit request or a timeout. Damaged controls, history, markers or other evidence do not block cancellation. The result has `outcome: cancelled`, `delivered: false`, `cancel` and the four observation arrays defined in the recovery contract. Cancellation neither completes work nor stops a child; preserve existing data and let the user inspect `git diff`, workspaces and refs.

## Core return finalization

**Before finalizing a mutating return** reconcile the raw result read-only with the actual armed dispatch baseline, never with an aggregate replacement:

```bash
python .agents/scripts/check_knowledge_targets.py reconcile --contract v2 --root . --workflow-id <id> --phase result --intent <original-intent-ref> --intent-sha256 <sha> --dispatch-id <actual-id> --dispatch-baseline <armed-baseline-ref> --dispatch-baseline-sha256 <sha>
```

- Supply paired previous-result evidence when the current lineage requires it.
- This read-only command audits the entire checkout since the armed baseline. It neither reads a host integration receipt nor establishes who changed a path.
- For an isolated host attempt, reconcile any discrepancy against the exact attempt, claim and integration receipt; do not attribute it to the writer from this command alone. `finalize-return` performs the authoritative reconciliation using that receipt and the declared PRE `inputs`.
- In a shared checkout, an unexplained out-of-scope delta still refuses.
- Success is not acceptance.

**Then finalize.** Publish the canonical slots under their guards, close the tester stage where applicable, and submit `finalize-return`. This is the only core return acceptance path, reviews included. Its payload is exactly the immutable `boundary`, `return` and `ordinary_evidence` pointers, plus `review_report` when required. Only the [normalized return projection](./RESULT_CONTRACT.md#normalized-return-projection) may omit deterministic fields. Actual facts are always mandatory.

- Finalization checks the original boundary, claim, approval, slot, role, intent, attempt, scope, exact child's terminal, schema, allowed event, ordinary return, actual Git delta and reconciliation. Compile evidence and gaps, tester token and reports, review snapshot and advisor evidence remain required where applicable. A valid failure stays a failure.
- Live authority and mutable evidence are checked again immediately before the CAS. One state CAS writes the index, receipt, resolution and operation result, clears the claim and boundary, links the result and advances the review cycle when applicable. Evidence files written before the CAS are not a result. The stage transition stays separate.
- The result has `outcome: finalized`, `resolution`, `receipt`, `acceptance` pointers, `ordinary_success`, `retry_safe: false`, `transition_authorized: false` and `state_sha256`.
- Ordinary publication may update the current stage's artifact slots. It cannot insert an index for an open core dispatch or delete or replace an active implementer or tester index row.

**Stage checks.** `tester.pre` and `tester.verify` require the matching PRE_IMPLEMENT_TESTING or TESTING mutation boundary, cycle token, plan, canonical report or manifest and actual delivery. Stage open and close stay independent. Review requires the exact CODE_REVIEW / `code_reviewer` boundary, readiness, native completion or advisor marker, canonical projection and cycle. Never synthesize delivery or success.

**Review cycle.** Finalizing a verified `review_accepted` or `findings_found` advances `execution.review_cycle` exactly once and keeps `dispatch_cycle` and the completed cycle in the receipt. Immediately before the CAS the review projection, receipt and completed cycle are compared with the proposal. The profile guard and installed-routing guard stay separate. Never increment the cycle separately, also not before advisor reconciliation. Findings complete the cycle but are not ordinary success.
- A reviewer that completed natively and returned verified `blocked` requires its exact review report. Its resolution is failed, not acceptance, but records `completed_review_cycle` and advances the cycle exactly once. The later `blocked` transition checks advisor reconciliation with an outstanding checkpoint allowed.
- A review whose child did not complete natively may settle a verified `blocked` return without a report or receipt. Its resolution is failed, is not acceptance and does not advance the cycle.
Settlement neither consumes the advisor checkpoint nor authorizes a transition.

**After a lost acknowledgment** call `operation(original_id)` first. [Committed return lookup](./RUNTIME_RECOVERY_CORRECTION.md#committed-return-lookup) returns the recorded operation without a state write or review-cycle increment. Resubmitting the same request with that ID is read-only only when the operation is already recorded; otherwise it is an ordinary submission under the usual revision checks. Finalization has no separate replay path: another operation ID after the boundary closes receives `Finalization requires the exact outstanding boundary`. The host may record that ordinary refusal; it returns no finalization result, changes no resolution and advances no review cycle. Missing, drifted or contradictory evidence grants no retry, transition or successor. Certification of the installed OMP remains a release gate.

### Review report persistence

The reviewer returns only, and main writes no runtime file. On OMP main therefore stores a natively completed review, including a verified `blocked` result, in this order:

1. `put_evidence` with `name_hint: "review-report"` and `content` set to the `result` object of the actual return, not its envelope. Identical bytes return the same pointer.
2. `ordinary-publish` with that `ref` as `artifacts.review_report`, before finalization.
3. `finalize-return` with the original raw return, ordinary evidence and the same pointer as `review_report`.

Only an active CODE_REVIEW reviewer boundary admits `core-input-review-report-<sha256>.json`, and only in this slot. Every other `core-` name is refused. Slot publication and resolution require the canonical object that its name digests; resolution also requires exactly the bytes of the returned `result`. The file alone grants nothing. A review whose child did not complete natively stores no report.

After reply loss call `operation(original_id)` first, as described above. A committed finalization needs no slot publication or new finalization operation; a new ID after the boundary closes receives the ordinary refusal described above. Before finalization, identical report bytes retain the same pointer. An allocated `review-report.json` or one fenced JSON projection stays valid.

## Workflow and Runtime Contract Validation

After changing a workflow definition, state model, transition, approval state, runtime template, runtime-state schema or the supported-workflow catalog run:

```bash
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_runtime_state.py
```

The first checks the workflow definitions and contracts, the second the JSON schemas and embedded templates. Add `--state .agents/orchestration/runtime/<workflow_id>.json` to check one persisted record. That also checks state-model semantics: legal current and previous state, the owner as `active_agent`, the matching approval gate and terminal status, materialized `workflow_id` and `metadata.updated_at`, the current `workflow_definition_version` for a nonterminal record, and null PRE slots for `legacy_not_run`.

After changing transition semantics, approval handling, persistence or resume behavior also run the lifecycle smoke suite:

```bash
python -m unittest discover -s .agents/tests -p "test_workflow_lifecycle_smoke.py" -v
```

None of these executes a workflow, infers a business guard or replaces manual semantic review. The smoke harness is structural evidence and cannot prove core or native completion. For bootstrap, attempts, policy and completion use the active_v6 integration tests and full persisted validation. CI runs both validators, the smoke suite and `validate_agent_contracts.py`.

### Contract maintenance checklist

- Identify the actor, operation, default or trigger, current owner and mandatory load point before the action. Verify that each actor still receives the applicable rules before acting.
- Replace authority rather than append it. Update affected pins, references and the validator.
- Measure reading cost for seven routes: `selection`, `fresh_v6`, `pre`, `testing`, `review`, `recovery` and `delivery_union`, for each workflow a route applies to. Count each distinct file once, in bytes, after replacing CRLF with LF.
- Compare each route with a fixed literal reference that was committed in a reviewed change. Never recompute a reference from the tree under check.
- Growth above a reference is a warning, never a failure. The warning names the route, the workflow and the exact growth in bytes. Size is a measurement, never a reason to drop a rule.
- Update a reference only in a reviewed change that states the reason, the affected files and the values before and after.
- This list is the maintenance policy. Check what the installed validator reports before you cite its output.
- Deploy changed readers, publishers and hooks together, after review and with writers quiescent. Restart OMP from the project root and use fresh IDs. Do not migrate old records. Preserve diagnostics and user work. A rollback needs a matching reviewed set and a restart, never mixed readers. Static tests do not certify an installation.
