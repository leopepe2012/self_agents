"""Prepared finalization intent; the runtime-state CAS remains the only commit point."""
from __future__ import annotations

import re
from check_knowledge_targets import (CheckError, canonical_digest, digest_bytes, evidence_bytes,
    ignored_runtime_ref, optional_regular_path, strict_json, valid_workflow_id)

CONTRACT = "knowledge-core-finalization-journal/v1"
CONTRACT_V2 = "knowledge-core-finalization-journal/v2"
CONTRACT_V3 = "knowledge-core-finalization-journal/v3"
CONTRACT_V4 = "knowledge-core-finalization-journal/v4"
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
    if (not isinstance(value, dict) or value.get("contract") not in (CONTRACT, CONTRACT_V2, CONTRACT_V3, CONTRACT_V4)
            or value.get("workflow_id") != workflow or value.get("boundary") != active
            or not SHA.fullmatch(value.get("source_state_sha256", ""))):
        reject("Prepared journal identity is invalid")
    return {"ref": ref, "sha256": digest_bytes(raw)}, value


def check_prepared(root, workflow, active, request, expected):
    found = read_prepared(root, workflow, active)
    from knowledge_operations import same_frontier
    if found and (found[1].get("request") != request or not same_frontier(
            root, workflow, found[1]["source_state_sha256"], expected)):
        reject("Prepared finalization differs from original input or state preimage")
    return found


def normalized_return_v1(root, workflow, boundary, resolution, *, historical=False):
    """Replay deterministic identity from exact retained ordinary bytes, not aliases.

    The existing ordinary checker, claim/lifecycle fences and candidate ingestion
    remain mandatory. This projection never substitutes for the original return.
    """
    from knowledge_core import CLAIM, pointer
    from knowledge_result_lineage import verify_committed_candidate
    from check_result_contract import extract_payload, normalize_envelope_v1, Refusal
    candidate = verify_committed_candidate(root, workflow, boundary, resolution, historical=historical)
    claim = pointer(root, workflow, resolution["claim"], historical=historical)
    if claim != {"contract": CLAIM, "workflow_id": workflow, "boundary": resolution["boundary"],
                 "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}:
        reject("Normalized return claim differs from exact boundary")
    dispatch = pointer(root, workflow, boundary["dispatch"], historical=historical)
    raw = pointer(root, workflow, candidate["raw_snapshot"], json=False, historical=historical)
    try:
        payload, errors = extract_payload(raw.decode("utf-8-sig"))
        envelope, errors = normalize_envelope_v1(dispatch, payload, errors)
    except (UnicodeError, Refusal, KeyError, TypeError) as exc:
        reject("Retained return normalization refused: " + str(exc))
    if errors or not isinstance(envelope, dict):
        reject("Retained return normalization invalid")
    return {"contract": "knowledge-normalized-return/v1", "dispatch": boundary["dispatch"],
            "claim": resolution["claim"], "raw_return": resolution["return"],
            "raw_snapshot": candidate["raw_snapshot"], "envelope": envelope}


def normalized_preparation_v2(root,workflow,boundary,resolution,projection,*,historical=False):
    """Replay explicit preparation compile reference from retained exact bytes."""
    from knowledge_core import pointer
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
    return {**projection,"contract":"knowledge-normalized-return/v2","envelope":envelope,
            "compile_evidence":{"original":compile_pointer,"snapshot":compile_snapshot}}


def normalized_nonprotected_v3(root,workflow,boundary,resolution,*,historical=False,stage=False):
    """Retain exact ordinary inputs without creating a protected candidate or index shape."""
    from knowledge_core import CLAIM, pointer, check_pointer_identity, normalized_variant
    from knowledge_artifact_history import retain_bytes, publish
    from knowledge_delivery_revision import snapshot_ref
    from knowledge_lifecycle import verify_retained
    from check_result_contract import extract_payload, normalize_envelope_v1, Refusal
    from knowledge_stage_evidence import has_preparation_compile_reference
    if resolution.get("result_candidate") is not None or resolution.get("correction_lineage"):
        reject("Non-protected normalized journal cannot reinterpret candidate or correction history")
    lifecycle=resolution.get("native_lifecycle")
    if not isinstance(lifecycle,dict) or lifecycle.get("status") not in ("completed","failed","aborted"):
        reject("Non-protected normalized journal requires actual terminal lifecycle")
    claim=pointer(root,workflow,resolution["claim"],historical=historical)
    if claim!={"contract":CLAIM,"workflow_id":workflow,"boundary":resolution["boundary"],
              "dispatch_id":boundary["dispatch_id"],"intent_digest":boundary["intent_digest"]}:
        reject("Normalized return claim differs from exact boundary")
    verify_retained(root,workflow,resolution["boundary"],boundary,resolution["claim"],lifecycle,historical=historical)
    dispatch=pointer(root,workflow,boundary["dispatch"],historical=historical)
    if not normalized_variant(boundary,dispatch):
        reject("Non-protected journal has unsupported dispatch variant")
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
        projection=normalized_preparation_v2(root,workflow,boundary,resolution,projection,historical=historical)
        projection["contract"]="knowledge-normalized-return/v3"
    elif payload==envelope:
        reject("Non-protected normalized journal requires an actual omitted identity or compile reference")
    report=pointer(root,workflow,snapshots["acceptance_snapshot"],historical=historical)
    event=projection["envelope"].get("proposed_event")
    if (report.get("result_contract")!="result-contract/v1" or report.get("dispatch_id")!=boundary["dispatch_id"]
            or report.get("variant")!=dispatch["variant"] or report.get("schema")!={"outcome":"valid","errors":[]}
            or report.get("dispatch_boundary")!={"outcome":"verified","reasons":[]}
            or report.get("transition")!={"outcome":"not_evaluated","proposed_event":event,"in_allowed_events":True}
            or event not in dispatch["allowed_events"] or report.get("transition_authorized") is not False):
        reject("Normalized journal acceptance differs from retained ordinary return")
    return projection


def record(workflow, boundary, base_resolution, entry, source_sha, *, indexed=False, indexed_hold=None, profile=None,
           normalized_return=None, historical=False):
    from knowledge_lifecycle import historical_owner
    owner = historical_owner(boundary, historical=historical)
    identity = ({"owner": owner, "owner_epoch": boundary.get("owner_epoch")} if owner
                else {"attempt_id": boundary["attempt_id"]})
    active = base_resolution["boundary"]
    request = {"boundary": active, "return": base_resolution["return"],
               "ordinary_evidence": base_resolution["diagnostic"]}
    if indexed:
        request["acceptance"]=base_resolution["acceptance"]
    if supports_review(boundary) and "review_report" in base_resolution:
        request["review_report"]=base_resolution["review_report"]
    if "context_observation" in base_resolution:
        request["context_observation"]=base_resolution["context_observation"]
    version=CONTRACT
    if normalized_return is not None:
        version={"knowledge-normalized-return/v1":CONTRACT_V2,
                 "knowledge-normalized-return/v2":CONTRACT_V3,
                 "knowledge-normalized-return/v3":CONTRACT_V4}[normalized_return["contract"]]
    operation = {"contract": version,
                 "workflow_id": workflow, "boundary": active,
                 "claim": base_resolution["claim"], "raw_return_sha256": request["return"]["sha256"]}
    value = {**operation, "operation_id": canonical_digest(operation),
            "source_state_sha256": source_sha, "request": request,
            "intent_digest": boundary["intent_digest"], **identity,
            "native_lifecycle": base_resolution["native_lifecycle"],
            "index_entry": entry, "receipt": base_resolution["receipt"],
            "resolution_digest": canonical_digest(base_resolution)}
    if normalized_return is not None:
        value["normalized_return"]=normalized_return
    if indexed_hold is not None:
        value["indexed_hold"]=indexed_hold
    if profile is not None:
        value["contract_profile"]=profile
    return value


def prepare(root, workflow, boundary, request, base_resolution, entry, expected, *, profile=None,normalize=False):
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
    # New protected finalizations retain a versioned projection. Prepared v1
    # journals and previously indexed returns preserve their original encoding.
    normalized = None
    if not indexed and "result_candidate" in base_resolution and (not found or found[1]["contract"] in (CONTRACT_V2, CONTRACT_V3)):
        normalized = normalized_return_v1(root, workflow, boundary, base_resolution)
        from knowledge_stage_evidence import has_preparation_compile_reference
        if has_preparation_compile_reference(normalized["envelope"]):
            # Stage exact dependency snapshots before journal preparation, but
            # only the existing state CAS can publish authoritative resolution.
            from knowledge_core import pointer
            from knowledge_artifact_history import publish
            receipt=pointer(root,workflow,base_resolution["receipt"])
            publish(root,workflow,boundary,base_resolution,receipt)
            normalized=normalized_preparation_v2(root,workflow,boundary,base_resolution,normalized)
    elif not indexed and "result_candidate" not in base_resolution and normalize and (not found or found[1]["contract"]==CONTRACT_V4):
        normalized=normalized_nonprotected_v3(root,workflow,boundary,base_resolution,stage=True)
    source = found[1]["source_state_sha256"] if found else expected
    value = record(workflow, boundary, base_resolution, entry, source,indexed=indexed,indexed_hold=hold,
                   profile=profile,normalized_return=normalized)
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
    normalized = None
    if value.get("contract") in (CONTRACT_V2, CONTRACT_V3):
        from workflow_definition import S_CONTRACT_PROFILE
        if indexed or "result_candidate" not in base or value.get("contract_profile") != S_CONTRACT_PROFILE:
            reject("Normalized journal requires a fresh protected return")
        normalized = normalized_return_v1(root, workflow, boundary, base, historical=historical)
        if value["contract"]==CONTRACT_V3:
            normalized=normalized_preparation_v2(root,workflow,boundary,base,normalized,historical=historical)
        else:
            from knowledge_stage_evidence import has_preparation_compile_reference
            if has_preparation_compile_reference(normalized["envelope"]):
                reject("Preparation compile reference requires versioned journal v3")
    elif value.get("contract")==CONTRACT_V4:
        from workflow_definition import HARNESS_CONTRACT_PROFILE
        if indexed or "result_candidate" in base or value.get("contract_profile") not in (None,HARNESS_CONTRACT_PROFILE):
            reject("Non-protected normalized journal differs from supported fresh profile")
        normalized=normalized_nonprotected_v3(root,workflow,boundary,base,historical=historical)
    if value != record(workflow, boundary, base, entry, value["source_state_sha256"],
                       indexed=indexed,indexed_hold=hold,profile=value.get("contract_profile"),
                       normalized_return=normalized,historical=historical):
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
    from knowledge_operations import same_frontier
    exact = (same_frontier(root, workflow, value["source_state_sha256"], current) and k.get("dispatch_claim") == value.get("claim")
             and k.get("intent", {}).get("sha256") == value.get("intent_digest"))
    return {"status": "prepared" if exact else "conflict", "journal": ref,
            "operation_id": value.get("operation_id"), "retry_safe": False,
            "transition_authorized": False,
            "action": "revalidate_exact_finalization" if exact else "hold_for_reconciliation"}


def committed_status(root,state,*,request=None):
    """Only a state-linked, verified resolution can acknowledge a journal."""
    from knowledge_core import closed
    from knowledge_result_lineage import matches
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
        if value["attempt_id"] != boundary["attempt_id"]:
            reject("Committed finalization differs from original attempt")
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
