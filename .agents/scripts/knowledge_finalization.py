"""Prepared finalization intent; the runtime-state CAS remains the only commit point."""
from __future__ import annotations

import re
from check_knowledge_targets import (CheckError, canonical_digest, digest_bytes, evidence_bytes,
    ignored_runtime_ref, optional_regular_path, strict_json, valid_workflow_id)

CONTRACT = "knowledge-core-finalization-journal/v1"
SHA = re.compile(r"^[0-9a-f]{64}$")


def reject(message):
    raise CheckError("core_finalization_conflict", message)


def supports_mutation(boundary):
    from knowledge_core import MUTATION, ROLES
    return (boundary.get("contract")==MUTATION
            and boundary.get("role") in ("implementer","tester")
            and ROLES.get(boundary.get("state"))==boundary.get("role"))


def supports_review(boundary):
    from knowledge_core import REVIEW
    return (boundary.get("contract")==REVIEW
            and boundary.get("state")=="CODE_REVIEW"
            and boundary.get("role")=="code_reviewer")


def supports_finalization(boundary):
    return supports_mutation(boundary) or supports_review(boundary)


def journal_ref(workflow, active):
    valid_workflow_id(workflow)
    if not isinstance(active, dict) or not SHA.fullmatch(active.get("sha256", "")):
        reject("Invalid finalization boundary identity")
    return f".agents/orchestration/runtime/{workflow}-evidence/core-finalization-journal-{active['sha256']}.json"


def read_prepared(root, workflow, active):
    ref = journal_ref(workflow, active)
    if optional_regular_path(root, ref) is None:
        return None
    ignored_runtime_ref(root, workflow, ref)
    raw = evidence_bytes(root, ref)
    value = strict_json(raw, ref, "core_finalization_conflict")
    if (not isinstance(value, dict) or value.get("contract") != CONTRACT
            or value.get("workflow_id") != workflow or value.get("boundary") != active
            or not SHA.fullmatch(value.get("source_state_sha256", ""))):
        reject("Prepared journal identity is invalid")
    return {"ref": ref, "sha256": digest_bytes(raw)}, value


def check_prepared(root, workflow, active, request, expected):
    found = read_prepared(root, workflow, active)
    if found and (found[1].get("request") != request or found[1]["source_state_sha256"] != expected):
        reject("Prepared finalization differs from original input or state preimage")
    return found


def record(workflow, boundary, base_resolution, entry, source_sha, *, indexed=False, indexed_hold=None, profile=None):
    active = base_resolution["boundary"]
    request = {"boundary": active, "return": base_resolution["return"],
               "ordinary_evidence": base_resolution["diagnostic"]}
    if indexed:
        request["acceptance"]=base_resolution["acceptance"]
    if supports_review(boundary) and "review_report" in base_resolution:
        request["review_report"]=base_resolution["review_report"]
    if "context_observation" in base_resolution:
        request["context_observation"]=base_resolution["context_observation"]
    operation = {"contract": CONTRACT, "workflow_id": workflow, "boundary": active,
                 "claim": base_resolution["claim"], "raw_return_sha256": request["return"]["sha256"]}
    value = {**operation, "operation_id": canonical_digest(operation),
            "source_state_sha256": source_sha, "request": request,
            "intent_digest": boundary["intent_digest"], "owner": boundary.get("native_owner"),
            "owner_epoch": boundary.get("owner_epoch"), "native_lifecycle": base_resolution.get("native_lifecycle"),
            "index_entry": entry, "receipt": base_resolution["receipt"],
            "resolution_digest": canonical_digest(base_resolution)}
    if indexed_hold is not None:
        value["indexed_hold"]=indexed_hold
    if profile is not None:
        value["contract_profile"]=profile
    return value


def prepare(root, workflow, boundary, request, base_resolution, entry, expected, *, profile=None):
    from knowledge_provenance import store
    from runtime_state_publication import read_expected_state
    active = request["boundary"]
    read_expected_state(root, f".agents/orchestration/runtime/{workflow}.json", expected)
    found = check_prepared(root, workflow, active, request, expected)
    indexed="acceptance" in request
    hold=None
    if indexed:
        from knowledge_indexed_hold import load_hold, verify_bound_hold
        if found:
            # Never rewrite an already prepared journal to attach a later audit.
            hold=found[1].get("indexed_hold")
        else:
            observation=load_hold(root,workflow,active)
            if observation:
                hold=observation[0]
        if hold is not None:
            verify_bound_hold(root,workflow,boundary,base_resolution,entry,hold)
    value = record(workflow, boundary, base_resolution, entry, expected,indexed=indexed,indexed_hold=hold,profile=profile)
    if value["request"] != request:
        reject("Prepared journal differs from finalization request")
    if found and found[1] != value:
        reject("Prepared finalization evidence or resolution changed")
    # One immutable slot per boundary. A different input cannot create another
    # journal even when it would have a different operation id.
    return store(root, workflow, "finalization-journal", value, identity=active["sha256"])


def verify_committed(root, workflow, boundary, resolution, *, historical=False):
    from knowledge_core import pointer
    ref = resolution.get("finalization_journal")
    if (not supports_finalization(boundary) or not isinstance(ref, dict)
            or ref.get("ref") != journal_ref(workflow, resolution["boundary"])):
        reject("Journaled resolution requires its exact prepared journal")
    value = pointer(root, workflow, ref, historical=historical)
    if not isinstance(value, dict) or not SHA.fullmatch(value.get("source_state_sha256", "")):
        reject("Invalid finalization journal preimage")
    base = {k: v for k, v in resolution.items() if k != "finalization_journal"}
    dispatch = pointer(root, workflow, boundary["dispatch"], historical=historical)
    entry = {"result_contract": "result-contract/v1", "dispatch_id": boundary["dispatch_id"],
             "agent": dispatch["agent"], "variant": dispatch["variant"],
             "result_ref": base["return"]["ref"], "acceptance_ref": base["acceptance"]["ref"]}
    if "result_candidate" in base:
        from knowledge_result_lineage import verify_committed_candidate
        verify_committed_candidate(root,workflow,boundary,base,historical=historical)
        entry["candidate"]=base["result_candidate"]
    indexed="acceptance" in value.get("request",{})
    hold=value.get("indexed_hold")
    if value != record(workflow, boundary, base, entry, value["source_state_sha256"],
                       indexed=indexed,indexed_hold=hold,profile=value.get("contract_profile")):
        reject("Committed resolution differs from prepared finalization journal")
    if hold is not None:
        if not indexed:
            reject("Indexed hold requires original indexed reconciliation")
        from knowledge_indexed_hold import verify_bound_hold
        audit=verify_bound_hold(root,workflow,boundary,base,entry,hold,historical=historical)
        if audit.get("contract_profile")!=value.get("contract_profile"):
            reject("Indexed hold profile differs from journal")
    return value


def require_unprepared(root,state,operation):
    """No competing publication can invalidate an existing prepared intent."""
    k=state.get("execution",{}).get("project_knowledge",{})
    for active in (k.get("outstanding_boundary"),k.get("expected_review")):
        if active and read_prepared(root,state["workflow_id"],active):
            reject("Prepared finalization blocks "+operation+"; reconcile exact original input")


def prepared_status(root, state, active):
    workflow = state["workflow_id"]
    found = read_prepared(root, workflow, active)
    if not found:
        return None
    ref, value = found
    k = state["execution"]["project_knowledge"]
    current = digest_bytes(evidence_bytes(root, f".agents/orchestration/runtime/{workflow}.json"))
    exact = (current == value["source_state_sha256"] and k.get("dispatch_claim") == value.get("claim")
             and k.get("intent", {}).get("sha256") == value.get("intent_digest"))
    return {"status": "prepared" if exact else "conflict", "journal": ref,
            "operation_id": value.get("operation_id"), "retry_safe": False,
            "transition_authorized": False,
            "action": "revalidate_exact_finalization" if exact else "hold_for_reconciliation"}


def committed_status(root,state,*,request=None):
    """Only a state-linked, verified resolution can acknowledge a journal."""
    from knowledge_core import closed
    from knowledge_result_lineage import matches
    from knowledge_lifecycle import current_binding
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    records=closed(root,workflow,k)
    pairs=list(zip(k.get("boundary_history",[]),records))
    selected=pairs[-1:] if request is None else [(ref,(b,e)) for ref,(b,e) in pairs
                                                 if e["boundary"]==request["boundary"]]
    if not selected:
        return None
    if len(selected)!=1:
        reject("Ambiguous committed finalization lineage")
    ref,(boundary,resolution)=selected[0]
    if "finalization_journal" not in resolution:
        return None
    value=verify_committed(root,workflow,boundary,resolution)
    if (resolution["boundary"] in (k.get("outstanding_boundary"),k.get("expected_review"))
            or matches(state,boundary["dispatch_id"])!=[value["index_entry"]]):
        reject("Committed finalization differs from current index or boundary")
    if request is not None:
        if request!=value["request"]:
            reject("Committed finalization differs from original input")
        binding=current_binding(root,workflow)
        if ((binding["session_sha256"] if binding else None)!=value["owner"]
                or (k.get("recovery_authority") and value["owner_epoch"]!=len(k.get("owner_transfers",[])))):
            reject("Committed finalization owner epoch differs from current binding")
    result={"status":"committed","operation_id":value["operation_id"],
            "journal":resolution["finalization_journal"],"resolution":ref,
            "receipt":resolution["receipt"],"acceptance":resolution["acceptance"],
            "ordinary_success":resolution["outcome"]=="accepted",
            "retry_safe":False,"transition_authorized":False}
    if supports_review(boundary):
        if "completed_review_cycle" in resolution:
            if state["execution"]["review_cycle"]<resolution["completed_review_cycle"]:
                reject("Committed reviewer cycle projection is missing")
            result["completed_review_cycle"]=resolution["completed_review_cycle"]
        if (pairs[-1][0]==ref and resolution["outcome"]=="accepted"
                and state["execution"]["review_cycle"]==resolution["completed_review_cycle"]):
            expected={"cycle":resolution["completed_review_cycle"],"dispatch_cycle":boundary["cycle"],
                      "evidence":boundary["readiness"],"report_ref":resolution["review_report"]["ref"],
                      "report_sha256":resolution["review_report"]["sha256"],"boundary":resolution["boundary"],
                      "return":resolution["return"]}
            if k.get("review")!=expected:
                reject("Committed review projection differs from exact resolution")
    return result
