"""Staged ordinary transition provenance, without replay of today's workflow model."""
from __future__ import annotations
import copy
import re

from check_knowledge_targets import (CheckError, canonical_digest, DOC_OBLIGATIONS, INDEX, INDEX_OBLIGATIONS,
                                     RECONCILE_CONTRACT)
from knowledge_core import pointer, ROLES, REVIEW, logical_slot, current_delivery, verify_corrections
from knowledge_projection import transition_seqs
from knowledge_provenance import store
from workflow_definition import default_history_required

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
    if audit.get("admission_refusal") is not None:
        value["admission_refusal"] = audit["admission_refusal"]
        value["source_state_sha256"] = audit["source_state_sha256"]
    if audit.get("operational_blocker") is not None:
        value["operational_blocker"]=audit["operational_blocker"]
        value["source_state_sha256"]=audit["source_state_sha256"]
        value["operational_resolution_count"]=audit["operational_resolution_count"]
    if audit.get("review_plan_check") is not None:
        value["review_plan_check"]=audit["review_plan_check"]
    if audit.get("execution_unit_aggregate") is not None:
        value["execution_unit_aggregate"]=audit["execution_unit_aggregate"]
    if audit.get("pre_unit_aggregate") is not None:
        value["pre_unit_aggregate"]=audit["pre_unit_aggregate"]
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
    if entry["event"]=="cancelled" or entry["to_state"]=="CANCELLED" or "cancel_confirmation" in d:
        reject("Only the host cancel action can cancel")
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
    if "failure_scope" in d:
        scope=d["failure_scope"]
        if (entry["from_state"],entry["event"],entry["to_state"])!=("TESTING","production_failure","IMPLEMENTATION"):
            reject("Failure scope applies only to a production failure returning to IMPLEMENTATION")
        if (not isinstance(scope,dict) or set(scope)!={"resolution","intent","projection_digest","unit_ids"}
                or any(scope[key] not in d["evidence"] for key in ("resolution","intent"))
                or not isinstance(scope["projection_digest"],str)
                or not re.fullmatch(r"[0-9a-f]{64}",scope["projection_digest"])
                or not isinstance(scope["unit_ids"],list) or not scope["unit_ids"]
                or any(not isinstance(uid,str) for uid in scope["unit_ids"])
                or scope["unit_ids"]!=sorted(set(scope["unit_ids"]))):
            reject("Failure scope requires cited resolution and intent, the projection digest and sorted distinct unit IDs")
    if new_write and "completion" in d:
        reject("completion belongs to the transition request, not the ordinary decision")
    if entry["to_state"]!="PLAN_REVIEW":
        # Retained v1 readers historically treated a null key as absent.
        # New writers must omit it; never exempt a non-null legacy extra.
        if d.get("plan_check") is not None or (new_write and "plan_check" in d):
            reject("decision.plan_check is permitted only on entry to PLAN_REVIEW")
    elif strict and (not d.get("plan_check") or d["plan_check"] not in d["evidence"]):
        reject("Entering PLAN_REVIEW requires the mandatory preapproval plan check")


def verify_operational_blocker(root,workflow,decision,history,intent,resolutions,source_sha,blocker,*,historical=False):
    """Bind a recorded operational observation to the exact settled frontier.

    This is cooperating orchestrator evidence, not independent attestation of
    an external failure or permission to charge/exempt an execution attempt.
    """
    import re
    from knowledge_artifact_history import verify_blocked_route
    verify_blocked_route(decision["from_state"],decision["event"],decision["to_state"],blocker)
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


MISSING_KNOWLEDGE_EDGE=("CODE_REVIEW","findings_found","REMEDIATION")


def verify_missing_knowledge(root,workflow,decision,value,*,historical=True):
    """Sorted documents that an accepted review left missing, proved by its pinned `complete` receipt.

    `value` holds the `completion`, `resolution`, `intent` and `plan_check` pointers of the edge. This is
    the only edge that applies an accepted review as findings; the reviewer's own return stays unchanged.
    Paths come from the approved declaration, never from the wording of a finding.
    """
    completion,ref=value["completion"],value.get("resolution")
    if ((decision["from_state"],decision["event"],decision["to_state"])!=MISSING_KNOWLEDGE_EDGE
            or any(key in decision for key in ("advisor_check","advisor_concern_ids","advisor_decision","recovery_resolution"))
            or completion not in decision["evidence"] or ref not in decision["evidence"]):
        reject("Missing knowledge reopens only CODE_REVIEW to REMEDIATION, citing its receipt and the final review resolution")
    def read(item):
        return pointer(root,workflow,item,historical=historical)
    receipt,resolution,intent,plan=read(completion),read(ref),read(value["intent"]),read(value["plan_check"])
    boundary=read(resolution["boundary"])
    if (boundary.get("contract")!=REVIEW or resolution.get("outcome")!="accepted"
            or boundary.get("intent_digest")!=value["intent"]["sha256"]
            or plan.get("plan_digest")!=intent["plan_digest"]
            or plan.get("scope_check")!={"ref":intent["scope_check_ref"],"sha256":intent["scope_check_digest"]}):
        reject("Missing knowledge requires the accepted review of the bound intent and plan")
    readiness=read(boundary["readiness"])
    expected={"reconcile_contract":RECONCILE_CONTRACT,"runtime_gate":"knowledge-runtime-gate/v1",
              "phase":"complete","workflow_id":workflow,"intent_digest":value["intent"]["sha256"],
              "enabled":True,"outcome":"failed","transition_authorized":False,
              "review_boundary":resolution["boundary"],"review_cycle":resolution["completed_review_cycle"],
              "review_report_sha256":resolution["review_report"]["sha256"],
              "latest_result_sha256":boundary["latest_result_sha256"],
              **{key:readiness.get(key) for key in ("snapshot_digest","changed_paths","registry_digest","actual_registry")}}
    findings=receipt.get("findings")
    if (any(receipt.get(key)!=item for key,item in expected.items())
            or not isinstance(findings,list) or not findings):
        reject("Missing-knowledge receipt differs from the final reconciliation of the accepted review")
    targets,changes=intent["declaration"]["targets"],intent["declaration"]["changes"]
    paths=set()
    for item in findings:
        code,cap=item.get("code"),item.get("capability")
        owed=(INDEX if code in INDEX_OBLIGATIONS and cap in changes
              else targets[cap]["doc"] if code in DOC_OBLIGATIONS and cap in targets else None)
        if owed is None or item.get("path")!=owed or not item.get("detail"):
            reject("Missing-knowledge finding differs from the approved declaration")
        paths.add(owed)
    return sorted(paths)


def verify_entry(root,state,i,ref,*,strict,historical,new_write=False,retained=None):
    """Verify exact entry and its pinned decision/provenance; no live model replay."""
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    history=state["history"]
    h=history[i]
    v=pointer(root,workflow,ref,historical=historical)
    if (v.get("contract")!="knowledge-core-transition-provenance/v1" or v.get("workflow_id")!=workflow
            or "contract_profile" in v or v.get("entry")!=h or h.get("sequence")!=i+1
            or v.get("previous_history_digest")!=canonical_digest(history[:i])
            or (i and history[i-1].get("to_state")!=h.get("from_state"))):
        reject("Historical ordinary transition entry differs")
    d=pointer(root,workflow,h["ordinary_decision"],historical=historical)
    validate_decision(d,workflow,h,strict=strict,new_write=new_write)
    from knowledge_result_lineage import retained_evidence_pointer
    for p in d["evidence"]:
        pointer(root,workflow,retained_evidence_pointer(p,retained or {}),json=False,historical=historical)
    source,event,target=h["from_state"],h["event"],h["to_state"]
    if v.get("completion") is not None and target!="COMPLETED":
        verify_missing_knowledge(root,workflow,d,v,historical=historical)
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
            if not history[i-1].get("ordinary_decision"):
                reject("Historical approval after a successor rewind lacks a freshly checked review entry")
            entry=pointer(root,workflow,history[i-1]["ordinary_decision"],historical=historical)
            if (strict or entry.get("plan_check") is not None) and (
                    not entry.get("plan_check") or entry["plan_check"]!=v.get("plan_check")):
                reject("Historical approval differs from the presented plan check")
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
    if any(key in v for key in ("correction_head","effective_gate","deferred_report")):
        reject("Retired decision-chain bindings have no reader")
    return d,v


def verify_failure_scope(root,state,i,decision,resolution,intent,plan):
    """Direct repair scope of the production failure at history position `i` (contract effective-work).

    The declared units must be completed units of the aggregate that entered the failed test, under
    the same intent and projection. The host proves identity and membership; which units the failure
    affects stays the orchestrator's recorded judgment.
    """
    scope=decision["failure_scope"]
    history=state["history"]
    ordinary=[j for j,h in enumerate(history[:i]) if h.get("ordinary_decision")]
    refs=state["execution"]["project_knowledge"].get("transition_provenance",[])
    exit_index=next((j for j in reversed(ordinary) if (history[j]["from_state"],history[j]["to_state"])
                     ==("IMPLEMENTATION","TESTING")),None)
    projection=plan.get("execution_unit_projection")
    if exit_index is None or len(refs)<len(ordinary) or not projection:
        reject("Failure scope requires explicit units and their retained implementation exit")
    value=pointer(root,state["workflow_id"],refs[ordinary.index(exit_index)],historical=True)
    aggregate=value.get("execution_unit_aggregate") or {}
    if (value.get("entry")!=history[exit_index] or scope["resolution"]!=resolution or scope["intent"]!=intent
            or value.get("intent")!=intent or scope["projection_digest"]!=projection["units_digest"]
            or aggregate.get("projection_digest")!=projection["units_digest"]
            or not set(scope["unit_ids"])<=set(aggregate.get("unit_receipts",{}))):
        reject("Failure scope differs from the failed test, its intent or the completed implementation aggregate")


def verify_advisor_route(root,workflow,d,v):
    """An advisor-only findings route stands on its pinned checkpoint, never on the flag alone."""
    advisor=v.get("advisor")
    pinned=pointer(root,workflow,d["advisor_check"],historical=True)
    if (d["advisor_check"] not in d["evidence"] or not isinstance(advisor,dict)
            or advisor.get("workflow_id")!=workflow or advisor.get("problems")!=[]
            or advisor.get("status")!="needs_resolution" or pinned.get("outstanding")!=advisor.get("outstanding")
            or d.get("advisor_concern_ids")!=advisor.get("outstanding")):
        reject("Historical advisor remediation evidence differs")


def verify_retained_entry(root,state,i,records):
    """Decision and provenance of one ordinary entry, read as retained evidence."""
    history=state["history"]
    refs=state["execution"]["project_knowledge"].get("transition_provenance",[])
    position=sum(bool(h.get("ordinary_decision")) for h in history[:i])
    if not history[i].get("ordinary_decision") or position>=len(refs):
        reject("Route lacks its retained transition provenance")
    from knowledge_result_lineage import committed_evidence_map
    retained=committed_evidence_map(root,state["workflow_id"],
                                    [(b,e) for b,e in records if b["entry_sequence"]<=i],historical=True)
    return verify_entry(root,state,i,refs[position],strict=default_history_required(),historical=True,retained=retained)


REVIEW_VERDICTS=("findings_found","review_accepted")


def _last_departure(history,source,events=None):
    """Index of the latest ordinary departure from `source`, by one of `events` when given, else None."""
    return next((i for i in reversed(range(len(history))) if history[i]["from_state"]==source
                 and (events is None or history[i]["event"] in events)
                 and history[i].get("ordinary_decision")),None)


def missing_knowledge_repair(root,state,records):
    """Exact paths of the open missing-knowledge repair at the end of `state["history"]`, else None.

    The latest ordinary review verdict (`findings_found` or `review_accepted`) decides. A blocked
    review gives no verdict, so it, like approval and failed-test re-entries, neither widens nor
    drops the repair; the next verdict replaces it.
    """
    history=state.get("history",[])
    i=_last_departure(history,"CODE_REVIEW",REVIEW_VERDICTS)
    if i is None or (history[i]["from_state"],history[i]["event"],history[i]["to_state"])!=MISSING_KNOWLEDGE_EDGE:
        return None
    from knowledge_core import _EFFECTIVE, _require_role_scope
    memo=_EFFECTIVE.get()
    memo={} if memo is None else memo
    key=("missing-knowledge",state["workflow_id"],i)
    if key not in memo:
        d,v=verify_retained_entry(root,state,i,records)
        if v.get("completion") is None:
            # Only a proved findings or advisor route falls back to ordinary scope; `effective_work` shares this key.
            route=(state["workflow_id"],history[i]["sequence"])
            if route not in memo:
                memo[route]=verify_route(root,state,i,records)
            memo[key]=None
        else:
            memo[key]=verify_missing_knowledge(root,state["workflow_id"],d,v)
    paths=memo[key]
    if paths is not None:
        # The edge is immutable; the approval belongs to each boundary.
        _require_role_scope(state["approval"],"implementer",paths)
    return paths


def _failed_test_returned(root,state,records):
    """Whether a delivered `failed` test report sent the open missing-knowledge repair back to REMEDIATION.

    Only the latest ordinary departure from TESTING after the repair edge counts. The status comes from
    the report its resolution retained, never from the live report, `testing.last_result` or the outcome.
    """
    history=state["history"]
    i=_last_departure(history,"TESTING")
    if (i is None or i<_last_departure(history,"CODE_REVIEW",REVIEW_VERDICTS)
            or (history[i]["event"],history[i]["to_state"])!=("production_failure","REMEDIATION")):
        return False
    from knowledge_core import _EFFECTIVE
    memo=_EFFECTIVE.get()
    memo={} if memo is None else memo
    workflow=state["workflow_id"]
    # `effective_work` keeps its verified routes under the same key.
    route,key=(workflow,history[i]["sequence"]),("failed-test",workflow,i)
    if key not in memo:
        if route not in memo:
            memo[route]=verify_route(root,state,i,records)
        b,e=records[memo[route][0]]
        receipt=pointer(root,workflow,e["receipt"],historical=True)
        delivery=receipt.get("tester_delivery")
        failed=False
        if delivery is not None:
            from knowledge_artifact_history import verify as verify_artifacts
            from knowledge_result_lineage import committed_payload
            retained=verify_artifacts(root,workflow,b,e,receipt,historical=True)
            report=pointer(root,workflow,retained[delivery["ref"]],historical=True)
            returned=committed_payload(root,workflow,b,e,historical=True)[0]["result"]["test_report"]
            if any(report.get(field)!=returned[field] for field in ("status","cycle_token")):
                reject("Retained test report differs from the return that reopened the repair")
            failed=report["status"]=="failed"
        memo[key]=failed
    return memo[key]


def repair_scope(root,state,records,scope,*,remediation_paths=None,boundary=None,historical=False,graph=None):
    """The one writer scope of a missing-knowledge repair dispatch, or None when ordinary scope rules apply.

    Dispatch, claim, resolution, provenance, recovery and the live snapshot check all derive it here,
    each from its own history prefix, earlier records and approval. An attempt writes every missing
    document. After a delivered `failed` test it may add approved production code: any part of it, or
    under the planning trace `graph` exactly the code of the REMEDIATION tasks. A consented debt
    remediation (design §4.4) writes the path union of its bound receipts instead, inside that same
    authority: `remediation_paths` at prepare, else the committed arm of the recorded `boundary`.
    """
    if state["current_state"]!="REMEDIATION":
        return None
    documents=missing_knowledge_repair(root,state,records)
    if documents is None:
        return None
    if not isinstance(scope,list) or any(not isinstance(p,str) for p in scope):
        reject("Missing-knowledge repair requires an exact path list")
    from knowledge_operations import _writer_scope, remediation_scope
    from knowledge_plan_trace import is_knowledge_path, verify_dispatch
    if remediation_paths is None and boundary is not None:
        remediation_paths=remediation_scope(root,state,boundary,historical=historical)
    debt=remediation_paths is not None
    # Derived even for a documents-only scope: damaged test evidence refuses every repair dispatch.
    code=({p for p in (remediation_paths if debt else scope) if not is_knowledge_path(p)}
          if _failed_test_returned(root,state,records) else set())
    required=remediation_paths if debt else sorted({*documents,*code})
    if not required or not set(required)<={*documents,*code}:
        reject("Debt remediation must stay inside the missing-knowledge repair: "+", ".join(documents))
    if sorted(scope)!=required:
        reject("Missing-knowledge repair must write exactly: "+", ".join(required))
    if code:
        _writer_scope(state,{"role":"implementer","allowed_paths":sorted(code)})
    verify_dispatch(graph,None,"REMEDIATION","implementer",required,
                    repair=set(required)-code,partial=debt)
    return required


def verify_route(root,state,i,records):
    """What one opening route proves: `(index of its cited resolution or None, declared unit IDs or None)`."""
    d,v=verify_retained_entry(root,state,i,records)
    h=state["history"][i]
    source,event=h["from_state"],h["event"]
    if source not in CORE:
        return None,None
    workflow=state["workflow_id"]
    resolutions=state["execution"]["project_knowledge"]["boundary_history"]
    eligible=[j for j,(b,_) in enumerate(records) if b["entry_sequence"]<=i]
    if not eligible or v.get("resolution")!=resolutions[eligible[-1]]:
        reject("Route does not cite the latest resolution of its stage")
    b,e=records[eligible[-1]]
    if b["state"]!=source or b["intent_digest"]!=(v.get("intent") or {}).get("sha256") or e.get("return") is None:
        reject("Route differs from the resolved stage and intent")
    from knowledge_result_lineage import committed_payload
    payload,issues=committed_payload(root,workflow,b,e,historical=True)
    advisor_only=event=="findings_found" and "advisor_check" in d
    if advisor_only:
        verify_advisor_route(root,workflow,d,v)
    # `verify_entry` already proved a completion pointer on this event.
    accepted_review=advisor_only or (event=="findings_found" and v.get("completion") is not None)
    if issues or (payload.get("proposed_event")!=event and not (
            accepted_review and payload.get("proposed_event")=="review_accepted" and e["outcome"]=="accepted")):
        reject("Route differs from the ordinary return it applies")
    if "failure_scope" not in d:
        return eligible[-1],None
    verify_failure_scope(root,state,i,d,v["resolution"],v["intent"],
                         pointer(root,workflow,v["plan_check"],historical=True))
    return eligible[-1],tuple(d["failure_scope"]["unit_ids"])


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


REWIND_EVENT="successor-rewind"
_REWIND_FIELDS=frozenset({"sequence","from_state","event","guard","to_state","at","successor"})


def verify_rewind(root,state,i,*,historical=True):
    """Host `successor-rewind` entry (design §5.4): verified through its successor record, never an ordinary decision.

    The entry must continue the chain, cite exactly one published `successor` fact of this
    workflow, and move to the `rewind_to` that record pinned from the phase it was taken in.
    `verify_corrections` proves the record itself.
    """
    from knowledge_projection import SUCCESSOR_CONTRACT
    workflow=state["workflow_id"]
    history=state["history"]
    h=history[i]
    if (set(h)!=_REWIND_FIELDS or h.get("event")!=REWIND_EVENT or h.get("guard")!="host"
            or h.get("sequence")!=i+1 or (i and history[i-1].get("to_state")!=h.get("from_state"))
            or h.get("from_state")==h.get("to_state")):
        reject("Historical successor rewind entry differs")
    ref=h["successor"]
    published=[g for g in (state["execution"]["project_knowledge"].get("publications") or [])
               if {"kind":"successor","ref":ref} in g["facts"]]
    record=pointer(root,workflow,ref,historical=historical)
    if len(published)==1:
        verify_corrections(root,state,before=published[0]["publication_seq"]+1)
    if (len(published)!=1 or record.get("contract")!=SUCCESSOR_CONTRACT
            or record.get("kind") not in ("invalidate","revert") or record.get("rewind_to")!=h["to_state"]
            or record.get("publication_seq")!=published[0]["publication_seq"]
            or published[0]["phase"]!=h["to_state"]
            or not str(record.get("operation_id","")).startswith(workflow+":")
            or published[0]["operation_id"]!=record["operation_id"]):
        reject("Historical successor rewind differs from its published correction")


HOST_CANCEL_EVENT="cancelled"
HOST_CANCEL_CONTRACT="knowledge-core-host-cancel/v1"
_HOST_CANCEL_FIELDS=frozenset({"sequence","from_state","event","guard","to_state","at","cancel","user_decision_ref"})


def host_cancel_operation(root,state,record,*,historical=True):
    """Stop at cancellation; its predecessor may be unreadable."""
    from knowledge_operations import _records
    for _, operation in _records(root,state,historical=historical):
        if operation["request"]["operation_id"] == record.get("operation_id"):
            return operation
    reject("Historical host cancellation operation is missing")


def verify_host_cancel(root,state,i=-1,*,historical=True):
    """Verify the new cancellation record without certifying the history it closes."""
    workflow=state["workflow_id"]
    history=state.get("history")
    if not isinstance(history,list) or not history:
        reject("Historical host cancellation history is missing")
    if i==-1:
        i=len(history)-1
    if not 0<=i<len(history) or not isinstance(history[i],dict):
        reject("Historical host cancellation entry differs")
    h=history[i]
    if (set(h)!=_HOST_CANCEL_FIELDS or h.get("event")!=HOST_CANCEL_EVENT or h.get("to_state")!="CANCELLED"
            or h.get("guard")!="user_cancelled" or h.get("sequence")!=i+1 or i!=len(history)-1):
        reject("Historical host cancellation entry differs")
    record=pointer(root,workflow,h["cancel"],historical=historical)
    head=host_cancel_operation(root,state,record,historical=historical) if isinstance(record,dict) else {}
    if (not isinstance(record,dict) or record.get("contract")!=HOST_CANCEL_CONTRACT
            or record.get("workflow_id")!=workflow or record.get("from_state")!=h["from_state"]
            or record.get("history_digest")!=canonical_digest(record.get("previous_history", history[:i]))
            or head.get("status")!="committed" or head.get("request",{}).get("action")!="cancel"
            or head["request"].get("operation_id")!=record.get("operation_id")
            or head.get("result",{}).get("cancel")!=h["cancel"]
            or record.get("user_decision_ref")!=h["user_decision_ref"]
            or head["request"].get("payload",{}).get("user_decision_ref")!=record["user_decision_ref"]):
        reject("Historical host cancellation differs from its operation")
    pointer(root,workflow,record["user_decision_ref"],json=False,historical=historical)


def verify(root,state,intents,records):

    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    history=state.get("history",[])
    rewinds=[i for i,h in enumerate(history) if h.get("event")==REWIND_EVENT and "ordinary_decision" not in h]
    for i in rewinds:
        verify_rewind(root,state,i)
    cancels=[i for i,h in enumerate(history) if "cancel" in h and "ordinary_decision" not in h]
    for i in cancels:
        verify_host_cancel(root,state,i)
    entries=[(i,h) for i,h in enumerate(history) if h.get("ordinary_decision")]
    strict=default_history_required()
    # Design §6.1 (as in knowledge_provenance._cancelled_before_approval): a verified host cancel
    # needs no approval, so a chain it closes before any `approved` step need not be fully ordinary.
    cancelled_before_approval=(cancels==[len(history)-1]
                               and not any(h.get("event")=="approved" for h in history))
    # Every entry is ordinary, a verified host rewind or the final host cancel; nothing else may sit in the chain.
    if (strict or records or state["current_state"]=="COMPLETED") and (
            not (entries or cancels) or history[-1].get("to_state")!=state["current_state"]
            or (len(entries)+len(rewinds)+len(cancels)!=len(history) and not cancelled_before_approval)):
        reject("Historical bound/completed workflow lacks complete ordinary transition chain")
    refs=k.get("transition_provenance",[])
    if not isinstance(refs,list) or len(refs)!=len(entries):
        reject("Historical ordinary transition provenance coverage differs")
    resolutions=k.get("boundary_history",[])
    from knowledge_result_lineage import committed_evidence_map,committed_payload
    retained=committed_evidence_map(root,workflow,records,historical=True)
    seqs=transition_seqs(k,history)
    for (i,h),ref in zip(entries,refs):
        d,v=verify_entry(root,state,i,ref,strict=strict,historical=True,retained=retained)
        source,event,target=h["from_state"],h["event"],h["to_state"]
        if target=="BLOCKED" or (source=="BLOCKED" and event.startswith("resume_")):
            blocker=v.get("blocker")
            if not isinstance(blocker,dict) or not blocker.get("resume_target") or (source=="BLOCKED" and target!=blocker["resume_target"]):
                reject("Historical blocked/resume identity differs")
        if source=="TESTING" and event=="production_failure" and target!={"IMPLEMENTATION":"IMPLEMENTATION","REMEDIATION":"REMEDIATION","TEST_REMEDIATION":"REMEDIATION"}.get(v.get("testing_source")):
            reject("Historical testing production route differs")
        if event=="cancelled" or target=="CANCELLED":
            reject("Only a recorded host cancel can cancel")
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
            from knowledge_artifact_history import verify_blocked_route
            refusal = pointer(root,workflow,v["admission_refusal"],historical=True)
            if (refusal.get("code") not in admission_codes_for_stage(source)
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
            verify_blocked_route(source,event,target,v.get("blocker"))
            continue
        if source in CORE:
            p=v.get("resolution")
            if p not in resolutions:
                reject("Historical core transition lacks exact resolution")
            b,e=records[resolutions.index(p)]
            if b["state"]!=source or b["entry_sequence"]>i or not v.get("intent") or b["intent_digest"]!=v["intent"]["sha256"]:
                reject("Historical core transition differs from resolved stage")
            from knowledge_execution_units import slot_arguments
            # Work identity uses the approval works recorded with the boundary; the live
            # transition refused any generation change, so today's approval is not evidence.
            slot=logical_slot({**state,"history":history[:i],"current_state":source,"approval":b.get("approval_snapshot")},
                              b["intent_digest"],**slot_arguments(b))
            if slot!=b["slot_id"]:
                reject("Historical transition uses a different logical slot")
            eligible=[j for j,(other,_) in enumerate(records) if other["entry_sequence"]<=i]
            if not eligible or resolutions[eligible[-1]]!=p:
                reject("Historical transition does not use latest resolution")
            if source=="IMPLEMENTATION" and target=="TESTING":
                from knowledge_execution_units import aggregate
                plan=pointer(root,workflow,v["plan_check"],historical=True) if v.get("plan_check") else {}
                proof=aggregate(root,{**state,"history":history[:i],"current_state":source},plan,
                                [records[j] for j in eligible],b["intent_digest"],historical=True,
                                before=seqs.get(h["sequence"],0))
                if v.get("execution_unit_aggregate")!=proof:
                    reject("Historical implementation aggregate differs from retained unit completion")
            elif "execution_unit_aggregate" in v:
                reject("Unexpected execution unit aggregate on non-implementation transition")
            if source=="PRE_IMPLEMENT_TESTING" and event=="baseline_ready" and "pre_unit" in b:
                from knowledge_execution_units import verify_pre_rows
                if not isinstance(v.get("pre_unit_aggregate"),dict):
                    reject("Historical named PRE exit lacks its retained aggregate")
                # The aggregate only proves itself; which units had to be covered is the closing dispatch's.
                if any(v["pre_unit_aggregate"].get(key)!=b["pre_unit"][key] for key in ("units","units_digest")):
                    reject("Historical named PRE exit declaration differs from closing boundary")
                verify_pre_rows(root,{**state,"history":history[:i],"current_state":source,"approval":b["approval_snapshot"]},
                                v["pre_unit_aggregate"],[records[j] for j in eligible],
                                before=seqs.get(h["sequence"],0),complete=True)
            elif "pre_unit_aggregate" in v:
                reject("Unexpected named PRE aggregate on this transition")
            from knowledge_artifact_history import rejected_return,verify_blocked_route
            if e["outcome"] in ("not_started","not_delivered") or rejected_return(e):
                if rejected_return(e):
                    verify_blocked_route(source,event,target,v.get("blocker"))
                if (target!="BLOCKED" or d.get("recovery_resolution")!=p or p not in d["evidence"]
                        or v.get("blocker",{}).get("resume_target")!=source or e.get("return") is not None):
                    reject("Historical recovery transition differs from original BLOCKED route")
                continue
            if d.get("recovery_resolution") is not None or e.get("return") is None:
                reject("Historical ordinary transition substitutes recovery evidence")
            if not current_delivery(root,{**state,"history":history[:i],"current_state":source},
                                    [records[j] for j in eligible],before=seqs.get(h["sequence"],0)):
                reject("Historical transition exits on a withdrawn or earlier-entry delivery")
            payload,issues=committed_payload(root,workflow,b,e,historical=True)
            advisor_route=source=="CODE_REVIEW" and event=="findings_found" and "advisor_check" in d
            accepted_review=advisor_route or (event=="findings_found" and v.get("completion") is not None)
            if issues or (payload.get("proposed_event")!=event and not (accepted_review and payload.get("proposed_event")=="review_accepted" and e["outcome"]=="accepted")):
                reject("Historical core transition differs from ordinary return")
            advisor=v.get("advisor")
            needs_advisor=source=="CODE_REVIEW" and (event in ("review_accepted","findings_found") or (event=="blocked" and "completed_review_cycle" in e)) and v.get("advisor_mode")=="checkpoint"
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
                verify_advisor_route(root,workflow,d,v)
            if "failure_scope" in d:
                verify_failure_scope(root,state,i,d,p,v["intent"],
                                     pointer(root,workflow,v["plan_check"],historical=True))
            if target=="COMPLETED" and (e["outcome"]!="accepted" or v.get("completion")!=k.get("completion")):
                reject("Historical terminal transition lacks accepted review/completion")
        elif v.get("resolution") is not None:
            reject("Non-core historical transition cannot claim a core resolution")
    if entries and state["current_state"]=="COMPLETED" and (entries[-1][0]!=len(history)-1 or entries[-1][1]["to_state"]!="COMPLETED"):
        reject("Completed history lacks ordinary terminal transition")
