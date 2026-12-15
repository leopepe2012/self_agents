"""Immutable staged intent provenance; recorded ordinary decisions, not user attestation."""
from __future__ import annotations

import copy
import os

from check_knowledge_targets import (CheckError, canonical_digest, digest_bytes,
    evidence_bytes, ignored_runtime_ref, direct_plan_content_only)
from knowledge_bootstrap import canonical_bytes, _temporary, _sync_dir
from knowledge_core import pointer, approved_scope, PASS
from knowledge_lifecycle import current_binding

SCOPE_KEYS=("approved_scope","approved_verification_scope",
            "approved_remediation_scope","approved_remediation_verification_scope")


def reject(message):
    raise CheckError("core_provenance_invalid",message)


def scope_identity(approval):
    approved_scope({"approval":approval})
    return {key:sorted(approval.get(key,[])) for key in SCOPE_KEYS}


def store(root,workflow,kind,value,*,identity=None):
    """No-clobber canonical evidence; content addressed unless an exact slot is supplied."""
    raw=canonical_bytes(value)
    digest=digest_bytes(raw)
    if identity is not None and (not isinstance(identity,str) or len(identity)!=64
            or any(c not in "0123456789abcdef" for c in identity)):
        reject("Invalid immutable evidence slot identity")
    ref=f".agents/orchestration/runtime/{workflow}-evidence/core-{kind}-{identity or digest}.json"
    ignored_runtime_ref(root,workflow,ref)
    target=root/ref
    temp=_temporary(target.parent,raw)
    try:
        try:
            os.link(temp,target)
        except FileExistsError:
            pass
        evidence_bytes(root,ref,digest)
        _sync_dir(target.parent)
    finally:
        temp.unlink(missing_ok=True)
    return {"ref":ref,"sha256":digest}


def capture(root,state,request,*,plan_snapshot=None):
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    history=state.get("history",[])
    binding=current_binding(root,workflow)
    owner=binding["session_sha256"] if binding else None
    value={"contract":"knowledge-core-intent-provenance/v1","workflow_id":workflow,
           "intent":request["intent"],"plan_check":request["plan_check"],
           "previous_intent":k.get("intent"),"approval":copy.deepcopy(state["approval"]),
           "source_state":state["current_state"],"entry_sequence":len(history),
           "history_digest":canonical_digest(history),"revision_decision":request.get("revision_decision"),
           "native_owner":owner}
    if "contract_profile" in k:
        value["contract_profile"]=k["contract_profile"]
    if k.get("recovery_authority"):
        value["owner_epoch"]=len(k.get("owner_transfers",[]))
    if plan_snapshot is not None:
        value["plan_snapshot"]=plan_snapshot
    from workflow_definition import s_profile
    if s_profile(k):
        value["correction_head"]=k.get("correction_head")
    return store(root,workflow,"intent-provenance",value)


def head_binding_errors(root,workflow,k,value,*,historical):
    """S provenance binds the correction head it was captured against; others never carry one."""
    from workflow_definition import s_profile
    if not s_profile(k):
        return "correction_head" in value
    from knowledge_transition_history import head_is_bound
    return "correction_head" not in value or not head_is_bound(root,workflow,k,value["correction_head"],historical=historical)


def intent_chain(root,state):
    """Intent revisions oldest first, as the historical audit rebuilds them."""
    workflow=state["workflow_id"]
    current=state["execution"]["project_knowledge"].get("intent")
    intents,refs={},{}
    while current is not None:
        value=pointer(root,workflow,current,historical=True)
        if current["sha256"] in intents or value.get("workflow_id")!=workflow:
            reject("Cyclic or foreign intent lineage")
        intents[current["sha256"]],refs[current["sha256"]]=value,current
        prior=value.get("previous_intent_ref")
        current={"ref":prior,"sha256":value["previous_intent_digest"]} if prior is not None else None
    return intents,refs,list(reversed(list(intents)))


def verify_effective(root,state,effective,records):
    """Dependent provenance replay against the effective decision projection."""
    intents,refs,ordered=intent_chain(root,state)
    return verify(root,state,intents,refs,ordered,records,effective=effective)


def check_live(root,state,intent):
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    chain=k.get("intent_provenance")
    if not isinstance(chain,list) or not chain:
        reject("Current intent lacks immutable approval provenance")
    ref=chain[-1]
    value=pointer(root,workflow,ref)
    if (value.get("contract")!="knowledge-core-intent-provenance/v1"
            or value.get("contract_profile")!=k.get("contract_profile")
            or ("contract_profile" in value)!=("contract_profile" in k)
            or value.get("workflow_id")!=workflow or value.get("intent")!=k["intent"]
            or value.get("plan_check")!=k["plan_check"]
            or value.get("approval",{}).get("knowledge_approval_ref")!=intent["approval_ref"]
            or scope_identity(value["approval"])!=scope_identity(state["approval"])):
        reject("Current intent approval provenance differs from role-specific scope")
    if head_binding_errors(root,workflow,k,value,historical=False):
        reject("Current intent provenance differs from the verified correction head")
    from workflow_definition import b4_profile
    if b4_profile(k):
        snapshots=k.get("plan_control_snapshots",[])
        if len(snapshots)!=len(chain) or not snapshots or value.get("plan_snapshot")!=snapshots[-1]:
            reject("Current provenance differs from approved plan snapshot")
    elif "plan_snapshot" in value:
        reject("Legacy provenance cannot carry B4 snapshot")
    owner=value.get("native_owner")
    if k.get("recovery_authority"):
        binding=current_binding(root,workflow)  # Validate retained recovery lineage, not writer ownership.
        if binding is None:
            reject("Enrolled owner requires original durable binding")
        from knowledge_owner_recovery import owner_for_boundary
        owner=owner_for_boundary(root,workflow,k,len(k.get("owner_transfers",[])),len(k.get("boundary_history",[])))
        if binding["session_sha256"]!=owner:
            reject("Effective binding owner differs from current lineage epoch")
    return ref,owner


def verify(root,state,intents,intent_refs,ordered,records,*,effective=None):
    """Rebuild recorded approval/revision lineage without current Git or schema.

    `effective` maps replaced decision digests to their replacements (S); by
    default it comes from the verified correction chain.
    """
    workflow=state["workflow_id"]
    from knowledge_transition_history import chain_replacements,effective_pointer
    if effective is None:
        effective=chain_replacements(root,workflow,state["execution"]["project_knowledge"],historical=True)
    from knowledge_result_lineage import committed_evidence_map,retained_evidence_pointer
    retained=committed_evidence_map(root,workflow,records,historical=True)
    k=state["execution"]["project_knowledge"]
    history=state.get("history",[])
    refs=k.get("intent_provenance",[])
    if not isinstance(refs,list) or len(refs)!=len(ordered):
        reject("Historical intent provenance coverage differs from intent chain")
    from workflow_definition import b4_profile
    typed=b4_profile(k)
    snapshots=k.get("plan_control_snapshots",[])
    if typed:
        from knowledge_plan_controls import registration_history,verify_bound_snapshot
        registrations=registration_history(root,state,historical=True)
        if not isinstance(snapshots,list) or len(snapshots)!=len(ordered):
            reject("Historical approved plan snapshot coverage differs from intent lineage")
    values={}
    prior=None
    previous_end=0
    for i,(digest,ref) in enumerate(zip(ordered,refs)):
        value=pointer(root,workflow,ref,historical=True)
        intent=intents[digest]
        approval=value.get("approval",{})
        entry=value.get("entry_sequence")
        if head_binding_errors(root,workflow,k,value,historical=True):
            reject("Historical intent provenance differs from the verified correction head")
        if (value.get("contract")!="knowledge-core-intent-provenance/v1"
                or value.get("contract_profile")!=k.get("contract_profile")
                or ("contract_profile" in value)!=("contract_profile" in k)
                or value.get("workflow_id")!=workflow or value.get("intent")!=intent_refs[digest]
                or value.get("previous_intent")!=(intent_refs[ordered[i-1]] if i else None)
                or not isinstance(approval,dict) or approval.get("status") not in ("approved","granted")
                or approval.get("knowledge_approval_ref")!=intent["approval_ref"]
                or approved_scope({"approval":approval})!=set(intent["planned_paths"])
                or type(entry) is not int or not previous_end<=entry<=len(history)
                or canonical_digest(history[:entry])!=value.get("history_digest")
                or (entry and history[entry-1].get("to_state")!=value.get("source_state"))):
            reject("Historical intent approval or stage lineage differs")
        previous_end=entry
        plan=pointer(root,workflow,value["plan_check"],historical=True)
        from knowledge_plan_contract import verify_plan_contract,verify_retained_verification
        scope=pointer(root,workflow,plan["scope_check"],historical=True)
        verify_plan_contract(k,plan,scope)
        from knowledge_execution_units import verify_retained, verify_staging_plan, require_supported_execution
        from knowledge_staging_schedule import unit_schedule
        from workflow_definition import s_profile
        verify_retained(root, plan, approval, historical=True, chain=s_profile(k))
        require_supported_execution(k,plan,scope)
        if unit_schedule(scope.get("staging_schedule")):
            raw=pointer(root,workflow,plan["execution_unit_projection"]["source_snapshot"],json=False,historical=True)
            verify_staging_plan(plan,scope,raw)
        verify_retained_verification(root,plan,historical=True)
        from knowledge_plan_trace import verify_retained as verify_planning_trace
        trace_graph=verify_planning_trace(root,plan,historical=True,approval=approval)
        if i:
            from knowledge_execution_units import (pre_unit_revision, post_unit_revision,
                POST_UNIT_REVISION_CONTRACT, unit_revision_approval, verify_post_unit_intent,verify_pre_migration_intent)
            old_plan=pointer(root,workflow,prior["plan_check"],historical=True)
            if old_plan.get("planning_trace") and trace_graph is None:
                reject("Historical reapproval silently drops approved planning trace")
            if "execution_unit_projection" in old_plan or "execution_unit_projection" in plan:
                previous_intent=intents[ordered[i-1]]
                prefix=[(b,e) for b,e in records if b["entry_sequence"]<entry]
                post=plan.get("unit_revision",{}).get("contract")==POST_UNIT_REVISION_CONTRACT
                if post:
                    expected=post_unit_revision(root,state,intent_refs[ordered[i-1]],prior["plan_check"],
                        previous_intent,old_plan,plan,scope,prefix,entry=entry,historical=True)
                    unit_revision_approval(root,workflow,plan,approval,historical=True)
                    verify_post_unit_intent(previous_intent,intent,plan)
                    from knowledge_plan_trace import verify_post_unit_trace_revision
                    verify_post_unit_trace_revision(root,old_plan,plan,historical=True)
                else:
                    expected=pre_unit_revision(root,workflow,intent_refs[ordered[i-1]],prior["plan_check"],
                        previous_intent,old_plan,plan,scope,prefix,historical=True)
                    verify_pre_migration_intent(previous_intent,intent,plan)
                if (plan.get("unit_revision")!=expected or value.get("revision_decision")
                        or value.get("source_state")!=("REMEDIATION_APPROVAL" if post else "PLAN_REVIEW")
                        or approval["knowledge_approval_ref"]==previous_intent["approval_ref"]
                        or expected["previous_result"]!={"ref":intent["previous_result_ref"],
                                                         "sha256":intent["previous_result_digest"]}):
                    reject("Historical unit revision differs from approved PRE lineage")
        if plan.get("verification_revision"):
            if prior is None or approval.get("knowledge_approval_ref")==prior["approval"].get("knowledge_approval_ref"):
                reject("Historical verification revision requires new ordinary approval")
            from knowledge_plan_contract import verify_revision_history
            prior_plan=pointer(root,workflow,prior["plan_check"],historical=True)
            if plan["verification_revision"]["evidence"]!=scope.get("verification_revision"):
                reject("Historical verification revision scope differs")
            verify_revision_history(root,state,plan,prior_plan,prior["intent"],entry)
        if i:
            from knowledge_staging_schedule import effective_schedule,validate_schedule
            previous_intent=intents[ordered[i-1]]
            count=sum(b.get("entry_sequence",0)<entry for b,e in records)
            effective,amendment_head=effective_schedule(root,state,previous_intent,intent_ref=intent_refs[ordered[i-1]],
                                                       frontier=count,entry_sequence=entry,historical=True)
            if amendment_head is not None:
                schedule=validate_schedule(intent.get("staging_schedule"))
                ids=effective["before_writer_dispatch_ids"]
                if (schedule["writer_dispatch_id"]!=effective["writer_dispatch_id"]
                        or [did for did in schedule["before_writer_dispatch_ids"] if did in ids]!=ids):
                    reject("Historical new intent discarded effective staging reservations")
        if typed:
            if value.get("plan_snapshot")!=snapshots[i]:
                reject("Historical provenance differs from approved snapshot")
            verify_bound_snapshot(root,state,snapshots[i],intent,scope,intent_ref=intent_refs[digest],
                previous=snapshots[i-1] if i else None,historical=True,registrations=registrations)
        elif "plan_snapshot" in value:
            reject("Legacy provenance cannot carry B4 snapshot")
        if (plan.get("workflow_id")!=workflow
                or plan.get("policy_digest")!=k["policy"]["sha256"]
                or plan.get("findings")!=[] or plan.get("outcome") not in PASS
                or (plan.get("outcome")=="not_enabled")==intent["enabled"]
                or plan.get("scope_check")!={"ref":intent["scope_check_ref"],"sha256":intent["scope_check_digest"]}
                or any(plan.get(field)!=intent.get(field) for field in
                       ("plan_ref","plan_digest","planned_paths","previous_intent_digest"))):
            reject("Historical plan-check provenance differs from intent")
        associated=[(b,e) for b,e in records if b["intent_digest"]==digest]
        if trace_graph is not None:
            from knowledge_plan_trace import verify_dispatch,verify_tester_selection
            for boundary,resolution in associated:
                verify_dispatch(trace_graph,plan,boundary["state"],boundary["role"],
                                boundary.get("allowed_paths"),unit_id=boundary.get("execution_unit_id"))
                if boundary["role"]=="tester" and resolution.get("return") is not None:
                    tester_ref=boundary.get("tester_plan")
                    if not tester_ref:
                        reject("Historical traced tester return lacks execution plan")
                    actual=pointer(root,workflow,retained_evidence_pointer(tester_ref,retained),historical=True)
                    verify_tester_selection(trace_graph,boundary["state"],actual,
                        plan["planning_trace"]["sources"]["verification_plan"]["original"]["ref"])
        first=min((b["entry_sequence"] for b,e in associated),default=len(history)+1)
        if first<=entry:
            reject("Historical dispatch predates intent binding")
        actual_bound=value.get("native_owner") is not None
        if actual_bound and (not isinstance(value["native_owner"],str) or len(value["native_owner"])!=64):
            reject("Invalid historical session owner")
        revision=value.get("revision_decision")
        same_approval=prior is not None and prior["approval"]["knowledge_approval_ref"]==intent["approval_ref"]
        if same_approval:
            from knowledge_plan_trace import verify_same_approval_revision
            verify_same_approval_revision(pointer(root,workflow,prior["plan_check"],historical=True),
                                          plan,direct=bool(revision))
        if revision:
            if not same_approval or not i:
                reject("Historical direct revision lacks predecessor approval")
            old=intents[ordered[i-1]]
            old_scope=pointer(root,workflow,{"ref":old["scope_check_ref"],"sha256":old["scope_check_digest"]},historical=True)
            new_scope=pointer(root,workflow,plan["scope_check"],historical=True)
            decision=pointer(root,workflow,effective_pointer(effective,revision),historical=True)
            if (not direct_plan_content_only(old_scope,new_scope)
                    or old["declaration"]!=intent["declaration"] or intent.get("superseded_rationales")
                    or scope_identity(prior["approval"])!=scope_identity(approval)
                    or decision.get("contract")!="orchestrator-transition-decision/v1"
                    or decision.get("workflow_id")!=workflow or decision.get("event")!="plan_revision_ready"
                    or decision.get("from_state")!=value["source_state"] or decision.get("to_state")!="PRE_IMPLEMENT_TESTING"
                    or decision.get("entry_sequence")!=entry or decision.get("approval_ref")!=intent["approval_ref"]
                    or not isinstance(decision.get("rationale"),str) or not decision["rationale"].strip()
                    or not isinstance(decision.get("evidence"),list)
                    or prior["intent"] not in decision["evidence"] or value["plan_check"] not in decision["evidence"]):
                reject("Historical direct revision differs from retained ordinary decision")
            if associated and (entry>=len(history) or history[entry].get("ordinary_decision")!=revision
                    or history[entry].get("event")!="plan_revision_ready"):
                reject("Historical revision transition does not use bound decision")
            for ptr in decision["evidence"]:
                pointer(root,workflow,retained_evidence_pointer(ptr,retained),json=False,historical=True)
        elif same_approval:
            if plan["contract"]=="knowledge-plan-check/v4":
                prior_plan=pointer(root,workflow,prior["plan_check"],historical=True)
                if prior_plan.get("verification_plan")!=plan["verification_plan"]:
                    reject("Historical same approval silently revised verification plan")
            old=intents[ordered[i-1]]
            old_scope=pointer(root,workflow,{"ref":old["scope_check_ref"],"sha256":old["scope_check_digest"]},historical=True)
            new_scope=pointer(root,workflow,plan["scope_check"],historical=True)
            if (old_scope!=new_scope or scope_identity(prior["approval"])!=scope_identity(approval)
                    or old["declaration"]!=intent["declaration"] or intent.get("superseded_rationales")):
                reject("Historical same approval cannot silently revise scope/plan")
        elif associated:
            # A real bound execution must have a recorded ordinary approval
            # transition. Unbound synthetic fixtures deliberately omit it.
            approval_entries=[h for h in history[entry:first] if h.get("event")=="approved"
                              and h.get("from_state") in ("PLAN_REVIEW","REMEDIATION_APPROVAL")]
            for h in approval_entries:
                decision=pointer(root,workflow,effective_pointer(effective,h["ordinary_decision"]),historical=True)
                expected=approval.get("remediation_approval_ref") if h["from_state"]=="REMEDIATION_APPROVAL" else intent["approval_ref"]
                if (decision.get("contract")!="orchestrator-transition-decision/v1"
                        or decision.get("workflow_id")!=workflow or decision.get("approval_ref")!=expected
                        or not expected or any(decision.get(key)!=h.get(key) for key in ("from_state","event","to_state","guard"))
                        or "explicit_user" not in h.get("guard","")
                        or not isinstance(decision.get("rationale"),str) or not decision["rationale"].strip()
                        or not isinstance(decision.get("evidence"),list)
                        or value["plan_check"] not in decision["evidence"]):
                    reject("Historical ordinary approval decision differs")
                for ptr in decision["evidence"]:
                    pointer(root,workflow,retained_evidence_pointer(ptr,retained),json=False,historical=True)
            if actual_bound and len(approval_entries)!=1:
                reject("Bound historical intent lacks unique ordinary approval transition")
        for b,e in associated:
            if (b.get("intent_provenance")!=ref
                    or scope_identity(b["approval_snapshot"])!=scope_identity(approval)
                    or (actual_bound and not k.get("recovery_authority") and b.get("native_owner")!=value["native_owner"])):
                reject("Historical boundary differs from immutable intent approval")
        if k.get("recovery_authority"):
            from knowledge_owner_recovery import lineage_authority,transfers
            chain=transfers(root,workflow,k,historical=True)
            epoch=value.get("owner_epoch")
            if type(epoch) is not int or not 0<=epoch<=len(chain) or value["native_owner"]!=(chain[epoch-1][1]["new_owner"] if epoch else lineage_authority(root,workflow,k,historical=True)["initial_owner"]):
                reject("Historical intent owner differs from recovery epoch")
        values[digest]=value
        prior=value
    if ordered and k.get("plan_check")!=values[ordered[-1]]["plan_check"]:
        reject("Historical current plan-check differs from intent provenance")
    return values
