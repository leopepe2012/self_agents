"""Historical evidence and admission-refusal checks; no runner attestation."""
from __future__ import annotations

from check_knowledge_targets import CheckError, evidence_bytes, digest_bytes, strict_json, ignored_runtime_ref
from knowledge_bootstrap import _sync_dir
from knowledge_core import pointer, closed, MUTATION, REVIEW, PASS, ROLES, effective_pass
from check_knowledge_targets import canonical_digest, RECONCILE_CONTRACT
from knowledge_bootstrap import verify_default_policy
from workflow_definition import requires_default, TERMINAL
import knowledge_worktree as worktree


def reject(message):
    raise CheckError("core_recovery_invalid", message)



def historical_stage(root,state,intent,boundary,resolution,previous,*,prior_records=()):
    """Verify retained semantic relationships, not current Git or today's schema.

    The actual checker report remains the recorded evidence of schema and
    boundary verification at execution time. Never re-run it against later
    repository bytes or treat it as an ordinary guard decision.
    """
    workflow=state["workflow_id"]
    def read(ref, *, json=True):
        return pointer(root,workflow,ref,json=json,historical=True)
    dispatch=read(boundary["dispatch"])
    stage=boundary["state"]
    role="code_reviewer" if boundary["contract"]==REVIEW else ROLES.get(stage)
    if (not role or boundary["role"]!=role or dispatch.get("result_contract")!="result-contract/v1"
            or dispatch.get("invocation_kind")!="workflow" or dispatch.get("workflow_id")!=workflow
            or dispatch.get("current_state")!=stage or dispatch.get("agent")!=role
            or dispatch.get("dispatch_id")!=boundary["dispatch_id"]):
        reject("Historical dispatch envelope differs from boundary")
    mutation=dispatch.get("mutation_boundary",{})
    ownership="review_reports" if role=="code_reviewer" else ("test_only" if role=="tester" else "approved_production")
    if (mutation.get("ownership")!=ownership or mutation.get("baseline_required")!=(role!="code_reviewer")
            or mutation.get("write_intent")!=("none" if role=="code_reviewer" else ("test_artifacts" if role=="tester" else "production"))):
        reject("Historical dispatch ownership differs from role")
    entry=boundary.get("entry_sequence")
    history=state.get("history",[])
    if type(entry) is not int or not 1<=entry<=len(history):
        reject("Historical boundary lacks exact stage entry")
    approval=boundary.get("approval_snapshot")
    if (not isinstance(approval,dict) or approval.get("knowledge_approval_ref")!=intent["approval_ref"]
            or approval.get("status") not in ("approved","granted")):
        reject("Historical dispatch lacks recorded approval identity")
    # The work identity is [workflow, role, phase, unit, generation]: the generation
    # comes from the approval works recorded at dispatch, never today's approval;
    # the entry slice only proves the stage was persisted when the boundary opened.
    from knowledge_core import logical_slot
    stage_state={**state,"history":history[:entry],"current_state":stage}
    from knowledge_execution_units import slot_arguments
    if logical_slot({**stage_state,"approval":approval},boundary["intent_digest"],
                    **slot_arguments(boundary))!=boundary["slot_id"]:
        reject("Historical slot differs from recorded work identity")
    from knowledge_core import approved_scope
    if approved_scope({"approval":approval})!=set(intent["planned_paths"]):
        reject("Historical approval scope differs from intent")
    if boundary.get("artifact_allocation") is not None:
        from knowledge_core import matches_artifact_allocation
        if not matches_artifact_allocation(workflow,boundary):
            reject("Historical per-dispatch artifact allocation differs")
    if boundary["contract"]==MUTATION:
        paths=boundary.get("allowed_paths")
        keys=("approved_verification_scope","approved_remediation_verification_scope") if role=="tester" else ("approved_scope","approved_remediation_scope")
        role_paths=set().union(*(set(approval.get(key,[])) for key in keys))
        if not isinstance(paths,list) or not set(paths)<=role_paths:
            reject("Historical dispatch exceeds role-specific approved scope")
        if (boundary.get("approval_ref")!=intent["approval_ref"]
                or boundary.get("scope_digest")!=canonical_digest(sorted(intent["planned_paths"]))
                or boundary.get("ownership")!=ownership or not isinstance(paths,list)
                or any(not isinstance(path,str) for path in paths) or len(paths)!=len(set(paths))
                or not set(paths)<=set(intent["planned_paths"])):
            reject("Historical mutation scope differs from approved intent")
        phase="preflight"
        readiness=read(boundary["preflight"])
        allowed_outcomes={"ready","not_enabled"}
    else:
        if stage!="CODE_REVIEW":
            reject("Historical reviewer boundary has wrong state")
        phase="review"
        readiness=read(boundary["readiness"])
        allowed_outcomes=PASS
        if not previous or boundary.get("latest_result_sha256")!=previous["sha256"]:
            reject("Historical reviewer does not reference latest result")
    prior_sha=(previous or {}).get("sha256")
    k=state["execution"]["project_knowledge"]
    frontier=next((i for i,p in enumerate(k.get("boundary_history",[]))
                   if pointer(root,workflow,p,historical=True)["boundary"]==resolution["boundary"]),None)
    if frontier is None:
        reject("Historical boundary_history lacks the resolution boundary entry")
    from knowledge_staging_schedule import (effective_schedule, unit_schedule,
                                           require_writer_frontier, unit_debt_checkpoint)
    if "intent_provenance" not in boundary:
        reject("Historical boundary lacks intent_provenance")
    provenance=read(boundary["intent_provenance"])
    intent_ref=provenance["intent"]
    from knowledge_execution_units import verify_boundary, verify_writable_paths
    plan=read(provenance["plan_check"]) if provenance.get("plan_check") else {}
    verify_boundary(root, {**stage_state,"approval":approval}, plan, dispatch, boundary,
                    prior_records, historical=True)
    schedule,head=effective_schedule(root,state,intent,intent_ref=intent_ref,
                                    frontier=frontier,entry_sequence=entry,historical=True)
    require_writer_frontier(root, stage_state, plan, schedule, boundary, prior_records, historical=True)
    def receipt_identity(value,expected_phase,outcomes):
        if (value.get("reconcile_contract")!=RECONCILE_CONTRACT
                or value.get("runtime_gate")!="knowledge-runtime-gate/v1"
                or value.get("phase")!=expected_phase or value.get("workflow_id")!=workflow
                or value.get("intent_digest")!=boundary["intent_digest"]
                or value.get("enabled")!=intent["enabled"] or value.get("findings")!=[]
                or value.get("staging_schedule")!=(schedule if value.get("staging_amendment") else intent["staging_schedule"])
                or value.get("staging_amendment")!=head
                or value.get("latest_result_sha256")!=prior_sha
                or value.get("outcome") not in outcomes
                or value.get("transition_authorized") is not False):
            reject("Historical reconciliation receipt identity differs")
    receipt_identity(readiness,phase,allowed_outcomes)
    verify_writable_paths(plan, readiness.get("changed_paths"))
    if unit_schedule(schedule):
        from knowledge_staging_schedule import (_debt_keys, pending_reservation_issue, writer_scope_issue,
                                                logical_migration,validate_migration,verify_migration_baseline)
        anchor=validate_migration(intent,schedule,logical_migration(plan))
        if not previous and anchor is not None:
            if boundary["contract"]!=MUTATION:
                reject("Historical logical migration requires first mutating-stage checkpoint")
            verify_migration_baseline(anchor,readiness,read(boundary["baseline"]),intent)
        pending = _debt_keys(readiness.get("pending"),set(intent["planned_paths"]))
        if previous:
            earlier = read(previous)
            if pending - _debt_keys(earlier.get("pending"),set(intent["planned_paths"])):
                reject("Historical logical preflight reopens fulfilled obligation")
        if boundary["contract"] == MUTATION:
            issue = pending_reservation_issue(schedule,readiness,boundary["dispatch_id"],stage,boundary=boundary)
            issue = issue or writer_scope_issue(schedule,readiness,boundary["dispatch_id"],stage,
                                                boundary["allowed_paths"],boundary=boundary)
            if issue:
                reject("Historical logical preflight violates approved authority: "+issue)
        elif pending:
            reject("Historical logical review has outstanding debt")
    from knowledge_artifact_history import rejected_return, verify_rejected_resolution
    if rejected_return(resolution):
        verify_rejected_resolution(root,workflow,boundary,resolution,historical=True)
    if resolution["outcome"] in ("not_started", "not_delivered") or rejected_return(resolution):
        outputs=state.get("metadata",{}).get("raw_context",{}).get("agent_outputs",[])
        if not isinstance(outputs,list):
            reject("Historical recovery contradicts ordinary result index")
        if any(isinstance(e,dict) and e.get("dispatch_id")==boundary["dispatch_id"] for e in outputs):
            reject("Historical recovery contradicts ordinary result index")
        return
    from knowledge_result_lineage import committed_pointer, committed_payload
    def ordinary(field,*,json=True):
        return read(committed_pointer(root,workflow,boundary,resolution,field,historical=True),json=json)
    payload,errors=committed_payload(root,workflow,boundary,resolution,historical=True)
    if (errors or not isinstance(payload,dict) or any(payload.get(key)!=dispatch.get(key)
            for key in ("result_contract","variant","invocation_kind","workflow_id","current_state","agent","dispatch_id"))
            or payload.get("executor_agent")!=role):
        reject("Historical ordinary return differs from exact dispatch")
    event=payload.get("proposed_event")
    report=ordinary("acceptance")
    if (report.get("result_contract")!="result-contract/v1" or report.get("dispatch_id")!=boundary["dispatch_id"]
            or report.get("variant")!=dispatch["variant"] or report.get("schema")!={"outcome":"valid","errors":[]}
            or report.get("dispatch_boundary")!={"outcome":"verified","reasons":[]}
            or report.get("transition")!={"outcome":"not_evaluated","proposed_event":event,"in_allowed_events":True}
            or event not in dispatch["allowed_events"] or report.get("transition_authorized") is not False):
        reject("Historical ordinary acceptance differs from verified return")
    outputs=state.get("metadata",{}).get("raw_context",{}).get("agent_outputs",[])
    matches=[entry for entry in outputs if isinstance(entry,dict) and entry.get("dispatch_id")==boundary["dispatch_id"]]
    if (len(matches)!=1 or any(matches[0].get(key)!=dispatch.get(key)
                for key in ("result_contract","agent","variant"))
            or matches[0].get("result_ref")!=resolution["return"]["ref"]
            or matches[0].get("acceptance_ref")!=resolution["acceptance"]["ref"]
            or ("result_candidate" in resolution and matches[0].get("candidate")!=resolution["result_candidate"])):
        reject("Historical result index differs from committed return")
    success={"PREPARE_CODEBASE":"codebase_prepared","PRE_IMPLEMENT_TESTING":"baseline_ready",
             "IMPLEMENTATION":"fix_ready" if state["workflow_name"]=="wf_bug_resolving" else "implementation_ready",
             "TESTING":"tests_passed","REMEDIATION":"remediation_ready","CODE_REVIEW":"review_accepted"}.get(stage)
    if (resolution["outcome"]=="accepted")!=(event==success):
        reject("Historical resolution outcome contradicts ordinary event")
    if boundary["contract"]==MUTATION:
        evidence=ordinary("diagnostic")
        changed=evidence.get("actual_changed_paths")
        if (evidence.get("baseline_ref")!=boundary["baseline"]["ref"] or not isinstance(changed,list)
                or any(not isinstance(path,str) for path in changed)
                or not set(changed)<=set(boundary["allowed_paths"])):
            reject("Historical ordinary mutation exceeds boundary")
        receipt=read(resolution["receipt"])
        receipt_identity(receipt,"result",PASS|{"pending"})
        verify_writable_paths(plan, receipt.get("changed_paths"))
        if receipt.get("dispatch_id")!=boundary["dispatch_id"]:
            reject("Historical result receipt dispatch differs")
        from knowledge_staging_schedule import deferral_allowed
        if unit_schedule(schedule):
            proof = unit_debt_checkpoint(intent, schedule, boundary, readiness, receipt, previous,
                                         read(previous) if previous else None,
                                         ordinary_success=resolution["outcome"]=="accepted",
                                         migration=logical_migration(plan),prior_records=prior_records)
            if receipt.get("unit_debt") != proof:
                reject("Historical logical debt receipt differs from retained lineage")
        elif "unit_debt" in receipt:
            reject("Unexpected logical debt receipt on legacy schedule")
        elif receipt["outcome"]=="pending" and not deferral_allowed(schedule, boundary):
            reject("Historical pending result violates approved schedule")
        if "execution_unit_id" in boundary and resolution["outcome"]=="accepted":
            from knowledge_execution_units import verify_completion
            verify_completion(root,boundary,receipt,payload,changed,historical=True,
                              state=stage_state,plan=plan,records=prior_records)
        elif "execution_unit_completion" in receipt:
            reject("Unexpected execution unit completion evidence")
        from knowledge_execution_units import handover_checkpoint
        handover_checkpoint(root,plan,boundary,receipt,changed,historical=True)
        if "unit_edits" in receipt:
            reject("Retired unit edit history has no reader")
        if not set(receipt.get("changed_paths",[]))<=set(intent["planned_paths"]):
            reject("Historical aggregate mutation exceeds intent")
    elif resolution.get("receipt") is not None and resolution["receipt"]!=boundary["readiness"]:
        reject("Historical review receipt differs from readiness")
    if resolution.get("review_report"):
        from knowledge_stage_evidence import verify_review_report
        snapshot=next(p["snapshot"] for p in resolution["artifact_snapshots"] if p["original"]==resolution["review_report"])
        verify_review_report(read(snapshot,json=False),payload["result"],workflow,resolution["review_report"])
    if (boundary["contract"]==MUTATION and boundary.get("tester_plan") and resolution["outcome"]=="accepted"
            and (not receipt.get("tester_delivery") or receipt.get("tester_plan")!=boundary["tester_plan"] or not receipt.get("stage_dependencies"))):
        reject("Historical accepted tester lacks exact plan, delivery or dependencies")
    if boundary["contract"]==MUTATION and "pre_unit" in boundary:
        from knowledge_execution_units import pre_sealed
        snapshot=next(p["snapshot"] for p in resolution["artifact_snapshots"] if p["original"]==boundary["tester_plan"])
        if read(snapshot).get("pre_units")!=boundary["pre_unit"]["units"]:
            reject("Historical named PRE unit differs from its pinned execution plan")
        if resolution["outcome"]=="accepted":
            pre_sealed(root,workflow,resolution["boundary"],boundary,receipt)
    elif boundary["contract"]==MUTATION and "pre_unit_observation" in receipt:
        reject("Historical default PRE result claims a named observation")
    if boundary["contract"]==MUTATION and receipt.get("tester_delivery"):
        snapshots={p["original"]["ref"]:p["snapshot"] for p in resolution["artifact_snapshots"]}
        raw_report=read(snapshots[receipt["tester_delivery"]["ref"]],json=False)
        if stage=="TESTING":
            data=strict_json(raw_report,receipt["tester_delivery"]["ref"],"core_recovery_invalid")
            projected=payload["result"]["test_report"]
            if data.get("status")!=projected["status"] or data.get("cycle_token")!=projected["cycle_token"]:
                reject("Historical final test report differs from accepted return")
        elif stage=="PRE_IMPLEMENT_TESTING":
            from knowledge_stage_evidence import pre_projection
            data=pre_projection(raw_report)
            projected=payload["result"]["pre_test_report"]
            if data.get("status")!=projected["status"] or data.get("cycle_token")!=projected["cycle_token"] or data.get("manifest_ref")!=projected["manifest_ref"]:
                reject("Historical PRE report differs from accepted return")


@effective_pass()
def historical(root, state):
    """Read retained core resolution graph without Git replay.

    This is a staged audit, not full terminal/runtime validation or certification.
    """
    if not requires_default(state) or state.get("current_state") not in TERMINAL:
        reject("Historical audit requires terminal v6 delivery candidate")
    if state.get("status")!={"COMPLETED":"completed","DEFERRED":"deferred","CANCELLED":"cancelled"}[state["current_state"]]:
        reject("Historical terminal state/status differ")
    verify_default_policy(root, state)
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    if "native_guard" in k or "native_adoption_ref" in k:
        reject("Native history uses separate verification")
    if state["current_state"] != "CANCELLED" and any(
            k.get(field) for field in ("outstanding_boundary", "expected_review", "dispatch_claim")):
        reject("Terminal candidate retains unresolved boundary or claim")
    from knowledge_native import journal
    journal(root,state)
    records = closed(root, workflow, k, historical=True)
    from knowledge_operations import audit_attempts
    audit_attempts(root, state, records)
    current = k.get("intent")
    intents = {}
    intent_refs={}
    aggregate = None
    while current is not None:
        value = pointer(root, workflow, current, historical=True)
        digest = current["sha256"]
        if digest in intents or value.get("workflow_id") != workflow:
            reject("Cyclic or foreign intent lineage")
        intents[digest] = value
        intent_refs[digest]=current
        baseline = {"ref": value["baseline_ref"], "sha256": value["baseline_digest"]}
        if aggregate is not None and baseline != aggregate:
            reject("Aggregate baseline changed across intent revisions")
        aggregate = baseline
        pointer(root, workflow, baseline, historical=True)
        scope = pointer(root, workflow, {"ref": value["scope_check_ref"], "sha256": value["scope_check_digest"]}, historical=True)
        if (scope.get("workflow_id") != workflow or scope.get("policy_digest") != k["policy"]["sha256"]
                or any(scope.get(field) != value.get(field) for field in
                       ("plan_ref", "plan_digest", "planned_paths", "staging_ref", "staging_digest", "staging_schedule"))):
            reject("Historical scope and intent differ")
        if value.get("staging_ref") is not None:
            schedule=pointer(root, workflow, {"ref": value["staging_ref"], "sha256": value["staging_digest"]}, historical=True)
            from check_knowledge_targets import read_staging_schedule
            # Read-only format validation, not permission to bind or defer.
            # The retained provenance, per-result debt and aggregate gates
            # below independently enforce the supported logical staging lane.
            if schedule!=value.get("staging_schedule") or schedule!=read_staging_schedule(
                    root,value["staging_ref"],value["staging_digest"],planning_only=True):
                reject("Historical schedule bytes differ from approved schedule")
        elif value.get("staging_schedule") is not None:
            reject("Historical intent contains unbound schedule")
        prior = value.get("previous_intent_ref")
        prior_digest = value.get("previous_intent_digest")
        if (prior is None) != (prior_digest is None):
            reject("Incomplete predecessor identity")
        previous_result = value.get("previous_result_ref")
        previous_digest = value.get("previous_result_digest")
        if (previous_result is None) != (previous_digest is None):
            reject("Incomplete previous result identity")
        if previous_result is not None:
            if {"ref": previous_result, "sha256": previous_digest} not in [r["evidence"] for r in k["results"]]:
                reject("Revision references unknown result")
        current = {"ref": prior, "sha256": prior_digest} if prior is not None else None
    ordered=list(reversed(list(intents)))
    rank={digest:index for index,digest in enumerate(ordered)}
    last_rank=-1
    by_slot={}
    latest_result={}
    seen=[]
    last_entry=0
    for boundary, resolution in records:
        digest=boundary["intent_digest"]
        if digest not in intents or rank[digest]<last_rank:
            reject("Historical dispatch references unknown or superseded intent")
        last_rank=rank[digest]
        prior=by_slot.setdefault(boundary["slot_id"],[])
        from knowledge_core import check_retry_predecessor, check_dispatch_schedule, reopened_work
        check_retry_predecessor(k, boundary, prior, historical=True, read=lambda p: pointer(root, workflow, p, historical=True),
                                reopened=lambda: reopened_work(root, state, boundary, seen, prior, historical=True))
        entry=boundary.get("entry_sequence")
        if type(entry) is not int or entry<last_entry:
            reject("Historical stage entry order differs")
        last_entry=entry
        from knowledge_staging_schedule import effective_schedule, staging_slot, writer_accepted,unit_schedule
        schedule,_=effective_schedule(root,state,intents[digest],intent_ref=intent_refs[digest],
                                      frontier=len(seen),entry_sequence=entry,historical=True)
        if schedule:
            plan=None
            if unit_schedule(schedule):
                provenance=pointer(root,workflow,boundary["intent_provenance"],historical=True)
                plan=pointer(root,workflow,provenance["plan_check"],historical=True)
            check_dispatch_schedule(k, schedule, boundary, seen, prior, historical=True,plan=plan,root=root,workflow=workflow)
            if boundary["contract"]==MUTATION and boundary.get("staging_slot")!=staging_slot(schedule, boundary):
                reject("Historical staging slot differs from schedule")
            if boundary["contract"]==REVIEW and not writer_accepted(schedule, seen, digest):
                reject("Historical review lacks successful designated writer")
        seen.append((boundary,resolution))
        prior.append((boundary,resolution))
        historical_stage(root,state,intents[digest],boundary,resolution,latest_result.get(digest),
                         prior_records=seen[:-1])
        if boundary["contract"]==MUTATION and resolution.get("receipt"):
            latest_result[digest]=resolution["receipt"]
    for index,digest in enumerate(ordered):
        value=intents[digest]
        prior_digest=ordered[index-1] if index else None
        if value.get("previous_intent_digest")!=prior_digest:
            reject("Historical intent predecessor differs")
        previous=latest_result.get(prior_digest)
        if (value.get("previous_result_ref"),value.get("previous_result_digest"))!=(
                (previous or {}).get("ref"),(previous or {}).get("sha256")):
            reject("Historical revision does not reference latest predecessor result")
    from knowledge_provenance import verify as verify_provenance
    verify_provenance(root,state,intents,intent_refs,ordered,records)
    from knowledge_transition_history import verify as verify_transitions
    verify_transitions(root,state,intents,records)
    if k.get("plan_check"):
        plan = pointer(root, workflow, k["plan_check"], historical=True)
        current_intent = intents.get((k.get("intent") or {}).get("sha256"))
        if current_intent is None or plan.get("scope_check") != {"ref": current_intent["scope_check_ref"], "sha256": current_intent["scope_check_digest"]}:
            reject("Historical current plan does not bind current intent")
    if state["current_state"] == "COMPLETED":
        review = k.get("review")
        completion = k.get("completion")
        if (not review or not completion or not records or records[-1][0]["contract"] != REVIEW
                or records[-1][1]["outcome"] != "accepted"
                or records[-1][1]["boundary"] != review["boundary"]
                or review["cycle"] != state["execution"]["review_cycle"]):
            reject("Completed candidate lacks current accepted reviewer")
        # The exact accepted report bytes were checked via the immutable snapshot
        # in historical_stage; do not replay a later mutable canonical report.
        receipt = pointer(root, workflow, completion, historical=True)
        from knowledge_execution_units import verify_writable_paths
        verify_writable_paths(plan if k.get("plan_check") else {}, receipt.get("changed_paths"))
        b,e=records[-1]
        readiness=pointer(root,workflow,b["readiness"],historical=True)
        current_intent=intents[k["intent"]["sha256"]]
        if (review.get("evidence")!=b["readiness"] or review.get("return")!=e["return"]
                or review.get("dispatch_cycle")!=b["cycle"] or e.get("completed_review_cycle")!=review["cycle"]
                or e.get("review_report")!={"ref":review["report_ref"],"sha256":review["report_sha256"]}
                or state.get("approval",{}).get("knowledge_approval_ref")!=current_intent["approval_ref"]
                or state.get("artifacts",{}).get("review_report")!=review["report_ref"]
                or receipt.get("snapshot_digest")!=readiness.get("snapshot_digest")
                or receipt.get("latest_result_sha256")!=(latest_result.get(k["intent"]["sha256"]) or {}).get("sha256")
                or receipt.get("findings")!=[] or receipt.get("pending")!=[]):
            reject("Historical completion lineage differs from retained review")
        if (receipt.get("phase") != "complete" or receipt.get("outcome") not in PASS
                or receipt.get("intent_digest") != k["intent"]["sha256"]
                or receipt.get("review_boundary") != review["boundary"]
                or receipt.get("review_cycle") != review["cycle"]
                or receipt.get("review_report_sha256") != review["report_sha256"]):
            reject("Historical completion differs from current accepted review")
    return {"outcome": "history_checked", "resolution_count": len(records),
            "intent_count": len(intents), "transition_authorized": False}


def record_publication_failure(root,state_ref,expected,operation,error):
    """Write an immutable observation, never a resolution or recovery authorization."""
    import os
    import uuid
    from knowledge_bootstrap import canonical_bytes
    from check_knowledge_targets import valid_workflow_id
    state_raw=evidence_bytes(root,state_ref)
    state=strict_json(state_raw,state_ref,"core_recovery_invalid")
    workflow=state["workflow_id"]
    valid_workflow_id(workflow)
    if not requires_default(state) or state_ref!=f".agents/orchestration/runtime/{workflow}.json":
        reject("Publication diagnostic requires canonical staged state")
    k=state.get("execution",{}).get("project_knowledge",{})
    ref=f".agents/orchestration/runtime/{workflow}-evidence/core-publication-rejected-{uuid.uuid4().hex}.json"
    ignored_runtime_ref(root,workflow,ref)
    value={"contract":"knowledge-core-publication-rejection/v1","workflow_id":workflow,
           "operation":operation,"expected_state_sha256":expected,"observed_state_sha256":digest_bytes(state_raw),
           "boundary":k.get("outstanding_boundary") or k.get("expected_review"),
           "claim":k.get("dispatch_claim"),"reason":str(error)[:500]}
    target=root/ref
    target.parent.mkdir(exist_ok=True)
    ignored_runtime_ref(root,workflow,ref)
    with target.open("xb") as handle:
        handle.write(canonical_bytes(value))
        handle.flush()
        os.fsync(handle.fileno())
    _sync_dir(target.parent)
    return {"ref":ref,"sha256":digest_bytes(canonical_bytes(value))}


def attach_publication_failure(root,state_ref,expected,operation,error):
    """Attach evidence or diagnostic-storage failure without hiding the primary error."""
    try:
        error.publication_diagnostic=record_publication_failure(root,state_ref,expected,operation,error)
    except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as diagnostic_error:
        error.publication_diagnostic_error=str(diagnostic_error)


def admission_codes_for_stage(k, stage):
    """Select refusal authority from the stage, not caller evidence.

    W01a: the unprofiled v6 implementation proves a narrow pre-spawn retry
    refusal. This is a stop-only route; it never authorizes another try.
    """
    if stage == "IMPLEMENTATION":
        return frozenset(("retry_predecessor_invalid", "slot_attempts_exhausted", "pending_writer_scope_incomplete"))
    if stage in ("PREPARE_CODEBASE","PRE_IMPLEMENT_TESTING","TESTING"):
        return frozenset(("pending_schedule_missing",))
    return frozenset()


def admission_observation(root, state, did, *, excluded=()):
    """Observe uncertainty before reproducing an error; an error is not proof of a native veto."""
    from check_knowledge_targets import canonical_digest, capture_v2_baseline
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
    excluded = {(p["ref"], p["sha256"]) for p in excluded}
    files = {}
    for path in (root / prefix).rglob("*"):
        if path == root / prefix / "core-worktree-identity.json":
            continue
        if path.is_symlink():
            raise CheckError("core_admission_uncertain", "Symlink evidence is uncertain; inspect the reference before proceeding")
        if not path.is_file():
            continue
        ref = path.relative_to(root).as_posix()
        raw = evidence_bytes(root, ref)
        try:
            value = strict_json(raw, ref, "core_admission_uncertain")
        except CheckError:
            value = None
        files[ref] = (raw, value)
    def bound(value, seen):
        if isinstance(value, dict):
            if value.get("dispatch_id") == did:
                return True
            if set(value) == {"ref", "sha256"} and value["ref"] in files and value["ref"] not in seen:
                raw, linked = files[value["ref"]]
                if digest_bytes(raw) == value["sha256"] and bound(linked, seen | {value["ref"]}):
                    return True
            return any(bound(v, seen) for v in value.values())
        return isinstance(value, list) and any(bound(v, seen) for v in value)
    records = []
    for ref, (raw, value) in sorted(files.items()):
        pin = {"ref": ref, "sha256": digest_bytes(raw)}
        contract = value.get("contract", "") if isinstance(value, dict) else ""
        if not isinstance(contract, str):
            # Invalid contract metadata is not evidence of no execution.
            value = None
            contract = ""
        if (ref, pin["sha256"]) in excluded and contract in (
                "knowledge-core-admission-refusal/v1", "knowledge-core-admission-observation/v1", "orchestrator-transition-decision/v1"):
            continue
        uncertain = (contract.startswith("knowledge-core-native-") or contract in (
            "knowledge-core-claim-rejection/v1", "knowledge-core-lifecycle-rejection/v1",
            "knowledge-core-publication-rejection/v1", "knowledge-core-admission-refusal/v1"))
        if ((uncertain and bound(value, {ref})) or (value is None and (did in ref or did.encode() in raw))):
            records.append(pin)
    markers = {}
    for ref in (prefix + "core-parent-live.json", prefix + "core-delegated-writer-live.json"):
        observed = worktree.read_marker(root, ref)
        if observed is not None and observed[0] is None:
            raise CheckError("core_admission_uncertain", "Unreadable live marker: " + ref)
        markers[ref] = (None if observed is None or worktree.stale_marker(root, state, observed[1])
                        else digest_bytes(observed[0]))
    closed_ids = [pointer(root, workflow, pointer(root, workflow, p)["boundary"])["dispatch_id"]
                  for p in k.get("boundary_history", [])]
    return {"outstanding_boundary": k.get("outstanding_boundary"), "expected_review": k.get("expected_review"),
            "claim": k.get("dispatch_claim"), "closed_dispatch_ids": closed_ids,
            "result_index": [row for row in state.get("metadata", {}).get("raw_context", {}).get("agent_outputs", [])
                             if isinstance(row, dict) and row.get("dispatch_id") == did],
            "records": records, "markers": markers,
            "workspace_digest": canonical_digest(capture_v2_baseline(root))}


def admission_certain(observation, did):
    return not (observation["outstanding_boundary"] or observation["expected_review"] or observation["claim"]
                or did in observation["closed_dispatch_ids"] or observation["result_index"]
                or observation["records"] or any(observation["markers"].values()))


def admission_refusal(root, state, request, *, excluded=()):
    from check_knowledge_targets import canonical_digest
    k = state["execution"]["project_knowledge"]
    workflow = state["workflow_id"]
    allowed_codes = admission_codes_for_stage(k, state["current_state"])
    if not allowed_codes:
        reject("Admission refusal requires a harness mutating stage or eligible default-v6 retry/pending refusal")
    # The caller cannot substitute another profile or in-memory state to
    # widen refusal authority. Bind the observation to the persisted bytes.
    state_ref=f".agents/orchestration/runtime/{workflow}.json"
    source_raw=evidence_bytes(root,state_ref)
    if strict_json(source_raw,state_ref,"core_admission_uncertain")!=state:
        raise CheckError("core_admission_uncertain","Admission state differs from persisted runtime; retain original authority")
    dispatch = pointer(root, workflow, request["dispatch"])
    did = dispatch["dispatch_id"]
    observation = admission_observation(root, state, did, excluded=excluded)
    if not admission_certain(observation, did):
        raise CheckError("core_admission_uncertain", "Execution uncertain; inspect and reconcile the current attempt or prepare the same work again")
    try:
        from knowledge_core import prepare
        prepare(root, state, request, admit=True)
    except CheckError as exc:
        if exc.code not in allowed_codes:
            raise
        code, message = exc.code, str(exc)
    else:
        reject("Admission refusal is not reproducible: prepare succeeds")
    if evidence_bytes(root,state_ref)!=source_raw:
        raise CheckError("core_admission_uncertain","Runtime state changed during admission observation")
    return {"contract": "knowledge-core-admission-refusal/v1", "workflow_id": workflow,
            "dispatch_id": did, "request": {"dispatch": request["dispatch"], "allowed_paths": request["allowed_paths"]},
            "dispatch": request["dispatch"], "state_sha256": digest_bytes(source_raw),
            "history_digest": canonical_digest(state["history"]), "intent": k.get("intent"),
            "boundary_history_tail": k.get("boundary_history", [])[-1:],
            "observation": observation, "observation_digest": canonical_digest(observation),
            "code": code, "message": message, "transition_authorized": False}


def verify_admission_refusal(root, state, ref, decision, *, decision_pointer=None):
    workflow = state["workflow_id"]
    saved = pointer(root, workflow, ref)
    exclusions = [ref] + ([decision_pointer] if decision_pointer is not None else [])
    observation_ref = saved.get("observation_pointer")
    if observation_ref:
        if pointer(root, workflow, observation_ref).get("observation") != saved["observation"]:
            reject("Admission refusal observation pointer differs")
        exclusions.append(observation_ref)
    actual = admission_refusal(root, state, saved["request"], excluded=exclusions)
    comparable = {key: value for key, value in saved.items() if key != "observation_pointer"}
    if comparable != actual:
        raise CheckError("core_admission_uncertain", "Admission observation mismatch; inspect and reconcile the current attempt or prepare the same work again")
    return saved
