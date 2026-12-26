"""Staged v6 core boundary primitives; orchestrator-owned evidence, not native attestation.

All operations return proposed state fragments. The caller must persist with a
single-writer compare-and-replace before dispatch or transition. No child is run.
"""
from __future__ import annotations

import argparse
import copy
import re
from contextlib import contextmanager
from contextvars import ContextVar

from check_knowledge_targets import (
    CheckError, canonical_digest, capture_v2_baseline, changed_paths_v2,
    digest_bytes, evidence_bytes, evidence_json, evidence_membership_pass, ignored_runtime_ref, load_intent,
    no_classification, reconcile_intent, scope_matches_intent, strict_v6_git_boundary, strict_json,
)
from knowledge_bootstrap import verify_default_policy
from knowledge_projection import (RECEIPT_CONTRACT, SETTLEMENT_CONTRACT, SUCCESSOR_CONTRACT, attempt_budget,
                                  corrected_records, effective_works, fold, has_envelope, progress_blockers,
                                  publication_frontier, recompute_correction, spent, transition_seqs)
import knowledge_worktree as worktree
from workflow_definition import requires_default, TERMINAL, reject_retired_knowledge
from check_result_contract import build_report, dispatch_problems, extract_payload, registry_problems, match_row, Refusal

MUTATION = "knowledge-core-boundary/v1"
REVIEW = "knowledge-core-review-boundary/v1"
RESOLUTION = "knowledge-core-resolution/v1"
ROLES = {"PREPARE_CODEBASE": "implementer", "PRE_IMPLEMENT_TESTING": "tester",
         "IMPLEMENTATION": "implementer", "TESTING": "tester", "REMEDIATION": "implementer"}
PASS = {"passed", "enabled_no_capture_required", "not_enabled"}
PREFIX = ".agents/orchestration/runtime/"


def reject(message):
    raise CheckError("core_boundary_invalid", message)


QUARANTINED = "Quarantined evidence is never read or reused"
_QUARANTINE = ContextVar("knowledge_core_quarantine", default=frozenset())


@contextmanager
def quarantine_scope(refs):
    """Candidate checks of a quarantining successor (contract damaged-data-and-recovery-anchor).

    Inside the scope a read of a quarantined ref stops with `QUARANTINED` instead of verifying
    damaged bytes; the caller decides which of its checks may end there. Every other read stays strict.
    """
    token = _QUARANTINE.set(frozenset(refs))
    try:
        yield
    finally:
        _QUARANTINE.reset(token)


def _refuse_quarantined(value):
    if value["ref"] in _QUARANTINE.get():
        raise CheckError("evidence_quarantined", f"{QUARANTINED}: {value['ref']}", value["ref"])


def check_pointer_identity(root, workflow, value, *, historical=False):
    """Check pointer shape and ownership/path admission, not content integrity."""
    if (not isinstance(value, dict) or set(value) != {"ref", "sha256"}
            or not isinstance(value["ref"], str) or not isinstance(value["sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", value["sha256"])
            or not value["ref"].startswith(PREFIX + workflow + "-evidence/")):
        reject("Invalid immutable workflow evidence pointer")
    if not historical:
        ignored_runtime_ref(root, workflow, value["ref"])


def pointer(root, workflow, value, *, json=True, historical=False):
    check_pointer_identity(root, workflow, value, historical=historical)
    _refuse_quarantined(value)
    return (evidence_json if json else evidence_bytes)(root, value["ref"], value["sha256"])


def approved_scope(state):
    approval = state.get("approval")
    if not isinstance(approval, dict):
        reject("Missing ordinary approval")
    paths = set()
    for key in ("approved_scope", "approved_verification_scope",
                "approved_remediation_scope", "approved_remediation_verification_scope"):
        values = approval.get(key, [])
        if not isinstance(values, list) or not all(isinstance(p, str) and p for p in values):
            reject("Expected exact approved path list: " + key)
        paths.update(values)
    return paths


def context(root, state):
    if not requires_default(state) or state.get("current_state") in TERMINAL:
        reject("Core operation requires live v6 delivery candidate")
    policy = verify_default_policy(root, state)
    k = state["execution"]["project_knowledge"]
    reject_retired_knowledge(k)
    if "native_guard" in k or "native_adoption_ref" in k:
        reject("Core/native boundary owners must remain separate")
    if k.get("plan_control_window"):
        reject("Outstanding planner window blocks core operation")
    workflow = state["workflow_id"]
    if not isinstance(k.get("results"), list):
        reject("Missing ordered result lineage")
    # load_intent itself reads exact bytes through evidence_json (SHA-256,
    # strict JSON) and validates the receipt. The separate pointer reader
    # used to repeat that same read; keep its path/ownership admission first.
    check_pointer_identity(root, workflow, k["intent"])
    _refuse_quarantined(k["intent"])
    intent = load_intent(root, k["intent"]["ref"], k["intent"]["sha256"], workflow)
    checked = scope_matches_intent(root, intent, current=True)
    if checked is None or checked["policy_digest"] != k["policy"]["sha256"] or intent["policy_snapshot"] != policy:
        reject("Strict checked scope and pinned policy are mandatory")
    plan = pointer(root, workflow, k["plan_check"])
    from knowledge_plan_contract import verify_live_plan
    verify_live_plan(root,k,plan,checked)
    from knowledge_plan_trace import verify_retained as verify_planning_trace
    verify_planning_trace(root,plan,state=state)
    verification=plan.get("verification_revision_identity")
    if verification and verification["original"]["ref"]!=state["artifacts"].get("verification_plan"):
        reject("Approved verification identity differs from authoritative artifact")
    approval = state["approval"]
    paths = approved_scope(state)
    if (approval.get("status") not in ("approved", "granted")
            or plan.get("workflow_id") != workflow
            or plan.get("outcome") not in PASS or plan.get("findings") != []
            or plan.get("policy_digest") != k["policy"]["sha256"]
            or plan.get("scope_check") != {"ref": intent["scope_check_ref"], "sha256": intent["scope_check_digest"]}
            or any(plan.get(key) != intent[key] for key in ("plan_ref", "plan_digest", "planned_paths", "previous_intent_digest"))
            or (plan.get("outcome") == "not_enabled") == intent["enabled"]
            or approval.get("knowledge_approval_ref") != intent["approval_ref"]
            or intent["approval_ref"] == "candidate-only" or paths != set(intent["planned_paths"])
            or state["artifacts"].get("implementation_plan") != intent["plan_ref"]):
        reject("Checked plan, approval, scope and intent disagree")
    from knowledge_execution_units import verify_retained, verify_staging_plan, verify_live_unit_revision
    verify_retained(root, plan, approval)
    verify_live_unit_revision(root,state,plan,intent,checked)
    if plan.get("unit_staging_candidate"):
        verify_staging_plan(plan, checked, evidence_bytes(root,plan["plan_ref"],plan["plan_digest"]))
    if "staging_amendments" in k:
        from knowledge_staging_schedule import read_chain
        read_chain(root,state)
    return k, intent, workflow


def closed(root, workflow, k, *, historical=False):
    with evidence_membership_pass():
        return _closed(root, workflow, k, historical=historical)


def _closed(root, workflow, k, *, historical=False):
    def read(value, *, json=True):
        return pointer(root, workflow, value, json=json, historical=historical)
    history = k.get("boundary_history", [])
    if not isinstance(history, list):
        reject("Invalid boundary history")
    records = []
    seen = set()
    for ref in history:
        entry = read(ref)
        version=entry.get("contract")
        if version!=RESOLUTION or entry.get("workflow_id")!=workflow:
            reject("Invalid resolution lineage")
        boundary = read(entry["boundary"])
        if (boundary.get("workflow_id") != workflow or boundary.get("contract") not in (MUTATION, REVIEW)
                or boundary["dispatch_id"] in seen or entry.get("dispatch_id") != boundary["dispatch_id"]):
            reject("Repeated or mismatched boundary resolution")
        seen.add(boundary["dispatch_id"])
        if "retry_reservation" in boundary:
            reject("Retired retry reservation in boundary")
        if entry.get("outcome") not in ("accepted", "failed", "not_started", "interrupted"):
            reject("Invalid boundary resolution outcome")
        # Retired profile result lineage (candidate, disposition, delivery revision,
        # infrastructure exemption) has no reader; fail closed instead of ignoring it.
        if any(key in entry for key in ("result_candidate", "return_disposition", "delivery_revision",
                                        "infrastructure_evidence", "correction_lineage")):
            reject("Retired profile result lineage in resolution")
        normalized_ordinary=None
        if entry.get("return") is not None:
            from knowledge_result_lineage import normalized_projection
            normalized_ordinary=normalized_projection(root,workflow,boundary,entry,historical=historical)
        read(normalized_ordinary["ordinary_snapshot"] if normalized_ordinary else entry["diagnostic"])
        interruption = entry.get("interruption")
        if "partial_mutation" in entry or (interruption and any(key in entry for key in (
                "partial_recovery", "retained_disposition", "infrastructure_evidence"))):
            reject("Attempt interruption cannot establish restoration or infrastructure absence")
        if entry.get("partial_recovery") is not None and entry["outcome"]!="interrupted":
            reject("Partial mutation cannot be attached to an ordinary/no-start resolution")
        if entry.get("retained_disposition") is not None and entry["outcome"]!="interrupted":
            reject("Retained cancellation cannot be attached to an ordinary result")
        if entry["outcome"] == "not_started":
            diagnostic = read(entry["diagnostic"])
            if (diagnostic.get("contract") != "knowledge-core-no-start/v1"
                    or diagnostic.get("workflow_id") != workflow
                    or diagnostic.get("boundary") != entry["boundary"]
                    or diagnostic.get("dispatch_id") != boundary["dispatch_id"]
                    or diagnostic.get("outcome") != "not_started"
                    or diagnostic.get("source") not in ("cooperating-dispatch-owner","native-pre-start-veto")
                    or not isinstance(diagnostic.get("reason"), str) or not diagnostic["reason"].strip()
                    or any(entry.get(field) is not None for field in ("receipt", "return", "acceptance"))):
                reject("Invalid no-start diagnostic or fabricated result")
            native=diagnostic["source"]=="native-pre-start-veto"
            if native:
                if (entry.get("claim") is None or diagnostic.get("native_lifecycle")!=entry.get("native_lifecycle")
                        or (entry.get("native_lifecycle") or {}).get("status")!="vetoed"):
                    reject("Claimed no-start lacks exact native veto")
            elif entry.get("claim") is not None or entry.get("native_lifecycle") is not None:
                reject("Unclaimed declaration cannot close a native claim")
        elif entry["outcome"]=="interrupted":
            diagnostic=read(entry["diagnostic"])
            if (diagnostic.get("contract")!="knowledge-core-interrupted/v1"
                    or diagnostic.get("workflow_id")!=workflow or diagnostic.get("boundary")!=entry["boundary"]
                    or diagnostic.get("dispatch_id")!=boundary["dispatch_id"]
                    or diagnostic.get("native_lifecycle")!=entry.get("native_lifecycle")
                    or (not interruption and (entry.get("native_lifecycle") or {}).get("status") not in ("completed","failed","aborted"))
                    or diagnostic.get("outcome")!="interrupted"
                    or entry.get("claim") is None
                    or any(entry.get(field) is not None for field in ("receipt","return","acceptance"))):
                reject("Invalid interrupted execution diagnostic")
            if diagnostic.get("interruption") != interruption:
                reject("Interrupted attempt evidence differs")
            if any(key in diagnostic for key in ("infrastructure_evidence", "delivery_revision")):
                reject("Interrupted diagnostic carries retired profile lineage")
            if diagnostic.get("partial_recovery")!=entry.get("partial_recovery"):
                reject("Interrupted resolution differs from partial mutation diagnostic")
            if entry.get("partial_recovery"):
                from knowledge_recovery import validate_partial
                if boundary["contract"]!=MUTATION:
                    reject("Partial recovery requires mutation boundary")
                validate_partial(root,workflow,boundary,entry,entry["partial_recovery"],historical=historical)
            if entry.get("retained_disposition") is not None:
                from knowledge_recovery import verify_retained_cancel
                if diagnostic.get("retained_disposition")!=entry["retained_disposition"]:
                    reject("Interrupted retained disposition differs from diagnostic")
                verify_retained_cancel(root,workflow,boundary,entry,historical=historical)
            elif diagnostic.get("retained_disposition") is not None:
                reject("Interrupted diagnostic has uncommitted retained disposition")
        elif entry.get("return") is None or entry.get("acceptance") is None or entry.get("claim") is None:
            reject("Resolved actual dispatch lacks return/acceptance/claim")
        if entry.get("claim") is not None:
            claim = read(entry["claim"])
            if claim != {"contract": CLAIM, "workflow_id": workflow, "boundary": entry["boundary"],
                         "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}:
                reject("Historical dispatch claim differs from resolution")
        if interruption:
            from knowledge_operations import verify_interruption
            verify_interruption(root, workflow, k, boundary, entry, historical=historical)
        elif entry.get("claim") is not None or entry.get("native_lifecycle") is not None:
            from knowledge_lifecycle import verify_retained
            verify_retained(root,workflow,entry["boundary"],boundary,entry.get("claim"),
                            entry.get("native_lifecycle"),historical=historical)
            chain=entry["native_lifecycle"]
            if chain["status"]=="vetoed":
                if entry["outcome"]!="not_started":
                    reject("Native veto cannot establish an actual return")
                if diagnostic.get("reason")!=read(chain["veto"]).get("reason"):
                    reject("Historical no-start reason differs from native veto")
            if entry["outcome"]=="accepted" and entry["native_lifecycle"]["status"]!="completed":
                reject("Historical accepted result lacks completed native invocation")
        if entry["outcome"] == "accepted" and entry.get("receipt") is None:
            reject("Accepted resolution lacks receipt")
        if "receipt_ref" in entry and (boundary["contract"] != MUTATION or entry["outcome"] != "accepted"
                                       or not isinstance(entry["receipt_ref"], str)
                                       or not re.fullmatch(r"[0-9a-f]{64}", entry["receipt_ref"])):
            reject("Integration receipt link requires an accepted mutation delivery")
        if entry.get("receipt") is not None:
            receipt = read(entry["receipt"])
            if boundary["contract"] == MUTATION and (
                    receipt.get("boundary") != entry["boundary"]
                    or receipt.get("ordinary_return") != entry.get("return")
                    or receipt.get("ordinary_evidence") != entry["diagnostic"]
                    or receipt.get("ordinary_acceptance") != entry.get("acceptance")
                    or receipt.get("dispatch_claim") != entry.get("claim")
                    or receipt.get("dispatch_id") != boundary["dispatch_id"]
                    or receipt.get("intent_digest") != boundary["intent_digest"]
                    or receipt.get("ordinary_success") is not (entry["outcome"] == "accepted")):
                reject("Mutation receipt differs from immutable boundary resolution")
        if entry.get("receipt") is not None and boundary["contract"] == MUTATION:
            delivery = receipt.get("tester_delivery")
            if delivery is not None:
                # Canonical report is mutable across later cycles. Its digest
                # is checked at transition time, not replayed historically.
                if (not isinstance(delivery,dict) or set(delivery) != {"ref","sha256"}
                        or not isinstance(delivery["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",delivery["sha256"])
                        or delivery["ref"] not in (f"{PREFIX}{workflow}-evidence/pre-test-report.md",
                                                    f"{PREFIX}{workflow}-evidence/test-report.json")):
                    reject("Invalid tester delivery pointer")
        read(boundary["dispatch"])
        if entry.get("return") is not None:
            if entry.get("acceptance") is None:
                reject("Actual return lacks ordinary acceptance evidence")
            read(normalized_ordinary["raw_snapshot"] if normalized_ordinary else entry["return"],json=False)
            read(normalized_ordinary["acceptance_snapshot"] if normalized_ordinary else entry["acceptance"])
        if boundary["contract"] == MUTATION:
            read(boundary["baseline"])
            read(boundary["preflight"])
        else:
            read(boundary["readiness"])
            if "completed_review_cycle" in entry:
                if entry["completed_review_cycle"] != boundary["cycle"] + 1:
                    reject("Completed reviewer cycle differs from dispatch cycle")
                # Review report is a mutable ordinary artifact; verify its
                # pointer shape here, and actual bytes at resolve/completion.
                ref = entry.get("review_report")
                if (not isinstance(ref, dict) or set(ref) != {"ref", "sha256"}
                        or not isinstance(ref["ref"], str) or not ref["ref"].startswith(PREFIX+workflow+"-evidence/")
                        or not re.fullmatch(r"[0-9a-f]{64}", ref.get("sha256", ""))):
                    reject("Invalid completed review report pointer")
        if boundary["contract"]==MUTATION and entry.get("receipt") and "mutation_delta" in receipt:
            reject("Unsupported mutation delta pin")
        from knowledge_artifact_history import verify as verify_artifacts
        verify_artifacts(root,workflow,boundary,entry,receipt if entry.get("receipt") is not None and boundary["contract"]==MUTATION else None,historical=historical)
        records.append((boundary, entry))
    accepted = [(b["dispatch_id"], e["receipt"]) for b, e in records
                if b["contract"] == MUTATION and e["receipt"] is not None]
    if accepted != [(item["dispatch_id"], item["evidence"]) for item in k["results"]]:
        reject("Result history does not match boundary resolutions")
    return records


def latest(root, workflow, k):
    for item in reversed(k["results"]):
        value = pointer(root, workflow, item["evidence"])
        if value.get("intent_digest") == k["intent"]["sha256"]:
            return item["evidence"], value
    return None, None


def same_reconciliation(current, retained):
    """Compare all enforcement evidence, excluding only unobserved drift telemetry.

    Current core receipts intentionally do not inspect live policy. A retained
    bool (old reader) or null (new reader) is compatible only when every other
    field matches. The caller must already have verified the retained digest.
    Never use this for plans, baselines, intent, arbitrary evidence or history.
    """
    if not isinstance(current, dict) or not isinstance(retained, dict):
        return False
    if current == retained:
        return True
    if ("policy_drift" not in current or current["policy_drift"] is not None
            or "policy_drift" not in retained
            or (retained["policy_drift"] is not None and type(retained["policy_drift"]) is not bool)):
        return False
    return ({key: value for key, value in current.items() if key != "policy_drift"}
            == {key: value for key, value in retained.items() if key != "policy_drift"})


def require_pending_reservation(k,schedule,preflight,did,stage,*,boundary=None,records=(),**refs):
    # A ready gate can still carry pending capture obligations. The stage
    # policy is independent of profile enrollment, matching result deferral.
    from knowledge_staging_schedule import pending_reservation_issue
    issue=pending_reservation_issue(schedule,preflight,did,stage,boundary=boundary)
    if issue:
        raise CheckError("pending_schedule_missing",issue)


STAGE_ARTIFACT_NAMES={
    "PREPARE_CODEBASE":("codebase-preparation.json","compile-validation.json","reconciliation-report.json"),
    "PRE_IMPLEMENT_TESTING":("pre-test-report.md","base-spec-test-manifest.json"),
    "IMPLEMENTATION":("implementation-report.json",),
    "TESTING":("test-report.json",),
    "CODE_REVIEW":("review-report.json",),
    "REMEDIATION":("remediation-report.json","implementation-report.json"),
}


def dispatch_artifact_allocation(workflow,did,stage,role,*,legacy=False):
    """Only fresh tester pins grant the sidecar; never upgrade retained v1 paths."""
    prefix=PREFIX+workflow+"-evidence/"
    if stage not in STAGE_ARTIFACT_NAMES:
        reject("Unknown stage artifact allocation")
    names=STAGE_ARTIFACT_NAMES[stage]
    version="v1"
    if not legacy and role=="tester" and ROLES.get(stage)=="tester":
        names+=("cycle-state.json",)
        version="v2"
    return {"contract":"knowledge-core-dispatch-artifact-allocation/"+version,
            "workflow_id":workflow,"dispatch_id":did,"state":stage,"role":role,
            "exact_paths":sorted(prefix+name for name in names),
            "scratch_namespace":prefix+"dispatch-"+digest_bytes(did.encode("utf-8"))+"/"}


def matches_artifact_allocation(workflow,boundary):
    allocation=boundary.get("artifact_allocation")
    return isinstance(allocation,dict) and allocation==dispatch_artifact_allocation(
        workflow,boundary["dispatch_id"],boundary["state"],boundary["role"],
        legacy=allocation.get("contract")=="knowledge-core-dispatch-artifact-allocation/v1")


def require_writer_scope(schedule,preflight,did,stage,scope,*,boundary=None):
    """Non-deferred implementer must be able to settle every current obligation."""
    from knowledge_staging_schedule import writer_scope_issue
    issue=writer_scope_issue(schedule,preflight,did,stage,scope,boundary=boundary)
    if issue:
        raise CheckError("pending_writer_scope_incomplete",issue)


def trusted_controls(root,intent):
    checked=scope_matches_intent(root,intent,current=True)
    return checked["controls"] if checked else None


def controls_for_state(root,state):
    k=state.get("execution",{}).get("project_knowledge",{})
    if not k.get("intent"):
        return None
    return trusted_controls(root,pointer(root,state["workflow_id"],k["intent"]))


def controls_for_boundary(root,workflow,boundary):
    provenance=pointer(root,workflow,boundary["intent_provenance"])
    return trusted_controls(root,pointer(root,workflow,provenance["intent"]))



def reconcile(root, workflow, k, intent, phase, *, boundary=None, pending=False, review=None,state=None,
              ordinary_success=None):
    last, _ = latest(root, workflow, k)
    base = boundary["baseline"] if boundary else {}
    output = {"outcome": "passed", "findings": [], "transition_authorized": False}
    from knowledge_staging_schedule import effective_schedule, unit_schedule
    if k.get("staging_amendments") and state is None:
        reject("Amended reconciliation requires verified runtime context")
    schedule,head=effective_schedule(root,state,intent) if state else (intent.get("staging_schedule"),None)
    logical_context = None
    if unit_schedule(schedule):
        if state is None or state["execution"]["project_knowledge"] != k:
            reject("Logical reconciliation requires exact runtime context")
        if phase == "result" and (not k.get("outstanding_boundary")
                or pointer(root,workflow,k["outstanding_boundary"]) != boundary):
            reject("Logical reconciliation requires exact armed boundary")
        from knowledge_staging_schedule import logical_migration
        logical_context = (boundary, ordinary_success, logical_migration(pointer(root,workflow,k["plan_check"])))
    strict_v6_git_boundary(root,trusted_controls(root,intent))
    reconcile_intent(root, argparse.Namespace(
        workflow_id=workflow, intent=k["intent"]["ref"], intent_sha256=k["intent"]["sha256"],
        verified_schedule=(schedule,head),
        loaded_intent=intent, phase=phase, control_path=[], dispatch_baseline=base.get("ref"),
        dispatch_baseline_sha256=base.get("sha256"), allow_pending=pending,
        dispatch_id=boundary["dispatch_id"] if boundary else None,
        previous_result=(last or {}).get("ref"), previous_result_sha256=(last or {}).get("sha256"),
        review_receipt=(review or {}).get("ref"), review_receipt_sha256=(review or {}).get("sha256")), output,
        observe_policy_drift=False, logical_context=logical_context)
    if output["findings"] or output["outcome"] not in PASS | {"ready", "pending"}:
        reject("Knowledge reconciliation failed: " + str(output["findings"]))
    if state is not None and k.get("plan_check"):
        from knowledge_execution_units import current_projection, verify_writable_paths
        verify_writable_paths(current_projection(root,state), output.get("changed_paths"))
    output.update(runtime_gate="knowledge-runtime-gate/v1",
                  latest_result_sha256=(last or {}).get("sha256"))
    return output


def dispatch_identity(root, workflow, state, request, *, review=False):
    dispatch = pointer(root, workflow, request["dispatch"])
    role = "code_reviewer" if review else ROLES.get(state["current_state"])
    if (not role or state.get("active_agent") != role or dispatch_problems(dispatch)
            or dispatch.get("invocation_kind") != "workflow" or dispatch.get("workflow_id") != workflow
            or dispatch.get("current_state") != state["current_state"] or dispatch.get("agent") != role):
        reject("Dispatch envelope does not match current role/state")
    problems, rows = registry_problems(root)
    if problems:
        reject("Ordinary result registry invalid: " + "; ".join(problems))
    try:
        match_row(dispatch, rows)
    except Refusal as exc:
        reject("Ordinary result variant unavailable before dispatch: " + str(exc))
    boundary = dispatch["mutation_boundary"]
    ownership = "review_reports" if review else ("test_only" if role == "tester" else "approved_production")
    if (boundary["ownership"] != ownership or boundary["baseline_required"] != (not review)
            or boundary["write_intent"] != ("none" if review else ("test_artifacts" if role == "tester" else "production"))):
        reject("Dispatch mutation ownership does not match role")
    return dispatch, role, ownership


def logical_slot(state, intent_digest, *, execution_unit_id=None, role=None, pre_unit_id=None):
    """Derive the work identity (design §4.2), never a caller-chosen name.

    The work is `[workflow_id, role, phase, unit_id|null, generation]`; the unit is an execution
    unit or a named PRE unit. A phase re-entry (failure route, BLOCKED resume) or an intent revision
    keeps the same work and therefore its consumed budget. `intent_digest` is pinned separately in
    the boundary. The current stage must still have a persisted entry; ordinary
    topology/approval validation remains independently required.
    """
    history = state.get("history")
    stage = state.get("current_state")
    if not isinstance(history, list) or not history:
        reject("Core dispatch requires persisted transition history")
    entry = None
    previous = None
    for index, event in enumerate(history, 1):
        if (not isinstance(event, dict) or event.get("sequence") != index
                or not isinstance(event.get("from_state"), str) or not isinstance(event.get("to_state"), str)
                or (previous is not None and event["from_state"] != previous)):
            reject("Invalid ordinary transition history")
        previous = event["to_state"]
        if previous == stage and event["from_state"] not in (stage, "BLOCKED"):
            entry = index
    if previous != stage or entry is None:
        reject("No persisted entry into current dispatch stage")
    if execution_unit_id is not None:
        from knowledge_execution_units import IDENTIFIER
        if (stage != "IMPLEMENTATION" or role != "implementer"
                or not isinstance(execution_unit_id, str) or not IDENTIFIER.fullmatch(execution_unit_id)):
            reject("Invalid explicit unit slot identity")
    elif role is not None:
        reject("Explicit slot role requires execution unit identity")
    else:
        if pre_unit_id is not None and stage != "PRE_IMPLEMENT_TESTING":
            reject("Named PRE unit identity applies only to PRE_IMPLEMENT_TESTING")
        role = ROLES.get(stage, "code_reviewer" if stage == "CODE_REVIEW" else None)
    unit = pre_unit_id if execution_unit_id is None else execution_unit_id
    generation = work_generation(state, role, stage, unit)
    return canonical_digest(work_id(state["workflow_id"], role, stage, unit, generation))


def work_id(workflow, role, phase, unit_id, generation):
    """History-free work identity (design §4.2); its canonical digest is the `slot_id`."""
    return [workflow, role, phase, unit_id, generation]


def boundary_work(workflow, boundary):
    """The work an armed boundary was issued for, read from the approval recorded at dispatch."""
    role, phase = boundary["role"], boundary["state"]
    unit = boundary.get("execution_unit_id") or (boundary.get("pre_unit") or {}).get("unit_id")
    generation = work_generation({"approval": boundary.get("approval_snapshot")}, role, phase, unit)
    return work_id(workflow, role, phase, unit, generation)


def user_decision(root, workflow, value):
    """A user decision is text the user retained through `put-evidence`, never an adapter record."""
    if (not isinstance(value, dict) or not isinstance(value.get("ref"), str)
            or not value["ref"].startswith(PREFIX + workflow + "-evidence/core-input-")):
        raise CheckError("user_decision_invalid", "Cite the user's decision retained through put-evidence")
    pointer(root, workflow, value, json=False)
    return value


def work_generation(state, role, phase, unit_id):
    """Generation the approval declares for one work; 1 when it declares none.

    Only an entry flagged `new_generation` may open a later generation; a replacement
    approval that keeps the declared generation keeps the work and its budget.
    """
    works = (state.get("approval") or {}).get("works")
    if works is None:
        return 1
    if not isinstance(works, list):
        reject("Approval works must be a list")
    matches = [w for w in works if isinstance(w, dict) and w.get("role") == role
               and w.get("phase") == phase and w.get("unit_id") == unit_id]
    if not matches:
        return 1
    if len(matches) > 1:
        reject("Approval declares one work more than once")
    generation, new_generation = matches[0].get("generation"), matches[0].get("new_generation", False)
    if (type(generation) is not int or generation < 1 or type(new_generation) is not bool
            or (new_generation and generation == 1)):
        reject("Approval work generation is invalid")
    return generation


_EFFECTIVE = ContextVar("knowledge_core_effective", default=None)


@contextmanager
def effective_pass():
    """Verify each retained route and correction once per replay; both are immutable evidence."""
    token = _EFFECTIVE.set({})
    try:
        yield
    finally:
        _EFFECTIVE.reset(token)


def verify_corrections(root, state, *, before=None):
    """Refuse a correction log its operation chain does not pin, or a correction its own prefix does not give.

    Every authorization and replay calls this before a correction or settlement counts. Corrections are
    checked in publication order: each recomputation folds the earlier ones, which are verified by then.
    """
    k = (state.get("execution") or {}).get("project_knowledge") or {}
    memo = _EFFECTIVE.get()
    memo = {} if memo is None else memo
    if "pinned" not in memo:
        memo["pinned"] = corrections_pinned(root, state)
    genuine = memo["pinned"]
    for group in k.get("publications") or []:
        if not genuine or (before is not None and group["publication_seq"] >= before):
            break
        for fact in group["facts"]:
            key = ("successor", group["publication_seq"], fact["ref"]["sha256"])
            if genuine and fact["kind"] == "successor":
                if key not in memo:
                    memo[key] = _genuine_correction(
                        k, group, fact["ref"], lambda ref: pointer(root, state["workflow_id"], ref, historical=True))
                genuine = memo[key]
    if not genuine:
        raise CheckError("successor_correction_invalid",
                         "Retained successor correction differs from its committed operation")


def corrections_pinned(root, state):
    """Whether every publication with a correction or settlement is the one the operation chain committed.

    The postimage of the newest operation holds the whole log of its moment; later groups (native events,
    tester stages) carry neither fact. An operation committed over a differing log (`log_unpinned`) is no
    reference. Trust boundary: the chain pinned by `operation_head` is trusted; whoever can rewrite the
    state and that whole chain consistently is outside this check.
    """
    from knowledge_operations import _records
    current = _correction_groups((state.get("execution") or {}).get("project_knowledge") or {})
    for _, record in _records(root, state, historical=True) if state.get("operation_head") else ():
        if record.get("postimage") and not record.get("log_unpinned"):
            saved = pointer(root, state["workflow_id"], record["postimage"], historical=True)
            return current == _correction_groups(saved["execution"].get("project_knowledge") or {})
    # Corrections and settlements are published only with an operation record, so without a usable one none may exist.
    return not current


def _correction_groups(k):
    return {position: group for position, group in enumerate(k.get("publications") or [])
            if any(fact["kind"] in ("successor", "settlement") for fact in group["facts"])}


def _genuine_correction(k, group, ref, read):
    record = read(ref)
    if record.get("contract") != SUCCESSOR_CONTRACT:
        return False
    if record.get("operation_id") != group["operation_id"]:
        return False
    if record.get("kind") == "accept-as-is":
        return True
    expected = recompute_correction(k, record["target"], group["publication_seq"], read)
    return expected is not None and all(record.get(key) == value for key, value in expected.items())


def verified_view(root, state, *, historical=False):
    """The fold a live authorization reads, its corrections verified first; None without a publication log."""
    verify_corrections(root, state)
    k = (state.get("execution") or {}).get("project_knowledge") or {}
    if not has_envelope(k):
        return None
    return fold(k, lambda ref: pointer(root, state["workflow_id"], ref, historical=historical))


def effective_work(root, state, records, *, before=None):
    """Effective heads by slot at one frontier: the single view of arm, claim, carry and replay.

    `state["history"]` and `records` are already cut to the frontier; `before` is its publication
    sequence in a replay, so no later correction is visible. A route counts only through its own
    retained provenance and publication; a workflow without that evidence opens nothing.
    """
    memo = _EFFECTIVE.get()
    if memo is None:
        with effective_pass():
            return effective_work(root, state, records, before=before)
    from knowledge_transition_history import verify_rewind, verify_route
    workflow, history = state["workflow_id"], state["history"]
    k = state["execution"]["project_knowledge"]
    verify_corrections(root, state, before=before)

    def read(value):
        return pointer(root, workflow, value, historical=True)

    def verify(entry):
        key = (workflow, entry["sequence"])
        if key not in memo:
            index = entry["sequence"] - 1
            if entry.get("successor"):
                verify_rewind(root, state, index)
                memo[key] = _stranded_records(root, state, records, index)
            else:
                memo[key] = verify_route(root, state, index, records)
        return memo[key]

    seqs = {sequence: seq for sequence, seq in transition_seqs(k, history).items() if before is None or seq < before}
    return effective_works(records, history, seqs, corrected_records(k, records, read, before), verify)


def _stranded_records(root, state, records, index):
    """Implementation results the rewind at history position `index` cannot carry, so they are delivered again.

    Only disjoint, unstaged units under the intent bound at the rewind may carry (`completion_record`).
    """
    from knowledge_execution_units import carries_unstaged
    if state["history"][index]["to_state"] != "IMPLEMENTATION":
        # The plan check may itself be the corrected, unreadable evidence; read it only where it decides.
        return set()
    workflow = state["workflow_id"]
    chain = [pointer(root, workflow, ref, historical=True)
             for ref in state["execution"]["project_knowledge"].get("intent_provenance") or []]
    bound = next((value for value in reversed(chain) if value["entry_sequence"] <= index), None)
    carried = bound is not None and carries_unstaged(pointer(root, workflow, bound["plan_check"], historical=True))
    return {position for position, (boundary, _) in enumerate(records)
            if boundary["state"] == "IMPLEMENTATION" and boundary["entry_sequence"] <= index
            and not (carried and boundary.get("execution_unit_id")
                     and boundary["intent_digest"] == bound["intent"]["sha256"])}


def current_delivery(root, state, records, *, before=None):
    """Whether the latest of `records` may still leave the current stage at the frontier `before`.

    A result a correction withdrew exits nothing, whatever its outcome, and a phase re-entered by a
    rewind exits only on a delivery made since that entry.
    """
    verify_corrections(root, state, before=before)
    stage, k = state["current_state"], state["execution"]["project_knowledge"]
    entry = next((item for item in reversed(state["history"])
                  if item["to_state"] == stage and item["from_state"] not in (stage, "BLOCKED")), None)
    if entry and entry.get("successor") and records[-1][0]["entry_sequence"] < entry["sequence"]:
        return False
    return len(records) - 1 not in corrected_records(
        k, records, lambda ref: pointer(root, state["workflow_id"], ref, historical=True), before, returns=True)


def _bind_seq(root, state, value, groups):
    """Publication in `groups` that committed the bind retained by the provenance `value`, else None."""
    intent = pointer(root, state["workflow_id"], value["intent"], historical=True)
    request = {"plan_check": value["plan_check"], "intent": value["intent"],
               "baseline": {"ref": intent["baseline_ref"], "sha256": intent["baseline_digest"]},
               **({"revision_decision": value["revision_decision"]} if value.get("revision_decision") else {})}
    operation = (value.get("authorization") or {}).get("operation_id")
    for group in groups:
        if (group["phase"] == value["source_state"]
                and all({"kind": kind, "ref": ref} in group["facts"] for kind, ref in request.items())
                and (group["operation_id"] == operation
                     or _recovered_bind(root, state, group["operation_id"], operation))):
            return group["publication_seq"]
    return None


def _recovered_bind(root, state, committed, reserved):
    """Whether bind operation `committed` finished the plan publication that `reserved` left pending."""
    from knowledge_operations import _records
    payload = None
    for _, record in _records(root, state, historical=True):
        request = record["request"]
        if request["operation_id"] == committed and record["status"] == "committed" and request["action"] == "bind":
            payload = request["payload"]
        elif payload is not None and request["operation_id"] == reserved:
            return record["status"] == "pending" and request["action"] == "bind" and request["payload"] == payload
    return False


def _revision_chain(root, state, records, old, new, entry, frontier):
    """Whether dated revisions or reapprovals before history position `entry` carried intent `old` to `new`.

    Every step after `old` needs its committed bind and then its own authorizing transition, all in
    order and, in a replay, before the publication `frontier`. Without a log or a dated arm none counts.
    """
    from knowledge_transition_history import verify_retained_entry
    workflow, k = state["workflow_id"], state["execution"]["project_knowledge"]
    if not has_envelope(k) or frontier == 0:
        return False
    groups = [group for group in k["publications"] if frontier is None or group["publication_seq"] < frontier]
    chain = [pointer(root, workflow, ref, historical=True) for ref in k.get("intent_provenance") or []]
    digests = [value["intent"]["sha256"] for value in chain]
    if old not in digests or new not in digests or digests.index(old) >= digests.index(new):
        return False
    steps = chain[digests.index(old):digests.index(new) + 1]
    history = state["history"][:entry]
    seqs = transition_seqs({"publications": groups}, history)

    def authorizes(step, decision):
        if not step.get("ordinary_decision"):
            return False
        if decision:
            return step["event"] == "plan_revision_ready" and step["ordinary_decision"] == decision
        return step["event"] == "approved" and step["from_state"] in ("PLAN_REVIEW", "REMEDIATION_APPROVAL")

    last = 0
    ends = [value["entry_sequence"] for value in steps[2:]] + [entry]
    for previous, bound, end in zip(steps, steps[1:], ends):
        index = next((index for index in range(bound["entry_sequence"], end)
                      if authorizes(history[index], bound.get("revision_decision"))), None)
        if bound["previous_intent"] != previous["intent"] or index is None:
            return False
        committed, authorized = _bind_seq(root, state, bound, groups), seqs.get(history[index]["sequence"])
        if committed is None or authorized is None or not last < committed < authorized:
            return False
        _, value = verify_retained_entry(root, state, index, records)
        if value["intent"] != bound["intent"] or value["plan_check"] != bound["plan_check"]:
            return False
        last = authorized
    return True


def reopened_work(root, state, boundary, records, prior, *, historical=False):
    """Facts that may relax the predecessor rules: `(fresh head?, same or verified successor intent?)`.

    Reads only what the attempt's own frontier knew: its closed prefix, its history entries and,
    in a replay, the publications before its arm.
    """
    k = state["execution"]["project_knowledge"]
    frontier = publication_frontier(k, boundary["dispatch"]) if historical else None
    entry = boundary["entry_sequence"]
    state = {**state, "history": state["history"][:entry]}
    previous = prior[-1][0]
    fresh = prior[-1][1]["outcome"] == "accepted"
    # Without a dated arm (no log, or an arm older than it) no exception is provable.
    if fresh and has_envelope(k) and frontier != 0:
        fresh = effective_work(root, state, records, before=frontier)[boundary["slot_id"]]["head"] is not None
        # The dispatch carries the current accepted dependency receipts; different ones were superseded.
        fresh = fresh and previous.get("unit_dependency_receipts") == boundary.get("unit_dependency_receipts")
        # Pinned PRE observations name the first unit without a fresh result; `verify_boundary` checks them.
        fresh = fresh and not _pre_unit_stale(root, state, boundary, records, frontier)
    same = previous["intent_digest"] == boundary["intent_digest"]
    return fresh, same or _revision_chain(root, state, records, previous["intent_digest"],
                                          boundary["intent_digest"], entry, frontier)


def _pre_unit_stale(root, state, boundary, records, frontier):
    if "pre_unit" not in boundary:
        return False
    from knowledge_execution_units import verify_pre_rows
    state = {**state, "approval": boundary.get("approval_snapshot", state.get("approval")),
             "current_state": boundary["state"]}
    verify_pre_rows(root, state, boundary["pre_unit"], records, before=frontier)
    return True


def check_retry_predecessor(k, boundary, prior, *, historical=False, prestart=True, budget=True, read=None,
                            reopened=None):
    """Same derived attempt and predecessor rules for live and retained lineage.

    The ordinal and predecessor come from the closed history of the work, never the
    caller. The ordinal follows the charged spend, so a proven no-start keeps it. The
    budget is checked before the predecessor rules so an intent revision or a re-entry
    still reports the spend the work already consumed. `prestart=False` only defers the
    pre-start barrier to a caller that has not yet derived the attempt's inputs; `budget=False`
    only lets a non-admitting builder prepare evidence the admission will refuse. `read(pointer)`
    is the caller's verified evidence reader; a logged grant counts only once its record verifies
    and fails closed without one. `reopened()` supplies the verified effective-work facts
    (`reopened_work`); without it an accepted result stays fresh and no intent may change.
    """
    attempt = boundary["attempt"]
    if type(attempt) is not int or attempt != spent(prior) + 1:
        raise CheckError("retry_predecessor_invalid", "Historical slot attempt or retry lineage differs" if historical
                         else "Caller cannot substitute the derived slot or attempt")
    # Retained history is judged at its own frontier: the arm publication, the first to carry
    # the boundary's dispatch pointer. Live admission reads every grant published so far.
    frontier = publication_frontier(k, boundary.get("dispatch")) if historical else None
    if budget and attempt > attempt_budget(k, boundary.get("slot_id"), frontier, read):
        raise CheckError("slot_attempts_exhausted", "Historical work exceeded its attempt budget" if historical
                         else "Work exhausted its attempt budget")
    if prior:
        previous, resolution = prior[-1]
        fresh = resolution["outcome"] == "accepted"
        same = previous["intent_digest"] == boundary["intent_digest"]
        if reopened is not None and (fresh or not same):
            fresh, same = reopened()
        if (fresh or not same or previous["state"] != boundary["state"] or previous["role"] != boundary["role"]
                or previous.get("execution_unit_id") != boundary.get("execution_unit_id")):
            raise CheckError("retry_predecessor_invalid", "Historical slot attempt or retry lineage differs" if historical
                             else "Retry requires resolved unsuccessful predecessor under same intent and role")
    if prestart:
        check_prestart(boundary, prior, historical=historical)


def attempt_blockers(root, workflow, k, *, historical=False):
    """Forward-progress blockers (design §4.4) over the validated attempts and their resolutions.

    Transition, completion, inventory and the host guard read this one view, so a direct
    or preflight caller never decides differently from the publisher. Settlement effectiveness
    comes from the fold, so a successor withdrawal reopens the debt here too.
    """
    from knowledge_operations import _attempts
    from knowledge_projection import settled_attempts
    outcomes = {}
    for ref in k.get("boundary_history", []):
        entry = pointer(root, workflow, ref, historical=historical)
        outcomes[entry["dispatch_id"]] = entry["outcome"]
    effective = settled_attempts(k, lambda ref: pointer(root, workflow, ref, historical=historical))
    return progress_blockers((attempt for attempt, _, _ in _attempts(root, workflow, k, historical=historical)),
                             outcomes, effective)


def require_progress(root, state):
    """Refuse a forward move or completion while an integrated effect is unsettled or pending."""
    verify_corrections(root, state)
    blockers = attempt_blockers(root, state["workflow_id"], state["execution"]["project_knowledge"])
    if blockers:
        item = blockers[0]
        action = ("Settle the integration debt" if item["code"] == "integrated_debt"
                  else "Finalize the pending integrated return")
        raise CheckError("integrated_debt", f"{action} of attempt {item['attempt_id']} first")


def prestart_digest(role, scope, dispatch, anchor):
    """Canonical pre-start inputs of one attempt: role, scope, prompt and baseline (design §4.2, M21).

    The prompt is the dispatch document without its single-use `dispatch_id`, so an
    unchanged retry under a fresh identity digests the same. `anchor` is the captured
    baseline digest of a mutation, or the readiness snapshot digest of a review.
    """
    prompt = {key: value for key, value in dispatch.items() if key != "dispatch_id"}
    return canonical_digest({"role": role, "scope": None if scope is None else sorted(scope),
                             "prompt": prompt, "baseline": anchor})


def _recorded_prestart(boundary):
    # A boundary armed before the digest was recorded falls back to its own input fields.
    recorded = boundary.get("prestart_digest")
    if recorded is not None:
        return recorded
    scope = boundary.get("allowed_paths")
    return canonical_digest({"role": boundary["role"], "scope": None if scope is None else sorted(scope),
                             "prompt": boundary.get("dispatch"), "baseline": boundary.get("baseline")})


def check_prestart(boundary, prior, *, historical=False):
    """Refuse repeating a proven no-start unchanged (design §4.2, M21).

    After the latest attempt of the work ended `not_started`, the next one is admitted
    only with different pre-start inputs or a new decision `reason_ref` (cause handled
    or user decision). Neither a new intent nor a new work is required.
    """
    if not prior or prior[-1][1]["outcome"] != "not_started":
        return
    previous = prior[-1][0]
    reason = boundary.get("reason_ref")
    if ((reason is None or reason == previous.get("reason_ref"))
            and _recorded_prestart(boundary) == _recorded_prestart(previous)):
        raise CheckError("prestart_retry_unchanged",
                         "Historical retry repeats a proven no-start unchanged" if historical
                         else "A proven no-start needs a changed role, scope, prompt or baseline, or a new decision reason_ref")


def require_open_tester(root, state, records):
    from tester_stage import ENVELOPE_NAME, RUNTIME_REL
    from check_knowledge_targets import strict_json
    execution = state["execution"]
    returned = execution.get("dispatch_return", {})
    clock = execution.get("stage_clock", {})
    token = returned.get("cycle_token")
    if (not isinstance(token,str) or not token.strip() or returned.get("status") != "waiting"
            or clock.get("state") != state["current_state"] or clock.get("returned_at") is not None
            or returned.get("last_verdict") == "delivered"):
        reject("Tester requires a live opened phase")
    ref = f"{RUNTIME_REL}/{state['workflow_id']}-evidence/{ENVELOPE_NAME}"
    envelope = strict_json(evidence_bytes(root,ref),ref,"core_candidate_invalid")
    if (envelope.get("cycle_token") != token or envelope.get("workflow_id") != state["workflow_id"]
            or envelope.get("current_state") != state["current_state"] or envelope.get("agent") != "tester"):
        reject("Tester envelope differs from current opened cycle")
    return token


def check_dispatch_schedule(k, schedule, boundary, records, prior, *, historical=False, plan=None, root=None, workflow=None):
    """Shared approved-schedule guard. Does not allocate or authorize a spawn."""
    if not schedule:
        return
    from knowledge_staging_schedule import unit_schedule, check_unit_frontier, logical_migration
    if unit_schedule(schedule):
        from knowledge_execution_units import staged_repair_enabled
        if boundary.get("unit_post_repair") is not None and not staged_repair_enabled(plan or {}):
            reject("Logical POST repair requires checked opt-in projection")
        check_unit_frontier(schedule, boundary, records,migration=logical_migration(plan))
        return
    writer, earlier = schedule["writer_dispatch_id"], schedule["before_writer_dispatch_ids"]
    did, role = boundary["dispatch_id"], boundary["role"]
    if did == writer and role != "implementer":
        raise CheckError("writer_role_invalid", "Historical designated writer is not implementer" if historical
                         else "Designated writer must be implementer")
    if did in earlier and any(b["dispatch_id"] == writer for b, _ in records):
        raise CheckError("earlier_after_writer_deadline", "Historical dispatch order violates approved schedule" if historical
                         else "Earlier dispatch after writer deadline")
    if did in earlier and any(b["dispatch_id"] in earlier and earlier.index(b["dispatch_id"]) >= earlier.index(did)
                              for b, _ in records):
        raise CheckError("schedule_order_violation", "Historical dispatch order violates approved schedule" if historical
                         else "Earlier dispatch order differs from approved schedule")
    # Only a reserved earlier schedule ID may retry; there is no unreserved POST retry.
    if prior and did not in earlier:
        raise CheckError("retry_not_eligible", "Historical retry lacks reserved schedule ID" if historical
                         else "Scheduled retry requires reserved earlier ID or explicit reapproval")


def _require_role_scope(approval, role, scope):
    keys = ("approved_verification_scope", "approved_remediation_verification_scope") if role == "tester" else (
        "approved_scope", "approved_remediation_scope")
    allowed = set(approval.get(keys[0], ()))
    allowed.update(approval.get(keys[1], ()))
    if (not isinstance(scope, list) or not all(isinstance(p, str) and p in allowed for p in scope)
            or len(set(scope)) != len(scope)):
        raise CheckError("scope_exceeds_approval", "Dispatch scope exceeds role-specific approved paths")


def _live_authority(root, state, intent, *, boundary=None, refusal):
    from knowledge_provenance import check_live
    provenance = check_live(root, state, intent)
    if boundary is not None and (boundary.get("intent_provenance") != provenance
                                 or boundary.get("approval_snapshot") != state["approval"]
                                 or boundary.get("attempt_id") != attempt_identity(state["workflow_id"], boundary["dispatch_id"])):
        reject(refusal)
    return provenance


def attempt_identity(workflow, dispatch):
    # Preparation is reproducible; dispatch IDs are single-use even after interruption.
    return canonical_digest({"workflow_id": workflow, "dispatch_id": dispatch})


def integration_link(root, workflow, k, boundary):
    """The integrated attempt of `boundary` with its still unsettled integration receipt, else None."""
    ref = k.get("attempts", {}).get(attempt_identity(workflow, boundary["dispatch_id"]))
    if ref is None:
        return None
    attempt = pointer(root, workflow, ref)
    if attempt.get("status") != "integrated" or not attempt.get("receipt") or attempt.get("settlement"):
        return None
    receipt = pointer(root, workflow, attempt["receipt"])
    if receipt.get("contract") != RECEIPT_CONTRACT or receipt.get("attempt_id") != attempt["attempt_id"]:
        reject("Integration receipt differs from its attempt")
    return attempt, receipt


def _settle_delivered(root, workflow, k, boundary, receipt_ref, delivery):
    """Settle the attempt's integration receipt by its accepted delivery (design §4.4, §5.2).

    The delivery names the receipt by `receipt_id` only and the settlement names both, so no
    record hashes one that hashes it back. Mutates `k`; returns the facts of this CAS,
    the settlement before the attempt record that links it.
    """
    from knowledge_provenance import store
    linked = integration_link(root, workflow, k, boundary)
    if not linked or linked[1]["receipt_id"] != receipt_ref:
        reject("Delivery receipt link differs from the attempt's unsettled integration receipt")
    attempt = linked[0]
    attempt["settlement"] = store(root, workflow, "settlement", {
        "contract": SETTLEMENT_CONTRACT, "receipt_ref": receipt_ref, "kind": "delivered", "delivery_ref": delivery})
    k["attempts"][attempt["attempt_id"]] = store(root, workflow, "attempt", attempt)
    return [{"kind": "settlement", "ref": dict(attempt["settlement"])},
            {"kind": "attempt", "ref": dict(k["attempts"][attempt["attempt_id"]])}]


def _settle_remediated(root, workflow, k, receipt_refs, delivery):
    """Settle every receipt a remediation bound by its accepted delivery (design §4.4).

    Same shape and CAS as `_settle_delivered`, with kind `remediated`; the fold keeps each
    only while that delivery stays accepted, so withdrawing it reopens all of them.
    """
    if not receipt_refs:
        return []
    from knowledge_provenance import store
    wanted, links = set(receipt_refs), []
    for aid, ref in list(k.get("attempts", {}).items()):
        attempt = pointer(root, workflow, ref)
        if not attempt.get("receipt"):
            continue
        receipt = pointer(root, workflow, attempt["receipt"])
        if receipt.get("contract") != RECEIPT_CONTRACT or receipt.get("receipt_id") not in wanted:
            continue
        if receipt.get("attempt_id") != aid:
            reject("Integration receipt differs from its attempt")
        wanted.discard(receipt["receipt_id"])
        attempt["settlement"] = store(root, workflow, "settlement", {
            "contract": SETTLEMENT_CONTRACT, "receipt_ref": receipt["receipt_id"], "kind": "remediated",
            "delivery_ref": delivery})
        k["attempts"][aid] = store(root, workflow, "attempt", attempt)
        links += [{"kind": "settlement", "ref": dict(attempt["settlement"])},
                  {"kind": "attempt", "ref": dict(k["attempts"][aid])}]
    if wanted:
        reject("Remediation binds a receipt this workflow does not hold")
    return links


def receipt_paths(root, workflow, k, receipt_refs, *, historical=False):
    """Sorted path union of this workflow's integration receipts `receipt_refs` (design §4.4)."""
    from knowledge_projection import fold
    receipts = fold(k, lambda ref: pointer(root, workflow, ref, historical=historical))["receipts"]
    if any(rid not in receipts for rid in receipt_refs):
        reject("Remediation binds a receipt this workflow does not hold")
    return sorted({path for rid in receipt_refs for path in receipts[rid]["paths"]})


def _admission_frontier(root, state, intent, plan, schedule, allocation, records, prior, *, boundary_ref=None,
                        admit=True):
    from knowledge_staging_schedule import require_writer_frontier
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    preflight = None
    if allocation["role"] != "code_reviewer":
        did, stage = allocation["dispatch_id"], allocation["state"]
        preflight = reconcile(root, workflow, k, intent, "preflight", state=state)
        require_pending_reservation(k, schedule, preflight, did, stage, boundary=allocation, records=records)
        # Claim checks the pinned writer scope here; prepare derives it after admission.
        if boundary_ref is not None:
            require_writer_scope(schedule, preflight, did, stage, allocation["allowed_paths"], boundary=allocation)
    # Prepare derives the pre-start inputs after admission and applies the barrier itself.
    check_retry_predecessor(k, allocation, prior, read=lambda ref: pointer(root, workflow, ref),
                            prestart=boundary_ref is not None, budget=admit,
                            reopened=lambda: reopened_work(root, state, allocation, records, prior))
    check_dispatch_schedule(k, schedule, allocation, records, prior, plan=plan, root=root, workflow=workflow)
    require_writer_frontier(root, state, plan, schedule, allocation, records)
    return preflight


def prepare(root, state, request, *, review=False, admit=False):
    """Pre-dispatch evidence of the next attempt; no state change.

    The attempt budget is an admission rule (design §4.2): only `admit=True` (arm and the
    refusal reproduction) refuses `slot_attempts_exhausted`, so evidence for an exhausted
    work can still be built and the arm itself reports the refusal.
    """
    k, intent, workflow = context(root, state)
    from knowledge_recovery import require_unfenced
    require_unfenced(root,workflow)
    worktree.require_parent_idle(root,workflow)
    if k.get("outstanding_boundary") is not None or k.get("expected_review") is not None or k.get("dispatch_claim") is not None:
        reject("Outstanding boundary or dispatch claim must be resolved first")
    records = closed(root, workflow, k)
    dispatch, role, ownership = dispatch_identity(root, workflow, state, request, review=review)
    did = dispatch["dispatch_id"]
    if any(b["dispatch_id"] == did for b, _ in records):
        reject("Dispatch identity already used")
    from knowledge_execution_units import current_projection, dispatch_fields, slot_arguments
    plan = current_projection(root, state)
    # A remediation arm (design §4.4) scopes the unit to its bound receipts; operations validates the binding.
    remediation = receipt_paths(root, workflow, k, request["debt_refs"]) if request.get("debt_refs") else None
    unit_fields = dispatch_fields(root, state, plan, dispatch,
                                  request.get("allowed_paths"), records, k["intent"]["sha256"],
                                  remediation_paths=remediation)
    slot = logical_slot(state, k["intent"]["sha256"],
                        **slot_arguments({**unit_fields, "role": role}))
    prior = [(b, e) for b, e in records if b["slot_id"] == slot]
    attempt = spent(prior) + 1
    if admit and attempt > attempt_budget(k, slot, read=lambda ref: pointer(root, workflow, ref)):
        raise CheckError("slot_attempts_exhausted", "Work exhausted its attempt budget")
    if request.get("slot_id", slot) != slot or type(request.get("attempt", attempt)) is not int or request.get("attempt", attempt) != attempt:
        reject("Caller cannot substitute the derived slot or attempt")
    from knowledge_staging_schedule import effective_schedule, staging_slot, writer_accepted
    schedule,_ = effective_schedule(root,state,intent)
    # The work identity is part of the allocation so the admission budget counts that work's grants.
    allocation = {"dispatch_id": did, "slot_id": slot, "attempt": attempt, "state": state["current_state"],
                  "role": role, "intent_digest": k["intent"]["sha256"],"entry_sequence":len(state["history"]), **unit_fields}
    preflight = _admission_frontier(root, state, intent, plan, schedule, allocation, records, prior, admit=admit)
    provenance = _live_authority(root, state, intent, refusal="Dispatch differs from approved intent")
    common = {"workflow_id": workflow, "dispatch_id": did, "slot_id": slot, "attempt": attempt,
              "role": role, "state": state["current_state"], "intent_digest": k["intent"]["sha256"],
              "dispatch": request["dispatch"], "entry_sequence": len(state["history"]),
              "approval_snapshot": copy.deepcopy(state["approval"]),
              "intent_provenance":provenance,"attempt_id":attempt_identity(workflow, did),
              "artifact_allocation":dispatch_artifact_allocation(workflow,did,state["current_state"],role),
              **unit_fields}
    if request.get("reason_ref") is not None:
        # A decision that the no-start cause was handled; only retained evidence counts.
        pointer(root, workflow, request["reason_ref"], json=False)
        common["reason_ref"] = request["reason_ref"]
    if review:
        if state["current_state"] != "CODE_REVIEW":
            reject("Reviewer requires CODE_REVIEW")
        last, value = latest(root, workflow, k)
        if not value or value["outcome"] not in PASS:
            reject("Current nonpending result required")
        if schedule and not writer_accepted(schedule, records, allocation["intent_digest"]):
            reject("Successful designated writer required")
        # A verified failed test can legitimately route to implementation/remediation
        # under the ordinary state machine. Require the current final test success,
        # not a fabricated successful retry of every historical failed stage.
        if not any(b["state"] == "TESTING" and e["outcome"] == "accepted"
                   and e.get("receipt") == last for b, e in records):
            reject("Latest result must be a successful final testing dispatch")
        readiness = reconcile(root, workflow, k, intent, "review",state=state)
        cycle = state["execution"]["review_cycle"]
        if type(cycle) is not int or cycle < 0:
            reject("Invalid existing review cycle")
        limit=state["execution"].get("max_review_cycles",3)
        if type(limit) is not int or limit<1 or cycle>=limit:
            reject("Review cycle limit exhausted")
        boundary = {**common, "contract": REVIEW, "cycle": cycle,
                    "latest_result_sha256": last["sha256"],
                    "snapshot_digest": readiness["snapshot_digest"],
                    "prestart_digest": prestart_digest(role, None, dispatch, readiness["snapshot_digest"])}
        check_prestart(boundary, prior)
        return {"boundary": boundary, "readiness": readiness}
    scope = request["allowed_paths"]
    _require_role_scope(state["approval"], role, scope)
    require_writer_scope(schedule,preflight,did,state["current_state"],scope,boundary=allocation)
    if role == "tester":
        from knowledge_stage_evidence import tester_plan
        common["tester_cycle_token"]=require_open_tester(root,state,records)
        common["tester_plan"] = tester_plan(root, state)
        if (state["current_state"] == "PRE_IMPLEMENT_TESTING" and "pre_unit" not in common
                and pointer(root, workflow, common["tester_plan"]).get("pre_units")):
            reject("Named PRE plan requires the unit opened by the tester stage")
    controls=trusted_controls(root,intent)
    strict_v6_git_boundary(root,controls)
    baseline = capture_v2_baseline(root,controls=controls)
    from knowledge_staging_schedule import logical_migration,validate_migration,verify_migration_baseline
    migration=logical_migration(plan)
    if migration and preflight.get("latest_result_sha256") is None:
        verify_migration_baseline(validate_migration(intent,schedule,migration),preflight,baseline,intent)
    from knowledge_execution_units import verify_handover_baseline, verify_unit_before_baseline
    verify_handover_baseline(plan,common,baseline)
    verify_unit_before_baseline(root,common,baseline)
    boundary = {**common, "contract": MUTATION, "ownership": ownership,
                "approval_ref": intent["approval_ref"], "scope_digest": canonical_digest(sorted(intent["planned_paths"])),
                "allowed_paths": sorted(scope), "staging_slot": staging_slot(schedule, allocation),
                "prestart_digest": prestart_digest(role, scope, dispatch, canonical_digest(baseline))}
    check_prestart(boundary, prior)
    return {"boundary": boundary, "preflight": preflight, "baseline": baseline}


def arm(root, state, request, *, review=False):
    # Recompute pre-dispatch evidence before accepting pointers; no caller-selected baseline.
    proposal = prepare(root, state, request, review=review, admit=True)
    k, intent, workflow = context(root, state)
    candidate = dict(proposal["boundary"])
    for name in (("readiness",) if review else ("preflight", "baseline")):
        retained = pointer(root, workflow, request[name])
        if name=="baseline":
            from check_knowledge_targets import baseline_matches
            matches=baseline_matches(root,retained,trusted_controls(root,intent))
        else:
            matches=same_reconciliation(proposal[name],retained)
        if not matches:
            reject("Pre-dispatch evidence differs from current capture: " + name)
        candidate[name] = request[name]
    retained=pointer(root,workflow,request["boundary"])
    if retained != candidate:
        keys=sorted(key for key in set(retained)|set(candidate)
                    if key not in retained or key not in candidate or retained[key]!=candidate[key])
        reject("Boundary pointer differs from prepared dispatch; differing keys: "+", ".join(keys))
    updated = copy.deepcopy(k)
    updated["expected_review" if review else "outstanding_boundary"] = request["boundary"]
    updated["review"] = updated["completion"] = None
    return {"project_knowledge": updated, "outcome": "armed"}


CLAIM = "knowledge-core-dispatch-claim/v1"


def claim_dispatch(root, state, request):
    """Claim the exact persisted boundary once immediately before a cooperating spawn.

    Claim records an attempted dispatch, not proof that a child started. A crash
    after claim is uncertain execution and cannot justify automatic redispatch.
    """
    k, intent, workflow = context(root, state)
    from knowledge_recovery import require_unfenced
    require_unfenced(root,workflow)
    records = closed(root, workflow, k)
    active = [(key, k[key]) for key in ("outstanding_boundary", "expected_review") if k.get(key)]
    if len(active) != 1 or k.get("dispatch_claim") is not None:
        reject("Exactly one unclaimed armed boundary required")
    key, ref = active[0]
    boundary = pointer(root, workflow, ref)
    if (request.get("boundary") != ref
            or boundary.get("contract") != (REVIEW if key == "expected_review" else MUTATION)
            or boundary.get("workflow_id") != workflow or boundary.get("intent_digest") != k["intent"]["sha256"]
            or boundary.get("state") != state.get("current_state")
            or boundary.get("role") != state.get("active_agent") or state.get("status") != "running"):
        reject("Dispatch claim differs from armed role/state/intent")
    _live_authority(root, state, intent, boundary=boundary,
                    refusal="Claim differs from approval provenance or attempt")
    if not matches_artifact_allocation(workflow,boundary):
        reject("Claim requires original exact per-dispatch artifact allocation")
    dispatch, role, ownership = dispatch_identity(root, workflow, state, {"dispatch": boundary["dispatch"]},
                                                   review=key == "expected_review")
    if dispatch["dispatch_id"] != boundary["dispatch_id"]:
        reject("Claim dispatch identity differs from armed boundary")
    # The armed reservation is not permission to spawn after authority or
    # allocation drift. Ordinary updates cannot rewrite these owned blocks.
    from knowledge_execution_units import current_projection, verify_boundary, slot_arguments
    plan = current_projection(root, state)
    verify_boundary(root, state, plan, dispatch, boundary, records)
    if (boundary["slot_id"] != logical_slot(state, k["intent"]["sha256"], **slot_arguments(boundary))
            or boundary.get("entry_sequence") != len(state["history"])
            or boundary.get("approval_snapshot") != state["approval"]
            or any(b["dispatch_id"] == boundary["dispatch_id"] for b, _ in records)):
        reject("Claim differs from current logical slot, approval or unused dispatch identity")
    if key == "outstanding_boundary":
        _require_role_scope(state["approval"], role, boundary.get("allowed_paths"))
        if (boundary.get("ownership") != ownership or boundary.get("approval_ref") != intent["approval_ref"]
                or boundary.get("scope_digest") != canonical_digest(sorted(intent["planned_paths"]))):
            reject("Claim differs from approved mutation authority")
    elif "allowed_paths" in boundary:
        reject("Reviewer cannot claim mutation scope")
    prior = [(b, e) for b, e in records if b["slot_id"] == boundary["slot_id"]]
    from knowledge_staging_schedule import effective_schedule, staging_slot
    schedule,_ = effective_schedule(root,state,intent)
    preflight = _admission_frontier(root, state, intent, plan, schedule, boundary, records, prior, boundary_ref=ref)
    if key == "outstanding_boundary":
        if boundary.get("staging_slot") != staging_slot(schedule, boundary):
            reject("Claim differs from approved staging reservation")
    if boundary["role"] == "tester":
        if boundary.get("tester_cycle_token") != require_open_tester(root,state,records):
            reject("Claim differs from opened tester token")
    controls=trusted_controls(root,intent)
    strict_v6_git_boundary(root,controls)
    if key == "outstanding_boundary":
        if "tester_plan" in boundary:
            from knowledge_stage_evidence import tester_plan
            if tester_plan(root, state) != boundary["tester_plan"]:
                reject("Tester plan changed after arm")
        from check_knowledge_targets import baseline_matches
        if (not baseline_matches(root,pointer(root,workflow,boundary["baseline"]),controls)
                or not same_reconciliation(preflight,pointer(root,workflow,boundary["preflight"]))):
            reject("Armed mutation evidence is no longer current")
    elif (state["execution"]["review_cycle"] != boundary["cycle"]
          or not same_reconciliation(reconcile(root, workflow, k, intent, "review",state=state),
                                      pointer(root, workflow, boundary["readiness"]))):
        reject("Armed reviewer readiness is no longer current")
    value = {"contract": CLAIM, "workflow_id": workflow, "boundary": ref,
             "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}
    if pointer(root, workflow, request["claim"]) != value:
        reject("Claim evidence differs from original boundary")
    updated = copy.deepcopy(k)
    updated["dispatch_claim"] = request["claim"]
    return {"outcome": "claimed", "project_knowledge": updated, "dispatch_authorized": False}


def require_claim(root, workflow, k, active, boundary):
    ref = k.get("dispatch_claim")
    if ref is None:
        reject("Actual return requires prior durable dispatch claim")
    value = pointer(root, workflow, ref)
    if value != {"contract": CLAIM, "workflow_id": workflow, "boundary": active,
                 "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}:
        reject("Persisted claim does not match outstanding boundary")
    return ref


def indexed_acceptance(root, state, workflow, dispatch, request, report):
    """Require the ordinary persisted result index and its exact checker output."""
    raw = state.get("metadata", {}).get("raw_context", {}).get("agent_outputs", [])
    if not isinstance(raw, list):
        reject("Invalid ordinary result index")
    matches = [entry for entry in raw if isinstance(entry, dict)
               and entry.get("dispatch_id") == dispatch["dispatch_id"]]
    if len(matches) != 1:
        reject("Expected one indexed actual ordinary return")
    entry = matches[0]
    if (entry.get("result_contract") != "result-contract/v1"
            or entry.get("agent") != dispatch["agent"]
            or entry.get("variant") != dispatch["variant"]
            or entry.get("result_ref") != request["return"]["ref"]
            or entry.get("acceptance_ref") != request["acceptance"]["ref"]
            or pointer(root, workflow, request["acceptance"]) != report):
        reject("Ordinary acceptance index or pinned checker report differs")


def verify_stage_projection(root, state, payload):
    """Bind the declared stage projection to the current ordinary artifact slots.

    This does not evaluate canonical report content or stage-return delivery:
    the ordinary guard remains authoritative for those checks.
    """
    variant = payload["variant"]
    result = payload["result"]
    refs = {}
    if variant == "implementer.prepare":
        refs["codebase_preparation_manifest"] = result["codebase_preparation_manifest_ref"]
    elif variant in ("tester.pre", "tester.verify"):
        pre = variant == "tester.pre"
        report = result["pre_test_report" if pre else "test_report"]
        token = state.get("execution", {}).get("dispatch_return", {}).get("cycle_token")
        if not isinstance(token, str) or not token.strip() or token != report["cycle_token"]:
            reject("Tester result does not match current ordinary cycle token")
        refs["pre_test_report" if pre else "test_report"] = report["report_ref"]
        if pre:
            refs["base_spec_test_manifest"] = report["manifest_ref"]
    for slot, ref in refs.items():
        if ref is not None:
            if ref != state.get("artifacts", {}).get(slot):
                reject("Stage result differs from current artifact slot: " + slot)
            evidence_bytes(root, ref)


def normalized_variant(boundary, dispatch):
    """Exact supported core stage/role/variant combinations, not arbitrary returns."""
    lanes = {
        (MUTATION, "PREPARE_CODEBASE", "implementer"): "implementer.prepare",
        (MUTATION, "IMPLEMENTATION", "implementer"): "implementer.change",
        (MUTATION, "REMEDIATION", "implementer"): "implementer.change",
        (MUTATION, "PRE_IMPLEMENT_TESTING", "tester"): "tester.pre",
        (MUTATION, "TESTING", "tester"): "tester.verify",
        (REVIEW, "CODE_REVIEW", "code_reviewer"): "reviewer.review",
    }
    expected = lanes.get((boundary.get("contract"), boundary.get("state"), boundary.get("role")))
    return expected is not None and dispatch.get("variant") == expected


def supports_normalized_acceptance(k, boundary, dispatch):
    """Only exact core stages with no partial mutation to reinterpret."""
    reject_retired_knowledge(k)
    return normalized_variant(boundary,dispatch) and not k.get("partial_recovery")


def finalization_normalizes(root, workflow, k, boundary, request):
    dispatch=pointer(root,workflow,boundary["dispatch"])
    if not supports_normalized_acceptance(k,boundary,dispatch):
        return False
    # Complete original envelopes keep their byte-identical semantics.
    if "return" not in request:
        return False
    from check_result_contract import normalize_envelope_v1
    from knowledge_stage_evidence import has_preparation_compile_reference
    try:
        raw,errors=extract_payload(pointer(root,workflow,request["return"],json=False).decode("utf-8-sig"))
        candidate,errors=normalize_envelope_v1(dispatch,raw,errors)
    except (UnicodeError,Refusal,KeyError,TypeError):
        return False
    return not errors and (candidate!=raw or has_preparation_compile_reference(candidate))


def actual_return(root, state, workflow, boundary, request, *, require_index=True, normalize=False):
    dispatch = pointer(root, workflow, boundary["dispatch"])
    raw = pointer(root, workflow, request["return"], json=False)
    evidence = pointer(root, workflow, request["ordinary_evidence"])
    k = state["execution"]["project_knowledge"]
    payload, errors = extract_payload(raw.decode("utf-8-sig"))
    project_payload=None
    try:
        if normalize:
            from check_result_contract import normalize_envelope_v1
            from knowledge_lifecycle import for_resolution
            active = k.get("expected_review" if boundary["contract"] == REVIEW else "outstanding_boundary")
            if (not supports_normalized_acceptance(k, boundary, dispatch) or not active
                    or (k.get("expected_review") and k.get("outstanding_boundary"))
                    or pointer(root, workflow, active) != boundary):
                reject("Normalized acceptance requires the exact supported core boundary")
            claim = require_claim(root, workflow, k, active, boundary)
            if not for_resolution(root, workflow, active, boundary, claim):
                reject("Normalized acceptance requires actual terminal lifecycle")
            payload, errors = normalize_envelope_v1(dispatch, payload, errors)
            if not errors:
                from knowledge_stage_evidence import has_preparation_compile_reference, live_preparation_compile
                if has_preparation_compile_reference(payload):
                    project_payload=lambda value: live_preparation_compile(root,state,value)
                    payload=project_payload(payload)
        if errors or not isinstance(payload, dict) or any(payload.get(key) != dispatch.get(key)
                for key in ("dispatch_id", "agent", "workflow_id", "current_state", "invocation_kind")):
            reject("Actual ordinary return identity mismatch")
        context_observation = request.get("context_observation")
        if context_observation is not None:
            pointer(root, workflow, context_observation)
        _, report, _ = build_report(argparse.Namespace(dispatch=boundary["dispatch"]["ref"],
            result=request["return"]["ref"], boundary_evidence=request["ordinary_evidence"]["ref"],
            context_observation=(context_observation or {}).get("ref")), root, normalize=normalize,project_payload=project_payload)
    except Refusal as exc:
        reject("Ordinary result contract refused: " + str(exc))
    if report["schema"]["outcome"] != "valid":
        reject("Ordinary result schema invalid; retain outstanding boundary")
    # build_report reads named files itself; verify original pointers again
    # before using its result. Candidate indexing and resolution share this path.
    for ref in (boundary["dispatch"],request["return"],request["ordinary_evidence"]):
        pointer(root,workflow,ref,json=False)
    if context_observation is not None:
        pointer(root, workflow, context_observation)
    verify_stage_projection(root, state, payload)
    if require_index:
        indexed_acceptance(root, state, workflow, dispatch, request, report)
    return payload, evidence, report


def completed_blocked_review(root,state,boundary):
    """For an enrolled workflow use the existing persisted native marker.
    No marker is inferred from a structured blocked return alone.
    """
    advisor=state["execution"].get("advisor_reconciliation",{})
    if advisor.get("mode") != "checkpoint":
        return False
    workflow=state["workflow_id"]
    ref=advisor.get("ledger_ref")
    if ref!=f"{PREFIX}{workflow}-evidence/advisor-concerns.json":
        reject("Canonical advisor ledger required for blocked reviewer")
    ledger=strict_json(evidence_bytes(root,ref),ref,"candidate_review_invalid")
    marker=ledger.get("pending_review") or {}
    if (ledger.get("workflow_id")!=workflow or marker.get("review_state")!="CODE_REVIEW"
            or marker.get("dispatch_cycle")!=boundary["cycle"]
            or not isinstance(marker.get("invocation_key"),str) or not marker["invocation_key"]):
        reject("Blocked reviewer lacks matching native completion/failure marker")
    if marker.get("state") not in ("pending","failed"):
        reject("Blocked reviewer marker is ambiguous or already consumed")
    return marker["state"]=="pending"


def resolve(root,state,request,*,review=False,normalize=False):
    proposal=_resolve(root,state,request,review=review,normalize=normalize)
    workflow=state["workflow_id"]
    resolution=proposal["resolution"]
    boundary=pointer(root,workflow,resolution["boundary"])
    from knowledge_artifact_history import manifest
    resolution["artifact_snapshots"]=manifest(workflow,boundary,resolution,None if review else proposal["receipt"])
    return proposal


def _resolve(root, state, request, *, review=False, normalize=False):
    k, intent, workflow = context(root, state)
    worktree.require_parent_idle(root,workflow)
    closed(root, workflow, k)
    key = "expected_review" if review else "outstanding_boundary"
    active = k.get(key)
    if not active:
        reject("No outstanding boundary")
    boundary = pointer(root, workflow, active)
    if (boundary["contract"] != (REVIEW if review else MUTATION)
            or boundary["intent_digest"] != k["intent"]["sha256"]
            or boundary["state"] != state["current_state"]
            or boundary["role"] != state.get("active_agent")):
        reject("Outstanding boundary identity changed")
    if k.get("partial_recovery"):
        reject("Recorded partial mutation requires explicit interrupted recovery")
    claim = require_claim(root, workflow, k, active, boundary)
    from knowledge_lifecycle import for_resolution
    lifecycle = for_resolution(root,workflow,active,boundary,claim)
    from knowledge_execution_units import current_projection, verify_boundary, slot_arguments
    plan = current_projection(root, state)
    records = closed(root, workflow, k)
    verify_boundary(root, state, plan,
                    pointer(root, workflow, boundary["dispatch"]), boundary, records, settling=True)
    if boundary["slot_id"] != logical_slot(state, k["intent"]["sha256"], **slot_arguments(boundary)):
        reject("Outstanding boundary logical slot differs")
    payload, ordinary, report = actual_return(root, state, workflow, boundary, request, normalize=normalize)
    verified = (report["dispatch_boundary"]["outcome"] == "verified"
                and report["transition"]["in_allowed_events"] is True)
    if not verified:
        reject("Ordinary boundary or allowed event unverified; retain outstanding boundary")
    # Ordinary acceptance remains caller-owned; failed events never become success by reconciliation.
    success_events = {"PREPARE_CODEBASE": {"codebase_prepared"},
                      "PRE_IMPLEMENT_TESTING": {"baseline_ready"},
                      "IMPLEMENTATION": {"fix_ready"} if state["workflow_name"] == "wf_bug_resolving" else {"implementation_ready"},
                      "TESTING": {"tests_passed"}, "REMEDIATION": {"remediation_ready"},
                      "CODE_REVIEW": {"review_accepted"}}
    success = verified and payload.get("proposed_event") in success_events[boundary["state"]]
    if lifecycle["status"]!="completed" and (success or (review and payload.get("proposed_event")=="findings_found")):
        reject("Noncompleted native invocation cannot authorize ordinary success/findings")
    lifecycle_fields={"native_lifecycle":lifecycle}
    if success and boundary["state"] in ("IMPLEMENTATION", "REMEDIATION"):
        if payload["result"]["compile_validation"]["result"] != "passed":
            reject("Successful implementation event contradicts compile validation")
        if any(gap["blocking"] for gap in payload["gaps"]):
            reject("Successful implementation event carries blocking gap")
    if review:
        if not verified or payload.get("proposed_event") not in ("review_accepted", "findings_found", "blocked"):
            reject("Reviewer did not return a verified review result")
        if boundary["cycle"] != state["execution"]["review_cycle"]:
            reject("Review cycle changed")
        readiness = pointer(root, workflow, boundary["readiness"])
        current = reconcile(root, workflow, k, intent, "review",state=state)
        if not same_reconciliation(current, readiness) or current["snapshot_digest"] != boundary["snapshot_digest"]:
            reject("Review snapshot or latest result changed")
        if payload.get("proposed_event") == "blocked" and not (
                lifecycle["status"]=="completed" if lifecycle else completed_blocked_review(root,state,boundary)):
            # Actual verified blocked reviewer, no synthetic accepted review.
            return {"review": None, "ordinary_report": report,
                    "resolution": {"contract": RESOLUTION, "workflow_id": workflow,
                        "dispatch_id": boundary["dispatch_id"], "boundary": active,
                        "outcome": "failed", "diagnostic": request["ordinary_evidence"],
                        "receipt": None, "return": request["return"], "acceptance": request["acceptance"], "claim": claim,
                        **lifecycle_fields}}
        report_ref = state["artifacts"].get("review_report")
        if not isinstance(request.get("review_report"),dict):
            reject("Completed reviewer requires exact review report pointer")
        if request["review_report"]["ref"] != report_ref:
            reject("Reviewer report differs from current artifact")
        raw_report = pointer(root, workflow, request["review_report"], json=False)
        from knowledge_stage_evidence import verify_review_report
        verify_review_report(raw_report, payload["result"], workflow, request["review_report"])
        receipt = {"cycle": boundary["cycle"] + 1, "dispatch_cycle": boundary["cycle"], "evidence": boundary["readiness"],
                   "report_ref": report_ref, "report_sha256": request["review_report"]["sha256"],
                   "boundary": active, "return": request["return"]}
        resolution = {"contract": RESOLUTION, "workflow_id": workflow, "dispatch_id": boundary["dispatch_id"],
                      "boundary": active, "outcome": "accepted" if success else "failed", "diagnostic": request["ordinary_evidence"],
                      "receipt": boundary["readiness"], "return": request["return"], "acceptance": request["acceptance"], "claim": claim,
                      "completed_review_cycle": boundary["cycle"] + 1, "review_report": request["review_report"], **lifecycle_fields}
        return {"review": receipt if success else None, "resolution": resolution, "ordinary_report": report}
    pointer(root, workflow, boundary["baseline"])
    pointer(root, workflow, boundary["preflight"])
    if ordinary.get("baseline_ref") != boundary["baseline"]["ref"]:
        reject("Ordinary baseline differs from pinned core boundary")
    controls=trusted_controls(root,intent)
    strict_v6_git_boundary(root,controls)
    from knowledge_staging_schedule import (effective_schedule, deferral_allowed, unit_schedule,
                                           require_writer_frontier, unit_debt_checkpoint)
    actual = changed_paths_v2(root, boundary["baseline"]["ref"],controls=controls,live=no_classification)
    if actual - set(boundary["allowed_paths"]) or set(ordinary.get("actual_changed_paths", [])) != actual:
        reject("Actual dispatch delta differs from ordinary evidence or role scope: " + ", ".join(sorted(actual - set(boundary["allowed_paths"]) | actual.symmetric_difference(set(ordinary.get("actual_changed_paths", []))))))
    schedule,_ = effective_schedule(root,state,intent)
    if unit_schedule(schedule):
        require_writer_frontier(root, state, plan, schedule, boundary, records, settling=True)
    pending = deferral_allowed(schedule, boundary)
    if unit_schedule(schedule):
        from knowledge_staging_schedule import dispatch_authority
        pending = pending or (dispatch_authority(schedule,boundary)[0] == "writer" and not success)
    logical_result = {"ordinary_success": success} if unit_schedule(schedule) else {}
    receipt = reconcile(root, workflow, k, intent, "result", boundary=boundary, pending=pending,state=state,
                        **logical_result)
    receipt.update(boundary=active, ordinary_return=request["return"], ordinary_evidence=request["ordinary_evidence"],
                   ordinary_acceptance=request["acceptance"], ordinary_success=success, dispatch_claim=claim)
    if unit_schedule(schedule):
        previous_ref, previous = latest(root, workflow, k)
        from knowledge_staging_schedule import logical_migration
        receipt["unit_debt"] = unit_debt_checkpoint(
            intent, schedule, boundary, pointer(root, workflow, boundary["preflight"]),
            receipt, previous_ref, previous, ordinary_success=success,migration=logical_migration(plan),
            prior_records=records, boundary_ref=active)
    from knowledge_execution_units import unit_edits, verify_unit_edits
    edits = unit_edits(root, state, boundary, actual, records)
    if edits is not None:
        receipt["unit_edits"] = edits
        verify_unit_edits(root, state, boundary, receipt, actual, records, historical=False)
    if success and "execution_unit_id" in boundary:
        from knowledge_execution_units import make_completion, verify_completion
        receipt["execution_unit_completion"] = make_completion(root, boundary, actual,
                                                               state=state,plan=plan,records=records)
        verify_completion(root, boundary, receipt, payload, actual,
                          state=state,plan=plan,records=records)
    from knowledge_execution_units import handover_checkpoint
    transfer=handover_checkpoint(root,plan,boundary,receipt,actual)
    if transfer is not None:
        receipt["unit_handover"]=transfer
    if boundary["state"]=="PREPARE_CODEBASE" and success and state.get("execution",{}).get("max_review_cycles") is not None:
        from knowledge_stage_evidence import verify_preparation
        receipt["stage_dependencies"]=verify_preparation(root,state,payload)
    if boundary["role"] == "tester" and state["execution"].get("stage_clock"):
        from knowledge_stage_evidence import tester_plan, dependent_evidence
        if tester_plan(root, state) != boundary.get("tester_plan"):
            reject("Tester plan differs from pinned dispatch")
        receipt["tester_plan"] = boundary["tester_plan"]
        projection=payload["result"]["pre_test_report" if boundary["state"]=="PRE_IMPLEMENT_TESTING" else "test_report"]
        if success or projection.get("report_ref") or state["execution"]["dispatch_return"].get("delivered_report"):
            from knowledge_transition import delivered_report
            from knowledge_stage_evidence import validate_tester_delivery
            receipt["tester_delivery"]=delivered_report(root,state,payload)
            raw=pointer(root,workflow,receipt["tester_delivery"],json=False)
            if success and "delivery_dependencies" not in state["execution"]["dispatch_return"]:
                # Keep existing success receipt shape for legacy sealed cycles.
                receipt["stage_dependencies"]=dependent_evidence(root,state,payload)
            else:
                receipt["stage_dependencies"]=validate_tester_delivery(root,state,raw,
                    result=projection,event=payload["proposed_event"])
        if success and "pre_unit" in boundary:
            from knowledge_execution_units import pre_sealed
            results = (state["execution"]["dispatch_return"].get("pre_units") or {}).get("results", {})
            receipt["pre_unit_observation"] = (results.get(boundary["pre_unit"]["unit_id"]) or {}).get("sealed")
            pre_sealed(root, workflow, active, boundary, receipt)
    resolution = {"contract": RESOLUTION, "workflow_id": workflow, "dispatch_id": boundary["dispatch_id"],
                  "boundary": active, "outcome": "accepted" if success else "failed",
                  "diagnostic": request["ordinary_evidence"], "return": request["return"], "acceptance": request["acceptance"], "claim": claim,
                  **lifecycle_fields}
    linked = integration_link(root, workflow, k, boundary) if success else None
    if linked:
        # An accepted delivery of an integrated attempt binds its receipt (design §5.2).
        resolution["receipt_ref"] = linked[1]["receipt_id"]
    return {"receipt": receipt, "ordinary_report": report, "resolution": resolution}


def _resolution_fragment(root, state, request, proposal, *, review):
    """Link evidence without modifying the live resolution or publishing state."""
    k, _, workflow = context(root, state)
    resolution = dict(proposal["resolution"])
    updated = copy.deepcopy(k)
    if review:
        updated["review"] = proposal["review"]
    else:
        if not same_reconciliation(proposal["receipt"], pointer(root, workflow, request["receipt"])):
            reject("Result receipt differs from actual reconciliation")
        resolution["receipt"] = request["receipt"]
        updated["results"].append({"dispatch_id": resolution["dispatch_id"], "evidence": request["receipt"]})
    if "normalized_return" in proposal:
        resolution["normalized_return"] = proposal["normalized_return"]
    if pointer(root, workflow, request["resolution"]) != resolution:
        reject("Resolution evidence differs from actual result")
    from knowledge_artifact_history import publish as publish_artifacts
    boundary=pointer(root,workflow,resolution["boundary"])
    publish_artifacts(root,workflow,boundary,resolution,None if review else proposal["receipt"])
    links = []
    if not review and "receipt_ref" in resolution:
        links = _settle_delivered(root, workflow, updated, boundary, resolution["receipt_ref"], request["resolution"])
    if not review and resolution["outcome"] == "accepted":
        from knowledge_operations import remediation_receipts
        links += _settle_remediated(root, workflow, updated, remediation_receipts(root, state, resolution["boundary"]),
                                    request["resolution"])
    updated.setdefault("boundary_history", []).append(request["resolution"])
    updated["expected_review" if review else "outstanding_boundary"] = None
    updated.pop("dispatch_claim", None)
    closed(root, workflow, updated)
    result = {"outcome": "resolved", "project_knowledge": updated,
              "ordinary_success": resolution["outcome"] == "accepted"}
    if links:
        # Consumed by the publisher; never part of the stored operation result.
        result["publication_facts"] = links
    if review and "completed_review_cycle" in resolution:
        result["completed_review_cycle"] = resolution["completed_review_cycle"]
    return result


def normalized_preparation(root,workflow,boundary,resolution,projection,*,historical=False):
    """Replay explicit preparation compile reference from retained exact bytes."""
    from knowledge_delivery_revision import snapshot_ref
    from knowledge_stage_evidence import project_preparation_compile
    if boundary.get("state")!="PREPARE_CODEBASE" or resolution.get("outcome")!="accepted":
        reject("Compile reference projection requires accepted preparation")
    receipt=pointer(root,workflow,resolution["receipt"],historical=historical)
    dependencies=receipt.get("stage_dependencies",{})
    def retained(slot):
        original=dependencies.get(slot)
        if not isinstance(original,dict) or set(original)!={"ref","sha256"}:
            reject("Preparation reference projection lacks exact "+slot+" dependency")
        saved=snapshot_ref(workflow,original["sha256"])
        if {"original":original,"snapshot":saved} not in resolution.get("artifact_snapshots",[]):
            reject("Preparation reference projection lacks retained "+slot+" snapshot")
        return original,saved,pointer(root,workflow,saved,historical=historical)
    manifest,_,manifest_data=retained("manifest")
    compile_pointer,compile_snapshot,actual=retained("compile")
    payload=projection["envelope"]
    provenance=pointer(root,workflow,boundary["intent_provenance"],historical=historical)
    intent_pointer=provenance["intent"]
    if intent_pointer["sha256"]!=boundary["intent_digest"]:
        reject("Retained preparation intent differs from boundary")
    intent=pointer(root,workflow,intent_pointer,historical=historical)
    plan_identity={"path":intent["plan_ref"],"sha256":intent["plan_digest"]}
    declaration=manifest_data.get("compile_validation_ref")
    if (manifest_data.get("workflow_id")!=workflow
            or payload["result"].get("codebase_preparation_manifest_ref")!=manifest["ref"]
            or not isinstance(declaration,dict) or declaration.get("path")!=compile_pointer["ref"]
            or manifest_data.get("implementation_plan_ref")!=plan_identity
            or declaration.get("plan_snapshot_ref")!=plan_identity):
        reject("Retained compile reference differs from pinned preparation manifest")
    envelope=project_preparation_compile(payload,compile_pointer,actual)
    return {**projection,"envelope":envelope,
            "compile_evidence":{"original":compile_pointer,"snapshot":compile_snapshot}}


def normalized_return_projection(root,workflow,boundary,resolution,*,historical=False,stage=False):
    """Derive omitted identity and compile facts only from exact retained bytes."""
    from knowledge_artifact_history import retain_bytes, publish
    from knowledge_delivery_revision import snapshot_ref
    from knowledge_lifecycle import verify_retained
    from check_result_contract import normalize_envelope_v1
    from knowledge_stage_evidence import has_preparation_compile_reference
    if resolution.get("result_candidate") is not None or resolution.get("correction_lineage"):
        reject("Normalized return cannot reinterpret candidate or correction history")
    lifecycle=resolution.get("native_lifecycle")
    if not isinstance(lifecycle,dict) or lifecycle.get("status") not in ("completed","failed","aborted"):
        reject("Normalized return requires actual terminal lifecycle")
    claim=pointer(root,workflow,resolution["claim"],historical=historical)
    if claim!={"contract":CLAIM,"workflow_id":workflow,"boundary":resolution["boundary"],
              "dispatch_id":boundary["dispatch_id"],"intent_digest":boundary["intent_digest"]}:
        reject("Normalized return claim differs from exact boundary")
    verify_retained(root,workflow,resolution["boundary"],boundary,resolution["claim"],lifecycle,historical=historical)
    dispatch=pointer(root,workflow,boundary["dispatch"],historical=historical)
    if not normalized_variant(boundary,dispatch):
        reject("Normalized return has unsupported dispatch variant")
    snapshots={}
    for field,name in (("return","raw_snapshot"),("diagnostic","ordinary_snapshot"),("acceptance","acceptance_snapshot")):
        original=resolution[field]
        check_pointer_identity(root,workflow,original,historical=historical)
        saved=snapshot_ref(workflow,original["sha256"])
        if stage and retain_bytes(root,workflow,pointer(root,workflow,original,json=False))!=saved:
            reject("Normalized ordinary input snapshot differs: "+field)
        pointer(root,workflow,saved,json=False,historical=historical)
        snapshots[name]=saved
    try:
        raw=pointer(root,workflow,snapshots["raw_snapshot"],json=False,historical=historical)
        payload,errors=extract_payload(raw.decode("utf-8-sig"))
        envelope,errors=normalize_envelope_v1(dispatch,payload,errors)
    except (UnicodeError,Refusal,KeyError,TypeError) as exc:
        reject("Retained return normalization refused: "+str(exc))
    if errors or not isinstance(envelope,dict):
        reject("Retained return normalization invalid")
    projection={"contract":"knowledge-normalized-return/v3","dispatch":boundary["dispatch"],
                "claim":resolution["claim"],"raw_return":resolution["return"],**snapshots,"envelope":envelope}
    if has_preparation_compile_reference(envelope):
        if stage:
            receipt=pointer(root,workflow,resolution["receipt"])
            publish(root,workflow,boundary,resolution,receipt)
        projection=normalized_preparation(root,workflow,boundary,resolution,projection,historical=historical)
    elif payload==envelope:
        reject("Normalized return requires an actual omitted identity or compile reference")
    report=pointer(root,workflow,snapshots["acceptance_snapshot"],historical=historical)
    event=projection["envelope"].get("proposed_event")
    if (report.get("result_contract")!="result-contract/v1" or report.get("dispatch_id")!=boundary["dispatch_id"]
            or report.get("variant")!=dispatch["variant"] or report.get("schema")!={"outcome":"valid","errors":[]}
            or report.get("dispatch_boundary")!={"outcome":"verified","reasons":[]}
            or report.get("transition")!={"outcome":"not_evaluated","proposed_event":event,"in_allowed_events":True}
            or event not in dispatch["allowed_events"] or report.get("transition_authorized") is not False):
        reject("Normalized acceptance differs from retained ordinary return")
    return projection


def verify_finalization_before_cas(root,state,request,proposal):
    """Recheck authority and perishable evidence immediately before the sole CAS."""
    from knowledge_result_lineage import matches
    from knowledge_lifecycle import for_resolution
    k,intent,workflow=context(root,state)
    if k.get("outstanding_boundary") and k.get("expected_review"):
        reject("Ambiguous finalization boundaries before CAS")
    active=k.get("outstanding_boundary") or k.get("expected_review")
    if active != request["boundary"]:
        reject("Finalization boundary changed before CAS")
    boundary=pointer(root,workflow,active)
    review=boundary["contract"]==REVIEW
    claim=require_claim(root,workflow,k,active,boundary)
    if matches(state,boundary["dispatch_id"]):
        reject("Ordinary index changed before CAS")
    candidate=copy.deepcopy(state)
    candidate["metadata"]["raw_context"]["agent_outputs"]=proposal["agent_outputs"]
    normalize=finalization_normalizes(root,workflow,k,boundary,request)
    fresh=resolve(root,candidate,{**request,"acceptance":proposal["acceptance"]},review=review,normalize=normalize)
    resolution=pointer(root,workflow,proposal["resolution"])
    expected=dict(fresh["resolution"])
    if review:
        if (expected["receipt"]!=proposal["receipt"]
                or fresh["review"]!=proposal["project_knowledge"].get("review")
                or expected.get("completed_review_cycle")!=proposal.get("completed_review_cycle")):
            reject("Reviewer finalization projection changed before CAS")
    else:
        if fresh["receipt"]!=pointer(root,workflow,proposal["receipt"]):
            reject("Finalization evidence changed before CAS")
        expected["receipt"]=proposal["receipt"]
    if normalize:
        expected["normalized_return"]=normalized_return_projection(root,workflow,boundary,expected)
    if expected!=resolution:
        reject("Finalization projection changed before CAS")
    closed(root,workflow,proposal["project_knowledge"])
    _live_authority(root,state,intent,boundary=boundary,
                    refusal="Finalization attempt or intent provenance changed before CAS")
    worktree.require_parent_idle(root,workflow)
    if for_resolution(root,workflow,active,boundary,claim)!=resolution.get("native_lifecycle"):
        reject("Finalization lifecycle changed before CAS")


def finalize_return(root, state, request):
    """Stage evidence for one atomic index and resolution publication.

    Only the publisher's state CAS accepts the return. Orphaned evidence after
    a pre-CAS failure grants no authority and does not block another attempt.
    """
    from knowledge_request_validation import validate_request
    from knowledge_result_lineage import index, matches
    from knowledge_provenance import store

    validate_request("finalize-return",request)
    k,_,workflow=context(root,state)
    closed(root,workflow,k)
    active=k.get("outstanding_boundary") or k.get("expected_review")
    if active!=request["boundary"]:
        reject("Finalization requires the exact outstanding boundary")
    if k.get("outstanding_boundary") and k.get("expected_review"):
        reject("Ambiguous outstanding finalization boundaries")
    boundary=pointer(root,workflow,active)
    if boundary.get("contract") not in (MUTATION,REVIEW):
        reject("Finalization requires a supported mutation or review boundary")
    review=boundary["contract"]==REVIEW
    if not review and "review_report" in request:
        reject("Review report pointer is only valid for a reviewer boundary")
    if k.get("partial_recovery"):
        reject("Unsettled partial recovery blocks finalization")
    if matches(state,boundary["dispatch_id"]):
        reject("Core return must be indexed only by finalize-return")
    normalize=finalization_normalizes(root,workflow,k,boundary,request)
    payload,_,report=actual_return(root,state,workflow,boundary,request,require_index=False,normalize=normalize)
    if (report["dispatch_boundary"]["outcome"]!="verified"
            or report["transition"]["in_allowed_events"] is not True):
        reject("Ordinary boundary or allowed event unverified; retain outstanding boundary")
    acceptance=store(root,workflow,"finalization-acceptance",report)
    candidate=copy.deepcopy(state)
    index(candidate).append({
        "result_contract":"result-contract/v1","dispatch_id":boundary["dispatch_id"],
        "agent":payload["agent"],"variant":payload["variant"],
        "result_ref":request["return"]["ref"],"acceptance_ref":acceptance["ref"],
    })
    resolution_request={**request,"acceptance":acceptance}
    proposal=resolve(root,candidate,resolution_request,review=review,normalize=normalize)
    if review:
        base_resolution=proposal["resolution"]
        receipt=base_resolution["receipt"]
        if ("review_report" in request)!=("review_report" in base_resolution):
            reject("Review report pointer must match actual completed review disposition")
    else:
        receipt=store(root,workflow,"finalization-receipt",proposal["receipt"])
        base_resolution={**proposal["resolution"],"receipt":receipt}
    if normalize:
        proposal["normalized_return"]=normalized_return_projection(root,workflow,boundary,base_resolution,stage=True)
        base_resolution["normalized_return"]=proposal["normalized_return"]
    resolution=store(root,workflow,"finalization-resolution",base_resolution)
    commit_request={**resolution_request,"receipt":receipt,"resolution":resolution}
    committed=_resolution_fragment(root,candidate,commit_request,proposal,review=review)
    return {**committed,"outcome":"finalized","agent_outputs":index(candidate),
            "acceptance":acceptance,"receipt":receipt,"resolution":resolution,
            "retry_safe":False,"transition_authorized":False}


def complete(root, state):
    k, intent, workflow = context(root, state)
    records = closed(root, workflow, k)
    review = k.get("review")
    # A review delivery a successor withdrew is still physically accepted; it no longer completes.
    from knowledge_projection import withdrawn_deliveries
    # Legacy states without a boundary history or projection log carry no withdrawal.
    history = k.get("boundary_history", [])
    final = history[-1] if records and history else None
    if final is not None:
        verify_corrections(root, state)
    withdrawn = final is not None and (final["ref"], final["sha256"]) in withdrawn_deliveries(
        k, lambda ref: pointer(root, workflow, ref))
    if (state["current_state"] != "CODE_REVIEW" or k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim")
            or not review or review["cycle"] != state["execution"]["review_cycle"]
            or not records or records[-1][0]["contract"] != REVIEW
            or records[-1][1]["outcome"] != "accepted" or withdrawn
            or records[-1][1]["boundary"] != review["boundary"]):
        reject("Completion requires current actual accepted reviewer and no outstanding boundary")
    from knowledge_operations import audit_attempts
    audit_attempts(root, state, records, completion=True)
    require_progress(root, state)
    final_boundary, final_resolution = records[-1]
    if "completed_review_cycle" in final_resolution and (
            final_resolution["completed_review_cycle"] != review["cycle"]
            or review.get("dispatch_cycle") != final_boundary["cycle"]
            or final_resolution.get("review_report") != {"ref":review["report_ref"],"sha256":review["report_sha256"]}):
        reject("Current accepted review differs from committed completed cycle/report")
    evidence_bytes(root, review["report_ref"], review["report_sha256"])
    output = reconcile(root, workflow, k, intent, "complete", review=review["evidence"],state=state)
    output.update(review_boundary=review["boundary"], review_cycle=review["cycle"],
                  review_report_sha256=review["report_sha256"])
    return output
