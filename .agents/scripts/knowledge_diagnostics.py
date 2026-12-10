"""Read-only operator guidance for existing v6 validation and publication failures.

This is a presentation projection, never a receipt or a retry grant. The
original exception/finding and operation_outcome remain authoritative. Do not
parse prose to infer lifecycle, publication, or external execution facts.
"""

# These are exact checker codes, not message substring heuristics.
PLAN_CORRECTIONS = {
    "planning_trace_invalid": (
        "correct_planning_trace",
        "Owner declarations, approved coverage, stage/role/path ownership and retained trace must agree.",
        "Correct the named owner artifact in its authorized planning window, then rebuild scope/plan evidence and obtain required approval."),
    "execution_unit_projection_invalid": (
        "correct_execution_unit_projection",
        "Exact declared unit/task/change/path ownership and supported dependency/staging policy required.",
        "Review the approved unit declaration and dependency mapping; use the existing plan revision and approval route."),
    "plan_controls_invalid": (
        "correct_planning_controls",
        "Canonical planning controls must match the authorized registration, revision and scope.",
        "Inspect the current planning window and control snapshot; correct only through the authorized planning/revision route."),
    "scope_exceeds_approval": (
        "correct_dispatch_scope",
        "Requested writable paths must be a subset of the applicable role-specific approved scope.",
        "Remove unapproved paths or obtain explicit scope reapproval before a new admission check."),
}

STAGE_GUIDANCE = {
    "candidate_stage_evidence_invalid": (
        "inspect_current_stage_evidence",
        "Canonical report, manifest, input dependencies and actual return must agree with the exact stage/cycle.",
        "Inspect the named evidence and current claim. Correct only under existing artifact authority or use the supported recovery route."),
    "tester_delivery_changed": (
        "reconcile_current_tester_delivery",
        "Report and dependency bytes must match the validated delivery at the publication boundary.",
        "Retain the exact cycle and claim; reconcile the current delivery and any prepared/committed evidence before considering repair."),
    "core_finalization_conflict": (
        "reconcile_finalization_journal",
        "Prepared journal, original request and state preimage must agree.",
        "Inspect retained journal and current runtime state; use exact replay or the existing hold/recovery route. Never rewrite a prepared journal."),
    "evidence_unusable": (
        "inspect_immutable_evidence",
        "An exact permitted evidence reference with matching bytes and digest is required.",
        "Inspect the original reference and retained snapshot; do not repoint or rehash a different artifact as a repair."),
}

DELIVERY_GUIDANCE = {
    "missing_canonical_report": (
        "Canonical report exists for the current phase and cycle.",
        "Inspect the current invocation; obtain its actual report under the same claim, or use existing recovery."),
    "canonical_report_cycle_mismatch": (
        "Report cycle token equals the current cycle token.",
        "Find the report of this exact cycle. Do not relabel another cycle's report."),
    "canonical_report_phase_mismatch": (
        "Delivery uses the canonical report kind for the current tester phase.",
        "Inspect the current phase and report kind; do not substitute PRE and POST reports."),
    "canonical_report_slot_mismatch": (
        "Runtime report slot equals the canonical current-cycle target.",
        "Inspect the slot registration and exact report; use only the existing authorized artifact allocation route."),
    "missing_pre_manifest_ref": (
        "A ready PRE report references its actual canonical baseline manifest.",
        "Locate the actual baseline manifest and correct the report only under the current claim and supported repair route."),
    "pre_manifest_ref_mismatch": (
        "PRE report manifest reference equals the current registered manifest slot.",
        "Inspect the registered manifest and report; do not adopt an alternate alias."),
    "missing_pre_manifest": (
        "The registered PRE baseline manifest exists and passes its evidence checks.",
        "Restore actual manifest evidence for this claim or use existing staged recovery; never synthesize baseline readiness."),
    "tester_delivery_invalid": (
        "The report and all required dependencies pass the existing stage validator.",
        "Inspect the validator detail and current cycle; use existing correction or recovery only if independently eligible."),
}


def plan_correction_action(code):
    row = PLAN_CORRECTIONS.get(code)
    return row[0] if row else None


def guidance(finding, outcome=None, *, operation=None, details=None):
    """Describe observed failure and a safe next investigation, not a command."""
    outcome = outcome or {}
    details = details or {}
    code = finding.get("code", "input_unreadable")
    row = PLAN_CORRECTIONS.get(code) or STAGE_GUIDANCE.get(code)
    expected = details.get("expected", finding.get("expected"))
    if expected is None:
        expected = row[1] if row else "The existing operation's input and evidence constraints must be satisfied."
    action = outcome.get("action") or (row[0] if row else "inspect_operation_evidence")
    next_step = row[2] if row else "Inspect the reported field and operation evidence before any further action."
    retry_type = "inspect_then_reconcile"
    if code in PLAN_CORRECTIONS:
        retry_type = "revalidate_after_authorized_correction"
    if row and action=="inspect_operation_evidence":
        action=row[0]
    if outcome.get("publication_outcome") == "committed":
        action = "reconcile_committed_publication"
        next_step = "Reload the committed state and reconcile cleanup/acknowledgment. Do not repeat the committed action."
        retry_type = "reconcile_committed_only"
    elif outcome.get("successor_requires_explicit_approval") is True:
        action = "successor_reapproval"
        next_step = "Inspect the initial registry conflict and obtain explicit successor approval; do not create a successor automatically."
        retry_type = "explicit_successor_reapproval"
    elif outcome.get("failure_boundary") == "publication_or_cleanup" or outcome.get("publication_retry_stop"):
        action = outcome.get("action", "reconcile_publication")
        next_step = "Reconcile the exact state, journal and owner/claim before any retry. Do not assume execution or publication did not occur."
        retry_type = "hold_and_reconcile"
    elif code == "state_precondition_mismatch":
        next_step = "Reload canonical runtime state and reconcile the original invocation and publication evidence."
        retry_type = "reload_and_reconcile"
    elif code.startswith("request_field_"):
        next_step = "Build a corrected request from explicit values or exact evidence using the existing request builder/preflight."
    elif code == "core_finalization_conflict":
        retry_type = "exact_replay_or_hold"
    elif code == "evidence_unusable":
        retry_type = "inspect_retained_evidence"
    return {
        "code": code, "operation": operation,
        "field": details.get("field", finding.get("path")),
        "expected": finding.get("expected_state_sha256",expected),
        "observed": details.get("observed", finding.get("observed_state_sha256", finding.get("detail"))),
        "current_state": finding.get("current_state"),
        "action": action, "next_step": next_step, "retry_type": retry_type,
        "retry_safe": False, "transition_authorized": False,
    }


def delivery_guidance(code):
    expected, next_step = DELIVERY_GUIDANCE[code]
    return {"expected_constraint": expected, "action": next_step,
            "retry_type": "same_cycle_evidence_or_guarded_recovery",
            "retry_safe": False, "transition_authorized": False}
