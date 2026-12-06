# Knowledge guard fixes — verification plan

Proposed tester-owned contract; no checks were executed by planner. Sources: [spec.md](spec.md), its DEC-001–010 and all AC-001–034 from the linked requirement brief. Exact test mutation scope is the nine files in [implementation-plan.md](implementation-plan.md). Existing artifact reuse is distinct from freshness-controlled execution evidence reuse.

## Execution conventions

Use Python's existing unittest fixtures and isolated temporary Git repositories, never the quarantined incident workflow. Python and Git must be available; permission/mode and real-symlink assertions require a capable filesystem (record a platform limitation, not a false pass). Assertions about rejection must check the diagnostic **and** unchanged durable state/no new boundary or claim; no bare-not-throw acceptance tests. Preserve genuine byte/mode mutations while moving Git index membership in fixtures. No new dependency or test-only contract engine.

New assertion groups may use the proposed `test_kgf_*` naming prefix for cheap selection; these are **future tester-owned method names**, not claims of existing coverage. Existing checks below are verified source anchors, not invented method IDs. Extend them when the same scenario fits; keep distinct behavior obligations traceable even if consolidated into one parameterized test. The tester records final method selectors in the PRE manifest.

Core PRE obligations are PRE-O-001–016 below; VP-017 is POST-only conditional compatibility regression. VP-018 is direct cross-consumer staged-policy acceptance and is intentionally core, not incidental helper coverage. PRE uses one sequential tester because these obligations share mutable test files and fixtures. Expected-red results are baseline evidence, never final success. Design effort: medium, dominated by immutable schedule/VP fixtures; construct the smallest necessary prefixes rather than replaying a whole feature lifecycle for each assertion. No mandatory work is deferred; POST executes final behavior against implementation and selects compatibility regression from the actual delta.

```yaml
verification_plan:
  objective: Prove all ten guard requirements and retained-evidence compatibility without weakening mutation or approval boundaries.
  source_acceptance_criteria: [AC-001, AC-002, AC-003, AC-004, AC-005, AC-006, AC-007, AC-008, AC-009, AC-010, AC-011, AC-012, AC-013, AC-014, AC-015, AC-016, AC-017, AC-018, AC-019, AC-020, AC-021, AC-022, AC-023, AC-024, AC-025, AC-026, AC-027, AC-028, AC-029, AC-030, AC-031, AC-032, AC-033, AC-034]
  environment:
    prerequisites: [Python stdlib unittest, Git, isolated temporary repositories, existing profile fixtures]
    constraints: [No incident workflow access, no real workflow mutation by tests, no production edits by tester, no enrollment activation]
  cases:
    - id: VP-001
      objective: Worktree content identity across control tracking states.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [scope and activation control admission, later control identity verification]
      risk_tags: [security-boundary, public-contract]
      triggers: []
      setup: [Given eligible exact implementation-plan/spec/tasks controls with identical worktree bytes and mode in untracked, staged, partially staged and committed states.]
      inputs: Content-stable tracking transitions and independent byte/mode changes after pinning.
      steps: [When scope-plan and activation-plan pin controls and bind/prepare/resolve/completion verify them.]
      expected_result: All nonignored content-identical states are accepted; index-only changes do not repin identity; a later byte or mode change is refused naming the control path at every applicable identity boundary.
      evidence_required: [Selected unittest IDs, command and exit code, identity/refusal assertions, retained before and after state equality for refusals]
    - id: VP-002
      objective: Control safety exclusions survive content identity.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [exact control eligibility, ignored runtime control boundary]
      risk_tags: [security-boundary]
      triggers: []
      setup: [Given ignored untracked, symlink, directory, case-alias, duplicate, non-md, unrelated-slot and protected-path candidates.]
      inputs: Planning-folder sibling, outside-plans .agents path, domain/policy/git paths, eligible ignored-runtime control.
      steps: [When each candidate is submitted as a control.]
      expected_result: Unsafe or noneligible candidates are refused with the existing diagnostic code and path where available; only the existing canonical ignored-runtime exception is accepted with its unchanged identity shape; no directory-wide exemption exists.
      evidence_required: [Selected unittest IDs, rejection codes, real symlink capability or explicit environment gap]
    - id: VP-003
      objective: Staged controls are permitted but staged non-controls remain forbidden.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [strict staged boundary, trusted control whitelist]
      risk_tags: [security-boundary]
      triggers: []
      setup: [Given pinned or declared controls staged alone, then mixed with staged production or test files.]
      inputs: Worktree-identical partially staged control and one unrelated staged path.
      steps: [When scope creation and strict lifecycle boundaries execute.]
      expected_result: Control-only staging passes by bytes/mode; any staged non-control is refused with the existing Staged changes cannot be proven diagnostic naming its path; unverified claimed control names confer no exemption.
      evidence_required: [Selected unittest IDs, passing control identity, path-bearing refusal and unchanged state]
    - id: VP-004
      objective: Supplied no-write planner reviews work without a commit.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [supplied plan registration, no-write mutation window]
      risk_tags: [public-contract]
      triggers: []
      setup: [Given a pre-existing nonignored untracked or staged supplied control pinned before review.]
      inputs: Unchanged control, index-only drift, and bytes changed during no-write review.
      steps: [When supplied-plan registration finishes.]
      expected_result: Unchanged bytes/mode are accepted regardless of tracking; changed bytes/mode are refused; the registration never claims authorship before declaration and never bypasses slot ownership.
      evidence_required: [Declaration and registration fixture identities, selected unittest IDs, mutation refusal]
    - id: VP-005
      objective: Declaration and recovery distinguish control index drift from real provenance drift.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [planner declaration registration prewrite recovery, sparse baseline frontier]
      risk_tags: [security-boundary, compatibility]
      triggers: []
      setup: [Given new content-control declarations and a retained legacy full-index declaration.]
      inputs: Pre-existing untracked control, control-only stage/unstage, non-control index change, HEAD change, intended planner content edit, unauthorized edit outside window.
      steps: [When declare/register/prewrite/recovery compare their trusted frontier.]
      expected_result: New declaration pins pre-existing worktree identity and permits only authorized planner edits; control-only index drift does not fail new filtered-index windows; non-control index and HEAD drift still refuse; legacy windows replay unchanged and are not silently converted or repinned.
      evidence_required: [Selected unittest IDs, filtered and legacy declaration fixtures, exact retained pointer assertions]
    - id: VP-006
      objective: Historical DEC-007 link rule remains consistent with uncommitted controls.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [completion planning history link]
      risk_tags: []
      triggers: []
      setup: [Given a changed knowledge target and untracked, staged, committed or ignored planning artifacts.]
      inputs: Relative planning-folder link, missing link, workflow-ID token, tracked file matching an ignore pattern.
      steps: [When completion_findings checks change history.]
      expected_result: Nonignored plans require the relative link and are not satisfied by only a workflow token; ignored plans require the whole workflow-ID token; actual git check-ignore behavior determines classification, not index membership guesses.
      evidence_required: [Selected unittest IDs, actual Git ignore classifications and completion findings]
    - id: VP-007
      objective: B1 incident retry is refused before dispatch in every scheduled profile.
      level: regression
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [pending PRE admission, prepare arm claim schedule checks]
      risk_tags: [global-runtime, security-boundary]
      triggers: []
      setup: [Given pending obligations and schedule writer s-impl-001 with only s-pre-tester-001 reserved.]
      inputs: s-pre-tester-002 in PRE_IMPLEMENT_TESTING; pending list and outcome pending variants; unprofiled/B1/B2/B3/B4/harness; eligible reserved ID; IMPLEMENTATION/REMEDIATION and no-schedule controls.
      steps: [When core-prepare and activation-publish arm are attempted for the unreserved retry, then the valid reserved and exception cases are evaluated.]
      expected_result: Unreserved scheduled pending retry fails pending_schedule_missing before capture/allocation, naming the ID and reservation/amendment recovery; no boundary/claim/dispatch is persisted; valid reserved ID succeeds subject to existing checks; stage exceptions and previous no-schedule behavior remain, including harness refusal.
      evidence_required: [Profile matrix assertions, no-baseline-capture assertion, state bytes unchanged, targeted command and exit code]
    - id: VP-008
      objective: Exact-approved amendment recovers a future PRE retry without intent rebind.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [schedule amendment preview and CAS publication, amended prepare arm resolve]
      risk_tags: [approval-boundary, concurrency, public-contract]
      triggers: []
      setup: [Given a settled pre-writer frontier with pending targets and the original schedule from VP-007.]
      inputs: Exact amendment adding s-pre-tester-002, matching user approval, missing/foreign/general-plan approval, stale expected-state hash.
      steps: [When read-only amendment preflight and CAS publication run, followed by prepare/arm/resolve of the new PRE ID.]
      expected_result: Only exact approved current-frontier publication appends immutable provenance; original intent/approval/scope/controls/baseline bytes remain identical; new ID prepares and resolves pending outside TESTING; absent/wrong approval and stale CAS refuse without authoritative append; operation_outcome identifies the violated rule.
      evidence_required: [CLI request/output and exit code, immutable chain pointer, unchanged original pins, pending resolution and no failed-publication state change]
    - id: VP-009
      objective: Amendment never changes past ordering, writer deadline or retry budgets.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [schedule amendment eligibility]
      risk_tags: [approval-boundary, concurrency]
      triggers: []
      setup: [Given schedules with closed or outstanding allocations and a designated writer.]
      inputs: Existing ID, duplicate, used closed ID, outstanding ID, writer ID, reordered old IDs, changed writer, insertion before consumed prefix, writer record including failed/no-start, active claim/window/review, valid unused suffix insertion.
      steps: [When amendment is proposed and published.]
      expected_result: Every invalid variant refuses naming the applicable ID/rule; valid suffix insertion preserves old relative order; any writer record ends eligibility; no-op existing-ID submissions refuse; counters and profile ceilings are unchanged.
      evidence_required: [Table-driven request outcomes, state/no-append assertions, unchanged retry policy and counter assertions]
    - id: VP-010
      objective: Historical and F03 readers verify amendments at the correct frontier.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [historical reconciliation identity, F03 replay, raw result reconciliation]
      risk_tags: [compatibility, security-boundary]
      triggers: []
      setup: [Given original and amended schedules with immutable approvals, two ordered amendments and retained boundary prefixes.]
      inputs: Valid chain, tampered prior digest/approval/prefix, missing pointer, retroactive insertion, original unamended history, subsequent explicit intent revision.
      steps: [When core-history/F03 validators, raw result reconciliation and next-intent continuity checks consume the records.]
      expected_result: Valid histories verify with the effective schedule at each boundary; old receipts remain original-schedule based; missing/tampered/retroactive provenance refuses; raw caller schedule override cannot grant authority; next approved intent preserves effective reservations and historical chain.
      evidence_required: [Targeted replay fixture outputs, exact failure codes/rules, original receipt retention]
    - id: VP-011
      objective: VP revision control requires exact visible-diff approval.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [VP scope admission, activation plan diff, bind identity]
      risk_tags: [approval-boundary, public-contract]
      triggers: []
      setup: [Given a retained original verification plan and a proposed revision of an unevidenced case.]
      inputs: Initial plan, revision without approval, draft diff request, exact approved revision, stale bytes or mode after presentation, unrelated verification path, prior planned-path overlap.
      steps: [When scope-plan, activation-plan and binding consume the revision evidence.]
      expected_result: Initial/unapproved controls remain protected; draft emits full deterministic diff and before/after identity with approval-required non-success outcome; exact approved revision yields successful receipt carrying the diff and binds only presented bytes; its single VP delta does not cause revision_unreconciled_delta even when previously planned; unrelated old mutations still refuse.
      evidence_required: [Full diff/summary receipt assertions, no-authority draft assertion, exact approval identity and stale-bind refusal]
    - id: VP-012
      objective: Protect successful VP evidence without locking failed PRE revisions.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [VP case and mapping evidence protection]
      risk_tags: [approval-boundary, evidence-integrity]
      triggers: []
      setup: [Given retained indexed/resolved tester reports and original many-to-many PRE obligation mappings.]
      inputs: Successful executed or legitimate successful reused case; mixed passed/failed report; failed-only VP-018-like case; expected-red/not-executed/provisional/unresolved evidence; protected-case removal/semantic edits/mapping edits; whitespace-only edit; ambiguous mapping.
      steps: [When an explicitly approved VP revision is checked.]
      expected_result: Successful cases stay present with identical canonical semantic case and associated mapping projections; removal or semantic change including strengthening refuses naming the VP ID; presentation-only edits and new cases pass; failed-only or unevidenced cases may change with approval; a later failure never removes prior protection; ambiguous accepted-success mapping refuses without guessing or discarding evidence.
      evidence_required: [Case-level outcomes and lineage assertions, VP IDs in refusals, unchanged failed evidence pointers]
    - id: VP-013
      objective: B3 failed receipt produces clear refusal instead of KeyError.
      level: regression
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [PLAN_REVIEW and remediation receipt consumers, bind receipt validation]
      risk_tags: [approval-boundary]
      triggers: []
      setup: [Given decision.plan_check pointing to failed activation output or malformed successful-looking output.]
      inputs: Missing scope_check, opt_in_proposal or superseded_rationales; wrong field type; findings present; approval-required VP draft; valid successful receipt.
      steps: [When both transition entrypoints and binding validate it.]
      expected_result: Failed/malformed/draft receipt is rejected explicitly as not a successful plan-check receipt before keyed lookup; no uncaught KeyError or publication; valid receipt still passes existing exact recomputation and approval checks.
      evidence_required: [Both entrypoint assertions, diagnostic text, no-KeyError check, unchanged state]
    - id: VP-014
      objective: B4 arm mismatch exposes keys only.
      level: regression
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [arm prepared-boundary comparison]
      risk_tags: [privacy]
      triggers: []
      setup: [Given a valid prepared boundary and a differing persisted pointer.]
      inputs: Missing, extra and unequal top-level fields, nested value mismatch and sentinel sensitive values.
      steps: [When arm compares prepared and supplied boundary.]
      expected_result: It refuses with sorted differing top-level keys including missing and extra keys; nested difference reports its top-level key; sentinel values never appear; no boundary/claim publication occurs.
      evidence_required: [Key list assertion, absence of sentinel values, state equality]
    - id: VP-015
      objective: B2 unreconciled-delta diagnostics identify what can actually be identified.
      level: regression
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [prior unapproved delta, previous accepted snapshot comparison]
      risk_tags: [evidence-integrity]
      triggers: []
      setup: [Given a revision with multiple prior unapproved paths or a changed accepted snapshot.]
      inputs: Sorted/unsorted path discovery, retained per-path evidence where available, opaque digest-only legacy snapshot.
      steps: [When bind_intent rejects each revision.]
      expected_result: First revision_unreconciled_delta lists every sorted offending path; second lists independently identifiable differences or explicitly reports unavailable path detail for opaque history; refusal code and safety remain unchanged and no guessed paths are reported.
      evidence_required: [Exact path list and fallback assertions, unchanged refusal code]
    - id: VP-016
      objective: Published contract/checklist and knowledge documentation match the approved behavior.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [runtime lifecycle checklist, knowledge registry coverage, contract validators]
      risk_tags: [public-contract, global-runtime]
      triggers: []
      setup: [Given updated runtime/orchestrator text, two capability documents and exact prospective registry sources.]
      inputs: Reserved retry schedule, result-preflight recipe, new CLI request/approval records, all exact planned paths.
      steps: [When focused contract checks, workflow/runtime validators and knowledge prospective/result/complete checks inspect them.]
      expected_result: Contract validators exit zero; checklist reserves PRE retries and runs result reconciliation with actual dispatch baseline before index; amended recipe supplies verified schedule-state; documents agree on content identity/approval/failed-PRE rule and link this folder; no unapproved registry or capability gap remains; checks do not claim resolve preflight supports core-resolve.
      evidence_required: [Validator commands and exit codes, knowledge check receipts, contract assertion references, documentation review]
    - id: VP-017
      objective: Old in-flight and historical evidence remains usable after the coordinated change.
      level: regression
      mandatory: true
      selection_policy: impact_based
      freshness_policy: fresh_required
      impact_targets: [legacy scope and plan receipt replay, raw profile validation, retained planner window, final pending guards]
      impact_paths: [.agents/scripts/check_knowledge_targets.py, .agents/scripts/knowledge_*.py]
      risk_tags: [compatibility, global-runtime]
      triggers: []
      setup: [Given concrete old v1/v2 scope and v2/v3/v4 plan receipts, tracked_plan/index_entry records, legacy open declaration and unamended schedules across supported profiles.]
      inputs: In-place compatible code, unchanged retained bytes, later control index-only change, changed control content, final pending TESTING/review/completion.
      steps: [When current readers verify live retained evidence and historical/F03 replay.]
      expected_result: Original receipts and raw profiles remain valid without conversion or repinning; index metadata remains retained history; actual content tampering refuses; legacy open windows retain their original provenance rules; final pending gates still refuse. Enrollment switches, B3 ceilings and retry budgets stay unchanged.
      evidence_required: [Exact fixture hashes and selected selectors, successful compatible replay, negative final-gate assertions, no-migration evidence]
    - id: VP-018
      objective: Staged-control policy survives downstream strict callers and sparse capture.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [claim and ordinary dispatch delta, recovery and delivery revision, correction/rejection, impact normalization and test draft, static execution witness and reuse]
      risk_tags: [security-boundary, evidence-freshness]
      triggers: []
      setup: [Given verified exact control pins, a valid current workflow context and baseline with sparse candidate membership.]
      inputs: Control-only stage/unstage, a content mutation, mixed staged non-control, valid and absent workflow context, cached-witness source change.
      steps: [When affected downstream consumers run with their existing trusted evidence.]
      expected_result: Content-stable control tracking changes neither invent an out-of-scope delta nor invalidate a fresh baseline; real unauthorized control edits and staged non-controls still refuse; no-context standalone callers remain strict; witness/reuse fails after actual source/expectation change and is never granted solely because control index membership is ignored.
      evidence_required: [Cross-consumer focused assertions, ordinary actual_changed_paths equality, witness identity and rejection outputs]
  execution_order: [VP-001, VP-002, VP-003, VP-004, VP-005, VP-006, VP-007, VP-008, VP-009, VP-010, VP-011, VP-012, VP-013, VP-014, VP-015, VP-018, VP-016, VP-017]
  verification_mapping:
    - pre_obligation_id: PRE-O-001
      requirement_or_case_ids: [REQ-001, AC-001, AC-003, VP-001]
      observable_surface: Scope/activation admission and later pinned-control checks.
      expected_result: Identical safe worktree bytes/mode accept regardless of tracking; later changed content/mode refuses naming the path.
      existing_check: .agents/tests/test_knowledge_scope.py test_exact_controls_and_schedule and test_control_mutation_and_schedule_substitution; test_index_only_control_change_blocks currently pins obsolete rejection.
      coverage_gap: Untracked/staged/partial staging matrix and identity verification at all lifecycle consumers.
      artifact_action: extend
      source_ref: spec.md REQ-001 and DEC-001
    - pre_obligation_id: PRE-O-002
      requirement_or_case_ids: [REQ-001, AC-002, AC-004, VP-002]
      observable_surface: Exact control safety boundary.
      expected_result: Unsafe, ignored or noneligible planning paths refuse; canonical ignored-runtime behavior is unchanged.
      existing_check: .agents/tests/test_knowledge_scope.py test_no_blanket_or_protected_exemptions and test_runtime_control_must_be_ignored_untracked.
      coverage_gap: Nonignored untracked path safety matrix including real symlink and case alias under new identity kind.
      artifact_action: extend
      source_ref: spec.md REQ-001 and DEC-001
    - pre_obligation_id: PRE-O-003
      requirement_or_case_ids: [REQ-001, REQ-002, REQ-003, AC-003, AC-005, AC-006, AC-008, VP-003, VP-018]
      observable_surface: Strict lifecycle boundaries, baseline/ordinary delta and downstream delivery/recovery/freshness consumers.
      expected_result: Only trusted content-stable controls may be staged without false delta; staged non-controls and actual unauthorized mutations refuse; no-context tools stay strict.
      existing_check: .agents/tests/test_knowledge_scope.py test_staged_only_and_unborn_repository_block; .agents/tests/test_run_cached_check.py test_cycle_bound_witness_forces_execution; .agents/tests/test_knowledge_candidate_integration.py existing ordinary scope/delta assertions in lifecycle fixture.
      coverage_gap: Control-only index drift through all strict callers and sparse frontier; retain non-control and unborn refusals.
      artifact_action: extend
      source_ref: spec.md REQ-001–003 and DEC-001/002
    - pre_obligation_id: PRE-O-004
      requirement_or_case_ids: [REQ-003, AC-007, VP-004]
      observable_surface: Supplied no-write planner registration.
      expected_result: Supplied untracked/staged content-stable review registers; changed bytes/mode refuses.
      existing_check: .agents/tests/test_knowledge_default_activation.py test_b4_actual_bind_pre_revision_and_supplied_plan; .agents/tests/test_knowledge_plan_controls.py supplied-plan registration fixture.
      coverage_gap: No-write untracked/staged/index-only identity acceptance and mutation rejection.
      artifact_action: extend
      source_ref: spec.md REQ-003 and DEC-002
    - pre_obligation_id: PRE-O-005
      requirement_or_case_ids: [REQ-003, AC-008, VP-005]
      observable_surface: Planner declaration registration prewrite and recovery.
      expected_result: Pre-existing safe untracked controls are declared prospectively; new control-only index drift passes; non-control/HEAD drift and unauthorized edits refuse; legacy provenance is not rewritten.
      existing_check: .agents/tests/test_knowledge_plan_controls.py test_h6_no_retroactive_control_or_scope_expansion, test_h6_tracking_deletion_and_role_checks, test_b4_failed_planner_recovery_requires_restoration_and_retains_history.
      coverage_gap: Replace obsolete tracking refusal only; add filtered-index and pre-existing declaration adoption assertions.
      artifact_action: extend
      source_ref: spec.md REQ-003 and DEC-002 resolving A-3
    - pre_obligation_id: PRE-O-006
      requirement_or_case_ids: [REQ-003, AC-009, VP-006]
      observable_surface: Completion history-link findings.
      expected_result: Nonignored plans require relative folder link; ignored plans require whole workflow token.
      existing_check: .agents/tests/test_check_knowledge_targets.py test_vp007_completion_check and test_history_and_nonempty_target_required.
      coverage_gap: Untracked/staged/committed/ignored Git-status matrix.
      artifact_action: extend
      source_ref: spec.md DEC-007 and historical 2026-11-21 project-knowledge DEC-007
    - pre_obligation_id: PRE-O-007
      requirement_or_case_ids: [REQ-004, AC-010, AC-011, AC-012, AC-013, VP-007]
      observable_surface: Core prepare and arm before allocation.
      expected_result: Every scheduled profile refuses unscheduled pending PRE retry before baseline capture; reserved and existing exception cases retain behavior.
      existing_check: .agents/tests/test_harness_admission.py test_vp007_missing_pending_schedule_blocks_pre_before_arm and test_v22_retry_schedule_guard_live_historical_parity; .agents/tests/test_knowledge_candidate_integration.py test_scheduled_early_retry_reservation_and_reapproval.
      coverage_gap: Unprofiled B1 incident sequence, B-family matrix and actual arm no-publication assertion.
      artifact_action: extend
      source_ref: spec.md REQ-004 and source finding B1
    - pre_obligation_id: PRE-O-008
      requirement_or_case_ids: [REQ-005, AC-014, AC-017, AC-018, AC-020, VP-008]
      observable_surface: Amendment CLI preflight/publication and amended retry resolution.
      expected_result: Exact approved CAS amendment preserves all intent pins and admits the new pending PRE retry; wrong/missing approval and stale CAS refuse with structured operation_outcome.
      existing_check: .agents/tests/test_knowledge_candidate_integration.py scheduled retry fixture; .agents/tests/test_knowledge_activation.py request/activation publication fixture.
      coverage_gap: New amendment CLI/approval/effective-schedule behavior is currently absent.
      artifact_action: extend
      source_ref: spec.md REQ-005 and DEC-003/004
    - pre_obligation_id: PRE-O-009
      requirement_or_case_ids: [REQ-005, AC-015, AC-016, AC-020, VP-009]
      observable_surface: Amendment eligibility and ordering.
      expected_result: Only unused suffix insertions before any writer record pass; prior IDs/order/writer/budgets are immutable.
      existing_check: .agents/tests/test_knowledge_candidate_integration.py test_scheduled_early_retry_reservation_and_reapproval.
      coverage_gap: New operation requires explicit used-ID/deadline/outstanding-allocation and order refusal matrix.
      artifact_action: extend
      source_ref: spec.md DEC-003
    - pre_obligation_id: PRE-O-010
      requirement_or_case_ids: [REQ-005, AC-017, AC-019, VP-010]
      observable_surface: Historical/F03 and raw reconciliation schedule readers.
      expected_result: Verified chronological amendment chain applies only after its frontier; tampered or missing authority cannot retroactively admit a dispatch.
      existing_check: .agents/tests/test_knowledge_default_activation.py test_b3_signed_infrastructure_retry_extension_and_historical_replay supplies retained lineage fixture; .agents/tests/test_harness_admission.py live/historical schedule parity.
      coverage_gap: Schedule amendments are not B3 budget extensions; add distinct provenance and two-frontier assertions using the existing fixture engine.
      artifact_action: extend
      source_ref: spec.md DEC-004 and C-2
    - pre_obligation_id: PRE-O-011
      requirement_or_case_ids: [REQ-006, AC-021, AC-022, AC-023, VP-011]
      observable_surface: VP revision preview, control admission, successful plan receipt and bind.
      expected_result: Only exact separately approved revision grants VP exemption; full diff is visible and byte-bound; initial/unapproved/stale/unrelated cases refuse.
      existing_check: .agents/tests/test_knowledge_scope.py test_no_blanket_or_protected_exemptions; .agents/tests/test_knowledge_activation.py plan-check fixtures; .agents/tests/test_knowledge_candidate_integration.py test_direct_revision_control_exception_is_content_only.
      coverage_gap: VP draft/approval/snapshot and prior planned-path exception do not exist.
      artifact_action: extend
      source_ref: spec.md DEC-005
    - pre_obligation_id: PRE-O-012
      requirement_or_case_ids: [REQ-006, AC-024, AC-025, VP-012]
      observable_surface: Evidence-bearing VP semantic projection protection.
      expected_result: Successful resolved evidence protects case and mapping; failed-only PRE does not; removal/semantic mutation names VP ID; ambiguous successful mapping refuses.
      existing_check: .agents/tests/test_knowledge_default_activation.py test_b4_actual_bind_pre_revision_and_supplied_plan; .agents/tests/test_knowledge_candidate_integration.py retained PRE and tester evidence fixture.
      coverage_gap: Per-case successful evidence filter, many-to-many mapping and conservative semantic immutability are new behavior.
      artifact_action: extend
      source_ref: spec.md DEC-006 resolving brief A-8/G-1
    - pre_obligation_id: PRE-O-013
      requirement_or_case_ids: [REQ-007, AC-026, AC-027, VP-013]
      observable_surface: PLAN_REVIEW and remediation transition receipt validation.
      expected_result: Failed/malformed receipts explicitly refuse before scope field access; valid exact receipts retain behavior.
      existing_check: .agents/tests/test_knowledge_candidate_integration.py plan-check transition fixture at lines 1326–1362; .agents/tests/test_knowledge_activation.py invalid-request fixture.
      coverage_gap: Failed activation receipt and each missing required key at both consumers.
      artifact_action: extend
      source_ref: spec.md REQ-007 and source finding B3
    - pre_obligation_id: PRE-O-014
      requirement_or_case_ids: [REQ-008, AC-028, AC-029, VP-014]
      observable_surface: Arm boundary mismatch diagnostic.
      expected_result: Refusal lists only sorted differing top-level keys, including extra/missing keys, with no values.
      existing_check: .agents/tests/test_knowledge_candidate_integration.py actual prepare/arm boundary fixture.
      coverage_gap: Diagnostic privacy and missing/extra-key cases.
      artifact_action: extend
      source_ref: spec.md REQ-008 and source finding B4
    - pre_obligation_id: PRE-O-015
      requirement_or_case_ids: [REQ-009, AC-030, AC-031, VP-015]
      observable_surface: Revision unreconciled-delta refusal.
      expected_result: Exact sorted old-unapproved paths always reported; snapshot differences report only identifiable paths or explicit unavailable detail.
      existing_check: .agents/tests/test_check_knowledge_targets.py test_revision_rejects_unreconciled_delta.
      coverage_gap: Multiple exact path assertion and opaque snapshot fallback.
      artifact_action: extend
      source_ref: spec.md REQ-009 and DEC-008
    - pre_obligation_id: PRE-O-016
      requirement_or_case_ids: [REQ-010, AC-032, AC-033, AC-034, VP-016]
      observable_surface: Normative checklist/contracts and enabled knowledge capture.
      expected_result: Contracts describe exact approved guard/approval/preflight semantics and pass existing validators; prospective source coverage and required knowledge links are complete.
      existing_check: .agents/tests/test_contract_validators.py existing workflow/runtime contract validation; validate_workflow_contracts.py and validate_runtime_state.py CLI.
      coverage_gap: New operation and revision semantics plus reserve/pre-index checklist assertions require extension; existing structural validators are reused.
      artifact_action: extend
      source_ref: spec.md REQ-010 and DEC-007/009/010
  non_goals: [Incident workflow recovery, application credentials, whole repository regression, enrollment activation, fabricated installed restart evidence]
  zero_obligation_rationale: null
```

## Exact test paths, dispositions and cheapest commands

All commands below are planned, **not run**. Work from the repository root. Use one `-k` selection at a time; record final method IDs and selected counts so a zero-test selection cannot pass unnoticed. `-k kgf` selects future new groups only after tester creates them; it must not be used to claim pre-existing coverage. Reuse named checks unchanged where assertions still express the approved behavior; extend obsolete control-tracking assertions rather than preserving their old refusal contract. No new test file is justified: existing fixtures cover every public seam.

| Exact test file | Reuse → extend → create assessment | Obligations / cheapest command |
|---|---|---|
| `.agents/tests/test_knowledge_scope.py` | Reuse safety/ignored-runtime and mutation checks; extend exact controls, index-only and staged-only assertions. No create. | VP-001–003: `python -m unittest discover -s .agents/tests -p test_knowledge_scope.py -k kgf -v`; existing targeted checks separately with `-k test_exact_controls_and_schedule`, `-k test_no_blanket_or_protected_exemptions`, `-k test_runtime_control_must_be_ignored_untracked`, `-k test_control_mutation_and_schedule_substitution`, `-k test_index_only_control_change_blocks`, `-k test_staged_only_and_unborn_repository_block`. |
| `.agents/tests/test_knowledge_plan_controls.py` | Extend predeclared/supplied/recovery fixture; retain existing snapshot tamper, role and HEAD boundaries. No create. | VP-004/005: `python -m unittest discover -s .agents/tests -p test_knowledge_plan_controls.py -k kgf -v`; targeted existing `-k test_h6_no_retroactive_control_or_scope_expansion`, `-k test_h6_tracking_deletion_and_role_checks`, `-k test_b4_failed_planner_recovery_requires_restoration_and_retains_history`. |
| `.agents/tests/test_knowledge_candidate_integration.py` | Extend small consumer scenarios inside existing lifecycle fixture, including B1 sequence and both receipt sites; do not run every end-to-end variant. No create. | VP-001/003/007–014/018: `python -m unittest discover -s .agents/tests -p test_knowledge_candidate_integration.py -k kgf -v`; existing `-k test_scheduled_early_retry_reservation_and_reapproval` and `-k test_direct_revision_control_exception_is_content_only`. |
| `.agents/tests/test_harness_admission.py` | Extend existing pending/schedule matrix and live/history parity; reuse harness no-schedule guard. No create. | VP-007/009/010: `python -m unittest discover -s .agents/tests -p test_harness_admission.py -k kgf -v`; existing `-k test_vp007_missing_pending_schedule_blocks_pre_before_arm` and `-k test_v22_retry_schedule_guard_live_historical_parity`. |
| `.agents/tests/test_check_knowledge_targets.py` | Extend revision rejection and DEC-007 completion cases; reuse strict-path guards. No create. | VP-006/015: `python -m unittest discover -s .agents/tests -p test_check_knowledge_targets.py -k kgf -v`; existing `-k test_revision_rejects_unreconciled_delta`, `-k test_history_and_nonempty_target_required`, `-k test_vp007_completion_check`. |
| `.agents/tests/test_knowledge_default_activation.py` | Reuse retained-profile and B4 snapshot fixtures; extend only compact legacy/amendment/VP history assertions. Never run this large file as a suite. No create. | VP-004/010/012/017: `python -m unittest discover -s .agents/tests -p test_knowledge_default_activation.py -k kgf -v`; existing `-k test_staged_release_boundary_and_profile_reader_compatibility` is a bounded compatibility selector. Use compact fixture prefixes instead of replaying the full signed-extension/B4 end-to-end methods for each new case. |
| `.agents/tests/test_knowledge_activation.py` | Extend request validation and plan receipt shape fixtures, retaining successful profile-specific behavior. No create. | VP-008/011/013: `python -m unittest discover -s .agents/tests -p test_knowledge_activation.py -k kgf -v`; reuse existing plan unresolved-boundary assertion via `-k test_plan_refuses_unresolved_boundary`. |
| `.agents/tests/test_run_cached_check.py` | Extend the cycle-bound witness fixture with verified control-context staging; reuse content-scoped fingerprint assertions. No create. | VP-018: `python -m unittest discover -s .agents/tests -p test_run_cached_check.py -k kgf -v`; existing `-k test_cycle_bound_witness_forces_execution` and `-k test_fingerprint_deterministic_and_content_scoped`. |
| `.agents/tests/test_contract_validators.py` | Reuse validator execution interfaces; extend only new normative contract/checklist assertions, not implementation text tests. No create. | VP-016: `python -m unittest discover -s .agents/tests -p test_contract_validators.py -k kgf -v`. |

### Mandatory contract commands

Contracts change, so tester/orchestrator must run these bounded validators once after integration, recording stdout/stderr/exit status:

```sh
python .agents/scripts/validate_workflow_contracts.py --root .
python .agents/scripts/validate_runtime_state.py --root .
```

For retained-state semantic compatibility, use the isolated exact fixture state via `validate_runtime_state.py --root <fixture-root> --state <fixture-state-ref>` and `knowledge_runtime.py --root <fixture-root> --state <fixture-state-ref> --phase core-history`; select fixture paths from the tests, not a real incident runtime. Live current-instance validation/restart belongs to orchestrator, separately reported from fixture proof.

Before PLAN_REVIEW, orchestrator runs the mandatory core/prospective plan check using the exact production and test path lists and pinned policy; after implementation, normal result/review/complete knowledge checks validate docs and links. A passing prospective preview is not user approval or freshness evidence. No benchmark, whole-suite run or unbounded history scan is required.

## Evidence and completion

For each selected case retain command, exact selector, nonzero test count, exit code/log, source/test snapshot and assertion result; connect PRE-O IDs to the PRE manifest and final VP IDs to report rows. Any unavailable filesystem capability, original VP snapshot or lineage mapping is an explicit named limitation/failure, not silent case deletion. Core obligations cannot be dropped for speed; shared fixtures may consolidate execution. Evidence reuse requires the runtime's freshness/invalidation contract even when a test artifact is reused.

Final acceptance requires all direct AC outcomes satisfied, selected VP-017 compatibility evidence, contract/knowledge checks, implementer compile evidence and independent code review. Installed restart acceptance is not inferred from unit tests. Planning readiness is not verification success.
