# Result contract evidence

## Purpose

Distinguish a child's schema-valid context receipt from independent evidence that its model-selected project gate completed before work, including across fallback epochs.

## Business rules and invariants

- Default v6 accepts a core return only through [`finalize-return`](../../orchestration/contracts/RUNTIME_CONTRACT.md#core-return-finalization), reviews included. One state CAS writes the index, receipt, resolution and result and clears the claim and boundary. Evidence written before it is not a result. A valid failure stays a failure. Retired S/Harness records fail closed; they have no indexing, resolution or correction route.
- Exact committed replay returns the same resolution, receipt and acceptance pointers without a state write. Look up the original operation after reply loss. Altered replay refuses. The raw return stays the evidence; a normalized envelope is used only while the return is finalized and is not stored.
- `local_legacy_ref` still checks implementation and remediation report membership. The selector uses the current delta, not a planner-specific mutation receipt.

- Declared `result-contract/v1` dispatches never downgrade to legacy.
- Capture only after the original attempt's admission, start and terminal agree with its boundary, claim and child. `session_sha256` identifies the canonical child session path; `session_digest` hashes transcript bytes. Neither grants authority to a main. Preserve metadata and digests, not message bodies. Unknown lifecycle, a late callback on a retired or replaced attempt or another child's transcript cannot certify a return.
- Follow the last record's parent lineage. A later abandoned branch containing tool use is ambiguous. Duplicate calls, unmatched results, malformed JSON or missing/mismatched model identity yield `not_verified`.
- Each initial/model-change epoch selects its own model-specific gate. A successful matching gate-read toolResult must precede the assistant record containing that epoch's first task action. Calls in one assistant batch have no internal chronology. A prior epoch's completed read carries forward only for the same selected gate path.
- Fallback is reported as `model_fallback` with the native chain, not as an automatic receipt mismatch. The receipt's actual model and authoritative gate must equal the final epoch. A late/missing/failed/batched gate read is `gate_read_after_work`, `violated`; later revalidation does not erase it.
- Caller/child `gate_paths_read` and supplied ordinals remain unverified claims. They never produce `evidenced`. Undeclared/legacy output stays informational with unchanged exit behavior.
- Core dispatches have no correction boundary. For a missing, invalid or unacceptable return, main prepares the same work under a new dispatch ID, stores its boundary and claim record and submits `claim` with `{boundary,claim}` directly. No arm, terminal or non-delivery step is required while a claim is held. Without one, use normal arm then claim. Replacement closes the old attempt as `not_delivered`, or `not_started` only for the exact claim's vetoed native chain, without a return, acceptance or delivery receipt. Integrated code and its Git receipt stay; unintegrated bytes are not imported. Missing delivery creates no debt, pass or unit closure. Debt still follows a real integrated failure or withdrawal of a settling delivery. Optional `non-delivery` needs `attempt_id` and `reason_ref` without a terminal. A veto closes itself without a return or charge; a crash after the veto file uses the same exact-claim rule. Repeat an unclaimed arm only for the same work with fresh evidence; a debt remediation repeats exactly its `debt_refs` under the [remediation rules](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#integration-debt-and-remediation). An open attempt with a terminal needs `reconcile-snapshot` before finalization; an already `integrated/no_delta` reviewer finalizes directly. The legal BLOCKED route through `recovery_resolution` remains for `not_started` and `not_delivered`, reviews included.
- [Ceiling warnings](../../orchestration/contracts/RUNTIME_CONTRACT.md#ceiling-warnings) stay in operation results, not returns or acceptance evidence. Main relays a new warning verbatim with the affected work and continues without waiting. Re-reading the same attempt or transition does not repeat it. TESTING warns only on the transition opening a new cycle, not on `inspect` or BLOCKED resume. Warnings prove no testing or review.
- Replacement starts at current HEAD with a fresh baseline, workspace and reservation. The old child may still run; inspect its workspace and `git diff`. Its start, terminal and handback callbacks return `{"late": true}` and write no state, snapshot, marker or evidence file. Match callbacks to the original attempt and claim, never the slot.
- A [successor correction](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#successor-correction) remains a user-decided append-only invalidation. It never edits the original return; the next delivery needs a new ordinary attempt. Preflight cannot be repaired after the fact. An unavailable transcript after terminal proves no delivery but does not prevent same-work replacement.
- Impact paths and CLI changed-file arguments are exact, never trimmed. C0/DEL yields `<field>[<index>]: control character U+XXXX`; existing absolute/traversal/symlink/case-alias checks remain.

- Native observation distinguishes known instruction-discovery-only semicolon glob patterns from mixed task-source discovery. Duplicate same-model initialization before work without fallback is not a new epoch; an empty late response from the prior failed provider before the fallback's first task action does not prove work. Other actual-model mismatches remain unverified. Missing non-gate tool arguments count as work, not proof of a gate read.
- Authoritative source resolution and execution-plan build compare the approved paths with the dispatch baseline under trusted plan controls. That delta must equal the committed delta and every declared list; no list defines the scope. The builder emits only `execute` decisions. Projection loading may hash supplied retained verification source bytes instead of current disk bytes; the pinned source SHA still must match. No source hash proves semantic projection fidelity.

## Reasons and decisions

Configured model and actual execution model can differ. The evidence must prove each epoch's gate ordering, not merely report a later successful read. DEC-008–009 define the exact boundary.

## Known pitfalls

The sanitized fallback fixture is metadata-only supporting evidence, not an installed runner attestation. A gate read batched with the first action is late. Same canonical session path survives content appends/rewrites; canonical path identity is not content attestation.

## Entry points

After native terminal, the orchestrator runs:

```sh
python .agents/scripts/capture_context_observation.py --root . --workflow-id <workflow> --boundary <boundary-file> --session-file <native-session-jsonl> --output .agents/orchestration/runtime/<workflow>-evidence/context-observation.json
python .agents/scripts/check_result_contract.py --root . --dispatch <dispatch-record> --result <return-file> --boundary-evidence <boundary-evidence> --context-observation .agents/orchestration/runtime/<workflow>-evidence/context-observation.json
```

Use the digest-pinned observation for the independent checker, not as a `finalize-return` input. Finalization accepts only `boundary`, `return`, `ordinary_evidence` and the required `review_report`. Do not supply a synthetic transcript or have the child capture its own observation. `capture_context_observation.py` parses native metadata; `check_result_contract.py` checks dispatch/lifecycle/receipt relationships. `impact_handoff_normalization.py` and `build_test_execution_plan.py` preserve exact path transport. These scripts live under `.agents/scripts/`.

## Not yet surveyed

Installed runtime acceptance and release are separately authorized. Non-cooperating same-OS evidence tampering is outside the hook's security claim.

Source-delta review at [`3d12569`](https://github.com/chiendao1808/self_agents/commit/3d12569c9918861fec68c4692475c36cda099a18): static review of changes to the indexed sources since the previous substantive document commit; no installed acceptance, test pass or release approval is inferred.

## Change history

- [Returns judged once, no stored normalized envelope](../../plans/2026-12-26-guard-simplification-s6/).
- [Source delta limited to the approved paths, no result reuse](../../plans/2026-12-26-guard-simplification-s5/).
- [Warning-only attempt, review and TESTING results without evidence changes](../../plans/2026-12-26-guard-simplification-s3/).

- [Veto self-closure, terminal-free non-delivery and exact terminal reconciliation](../../plans/2026-12-26-guard-simplification-s2/).

- [Same-work replacement without missing-return debt or late callback writes](../../plans/2026-12-26-guard-simplification-s2/).
- [Single-CAS core return acceptance and retained normalization](../../plans/2026-12-26-guard-simplification-s2/).

- [Non-delivery, integration debt and successor correction kept distinct from delivered returns](../../plans/2026-12-20-sessionless-phase2/).

- [Retired Harness/S indexing, correction and R0 harness rules; S/Harness records fail closed](../../plans/2026-12-20-sessionless-phase2/).

- [Attempt attribution and child evidence](../../plans/2026-12-19-sessionless-workflow-authority/).

- [Separated S indexing and rejection from ordinary evidence](../../../.agents/plans/2026-12-16-retire-b-f/).

- Added model-epoch context observations and exact-path diagnostics: [approved implementation plan](https://github.com/chiendao1808/self_agents/blob/5f450355a524fa38ec27f15dbbf7fe57792ecd81/.agents/plans/2026-12-01-harness-runtime-blockers/implementation-plan.md).

- Parent implementation decision: same-instance correction is limited to mutation boundaries. Review boundaries lack a pinned mutation baseline/allowed paths and refuse `correction_not_applicable_review_boundary`; existing review/rejected-return routes remain unchanged. No reviewer schema extension was approved.
