## Review result summary

**Verdict: BLOCK** — 2 Major, 4 Minor findings. No Blocker or Nit findings.

The dispatcher, sealed-S recovery, marker ordering, orphan-arm recovery and Harness lineage changes address the principal production defects from round 2. However, nested-support cleanup can incorrectly declare an allocation finished, and the migration removes security-relevant claim regression coverage without an equivalent replacement.

## Findings for delegation

### [CR-016] High — Do not clear active support ownership on ambiguous task errors

**Major · production_code**

- **Issue:** The new support-specific `tool_result` handler treats any `isError` with no results and no truthy `details.async` as definitive failure. It then finishes and removes even an active allocation.
- **Side effect:** An ambiguous parent-tool failure can clear the checkout control while a nested explorer is still executing. If the support directory contains output, it remains writable under the child's existing envelope, while inventory reports it as finished.
- **Position:** `.omp/extensions/nested-delegation-guard.mjs:215–238,447–462,509–517`.
- **Evidence:** The new handler bypasses the existing conservative classification at `:398–412`. `NESTED_DELEGATION_CONTRACT.md:103–104` explicitly says unknown events and ambiguous tool errors must not release slots. The existing regression at `nested-delegation-guard.test.mjs:286–300` tests only the older helper, not the newly added listener. `knowledge_runtime.py:646–658` ignores finished allocations.
- **Fix suggestion:** Require conclusive correlated failure evidence before finishing an active allocation. Preserve ambiguous errors and running async acknowledgements. Enforce active allocation identity when authorizing support writes, and exercise the full listener with an ambiguous error, a retained nonempty directory and subsequent child writes.
- **Suggested owner:** implementer, then tester.
- **Confidence:** high.

### [CR-017] High — Restore the removed claim-authorization negative vectors

**Major · test_artifact**

- **Issue:** Retiring `test_publisher_s2_claim_authority` removed more than owner-style claim publication. Its helper tested approval revocation, changed intent bytes, changed active role and baseline drift between arm and claim. The retirement also leaves the wrong-role and opposite-role-path preparation probes unreachable.
- **Side effect:** A regression allowing a claim after its authorization or baseline changes can pass the replacement CAS and dispatcher tests.
- **Position:** `.agents/tests/test_knowledge_candidate_integration.py:5548–5565,7189–7201,7497` and deleted `publisher_s2_claim_checks` hunk (base lines 5227–5265).
- **Evidence:** `knowledge_core.py:1086–1155` still enforces those live invariants, independently of owner removal. `test_runtime_state_publication.py:557–687` covers CAS, operation replay and stale revisions, not these changed-authority vectors. `test_knowledge_round2.py:447–529` covers dispatcher admission, not approval drift at claim. VP-002 and VP-013 require authorization and stale-approval negatives.
- **Fix suggestion:** Keep the owner-style test retired, but migrate its still-valid scenario matrix to a real armed host fixture. Submit each claim at the current revision after changing exactly one relevant fact; assert refusal, no new attempt/reservation, unchanged business state and no extra charge. Restore the preparation negatives in a reachable test.
- **Suggested owner:** tester.
- **Confidence:** high.

### [CR-018] Medium — Restrict scaffold authority to its approved publisher purpose

**Minor · production_code**

- **Issue:** `require_dispatch()` accepts the scaffold sentinel for every method, including host-only handlers. The three-action exclusion in `require_publication()` applies only when `_REQUEST` is absent.
- **Side effect:** Inside `_scaffold_authority`, a constructed matching main adapter can enter `submit()`, which establishes `_REQUEST` before publication. The scaffold can consequently exercise actual claim admission and other host-only mutations without `_serve_request`, contrary to the documented distinction. This is not an independently exposed CLI or host route.
- **Position:** `.agents/scripts/knowledge_operations.py:95–116,1131–1133,1168–1176,1311,1653`.
- **Evidence:** The scaffold branch returns before checking the requested method or exact host instance. `RUNTIME_CONTRACT.md:513–516` says only real dispatch supports admission, attempt handling and submit-level replay.
- **Fix suggestion:** Separate scaffold publisher authorization from dispatcher-only admission. Require real dispatch for host-facing handlers and attempt processing, while retaining the approved low-level fixture builders. Add negative tests for invoking `submit`, callbacks and tester-stage inside the seam.
- **Suggested owner:** implementer, then tester.
- **Confidence:** high.

### [CR-019] Medium — Remove remaining effect assertions that depend on scaffold-only behavior

**Minor · test_artifact**

- **Issue:** The migration still uses the seam for tested effects that are not equivalent to real dispatch. These are not exclusively prerequisite-state builders.
- **Side effect:** Tests can certify impossible revision/replay behavior or bypass the actual admission boundary.
- **Position:** `.agents/tests/test_knowledge_bootstrap.py:928–938`; `.agents/tests/test_knowledge_candidate_integration.py:2146–2188,6856–6860,7417–7429,7637–7674`.
- **Evidence:** The bootstrap crash test calls `recover_lock()` under the seam and asserts unchanged runtime bytes before reusing the old revision. The W01b started-stop fixture similarly asserts unchanged state after lock recovery and stop publication. Real `submit()` adds evidence-only receipts at `knowledge_operations.py:1206–1213`. The S staged-repair and handover tests invoke low-level claim under the seam specifically to assert admission refusal; their active callers at `:739–750` do not set `host_attempts=True`. These uses exceed the approved setup-only exception in the decision log, lines 180–183.
- **Fix suggestion:** Dispatch the tested effects through `_serve_request`; refresh revisions after evidence-only operations and distinguish same-ID replay from a new operation returning `already_*`. Keep pure validator tests separate from publisher-admission tests.
- **Suggested owner:** tester.
- **Confidence:** high.

### [CR-020] Medium — Retain independent marker-repair regression coverage after the D13 split

**Minor · test_artifact**

- **Issue:** The new host recovery branch ends with `continue`, making the previous positive `recover-writer` and `recover-parent` scenarios unreachable from the migrated non-veto recovery test.
- **Side effect:** The retained operator repair actions can regress independently of automatic marker retirement during interruption or reconciliation.
- **Position:** `.agents/tests/test_knowledge_candidate_integration.py:672–676,2903–2994,3082–3099`.
- **Evidence:** The only remaining `recovery=True` invocation without `host_attempts=True` also sets `veto=True`, which exits before the marker-repair block. No other executable test of these named repair actions was found. `RUNTIME_APPENDIX_RECOVERY.md:108–112` still explicitly supports both actions. D13 changes interruption eligibility, not these diagnostic-based cleanup contracts.
- **Fix suggestion:** Restore focused host-dispatched repair cases for retained terminal parent and matching superseded writer markers. Preserve refusal for missing/mismatched evidence and assert cleanup does not consume the claim. Do not restore the obsolete terminal-interruption success.
- **Suggested owner:** tester.
- **Confidence:** high.

### [CR-021] Medium — Exercise Harness correction admission with real approval provenance

**Minor · test_artifact**

- **Issue:** The migration adds mocks of `knowledge_core.context` and `knowledge_provenance.check_live` to both Harness correction fixtures. The latter returns `None`, matching the synthetic parent's missing `intent_provenance`.
- **Side effect:** The 17 lifecycle tests can pass without proving that a genuine Harness correction crosses native admission with the original approved intent and provenance, or that stale provenance prevents admission.
- **Position:** `.agents/tests/test_knowledge_return_correction_lifecycle.py:146–155,563–572`.
- **Evidence:** `knowledge_operations.py:1332–1345` rederives native lineage and calls `core.context` and `_live_authority`. `knowledge_core.py:904–911` compares live provenance to the parent boundary. `knowledge_provenance.py:97–119` validates the immutable intent, plan, approval scope, correction head and authorization. Those checks are bypassed by the additional mocks. Real S correction coverage exists at `test_s_native_correction_host.mjs:348–395,458–491`, but explicitly uses `flex-v2`. The Harness test at `test_knowledge_core_task_guard.mjs:533–553` only inspects an armed workflow. The Harness correction path at `test_knowledge_candidate_integration.py:6745–6797` uses scaffold claim and synthetic lifecycle instead of real native admission.
- **Fix suggestion:** Keep the isolated unit fixtures if useful, but add at least one genuine Harness correction host-admission path plus stale-approval/provenance refusal using actual retained parent intent. There is no need to rebuild all 17 fixtures.
- **Suggested owner:** tester.
- **Confidence:** high.

## Round-2 disposition

| Prior finding | Verdict | Evidence |
|---|---|---|
| CR-011 | **Fixed for the ordinary supported dispatcher path; scaffold qualification** | Publisher checks added to activation, transition, bootstrap, lock recovery, callback and tester-stage. `_serve_request` validates capability, checkout and parent identity and resets dispatch context. Direct-entry refusals are independently covered. See CR-018. |
| CR-012 | **Partial** | Host-owned sibling records, record-before-directory ordering, managed and standalone inventory, malformed/orphan refusal and checkout-level grant denial implemented. Ambiguous-result settlement remains CR-016. |
| CR-013 | **Fixed** | `knowledge_operations.py:920–1001` validates terminal, snapshot, baseline and disposition before marker retirement. Real-start marker preservation is covered at `test_knowledge_round2.py:730–847`. |
| CR-014 | **Fixed for the represented correlated failure vectors** | `knowledge-scope-guard.mjs:441–462` closes started failed rows and revokes failed batches without removing identified successful siblings. Installed-runtime result-shape fidelity remains unverified. |
| CR-015 | **Fixed for reviewed inventory paths** | Bounded synchronous inventory/Git subprocesses, scan-free reads, fresh verification at execution, and optional historical audit at `knowledge_runtime.py:587–593,741–747`. No performance measurement performed. |

## Other production checks

- **Sealed S recovery — acceptable.** `_can_seal_terminal` at `knowledge_operations.py:1626–1648` requires an ordinary S tester, matching current state, boundary, claim, stage clock, cycle, terminal settlement and absence of infrastructure evidence. The iteration at `:1677–1684` rejects another open attempt and every operation other than `close`. `_attempts` at `:454–489` validates actual workflow and attempt identity. Rejection-only reconciliation at `:926–931,1195–1198` precedes snapshot pinning and Git publication and avoids a refusal receipt changing the sealed revision.
- **Orphan-arm recovery — acceptable.** `matches_lock_recovery` at `knowledge_operations.py:387–407` accepts the exact preimage or reconstructs the matching single committed `recover-lock` receipt. It checks the request, diagnostic, result, previous head, postimage and canonical current bytes. Additional receipts and business drift do not satisfy that comparison.
- **Harness correction lineage — acceptable production fix.** `knowledge_return_correction.py:648–661` now carries `slot_id` and `correction_head` for both profiles. `_native_claim` at `knowledge_worktree.py:123–144` retains strict parent, child, lifecycle, slot, intent and correction-head comparisons. CR-021 concerns test evidence, not a demonstrated defect in this producer.
- **Scaffold reachability — no production caller found.** The only production occurrence is its definition. No host method, CLI switch or `_serve_request` route selects it. Synthetic publication runs the real approval/linkage path for state-writing publishers. CR-018 concerns its unnecessarily broad behavior when explicitly imported and entered.

## Explicit narrowing decisions

| Declared narrowing | Verdict |
|---|---|
| Retire `test_claim_publication_is_cas_only_and_rejects_stale_state` | **Acceptable.** P3 provides stronger dispatcher-level contention, stale-revision and replay coverage. |
| Retire `test_publisher_s2_claim_authority` | **Must restore the still-valid authorization vectors**, not the old owner API. CR-017. |
| D13 terminal interruption changed to refusal plus reconciliation | **Acceptable.** This matches design §6.1 and VP-007. |
| Dropped positive `recover-parent` / `recover-writer` coverage | **Must restore independently.** CR-020. |
| Dropped legacy terminal `partial_recovery`/interruption success assertions | **Acceptable for the obsolete terminal-interruption path.** The migrated host test preserves partial workspace bytes, knowledge debt, intent and rejection semantics. |
| Host refusal changes receipt but not business state | **Acceptable.** Exact business-state comparison excluding `operation_head`, plus correlated refusal lookup, is appropriate. Avoid relying solely on the narrower fingerprint when a complete state comparison is available. |
| Synthetic foreign-workflow close vector | **Acceptable as a focused exception test.** Actual workflow correlation is enforced by `_attempts`; the synthetic vector tests the additional close guard rather than the entire producer. |
| Setup-only claim/correction-claim/interrupted seam | **Acceptable in principle; must restore non-setup uses.** The audit found concrete admission and effect assertions under the seam, CR-019. |
| Pre-existing Harness intent/candidate stubs | **Acceptable for isolated unit fixtures.** |
| Newly added `knowledge_core.context` and `knowledge_provenance.check_live` mocks | **Must restore real Harness admission coverage.** S-profile tests are complementary, not equivalent. CR-021. |

## Residual (out of delta)

These are not blockers against the requested range.

- `.agents/scripts/knowledge_worktree.py:159–347` retains the old `publish_flex_native` helper, which can publish S lifecycle evidence directly without the new dispatcher context. No production caller was found. Its implementation predates this delta; determine whether it should remain a supported entry point or be removed during the planned cleanup.
- Managed nested-support records remain active after abrupt host death unless explicitly finished. The current approved policy only exempts proven-exited **standalone** hosts. This is an operational recovery consideration, not a recommendation to silently relax the approved policy.
- Installed OMP lifecycle/result delivery, cross-instance behavior, Windows/WSL runtime proof and Part H certification remain independent verification gates.

## Review scope and applied context

- **Git scope:** `3cad47a..2bb366b`, 17 commits, 32 changed files. The worktree status was clean.
- **Primary artifacts:** Python publication, process, recovery and inventory code; JavaScript grant and nested guards; runtime and delegation contracts; CI selection; changed Python and Node regression fixtures.
- **Secondary evidence:** prior reviews, design §6.1, spec, implementation plan, verification plan and progress decisions 160–190.
- **Excluded:** unrelated earlier changes and subsequent changes outside the pinned range. No planning-document editorial review.
- **Strategy:** Python, Node ESM, filesystem locks, Git CAS, immutable evidence and cross-process lifecycle review. Applied the standards/spec axes, project context and source-trust gates, concise-documentation policy, and business-logic, API, concurrency, distributed-state, infrastructure and conventions playbooks.
- **Documentation:** Updated runtime guidance describes the sealed-S order, optional audit and support records. The support failure behavior conflicts with the retained conservative lifecycle rule; the scaffold documentation overstates dispatcher exclusivity. See CR-016 and CR-018.
- **Validation:** Static review only. No test, build, lint, benchmark or runtime certification executed. No edits, commits or nested agents.

## Suggested fix queue

1. **CR-016** — implementer and tester; re-review support lifecycle and inventory together.
2. **CR-017** — tester; restore live claim authorization negatives.
3. **CR-018** — implementer and tester; narrow the scaffold exception before finalizing fixture coverage.
4. **CR-019, CR-020, CR-021** — tester; resolve the remaining migration gaps in one pass, followed by targeted re-review.

```yaml
context_preflight:
  status: complete
  repository_root: F:/CodeSource/self_agents-sessionless-p1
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