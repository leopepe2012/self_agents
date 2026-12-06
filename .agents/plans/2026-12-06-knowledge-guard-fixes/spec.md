# Knowledge guard fixes — specification

Status: proposed for PLAN_REVIEW; not implementation authority. Workflow: `wf-feat-knowledge-guard-fixes-20261206`.

Sources: [requirement brief](../../orchestration/runtime/wf-feat-knowledge-guard-fixes-20261206-evidence/handoffs/requirement-brief.md), [user decisions Q1–Q11 / findings B1–B4](../../orchestration/runtime/wf-feat-knowledge-guard-fixes-20261206-evidence/handoffs/orchestrator-request-source.md), [verified exploration](../../orchestration/runtime/wf-feat-knowledge-guard-fixes-20261206-evidence/handoffs/exploration-report.md). AC IDs below retain the brief's meaning. This is a new package, not a replacement of an approved historical plan.

## Objective and acceptance

Make planning controls independent of Git staging, prevent unreserved pending PRE retries before dispatch, permit explicitly approved schedule/verification revisions, and make refusals actionable without weakening them.

| Requirement | Required observable outcome | Acceptance IDs |
|---|---|---|
| REQ-001 | Eligible exact planning Markdown controls use worktree SHA-256 plus mode regardless of untracked/staged/committed status. Ignore, regular-file, symlink, case, slot, location and protected-path rules remain. Changed bytes/mode fail later identity checks; ignored-runtime controls retain their existing exception. | AC-001–004 |
| REQ-002 | Only declared/pinned controls can be staged; staged non-controls still fail with their path. Partial staging does not alter worktree identity. | AC-005–006 |
| REQ-003 | Apply content identity to scope checks, planner declaration/registration/prewrite/recovery and supplied no-write reviews. Control-only index drift is harmless; non-control index drift and planner-window HEAD drift still fail. Preserve the nonignored-plan link / ignored-plan workflow-token completion rule. | AC-007–009 |
| REQ-004 | With a bound schedule and pending preflight, every profile refuses an unscheduled pre-writer ID at prepare and arm, before baseline capture or allocation. Scheduled unused IDs pass existing checks. IMPLEMENTATION/REMEDIATION and existing no-schedule semantics remain. Diagnostics identify ID and reservation/amendment recovery. | AC-010–013 |
| REQ-005 | Explicitly approved, CAS-published schedule amendment inserts unused PRE retry IDs before the writer deadline without rebinding intent. Preserve old ID order, writer and all other pins; replay verifies immutable authority and chronology. The added retry can prepare, arm and resolve pending. | AC-014–020 |
| REQ-006 | Only explicitly approved revisions can treat the exact verification-plan artifact as a control. Present its exact diff in the plan check, bind those bytes, and protect evidence-bearing VP outcomes. Unevidenced cases can change with approval. | AC-021–025 |
| REQ-007 | Both PLAN_REVIEW and remediation receipt consumers explicitly reject failed/malformed/non-successful plan receipts before reading required fields; no KeyError. Successful receipts retain behavior. | AC-026–027 |
| REQ-008 | Arm mismatch lists sorted differing top-level keys, including missing/extra keys, never their values; it still refuses. | AC-028–029 |
| REQ-009 | First unreconciled-delta diagnostic lists every sorted offending path. Snapshot-only disagreement lists independently identifiable differing paths, without pretending an opaque digest identifies them. | AC-030–031 |
| REQ-010 | Runtime contract and orchestrator checklist cover content controls, staged policy, universal scheduled pending guard, approval/provenance/replay of amendment, VP revision, reserved PRE retries and read-only result reconciliation before indexing. | AC-032–034 |

## Decisions for review

All decisions below are planner proposals implementing Q1–Q11, not new claims of user consent. DEC-003–006 are the material Q5/Q6 approval choices; DEC-002 resolves A-3 explicitly.

### DEC-001 — Content controls with compatible readers

New records use `kind: worktree_plan`, `entry: {sha256, mode}`, `index_entry: null`, retaining `owner: planner` where typed registration already requires it. The explicit kind selects content identity; do not reinterpret serialized old records or remove their fields. Existing `tracked_plan`/`untracked_plan`, scope v1/v2 and plan-check v2/v3/v4 records remain readable and exactly reproducible under their original shape. Historical index entries are validated as historical evidence, not compared with today's index. Live content verification for retained controls compares pinned bytes/mode and safety, not current tracking; legacy receipt recomputation preserves the retained index metadata rather than rewriting it from today's index. Preserve older contract-specific validation and approval identity; no silent migration/repinning.

Trusted exemptions are exact declared or verified pinned controls, never all Markdown, all planning-folder files, or caller-provided unvalidated names. Keep the v2 baseline wire format. Compare content-stable control frontiers separately from non-control sparse baseline membership; an index-only change cannot become a dispatch mutation, but an actual control-byte edit cannot disappear from ordinary mutation accounting.

### DEC-002 — Declaration-time adoption of pre-existing controls (A-3)

Allow a pre-existing, nonignored untracked exact control at declaration, pinning its bytes/mode before planner admission. This proves declaration-time possession, not who authored earlier bytes. Registration may record subsequent planner-owned edits only through the normal declared window and correlated return; supplied no-write registration must preserve the declaration-time bytes/mode. New declaration version pins a filtered non-control index digest, excluding only exact declared controls. Keep full-index legacy declarations readable; do not reconstruct a missing historical filtered digest. Legacy open windows can finish unchanged under original rules or close/recover normally before a new declaration; never rewrite their baseline.

### DEC-003 — A distinct schedule amendment, not a retry-budget extension (Q5)

Use existing `knowledge_runtime.py --phase core-request-preflight --preflight-operation amend-staging-schedule` for read-only validation and `--phase activation-publish --publish-operation amend-staging-schedule --expected-state-sha256 <sha>` for CAS publication; both take `--core-request <immutable-request.json>`. Add the operation to the existing request builder. No new workflow state or contract profile.

Request: exactly `{amendment: EvidencePointer}`. The immutable `knowledge-staging-amendment/v1` record contains `workflow_id`, `intent` pointer, `prior_schedule_digest`, `new_schedule`, `previous_amendment` pointer or null, `after_boundary_count`, `boundary_prefix_digest`, `entry_sequence`, `history_digest`, `owner`, `reason`, and `approval` pointer. `new_schedule` has the existing writer/earlier-list shape. `owner` identifies current cooperating native owner and owner epoch where available. Approval is a `knowledge-staging-amendment-approval/v1` record with `confirmed: true`, an actual user `approval_ref`, and the exact amendment body excluding its approval pointer; no digest cycle. The publisher verifies recorded approval but cannot independently authenticate the human, matching the existing trusted-publisher model. Plan approval, advisor output and tool execution approval are not amendment approval.

Permit only nonempty additions; all old IDs remain in original relative order and writer is identical. New IDs must be exact, distinct, not writer, absent from all closed/outstanding allocations and the old schedule. Insert only after the already-dispatched prefix, before the writer; do not create an ordering obligation in the past. Existing-ID/no-op submissions are refused rather than ambiguously merged. No active boundary, claim, review, planner window or partial recovery may remain; parent must be idle. Any writer boundary, even closed no-start/failed, ends amendment eligibility. This chooses the allowed refusal alternative in AC-016 and the safe meaning of A-6/A-7.

### DEC-004 — Append-only effective schedule and time-frontier replay (Q5)

Keep the original intent, approval, scope, controls, staging file and baseline byte-identical. CAS appends only the immutable amendment pointer to `execution.project_knowledge.staging_amendments`; an absent list means original behavior. One shared resolver verifies the chain and computes the effective schedule for the current intent and boundary frontier. Bind every amendment to its exact prior schedule, prior amendment, closed-boundary prefix and ordinary history prefix. Multiple amendments at one frontier remain ordered by their pointer chain.

Prepare/arm/claim, live result reconciliation, raw reconcile used by the checklist, historical/F03 validation and staged-slot checks must all use that resolver. A later amendment never authorizes an earlier boundary. New reconciliation receipts retain the effective schedule plus its amendment-head pointer; old receipts without the pointer use the original schedule. Raw reconcile gains paired `--schedule-state` / `--schedule-state-sha256` only to load a verified canonical runtime and chain; no caller-supplied schedule override. A new intent revision must explicitly retain the effective reservations in its newly approved schedule, while old chain records stay attached to their original intent. No reset of retry counters, slots or B3 ceilings.

### DEC-005 — Exact VP diff and separate approval before control exemption (Q6)

Use the authoritative `artifacts.verification_plan` path, not a filename-wide exception. Extend `activation-plan` with optional `verification_revision` evidence. A read-only draft mode with before/after pointers and no approval emits a deterministic unified diff, before/after SHA-256 and mode, and added/removed/changed VP IDs with outcome `verification_revision_approval_required`; it is not a successful plan receipt and cannot advance review/bind or grant a control exemption. This avoids requiring approval of an unseen diff.

After the user explicitly approves that exact revision, retain `knowledge-verification-revision/v1` evidence containing workflow, prior intent/plan-check pointers, path, original snapshot pointer, proposed bytes pointer/mode, diff digest and approval pointer. The `knowledge-verification-revision-approval/v1` record contains `confirmed: true`, actual `approval_ref` and the exact proposal identity, not general plan consent. Pass it to scope-plan with `--verification-revision <ref>` and to activation-plan via `verification_revision: EvidencePointer`. A successful receipt includes the full diff and structured before/after summary plus evidence pointer. Ordinary PLAN_REVIEW still presents this successful receipt and requires ordinary plan approval. Bind rechecks the approval, chain, diff and current bytes, and retains immutable snapshots.

Initial scope checks, missing approval, stale approval, direct same-approval PRE revision, mismatched artifact path and unrelated verification paths remain protected. Only this validated VP delta is removed from the prior unapproved-delta calculation; other old unapproved mutations still fail. Existing cumulative planned paths are not removed: if this artifact was previously a planned verification path, allow that single approved revision exception to overlap while retaining its prior path in cumulative scope; no general planned-path/control overlap exemption.

New successful receipts retain original verification bytes for all profiles in an additive versioned `verification_revision_identity` extension; retain B4's existing `verification_plan` identity unchanged in meaning. Existing receipts without this extension remain valid. For old workflows, use existing B4 or retained tester-dependency snapshots only if their exact original approved identity is provable; otherwise refuse this new revision feature with a missing-original-snapshot diagnostic, without making ordinary legacy verification unreadable. Never infer original bytes from the edited file.

### DEC-006 — Evidence-bearing means successfully demonstrated, not merely failed PRE (Q6, A-8/G-1)

Protect a VP ID when a retained, indexed and resolved tester/PRE report in this workflow contains a **successful executed observation** for that case, with accepted lineage and intact evidence pointers. A legitimate accepted reuse of successful evidence also protects it. A failed or expected-red PRE observation, skipped/not-executed result, provisional index, unresolved return or baseline-ready label alone does not. In a mixed report, successful cases are protected individually even when another case failed. Once successful evidence exists, a later failure does not erase protection. Thus a VP-018-like case with only failed PRE evidence can be revised with explicit approval; the failed evidence is never deleted or relabeled.

Resolve PRE report → manifest/execution obligation → VP IDs using the retained approved mapping, including many-to-many mappings; do not guess from current positional IDs. An unresolvable accepted-success mapping is a named fail-closed revision diagnostic.

Mechanical relaxation rule: protect the canonical semantic case projection (all case fields, including expectation, setup, inputs, steps, selection/freshness/evidence requirements) and its associated requirement/mapping projection. Ignore Markdown presentation/whitespace and mapping-key order only. Removing the ID or changing that projection is refused with the VP ID; additions of other cases and purely presentational edits are allowed. This deliberately conservative rule also rejects strengthening edits to protected cases: add a new case instead. No LLM semantic judgment or incomplete blacklist decides whether an expectation became weaker. Ambiguous/duplicate/unparseable case IDs fail closed for the revision operation, not ordinary legacy receipt reads.

### DEC-007 — Preserve the historical planning-link decision

Package DEC-007 restates, rather than replaces, historical DEC-007 in `2026-11-21-project-knowledge/implementation-plan.md`: a nonignored plan (including untracked or staged) requires a relative link resolving inside its planning folder; an ignored plan requires the whole workflow-ID token. `completion_findings` already uses `git check-ignore`; no production behavior change is justified. Test actual Git semantics, including tracked paths covered by an ignore pattern.

### DEC-008 — Fail-closed diagnostics only

Centralize successful-receipt shape/outcome checking before field access at both transition sites and binding. Require supported contract, successful outcome, empty findings, valid scope pointer, boolean opt-in and rationale list; then keep exact recomputation. Boundary mismatch exposes only sorted top-level key names. First revision-delta error exposes sorted exact paths. For the opaque previous-snapshot case, report paths only when retained verifiable per-path evidence identifies them; otherwise explicitly say path detail is unavailable, retaining the refusal. Do not add a new snapshot schema just to invent path diagnostics.

### DEC-009 — Enabled knowledge capture, corrected assignment premise

The pinned workflow policy is `auto`, registry `ready` (policy SHA-256 `367fc86a3fd220c81ff63ce1ae70cc8b45dff9f6b524c12660290f2c3c9b63b3`). The initial assignment's `enabled:false` was corrected by Main; it came from a baseline command, not the policy. Capture new control/revision behavior in `harness.knowledge-intent-binding` and schedule/admission behavior in `harness.core-admission`; extend their registry sources for directly changed unmapped runtime surfaces. No new capability identity or policy edit. Other overlapping capability decisions are in the implementation plan.

### DEC-010 — Reader-first in-place rollout

Implement compatible readers before enabling new record writers; no intermediate self-hosted guard call may consume a partially installed reader/writer set. Ship as one coordinated implementation unit, preserve the current workflow's retained receipts and raw profile, and restart OMP sessions at an orchestrator-controlled quiescent point before relying on reloaded hooks. This plan does not authorize synthetic lifecycle, owner takeover or unsafe mid-claim restart. Old binaries may not understand new control/amendment/VP records: after such publication, rollback requires draining with compatible readers or preserving/quarantining evidence, not deleting it.

## Constraints and exclusions

Keep C-1–C-6 and NG-1–NG-4 from the brief: do not access/recover the quarantined incident workflow; do not touch application credentials; no enrollment switch, profile, retry ceiling or two-attempt change; no pending final TESTING/review/completion; no weakening registry, actual-path, capability or accuracy guards. Use existing Python stdlib/Git fixtures and CAS/no-clobber evidence patterns. Production belongs to implementer, tests to tester, state/approval to orchestrator.

No blocking questions remain. User attention is required for DEC-002–006 and DEC-010 at PLAN_REVIEW; approving this plan does not itself supply a future amendment or VP-revision approval.
