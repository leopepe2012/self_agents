# VP-006 PRE baseline: verified evidence source existence

This is a focused `PRE_IMPLEMENT_TESTING` baseline for the review finding CR-001. It preserves the earlier PRE report and does not claim final verification.

```yaml
status: ready
workflow_id: implementer-bootstrap-20261018
phase: PRE_IMPLEMENT_TESTING
case_ids: [VP-006]
baseline_required: true
execution_plan: evidence/vp006-missing-source-pre-execution-plan.json
execution_evidence: evidence/vp006-missing-source-pre-execution.json
test_id: test_runtime_compatibility_audit.RuntimeCompatibilityAuditTests.test_verified_bootstrap_with_missing_local_evidence_source_is_rejected
command: >-
  PYTHONPATH=.agents/tests python .agents/scripts/run_scoped_tests.py
  --plan .agents/plans/2026-10-18-implementer-bootstrap/evidence/vp006-missing-source-pre-execution-plan.json
  --group vp006-verified-evidence-source-existence
  --output .agents/plans/2026-10-18-implementer-bootstrap/evidence/vp006-missing-source-pre-execution.json
exit_code: 1
observation: expected_red
reason: behavioral_mismatch
diagnostic: >-
  The fixture changed the verified OMP evidence.source to a workspace-relative
  missing JSON file. The current audit returned exit code 0, so the planned
  source-existence guard is not implemented yet.
snapshot_match: true
selector_validation: passed
```

The assertion is intentionally narrow: the production audit must reject a verified local evidence source that is missing or outside the workspace. The existing fixture copies the manifest-declared evidence source when it is present, so the current and versioned source paths remain valid fixtures after the implementer updates the manifest.

Test-only change:

- `.agents/tests/test_runtime_compatibility_audit.py` — dynamic fixture copy for the manifest-declared local evidence source and one VP-006 negative method.
- Current test-source SHA-256: `57472795a084b79058136e774d62b8ee1bdde68fa666c2b66c2047100869671c`.

The ignored prior PRE artifacts remain unchanged. Final testing must rerun this exact method after the audit and manifest remediation, with a fresh post-change snapshot.
