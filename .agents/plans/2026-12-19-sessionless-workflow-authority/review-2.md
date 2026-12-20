## Review result summary

**Verdict: BLOCK** — 2 High, 3 Medium findings. No Critical or Low findings.

The remediation restores the intended grant route and addresses most original findings, but the host-authority boundary remains incomplete, and the new inventory conflicts with an existing supported nested-delegation path. Terminal recovery also has a mutation-before-validation defect.

## Findings for delegation

[CR-011] High — Enforce host authorization at the actual v6 publication boundaries

- **Issue:** CR-002 remains partially unresolved. The remediation blocks shell commands by recognizing selected module names and adds a context variable for tester-stage handlers. It does not require an authenticated host request at the other retained Python publication entry points. Even the tester-stage context can be established using an ordinarily constructed `_BridgeHost` and locally computed revision.
- **Side effect:** A caller entering the Python publication APIs outside the intended host dispatcher can bypass host admission, operation replay accounting and, for approved plans, Git publication.
- **Position:** `.agents/scripts/knowledge_operations.py:64–69,84–92,132–136,216–224,1321–1335`; `.agents/scripts/tester_stage.py:1448–1463`; `.agents/scripts/knowledge_transition.py:726–760,784–785`; `.agents/scripts/knowledge_activation.py:739–772`; `.agents/scripts/knowledge_bootstrap.py:254–276`.
- **Evidence:** `publish_approval()` and `link_result()` silently return without effect when `_REQUEST` is absent, while the enclosing transition publisher continues to `replace_locked()`. `run_host_stage()` tests class identity and actor metadata rather than dispatcher-established authority. The migrated tests themselves construct `_BridgeHost` directly (`test_tester_stage.py:45–54,1261–1263`). The public-facing command recognizer at `knowledge-core-task-guard.mjs:222–279` is defense in depth, not an authorization boundary. This is distinct from the approved limitation concerning independent external launchers.
- **Fix suggestion:** Establish request-local authority inside the authenticated host dispatcher and require it at supported v6 mutation entry points, including ordinary approval publication. Keep read-only projections separate. Exercise actual positive host dispatch and negative imported publishers independently of command-string recognition.
- **Classification:** `production_code`, incomplete CR-002 remediation.
- **Suggested owner:** implementer; tester for negative publication vectors.
- **Confidence:** high.

[CR-012] High — Reconcile nested support storage with whole-checkout inventory

- **Issue:** The supported nested explorer path creates `.agents/orchestration/runtime/nested-support/<delegation_id>`, but the new inventory treats the top-level `nested-support` directory as unknown.
- **Side effect:** After a legitimate nested support allocation, inventory becomes incomplete. DIRECT, planning and coordination grants subsequently fail across the linked checkout set, even after the underlying workflow settles.
- **Position:** `.agents/scripts/knowledge_runtime.py:611–634`; `.omp/extensions/nested-delegation-guard.mjs:26,180,502–510`; `.agents/scripts/knowledge-core-task-guard.mjs:440–449`.
- **Evidence:** `NESTED_DELEGATION_CONTRACT.md:61` explicitly allocates this directory. The nested guard creates it before spawn. `_inventory_root()` recognizes only designated directories, workflow evidence directories and files; `nested-support` reaches the nonregular-entry failure branch. The grant guard requires `complete === true` at `knowledge-scope-guard.mjs:83–87`. The newly added inventory tests use an arbitrary unknown directory rather than this real producer.
- **Fix suggestion:** Maintain fail-closed treatment of unknown directories. Give the supported nested storage an explicit lifecycle and inventory policy, or move it outside the runtime control namespace. Test actual nested support creation, completion and subsequent inventory/grant issuance.
- **Classification:** `production_code`, cross-component regression in CR-001.
- **Suggested owner:** implementer; planner/user confirmation if changing the approved inventory exemptions.
- **Confidence:** high.

[CR-013] Medium — Validate terminal recovery before removing the parent marker

- **Issue:** `_reconcile()` removes retained markers before validating the selected recovery payload, snapshot identity, decision and baseline.
- **Side effect:** A refused recovery request can alter runtime control evidence. In particular, requesting integration when no snapshot survived removes the parent marker before rejecting the request. The workflow remains outstanding, but the original marker is no longer available for exact recovery or diagnostics.
- **Position:** `.agents/scripts/knowledge_operations.py:829–862,671–684`; `.agents/tests/test_knowledge_crash_recovery.py:911–925,996–1010`.
- **Evidence:** `_release_markers()` unlinks the marker at line 683. Its call precedes the rejection checks. The new test manually writes admission and start records, bypassing the real start callback that creates `core-parent-live.json` at `knowledge_operations.py:1289–1293`. Its `repository_snapshot()` also explicitly excludes runtime files at `test_knowledge_crash_recovery.py:71–74`, so the unchanged-state assertion cannot detect this effect.
- **Fix suggestion:** Validate the complete requested recovery and exact retained terminal/snapshot before modifying markers. Preserve recoverable ordering for cleanup under publication exclusion. Change the fixture to perform actual admission and start callbacks, and compare marker bytes on invalid recovery.
- **Classification:** `production_code` plus `test_artifact`, incomplete CR-005 remediation.
- **Suggested owner:** implementer, then tester.
- **Confidence:** high.

[CR-014] Medium — Revoke started scope authority when task failure is the only terminal signal

- **Issue:** `scopeResult()` handles failed, aborted and nonzero task results by closing only rows whose status is **not** `started`.
- **Side effect:** When task failure or cancellation is reported without a corresponding child lifecycle terminal, the registered child retains its authorization until expiry or shutdown. This also leaves its grant blocking local workflow creation.
- **Position:** `.agents/scripts/knowledge-scope-guard.mjs:349–365,418–428`; `.omp/extensions/advisor-reconciliation-gate.mjs:264–266`.
- **Evidence:** `finish()` removes the live child mapping; the failure fallback explicitly skips started rows. `RUNTIME_CONTRACT.md:571–574` says failure, abort and cancellation end affected authority. Existing tests at `test_knowledge_core_task_guard.mjs:2387–2407` supply lifecycle events directly and do not exercise loss of that event.
- **Fix suggestion:** Correlate failed task results to affected rows and revoke those rows, including started ones. For an unambiguously failed whole task, revoke the batch. Do not accidentally revoke successful siblings if per-item results are available.
- **Classification:** `production_code`, authorization lifecycle.
- **Suggested owner:** implementer; tester for missing-terminal and mixed-batch cases.
- **Confidence:** medium — the code behavior is definite; the installed runtime's guarantee of terminal-event delivery remains unverified.

[CR-015] Medium — Bound synchronous inventory execution and avoid full audit on every scoped read

- **Issue:** The grant guard starts a new Python inventory and Git process during every validation, including ordinary scoped reads. Inventory independently audits every terminal workflow in every linked worktree. Neither synchronous process has a timeout.
- **Side effect:** A stalled filesystem, Git process or historical audit can block the OMP event loop indefinitely, including cancellation and lifecycle handling. Cost scales with retained history rather than the current grant. A blocked process does not return a fail-closed denial.
- **Position:** `.agents/scripts/knowledge-scope-guard.mjs:81–87,226–232,248–260,389–406`; `.agents/scripts/knowledge_runtime.py:587–597,645–670`.
- **Evidence:** `currentChild()` calls `validate()` before `readable()` is considered. `validate()` synchronously runs both inventory and `git ls-files`; `_inventory_workflow()` executes terminal audit unconditionally. `verify_scope` additionally repeats validation between its hook and execution. Nonzero exit and malformed output do fail closed; unavailable termination is the remaining issue.
- **Fix suggestion:** Bound process duration/output and propagate timeout or spawn errors as explicit incomplete-inventory denials. Separate the mandatory fresh live-control check from expensive historical diagnostics without caching authorization. Avoid doing an authoritative mutation scan for a purely read-only call where the contract permits.
- **Classification:** `production_code`, operational availability.
- **Suggested owner:** implementer.
- **Confidence:** high for unbounded synchronous behavior; actual latency was not measured.

## Original finding disposition

| Finding | Result | Evidence |
|---|---|---|
| CR-001 | **Partial** | UI confirmation, ordered reservations, actual child/session binding, monotonic TTL and checkout inventory implemented in `knowledge-scope-guard.mjs:171–215,236–365,373–417`. CR-012, CR-014 and CR-015 remain. |
| CR-002 | **Partial** | Source-content false positives addressed by `knowledge-core-task-guard.mjs:222–279`; standalone/imported ordinary handlers restricted by `tester_stage.py:151–167,216–263`. CR-011 remains. |
| CR-003 | **Fixed for the reviewed authorized host path** | Exact package/slot routing at `knowledge-scope-guard.mjs:103–108,193–209`; slot pins at `knowledge_activation.py:265–271`; approval checks at `knowledge_operations.py:102–129`; canonical path and package validation at `knowledge_plan_controls.py:17–25,46–62` and `knowledge_snapshot.py:174–195,250–256`. Subject to CR-011. |
| CR-004 | **Fixed** | Correction rejection precedes intent branching at `knowledge-core-task-guard.mjs:159–181`; nested hooks revalidate at `nested-delegation-guard.mjs:457–463,474–484`. Actual claimed implementer correction covers all three intents at `test_s_native_correction_host.mjs:529–601`. |
| CR-005 | **Partial** | Settlement journal, original snapshot reuse and no-snapshot rejection implemented at `knowledge_snapshot.py:339–383`, `knowledge_operations.py:409–419,1283–1317`. Marker side effect remains in CR-013. |
| CR-006 | **Fixed** | Real delegated-writer operation registered at `knowledge_recovery_control.py:22–25`; exact diagnostic rederived at `knowledge_operations.py:1387–1406`; no-request diagnostic at `knowledge_runtime.py:839–842`. |
| CR-007 | **Fixed for the host path inspected** | Durable proposal and pending operation precede Git effects at `knowledge_operations.py:155–206`; marker/ref/index recovery at `knowledge_snapshot.py:211–247,293–299`; exact payload recovery at `knowledge_operations.py:1045–1066`. |
| CR-008 | **Fixed** | `test_advisor_reconciliation_f1.mjs:249–262,297–320` creates a pending review through the hook, checks the core-specific denial, excludes advisor reasons and compares ledger/evidence/runtime bytes. |
| CR-009 | **Fixed** | `RUNTIME_APPENDIX_RECOVERY.md:35` documents Linux disappearance exceptions; `knowledge_operations.py:763–774` selects provider-specific remedies. |
| CR-010 | **Fixed for reviewed historical paths** | Historical-owner selection at `knowledge_lifecycle.py:35–54`; terminal/non-attempt restrictions and owner consistency at `knowledge_provenance.py:183–192,302–319`; historical staging restrictions at `knowledge_staging_schedule.py:722–731`. Live attempt verification remains in `knowledge_operations.py:365–400`. No live owner-only admission found. |

**Verified fixed:** CR-003, CR-004, CR-006, CR-007, CR-008, CR-009 and CR-010, with the host-path qualification above.

## Documentation, CI and test integrity

- The router, runtime contract, orchestrator, dispatch contract, capability document and smoke instructions now describe the grant interface, task markers, ownership, reusable authorization, verification and workflow conflicts. The eight registered tools match `advisor-reconciliation-gate.mjs:185–200`. CR-011, CR-012 and CR-014 identify remaining behavioral contradictions.
- CI adds crash recovery on Linux and Windows at `.github/workflows/agent-contracts.yml:65,250–251`. The core/correction Node files, extension tests, advisor glob and tester tests are selected at lines 61, 137, 145–147, 191 and 284. The inventory vectors are imported by existing discovered modules.
- The plan-ref and pre-ref fault injections are at the intended boundaries (`test_knowledge_crash_recovery.py:417,544`). The terminal CAS and delegated-writer tests actually terminate subprocesses (`:619–625,766–776`).
- The two snapshot fault injections target the claimed boundaries (`:955–958,1056–1059`), but their synthetic admission/start setup omits an important real side effect, as reported in CR-013.
- The tester-stage migration retains the independent correction refusal before claim, checks `slot_busy` for the claimed correction, and reconciles before close (`test_knowledge_candidate_integration.py:6285–6308,6455–6460,6484–6490,7408`). The race fixture replaces an unbounded readiness read with a bounded handshake without removing the race assertions (`test_knowledge_worktree.py:460–526`).
- The new grant tests exercise actual guard methods and real Python inventory; the coordination cases use real host claims (`test_knowledge_core_task_guard.mjs:2783–2821`). They do not establish installed OMP tool exposure and substitution end to end.

## Side-effect warnings and validation gaps

- The guard correctly checks exact paths, aliases and multi-target edits before returning rewritten inputs. The interval between a pre-tool inventory check and the actual filesystem effect remains a cooperative TOCTOU limitation, explicitly accepted in the design. Independent hosts are not serialized by the in-memory grants.
- The reader capability path derives local frontmatter or installed task metadata, then constrains actual calls. Native installed-agent metadata and additive-tool behavior remain unverified outside fixtures.
- Historical owner compatibility is deliberately read-only. No evidence was found that the changed historical reader itself grants a live attempt.
- **Part H remains unverified.** No installed-host certification, cross-instance execution, native macOS execution, performance measurement or test/build suite was run in this review.

## Review scope and applied context

- **Git scope:** `8971d31..3cad47a`, 38 changed files. Reviewed production Python/JavaScript changes, runtime adapters, contracts, capability registration, CI and risk-bearing fixture migrations. Excluded subsequent test-only changes.
- **Secondary evidence:** `review-1.md`, approved `cr-001-design.md`, and remediation decisions in `progress.md`.
- **Strategy:** Python 3.12, Node ESM, Git linked worktrees, filesystem publication, host callbacks and CI. Applied standards and spec review axes, source-trust policy, concise-documentation policy, and business-logic, API, concurrency, distributed-state, infrastructure and conventions playbooks.

## Suggested fix queue

1. **CR-011:** implementer — enforce actual host authority; tester adds direct-publication negatives.
2. **CR-012:** implementer — resolve support storage/inventory contract with explicit policy approval.
3. **CR-013:** implementer and tester — fix marker ordering and exercise real start evidence.
4. **CR-014:** implementer and tester — close task-result revocation gaps.
5. **CR-015:** implementer — bound synchronous validation and reduce unnecessary audit work.

All five require targeted verification and re-review before acceptance.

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
    - .agents/agent_instructions/policies/CONCISE_DOCUMENTATION.md
  skills_loaded:
    - using-superpowers
    - code-review
    - concise-documentation
    - project-knowledge
```