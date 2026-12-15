"""Pinned B2 delivery revisions, using the existing immutable artifact store.

Only evidence-preserving mechanical corrections are implemented here.
New execution, semantic changes and broadened recovery budgets are not inferred.
"""
import copy
import re
from check_knowledge_targets import (CheckError, canonical_digest, capture_v2_baseline,
    changed_paths_v2, digest_bytes, evidence_bytes, strict_json, strict_v6_git_boundary)
from workflow_definition import b2_profile, b3_profile

CONTRACT="tester-delivery/v2"
RETRY_V2="knowledge-core-retry-reservation/v2"
CORRECTION_LIMIT=2  # D05 same logical slot; derive from immutable lineage
S_CHAIN_CAP=64  # S slot capacity is policy-derived; replay enforces the actual limit


def reject(message):
    raise CheckError("tester_delivery_revision_invalid",message)


def active_boundary(root,state):
    from knowledge_core import pointer, require_claim
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    active=k.get("outstanding_boundary")
    if not b2_profile(k) or not active or k.get("partial_recovery"):
        reject("Delivery revision requires pinned B2 tester boundary")
    b=pointer(root,workflow,active)
    if (b["role"]!="tester" or b["state"]!=state["current_state"]
            or b["intent_digest"]!=k["intent"]["sha256"]):
        reject("Delivery revision boundary differs from current tester stage")
    claim=require_claim(root,workflow,k,active,b)
    return active,b,claim


def snapshot_ref(workflow,digest):
    return {"ref":f".agents/orchestration/runtime/{workflow}-evidence/core-artifact-{digest}.bin",
            "sha256":digest}


def flatten(value):
    if isinstance(value,dict) and set(value)=={"ref","sha256"}:
        yield value
    elif isinstance(value,dict):
        for item in value.values():
            yield from flatten(item)
    elif isinstance(value,list):
        for item in value:
            yield from flatten(item)
    else:
        reject("Invalid delivery dependency shape")


def equivalent(phase,old,new):
    if phase=="TESTING":
        # Entire JSON document, not a lossy status/case projection.
        return canonical_digest(strict_json(old,"original report","tester_delivery_revision_invalid"))==canonical_digest(
            strict_json(new,"corrected report","tester_delivery_revision_invalid"))
    # PRE contains prose as well as fenced YAML. Only line ending correction
    # is mechanical without an independent semantic/evidence-backed adapter.
    return old.replace(b"\r\n",b"\n")==new.replace(b"\r\n",b"\n")


def chain(root,workflow,boundary,ref,*,historical=False):
    from knowledge_core import pointer
    values=[]
    seen=set()
    cap=CORRECTION_LIMIT+int("retry_reservation" in boundary)
    s_chain=(boundary.get("retry_reservation") or {}).get("contract")==RETRY_V2
    if s_chain:
        cap=S_CHAIN_CAP
    while ref is not None:
        if not isinstance(ref,dict) or ref.get("sha256") in seen or len(values)>cap:
            reject("Cyclic or excessive delivery revision chain")
        seen.add(ref["sha256"])
        v=pointer(root,workflow,ref,historical=historical)
        if (v.get("contract")!=CONTRACT or v.get("workflow_id")!=workflow
                or v.get("dispatch_id")!=boundary["dispatch_id"] or v.get("slot_id")!=boundary["slot_id"]
                or v.get("phase")!=boundary["state"] or v.get("intent_digest")!=boundary["intent_digest"]
                or v.get("dependencies",{}).get("plan")!=boundary.get("tester_plan")
                or not isinstance(v.get("cycle_token"),str) or not v["cycle_token"]
                or not isinstance(v.get("workspace_digest"),str) or not re.fullmatch(r"[0-9a-f]{64}",v["workspace_digest"])
                or v.get("report",{}).get("ref")!=f".agents/orchestration/runtime/{workflow}-evidence/"+(
                    "pre-test-report.md" if boundary["state"]=="PRE_IMPLEMENT_TESTING" else "test-report.json")):
            reject("Delivery revision identity differs from boundary")
        if "retry_reservation" in boundary and v["cycle_token"]!=boundary.get("tester_cycle_token"):
            reject("B3 delivery revision differs from pinned tester cycle")
        if pointer(root,workflow,v["boundary"],historical=historical)!=boundary:
            reject("Delivery revision boundary pointer differs")
        claim=pointer(root,workflow,v["claim"],historical=historical)
        if claim!={"contract":"knowledge-core-dispatch-claim/v1","workflow_id":workflow,
                   "boundary":v["boundary"],"dispatch_id":boundary["dispatch_id"],
                   "intent_digest":boundary["intent_digest"]}:
            reject("Delivery revision claim differs")
        if v["snapshot"]!=snapshot_ref(workflow,v["report"]["sha256"]):
            reject("Delivery snapshot identity differs")
        raw=pointer(root,workflow,v["snapshot"],json=False,historical=historical)
        expected=[{"original":p,"snapshot":snapshot_ref(workflow,p["sha256"])}
                  for p in sorted(flatten(v["dependencies"]),key=lambda p:(p["ref"],p["sha256"]))]
        if v.get("dependency_snapshots")!=expected:
            reject("Delivery dependency snapshots differ")
        for pair in expected:
            pointer(root,workflow,pair["snapshot"],json=False,historical=historical)
        values.append((ref,v,raw))
        ref=v.get("supersedes")
    values.reverse()
    if not values:
        reject("Missing delivery revision")
    for i,(ref,v,raw) in enumerate(values):
        if type(v.get("revision")) is not int or v["revision"]!=i+1:
            reject("Delivery revision ordinal differs")
        if any(old["report"]["sha256"]==v["report"]["sha256"] for _,old,_ in values[:i]):
            reject("Repeated delivery report identity in revision history")
        if not i:
            if v.get("correction_type") is not None or v.get("prior_candidate") is not None or v.get("correction_reason") is not None:
                reject("Initial delivery cannot charge correction")
            continue
        old_ref,old,old_raw=values[i-1]
        if (v["supersedes"]!=old_ref or v.get("correction_type")!="contract_correction"
                or not isinstance(v.get("correction_reason"),str) or not v["correction_reason"].strip()
                or any(v.get(key)!=old.get(key) for key in ("boundary","claim","cycle_token","dependencies","workspace_digest"))
                or v["report"]["sha256"]==old["report"]["sha256"]
                # An S successor always needs its committed sealed correction, even for equivalent bytes.
                or (v.get("correction_resolution") is None and (s_chain or not equivalent(v["phase"],old_raw,raw)))):
            reject("Invalid mechanical delivery supersession")
        if v.get("correction_resolution") is not None:
            verify_s_successor(root,workflow,boundary,v,historical=historical)
        if v.get("prior_candidate"):
            from knowledge_result_lineage import verified_record
            record=verified_record(root,workflow,boundary,v["prior_candidate"],historical=historical,retained_only=True)
            if record.get("delivery_revision")!=old_ref or record.get("boundary")!=v["boundary"]:
                reject("Superseded candidate differs from prior delivery")
    return values


def verify_s_successor(root,workflow,boundary,v,*,historical=False):
    """An S successor must be the exact corrected report a committed sealed correction selected."""
    from knowledge_core import pointer
    from knowledge_return_correction import RESOLUTION,BOUNDARY
    ref=v["correction_resolution"]
    res=pointer(root,workflow,ref,historical=historical)
    child=pointer(root,workflow,res.get("boundary"),historical=historical) if isinstance(res,dict) else {}
    if (res.get("contract")!=RESOLUTION or res.get("outcome")!="corrected" or res.get("successor")!=v["report"]
            or res.get("workflow_id")!=workflow or res.get("dispatch_id")!=boundary["dispatch_id"]
            or res.get("parent_boundary")!=v["boundary"] or res.get("index")!=child.get("index")
            or child.get("contract")!=BOUNDARY or child.get("mode")!="sealed"
            or child.get("supersedes")!=v["supersedes"] or child.get("parent_boundary")!=v["boundary"]
            or child.get("parent_claim")!=v["claim"] or child.get("workflow_id")!=workflow
            or child.get("parent_dispatch_id")!=boundary["dispatch_id"]):
        reject("S delivery successor differs from its committed sealed correction")


def s_sealed_correction(root,workflow,k,boundary,prior,report):
    """Committed S sealed correction that produced this successor; None only for ordinary non-S redelivery.

    S has no equivalent-bytes path: changed bytes need the committed, corrected sealed child
    of this parent claim and prior seal, whose single reservation already holds the charge.
    """
    from knowledge_core import pointer
    from workflow_definition import s_profile
    if not s_profile(k):
        return None
    rows=k.get("correction_lineage",{}).get(boundary["dispatch_id"],[])
    if not rows or rows[-1].get("resolution") is None:
        reject("S redelivery of changed bytes requires a committed sealed correction")
    child=pointer(root,workflow,rows[-1]["boundary"])
    res=pointer(root,workflow,rows[-1]["resolution"])
    if (child.get("mode")!="sealed" or res.get("outcome")!="corrected"
            or child.get("parent_boundary")!=res.get("parent_boundary")
            or res.get("boundary")!=rows[-1]["boundary"]):
        reject("S redelivery requires the corrected sealed correction of this parent")
    if child.get("supersedes")!=prior or res.get("successor")!=report:
        reject("S sealed correction successor differs from the requested redelivery")
    return rows[-1]["resolution"]


def current_revision(root,state,active,boundary,*,historical=False):
    """Identify only this boundary's seal; a prior closed tester cycle may remain in state."""
    from knowledge_core import pointer
    k=state["execution"]["project_knowledge"]
    if not b2_profile(k) or boundary["role"]!="tester":
        return None
    block=state["execution"].get("dispatch_return") or {}
    if b3_profile(k) and block.get("cycle_token")!=boundary.get("tester_cycle_token"):
        reject("B3 pending tester cycle differs from allocated boundary")
    ref=block.get("delivery_revision")
    if ref is None:
        if block.get("delivered_report") is not None:
            reject("B2 delivered report lacks pinned revision; preserve boundary")
        return None
    value=pointer(root,state["workflow_id"],ref,historical=historical)
    if value.get("boundary")!=active:
        for resolved in k.get("boundary_history",[]):
            e=pointer(root,state["workflow_id"],resolved,historical=historical)
            if e.get("delivery_revision")==ref and e["boundary"]==value.get("boundary"):
                return None
        reject("Unrecognized delivery revision belongs to another boundary")
    value=chain(root,state["workflow_id"],boundary,ref,historical=historical)[-1][1]
    if (value["claim"]!=k.get("dispatch_claim") or value["report"]!=block.get("delivered_report")
            or value["cycle_token"]!=block.get("cycle_token") or block.get("last_verdict")!="delivered"):
        reject("Current sealed revision differs from dispatch return")
    return ref


def workspace_identity(root,workflow,boundary):
    from knowledge_core import pointer
    from knowledge_core import controls_for_boundary
    controls=controls_for_boundary(root,workflow,boundary)
    strict_v6_git_boundary(root,controls)
    pointer(root,workflow,boundary["baseline"])
    if not changed_paths_v2(root,boundary["baseline"]["ref"],controls=controls)<=set(boundary["allowed_paths"]):
        reject("Delivery revision has out-of-scope workspace delta")
    return canonical_digest(capture_v2_baseline(root,controls=controls,frontier=boundary["baseline"]))


def make_record(root,state,report,raw,dependencies,*,previous=None,reason=None,prior_candidate=None,correction_resolution=None):
    from knowledge_artifact_history import retain_bytes
    from knowledge_provenance import store
    active,b,claim=active_boundary(root,state)
    workflow=state["workflow_id"]
    if digest_bytes(raw)!=report["sha256"]:
        reject("Report bytes differ from delivery digest")
    old=chain(root,workflow,b,previous)[-1][1] if previous else None
    workspace=workspace_identity(root,workflow,b)
    if old and workspace!=old["workspace_digest"]:
        reject("Workspace changed after original delivery")
    pairs=[]
    for ref in sorted(flatten(dependencies),key=lambda p:(p["ref"],p["sha256"])):
        pairs.append({"original":ref,"snapshot":retain_bytes(root,workflow,evidence_bytes(root,ref["ref"],ref["sha256"]))})
    value={"contract":CONTRACT,"workflow_id":workflow,"dispatch_id":b["dispatch_id"],"slot_id":b["slot_id"],
           "phase":b["state"],"intent_digest":b["intent_digest"],"boundary":active,"claim":claim,
           "cycle_token":state["execution"]["dispatch_return"]["cycle_token"],
           "revision":old["revision"]+1 if old else 1,"report":report,"snapshot":retain_bytes(root,workflow,raw),
           "dependencies":dependencies,"dependency_snapshots":pairs,"workspace_digest":workspace,
           "supersedes":previous,"correction_type":"contract_correction" if previous else None,
           "correction_reason":reason,"prior_candidate":prior_candidate}
    if correction_resolution is not None:
        value["correction_resolution"]=correction_resolution
    ref=store(root,workflow,"delivery-revision",value)
    chain(root,workflow,b,ref)
    return ref


def verify_live(root,state,boundary,ref,report,dependencies):
    workflow=state["workflow_id"]
    value=chain(root,workflow,boundary,ref)[-1][1]
    block=state["execution"]["dispatch_return"]
    if (value["report"]!=report or value["dependencies"]!=dependencies
            or value["cycle_token"]!=block["cycle_token"]
            or (block.get("delivery_revision") is not None and block["delivery_revision"]!=ref)
            or workspace_identity(root,workflow,boundary)!=value["workspace_digest"]):
        reject("Delivery report/dependencies/workspace changed after seal")
    return value


def seal(root,state,report,raw,dependencies):
    _,b,_=active_boundary(root,state)
    block=state["execution"]["dispatch_return"]
    if block.get("delivery_revision"):
        verify_live(root,state,b,block["delivery_revision"],report,dependencies)
        return block["delivery_revision"]
    if block.get("delivered_report"):
        reject("Existing delivery without pinned revision cannot be silently upgraded")
    return make_record(root,state,report,raw,dependencies)


def correction_count(root,workflow,k,boundary,active_revision,*,historical=False):
    from knowledge_core import pointer
    if b3_profile(k):
        from knowledge_core import closed
        from knowledge_retry_policy import pinned_policy, replay_verified_lineage, empty_counts
        records=closed(root,workflow,k,historical=historical)
        pending=None if any(b["dispatch_id"]==boundary["dispatch_id"] for b,_ in records) else boundary
        from knowledge_retry_extension import read_extensions
        view=replay_verified_lineage(root,workflow,pinned_policy(root,k,workflow),records,
                                     pending=pending,pending_revision=active_revision if pending else None,
                                     historical=historical,extensions=read_extensions(root,workflow,k,historical=historical))
        return view["slots"].get(boundary["slot_id"],empty_counts())["corrections"]
    count=len(chain(root,workflow,boundary,active_revision,historical=historical))-1 if active_revision else 0
    from knowledge_return_rejection import is_rejected
    previous=None
    for ref in k.get("boundary_history",[]):
        resolution=pointer(root,workflow,ref,historical=historical)
        prior=pointer(root,workflow,resolution["boundary"],historical=historical)
        if prior["slot_id"]==boundary["slot_id"]:
            if previous is not None and is_rejected(previous):
                count+=1
            if resolution.get("delivery_revision"):
                count+=len(chain(root,workflow,prior,resolution["delivery_revision"],historical=historical))-1
            previous=resolution
    if active_revision and previous is not None and is_rejected(previous):
        count+=1
    return count


def redeliver(root,state,request):
    from knowledge_core import context
    from knowledge_lifecycle import for_resolution
    from knowledge_stage_evidence import validate_tester_delivery
    from knowledge_result_lineage import index,matches,verified_record
    import knowledge_worktree as worktree
    k,_,workflow=context(root,state)
    active,b,claim=active_boundary(root,state)
    worktree.require_parent_idle(root,workflow)
    if not for_resolution(root,workflow,active,b,claim):
        reject("Redelivery requires actual terminal native execution")
    block=copy.deepcopy(state["execution"]["dispatch_return"])
    prior=current_revision(root,state,active,b)
    if prior is None:
        reject("Redelivery requires an existing sealed current delivery; unsealed PRE uses preseal recovery")
    history=chain(root,workflow,b,prior)
    _,old,old_raw=history[-1]
    reason=request.get("correction_reason")
    if not isinstance(reason,str) or not reason.strip():
        reject("Redelivery requires an explicit correction reason")
    report=request["report"]
    if report.get("ref")!=old["report"]["ref"] or block.get("last_verdict")!="delivered":
        reject("Redelivery requires current sealed canonical report")
    raw=evidence_bytes(root,report["ref"],report["sha256"])
    dependencies=validate_tester_delivery(root,state,raw)
    outputs=copy.deepcopy(index(state))
    if report==old["report"]:
        if request["supersedes"] not in (prior,old.get("supersedes")):
            reject("Stale redelivery predecessor")
        if request["supersedes"]!=prior and reason!=old.get("correction_reason"):
            reject("Conflicting correction replay")
        verify_live(root,state,b,prior,report,dependencies)
        return {"outcome":"delivery_already_current","project_knowledge":copy.deepcopy(k),
                "dispatch_return":block,"agent_outputs":outputs,"delivery_revision":prior}
    if request["supersedes"]!=prior:
        reject("Stale redelivery predecessor")
    if any(v["report"]["sha256"]==report["sha256"] for _,v,_ in history):
        reject("Correction cannot reactivate a superseded report identity")
    if correction_count(root,workflow,k,b,prior)>=correction_limit(root,k,b):
        reject("Logical slot delivery correction budget exhausted")
    # A committed S correction already proved factual equivalence against the selected seal.
    bound=s_sealed_correction(root,workflow,k,b,prior,report)
    if dependencies!=old["dependencies"] or (bound is None and not equivalent(b["state"],old_raw,raw)):
        reject("Correction is not mechanically evidence-preserving; fresh execution or reviewed recovery required")
    rows=matches(state,b["dispatch_id"])
    if len(rows)>1:
        reject("Ambiguous provisional candidate")
    previous_candidate=rows[0].get("candidate") if rows else None
    if rows:
        record=verified_record(root,workflow,b,previous_candidate)
        if record.get("delivery_revision")!=prior:
            reject("Provisional candidate differs from superseded delivery")
        outputs.remove(rows[0])
    new=make_record(root,state,report,raw,dependencies,previous=prior,reason=reason,
                    prior_candidate=previous_candidate,correction_resolution=bound)
    block.update(delivered_report=report,delivery_revision=new)
    return {"outcome":"delivery_revised","project_knowledge":copy.deepcopy(k),
            "dispatch_return":block,"agent_outputs":outputs,"delivery_revision":new}


def correction_limit(root, k, boundary, *, historical=False):
    if b3_profile(k):
        from knowledge_retry_policy import pinned_policy, limits
        from knowledge_retry_extension import read_extensions,effective_policy
        policy=pinned_policy(root,k,boundary["workflow_id"])
        return limits(effective_policy(policy,boundary,read_extensions(root,boundary["workflow_id"],k,historical=historical)),boundary["role"])["max_delivery_corrections"]
    return CORRECTION_LIMIT
