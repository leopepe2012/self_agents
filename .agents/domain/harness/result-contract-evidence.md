# Result contract evidence

## Purpose

Distinguish a child's schema-valid context receipt from independent evidence that its model-selected project gate completed before work, including across fallback epochs.

## Business rules and invariants

- Default and Harness finalization use ordinary indexes. S alone protects provisional candidates and immutable delivery revisions. A rejected return retains mismatch evidence, never a successful receipt. The compatibility diagnostic `Protected indexing requires pinned B2 profile` names a retired profile. The gate actually requires S.
- `local_legacy_ref` still checks implementation and remediation report membership. The selector uses the current delta, not a planner-specific mutation receipt. Static fingerprints and witnesses do not authorize cross-instance reuse.

- Harness dispatch records require `receipt_policy: model-gate/v1` and `agent_config`. Declared dispatches never downgrade to legacy.
- Capture only after the original attempt's admission, start and terminal agree with its boundary, claim and child. `session_sha256` identifies the canonical child session path; `session_digest` hashes transcript bytes. Neither grants authority to a main. Preserve metadata and digests, not message bodies. Unknown lifecycle, a late callback on an interrupted attempt or another child's transcript cannot certify a return.
- Follow the last record's parent lineage. A later abandoned branch containing tool use is ambiguous. Duplicate calls, unmatched results, malformed JSON or missing/mismatched model identity yield `not_verified`.
- Each initial/model-change epoch selects its own model-specific gate. A successful matching gate-read toolResult must precede the assistant record containing that epoch's first task action. Calls in one assistant batch have no internal chronology. A prior epoch's completed read carries forward only for the same selected gate path.
- Fallback is reported as `model_fallback` with the native chain, not as an automatic receipt mismatch. The receipt's actual model and authoritative gate must equal the final epoch. A late/missing/failed/batched gate read is `gate_read_after_work`, `violated`; later revalidation does not erase it.
- Caller/child `gate_paths_read` and supplied ordinals remain unverified claims. They never produce `evidenced`. Undeclared/legacy output stays informational with unchanged exit behavior.
- Harness resolution and correction require independent `evidenced` context. Preflight cannot be corrected after the fact. A completed certain invalid-preflight return can resolve uncorrectable; an unavailable transcript after terminal remains held, not interruptible.
- Impact paths and CLI changed-file arguments are exact, never trimmed. C0/DEL yields `<field>[<index>]: control character U+XXXX`; existing absolute/traversal/symlink/case-alias checks remain.

- Native observation distinguishes known instruction-discovery-only semicolon glob patterns from mixed task-source discovery. Duplicate same-model initialization before work without fallback is not a new epoch; an empty late response from the prior failed provider before the fallback's first task action does not prove work. Other actual-model mismatches remain unverified. Missing non-gate tool arguments count as work, not proof of a gate read.
- Correction observation mirrors native path resolution without following symlinks: read/grep/glob/find/ls and write/edit only to the allowed canonical regular-or-absent in-worktree refs are accepted by the correction execution check; forbidden actions give `correction_execution_forbidden`. Successful gate ordering is still independently required.
- Mutation-delta capture, authoritative source resolution and execution-plan build use trusted plan controls and the immutable baseline frontier when comparing workspace digests. Exact delta and digest checks remain mandatory. Projection loading may hash supplied retained verification source bytes instead of current disk bytes; the pinned source SHA still must match. No source hash proves semantic projection fidelity.

## Reasons and decisions

Configured model and actual execution model can differ. The evidence must prove each epoch's gate ordering, not merely report a later successful read. DEC-008–009 define the exact boundary and DEC-013 separately restricts correction tool use.

## Known pitfalls

The sanitized fallback fixture is metadata-only supporting evidence, not an installed runner attestation. A gate read batched with the first action is late. Same canonical session path survives content appends/rewrites; canonical path identity is not content attestation.

## Entry points

After native terminal, the orchestrator runs:

```sh
python .agents/scripts/capture_context_observation.py --root . --workflow-id <workflow> --boundary <boundary-file> --session-file <native-session-jsonl> --output .agents/orchestration/runtime/<workflow>-evidence/context-observation.json
python .agents/scripts/check_result_contract.py --root . --dispatch <dispatch-record> --result <return-file> --boundary-evidence <boundary-evidence> --context-observation .agents/orchestration/runtime/<workflow>-evidence/context-observation.json
```

Pass the digest-pinned observation pointer to core resolution/correction. Do not supply a synthetic transcript or have the child capture its own observation. `capture_context_observation.py` parses native metadata; `check_result_contract.py` checks dispatch/lifecycle/receipt relationships. `impact_handoff_normalization.py` and `build_test_execution_plan.py` preserve exact path transport. These scripts live under `.agents/scripts/`.

## Not yet surveyed

Installed runtime acceptance and release are separately authorized. R0 strict harness behavior is staged with enrollment off; old unprofiled workflows do not gain strict admission. Non-cooperating same-OS evidence tampering is outside the hook's security claim.

Source-delta review at [`3d12569`](https://github.com/chiendao1808/self_agents/commit/3d12569c9918861fec68c4692475c36cda099a18): static review of changes to the indexed sources since the previous substantive document commit; no installed acceptance, test pass or release approval is inferred.

## Change history

- [Attempt attribution and child evidence](../../plans/2026-12-19-sessionless-workflow-authority/).

- [Separated S indexing and rejection from ordinary evidence](../../../.agents/plans/2026-12-16-retire-b-f/).

- Added model-epoch context observations and exact-path diagnostics: [approved implementation plan](https://github.com/chiendao1808/self_agents/blob/5f450355a524fa38ec27f15dbbf7fe57792ecd81/.agents/plans/2026-12-01-harness-runtime-blockers/implementation-plan.md).

- Parent implementation decision: same-instance correction is limited to mutation boundaries. Review boundaries lack a pinned mutation baseline/allowed paths and refuse `correction_not_applicable_review_boundary`; existing review/rejected-return routes remain unchanged. No reviewer schema extension was approved.
