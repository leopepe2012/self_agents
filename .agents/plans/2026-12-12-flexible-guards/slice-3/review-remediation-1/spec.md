# Slice 3 review remediation 1 — acceptance

[Implementation](implementation-plan.md) · [Tasks](tasks.md) · [Verification](verification-plan.md)

Repair only the nine accepted findings in the [cycle 1 review](../../../../orchestration/runtime/wf-review-flexguard-s3-20261213-evidence/handoffs/review-report-cycle1.md), against the [intake](../../../../orchestration/runtime/wf-review-flexguard-s3-20261213-evidence/handoffs/review-intake.md) working tree. This standalone review does not resume the cancelled feature. Local REQ/VP IDs belong only to this package; REM names the finding requirement. AC and DEC references below are to the unchanged [slice spec](../spec.md), [revision 4 decisions and guard table](../implementation-plan.md) and [slice verification](../verification-plan.md). No upstream expectation changes.

```json
{
  "planning_trace_version":1,
  "requirements":[
    {"id":"REQ-001","disposition":"change_required","acceptance":"REM-001 / CR-001 / AC-003: Publication and independent retained replay resolve all four causal proofs within the workflow and verify bytes before separating roots. Missing, foreign or changed proof cannot create authority; shared evidence cannot support independence."},
    {"id":"REQ-002","disposition":"change_required","acceptance":"REM-002 / CR-002 / AC-004/006/010/014: A proven completed parent with settled correction children may continue or obtain a grant on its own frontier without losing its claim. Preserve the original boundary, verify subsequent head chronology and reject live, unsettled, uncertain or unrelated work."},
    {"id":"REQ-003","disposition":"change_required","acceptance":"REM-003 / CR-003 / AC-005/009/010: An accepted corrective predecessor does not veto an exact approved S increase at verified workflow exhaustion. Preserve spend, immutable policy, existing B3 restrictions and inert identical replay."},
    {"id":"REQ-004","disposition":"change_required","acceptance":"REM-004 / CR-004 / AC-014: Earlier sealed corrections remain verifiable from exact retained snapshots when a later cycle replaces the canonical report. Reject changed or mismatched retained proof and wrong current selection."},
    {"id":"REQ-005","disposition":"change_required","acceptance":"REM-005 / CR-005 / AC-011/012: Require all implied debt in state, exactly equal in content and order to independently verified decisions. Require corresponding terminal report and literal approvals, even if cached debt is omitted. Preserve raw results and mandatory gates."},
    {"id":"REQ-006","disposition":"change_required","acceptance":"REM-006 / CR-006 / AC-005/014: Changed S sealed bytes require the matching committed correction child. Count that correction once, never again on publication or replay. Ordinary B2 equivalent redelivery remains available."},
    {"id":"REQ-007","disposition":"change_required","acceptance":"REM-007 / CR-007 / AC-007/008/009/010: Show all simultaneous stops for the proposed slot and purpose. Refuse incomplete grants; one exact vector clears all applicable constraints including reserved and proposed costs without increasing unrelated limits."},
    {"id":"REQ-008","disposition":"change_required","acceptance":"REM-008 / DOC-001 / AC-012: All three delivery models require actual PRE report and manifest for baseline_ready. Only tests_passed and review_accepted allow effective deferral routing with their mandatory execution or review."},
    {"id":"REQ-009","disposition":"change_required","acceptance":"REM-009 / DOC-002 / AC-004/005/008: Runtime and recovery guidance distinguish E release from retained D and original purpose spend. An I/N replacement adds workflow spend, not another C/root correction."}
  ]
}
```

Preserve DEC-001..008, unprofiled, B-family, F, Harness and pinned v5, the F/S hold and `S_PROFILE_WRITER_ENABLED=False`. No new dependencies, wire contracts, migration, release, config changes, checkout changes or lifecycle-wide certification. Keep existing unrelated edits. No product questions. Under the [standalone review state model](../../../../orchestration/wf_code_review/state-model.md), approval leads directly to REMEDIATION and compile, then final TESTING (including detecting-check creation) and independent re-review. PRE is legacy-resume only; actual PRE evidence inside the workflows under test remains mandatory. Neither the review nor this plan waives the open [feature evidence debt](../../../../orchestration/runtime/wf-feat-flexguard-s3d-20261213-evidence/handoffs/outcome-handoff.md).
