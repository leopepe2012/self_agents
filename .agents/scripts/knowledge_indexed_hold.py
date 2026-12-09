"""Conservative audit for unresolved legacy indexed returns.

A hold is an immutable observation, not acceptance, a resolution, retirement,
or proof of cessation. Only exact original reconciliation can close this lane.
"""
from __future__ import annotations

from check_knowledge_targets import (CheckError, canonical_digest, digest_bytes,
    evidence_bytes, ignored_runtime_ref, optional_regular_path, strict_json)
from knowledge_core import check_pointer_identity, pointer

CONTRACT="knowledge-core-indexed-hold/v1"


def reject(message):
    raise CheckError("core_indexed_hold_invalid",message)


def slot(workflow,active):
    return f".agents/orchestration/runtime/{workflow}-evidence/core-finalization-indexed-hold-{active['sha256']}.json"


def load_hold(root,workflow,active):
    ref=slot(workflow,active)
    if optional_regular_path(root,ref) is None:
        return None
    ignored_runtime_ref(root,workflow,ref)
    raw=evidence_bytes(root,ref)
    value=strict_json(raw,ref,"core_indexed_hold_invalid")
    if (not isinstance(value,dict) or value.get("contract")!=CONTRACT
            or value.get("workflow_id")!=workflow or value.get("boundary")!=active
            or value.get("decision")!="retain_boundary_and_owner"
            or value.get("audit_digest")!=canonical_digest({k:v for k,v in value.items() if k!="audit_digest"})):
        reject("Invalid retained indexed hold observation")
    return {"ref":ref,"sha256":digest_bytes(raw)},value


def read_hold(root,state,active):
    workflow=state["workflow_id"]
    found=load_hold(root,workflow,active)
    if found is None:
        return None
    ref,value=found
    current=digest_bytes(evidence_bytes(root,f".agents/orchestration/runtime/{workflow}.json"))
    k=state["execution"]["project_knowledge"]
    from knowledge_result_lineage import matches
    boundary=pointer(root,workflow,active)
    exact=(value.get("source_state_sha256")==current
           and value.get("claim")==k.get("dispatch_claim")
           and value.get("index_rows")==matches(state,boundary["dispatch_id"]))
    return {"status":"recorded" if exact else "historical_observation",
            "audit":ref,
            "decision":"retain_boundary_and_owner","retry_safe":False,
            "transition_authorized":False,"release_authorized":False}


def alias_observation(root,workflow,alias):
    # These are observed-now bytes, NEVER original evidence pins.
    try:
        check_pointer_identity(root,workflow,{"ref":alias,"sha256":"0"*64})
        return {"status":"observed_now","sha256":digest_bytes(evidence_bytes(root,alias))}
    except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError):
        return {"status":"unavailable_or_unreadable"}


def snapshot_delta(before,after):
    return sorted(path for path in set(before)|set(after)
                  if path not in before or path not in after or before[path]!=after[path])


def validate_snapshot(root,workflow,boundary,value,*,historical=False):
    snapshot=value.get("observed_snapshot")
    if snapshot is None:
        return
    baseline=pointer(root,workflow,boundary["baseline"],historical=historical)
    if (not isinstance(snapshot,dict) or set(snapshot)!={"contract","head","entries"}
            or snapshot["contract"]!=baseline["contract"] or snapshot["head"]!=baseline["head"]
            or not isinstance(snapshot["entries"],dict)
            or snapshot_delta(baseline["entries"],snapshot["entries"])!=value.get("retained_delta_paths")):
        reject("Retained indexed hold snapshot differs from observed delta")


def capture_snapshot(root,state,boundary,status):
    from check_knowledge_targets import capture_v2_baseline, strict_v6_git_boundary
    from knowledge_core import controls_for_state
    try:
        controls=controls_for_state(root,state)
        strict_v6_git_boundary(root,controls)
        snapshot=capture_v2_baseline(root,controls=controls,frontier=boundary["baseline"])
        validate_snapshot(root,state["workflow_id"],boundary,
                          {"observed_snapshot":snapshot,"retained_delta_paths":status.get("unreconciled_paths")})
        return snapshot,None
    except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError):
        return None,"snapshot_unavailable_or_delta_changed"


def verify_bound_hold(root,workflow,boundary,resolution,entry,ref,*,historical=False):
    # The journal pins observed evidence, not original index-time hashes.
    if not isinstance(ref,dict) or ref.get("ref")!=slot(workflow,resolution["boundary"]):
        reject("Indexed hold must use exact boundary audit slot")
    value=pointer(root,workflow,ref,historical=historical)
    if (value.get("contract")!=CONTRACT or value.get("workflow_id")!=workflow
            or value.get("boundary")!=resolution["boundary"]
            or value.get("claim")!=resolution["claim"]
            or value.get("dispatch_id")!=boundary["dispatch_id"]
            or value.get("intent",{}).get("sha256")!=boundary["intent_digest"]
            or value.get("intent_provenance")!=boundary.get("intent_provenance")
            or value.get("owner")!=boundary.get("native_owner")
            or value.get("owner_epoch")!=boundary.get("owner_epoch")
            or value.get("baseline")!=boundary.get("baseline")
            or value.get("review_readiness")!=boundary.get("readiness")
            or value.get("index_rows")!=[entry]
            or value.get("original_hashes_verified") is not False
            or value.get("decision")!="retain_boundary_and_owner"
            or value.get("audit_digest")!=canonical_digest({k:v for k,v in value.items() if k!="audit_digest"})):
        reject("Indexed hold differs from reconciled boundary or original index")
    validate_snapshot(root,workflow,boundary,value,historical=historical)
    return value


def observation(root,state,request,expected,*,include_snapshot=True,prepared_allowed=False):
    from knowledge_core import context, closed, require_claim, MUTATION
    from knowledge_provenance import check_live
    from knowledge_lifecycle import current_binding
    from knowledge_recovery import recovery_status
    from knowledge_result_lineage import matches
    import knowledge_worktree as worktree
    k,intent,workflow=context(root,state)
    from knowledge_finalization import supports_finalization
    active=k.get("outstanding_boundary") or k.get("expected_review")
    if (active!=request["boundary"] or not active
            or (k.get("outstanding_boundary") and k.get("expected_review"))):
        reject("Indexed hold requires exact outstanding boundary")
    boundary=pointer(root,workflow,active)
    if (not supports_finalization(boundary)
            or boundary["state"]!=state["current_state"] or boundary["role"]!=state.get("active_agent")
            or boundary["intent_digest"]!=k["intent"]["sha256"]):
        reject("Indexed hold boundary differs from current stage or intent")
    worktree.verify_identity(root,state)
    worktree.require_parent_idle(root,workflow)
    closed(root,workflow,k)
    claim=require_claim(root,workflow,k,active,boundary)
    provenance,owner=check_live(root,state,intent)
    binding=current_binding(root,workflow)
    if (provenance!=boundary.get("intent_provenance") or owner!=boundary.get("native_owner")
            or (binding["session_sha256"] if binding else None)!=owner
            or (k.get("recovery_authority") and boundary.get("owner_epoch")!=len(k.get("owner_transfers",[])))):
        reject("Indexed hold owner or intent provenance changed")
    rows=matches(state,boundary["dispatch_id"])
    status=recovery_status(root,state)
    if not rows and not (prepared_allowed and status.get("finalization")):
        reject("Hold requires an existing ordinary return index or prepared finalization")
    aliases=[{"result":alias_observation(root,workflow,row.get("result_ref")),
              "acceptance":alias_observation(root,workflow,row.get("acceptance_ref"))}
             for row in rows]
    value={"contract":CONTRACT,"workflow_id":workflow,"boundary":active,
           "dispatch_id":boundary["dispatch_id"],"claim":claim,"source_state_sha256":expected,
           "intent":k["intent"],"intent_provenance":provenance,"owner":owner,
           "owner_epoch":boundary.get("owner_epoch"),"native_lifecycle":status["native_lifecycle"],
           "index_rows":rows,"observed_aliases":aliases,"original_hashes_verified":False,
           "baseline":boundary.get("baseline"),"retained_delta_paths":status.get("unreconciled_paths"),
           "delta_error":status.get("delta_error"),"retained_markers":status["retained_markers"],
           "prepared_finalization":status.get("finalization"),"partial_recovery":k.get("partial_recovery"),
           "reason":request["reason"],"reason_source":"cooperating-caller-declaration",
           "decision":"retain_boundary_and_owner",
           "pending_obligations":["recover_original_evidence","reconcile_retained_delta",
                                  "verify_cessation_and_independent_retirement_before_release"]}
    if boundary["contract"]!=MUTATION:
        value["review_readiness"]=boundary["readiness"]
    if k.get("contract_profile") is not None:
        value["contract_profile"]=k["contract_profile"]
    if include_snapshot:
        if boundary["contract"]==MUTATION:
            value["observed_snapshot"],value["snapshot_error"]=capture_snapshot(root,state,boundary,status)
        else:
            value["observed_snapshot"],value["snapshot_error"]=None,"review_readiness_only"
    return {**value,"audit_digest":canonical_digest(value)}


def record_hold(root,state,request,*,expected,operation="record-indexed-hold"):
    """Caller holds the ordinary state lock. No state mutation or source rollback."""
    from knowledge_request_validation import validate_request
    from knowledge_provenance import store
    from runtime_state_publication import read_expected_state
    validate_request(operation,request)
    workflow=state["workflow_id"]
    state_ref=f".agents/orchestration/runtime/{workflow}.json"
    read_expected_state(root,state_ref,expected)
    found=load_hold(root,workflow,request["boundary"])
    # Historical v1 observations without snapshot remain exactly replayable.
    value=observation(root,state,request,expected,
                      include_snapshot=not found or "observed_snapshot" in found[1],
                      prepared_allowed=operation=="record-finalization-hold")
    if found and found[1]!=value:
        reject("Indexed hold observation changed; retain original audit")
    read_expected_state(root,state_ref,expected)
    # Exact immutable slot; changed requests cannot overwrite prior audit.
    audit=store(root,workflow,"finalization-indexed-hold",value,
                identity=request["boundary"]["sha256"])
    read_expected_state(root,state_ref,expected)
    return {"outcome":"indexed_hold_recorded","audit":audit,"state_sha256":expected,
            "ordinary_success":False,"retry_safe":False,"transition_authorized":False,
            "release_authorized":False}
