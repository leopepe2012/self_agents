# Implementation plan: local operator cooperative owner recovery and remaining blockers

Scope and acceptance: [spec.md](./spec.md) (REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009, REQ-010, REQ-011, REQ-012, REQ-013, REQ-014). Task order: [tasks.md](./tasks.md). Verification: [verification-plan.md](./verification-plan.md).

Task navigation (definitions, dependencies and mappings are in [tasks.md](./tasks.md); unchanged): PRE tester TASK-001; implementer TASK-002, TASK-003, TASK-004, TASK-005, TASK-006, TASK-007, TASK-008, TASK-009, TASK-010, TASK-011, TASK-012, TASK-013; final tester TASK-014; reviewer TASK-015.

Settled decisions applied by this plan, all defined in [spec.md §Settled decisions](./spec.md#settled-decisions):
- DEC-001: trust mode `local_operator_cooperative` and its assurance limit.
- DEC-002: fresh keyless enrollment only, with an explicit recorded trust choice.
- DEC-003: lineage reuse under a distinct authority contract.
- DEC-004: operator-only console commit route.
- DEC-005: audit records, orphan records, and pre-/post-CAS semantics.
- DEC-006: signed-path isolation (B3/B4 stay signed-only).
- DEC-007: legacy quarantine-and-successor disposition.

## Verified current state (material only)

- **Binding and admission.** Bind pins a key only when the environment supplies one (`knowledge-core-task-guard.mjs:630–635`). Admission requires enrollment only when a key is pinned (`:732`). `binding()` computes the effective owner from `owner_transfers` only for the signed authority contract (`:44–81`). `guardWrite` refuses mutating tools for a retired main session (`:672–675`) and protects `core-owner-*`/`core-recovery-authority-*` (`:692–702`). The arm/claim check enforces `owner_epoch` whenever `recovery_authority` is present (`:816`).
- **Python lineage.** `knowledge_owner_recovery.py` holds: the signed-only `authority()` (`:83–99`), `signed()`, `transfers()` (`:126–183`), `effective_owner()`/`owner_for_boundary()` (`:186–208`), `enroll()` (`:211–234`), `observe()` (`:295–366`), `verify_abandoned()`, `cleanup()` and `publish()` (`:414–491`).
- **Lineage consumers.**
  - `knowledge_lifecycle.current_binding` (`:55–57`).
  - `knowledge_core` historical `external_cessation` branch (`:216–220`) and `owner_epoch` (`:496–497`).
  - `knowledge_provenance` (`:92`, `:228–231`, which calls `authority()`).
  - `knowledge_recovery` terminal audit (`:654–662`, which calls `authority()`).
  - Signed-only consumers: `knowledge_infrastructure_evidence.verify` (`:21,37–39`) and `knowledge_plan_controls.verify_cessation` (`:811–815`).
  - `knowledge_activation.publish_update` routes `recover-owner*` (`:326–328`) and `enroll-recovery-authority` (`:370`). Request shapes are in `knowledge_request_validation.py:51–54`.
- **PRE parser.** `knowledge_stage_evidence.pre_projection` (`:490–528`) uses `check_knowledge_targets.fenced_parts` (`:110ff`), which yields no line offsets. Its errors are generic ("Unsupported PRE report shape"). `scalar()` rejects plain `null`, yet the sample uses `| null`.
- **Retry versus schedule.** `knowledge_core.prepare` (`:471–483`): when a schedule exists, any `attempt > 1` needs a reserved ID in `before_writer_dispatch_ids`, and earlier IDs cannot run after the writer has a record. A single state entry admits one successful dispatch per logical slot, so retries of the writer and of any later dispatch always need reapproval. B3 reservation is separate (`:491–495`).
- **Docs.**
  - `RUNTIME_CONTRACT.md`: §Default v6 core recovery (`:445–458`), F03 (`:461–469`), B1/B2 (`:472–484`).
  - `TESTING_CONTRACT.md:218`, `models/pre-test-report.sample.yaml`, `ORCHESTRATOR.md:53`.
  - `KNOWLEDGE_V2_RELEASE.md:46–52` lists separately certified scopes.
- **Release flags.** `B1…B4_PROFILE_WRITER_ENABLED = False` (`workflow_definition.py:41–47`). Not touched.

## Approach

The design generalizes the existing owner-recovery lineage by **authority mode** and keeps the signed path byte-for-byte compatible. The trust source is the only difference between the modes:

| Item | Signed | Local |
|---|---|---|
| Authority contract | `knowledge-core-recovery-authority/v1` | `knowledge-core-recovery-authority/local-operator-v1` |
| Transfer pointer | Signed envelope | `knowledge-core-operator-commit/v1` record, which pins its `knowledge-core-operator-retirement/v1` declaration |
| Claimed resolution field | `external_cessation` | `operator_cessation` |
| Committed by | Agent-runnable `recover-owner`, authorized by the signature | Operator console command only |

Observation, CAS, retained snapshots, epoch, cleanup and replay are shared.

## Change map

| ID | Target (action) | Intent | REQ |
|---|---|---|---|
| CHG-001 | `.agents/scripts/knowledge_owner_recovery.py` (modify) | Add a mode-aware lineage accessor that validates either authority contract and returns `initial_owner`/`binding_sha256`. Keep `authority()` signed-only, because B3 and planner-window consumers depend on that. Generalize `transfers()`, `effective_owner()`, `owner_for_boundary()`, `observe()`, `verify_abandoned()` (or a local sibling), `cleanup()` and `publish()` by mode. The local branch verifies the commit record, its declaration and the declaration's exact observation, with the same ordering rules as the signed path: previous transfer, no reused owner, `boundary_count`, retained pre-retirement state and history digest. Only state-referenced records count; unreferenced records are never read as lineage. `enroll()` accepts exactly `{"public_key"}` or `{"mode":"local_operator_cooperative","trust_choice"}`. Local mode requires a binding without a key pin, and a trust-choice pointer that resolves to an immutable workflow evidence record with `answer.recovery_mode == "local_operator_cooperative"` and a nonblank `accepted_assurance_limit`; the authority record pins that pointer. `publish()` refuses a local authority unless it is called through the CHG-002 operator commit entry. `recover-owner-cleanup` works for both modes. Update the module docstring. | REQ-004, REQ-006, REQ-007, REQ-008 |
| CHG-002 | `.agents/scripts/knowledge_operator_recovery.py` (create) | Operator CLI (contract below). It observes through CHG-001, renders a summary that includes the assurance limit, collects console confirmations, persists the declaration and commit records with no-clobber writes, and commits through CHG-001 under the shared state lock and CAS. Outputs JSON with typed blockers and hints. | REQ-003, REQ-005, REQ-006 |
| CHG-003 | `.agents/scripts/knowledge-core-task-guard.mjs` (modify) | In `binding()`, dispatch on the authority contract. The local branch verifies the authority and binding snapshot and requires no key pin. It walks the commit/declaration lineage with the same invariants as the signed branch. Any unknown contract throws. The `bind()` refusal keeps its phrase and appends `requesting_session_sha256=<digest>`. In `guardWrite`, protect the `core-operator-` evidence prefix, and refuse non-read tool calls (bash and other executors) whose input invokes `knowledge_operator_recovery` with `recover` or `commit`. That refusal is cooperative. The key-pinned admission check (`:732`) requires the signed contract. | REQ-002, REQ-003, REQ-005, REQ-006, REQ-007 |
| CHG-004 | `.agents/scripts/knowledge_core.py` (modify) | Add a historical-resolution branch for `operator_cessation` that verifies through CHG-001. A resolution must not carry both `operator_cessation` and `external_cessation`. Keep the `owner_epoch` derivation. | REQ-006, REQ-008 |
| CHG-005 | `.agents/scripts/knowledge_provenance.py`, `.agents/scripts/knowledge_recovery.py` (modify) | Replace the direct `authority()` initial-owner lookups (`provenance:228–231`, `recovery:655–656`) with the CHG-001 mode-aware accessor. Make the "signed recovery epoch" message mode-neutral. | REQ-006, REQ-008 |
| CHG-006 | `.agents/scripts/knowledge_request_validation.py` (modify) | `enroll-recovery-authority` accepts exactly one shape: `{"public_key": nonblank string}` or `{"mode": "local_operator_cooperative", "trust_choice": EvidencePointer}`. Mixed or partial shapes are rejected. `recover-owner*` shapes are unchanged; extra fields such as `confirm` or `approval` stay rejected. | REQ-004, REQ-005 |
| CHG-007 | `.agents/scripts/knowledge_infrastructure_evidence.py` (modify) | Add `operator_cessation` to the fields that must be absent. The `authority()` call stays signed-only. Add one docstring sentence: local authority is never eligible. | REQ-007 |
| CHG-008 | `.agents/scripts/check_knowledge_targets.py` (modify) | Add an offset-aware way to iterate fenced parts: each part carries the 1-based document line of its first content line. Existing `fenced_parts` callers and their output stay unchanged. | REQ-009 |
| CHG-009 | `.agents/scripts/knowledge_stage_evidence.py` (modify) | `pre_projection` and its section parsing report `PRE report <field_path> at line <N>: <reason>` for the first offending line in document order. `field_path` is `pre_test_report.<key>` or `pre_test_report.<section>[<i>].<key>` (0-based). `N` is the original-document line after BOM removal, counting CRLF as one break. The accepted grammar is unchanged; only the diagnostics change. | REQ-009, REQ-010 |
| CHG-010 | `.agents/orchestration/contracts/RUNTIME_CONTRACT.md` (modify) | See the amendment list below. | REQ-002, REQ-003, REQ-006, REQ-007, REQ-011, REQ-012, REQ-013 |
| CHG-011 | `.agents/orchestration/contracts/TESTING_CONTRACT.md`, `.agents/orchestration/models/pre-test-report.sample.yaml` (modify) | Add a normative PRE grammar subsection: accepted constructs, rejected constructs (flow mappings, nested mappings or lists inside items such as `execution_summary:` children, block scalars, anchors/tags, plain `null` except `manifest_ref`, duplicate keys, several or unclosed PRE blocks) and the diagnostic format. Align the sample so it no longer shows `| null` placeholders or shapes the parser rejects. | REQ-009 |
| CHG-012 | `.agents/orchestration/ORCHESTRATOR.md` (modify, `:53`) | Keyless bind is the supported default and never needs key setup or local enrollment. The orchestrator never enrolls automatically. Local-mode enrollment is an optional step, run immediately after bind and before any child, and only when the user has explicitly chosen `local_operator_cooperative` for that workflow. Persist that choice as immutable evidence and pass it as `trust_choice`. Before asking, disclose that the installed acceptance row is not certified (NOT RUN) until it reaches PASS with release approval. A key pin always means signed-only. If enrollment is refused or unavailable, report it; startup continues, quarantine-only. | REQ-002, REQ-004, REQ-013 |
| CHG-013 | `.agents/orchestration/KNOWLEDGE_V2_RELEASE.md` (modify, `:46–52`) | Add a separate-scope row: "Local operator cooperative owner transfer — installed operator-console recovery/refusal and preserved lineage — NOT RUN". It is not part of default-core PASS and makes no independent-attestation claim. | REQ-013 |
| CHG-014 | `docs/domain/index.md`, `docs/domain/harness/core-owner-recovery.md`, `docs/domain/harness/tester-report-validation.md` (create) | Knowledge bootstrap per the declaration below, using the seven-section template. Link this plan folder in the change history. | REQ-014 |

### CHG-010 runtime-contract amendments (amend in place, not only append)

- **§Default v6 core recovery.**
  - `:445`: "No automatic ownership transfer…" now says no transfer except a committed signed or local-operator recovery.
  - `:455`: "independently verified cessation/explicit reviewed ownership resolution" now names both modes.
  - `:458`: "Live binding transfer is prohibited unless the independent signed retirement protocol below succeeds" now reads "…unless a signed retirement or a committed local operator recovery (below) succeeds".
- **Rename F03 (`:461`)** to cover both modes.
  - `:463`: key provisioning is *optional*. Keyless startup is the default. A key-pinned binding is signed-only.
  - `:465`: the independent-authority steps apply to signed mode. Add the local-mode equivalent: an operator console command, the observation, the delta capture before restoration, and a typed confirmation of stop and no-restart.
  - `:467`/`:469`: the publish, cleanup and retention text applies to both modes, with the record and field names from the Approach table. State DEC-001's assurance limit verbatim. State that an agent-facing API, `confirm` fields or exec approval never commit a local transfer.
  - B3 infrastructure evidence and planner-window cessation stay signed-only.
- **§B2 (`:484`).** "Without native terminal, signed owner retirement requires…" now covers either committed mode. The rest of the sentence is unchanged.
- **New subsection "Legacy and historical disposition"** (DEC-007). Steps:
  1. Classify read-only with `core-recovery-status`, `core-history` and `knowledge_operator_recovery.py status`.
  2. Route each case using the spec's outcome table.
  3. For invalid immutable history (archive B) and indexed-return deadlocks (archive A): no rehash, no synthetic transition. Use quarantine-and-successor.
  4. Record the moved-aside binding in archive A as a historical non-canonical operator action.
- **Default v6 lifecycle staging paragraph (R7).**
  - Before approval, reserve every early mutating dispatch ID in execution order (PRE tester, early producers), with each likely bounded retry ID placed directly after its first attempt.
  - The writer comes last.
  - Writer retries and post-writer retries need explicit reapproval, because a slot admits one success per state entry.
  - Pending knowledge is allowed only for named earlier dispatches.
  - B3 reservation and ceilings are unchanged.
- **Rollout paragraph (R8).**
  - Readers and writers ship together. Before the first local enrollment, restart every OMP session in the worktree so it loads the new guard. Sessions still running old code fail closed on local-enrolled instances, which is intended.
  - Local enrollment is never automatic. It needs an explicit per-workflow user trust choice, recorded as evidence and passed as `trust_choice`.
  - Until the installed-acceptance row is PASS and the release is approved, local mode is offered only on explicit user request, with the NOT RUN status disclosed. It is never a default, and never a silent replacement for signed policy.
  - No B1–B4 flag changes and no migration.
  - Installed verification is the separate ledger scope.

## Operator CLI contract (CHG-002; test-facing, approved interface)

- **Subcommands.**
  - `status --root R --workflow W [--new-owner SHA]`: read-only JSON `{classification, blockers[], hints[]}`, where classification is one of `not_enrolled_quarantine`, `signed_authority`, `idle_transferable`, `claimed_transferable`, `restore_required` or `blocked`.
  - `recover --root R --workflow W --new-owner SHA [--evidence PATH ...]`: interactive.
  - `commit --root R --workflow W --declaration REF`: interactive.
- **Exit codes.**
  - 0: committed (`recover` with nothing to restore, or `commit`).
  - 1: refusal or findings, including a wrong confirmation.
  - 2: unusable input, or the console device is unavailable.
  - 3: declaration captured and baseline restoration required (`recover` with a delta).
- **In-process entry.** `main(argv, *, console=None) -> int`. With no `console`, it opens the platform console device. The console abstraction exposes line output and line input. This is the only seam; tests use it to script operator input in-process. No CLI flag, environment variable or stdin path supplies confirmations.
- **Confirmations.**
  - Declaration: type `<workflow_id> <first 12 hex of observation SHA-256>`, then `STOPPED` (all original main, child and detached execution stopped), then `NO-RESTART` (restart prevented), then a nonblank reason and a nonblank `declared_by` label.
  - Commit: type `<workflow_id> <first 12 hex of declaration SHA-256>`.
  - The full transcript and UTC timestamps are recorded.
- **Write rules.**
  - The command collects and validates every confirmation and runs every observation-time blocker check before writing anything. A refusal at that point writes no record and leaves the state unchanged.
  - Records are written no-clobber before the state CAS.
    - **Before the CAS succeeds:** a refusal or CAS conflict leaves the records as unreferenced orphans, with state and owner unchanged. A surviving process lists the orphan paths; a real crash may not.
    - **After the CAS succeeds:** the transfer is committed and is never reported unchanged or rolled back. Cleanup failures are handled by re-reading the state and replaying the exact `recover-owner-cleanup`.
    - **Ambiguous outcome:** report publication status `unknown` and reconcile from the durable state before acting. Records are never treated as authority unless the state references them.
  - A retry produces new records. Orphans are left in place as evidence.

## Invariants

1. The signed path is unchanged: envelope format, enrollment, readers, messages, and B3 and planner-window consumers.
2. A key pin anywhere means signed-only. A local authority is never accepted with a pinned binding, and a signed authority is never accepted without one. Lineages never mix modes.
3. No retroactive enrollment. Unprofiled keyless instances that are not enrolled (including the current r3 instance and the cancelled r2 instance) see no behavior change and no new required field. The current r3 state must keep validating while this code is updated mid-workflow.
4. Every committed transfer is one state CAS against the observed state SHA, under the shared lock. Authority exists only through the `owner_transfers` pointer that this CAS publishes. Records the state does not reference grant nothing, and no cross-file atomicity is claimed. Markers and lease are cleaned only afterwards, exactly as recorded, and cleanup is replayable.
5. Claimed recovery records `interrupted` only. It never records success, no-start, a native terminal or a retry reset. Slot accounting is preserved. Indexed returns are never bypassed.
6. All outputs and docs label local records as cooperative and unauthenticated. Nothing claims fencing, sandboxing or attestation.
7. The original binding bytes, the pre-retirement state and the operator records are immutable and retained like signed snapshots.
8. The PRE grammar is unchanged; only the diagnostics change. Preseal validation order (R0) is unchanged.

## Material ordering

CHG-001, CHG-003, CHG-004 and CHG-005 (readers) → CHG-006 and CHG-007 → CHG-002 (operator writer) → CHG-008 and CHG-009 (independent) → CHG-010, CHG-011, CHG-012 and CHG-013 docs → CHG-014 knowledge last, written by the designated index writer. Everything runs in one implementer dispatch, because one state entry admits one successful implementer slot.

## Risks

- **Hot code during this workflow.** The running r3 orchestrator loaded the old guard extension. Python publishers run the new code. Invariant 3 covers this, and the PRE and final checks confirm the r3 state validates.
- **Console availability on Windows.** `CONIN$` is unavailable without a console. That is the intended refusal (exit 2). The operator must use an interactive terminal.
- **Cooperative bypass.** An agent with a pty can type the confirmations, or call `main` with a scripted console. This is the accepted limit and must be stated, never mitigated by claims.
- **Rollback.** Revert the change. Instances enrolled in local mode then fail closed under the reverted readers; their evidence is retained, and the disposition is quarantine-and-successor. Nothing is enrolled automatically. Before installed verification (CHG-013) is accepted and released, local enrollment happens only on an explicit per-workflow user choice, and the uncertified status is disclosed.

## Documentation / comment assessment (risk-based)

| Surface | Need |
|---|---|
| `RUNTIME_CONTRACT.md` F03 and recovery sections | Required (CHG-010): authority, assurance and legacy semantics. |
| `TESTING_CONTRACT.md` + sample | Required (CHG-011): normative grammar. |
| `ORCHESTRATOR.md:53` | Required (CHG-012): setup guidance. |
| `KNOWLEDGE_V2_RELEASE.md` | Required (CHG-013): certification scope. |
| Module docstrings: `knowledge_owner_recovery.py`, `knowledge_operator_recovery.py`, `knowledge_infrastructure_evidence.py` | Required: trust mode and assurance limit, and signed-only eligibility. |
| Guard comments near `binding()`, `bind()`, `guardWrite` | Intent comment for the mode dispatch and the cooperative (non-sandbox) refusal. |
| `knowledge_core.py`, `knowledge_provenance.py`, `knowledge_recovery.py`, `check_knowledge_targets.py`, `knowledge_stage_evidence.py`, `knowledge_request_validation.py` | `not_required` beyond message text; self-explanatory accessor or diagnostic changes. |
| `KNOWLEDGE_V2_SMOKE.md`, other workflows and legacy docs | `not_required`; no survey. |

## Preparation declaration

```yaml
preparation_targets: []
no_preparation_rationale: Behavior reachable through existing runtime CLI, guard and tester close surfaces gives executable expected_red assertions; obligations that depend solely on the new operator module are recorded as expected_red planned_missing_contract readiness naming the exact approved surface, with collection-safe lazy resolution; no scaffold or no-op is introduced.
```

## Knowledge declaration (v2, pinned auto, missing registry)

Classification is a planner semantic judgment, open to orchestrator and reviewer challenge. No existing registry or capability doc exists (`docs/` is absent), so these are first registrations. Owner recovery already exists in code, and local mode is new behavior of it. PRE diagnostics are new operational behavior of tester-report validation.

```yaml
knowledge_bootstrap: true
knowledge_targets:
  - capability: harness.core-owner-recovery
    doc: docs/domain/harness/core-owner-recovery.md
    operation: create
    capture_class: new_behavior
    tasks: [TASK-012]
  - capability: harness.tester-report-validation
    doc: docs/domain/harness/tester-report-validation.md
    operation: create
    capture_class: new_behavior
    tasks: [TASK-012]
knowledge_registry_changes:
  - capability: harness.core-owner-recovery
    doc: docs/domain/harness/core-owner-recovery.md
    operation: register
    sources: [.agents/scripts/knowledge_owner_recovery.py, .agents/scripts/knowledge_operator_recovery.py, .agents/scripts/knowledge-core-task-guard.mjs, .agents/scripts/knowledge_core.py, .agents/scripts/knowledge_provenance.py, .agents/scripts/knowledge_recovery.py, .agents/scripts/knowledge_request_validation.py, .agents/scripts/knowledge_infrastructure_evidence.py, .agents/tests/test_knowledge_operator_recovery.py]
    tasks: [TASK-012]
  - capability: harness.tester-report-validation
    doc: docs/domain/harness/tester-report-validation.md
    operation: register
    sources: [.agents/scripts/knowledge_stage_evidence.py, .agents/tests/test_pre_report_diagnostics.py, .agents/tests/fixtures/pre_incident_n4/pre-test-report.md]
    tasks: [TASK-012]
no_knowledge_rationale:
  - capability: unmapped
    code: no_capability
    capture_class: mechanical
    paths: [.agents/scripts/check_knowledge_targets.py]
    note: Adds an offset-aware fenced-part iterator beside the unchanged fenced_parts output; the observable diagnostics are captured under harness.tester-report-validation.
  - capability: unmapped
    code: no_capability
    capture_class: non_capability
    paths: [.agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/contracts/TESTING_CONTRACT.md, .agents/orchestration/models/pre-test-report.sample.yaml, .agents/orchestration/ORCHESTRATOR.md, .agents/orchestration/KNOWLEDGE_V2_RELEASE.md]
    note: Normative control-plane contracts and release ledger, not capability knowledge docs.
  - capability: unmapped
    code: no_capability
    capture_class: non_capability
    paths: [.agents/tests/test_knowledge_core_task_guard.mjs, .agents/tests/test_knowledge_candidate_integration.py]
    note: Existing broad verification suites extended with cases; not owned by one capability.
```

The registered sources include shared modules: the guard, `knowledge_core.py`, `knowledge_provenance.py`, `knowledge_recovery.py`, `knowledge_request_validation.py` and `knowledge_infrastructure_evidence.py`. Each carries actual local-owner behavior: mode dispatch, `operator_cessation` historical verification, mode-neutral epoch audit, enrollment shape, or B3 ineligibility. Mapping them is deliberate, so that future changes there must consider owner-recovery semantics, even though they also serve other capabilities. Before PLAN_REVIEW the parent runs the real core `scope-plan` and then `activation-plan` with the exact planned paths in tasks.md, and keeps the plan receipt (`decision.plan_check`). A standalone prospective preview is not an alternative to that receipt and is not approval. The planner did not run checks.

## Proposed staging schedule (parent reconciles and finalizes before approval)

```json
{"writer_dispatch_id":"RecoveryImplement","before_writer_dispatch_ids":["RecoveryPre","RecoveryPreRetry"]}
```

- The designated index writer is `RecoveryImplement`.
- `RecoveryPreRetry` is used only after an unsuccessful `RecoveryPre` and must not be used otherwise.
- A retry of `RecoveryImplement`, the final TESTING dispatch or the review dispatch needs explicit reapproval (`knowledge_core.py:482–483`).
- Remediation dispatches after review use new state entries.
