# Slice 3b — CR-003 remaining live-observation failures

Approval candidate for `wf-review-flexguard-s3b-cr003-20261215`. [Brief](../../../orchestration/runtime/wf-review-flexguard-s3b-cr003-20261215-evidence/001-review-brief.md) · [Accepted finding](../../../orchestration/runtime/wf-review-flexguard-s3b-cr003-20261215-evidence/002-diff-review-report.md) · [Triage](../../../orchestration/runtime/wf-review-flexguard-s3b-cr003-20261215-evidence/003-triage-decision.json) · [Change map](implementation-plan.md) · [Tasks](tasks.md) · [Verification](verification-plan.md)

This package narrows [slice-3b-review:REQ-003](../slice-3b-review/spec.md), [its DEC-001 and CHG-003](../slice-3b-review/implementation-plan.md) and [its VP-003](../slice-3b-review/verification-plan.md) to the [remaining defect](../../../orchestration/runtime/wf-review-flexguard-s3b-20261214-evidence/022-re-review-3-report.md). Local IDs start anew. The checker is now explicitly requested in scope. Registry coverage alone missed live target decoding, filesystem failures and settlement's first dispatch read. The defect loses recovery guidance; it is not evidence of an authorization bypass.

```json
{
  "planning_trace_version":1,
  "requirements":[
    {"id":"REQ-001","disposition":"change_required","acceptance":"CR-003: classify verified S live candidate, registry, accuracy, target and snapshot failures at the operation, including early settlement. Preserve checker errors; map raw live decode/I/O to input_unreadable with original detail, path and cause. Preserve earlier observation facts; never infer origin from traceback or text."},
    {"id":"REQ-002","disposition":"change_required","acceptance":"CR-003: after same-intent writer acceptance, an approved earlier implementation unit or its verified POST repair gets the read-only post_writer_knowledge_debt assessment on applicable prepare/arm, claim, settlement and outstanding recovery surfaces. Keep both recovery keys equal, original issue, evidence, actual preflight status and safe options. No state or authority change."},
    {"id":"REQ-003","disposition":"change_required","acceptance":"CR-003: keep request, authority, scope, control, Git and immutable-evidence admission failures plain and untagged. Preserve legacy, unprofiled, B, F, Harness, standalone and historical behavior, exception types, codes, first refusal and writer hold."},
    {"id":"REQ-004","disposition":"change_required","acceptance":"CR-003: runtime contract, capability documentation and affected comments agree on classified failures, exclusions, evidence and stop-only behavior."},
    {"id":"REQ-005","disposition":"verification_only","acceptance":"CR-003: obtain fresh detecting evidence on real armed recovery and settlement, negative controls and final-byte regressions. Account separately for predecessor CR-005 / VP-009 matching-revision CI; unavailable evidence is not a pass."}
  ]
}
```

## Decisions for approval

- **DEC-001 — origin and error identity.** Classify only the live operations in the change map. Re-raise existing `CheckError` with unchanged code, `str(exc)`, path, exit code and cause. For a raw live `UnicodeDecodeError` or `OSError`, use `CheckError` code `input_unreadable`, detail exactly `str(exc)`, workspace-relative path in `.path`, exit 2 and chain the original exception. Keep the public observation error `{code, detail}`; do not prepend a path or invent a code. Registry decode stays `index_malformed`.
- **DEC-002 — explicit, inactive by default.** Core supplies internal keyword-only observation context only for verified S logical preflight/result or the corresponding S settlement comparison. No CLI, Namespace, schedule-only or `flex_profile` opt-in. Keep the existing post-writer eligibility gate; classification is not authorization.
- **DEC-003 — preserve partial facts.** On a later failure retain the ordered findings and pending rows actually collected plus the original error. Status is `failed` for findings beyond pending, otherwise `pending` for pending rows, otherwise `unavailable`; never `clean` on failure. Deduplicate obligations as today, including real retained preflight debt; no synthetic target, rollback or pending rows. A clean preflight stays separately clean on result failure.

## Limits and questions

Retain all inherited slice-3b and slice-3b-review changes on `0cf97798bf24f0e132287157567f65ee72d81f01` (004-planner-baseline.json). Never touch `.omp/config.yml`; `S_PROFILE_WRITER_ENABLED` stays False. No catch-all `Exception`, schema change, second writer, waiver, automatic retry, grant, unlock, release, migration, commit or CI dispatch. No other finding reopened. Blocking questions: none. Remediation requires explicit approval of the exact task paths and decisions; unavailable CI is a non-blocking evidence gap for this review, not release clearance.
