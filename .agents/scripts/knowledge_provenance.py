"""Immutable staged intent provenance; recorded ordinary decisions, not user attestation."""
from __future__ import annotations

import copy
import os

from check_knowledge_targets import (CheckError, canonical_digest, digest_bytes,
    evidence_bytes, ignored_runtime_ref, direct_plan_content_only)
from knowledge_bootstrap import canonical_bytes, _temporary, _sync_dir
from knowledge_core import pointer, approved_scope, PASS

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


def _package(approval):
    """The planning manifest one approval pins; an absent field differs from an explicit null."""
    return "approved_plan_artifacts" in approval, approval.get("approved_plan_artifacts")


def _checked_package(plan,approval):
    """Manifest of `approval`, held to the slot identities retained by its plan check; None without any.

    Only an absent field with the implementation plan as sole slot falls back to that checked digest.
    """
    from knowledge_operations import approved_artifacts
    if "planning_slots" not in plan:
        return None
    slots={slot:entry["path"] for slot,entry in plan["planning_slots"].items()}
    return approved_artifacts({"artifacts":slots,"approval":approval},plan)


def _direct_package(previous,previous_plan,approval,plan):
    """Package after a direct revision: the previous effective one with only the plan digest advanced.

    None when the preimage or the derived package differs from its checked slots.
    """
    from knowledge_operations import advanced_manifest
    explicit,pinned=_package(approval)
    try:
        checked=_checked_package(previous_plan,approval)
        if (explicit,pinned)!=previous:
            return None
        advanced=None
        if pinned is not None or checked is not None:
            advanced=advanced_manifest(pinned if explicit else checked,plan)
            _checked_package(plan,{"approved_plan_artifacts":advanced})
    except (CheckError,KeyError,TypeError,AttributeError,ValueError):
        return None
    return explicit,advanced if explicit else None


def capture(root,state,request):
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    history=state.get("history",[])
    from knowledge_operations import authorization
    value={"contract":"knowledge-core-intent-provenance/v1","workflow_id":workflow,
           "intent":request["intent"],"plan_check":request["plan_check"],
           "previous_intent":k.get("intent"),"approval":copy.deepcopy(state["approval"]),
           "source_state":state["current_state"],"entry_sequence":len(history),
           "history_digest":canonical_digest(history),"revision_decision":request.get("revision_decision"),
           "authorization":authorization(root, workflow, "bind")}
    return store(root,workflow,"intent-provenance",value)


def retired_profile_pin(value):
    """Provenance captured under a retired profile or correction head has no v6 reader."""
    return "contract_profile" in value or "correction_head" in value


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


def check_live(root,state,intent):
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    chain=k.get("intent_provenance")
    if not isinstance(chain,list) or not chain:
        reject("Current intent lacks immutable approval provenance")
    ref=chain[-1]
    value=pointer(root,workflow,ref)
    if (value.get("contract")!="knowledge-core-intent-provenance/v1" or retired_profile_pin(value)
            or value.get("workflow_id")!=workflow or value.get("intent")!=k["intent"]
            or value.get("plan_check")!=k["plan_check"]
            or value.get("approval",{}).get("knowledge_approval_ref")!=intent["approval_ref"]
            or scope_identity(value["approval"])!=scope_identity(state["approval"])):
        reject("Current intent approval provenance differs from role-specific scope")
    if "plan_snapshot" in value:
        reject("Unsupported plan snapshot in provenance")
    from knowledge_operations import verify_authorization
    verify_authorization(workflow, value.get("authorization"))
    return ref


def _historical_binding(root, state, k):
    """Read retained idle bind takeovers only. Never inspect or create a live binding."""
    from check_knowledge_targets import strict_json
    from knowledge_lifecycle import SHA
    workflow = state["workflow_id"]
    authority = pointer(root, workflow, k["recovery_authority"], historical=True)
    prefix = ".agents/orchestration/runtime/" + workflow
    def snapshot(kind, digest):
        ref = prefix + "-evidence/core-owner-" + kind + "-" + digest + ".bin"
        raw = pointer(root, workflow, {"ref": ref, "sha256": digest}, json=False, historical=True)
        return strict_json(raw, ref, "core_provenance_invalid")

    binding = snapshot("binding", authority["binding_sha256"])
    owner = binding["session_sha256"]
    if (authority.get("contract") != "knowledge-core-recovery-authority/bind-v1"
            or authority.get("mode") != "local_bind_confirmation" or authority.get("workflow_id") != workflow
            or binding.get("contract") != "knowledge-core-session-binding/v1"
            or binding.get("workflow_id") != workflow or binding.get("state_ref") != prefix + ".json"
            or authority.get("initial_owner") != owner or not SHA.fullmatch(owner) or not k.get("owner_transfers")):
        reject("Historical bind authority differs from retained binding")
    owners = [owner]
    history = state["history"]
    for i, ref in enumerate(k["owner_transfers"]):
        transfer = pointer(root, workflow, ref, historical=True)
        prior = snapshot("state", transfer["state_sha256"])
        prior_k = prior["execution"]["project_knowledge"]
        if (transfer.get("contract") != "knowledge-core-bind-takeover/v1"
                or transfer.get("workflow_id") != workflow or transfer.get("authority") != k["recovery_authority"]
                or transfer.get("binding_sha256") != authority["binding_sha256"]
                or transfer.get("confirmed") is not True or transfer.get("prompt") != authority["prompt"]
                or transfer.get("assurance") != authority["mode"] or transfer.get("independently_attested") is not False
                or transfer.get("previous_transfer") != (k["owner_transfers"][i-1] if i else None)
                or transfer.get("old_owner") != owners[-1] or transfer["new_owner"] in owners
                or not SHA.fullmatch(transfer["new_owner"]) or prior.get("workflow_id") != workflow
                or prior_k.get("owner_transfers", []) != k["owner_transfers"][:i]
                or prior_k.get("intent") != transfer["intent"] or prior_k.get("boundary_history")
                or transfer.get("boundary_count") != 0 or transfer.get("markers") != []
                or any(transfer[n] is not None for n in ("boundary", "claim", "native_lifecycle", "observed_snapshot"))
                or any(prior_k.get(n) for n in ("expected_review", "outstanding_boundary", "dispatch_claim"))
                or len(prior["history"]) != transfer["history_count"]
                or history[:transfer["history_count"]] != prior["history"]
                or canonical_digest(prior["history"]) != transfer["history_digest"]):
            reject("Historical idle takeover differs from retained state")
        owners.append(transfer["new_owner"])
    return owners[-1], len(owners) - 1


def _cancelled_before_approval(root,state):
    """Design §6.1: a host cancel needs no approval, so a chain that a verified host cancel
    closes before any `approved` transition may bind dispatches without one."""
    history=state.get("history",[])
    if (not history or any(h.get("event")=="approved" for h in history)
            or history[-1].get("event")!="cancelled" or "cancel" not in history[-1]):
        return False
    from knowledge_transition_history import verify_host_cancel
    verify_host_cancel(root,state,len(history)-1,historical=True)
    return True


def verify(root,state,intents,intent_refs,ordered,records):
    """Rebuild recorded approval/revision lineage without current Git or schema."""
    workflow=state["workflow_id"]
    from knowledge_result_lineage import committed_evidence_map,retained_evidence_pointer
    retained=committed_evidence_map(root,workflow,records,historical=True)
    k=state["execution"]["project_knowledge"]
    history=state.get("history",[])
    refs=k.get("intent_provenance",[])
    if not isinstance(refs,list) or len(refs)!=len(ordered):
        reject("Historical intent provenance coverage differs from intent chain")
    from knowledge_lifecycle import historical_owner
    from workflow_definition import TERMINAL
    legacy = any("native_owner" in b and "attempt_id" not in b for b, _ in records)
    if legacy and (state.get("current_state") not in TERMINAL or "operation_head" in state or "attempts" in k):
        reject("Owner-only records cannot authorize an active or attempt-based workflow")
    binding = None
    if legacy and (k.get("recovery_authority") or k.get("owner_transfers")):
        binding = _historical_binding(root, state, k)
    values={}
    package=None
    prior=None
    previous_end=0
    for i,(digest,ref) in enumerate(zip(ordered,refs)):
        value=pointer(root,workflow,ref,historical=True)
        intent=intents[digest]
        approval=value.get("approval",{})
        entry=value.get("entry_sequence")
        if (value.get("contract")!="knowledge-core-intent-provenance/v1" or retired_profile_pin(value)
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
        from knowledge_plan_contract import verify_plan_contract,retained_revision_identity
        scope=pointer(root,workflow,plan["scope_check"],historical=True)
        verify_plan_contract(k,plan,scope)
        from knowledge_execution_units import verify_retained, verify_staging_plan, require_supported_execution
        from knowledge_staging_schedule import unit_schedule
        verify_retained(root, plan, approval, historical=True)
        require_supported_execution(k,plan,scope)
        if unit_schedule(scope.get("staging_schedule")):
            raw=pointer(root,workflow,plan["execution_unit_projection"]["source_snapshot"],json=False,historical=True)
            verify_staging_plan(plan,scope,raw)
        retained_revision_identity(root,workflow,plan,historical=True)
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
        if "plan_snapshot" in value:
            reject("Unsupported plan snapshot in provenance")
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
        if legacy:
            owner = historical_owner(value, historical=True)
            epoch = value.get("owner_epoch")
            if (not owner or "authorization" in value or (binding and binding != (owner, epoch))
                    or (not binding and epoch is not None)
                    or any(historical_owner(b, historical=True) != owner or b.get("owner_epoch") != epoch
                           for b, _ in associated)):
                reject("Historical owner differs from retained dispatch or binding")
        else:
            from knowledge_operations import verify_authorization
            verify_authorization(workflow, value.get("authorization"))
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
            decision=pointer(root,workflow,revision,historical=True)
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
            old=intents[ordered[i-1]]
            old_scope=pointer(root,workflow,{"ref":old["scope_check_ref"],"sha256":old["scope_check_digest"]},historical=True)
            new_scope=pointer(root,workflow,plan["scope_check"],historical=True)
            if (old_scope!=new_scope or scope_identity(prior["approval"])!=scope_identity(approval)
                    or old["declaration"]!=intent["declaration"] or intent.get("superseded_rationales")):
                reject("Historical same approval cannot silently revise scope/plan")
        elif associated:
            approval_entries=[h for h in history[entry:first] if h.get("event")=="approved"
                              and h.get("from_state") in ("PLAN_REVIEW","REMEDIATION_APPROVAL")]
            for h in approval_entries:
                decision=pointer(root,workflow,h["ordinary_decision"],historical=True)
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
            if len(approval_entries)!=1 and not (not approval_entries and _cancelled_before_approval(root,state)):
                reject("Historical intent lacks unique ordinary approval transition")
        if revision:
            # The pre-bind snapshot stays immutable: it continues the previous effective package, and
            # every later approval of this intent shows only the one digest its checked plan advanced.
            # An owner-only record predates checked slots; every later direct revision must retain them.
            prior_plan=pointer(root,workflow,prior["plan_check"],historical=True)
            unproven="authorization" in value and not ("planning_slots" in plan and "planning_slots" in prior_plan)
            package=None if unproven else _direct_package(package,prior_plan,approval,plan)
            if package is None or any(_package(b["approval_snapshot"])!=package for b,_ in associated):
                reject("Historical direct revision manifest differs from its authorized digest")
        else:
            # An explicit new approval starts its own anchor.
            package=_package(approval)
        for b,e in associated:
            if (b.get("intent_provenance")!=ref
                    or scope_identity(b["approval_snapshot"])!=scope_identity(approval)):
                reject("Historical boundary differs from immutable intent approval")
        values[digest]=value
        prior=value
    if ordered and k.get("plan_check")!=values[ordered[-1]]["plan_check"]:
        reject("Historical current plan-check differs from intent provenance")
    return values
