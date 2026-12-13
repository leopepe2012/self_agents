"""Staged ordinary transition provenance, without replay of today's workflow model."""
from __future__ import annotations
import copy

from check_knowledge_targets import CheckError, canonical_digest
from knowledge_core import pointer, ROLES, logical_slot
from knowledge_provenance import store
from workflow_definition import profile_history_required, core_contract_profile, b_family_profile, s_profile

CORE=set(ROLES)|{"CODE_REVIEW"}


def reject(message):
    raise CheckError("core_transition_history_invalid",message)


def provenance_value(state,result,request,audit):
    k=state["execution"]["project_knowledge"]
    value={"contract":"knowledge-core-transition-provenance/v1","workflow_id":state["workflow_id"],
           "entry":result["history"][-1],"previous_history_digest":canonical_digest(state["history"]),
           "approval":copy.deepcopy(state["approval"]),"intent":k.get("intent"),
           "plan_check":k.get("plan_check"),"blocker":copy.deepcopy(state["execution"].get("blocker")),
           "testing_source":state["testing"].get("source_state"),
           "resolution":audit.get("resolution"),"advisor":audit.get("advisor"),
           "advisor_mode":(state["execution"].get("advisor_reconciliation") or {}).get("mode"),
           "completion":request.get("completion")}
    if audit.get("advisor_completion") is not None:
        value["advisor_completion"] = audit["advisor_completion"]
    if "contract_profile" in k:
        value["contract_profile"]=k["contract_profile"]
    if audit.get("admission_refusal") is not None:
        value["admission_refusal"] = audit["admission_refusal"]
        value["source_state_sha256"] = audit["source_state_sha256"]
    if audit.get("operational_blocker") is not None:
        value["operational_blocker"]=audit["operational_blocker"]
        value["source_state_sha256"]=audit["source_state_sha256"]
        value["operational_resolution_count"]=audit["operational_resolution_count"]
    if request["event"]=="cancelled" and state["current_state"] in CORE:
        value["source_state_sha256"]=audit["source_state_sha256"]
    if audit.get("review_plan_check") is not None:
        value["review_plan_check"]=audit["review_plan_check"]
    if audit.get("execution_unit_aggregate") is not None:
        value["execution_unit_aggregate"]=audit["execution_unit_aggregate"]
    if s_profile(k):
        # Bind the decision head the transition was made against; later decisions
        # advance it, so replay requires membership in the verified chain.
        value["correction_head"]=k.get("correction_head")
        if audit.get("effective_gate") is not None:
            value["effective_gate"]=audit["effective_gate"]
        if audit.get("deferred_report") is not None:
            value["deferred_report"]=audit["deferred_report"]
    return value


def capture(root,state,result,request,audit):
    return store(root,state["workflow_id"],"transition-provenance",
                 provenance_value(state,result,request,audit))


def validate_decision(d, workflow, entry, *, strict, new_write=False):
    """Pure decision identity/field checks shared by writer and replay."""
    if (not isinstance(d,dict) or d.get("contract")!="orchestrator-transition-decision/v1"
            or d.get("workflow_id")!=workflow
            or any(d.get(key)!=entry.get(key) for key in ("from_state","event","to_state","guard"))
            or not isinstance(d.get("rationale"),str) or not d["rationale"].strip()
            or not isinstance(d.get("evidence"),list) or not d["evidence"]):
        reject("Ordinary decision differs from transition or lacks actual guard evidence")
    idle_cancel=(entry["from_state"] in CORE and entry["event"]=="cancelled"
                 and entry["to_state"]=="CANCELLED")
    if idle_cancel:
        if (entry["guard"]!="user_cancelled_at_idle_frontier"
                or not d.get("cancel_confirmation") or d["cancel_confirmation"] not in d["evidence"]
                or any(d.get(key) is not None for key in ("admission_refusal","recovery_resolution","advisor_check","advisor_concern_ids","operational_blocker"))):
            reject("Idle cancellation requires explicit cancellation confirmation, not return or recovery authority")
    elif "cancel_confirmation" in d:
        reject("Cancellation confirmation is permitted only for an idle core cancellation")
    if "operational_blocker" in d:
        if (entry["from_state"] not in ("PREPARE_CODEBASE","PRE_IMPLEMENT_TESTING","IMPLEMENTATION","TESTING")
                or entry["to_state"]!="BLOCKED"
                or not d["operational_blocker"] or d["operational_blocker"] not in d["evidence"]
                or any(d.get(key) is not None for key in ("admission_refusal","recovery_resolution","advisor_check","advisor_concern_ids","cancel_confirmation"))):
            reject("Operational blocker requires original resumable BLOCKED route and exclusive diagnostic evidence")
    if "advisor_decision" in d:
        if (entry["from_state"] != "CODE_REVIEW" or entry["event"] != "review_accepted"
                or entry["to_state"] != "COMPLETED" or not d["advisor_decision"]
                or d["advisor_decision"] not in d["evidence"]
                or any(d.get(k) is not None for k in ("cancel_confirmation", "operational_blocker",
                    "admission_refusal", "recovery_resolution", "advisor_check", "advisor_concern_ids"))):
            reject("Advisor completion decision is exclusive to review_accepted completion")
    if new_write and "completion" in d:
        reject("completion belongs to the transition request, not the ordinary decision")
    if entry["to_state"]!="PLAN_REVIEW":
        # Retained v1 readers historically treated a null key as absent.
        # New writers must omit it; never exempt a non-null legacy extra.
        if d.get("plan_check") is not None or (new_write and "plan_check" in d):
            reject("decision.plan_check is permitted only on entry to PLAN_REVIEW")
    elif strict and (not d.get("plan_check") or d["plan_check"] not in d["evidence"]):
        reject("Entering PLAN_REVIEW requires the mandatory preapproval plan check")


def verify_cancel_confirmation(root,workflow,decision,history,intent,tail,source_sha,*,historical=False):
    """Validate recorded user decision identity, not authenticate a chat user."""
    import re
    value=pointer(root,workflow,decision["cancel_confirmation"],historical=historical)
    expected={"contract":"knowledge-core-user-cancellation/v1","workflow_id":workflow,
              "from_state":decision["from_state"],"decision":"cancel",
              "state_sha256":source_sha,"history_digest":canonical_digest(history),
              "intent":intent,"boundary_history_tail":tail}
    if (not isinstance(source_sha,str) or not re.fullmatch(r"[0-9a-f]{64}",source_sha)
            or not isinstance(value,dict) or set(value)!=set(expected)|{"user_message"}
            or any(value.get(key)!=item for key,item in expected.items())
            or not isinstance(value.get("user_message"),str) or not value["user_message"].strip()):
        reject("Cancellation confirmation differs from exact idle frontier or lacks recorded user message")
    return value


def verify_operational_blocker(root,workflow,decision,history,intent,resolutions,source_sha,blocker,*,historical=False):
    """Bind a recorded operational observation to the exact settled frontier.

    This is cooperating orchestrator evidence, not independent attestation of
    an external failure or permission to charge/exempt an execution attempt.
    """
    import re
    from knowledge_return_rejection import verify_rejected_route
    verify_rejected_route(decision["from_state"],decision["event"],decision["to_state"],blocker)
    value=pointer(root,workflow,decision["operational_blocker"],historical=historical)
    expected={"contract":"knowledge-core-operational-blocker/v1","workflow_id":workflow,
              "from_state":decision["from_state"],"classification":"environment_or_tooling",
              "reason":blocker["reason"],"state_sha256":source_sha,
              "history_digest":canonical_digest(history),"intent":intent,
              "boundary_history_digest":canonical_digest(resolutions)}
    if (not isinstance(source_sha,str) or not re.fullmatch(r"[0-9a-f]{64}",source_sha)
            or not isinstance(value,dict) or set(value)!=set(expected)|{"diagnostic"}
            or any(value.get(key)!=item for key,item in expected.items())
            or value.get("diagnostic")==decision["operational_blocker"]
            or value.get("diagnostic") not in decision["evidence"]
            or not pointer(root,workflow,value["diagnostic"],json=False,historical=historical).strip()):
        reject("Operational blocker differs from exact idle frontier or lacks diagnostic")
    return value


# --- S decision chain: replacements, effective decisions and heads -----------
AUTHORITY_FIELDS=("approval_ref","plan_check","recovery_resolution","admission_refusal","operational_blocker",
                  "cancel_confirmation","advisor_check","advisor_concern_ids","advisor_decision")
NOTICE_CONTRACT="knowledge-core-replacement-notice/v1"


class ReplayFailure(CheckError):
    """The proposed effective projection does not replay downstream.

    Raised only after the original, authority and request were admitted, so a
    published replacement can retain this proven failure as a settled charge.
    """


def approval_required(kind,stop_reasons):
    """Continuation, deferral and redirect are user decisions; reclassification at a stop is disputed."""
    return kind in ("continuation","defer","redirect") or (kind=="classification" and bool(stop_reasons))


def effective_pointer(effective,ptr):
    """Follow replacement links from a retained decision pointer to its effective one."""
    seen=set()
    while effective and isinstance(ptr,dict) and ptr.get("sha256") in effective:
        if ptr["sha256"] in seen:
            reject("Cyclic decision replacement")
        seen.add(ptr["sha256"])
        ptr=effective[ptr["sha256"]]
    return ptr


def chain_replacements(root,workflow,k,*,historical=False):
    """{original decision sha: replacement pointer} from the S decision chain."""
    if not s_profile(k) or "correction_head" not in k:
        return {}
    from knowledge_correction_lineage import read_chain, replacement_disposition
    events,resolve=read_chain(root,workflow,k,historical=historical)
    effective={}
    for e in events:
        if e["kind"]=="replacement":
            payload=resolve(e["payload"])
            # A validated failure keeps the original decision effective.
            if replacement_disposition(e,payload,resolve)[0]=="applied":
                effective[payload["original"]["sha256"]]=payload["replacement"]
    return effective


def head_is_bound(root,workflow,k,head,*,historical=False):
    """A recorded head must be null or one event of the current verified chain."""
    if head is None:
        return True
    from knowledge_correction_lineage import read_chain, event_digest
    events,_=read_chain(root,workflow,k,historical=historical)
    return head.get("sha256") in {event_digest(e) for e in events}


def history_entries(state):
    return [(i,h) for i,h in enumerate(state["history"]) if h.get("ordinary_decision")]


def provenance_ref(state,index):
    entries=history_entries(state)
    refs=state["execution"]["project_knowledge"].get("transition_provenance",[])
    position=[i for i,_ in entries].index(index)
    if position>=len(refs):
        reject("Transition provenance coverage differs")
    return refs[position]


def affected_suffix(root,state,index,upto):
    """Ordered retained decisions, provenance and intent bindings from `index` before `upto`."""
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    refs=k.get("transition_provenance",[])
    entries=history_entries(state)
    result=[]
    for position,(j,h) in enumerate(entries):
        if index<=j<upto:
            if position>=len(refs):
                reject("Transition provenance coverage differs")
            result.extend([h["ordinary_decision"],refs[position]])
    for ref in k.get("intent_provenance",[]):
        bound=pointer(root,workflow,ref,historical=True).get("entry_sequence")
        if type(bound) is int and index<=bound<upto:
            result.append(ref)
    return result


def decision_slot(records,index,entry):
    """Slot, role and dispatch of the stage a retained decision belongs to, or all null."""
    if entry["from_state"] in CORE:
        owners=[b for b,_ in records if b["state"]==entry["from_state"] and b["entry_sequence"]<=index]
        if owners:
            return {"slot_id":owners[-1]["slot_id"],"role":owners[-1]["role"],"dispatch_id":owners[-1]["dispatch_id"]}
    return {"slot_id":None,"role":None,"dispatch_id":None}


def locate_original(state,original,effective,upto):
    """The one retained entry whose current effective decision is `original`."""
    matches=[(j,h) for j,h in history_entries(state)
             if j<upto and effective_pointer(effective,h["ordinary_decision"])==original]
    if len(matches)!=1:
        raise CheckError("correction_replacement_invalid","Original is not the one current effective decision of a retained entry")
    return matches[0]


def authority(decision,entry,provenance):
    """Digest of effective rights, owner, scope and approval, never prose."""
    from knowledge_provenance import scope_identity
    return canonical_digest({"edge":[entry["from_state"],entry["event"],entry["to_state"],entry["guard"]],
        "approval_ref":decision.get("approval_ref"),"scope":scope_identity(provenance["approval"]),
        "intent":provenance.get("intent"),"fields":{f:decision.get(f) for f in AUTHORITY_FIELDS}})


def check_replacement(root,state,receipt,effective,*,historical):
    """Independently replay one published replacement; returns its original-to-replacement edge."""
    from knowledge_correction_lineage import REPLACEMENT_CONTRACT, FRAME, is_pointer
    from advisor_reconciliation_runtime import verify_approval
    from workflow_definition import TERMINAL
    def invalid(message):
        raise CheckError("correction_replacement_invalid",message)
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    fields=set(FRAME)|{"contract","original","original_digest","error","root_id","replacement",
                       "affected_suffix","authority_diff","notification","approval"}
    if (not isinstance(receipt,dict) or set(receipt)!=fields or receipt["contract"]!=REPLACEMENT_CONTRACT
            or not is_pointer(receipt["original"]) or receipt["original_digest"]!=receipt["original"]["sha256"]
            or not is_pointer(receipt["replacement"]) or receipt["replacement"]==receipt["original"]
            or any(not isinstance(receipt[f],str) or not receipt[f].strip() for f in ("error","root_id"))
            or not isinstance(receipt["authority_diff"],dict) or set(receipt["authority_diff"])!={"before","after"}
            or not isinstance(receipt["affected_suffix"],list)):
        invalid("Replacement receipt fields differ")
    upto=receipt["stage_entry"]
    history=state["history"]
    if type(upto) is not int or not 0<upto<=len(history):
        invalid("Replacement names a history frontier that does not exist")
    index,entry=locate_original(state,receipt["original"],effective,upto)
    if entry["to_state"] in TERMINAL:
        invalid("A terminal decision is never rewritten")
    from knowledge_core import closed
    owner=decision_slot(closed(root,workflow,k,historical=historical)[:receipt["after"]],index,entry)
    if any(receipt[name]!=value for name,value in owner.items()):
        invalid("Replacement is not charged against the original decision's slot")
    if receipt["affected_suffix"]!=affected_suffix(root,state,index,upto):
        invalid("Affected suffix differs from the recomputed downstream closure")
    try:
        original=pointer(root,workflow,receipt["original"],historical=historical)
        replacement=pointer(root,workflow,receipt["replacement"],historical=historical)
        validate_decision(original,workflow,entry,strict=False)
        validate_decision(replacement,workflow,entry,strict=profile_history_required(k),new_write=True)
        prior=provenance_ref(state,index)
        provenance=pointer(root,workflow,prior,historical=historical)
        before,after=authority(original,entry,provenance),authority(replacement,entry,provenance)
    except CheckError as exc:
        invalid(str(exc))
    if receipt["authority_diff"]!={"before":before,"after":after}:
        invalid("Authority comparison differs from the retained decisions")
    if before==after:
        notice=receipt["notification"]
        if receipt["approval"] is not None or not is_pointer(notice):
            invalid("Equivalent authority needs a retained notice and no approval")
        value=pointer(root,workflow,notice,historical=historical)
        if (not isinstance(value,dict) or value.get("contract")!=NOTICE_CONTRACT or value.get("workflow_id")!=workflow
                or value.get("request_id")!=receipt["request_id"] or value.get("original")!=receipt["original"]
                or value.get("replacement")!=receipt["replacement"] or value.get("error")!=receipt["error"]):
            invalid("Replacement notice differs from the receipt")
    else:
        if receipt["notification"] is not None:
            invalid("Changed authority needs fresh approval, not a notice")
        verify_approval(root,workflow,receipt,required=True,historical=historical)
    view={**effective,receipt["original"]["sha256"]:receipt["replacement"]}
    for j,_ in history_entries(state):
        if index<=j<upto:
            try:
                verify_entry(root,state,j,provenance_ref(state,j),strict=profile_history_required(k),
                             historical=historical,new_write=True,effective=view)
            except CheckError as exc:
                raise ReplayFailure("correction_replacement_invalid","Effective projection does not replay: "+str(exc)) from exc
    return receipt["original"]["sha256"],receipt["replacement"]


def failure_reproduces(root,state,receipt,effective,*,historical):
    """Whether a replacement recorded as `validated_failed` really fails downstream replay.

    Reruns both downstream validators on the effective projection the replacement
    would have created; admission-level refusals are not a settled failure.
    """
    try:
        original,replacement=check_replacement(root,state,receipt,effective,historical=historical)
    except ReplayFailure:
        return True
    from knowledge_core import closed
    from knowledge_provenance import verify_effective
    k=state["execution"]["project_knowledge"]
    try:
        verify_effective(root,state,{**effective,original:replacement},
                         closed(root,state["workflow_id"],k,historical=historical))
    except CheckError:
        return True
    return False


def verify_correction_chain(root,state,*,historical):
    """S decision chain replay: approvals, debt and replacements. Returns the effective map."""
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    if not s_profile(k) or "correction_head" not in k:
        return {}
    from knowledge_correction_lineage import read_chain, DECISION_KINDS, replacement_disposition, verify_causal_evidence
    from advisor_reconciliation_runtime import verify_approval, deferred_debt
    events,resolve=read_chain(root,workflow,k,historical=historical)
    effective={}
    for event in events:
        payload=resolve(event["payload"])
        if event["kind"] in DECISION_KINDS:
            verify_approval(root,workflow,payload,required=approval_required(event["kind"],event["stop_reasons"]),
                            historical=historical)
            if event["kind"]=="classification":
                # Independent of the fold: every causal proof must still resolve to its pinned bytes.
                verify_causal_evidence(resolve,payload.get("data"))
        elif event["kind"]=="replacement":
            disposition,_=replacement_disposition(event,payload,resolve)
            if disposition=="applied":
                original,replacement=check_replacement(root,state,payload,effective,historical=historical)
                effective[original]=replacement
            elif not failure_reproduces(root,state,payload,effective,historical=historical):
                # A recorded refusal is independently replayed; a forged disposition has no proof.
                raise CheckError("correction_replacement_invalid","Recorded validated failure does not reproduce")
    # Implied debt is derived from the verified decisions, never from the optional cached projection.
    deferred_debt(root,state,historical=historical)
    return effective


def verify_entry(root,state,i,ref,*,strict,historical,new_write=False,retained=None,effective=None):
    """Verify exact entry and its pinned decision/provenance; no live model replay."""
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    history=state["history"]
    h=history[i]
    v=pointer(root,workflow,ref,historical=historical)
    if (v.get("contract")!="knowledge-core-transition-provenance/v1" or v.get("workflow_id")!=workflow
            or v.get("contract_profile")!=k.get("contract_profile")
            or ("contract_profile" in v)!=("contract_profile" in k)
            or v.get("entry")!=h or h.get("sequence")!=i+1
            or v.get("previous_history_digest")!=canonical_digest(history[:i])
            or (i and history[i-1].get("to_state")!=h.get("from_state"))):
        reject("Historical ordinary transition entry differs")
    d=pointer(root,workflow,effective_pointer(effective,h["ordinary_decision"]),historical=historical)
    validate_decision(d,workflow,h,strict=strict,
                      new_write=new_write or bool(b_family_profile(k)))
    from knowledge_result_lineage import retained_evidence_pointer
    for p in d["evidence"]:
        pointer(root,workflow,retained_evidence_pointer(p,retained or {}),json=False,historical=historical)
    source,event,target=h["from_state"],h["event"],h["to_state"]
    if d.get("advisor_decision") is not None and v.get("advisor_completion") is None:
        reject("Historical advisor debt requires pinned A terminal provenance")
    completion_profile=(state["execution"].get("advisor_reconciliation") or {}).get("completion_profile")
    if v.get("advisor_completion") is not None and (
            completion_profile!="advisor-completion/v1" or (source,event,target)!=("CODE_REVIEW","review_accepted","COMPLETED")):
        reject("Advisor terminal provenance is exclusive to A completion")
    if completion_profile=="advisor-completion/v1" and target=="COMPLETED" and not v.get("advisor_completion"):
        reject("Historical A completion requires its retained assessment")
    approval=v["approval"]
    if strict and target=="PLAN_REVIEW" and (not v.get("review_plan_check") or not d.get("plan_check")):
        reject("Historical plan review lacks mandatory preapproval plan check")
    if v.get("review_plan_check") is not None or d.get("plan_check") is not None:
        checked=v.get("review_plan_check")
        if target!="PLAN_REVIEW" or checked!=d.get("plan_check") or checked not in d["evidence"]:
            reject("Historical preapproval plan-check identity differs")
        plan=pointer(root,workflow,checked,historical=historical)
        from knowledge_plan_contract import verify_plan_contract
        scope=pointer(root,workflow,plan["scope_check"],historical=historical)
        verify_plan_contract(k,plan,scope)
        if (plan.get("workflow_id")!=workflow
                or plan.get("findings")!=[] or plan.get("outcome") not in ("passed","not_enabled","enabled_no_capture_required")
                or plan.get("policy_digest")!=k["policy"]["sha256"]):
            reject("Historical preapproval plan check is invalid")
    if source=="PLAN_REVIEW" and event=="approved":
        if strict and (not i or history[i-1].get("to_state")!="PLAN_REVIEW"):
            reject("Historical approval lacks checked review entry")
        if i:
            entry=pointer(root,workflow,effective_pointer(effective,history[i-1]["ordinary_decision"]),historical=historical)
            if (strict or entry.get("plan_check") is not None) and (
                    not entry.get("plan_check") or entry["plan_check"]!=v.get("plan_check")):
                reject("Historical approval differs from the presented plan check")
        if b_family_profile(k):
            plan=pointer(root,workflow,v["plan_check"],historical=historical)
            from knowledge_plan_contract import verify_plan_contract
            scope=pointer(root,workflow,plan["scope_check"],historical=historical)
            verify_plan_contract(k,plan,scope)
            rows=plan["preparation"]["declaration"]["targets"]
            if (bool(rows)!=(target=="PREPARE_CODEBASE")
                    or any(row["path"] not in approval.get("approved_scope",[]) for row in rows.values())):
                reject("Historical approval route differs from pinned preparation declaration")
    if "explicit_user" in h["guard"]:
        key,status={"DESIGN_REVIEW":("design_approval_ref","status"),
                    "REMEDIATION_APPROVAL":("remediation_approval_ref","remediation_status")}.get(source,("knowledge_approval_ref","status"))
        if approval.get(status) not in ("approved","granted") or not d.get("approval_ref") or d["approval_ref"]!=approval.get(key):
            reject("Historical explicit approval differs from ordinary decision")
        if source in ("PLAN_REVIEW","REMEDIATION_APPROVAL") and event=="approved" and v["plan_check"] not in d["evidence"]:
            reject("Historical approval lacks bound plan check")
        if strict and source=="REMEDIATION_APPROVAL" and event=="approved" and (
                not approval.get("remediation_plan_check")
                or approval["remediation_plan_check"]!=v["plan_check"]
                or approval.get("knowledge_approval_ref")!=approval.get("remediation_approval_ref")):
            reject("Historical remediation approval differs from the presented plan check")
    if s_profile(k):
        if "correction_head" not in v or not head_is_bound(root,workflow,k,v["correction_head"],historical=historical):
            reject("Historical transition provenance is not bound to the verified correction chain")
    elif any(key in v for key in ("correction_head","effective_gate","deferred_report")):
        reject("Only S transition provenance may carry decision-chain bindings")
    return d,v


def verify_appended(root,state,result,request,audit,ref,*,strict):
    """Reject malformed candidate provenance before the state CAS."""
    history=result["history"]
    if len(history)!=len(state["history"])+1 or history[:-1]!=state["history"]:
        reject("Candidate transition changed the original history prefix")
    if history[-1].get("ordinary_decision")!=request["decision"]:
        reject("Candidate transition differs from requested decision")
    _,value=verify_entry(root,result,len(history)-1,ref,strict=strict,
                         historical=False,new_write=True)
    if value!=provenance_value(state,result,request,audit):
        reject("Candidate transition provenance differs from actual publication")


def verify(root,state,intents,records):

    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    history=state.get("history",[])
    entries=[(i,h) for i,h in enumerate(history) if h.get("ordinary_decision")]
    # An actual bound intent, or successful completed delivery, requires the
    # complete ordinary decision chain. Unbound diagnostic-only fixtures may
    # retain synthetic entry history, but cannot establish completion.
    bound=any(pointer(root,workflow,p,historical=True).get("native_owner") is not None
              for p in k.get("intent_provenance",[]))
    strict=profile_history_required(k)
    effective=verify_correction_chain(root,state,historical=True)
    if (strict or bound or state["current_state"]=="COMPLETED") and (not entries or len(entries)!=len(history) or history[-1].get("to_state")!=state["current_state"]):
        reject("Historical bound/completed workflow lacks complete ordinary transition chain")
    refs=k.get("transition_provenance",[])
    if not isinstance(refs,list) or len(refs)!=len(entries):
        reject("Historical ordinary transition provenance coverage differs")
    resolutions=k.get("boundary_history",[])
    from knowledge_result_lineage import committed_evidence_map,committed_payload
    retained=committed_evidence_map(root,workflow,records,historical=True)
    for (i,h),ref in zip(entries,refs):
        d,v=verify_entry(root,state,i,ref,strict=strict,historical=True,retained=retained,effective=effective)
        last_provenance=v
        source,event,target=h["from_state"],h["event"],h["to_state"]
        if target=="BLOCKED" or (source=="BLOCKED" and event.startswith("resume_")):
            blocker=v.get("blocker")
            if not isinstance(blocker,dict) or not blocker.get("resume_target") or (source=="BLOCKED" and target!=blocker["resume_target"]):
                reject("Historical blocked/resume identity differs")
        if source=="TESTING" and event=="production_failure" and target!={"IMPLEMENTATION":"IMPLEMENTATION","REMEDIATION":"REMEDIATION","TEST_REMEDIATION":"REMEDIATION"}.get(v.get("testing_source")):
            reject("Historical testing production route differs")
        if source in CORE and event=="cancelled" and target=="CANCELLED":
            if (i!=len(history)-1 or any(v.get(key) is not None for key in
                    ("resolution","admission_refusal","advisor","completion"))
                    or any(b["entry_sequence"]>i for b,_ in records)):
                reject("Historical idle cancellation cannot substitute ordinary/recovery authority")
            verify_cancel_confirmation(root,workflow,d,history[:i],v.get("intent"),
                                       resolutions[-1:],v.get("source_state_sha256"),historical=True)
            continue
        if d.get("operational_blocker") is not None or v.get("operational_blocker") is not None:
            count=v.get("operational_resolution_count")
            if (not d.get("operational_blocker") or d["operational_blocker"]!=v.get("operational_blocker")
                    or type(count) is not int or not 0<=count<=len(records)
                    or any(b["entry_sequence"]>i for b,_ in records[:count])
                    or any(v.get(key) is not None for key in ("resolution","admission_refusal","advisor","completion"))):
                reject("Historical operational blocker differs from recorded frontier")
            verify_operational_blocker(root,workflow,d,history[:i],v.get("intent"),
                                       resolutions[:count],v.get("source_state_sha256"),v.get("blocker"),historical=True)
            continue
        if v.get("admission_refusal") is not None:
            from knowledge_recovery import admission_codes_for_stage, admission_certain
            from knowledge_return_rejection import verify_rejected_route
            refusal = pointer(root,workflow,v["admission_refusal"],historical=True)
            if (refusal.get("code") not in admission_codes_for_stage(k, source)
                    or d.get("admission_refusal") != v["admission_refusal"]
                    or v["admission_refusal"] not in d["evidence"] or d.get("recovery_resolution") is not None
                    or refusal.get("contract") != "knowledge-core-admission-refusal/v1"
                    or refusal.get("state_sha256") != v.get("source_state_sha256")
                    or refusal.get("history_digest") != canonical_digest(history[:i])
                    or refusal.get("intent") != v.get("intent")
                    or refusal.get("observation_digest") != canonical_digest(refusal.get("observation"))
                    or not admission_certain(refusal["observation"],refusal["dispatch_id"])
                    or any(b["dispatch_id"] == refusal["dispatch_id"] for b, _ in records)):
                reject("Historical admission refusal lineage differs or dispatch identity was reused")
            if refusal.get("observation_pointer"):
                observation = pointer(root,workflow,refusal["observation_pointer"],historical=True)
                if observation.get("observation") != refusal["observation"]:
                    reject("Historical admission observation differs")
            verify_rejected_route(source,event,target,v.get("blocker"))
            continue
        if source in CORE:
            p=v.get("resolution")
            if p not in resolutions:
                reject("Historical core transition lacks exact resolution")
            b,e=records[resolutions.index(p)]
            if b["state"]!=source or b["entry_sequence"]>i or not v.get("intent") or b["intent_digest"]!=v["intent"]["sha256"]:
                reject("Historical core transition differs from resolved stage")
            from knowledge_execution_units import slot_arguments
            slot=logical_slot({**state,"history":history[:i],"current_state":source},b["intent_digest"],**slot_arguments(b))
            if slot!=b["slot_id"]:
                reject("Historical transition uses a different logical slot")
            eligible=[j for j,(other,_) in enumerate(records) if other["entry_sequence"]<=i]
            if not eligible or resolutions[eligible[-1]]!=p:
                reject("Historical transition does not use latest resolution")
            if source=="IMPLEMENTATION" and target=="TESTING":
                from knowledge_execution_units import aggregate
                plan=pointer(root,workflow,v["plan_check"],historical=True) if v.get("plan_check") else {}
                proof=aggregate(root,{**state,"history":history[:i],"current_state":source},plan,
                                [records[j] for j in eligible],b["intent_digest"],historical=True)
                if v.get("execution_unit_aggregate")!=proof:
                    reject("Historical implementation aggregate differs from retained unit completion")
            elif "execution_unit_aggregate" in v:
                reject("Unexpected execution unit aggregate on non-implementation transition")
            from knowledge_return_rejection import is_rejected,verify_rejected_route
            if e["outcome"] in ("not_started","interrupted","uncorrectable_return") or is_rejected(e):
                if is_rejected(e) or e["outcome"] == "uncorrectable_return":
                    verify_rejected_route(source,event,target,v.get("blocker"))
                if (target!="BLOCKED" or d.get("recovery_resolution")!=p or p not in d["evidence"]
                        or v.get("blocker",{}).get("resume_target")!=source or e.get("return") is not None):
                    reject("Historical recovery transition differs from original BLOCKED route")
                continue
            if d.get("recovery_resolution") is not None or e.get("return") is None:
                reject("Historical ordinary transition substitutes recovery evidence")
            payload,issues=committed_payload(root,workflow,b,e,historical=True)
            advisor_route=source=="CODE_REVIEW" and event=="findings_found" and "advisor_check" in d
            gate=v.get("effective_gate")
            if gate is not None:
                # The effective event never rewrites the raw result: recompute it from the
                # decisions recorded before this entry and the retained raw evidence.
                from knowledge_stage_evidence import effective_gate
                prior={**state,"history":history[:i],"current_state":source}
                if (issues or effective_gate(root,prior,b,e,payload,historical=True,upto_entry=i)!=gate
                        or gate["effective_event"]!=event or gate["raw_event"]!=payload.get("proposed_event")):
                    reject("Historical effective gate differs from raw result and recorded decisions")
            elif issues or (payload.get("proposed_event")!=event and not (advisor_route and payload.get("proposed_event")=="review_accepted" and e["outcome"]=="accepted")):
                reject("Historical core transition differs from ordinary return")
            advisor=v.get("advisor")
            needs_advisor=source=="CODE_REVIEW" and (event in ("review_accepted","findings_found") or (event=="blocked" and "completed_review_cycle" in e)) and v.get("advisor_mode") in ("checkpoint","enforce")
            if needs_advisor and v.get("advisor_completion") is not None:
                block=(state["execution"].get("advisor_reconciliation") or {})
                if (block.get("completion_profile")!="advisor-completion/v1" or target!="COMPLETED"
                        or event!="review_accepted" or v["advisor_completion"]!=block.get("terminal_assessment")
                        or d.get("advisor_decision")!=block.get("completion_decision")):
                    reject("Historical advisor completion identity differs")
                from advisor_reconciliation_runtime import terminal_errors
                issues=terminal_errors(root,state)
                if issues:
                    reject("; ".join(issues))
            elif needs_advisor:
                allowed={"pass"} if event=="review_accepted" else {"pass","needs_resolution"}
                if not isinstance(advisor,dict) or advisor.get("workflow_id")!=workflow or advisor.get("status") not in allowed or advisor.get("problems")!=[]:
                    reject("Historical advisor check differs from review route")
            if advisor_route:
                pinned=pointer(root,workflow,d["advisor_check"],historical=True)
                if d["advisor_check"] not in d["evidence"] or not isinstance(advisor,dict) or advisor.get("status")!="needs_resolution" or pinned.get("outstanding")!=advisor.get("outstanding") or d.get("advisor_concern_ids")!=advisor.get("outstanding"):
                    reject("Historical advisor remediation evidence differs")
            if target=="COMPLETED" and ((e["outcome"]!="accepted" and gate is None) or v.get("completion")!=k.get("completion")):
                reject("Historical terminal transition lacks accepted review/completion")
            debt=None
            if target=="COMPLETED" and s_profile(k):
                from advisor_reconciliation_runtime import deferred_debt, verify_deferred_report
                debt=deferred_debt(root,state,historical=True)
            if debt:
                pin=v.get("deferred_report")
                if pin is None or verify_deferred_report(root,state,debt,pin=pin,historical=True)!=pin:
                    reject("Historical completion does not show deferred debt in its retained final report")
            elif v.get("deferred_report") is not None:
                reject("Deferred report pin requires completion with deferred debt")
        elif v.get("resolution") is not None:
            reject("Non-core historical transition cannot claim a core resolution")
    if entries and state["current_state"]=="COMPLETED" and (entries[-1][0]!=len(history)-1 or entries[-1][1]["to_state"]!="COMPLETED"):
        reject("Completed history lacks ordinary terminal transition")
    if entries and s_profile(k) and last_provenance.get("correction_head")!=k.get("correction_head"):
        reject("Terminal snapshot is not bound to the final correction head")
