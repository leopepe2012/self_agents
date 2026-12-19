"""S explicit rejection for objectively invalid result contracts/context evidence.

Conservative recovery lane: actual native terminal, exact provisional candidate
when present, no unresolved mutation/independent advisor checkpoint. No schema
failure is inferred to be an infrastructure exemption or ordinary return.
"""
import argparse
import copy
from check_knowledge_targets import CheckError, canonical_digest, capture_v2_baseline, changed_paths_v2, strict_v6_git_boundary
from workflow_definition import s_profile

RESOLUTION_V2="knowledge-core-resolution/v2"
REJECTION="knowledge-core-return-rejection/v1"
BLOCKED_EVENTS={"PREPARE_CODEBASE":"preparation_blocked",
                "PRE_IMPLEMENT_TESTING":"pre_testing_blocked",
                "IMPLEMENTATION":"blocked","REMEDIATION":"blocked",
                "TESTING":"testing_blocked","CODE_REVIEW":"blocked"}
NO_RESUME=frozenset(("CODE_REVIEW","REMEDIATION"))


def reject(message):
    raise CheckError("core_return_rejection_invalid",message)


def is_rejected(resolution):
    return resolution.get("contract")==RESOLUTION_V2 and resolution.get("return_disposition")=="rejected"


def verify_rejected_route(source,event,target,blocker):
    if (target!="BLOCKED" or event!=BLOCKED_EVENTS.get(source) or not isinstance(blocker,dict)
            or blocker.get("resume_target")!=source or not isinstance(blocker.get("reason"),str)
            or not blocker["reason"].strip()):
        reject("Rejected return requires exact original BLOCKED route and recorded blocker")


SAFE_CONTEXT_FINDINGS=frozenset(("receipt_incomplete","receipt_mismatch","gate_path_unresolvable"))


def verify_rejection_boundary_evidence(boundary,evidence,*,verified_delta=False):
    """Independently check the boundary even when schema invalidity skips it."""
    from knowledge_core import MUTATION,REVIEW
    if not isinstance(evidence,dict) or evidence.get("dispatch_id")!=boundary["dispatch_id"]:
        reject("Rejection ordinary evidence identity differs")
    delta=evidence.get("actual_changed_paths")
    if (evidence.get("out_of_scope_paths")!=[] or not isinstance(delta,list)
            or any(not isinstance(path,str) for path in delta)
            or len(delta)!=len(set(delta))
            or (delta and (not verified_delta or not set(delta)<=set(boundary.get("allowed_paths",[]))))):
        reject("Rejection evidence contains unresolved mutation or scope findings")
    if boundary["contract"]==MUTATION:
        if evidence.get("method")!="baseline_comparison" or evidence.get("baseline_ref")!=boundary["baseline"]["ref"]:
            reject("Rejection evidence differs from pinned mutation baseline")
    elif boundary["contract"]==REVIEW:
        if evidence.get("method")!="tool_history" or evidence.get("mutation_observed") is not False or delta:
            reject("Rejection reviewer evidence must establish no observed mutation")
    else:
        reject("Unknown rejected boundary")


def checker_classification(dispatch,raw,checker,*,allow_artifact=False):
    from check_result_contract import extract_payload
    try:
        payload,errors=extract_payload(raw.decode("utf-8-sig"))
    except UnicodeError:
        reject("Unreadable raw return requires explicit integrity review")
    if isinstance(payload,dict):
        if (any(key in payload and payload[key]!=dispatch[key]
                for key in ("workflow_id","dispatch_id","agent","variant","current_state","invocation_kind"))
                or ("executor_agent" in payload and payload["executor_agent"]!=dispatch["agent"])
                or any(key in payload and payload[key]!=dispatch["assurance"][key]
                    for key in ("bundle_sha256","prompt_sha256") if key in dispatch.get("assurance",{}))):
            reject("Foreign return identity requires explicit integrity review")
    if (checker.get("result_contract")!="result-contract/v1" or checker.get("dispatch_id")!=dispatch["dispatch_id"]
            or checker.get("variant")!=dispatch["variant"] or checker.get("transition_authorized") is not False):
        reject("Rejection checker identity differs")
    schema=checker.get("schema",{})
    boundary=checker.get("dispatch_boundary",{})
    transition=checker.get("transition",{})
    if (schema.get("outcome")=="invalid" and isinstance(schema.get("errors"),list) and schema["errors"]
            and boundary=={"outcome":"not_verified","reasons":["schema_invalid"]}
            and transition=={"outcome":"not_evaluated","proposed_event":None,"in_allowed_events":None}):
        return "contract_violation","schema_invalid"
    reasons=boundary.get("reasons")
    if (schema=={"outcome":"valid","errors":[]} and not errors and isinstance(payload,dict)
            and boundary.get("outcome")=="not_verified" and isinstance(reasons,list) and reasons
            and all(isinstance(r,str) and r in SAFE_CONTEXT_FINDINGS for r in reasons)
            and transition=={"outcome":"not_evaluated","proposed_event":payload.get("proposed_event"),"in_allowed_events":True}
            and payload.get("proposed_event") in dispatch["allowed_events"]):
        return "evidence_invalid","context_preflight_unverified"
    if (allow_artifact and schema=={"outcome":"valid","errors":[]} and not errors
            and isinstance(payload,dict) and all(payload.get(key)==dispatch.get(key)
                for key in ("workflow_id","dispatch_id","agent","variant","current_state","invocation_kind"))
            and payload.get("executor_agent")==dispatch["agent"]
            and boundary=={"outcome":"verified","reasons":[]}
            and transition=={"outcome":"not_evaluated","proposed_event":payload.get("proposed_event"),"in_allowed_events":True}
            and payload.get("proposed_event") in dispatch["allowed_events"]):
        return "artifact_mismatch","sealed_evidence_drift"
    reject("Return is not eligible for conservative rejection; preserve boundary for review")


def checked_rejection(root,workflow,boundary,raw_ref,ordinary_ref,checker_ref,*,fresh_normalized=False):
    from knowledge_core import pointer
    from check_result_contract import build_report, Refusal
    raw=pointer(root,workflow,raw_ref,json=False)
    dispatch=pointer(root,workflow,boundary["dispatch"])
    evidence=pointer(root,workflow,ordinary_ref)
    # Refuse identity/scope violations before invoking the checker.
    verify_rejection_boundary_evidence(boundary,evidence,verified_delta=True)
    try:
        _,checker,_=build_report(argparse.Namespace(dispatch=boundary["dispatch"]["ref"],
            result=raw_ref["ref"],boundary_evidence=ordinary_ref["ref"]),root)
        if fresh_normalized and checker["schema"]["outcome"]=="invalid":
            from knowledge_core import normalized_variant
            if normalized_variant(boundary,dispatch):
                from check_result_contract import extract_payload
                from knowledge_stage_evidence import has_preparation_compile_reference
                payload,_=extract_payload(raw.decode("utf-8-sig"))
                if boundary["state"]=="PREPARE_CODEBASE" and has_preparation_compile_reference(payload):
                    reject("Preparation compile reference requires core finalization or exact evidence review")
                _,normalized,_=build_report(argparse.Namespace(dispatch=boundary["dispatch"]["ref"],
                    result=raw_ref["ref"],boundary_evidence=ordinary_ref["ref"]),root,normalize=True)
                if normalized["schema"]["outcome"]=="valid":
                    reject("Fresh return has valid normalized schema; use finalize-return or retain boundary for evidence review")
    except Refusal as exc:
        reject("Checker refusal requires explicit evidence review: "+str(exc))
    for ref in (raw_ref,ordinary_ref,boundary["dispatch"]):
        pointer(root,workflow,ref,json=False)
    if checker!=pointer(root,workflow,checker_ref):
        reject("Rejection checker differs from actual report")
    category,code=checker_classification(dispatch,raw,checker,allow_artifact=True)
    verify_rejection_boundary_evidence(boundary,evidence,verified_delta=category=="artifact_mismatch")
    verify_claimed_delta(raw,evidence,boundary)
    return raw,category,code


def verify_claimed_delta(raw,evidence,boundary):
    from check_result_contract import extract_payload
    payload,_=extract_payload(raw.decode("utf-8-sig"))
    if isinstance(payload,dict) and isinstance(payload.get("changed_paths"),list):
        declared=payload["changed_paths"]
        if (any(not isinstance(path,str) for path in declared)
                or not set(declared)<=set(boundary.get("allowed_paths",[]))
                or set(declared)!=set(evidence["actual_changed_paths"])):
            reject("Claimed return mutation differs from ordinary scope evidence")


def tester_projection_mismatches(root,workflow,boundary,revision,raw_return,*,historical=False):
    """Compare actual result projection to the original sealed report, not today's alias."""
    from check_result_contract import extract_payload
    from check_knowledge_targets import strict_json
    from knowledge_stage_evidence import pre_projection,yaml_scalar,tester_allowed_events
    from knowledge_delivery_revision import chain
    value=chain(root,workflow,boundary,revision,historical=historical)[-1]
    record,sealed=value[1],value[2]
    pre=boundary["state"]=="PRE_IMPLEMENT_TESTING"
    report=pre_projection(sealed) if pre else strict_json(sealed,"sealed report","core_return_rejection_invalid")
    payload,errors=extract_payload(raw_return.decode("utf-8-sig"))
    if errors or not isinstance(payload,dict):
        reject("Projection mismatch requires exact schema-valid return")
    projection=payload["result"]["pre_test_report" if pre else "test_report"]
    if projection["cycle_token"]!=record["cycle_token"]:
        reject("Tester cycle identity mismatch requires explicit integrity review")
    expected={"report_ref":record["report"]["ref"],"status":report["status"]}
    if pre:
        expected["manifest_ref"]=report["manifest_ref"]
    differences=[]
    for key,value in expected.items():
        if projection.get(key)!=value:
            actual=projection.get(key)
            if key.endswith("_ref") and actual is not None:
                from check_knowledge_targets import relative_posix
                if not isinstance(actual,str) or not relative_posix(actual) or not actual.startswith(f".agents/orchestration/runtime/{workflow}-evidence/"):
                    reject("Foreign artifact reference requires explicit integrity review")
            differences.append({"field":key,"expected":value,"observed":actual})
    classes=({yaml_scalar(row["classification"]) for row in report["blockers"]} if pre else
             {row["classification"] for row in report.get("failures",[])})
    events=tester_allowed_events(boundary["state"],report["status"],classes)
    if payload["proposed_event"] not in events:
        differences.append({"field":"proposed_event","expected":sorted(events),"observed":payload["proposed_event"]})
    return differences


def review_artifact_mismatch(raw_return,report):
    from check_result_contract import extract_payload
    from knowledge_stage_evidence import verify_review_report
    payload,errors=extract_payload(raw_return.decode("utf-8-sig"))
    if errors or not isinstance(payload,dict):
        reject("Review mismatch requires exact schema-valid return")
    try:
        verify_review_report(report,payload["result"])
    except (CheckError,ValueError,UnicodeError):
        return True
    return False


def artifact_drift(root,state,boundary,revision):
    """Derive exact changed live bytes from the sealed dependency set, not caller claims."""
    from knowledge_delivery_revision import chain,snapshot_ref,flatten,equivalent,correction_count,correction_limit
    from check_knowledge_targets import evidence_bytes,digest_bytes
    workflow=state["workflow_id"]
    if boundary["role"]!="tester" or not revision:
        reject("Artifact rejection requires a pinned tester delivery revision")
    history=chain(root,workflow,boundary,revision)
    value=history[-1][1]
    expected={p["ref"]:p for p in [value["report"],*flatten(value["dependencies"])]}
    differences=[]
    for ref,p in sorted(expected.items()):
        raw=evidence_bytes(root,ref)
        actual=digest_bytes(raw)
        if actual!=p["sha256"]:
            differences.append({"expected":p,"observed":snapshot_ref(workflow,actual)})
    if not differences:
        reject("No deterministic sealed artifact mismatch; eligible return cannot be revoked")
    # A mechanically correctable report-only difference belongs to redeliver.
    if len(differences)==1 and differences[0]["expected"]==value["report"]:
        raw=evidence_bytes(root,value["report"]["ref"])
        try:
            mechanical=equivalent(boundary["state"],history[-1][2],raw)
        except (CheckError,ValueError,UnicodeError):
            mechanical=False
        k=state["execution"]["project_knowledge"]
        if mechanical and correction_count(root,workflow,k,boundary,revision)<correction_limit(root,k,boundary):
            reject("Mechanical correction remains available; use redeliver first")
    return differences


def verify_artifact_drift(root,workflow,boundary,revision,differences,*,historical=False):
    from knowledge_core import pointer
    from knowledge_delivery_revision import chain,snapshot_ref,flatten
    if boundary["role"]!="tester" or not revision:
        reject("Artifact rejection lacks pinned tester delivery")
    value=chain(root,workflow,boundary,revision,historical=historical)[-1][1]
    expected={p["ref"]:p for p in [value["report"],*flatten(value["dependencies"])]}
    if not isinstance(differences,list) or not differences:
        reject("Artifact rejection lacks exact mismatch evidence")
    seen=set()
    for item in differences:
        p=item["expected"]
        observed=item["observed"]
        if (p.get("ref") in seen or expected.get(p.get("ref"))!=p
                or p["sha256"]==observed.get("sha256")
                or observed!=snapshot_ref(workflow,observed.get("sha256"))):
            reject("Artifact mismatch differs from sealed dependency identity")
        seen.add(p["ref"])
        pointer(root,workflow,observed,json=False,historical=historical)


def proposal(root,state,request):
    from knowledge_core import context, pointer, closed, require_claim, reconcile, same_reconciliation, MUTATION, REVIEW
    from knowledge_lifecycle import for_resolution
    from knowledge_result_lineage import matches,verified_record
    from knowledge_delivery_revision import chain,current_revision
    import knowledge_worktree as worktree
    k,intent,workflow=context(root,state)
    if not s_profile(k):
        reject("Explicit return rejection requires pinned S profile")
    closed(root,workflow,k)
    active=k.get("outstanding_boundary") or k.get("expected_review")
    if not active or k.get("partial_recovery"):
        reject("Rejection requires active boundary without unresolved partial recovery")
    if k.get("correction_boundary") or k.get("correction_claim"):
        # A settled rejection is a fresh retry linked to its immutable predecessor; it never reopens a live correction.
        reject("Outstanding correction must settle before explicit rejection")
    worktree.require_parent_idle(root,workflow)
    b=pointer(root,workflow,active)
    if (b["state"]!=state["current_state"] or b["role"]!=state["active_agent"]
            or b["intent_digest"]!=k["intent"]["sha256"]):
        reject("Rejected boundary differs from original stage/intent")
    claim=require_claim(root,workflow,k,active,b)
    lifecycle=for_resolution(root,workflow,active,b,claim)
    if not lifecycle:
        reject("Explicit rejection requires observed native terminal")
    rows=matches(state,b["dispatch_id"])
    candidate=None
    if rows:
        if len(rows)!=1 or not rows[0].get("candidate") or request.get("candidate")!=rows[0]["candidate"]:
            reject("Rejection requires exact current provisional candidate")
        candidate=request["candidate"]
        record=verified_record(root,workflow,b,candidate)
        if (record["boundary"]!=active or record["return"]!=request["raw_return"]
                or record["acceptance"]!=request["checker"] or record["ordinary_evidence"]!=request["ordinary_evidence"]
                or rows[0].get("result_ref")!=record["return"]["ref"]
                or rows[0].get("acceptance_ref")!=record["acceptance"]["ref"]):
            reject("Rejection candidate evidence differs from current index")
    elif request.get("candidate") is not None:
        reject("Stale provisional candidate; no matching index")
    reason=request.get("correction_unavailable_reason")
    if not isinstance(reason,str) or not reason.strip():
        reject("Record why evidence-preserving correction is unavailable")
    raw,category,code=checked_rejection(root,workflow,b,request["raw_return"],
                                request["ordinary_evidence"],request["checker"],fresh_normalized=not rows)
    from knowledge_core import trusted_controls
    from check_knowledge_targets import baseline_matches
    controls=trusted_controls(root,intent)
    strict_v6_git_boundary(root,controls)
    if b["contract"]==MUTATION:
        baseline=pointer(root,workflow,b["baseline"])
        if changed_paths_v2(root,b["baseline"]["ref"],controls=controls) or not baseline_matches(root,baseline,controls):
            reject("Rejected mutation has unresolved workspace delta; retain lease")
        reconciliation={"kind":"exact_original_baseline","baseline":b["baseline"],
                        "snapshot_digest":canonical_digest(baseline)}
    elif b["contract"]==REVIEW:
        if state["execution"].get("advisor_reconciliation",{}).get("mode") in ("checkpoint","enforce"):
            reject("Rejected enrolled reviewer requires independent advisor reconciliation")
        if b["cycle"]!=state["execution"]["review_cycle"] or not same_reconciliation(reconcile(root,workflow,k,intent,"review",state=state),pointer(root,workflow,b["readiness"])):
            reject("Rejected reviewer readiness changed")
        reconciliation={"kind":"exact_review_readiness","readiness":b["readiness"]}
    else:
        reject("Unsupported rejection boundary")
    revision=current_revision(root,state,active,b)
    differences=[]
    projection_differences=[]
    review_artifact=None
    if candidate and (category!="artifact_mismatch" or record.get("delivery_revision")!=revision):
        reject("Provisional candidate cannot be revoked without exact artifact mismatch")
    from knowledge_delivery_revision import snapshot_ref
    from check_knowledge_targets import digest_bytes
    if category=="artifact_mismatch":
        if b["contract"]==REVIEW:
            from knowledge_stage_evidence import artifact_pointer
            report=artifact_pointer(root,state,"review_report")
            content=pointer(root,workflow,report,json=False)
            if not review_artifact_mismatch(raw,content):
                reject("No deterministic review artifact mismatch")
            if candidate and record.get("review_report_ref")!=report["ref"]:
                reject("Review report slot differs from provisional candidate")
            review_artifact={"original":report,"snapshot":snapshot_ref(workflow,report["sha256"])}
            code="review_report_projection_mismatch"
        else:
            if not revision:
                reject("Artifact rejection requires a pinned tester delivery revision")
            projection_differences=tester_projection_mismatches(root,workflow,b,revision,raw)
            if projection_differences:
                if candidate:
                    reject("Previously eligible candidate cannot contradict its original seal")
                code="tester_return_projection_mismatch"
            else:
                differences=artifact_drift(root,state,b,revision)
    diagnostic={"contract":REJECTION,"workflow_id":workflow,"dispatch_id":b["dispatch_id"],
                "boundary":active,"claim":claim,"native_lifecycle":lifecycle,
                "category":category,"code":code,"raw_return":request["raw_return"],
                "raw_snapshot":snapshot_ref(workflow,digest_bytes(raw)),
                "checker":request["checker"],"ordinary_evidence":request["ordinary_evidence"],
                "correction_unavailable_reason":reason,"reconciliation":reconciliation,
                "delivery_revision":revision}
    if candidate:
        diagnostic["rejected_candidate"]=candidate
    if differences:
        diagnostic["artifact_mismatches"]=differences
    if projection_differences:
        diagnostic["projection_mismatches"]=projection_differences
    if review_artifact:
        diagnostic["review_artifact"]=review_artifact
    for key,ref in (("checker_snapshot",request["checker"]),("ordinary_snapshot",request["ordinary_evidence"])):
        diagnostic[key]=snapshot_ref(workflow,ref["sha256"])
    result={"diagnostic":diagnostic,"transition_authorized":False}
    if "diagnostic" not in request:
        return result
    if pointer(root,workflow,request["diagnostic"])!=diagnostic:
        reject("Rejection diagnostic differs from current exact evidence")
    resolution={"contract":RESOLUTION_V2,"workflow_id":workflow,"dispatch_id":b["dispatch_id"],
                "boundary":active,"outcome":"failed","return_disposition":"rejected",
                "diagnostic":request["diagnostic"],"receipt":None,"return":None,"acceptance":None,
                "claim":claim,"native_lifecycle":lifecycle}
    if revision:
        resolution["delivery_revision"]=revision
    result["resolution"]=resolution
    return result


def verify(root,workflow,boundary,resolution,*,historical=False):
    from knowledge_core import pointer,MUTATION,REVIEW
    from knowledge_delivery_revision import snapshot_ref,chain
    def read(ref,*,json=True):
        return pointer(root,workflow,ref,json=json,historical=historical)
    if (not is_rejected(resolution) or resolution.get("outcome")!="failed"
            or any(resolution.get(key) is not None for key in
                   ("receipt","return","acceptance","completed_review_cycle","review_report","result_candidate",
                    "partial_recovery","partial_mutation","external_cessation","operator_cessation","takeover_cessation"))
            or not resolution.get("claim") or (resolution.get("native_lifecycle") or {}).get("status") not in ("completed","failed","aborted")):
        reject("Rejected resolution cannot contain ordinary accepted evidence")
    d=read(resolution["diagnostic"])
    if (d.get("contract")!=REJECTION or d.get("workflow_id")!=workflow or d.get("dispatch_id")!=boundary["dispatch_id"]
            or any(d.get(key)!=resolution.get(key) for key in ("boundary","claim","native_lifecycle","delivery_revision"))
            or not isinstance(d.get("correction_unavailable_reason"),str) or not d["correction_unavailable_reason"].strip()):
        reject("Rejected diagnostic differs from exact resolution")
    from check_knowledge_targets import strict_json,relative_posix
    def saved(original,snapshot):
        p=d[original]
        ref=d[snapshot]
        if (not isinstance(p,dict) or set(p)!={"ref","sha256"}
                or not relative_posix(p["ref"]) or not p["ref"].startswith(f".agents/orchestration/runtime/{workflow}-evidence/")
                or ref!=snapshot_ref(workflow,p["sha256"])):
            reject("Rejected evidence snapshot identity differs")
        return read(ref,json=False)
    raw=saved("raw_return","raw_snapshot")
    checker=strict_json(saved("checker","checker_snapshot"),"rejected checker","core_return_rejection_invalid")
    ordinary=strict_json(saved("ordinary_evidence","ordinary_snapshot"),"rejected ordinary evidence","core_return_rejection_invalid")
    dispatch=read(boundary["dispatch"])
    category,code=checker_classification(dispatch,raw,checker,allow_artifact=True)
    if category!=d.get("category") or (category!="artifact_mismatch" and code!=d.get("code")):
        reject("Rejected checker classification differs")
    verify_rejection_boundary_evidence(boundary,ordinary,verified_delta=category=="artifact_mismatch")
    verify_claimed_delta(raw,ordinary,boundary)
    fields={"artifact_mismatches","projection_mismatches","review_artifact"} & set(d)
    if category=="artifact_mismatch":
        code=d["code"]
        revision=resolution.get("delivery_revision")
        if code=="sealed_evidence_drift" and fields=={"artifact_mismatches"}:
            if tester_projection_mismatches(root,workflow,boundary,revision,raw,historical=historical):
                reject("Sealed drift cannot substitute a different return projection")
            verify_artifact_drift(root,workflow,boundary,revision,d["artifact_mismatches"],historical=historical)
        elif code=="tester_return_projection_mismatch" and fields=={"projection_mismatches"}:
            actual=tester_projection_mismatches(root,workflow,boundary,revision,raw,historical=historical)
            if not actual or actual!=d["projection_mismatches"] or "rejected_candidate" in d:
                reject("Rejected tester projection evidence differs")
        elif code=="review_report_projection_mismatch" and fields=={"review_artifact"} and boundary["contract"]==REVIEW and revision is None:
            item=d["review_artifact"]
            original=item["original"]
            if (not relative_posix(original["ref"]) or not original["ref"].startswith(f".agents/orchestration/runtime/{workflow}-evidence/")
                    or item["snapshot"]!=snapshot_ref(workflow,original["sha256"])
                    or not review_artifact_mismatch(raw,read(item["snapshot"],json=False))):
                reject("Rejected review projection evidence differs")
        else:
            reject("Unknown artifact rejection evidence")
    elif fields:
        reject("Unexpected artifact mismatch evidence")
    if "rejected_candidate" in d:
        from knowledge_result_lineage import verified_record
        record=verified_record(root,workflow,boundary,d["rejected_candidate"],historical=historical,retained_only=True)
        if (category!="artifact_mismatch" or record["boundary"]!=resolution["boundary"]
                or record.get("delivery_revision")!=resolution.get("delivery_revision")
                or any(record[key]!=d[other] for key,other in (("return","raw_return"),("acceptance","checker"),("ordinary_evidence","ordinary_evidence")))):
            reject("Rejected candidate lineage differs")
        if d.get("review_artifact") and record.get("review_report_ref")!=d["review_artifact"]["original"]["ref"]:
            reject("Rejected review artifact differs from candidate slot")
    if boundary["contract"]==MUTATION:
        baseline=read(boundary["baseline"])
        expected={"kind":"exact_original_baseline","baseline":boundary["baseline"],
                  "snapshot_digest":canonical_digest(baseline)}
    elif boundary["contract"]==REVIEW:
        expected={"kind":"exact_review_readiness","readiness":boundary["readiness"]}
    else:
        reject("Unknown rejected boundary")
    if d.get("reconciliation")!=expected:
        reject("Rejected resolution lacks exact reconciliation proof")
    if resolution.get("delivery_revision"):
        v=chain(root,workflow,boundary,resolution["delivery_revision"],historical=historical)[-1][1]
        if v["boundary"]!=resolution["boundary"] or v["claim"]!=resolution["claim"]:
            reject("Rejected delivery lineage differs")
    return d


def commit(root,state,request):
    from knowledge_core import context,pointer,closed
    from knowledge_artifact_history import retain_bytes
    k,_,workflow=context(root,state)
    result=proposal(root,state,request)
    if "resolution" not in result or pointer(root,workflow,request["resolution"])!=result["resolution"]:
        reject("Rejected resolution differs from checked proposal")
    d=result["diagnostic"]
    for original,snapshot in (("raw_return","raw_snapshot"),("checker","checker_snapshot"),("ordinary_evidence","ordinary_snapshot")):
        if retain_bytes(root,workflow,pointer(root,workflow,d[original],json=False))!=d[snapshot]:
            reject("Rejected evidence snapshot differs from proposal")
    from check_knowledge_targets import evidence_bytes
    for item in d.get("artifact_mismatches",[]):
        if retain_bytes(root,workflow,evidence_bytes(root,item["expected"]["ref"],item["observed"]["sha256"]))!=item["observed"]:
            reject("Observed artifact mismatch changed before publication")
    if d.get("review_artifact"):
        item=d["review_artifact"]
        if retain_bytes(root,workflow,pointer(root,workflow,item["original"],json=False))!=item["snapshot"]:
            reject("Observed review artifact changed before publication")
    from knowledge_result_lineage import index,matches
    outputs=copy.deepcopy(index(state))
    if d.get("rejected_candidate"):
        rows=matches(state,d["dispatch_id"])
        if len(rows)!=1 or rows[0].get("candidate")!=d["rejected_candidate"]:
            reject("Provisional candidate changed before rejection")
        outputs.remove(rows[0])
    updated=copy.deepcopy(k)
    updated.setdefault("boundary_history",[]).append(request["resolution"])
    updated["outstanding_boundary"]=updated["expected_review"]=None
    updated["review"]=updated["completion"]=None
    updated.pop("dispatch_claim",None)
    closed(root,workflow,updated)
    return {"outcome":"return_rejected","project_knowledge":updated,"agent_outputs":outputs,"ordinary_success":False}
