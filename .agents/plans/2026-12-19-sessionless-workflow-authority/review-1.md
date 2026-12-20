## Review result summary

**Overall assessment: BLOCK.** The current cutover should not be certified complete. The main-session denial is a confirmed regression beyond the intended v6 authority boundary. There are also independent authorization and recovery defects.

| Severity | Count |
|---|---:|
| Blocker | 1 |
| Major | 6 |
| Minor | 2 |
| Nit | 0 |

The highest-risk areas are non-workflow routing, mutation authority, approved-plan publication, correction restrictions, and recovery after interrupted native publication. Part H remains a separate mandatory validation gap.

## Findings for delegation

### [CR-001] Critical — Restore explicitly authorized non-workflow execution

**Blocker · production_code**

- **Issue:** The guard applies v6 writer admission globally, even when the operation is not part of a managed workflow. It also refuses every ordinary main-agent filesystem edit/write, including orchestrator-owned non-runtime artifacts.
- **Side effect:** The documented DIRECT mutation route is unusable. Main cannot dispatch an implementer, tester or worker without first manufacturing a v6 claim, and cannot maintain the approved shadow progress file. Unmarked batches containing otherwise read-only roles outside the six-name allowlist also fail. A tester-stage opening does not itself grant a dispatch reservation.
- **Position:** `.agents/scripts/knowledge-core-task-guard.mjs:289–305,310–314,341–375`; `.omp/extensions/advisor-reconciliation-gate.mjs:225–253`.
- **Evidence:** `before()` grants the unmarked exemption only to six listed roles. `spawn()` independently denies unreserved writers. `guardWrite()` denies ordinary main writes and requires an actual started child for writer tools. Base `5dd74d9` at lines 1249–1250 and 1321–1322 allowed non-runtime operations outside selection. `.omp/WORKFLOW_ROUTER.md:100–114` explicitly requires bounded DIRECT changes through their owning role; `RUNTIME_CONTRACT.md:443–445` excludes DIRECT and standalone review from core delivery. Design §9 explicitly assigns shadow progress to the orchestrator. The reported post-restart denial confirms the operational impact.
- **Fix suggestion:** Introduce an explicit, bounded authorization route for genuinely non-workflow work, carrying user-approved scope, role, operation and exact targets through task admission, spawn and child tools. Preserve unconditional runtime protection, and reject any overlap with managed authority, including idle, blocked and approval-waiting v6 workflows. Do not infer authorization from the absence of an attempt. Permit only specifically authorized orchestrator-owned non-runtime progress/report artifacts; do not grant main general production/test ownership. Classify read-only roles by verified capability rather than treating every unlisted role as a writer. Test both the new positive route and existing VP-002 negatives across all hooks.
- **Suggested owner:** implementer, with planner confirmation of the explicit DIRECT interface and tester regression coverage.
- **Confidence:** high.

The approved design intentionally closes the unmarked **managed writer** gap. It does not authorize removing the separate DIRECT delivery model. Conversely, restoring the old unrestricted unselected fallback would violate that design.

### [CR-002] High — Close alternate mutation entry points without blocking legitimate source edits

**Major · production_code**

- **Issue:** The child bridge rule inspects serialized tool arguments using a broad expression for `knowledge_operations`, but does not cover the other retained Python mutation entry points. The tester-stage standalone prohibition specifically depends on `__name__ == "__main__"` rather than actual host authorization.
- **Side effect:** The documented non-main mutation-import restriction is incomplete. At the same time, an authorized implementer cannot edit `knowledge_operations.py` itself or submit an ordinary patch containing the matched server/import text. Review and documentation work can also be refused merely for mentioning these strings.
- **Position:** `.agents/scripts/knowledge-core-task-guard.mjs:206–210,341–345`; `.agents/scripts/tester_stage.py:145–157,1428–1434`; `.omp/extensions/enforce-agent-boundaries.mjs:248–254`.
- **Evidence:** `bridgeDenied()` scans all JSON input except five read tools. The tester-stage parser dispatches directly to its handlers when imported, while `load_state()` imposes the v6 restriction only for standalone execution. `RUNTIME_CONTRACT.md:466–473` explicitly requires denial of child mutation imports independently of the admitted cooperative shell limitations.
- **Fix suggestion:** Require private host context at supported v6 mutation boundaries, including tester-stage mutations, rather than using module execution mode as authority. Restrict command inspection to executable tool inputs and enforce ordinary filesystem scope independently of source contents. Add tests for legitimate edits of host code and refusal of alternate mutation entry points.
- **Suggested owner:** implementer.
- **Confidence:** high.

### [CR-003] High — Enforce actual planning scope before committing approved artifacts

**Major · production_code**

- **Issue:** The planner guard permits any syntactically safe descendant of `.agents/plans/`, without establishing the assigned planning package or checking the artifact kind. The host publication manifest independently checks generic path safety and agreement with the candidate's declared artifact slots, not that every supplied path is an authorized planning artifact.
- **Side effect:** A planner can overwrite another package's files, including orchestrator-owned progress. A malformed ordinary approval candidate can also nominate a non-planning file for automatic Git publication, allowing unrelated bytes to enter the target branch outside writer snapshot validation.
- **Position:** `.agents/scripts/knowledge-core-task-guard.mjs:351–361`; `.agents/scripts/knowledge_operations.py:101–146`; `.agents/scripts/knowledge_snapshot.py:173–184,195–241`; `.agents/scripts/knowledge_transition.py:582–586,776–780`.
- **Evidence:** The guard checks a directory prefix only. `_plan_manifest()` relies on `_unsafe()`, which does not enforce planning Markdown or exclude general production/configuration paths. `approved_artifacts()` compares the manifest against candidate-controlled artifact names; only the implementation-plan entry is compared with the supplied plan check. The common runtime schema declares `artifacts` as an object. Existing `knowledge_plan_controls.py:15–45` contains stricter path-kind and alias checks. REQ-003 and implementation-plan line 105 require authorized planning role **and scope**.
- **Fix suggestion:** Apply canonical planning-path eligibility and assigned package/slot checks at both tool routing and publication. Bind all declared planning slots to the reviewed package, reject non-plan/protected paths before Git effects, and restrict planner writes to the authorized package rather than the entire plans tree. Add wrong-package, wrong-kind and protected-file publication negatives.
- **Suggested owner:** implementer.
- **Confidence:** high.

### [CR-004] High — Preserve the no-nested-execution rule for correction children

**Major · production_code**

- **Issue:** An implementer correction can pass the non-production branch of `coreNestedReason()` for a read-only or support-artifact nested request.
- **Side effect:** A mechanical correction may launch additional child work, including support writes, despite being restricted to existing evidence and canonical correction artifacts. This expands execution beyond the charged correction boundary.
- **Position:** `.agents/scripts/knowledge-core-task-guard.mjs:157–170,289–292,341–349`; `.omp/extensions/nested-delegation-guard.mjs:449–461,472–481`.
- **Evidence:** For `write_intent !== "production"`, the guard calls `actor()` for implementers but discards its `correction` result and returns approval. The nested policy permits implementer → explorer/worker. Base `guardWrite()` and `before()` explicitly rejected correction execution and nested tasks. `DISPATCH_CONTRACT.md:140–145` and `RUNTIME_APPENDIX_HARNESS.md:18` prohibit nested execution. New tests at `test_knowledge_core_task_guard.mjs:1635–1641` and `test_s_native_correction_host.mjs:410–423` exercise the **production** nested envelope only.
- **Fix suggestion:** Reject all nested task and spawn variants for an identified correction actor before branching on the requested mutation intent. Restore an implementer-correction test covering `none`, `support_artifacts` and `production` through the actual nested hooks.
- **Suggested owner:** implementer; tester for restored vectors.
- **Confidence:** high.

### [CR-005] High — Make terminal-to-snapshot publication recoverable

**Major · production_code**

- **Issue:** The terminal callback durably publishes the native terminal before freezing the workspace and committing the attempt's snapshot projection. Those effects do not have a recoverable intermediate state exposed through the host.
- **Side effect:** A crash or Git failure after terminal retention can leave an outstanding writer with a genuine terminal but no recorded snapshot. It cannot be interrupted, integrated or explicitly rejected. Reopening the workflow therefore does not restore an actionable recovery path.
- **Position:** `.agents/scripts/knowledge_operations.py:1149–1182,681–688,740–750,380–385`.
- **Evidence:** `retain_exact()` writes the lifecycle file at line 1158; `snapshot.freeze()` follows at 1174; the attempt CAS follows at 1181. `_interrupt()` correctly refuses terminal execution. `_reconcile()` rejects when `attempt.snapshot` is absent, before its call to `snapshot.freeze()`. Inspection recommends snapshot reconciliation in that state. Only a repeat private native callback can currently finish that publication; no replay of the original callback is guaranteed after restart.
- **Fix suggestion:** Journal the terminal settlement frontier and make it recoverable from the exact retained lifecycle and workspace identity under publication exclusion. Reuse an already pinned snapshot if present; distinguish the no-snapshot crash window explicitly and provide a safe non-delivery recovery where an immutable terminal delta cannot be established. Never invent a callback or silently accept later writer edits. Test interruption before freeze, after snapshot persistence and before attempt CAS.
- **Suggested owner:** implementer.
- **Confidence:** high.

### [CR-006] High — Recognize delegated-writer locks and allow exact terminal lock recovery

**Major · production_code**

- **Issue:** The delegated-writer callback creates a structured state lock using an operation name absent from the lock-recovery registry. Separately, terminal workflows cannot retain the diagnostic necessary for a newly discovered lock through the public evidence tool.
- **Side effect:** A host crash during worker reservation or handback leaves a lock that cannot pass the supported recovery verifier. A crash immediately after a terminal state CAS can also leave the orchestrator unable to supply the required diagnostic without directly writing runtime evidence.
- **Position:** `.agents/scripts/knowledge_operations.py:992–995,1252–1258`; `.agents/scripts/knowledge_recovery_control.py:22–24,49–60,82–108`.
- **Evidence:** `_delegated_writer()` uses `operation="delegated-writer"`. The registered operations include `native-event`, `tester-stage` and `reconcile-snapshot` but not `delegated-writer`. `validate_lock_record()` rejects unregistered values. `recover_lock()` requires a persisted diagnostic, while `_host_evidence()` refuses all evidence after terminal state. Inspection and `_publish()` nevertheless explicitly permit exact lock recovery on terminal states.
- **Fix suggestion:** Register the actual private lock producer and test a real retained lock from that path. Permit narrowly scoped, server-derived recovery diagnostics after terminal publication, or derive/persist the exact diagnostic privately as part of guarded recovery. Keep general terminal evidence immutable.
- **Suggested owner:** implementer.
- **Confidence:** high.

### [CR-007] High — Journal approved-plan Git effects with the authorizing operation

**Major · production_code**

- **Issue:** Approved-plan publication advances the checked-out branch and synchronizes the index before the approving runtime CAS, but does not link a pending effect or the resulting publication OID to the approval operation.
- **Side effect:** Failure after Git ref advancement can leave an unpublished or refused approval alongside an already changed target branch. An operator cannot distinguish this from a pre-effect failure through `operation()` alone. Later approval attempts can derive a different baseline.
- **Position:** `.agents/scripts/knowledge_operations.py:122–146,950–965`; `.agents/scripts/knowledge_transition.py:751–780`; `.agents/scripts/knowledge_activation.py:852–870`; `.agents/scripts/knowledge_snapshot.py:230–241`.
- **Evidence:** `publish_approval()` discards `snapshot.publish_plan()`'s result. Both callers serialize their runtime receipt before that call and replace the runtime state afterward. The Git transaction creates a plan marker, but the operation chain does not retain its identity or OID. Compared with the explicit pending integration reservation at `knowledge_operations.py:877–884`, the analogous plan-publication window has no linked recovery handle. Implementation-plan lines 101–102 require pending-effect accounting and recording the approval/publication OID.
- **Fix suggestion:** Persist an operation-specific plan-publication intent before the ref transaction. Link the resulting OID, approved manifest and original target baseline to a recoverable receipt; reconcile the exact marker, ref and index before acknowledging success or refusal. Test failures immediately after the plan ref transaction and before runtime replacement.
- **Suggested owner:** implementer.
- **Confidence:** high.

### [CR-008] Medium — Restore the independent advisor-versus-core denial assertion

**Minor · test_artifact**

- **Issue:** The migrated F1 test no longer establishes its named pending-advisor-warning condition or distinguishes independent core refusal from another block.
- **Side effect:** An advisor regression that vetoes the task first, modifies the ledger, or loses pending review evidence could satisfy the replacement assertions.
- **Position:** `.agents/tests/test_advisor_reconciliation_f1.mjs:239–280`; base `5dd74d9` same file, lines 403–446.
- **Evidence:** Base creates a reviewer completion, confirms `pending_review`, asserts a core-specific reason, excludes the pending-review reason and compares evidence bytes. The replacement checks a nonempty string and unchanged runtime, then asserts only that `loadLedger` is a function. Stage3's pending-review tests cover permitted dispatches separately, not this combined negative case.
- **Fix suggestion:** Create a genuine workflow-scoped pending review, submit a marked unauthorized core request, assert the independent core denial and unchanged pending ledger/evidence bytes. No binding fixture is necessary.
- **Suggested owner:** tester.
- **Confidence:** high.

### [CR-009] Low — Correct Linux recovery guidance after the process-race fix

**Minor · docs**

- **Issue:** The recovery appendix says a vanished Linux process row invalidates enumeration, while the final implementation deliberately skips vanished entries.
- **Side effect:** Operators receive an inaccurate explanation of when a scan can return `not_detected` instead of `unknown`. The interruption diagnostic also instructs Linux/macOS callers to restore Windows observation.
- **Position:** `.agents/orchestration/contracts/RUNTIME_APPENDIX_RECOVERY.md:35`; `.agents/scripts/knowledge_process.py:62–78`; `.agents/scripts/knowledge_operations.py:692–693`.
- **Evidence:** The provider skips `FileNotFoundError`/`ProcessLookupError`, while malformed, truncated or otherwise unreadable rows fail the scan. The diagnostic is hardcoded to Windows.
- **Fix suggestion:** Document the ENOENT/ESRCH exception precisely and provide domain-appropriate observation remediation, including the permanent macOS scan limitation.
- **Suggested owner:** implementer.
- **Confidence:** high.

## Review scope

- **Git:** `5dd74d91bebd5e5fe11fa508ef2bd48d96c994c3..ef83376`, 83 changed files; inspected the 46-commit feature history and relevant original source via the base revision.
- **Primary:** The three new Python modules, native lifecycle and publication consumers, tester-stage integration, advisor and core JavaScript adapters, nested and role guards, changed contracts/domain material, CI, and risk-bearing migrated tests.
- **Secondary:** Approved design, spec, implementation map, tasks, verification plan and progress history.
- **Excluded:** Unrelated local `.omp/config.yml` modification, unrelated base failures and historical planning packages. No changes made. This was a risk-based source examination, not an assertion-by-assertion equivalence proof for every line of the 83-file diff.

## Applied context and strategy

Applied the repository reviewer and source-trust contracts, concise-documentation policy, business-logic, concurrency, distributed-state, API, infrastructure and conventions playbooks. Used the standards and spec axes while retaining review judgment in this agent. Two independent read-only explorers supplied documentation/CI and migration evidence.

Detected Python 3.12, Node 22, Git linked worktrees and cross-platform OS observation. Traced publication ordering, authority checks, crash windows, retained evidence and hook ordering against the approved interfaces.

## Verified as correct by source inspection

- Workflow-qualified operation IDs, replay before stale-revision checks, and one-use launch reservations separate from replayable claim results.
- Exact workflow/dispatch/attempt correlation, required start evidence, matching child/session terminal evidence and quarantine of interrupted-attempt callbacks.
- Main-only registered host tools, capability comparison, parent process checks and per-host PID/start exclusion. The documented lack of launcher authentication remains a deliberate limitation.
- Domain comparison before process inference; Linux skips only the specified disappearance errors and rejects truncated start-time rows. The POSIX parent check distinguishes unavailable observation from changed/exited parent.
- Matched descendant consent is obtained through the interactive adapter and verified against a fresh probe; empty scans are not represented as proof of cessation.
- Snapshot integration validates the pinned single-parent commit, checks both sides of renames, uses an expected-old-OID ref transaction and limits target synchronization to the checked delta. The integration-specific pending receipt survives lock recovery.
- Delegated writer provisioning checks parent bytes and stages, and the completed handback rechecks parent content before installation. Failed worker execution does not receive successful handback.
- Sealed S recovery exercises actual host reconciliation, requires terminal evidence and a reason, retains the original report/revision, and records non-delivery. Signed infrastructure tests retain attempt and source identity, perform historical replay without Git and reject tampered evidence.
- Completion moved to the terminal audit, with PRE, final testing, review, outstanding-attempt and relevant hold checks. No phase-2 wholesale deletion of S, Harness, legacy/native pilot or enforce implementation was identified.
- CI line 61 includes the three intended Node files; the Windows lifecycle job includes the core and S correction suites, and the replacement Windows case-alias selector matches a real test. N13's retained named controls are legitimate coverage despite the absent `p1-v013:` title.
- The Darwin `sitecustomize` seam is test-only and conditional; separate provider coverage retains the real unknown-scan rule. It does not establish native macOS acceptance.

## Side-effect warnings and documentation coverage

- The retired sealed-owner-retirement and detached-advisor-settlement tests exercised removed takeover/selection mechanisms. Their retirement is consistent with phase 1 **as to those mechanisms**. The old detached settlement case also checked four live controls; preserve equivalent completion/lock negatives independently, particularly in light of CR-006.
- The migrated VP-035 tester correction is not equivalent to the original implementer correction for nested execution. CR-004 identifies a concrete lost behavior.
- The frozen smoke helper and release ledger still select the pre-sessionless candidate. `KNOWLEDGE_V2_SMOKE.md:8–15` explicitly instructs recording BLOCKED rather than patching that pin. Treat installed certification as unavailable through that frozen lane until an independently reviewed candidate update; do not report a successful setup fixture as sessionless certification.
- The domain index includes the three new modules. The contracts generally cover the new trust boundary, attempt lifecycle, recovery limits and snapshot rules; CR-001, CR-003, CR-005–007 and CR-009 identify material code/contract mismatches.

## Validation gaps

No suites, builds or installed-host probes were rerun. Supplied Windows/Linux results and the reported WSL clock classification are prior evidence, not independently executed results from this review.

**Part H remains NOT RUN and blocks installed-host acceptance.** Native macOS behavior, real two-instance routing, surviving-process observations and actual hook substitution/ordering remain unverified. The cooperative shell boundary and Linux reparenting limitation remain residual risks, not newly discovered defects.

## Suggested fix queue

1. **CR-001:** planner/implementer — settle the explicit DIRECT and orchestrator-artifact authority model first.
2. **CR-002–004:** implementer — repair mutation entry points, planning scope and correction restrictions; tester adds both positive and negative controls.
3. **CR-005–007:** implementer — complete crash-safe native, lock and Git publication recovery; tester adds fault-barrier scenarios.
4. **CR-008:** tester — restore the lost mixed advisor/core assertion.
5. **CR-009:** implementer — align recovery documentation and diagnostics.

Re-review all production fixes and rerun affected verification on the combined candidate before Part H and completion.

```yaml
context_preflight:
  status: complete
  repository_root: F:/CodeSource/self_agents
  runtime: omp
  resolved_model: openai-codex/gpt-6.3-astra
  authoritative_gate: .codex/AGENTS.md
  bootstrap_gate_path: not_injected
  bootstrap_gate_sha256: not_injected
  role_instruction: .agents/agent_instructions/code_reviewer.md
  nested_instruction_paths:
    - .omp/AGENTS.md
    - .agents/agent_instructions/CONTEXT_GATE.md
    - .agents/agent_instructions/SOURCE_TRUST.md
    - .agents/orchestration/contracts/NESTED_DELEGATION_CONTRACT.md
  skills_loaded:
    - using-superpowers
    - code-review
    - dispatching-parallel-agents
    - project-knowledge
    - concise-documentation
```