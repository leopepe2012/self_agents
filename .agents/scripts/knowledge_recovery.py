"""Staged recovery and historical evidence checks; no runner attestation."""
from __future__ import annotations

import copy

from check_knowledge_targets import CheckError, changed_paths_v2, strict_v6_git_boundary, optional_regular_path, evidence_bytes, digest_bytes, strict_json, ignored_runtime_ref
from knowledge_bootstrap import _sync_dir
from knowledge_lifecycle import current_binding, inspect_lifecycle, lifecycle_ref
from knowledge_core import (pointer, closed, context, reconcile, same_reconciliation, MUTATION, REVIEW,
                            RESOLUTION, PASS, ROLES)
from check_knowledge_targets import canonical_digest, RECONCILE_CONTRACT
from knowledge_bootstrap import verify_default_policy
from workflow_definition import requires_default, TERMINAL, harness_profile, s_profile
import knowledge_worktree as worktree


def reject(message):
    raise CheckError("core_recovery_invalid", message)



STOP_FENCE_CONTRACT = "knowledge-core-stop-fence/v1"
STOP_CONFIRMATION_CONTRACT = "knowledge-core-outstanding-stop-confirmation/v1"


def stop_fence_ref(workflow):
    from check_knowledge_targets import valid_workflow_id
    valid_workflow_id(workflow)
    return (f".agents/orchestration/runtime/{workflow}-evidence/"
            f"core-stop-fence-{digest_bytes(workflow.encode('utf-8'))}.json")


def stop_fence_status(root,workflow):
    """A corrupt/foreign stop record must never become dispatch permission."""
    ref=stop_fence_ref(workflow)
    if optional_regular_path(root,ref) is None:
        return None
    ignored_runtime_ref(root,workflow,ref)
    raw=evidence_bytes(root,ref)
    value=strict_json(raw,ref,"core_stop_fence_invalid")
    if (not isinstance(value,dict) or value.get("contract")!=STOP_FENCE_CONTRACT
            or value.get("workflow_id")!=workflow
            or value.get("decision")!="retain_boundary_and_owner"
            or value.get("release_authorized") is not False
            or value.get("successor_authorized") is not False
            or not isinstance(value.get("confirmation"),dict)):
        reject("Corrupt durable stop fence; retain owner and inspect original evidence")
    return {"ref":ref,"sha256":digest_bytes(raw)}


def require_unfenced(root,workflow):
    # Presence alone refuses admission, including a damaged record.
    if optional_regular_path(root,stop_fence_ref(workflow)) is not None:
        raise CheckError("core_stop_fenced","Durable stop fence blocks new dispatch; reconcile original boundary or retain")


def record_stop_fence(root,state,request,*,expected):
    """Record explicit user-stop intent under state lock without changing W03 preimage.

    This is an orchestrator-recorded user statement, not independently
    authenticated origin or proof of native cessation or release.
    """
    from knowledge_request_validation import validate_request
    from knowledge_provenance import check_live,store
    from knowledge_core import require_claim
    from runtime_state_publication import read_expected_state
    validate_request("request-stop",request)
    k,intent,workflow=context(root,state)
    state_ref=f".agents/orchestration/runtime/{workflow}.json"
    read_expected_state(root,state_ref,expected)
    active=k.get("outstanding_boundary") or k.get("expected_review")
    if (not active or active!=request["boundary"]
            or (k.get("outstanding_boundary") and k.get("expected_review"))
            or state.get("status")!="running"):
        reject("Stop requires the exact outstanding live boundary")
    boundary=pointer(root,workflow,active)
    if (boundary.get("workflow_id")!=workflow or boundary.get("state")!=state["current_state"]
            or boundary.get("intent_digest")!=k["intent"]["sha256"]
            or boundary.get("role")!=state["active_agent"]):
        reject("Stop boundary differs from current state, role or intent")
    worktree.verify_identity(root,state)
    closed(root,workflow,k)
    provenance,owner=check_live(root,state,intent)
    binding=current_binding(root,workflow)
    if (owner is None or binding is None or binding.get("session_sha256")!=owner
            or boundary.get("native_owner")!=owner
            or boundary.get("intent_provenance")!=provenance
            or (k.get("recovery_authority") and boundary.get("owner_epoch")!=len(k.get("owner_transfers",[])))):
        reject("Stop requires verified bound owner, epoch and approved intent")
    claim=k.get("dispatch_claim")
    if claim is not None:
        require_claim(root,workflow,k,active,boundary)
    confirmation=pointer(root,workflow,request["confirmation"])
    required={"contract":STOP_CONFIRMATION_CONTRACT,"workflow_id":workflow,
              "decision":"cancel","from_state":state["current_state"],
              "state_sha256":expected,"history_digest":canonical_digest(state["history"]),
              "intent":k["intent"],"boundary":active,"claim":claim,
              "native_owner":owner,"owner_epoch":boundary.get("owner_epoch")}
    if (not isinstance(confirmation,dict) or set(confirmation)!=set(required)|{"user_message"}
            or any(confirmation.get(key)!=value for key,value in required.items())
            or not isinstance(confirmation.get("user_message"),str)
            or not confirmation["user_message"].strip()):
        reject("Stop confirmation requires exact recorded user cancellation and owner")
    # Acknowledgment is keyed by the original immutable request identity,
    # not a fresh observation of a child which can progress independently.
    # Live owner, boundary, confirmation and state preconditions above still
    # apply. Never update or repin the first observation.
    previous=stop_fence_status(root,workflow)
    if previous is not None:
        identity={"contract":STOP_FENCE_CONTRACT,"workflow_id":workflow,
                  "source_state_sha256":expected,"history_digest":required["history_digest"],
                  "intent":k["intent"],"boundary":active,"claim":claim,"native_owner":owner,
                  "owner_epoch":boundary.get("owner_epoch"),"confirmation":request["confirmation"],
                  "decision":"retain_boundary_and_owner","release_authorized":False,
                  "successor_authorized":False,"execution_cessation_verified":False}
        original=pointer(root,workflow,previous)
        if any(key not in original or original[key]!=value for key,value in identity.items()):
            reject("Conflicting immutable stop fence; retain original decision")
        read_expected_state(root,state_ref,expected)
        if stop_fence_status(root,workflow)!=previous:
            reject("Stop fence changed before replay acknowledgment")
        return {"outcome":"already_fenced","stop_fence":previous,"state_sha256":expected,
                "state_mutated":False,"retry_safe":False,"transition_authorized":False,
                "release_authorized":False,"successor_authorized":False}
    observed=recovery_status(root,state)
    if observed.get("boundary")!=active or observed.get("claim")!=claim:
        reject("Native observation differs from original outstanding boundary")
    value={"contract":STOP_FENCE_CONTRACT,"workflow_id":workflow,
           "source_state_sha256":expected,"history_digest":required["history_digest"],
           "intent":k["intent"],"boundary":active,"claim":claim,"native_owner":owner,
           "owner_epoch":boundary.get("owner_epoch"),"confirmation":request["confirmation"],
           "native_lifecycle":observed.get("native_lifecycle"),
           "observed_unreconciled_paths":observed.get("unreconciled_paths"),
           "delta_error":observed.get("delta_error"),
           "retained_markers":observed.get("retained_markers",[]),
           "partial_recovery":k.get("partial_recovery"),
           "decision":"retain_boundary_and_owner",
           "release_authorized":False,"successor_authorized":False,
           "execution_cessation_verified":False,
           "pending_obligations":["verify_cessation","reconcile_original_or_retain_mutation",
                                  "valid_terminal_disposition_before_release"]}
    saved=store(root,workflow,"stop-fence",value,identity=digest_bytes(workflow.encode("utf-8")))
    if saved["ref"]!=stop_fence_ref(workflow):
        reject("Stop fence stored outside canonical slot")
    read_expected_state(root,state_ref,expected)
    if stop_fence_status(root,workflow)!=saved:
        reject("Stop fence changed before publication acknowledgment")
    return {"outcome":"stop_fenced","stop_fence":saved,"state_sha256":expected,
            "state_mutated":False,"retry_safe":False,"transition_authorized":False,
            "release_authorized":False,"successor_authorized":False}


def no_start(root, state, request):
    """Accept an explicit cooperating dispatch-owner declaration, not inferred absence.

    The actual runner must independently establish that execution never started.
    This helper cannot prove that declaration or authenticate its author.
    """
    k, intent, workflow = context(root, state)
    closed(root, workflow, k)
    keys = [key for key in ("outstanding_boundary", "expected_review") if k.get(key)]
    if len(keys) != 1:
        reject("Expected exactly one outstanding boundary")
    key = keys[0]
    active = k[key]
    boundary = pointer(root, workflow, active)
    if (boundary["contract"] != (MUTATION if key == "outstanding_boundary" else REVIEW)
            or boundary["workflow_id"] != workflow
            or boundary["state"] != state["current_state"]
            or boundary["role"] != state.get("active_agent")
            or boundary["intent_digest"] != k["intent"]["sha256"]):
        reject("Original boundary state or intent changed")
    from workflow_definition import b2_profile
    from knowledge_delivery_revision import current_revision
    if b2_profile(k) and current_revision(root,state,active,boundary):
        reject("Sealed tester report contradicts no-start")
    claim=k.get("dispatch_claim")
    chain=inspect_lifecycle(root,workflow,active,boundary,claim,
                            owner=boundary.get("native_owner"))
    if claim:
        from knowledge_core import require_claim
        require_claim(root,workflow,k,active,boundary)
        if chain["status"]!="vetoed":
            reject("Claimed execution is uncertain; exact native pre-start veto required")
        diagnostic={"contract":"knowledge-core-no-start/v1","workflow_id":workflow,
                    "boundary":active,"dispatch_id":boundary["dispatch_id"],"outcome":"not_started",
                    "source":"native-pre-start-veto","reason":pointer(root,workflow,chain["veto"])["reason"],
                    "native_lifecycle":chain}
        if "diagnostic" not in request:
            return {"diagnostic":diagnostic,"transition_authorized":False}
        if pointer(root,workflow,request["diagnostic"])!=diagnostic:
            reject("No-start diagnostic differs from native veto")
    else:
        if chain["status"]!="unclaimed":
            reject("Native lifecycle exists; cannot declare unclaimed no-start")
        diagnostic=pointer(root,workflow,request["diagnostic"])
    if not claim and (set(diagnostic) != {"contract", "workflow_id", "boundary", "dispatch_id", "outcome", "source", "reason"}
            or diagnostic["contract"] != "knowledge-core-no-start/v1"
            or diagnostic["workflow_id"] != workflow or diagnostic["boundary"] != active
            or diagnostic["dispatch_id"] != boundary["dispatch_id"]
            or diagnostic["outcome"] != "not_started"
            or diagnostic["source"] != "cooperating-dispatch-owner"
            or not isinstance(diagnostic["reason"], str) or not diagnostic["reason"].strip()):
        reject("Explicit exact no-start declaration required")
    outputs = state.get("metadata", {}).get("raw_context", {}).get("agent_outputs")
    if not isinstance(outputs, list) or any(isinstance(e, dict) and e.get("dispatch_id") == boundary["dispatch_id"] for e in outputs):
        reject("Ordinary return exists or result index is unavailable")
    from knowledge_core import trusted_controls
    controls=trusted_controls(root,intent)
    strict_v6_git_boundary(root,controls)
    if key == "outstanding_boundary":
        pointer(root, workflow, boundary["baseline"])
        if changed_paths_v2(root, boundary["baseline"]["ref"],controls=controls):
            reject("Workspace differs from original no-start baseline")
    else:
        if boundary["cycle"] != state["execution"]["review_cycle"] or not same_reconciliation(reconcile(root, workflow, k, intent, "review",state=state), pointer(root, workflow, boundary["readiness"])):
            reject("Reviewer readiness changed")
    resolution = {"contract": RESOLUTION, "workflow_id": workflow,
                  "dispatch_id": boundary["dispatch_id"], "boundary": active,
                  "outcome": "not_started", "diagnostic": request["diagnostic"],
                  "receipt": None, "return": None, "acceptance": None}
    if claim:
        resolution.update(claim=claim,native_lifecycle=chain)
    if b2_profile(k):
        from knowledge_return_rejection import RESOLUTION_V2
        resolution.update(contract=RESOLUTION_V2,return_disposition="not_delivered")
    return {"resolution": resolution, "transition_authorized": False}


def commit_no_start(root, state, request):
    proposal = no_start(root, state, request)
    k, _, workflow = context(root, state)
    if pointer(root, workflow, request["resolution"]) != proposal["resolution"]:
        reject("No-start resolution does not match current evidence")
    updated = copy.deepcopy(k)
    updated.setdefault("boundary_history", []).append(request["resolution"])
    updated["outstanding_boundary"] = updated["expected_review"] = None
    updated["review"] = updated["completion"] = None
    updated.pop("dispatch_claim",None)
    closed(root, workflow, updated)
    return {"outcome": "resolved", "project_knowledge": updated, "ordinary_success": False}


def indexed_return_status(root, state, active, boundary):
    """Read-only route selection; never index, retain, delete or accept a return."""
    from workflow_definition import b2_profile
    rows=state.get("metadata",{}).get("raw_context",{}).get("agent_outputs",[])
    def held(detail):
        return {"action":"hold_or_quarantine_successor","reason":detail,
                "retry_safe":False,"transition_authorized":False}
    if not isinstance(rows,list):
        return held("Ordinary result index is unreadable")
    matches=[row for row in rows if isinstance(row,dict) and row.get("dispatch_id")==boundary["dispatch_id"]]
    if not matches:
        return None
    if len(matches)!=1:
        return held("Ambiguous indexed ordinary return")
    row=matches[0]
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    try:
        dispatch=pointer(root,workflow,boundary["dispatch"])
        if any(row.get(field)!=dispatch.get(field) for field in ("result_contract","agent","variant","dispatch_id")):
            return held("Indexed return identity differs from active dispatch")
        if b2_profile(k):
            from knowledge_result_lineage import verified_record, selected_candidate
            ref=row.get("candidate")
            record=verified_record(root,workflow,boundary,ref)
            request={key:record[key] for key in ("return","acceptance","ordinary_evidence")}
            if record["boundary"]!=active or selected_candidate(root,state,boundary,request)!=ref:
                return held("Indexed candidate differs from active boundary")
            return {"action":"reconcile_indexed_return","candidate":ref,"request":request,
                    "operation":"finalize-return","boundary":active,
                    "completed_review_requires_original_review_report":boundary["role"]=="code_reviewer",
                    "retry_safe":False,"transition_authorized":False}
        # Legacy index stores aliases, not authoritative original digests.
        # Do not repin them or fabricate the missing ordinary checker input.
        result={"action":"reconcile_indexed_return","result_ref":row["result_ref"],
                "acceptance_ref":row["acceptance_ref"],"requires_original_evidence":True,
                "retry_safe":False,"transition_authorized":False}
        from knowledge_finalization import supports_finalization, supports_review
        if supports_finalization(boundary):
            result.update(operation="finalize-return",
                          required_original_pointers=["return","acceptance","ordinary_evidence"],
                          boundary=active,if_original_evidence_unavailable="hold_or_quarantine_successor")
            if supports_review(boundary):
                result["completed_review_requires_original_review_report"]=True
            if harness_profile(k):
                result["required_original_pointers"].append("context_observation")
        return result
    except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        return held(str(exc))


def recovery_status(root,state):
    """Read-only classification. Never change ownership or authorize a transition."""
    k=state.get("execution",{}).get("project_knowledge",{})
    if k.get("plan_control_window"):
        from knowledge_activation import candidate
        from knowledge_plan_controls import recovery_observation,verify_observed,verify_prewrite
        k,workflow=candidate(root,state)
        obs=recovery_observation(root,state)
        window=pointer(root,workflow,obs["window"])
        status=verify_observed(root,workflow,obs["window"],window,obs["native_lifecycle"])
        ready=False
        issue=None
        if status=="unknown":
            try:
                ready=verify_prewrite(root,state,window)
            except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
                issue=str(exc)
        return {"outcome":"recovery_status","workflow_id":workflow,"status":"planner_"+status,
                "planner_admission_ready":ready,"planner_admission_issue":issue,
                "planner_observation":obs,"external_recovery_available":bool(k.get("recovery_authority")),
                "recovery_guidance":"Retain window; reconcile native parent markers and restore pre-write workspace/index. Unknown execution requires signed independent cessation. Completed execution requires registration.",
                "transition_authorized":False}
    k,_,workflow=context(root,state)
    active=k.get("outstanding_boundary") or k.get("expected_review")
    result={"outcome":"recovery_status","workflow_id":workflow,"transition_authorized":False}
    result["stop_fence"]=stop_fence_status(root,workflow)
    from knowledge_owner_recovery import owner_status, LOCAL
    ownership=owner_status(root,state)
    result["owner_recovery"]=ownership
    guidance=("Resume exact original/effective session; use the enrolled operator console only after explicit cooperative cessation confirmation."
              if ownership["mode"]==LOCAL else
              "Resume exact original/effective session or use existing independently signed retirement."
              if ownership["mode"]=="signed" else
              "Resume exact original session; unenrolled loss requires quarantine-and-successor if original session cannot resume. Never retrofit enrollment.")
    result["external_recovery_available"]=ownership["external_recovery_available"] or ownership["local_recovery_available"]
    from workflow_definition import b3_profile
    if b3_profile(k):
        from knowledge_retry_policy import verified_state_view
        result["retry_accounting"]=verified_state_view(root,state)
        result["retry_classification"]={"infrastructure_exemption_available":bool(k.get("recovery_authority")),
                                        "infrastructure_source":"independent_signed_observer",
                                        "unknown_failure":"execution_charge",
                                        "verified_native_veto":"no_start",
                                        "partial_mutation":"reconcile_first"}
        from workflow_definition import s_profile
        if s_profile(k):
            # Verified nonexecution releases E only; the dispatch (D) and the
            # original purpose stay charged, and an unverified absence is never
            # an exemption. Stops are the fold's full current blocker set.
            result["retry_classification"].update(
                verified_nonexecution_releases="execution_only",
                unverified_absence="reconcile_actual_return",
                open_stops=result["retry_accounting"]["correction"]["stop_reasons"])
    if not active:
        result.update(status="no_outstanding_boundary")
        from knowledge_finalization import committed_status
        finalized=committed_status(root,state)
        if finalized is not None:
            result["finalization"]=finalized
        binding=current_binding(root,workflow)
        if binding:
            result["binding_owner"]=binding["session_sha256"]
        result["recovery_guidance"]=guidance+" Do not directly rebind a live workflow."
        # Read-only diagnostic for the bounded partial logical frontier; a
        # report or refusal must never change existing recovery authorization.
        if state.get("current_state")=="IMPLEMENTATION" and "contract_profile" not in k:
            from knowledge_execution_units import current_projection,partial_unit_frontier
            plan=current_projection(root,state)
            if plan.get("unit_staging_candidate"):
                try:
                    result["partial_unit_revision_frontier"]=partial_unit_frontier(root,state)
                except CheckError as exc:
                    result["partial_unit_revision_issue"]={"code":exc.code,"detail":str(exc)}
        return result
    b=pointer(root,workflow,active)
    chain=inspect_lifecycle(root,workflow,active,b,k.get("dispatch_claim"),owner=b.get("native_owner"))
    result.update(status=chain["status"],boundary=active,claim=k.get("dispatch_claim"),native_lifecycle=chain)
    from knowledge_finalization import prepared_status
    prepared=prepared_status(root,state,active)
    if prepared is not None:
        result["finalization"]=prepared
    indexed=indexed_return_status(root,state,active,b)
    if indexed is not None:
        result["indexed_return_recovery"]=indexed
        indexed["hold_operation"]="record-indexed-hold"
    if indexed is not None or prepared is not None:
        from knowledge_indexed_hold import read_hold
        hold=read_hold(root,state,active)
        if hold is not None:
            result["indexed_hold"]=hold
        if prepared is not None:
            prepared["hold_operation"]="record-finalization-hold"
    from knowledge_delivery_revision import current_revision
    revision=current_revision(root,state,active,b)
    if revision:
        result["delivery_revision"]=revision
        result["delivery_recovery_guidance"]="Prefer exact ordinary return resolution or rejection; if no return exists, retain seal in interrupted recovery after verified cessation and baseline restoration."
    if chain["status"] in ("unknown","admitted","started"):
        result["recovery_guidance"]=guidance+" Without positive cessation evidence, quarantine and retain ownership."
    if ownership["owner_epoch"] is not None and (b.get("owner_epoch")!=ownership["owner_epoch"]
            or b.get("native_owner")!=ownership["binding_owner"]):
        reject("Outstanding boundary differs from verified owner epoch")
    folder=f".agents/orchestration/runtime/{workflow}-evidence/"
    result["retained_markers"]=[]
    for name in ("core-parent-live.json","core-delegated-writer-live.json"):
        ref=folder+name
        if optional_regular_path(root,ref) is not None:
            result["retained_markers"].append({"ref":ref,"sha256":digest_bytes(evidence_bytes(root,ref))})
    if b["contract"]==MUTATION:
        pointer(root,workflow,b["baseline"])
        try:
            from knowledge_core import controls_for_state
            controls=controls_for_state(root,state)
            strict_v6_git_boundary(root,controls)
            result["unreconciled_paths"]=sorted(changed_paths_v2(root,b["baseline"]["ref"],controls=controls))
        except (CheckError,OSError) as exc:
            result["unreconciled_paths"]=None
            result["delta_error"]=str(exc)
        result["partial_recovery"]=k.get("partial_recovery")
    from workflow_definition import s_profile
    if s_profile(k) and "execution_unit_id" in b:
        records=closed(root,workflow,k)
        observation=None
        issue=None
        if k.get("intent"):
            # Debt reopened after a clean preflight is only visible in the current result observation.
            from knowledge_staging_schedule import deferral_allowed,effective_schedule,failed_observation
            intent=pointer(root,workflow,k["intent"])
            try:
                # Same pending authority as settlement (ordinary success): a repair or unstaged unit may not leave debt.
                schedule,_=effective_schedule(root,state,intent)
                current=reconcile(root,workflow,k,intent,"result",boundary=b,
                                  pending=deferral_allowed(schedule,b),state=state,
                                  ordinary_success=True).get("pending") or []
                observation={"phase":"result","status":"pending" if current else "clean","pending":current,
                             "findings":[],"error":None}
            except CheckError as exc:
                issue={"code":exc.code,"detail":str(exc)}
                # Only a tagged observation (engine facts or a failed live S read, possibly with partial facts) is
                # assessed; an authority, evidence-admission or pointer failure stays an issue.
                observation=failed_observation(exc,"result")
        stop=post_writer_debt_stop(root,workflow,b,active,records,observation)
        if issue is not None:
            result["current_result_observation_issue"]=issue
        if stop is not None:
            result["post_writer_knowledge_debt"]=stop
        if isinstance(result.get("unreconciled_paths"),list) and k.get("plan_check"):
            from knowledge_execution_units import current_projection,editor_attribution
            try:
                attribution=editor_attribution(root,state,current_projection(root,state),records,
                                               b["execution_unit_id"],b["intent_digest"],result["unreconciled_paths"])
            except CheckError as exc:
                result["unit_editor_attribution_issue"]={"code":exc.code,"detail":str(exc)}
            else:
                if attribution is not None:
                    result["unit_editor_attribution"]=attribution
    result["stop_recovery_assessment"]=stop_recovery_assessment(result)
    return result


def post_writer_debt_stop(root,workflow,boundary,active,records,observation=None):
    """Read-only G-1 stop for an earlier S unit (or its POST repair) with knowledge debt after the accepted writer.

    `observation` is the live result observation, possibly a failed one with partial facts or only the original
    error (None when it failed for a non-observation reason, so only the retained preflight debt can be
    reported). The same
    assessment is refused at prepare, claim and settlement; recovery never blocks, grants or unlocks the
    accepted writer slot, and the existing owner recovery still reconciles the boundary.
    """
    if boundary.get("state")!="IMPLEMENTATION" or not boundary.get("preflight"):
        return None
    from knowledge_staging_schedule import post_writer_assessment
    preflight=pointer(root,workflow,boundary["preflight"])
    if not preflight.get("staging_schedule"):
        return None
    observation=observation or {"phase":"preflight","status":"clean","pending":[],"findings":[],"error":None}
    return post_writer_assessment(preflight["staging_schedule"],boundary,records,observation,
                                  boundary_ref=active,preflight_ref=boundary["preflight"],
                                  preflight_pending=preflight.get("pending") or [])


def stop_recovery_assessment(status):
    """Read-only stop routing for the exact outstanding frontier.

    A route is guidance, never cancellation/release authority. In particular,
    native terminal does not prove retained mutation disposition or permit a
    terminal transition while the claim/boundary is outstanding.
    """
    phase=status.get("status")
    if phase in ("unknown","admitted","started"):
        # Neither an index, prepared journal nor partial observation proves
        # native execution ceased. Never propose a settlement route first.
        route="retain_fence_until_verified_cessation"
    elif phase=="vetoed":
        route="reconcile_exact_native_veto"
    elif phase=="unclaimed":
        route="verify_explicit_no_start_and_unchanged_baseline"
    elif status.get("partial_recovery") is not None:
        route="reconcile_recorded_partial_mutation"
    elif status.get("indexed_return_recovery") is not None:
        route="reconcile_original_indexed_return_or_retain"
    elif status.get("finalization") is not None:
        route="replay_exact_finalization_or_retain"
    elif phase in ("completed","failed","aborted"):
        route="reconcile_terminal_return_or_interrupted_delta"
    else:
        route="retain_unknown_frontier"
    paths=status.get("unreconciled_paths")
    return {"route":route,"native_status":phase,
            "observed_delta_paths":paths if isinstance(paths,list) else None,
            "delta_observation_complete":isinstance(paths,list),
            "retained_markers":status.get("retained_markers",[]),
            "boundary":status.get("boundary"),"claim":status.get("claim"),
            "retry_safe":False,"transition_authorized":False,
            "release_authorized":False,"successor_authorized":False,
            **{key:status[key] for key in ("post_writer_knowledge_debt","unit_editor_attribution",
                                           "unit_editor_attribution_issue","current_result_observation_issue") if key in status}}


def retained_writer(root,state,request):
    """Only retire the exact reservation after durable worker terminal observation."""
    k,_,workflow=context(root,state)
    status=recovery_status(root,state)
    chain=status.get("native_lifecycle") or {}
    if chain.get("status") not in ("completed","failed","aborted"):
        reject("Writer recovery requires observed terminal parent")
    active=status["boundary"]
    b=pointer(root,workflow,active)
    from knowledge_core import require_claim
    claim=require_claim(root,workflow,k,active,b)
    ref=f".agents/orchestration/runtime/{workflow}-evidence/core-delegated-writer-live.json"
    ignored_runtime_ref(root,workflow,ref)
    raw=evidence_bytes(root,ref)
    marker={"ref":ref,"sha256":digest_bytes(raw)}
    writer=strict_json(raw,ref,"core_recovery_invalid")
    start=pointer(root,workflow,chain["started"])
    if (not isinstance(writer,dict) or writer.get("contract")!="knowledge-core-delegated-writer/v1"
            or writer.get("workflow_id")!=workflow or writer.get("claim")!=claim
            or writer.get("parent_id")!=start["child_id"] or b["role"]!="implementer"
            or not isinstance(writer.get("child_id"),str)
            or not writer["child_id"].startswith(start["child_id"]+".")
            or not isinstance(writer.get("parent_tool_call_id"),str) or not writer["parent_tool_call_id"]
            or not isinstance(writer.get("allowed_paths"),list)
            or not set(writer["allowed_paths"])<=set(b["allowed_paths"])):
        reject("Retained writer differs from actual parent/claim/scope")
    terminal_ref=f".agents/orchestration/runtime/{workflow}-evidence/core-writer-terminal-{marker['sha256']}.json"
    ignored_runtime_ref(root,workflow,terminal_ref)
    terminal_raw=evidence_bytes(root,terminal_ref)
    terminal={"ref":terminal_ref,"sha256":digest_bytes(terminal_raw)}
    value=pointer(root,workflow,terminal)
    if (value!={"contract":"knowledge-core-writer-terminal/v1","workflow_id":workflow,
               "marker":marker,"reservation":writer,"status":value.get("status")}
            or value["status"] not in ("completed","failed","aborted")):
        reject("Retained writer terminal differs from exact reservation")
    diagnostic={"contract":"knowledge-core-writer-recovery/v1","workflow_id":workflow,
                "boundary":active,"claim":claim,"marker":marker,"terminal":terminal,
                "native_lifecycle":chain}
    if "diagnostic" in request and pointer(root,workflow,request["diagnostic"])!=diagnostic:
        reject("Writer recovery diagnostic differs from actual evidence")
    return {"diagnostic":diagnostic,"transition_authorized":False}


def recover_writer(root,state,request):
    proposal=retained_writer(root,state,request)
    if "diagnostic" not in request:
        reject("Persist exact writer recovery diagnostic before cleanup")
    marker=proposal["diagnostic"]["marker"]
    evidence_bytes(root,marker["ref"],marker["sha256"])
    target=root/marker["ref"]
    target.unlink()
    _sync_dir(target.parent)
    return {"outcome":"writer_marker_recovered","diagnostic":request["diagnostic"],
            "transition_authorized":False}


def retained_parent(root,state,request):
    """Recover only a marker already superseded by matching durable terminal."""
    k,_,workflow=context(root,state)
    status=recovery_status(root,state)
    chain=status.get("native_lifecycle") or {}
    if chain.get("status") not in ("completed","failed","aborted"):
        reject("Parent marker recovery requires exact observed terminal")
    folder=f".agents/orchestration/runtime/{workflow}-evidence/"
    ref=folder+"core-parent-live.json"
    if optional_regular_path(root,folder+"core-delegated-writer-live.json") is not None:
        reject("Delegated writer still retained; cannot clear parent")
    ignored_runtime_ref(root,workflow,ref)
    raw=evidence_bytes(root,ref)
    marker=strict_json(raw,ref,"core_recovery_invalid")
    admission=pointer(root,workflow,chain["admission"])
    start=pointer(root,workflow,chain["started"])
    if (marker.get("contract")!="knowledge-core-parent/v1" or marker.get("workflow_id")!=workflow
            or marker.get("owner")!=admission["owner"] or marker.get("boundary")!=status["boundary"]
            or marker.get("claim")!=status["claim"] or marker.get("state")!=admission["state"]
            or marker.get("role")!=admission["role"] or marker.get("id")!=start["child_id"]
            or marker.get("call_id")!=admission["tool_call_id"] or marker.get("session_sha256")!=start["session_sha256"]):
        reject("Retained parent differs from observed invocation")
    diagnostic={"contract":"knowledge-core-parent-recovery/v1","workflow_id":workflow,
                "marker":{"ref":ref,"sha256":digest_bytes(raw)},"native_lifecycle":chain,
                "boundary":status["boundary"],"claim":status["claim"]}
    if "diagnostic" in request and pointer(root,workflow,request["diagnostic"])!=diagnostic:
        reject("Retained parent diagnostic differs from current evidence")
    return {"diagnostic":diagnostic,"transition_authorized":False}


def recover_parent(root,state,request):
    """Called only under the canonical state CAS lock, with durable diagnostic."""
    proposal=retained_parent(root,state,request)
    if "diagnostic" not in request:
        reject("Persist exact parent recovery diagnostic before cleanup")
    marker=proposal["diagnostic"]["marker"]
    evidence_bytes(root,marker["ref"],marker["sha256"])
    target=root/marker["ref"]
    target.unlink()
    _sync_dir(target.parent)
    return {"outcome":"parent_marker_recovered","diagnostic":request["diagnostic"],
            "transition_authorized":False}


def validate_partial(root,workflow,boundary,resolution,ref,*,historical=False):
    """Validate captured partial mutation against original baseline without Git replay."""
    value=pointer(root,workflow,ref,historical=historical)
    baseline=pointer(root,workflow,boundary["baseline"],historical=historical)
    observed=value.get("observed_snapshot")
    if (not isinstance(observed,dict) or set(observed)!={"contract","head","entries"}
            or observed["contract"]!=baseline["contract"] or observed["head"]!=baseline["head"]
            or not isinstance(observed["entries"],dict)):
        reject("Partial mutation snapshot differs from original baseline identity")
    before=baseline["entries"]
    after=observed["entries"]
    delta=sorted(path for path in set(before)|set(after)
                 if path not in before or path not in after or before[path]!=after[path])
    if (not delta or value!={"contract":"knowledge-core-partial-mutation/v1","workflow_id":workflow,
                 "boundary":resolution["boundary"],"claim":resolution["claim"],
                 "native_lifecycle":resolution["native_lifecycle"],"baseline":boundary["baseline"],
                 "observed_snapshot":observed,"changed_paths":delta}):
        reject("Partial mutation diagnostic differs from retained boundary or delta")
    return value


RETAINED_CANCEL_CONTRACT="knowledge-core-retained-cancellation/v1"


def retained_cancel_value(root,workflow,boundary,resolution,stop_ref,partial_ref,*,historical=False):
    """Exact immutable cancellation-only disposition, never a retry authorization."""
    fence=pointer(root,workflow,stop_ref,historical=historical)
    partial=validate_partial(root,workflow,boundary,resolution,partial_ref,historical=historical)
    intent_ref=fence.get("intent")
    if (fence.get("contract")!=STOP_FENCE_CONTRACT or fence.get("workflow_id")!=workflow
            or fence.get("decision")!="retain_boundary_and_owner"
            or fence.get("release_authorized") is not False or fence.get("successor_authorized") is not False
            or fence.get("boundary")!=resolution["boundary"] or fence.get("claim")!=resolution["claim"]
            or fence.get("native_owner")!=boundary.get("native_owner")
            or fence.get("owner_epoch")!=boundary.get("owner_epoch")
            or not isinstance(intent_ref,dict) or fence.get("confirmation") is None
            or fence.get("history_digest") is None):
        reject("Retained cancellation requires original bound explicit stop authority")
    intent=pointer(root,workflow,intent_ref,historical=historical)
    if (intent.get("workflow_id")!=workflow or intent_ref["sha256"]!=boundary["intent_digest"]
            or not isinstance(intent.get("planned_paths"),list)):
        reject("Retained cancellation knowledge intent differs from original boundary")
    if partial.get("native_lifecycle")!=resolution.get("native_lifecycle"):
        reject("Retained cancellation requires original verified native terminal")
    return {"contract":RETAINED_CANCEL_CONTRACT,"workflow_id":workflow,
            "boundary":resolution["boundary"],"claim":resolution["claim"],
            "native_lifecycle":resolution["native_lifecycle"],
            "stop_fence":stop_ref,"partial_recovery":partial_ref,
            "retained_source_paths":partial["changed_paths"],
            "knowledge_obligations":{"intent":intent_ref,
                 "planned_paths_unverified":sorted(intent["planned_paths"]),
                 "status":"unresolved_not_accepted",
                 "pending_obligations":["verify_remaining_knowledge_units",
                                        "review_retained_source_delta_before_new_work"]},
            "decision":"retain_for_cancellation","retry_safe":False,
            "transition_authorized":False,"successor_authorized":False}


def verify_retained_cancel(root,workflow,boundary,resolution,*,historical=False):
    ref=resolution.get("retained_disposition")
    if not ref or not resolution.get("partial_recovery") or resolution.get("outcome")!="interrupted":
        reject("Retained cancellation lacks interrupted partial lineage")
    disposition=pointer(root,workflow,ref,historical=historical)
    if disposition.get("contract")!=RETAINED_CANCEL_CONTRACT:
        reject("Retained cancellation disposition contract differs")
    expected=retained_cancel_value(root,workflow,boundary,resolution,
                                    disposition["stop_fence"],resolution["partial_recovery"],
                                    historical=historical)
    if disposition!=expected:
        reject("Retained cancellation disposition differs from original evidence")
    return disposition


def verify_retained_workspace(root,state):
    """Release cannot silently abandon a changed retained delta."""
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    # Existing terminal binding/occupant recovery also supports legacy
    # states with no core boundary history. Historical verification has
    # already checked them; do not require new resolution fields there.
    if not k.get("boundary_history"):
        return
    records=closed(root,workflow,k,historical=True)
    retained=[(b,e) for b,e in records if e.get("retained_disposition")]
    if not retained:
        return
    if state["current_state"]!="CANCELLED" or len(retained)!=1 or records[-1]!=retained[-1]:
        reject("Retained workspace is releasable only after final cancellation")
    boundary,resolution=retained[0]
    disposition=verify_retained_cancel(root,workflow,boundary,resolution,historical=True)
    from check_knowledge_targets import load_intent,capture_v2_baseline,changed_paths_v2
    from knowledge_core import trusted_controls
    intent=load_intent(root,k["intent"]["ref"],k["intent"]["sha256"],workflow)
    controls=trusted_controls(root,intent)
    actual=capture_v2_baseline(root,controls=controls,frontier=boundary["baseline"])
    partial=pointer(root,workflow,resolution["partial_recovery"],historical=True)
    if (actual!=partial["observed_snapshot"] or
            sorted(changed_paths_v2(root,boundary["baseline"]["ref"],controls=controls))!=
            disposition["retained_source_paths"]):
        reject("Retained workspace changed after cancellation disposition; keep binding")


def partial_mutation(root,state,request):
    """Record terminal mutation without ordinary return before operator restores the baseline."""
    k,_,workflow=context(root,state)
    closed(root,workflow,k)
    worktree.require_parent_idle(root,workflow)
    status=recovery_status(root,state)
    if status["status"] not in ("completed","failed","aborted") or not k.get("outstanding_boundary"):
        reject("Partial mutation recording requires terminal native mutation")
    active=k["outstanding_boundary"]
    b=pointer(root,workflow,active)
    from knowledge_core import require_claim
    claim=require_claim(root,workflow,k,active,b)
    if b["contract"]!=MUTATION or b["state"]!=state["current_state"] or b["role"]!=state["active_agent"]:
        reject("Partial mutation boundary differs from current stage")
    outputs=state.get("metadata",{}).get("raw_context",{}).get("agent_outputs")
    if not isinstance(outputs,list) or any(isinstance(e,dict) and e.get("dispatch_id")==b["dispatch_id"] for e in outputs):
        reject("Indexed ordinary return requires ordinary reconciliation")
    from knowledge_core import controls_for_state
    controls=controls_for_state(root,state)
    strict_v6_git_boundary(root,controls)
    from check_knowledge_targets import capture_v2_baseline
    observed=capture_v2_baseline(root,controls=controls,frontier=b["baseline"])
    before=pointer(root,workflow,b["baseline"])
    if observed["head"]!=before["head"]:
        reject("Partial mutation capture requires unchanged Git HEAD")
    changed=sorted(changed_paths_v2(root,b["baseline"]["ref"],controls=controls))
    delta=sorted(path for path in set(before["entries"])|set(observed["entries"])
                 if path not in before["entries"] or path not in observed["entries"]
                 or before["entries"][path]!=observed["entries"][path])
    if not changed or changed!=delta:
        reject("Partial mutation capture requires exact nonempty current delta")
    diagnostic={"contract":"knowledge-core-partial-mutation/v1","workflow_id":workflow,
                "boundary":active,"claim":claim,"native_lifecycle":status["native_lifecycle"],
                "baseline":b["baseline"],"observed_snapshot":observed,"changed_paths":changed}
    if "diagnostic" in request and pointer(root,workflow,request["diagnostic"])!=diagnostic:
        reject("Partial mutation diagnostic differs from actual capture")
    return {"diagnostic":diagnostic,"transition_authorized":False}


def commit_partial(root,state,request):
    partial_mutation(root,state,request)
    if "diagnostic" not in request:
        reject("Persist exact partial mutation diagnostic before recording")
    k,_,workflow=context(root,state)
    if k.get("partial_recovery") not in (None,request["diagnostic"]):
        reject("Existing partial mutation record cannot be replaced")
    updated=copy.deepcopy(k)
    updated["partial_recovery"]=request["diagnostic"]
    return {"outcome":"partial_mutation_recorded","project_knowledge":updated,
            "transition_authorized":False}


def interrupted(root,state,request):
    """Close an observed terminal dispatch without an indexed ordinary result.

    A missing terminal, indexed ordinary return, changed
    workspace or live delegation needs ordinary reconciliation/manual review.
    Never manufacture a return, receipt or no-start declaration.
    """
    k,intent,workflow=context(root,state)
    worktree.require_parent_idle(root,workflow)
    closed(root,workflow,k)
    status=recovery_status(root,state)
    active=status.get("boundary")
    if status["status"] not in ("completed","failed","aborted"):
        reject("Interrupted recovery requires observed native terminal; missing callbacks are not proof")
    b=pointer(root,workflow,active)
    from workflow_definition import b2_profile
    from knowledge_delivery_revision import current_revision
    revision=current_revision(root,state,active,b)
    if revision:
        reason=request.get("return_unavailable_reason")
        if not isinstance(reason,str) or not reason.strip():
            reject("Sealed delivery recovery requires explicit ordinary return unavailability")
    claim=k.get("dispatch_claim")
    from knowledge_core import require_claim
    require_claim(root,workflow,k,active,b)
    if b["state"]!=state["current_state"] or b["role"]!=state["active_agent"] or b["intent_digest"]!=k["intent"]["sha256"]:
        reject("Interrupted boundary differs from current stage/intent")
    outputs=state.get("metadata",{}).get("raw_context",{}).get("agent_outputs")
    if not isinstance(outputs,list) or any(isinstance(x,dict) and x.get("dispatch_id")==b["dispatch_id"] for x in outputs):
        reject("Indexed ordinary return requires ordinary reconciliation")
    from knowledge_core import trusted_controls
    controls=trusted_controls(root,intent)
    strict_v6_git_boundary(root,controls)
    delta=[]
    retained_ref=None
    if b["contract"]==MUTATION:
        pointer(root,workflow,b["baseline"])
        delta=sorted(changed_paths_v2(root,b["baseline"]["ref"],controls=controls))
        if delta:
            partial=k.get("partial_recovery")
            if not partial:
                reject("Interrupted mutation has unresolved workspace delta")
            current=partial_mutation(root,state,{})["diagnostic"]
            if pointer(root,workflow,partial)!=current:
                reject("Retained cancellation requires unchanged recorded partial snapshot")
            stop_ref=stop_fence_status(root,workflow)
            if stop_ref is None:
                reject("Retained mutation requires durable explicit cancellation fence")
            proposed=retained_cancel_value(root,workflow,b,
                {"boundary":active,"claim":claim,"native_lifecycle":status["native_lifecycle"]},
                stop_ref,partial)
            if "retained_disposition" not in request:
                return {"retained_disposition":proposed,"transition_authorized":False}
            retained_ref=request["retained_disposition"]
            if pointer(root,workflow,retained_ref)!=proposed:
                reject("Retained cancellation disposition differs from live partial delta")
        elif "retained_disposition" in request:
            reject("Retained disposition requires a nonempty original partial delta")
    elif b["contract"]==REVIEW:
        if b["cycle"]!=state["execution"]["review_cycle"] or not same_reconciliation(reconcile(root,workflow,k,intent,"review",state=state),pointer(root,workflow,b["readiness"])):
            reject("Interrupted reviewer readiness changed")
        # Existing advisor native failure requires its own recovery, do not
        # bypass or consume an unresolved checkpoint.
        if state["execution"].get("advisor_reconciliation",{}).get("mode") in ("checkpoint","enforce"):
            reject("Interrupted enrolled reviewer requires advisor recovery")
    else:
        reject("Unknown interrupted boundary type")
    diagnostic={"contract":"knowledge-core-interrupted/v1","workflow_id":workflow,
                "boundary":active,"dispatch_id":b["dispatch_id"],"outcome":"interrupted",
                "native_lifecycle":status["native_lifecycle"]}
    partial=k.get("partial_recovery")
    if partial:
        from check_knowledge_targets import baseline_matches
        if b["contract"]!=MUTATION or (not retained_ref and not baseline_matches(
                root,pointer(root,workflow,b["baseline"]),controls)):
            reject("Recorded partial mutation requires exact original baseline restoration")
        validate_partial(root,workflow,b,{"boundary":active,"claim":claim,
                         "native_lifecycle":status["native_lifecycle"]},partial)
        diagnostic["partial_recovery"]=partial
    if retained_ref:
        diagnostic["retained_disposition"]=retained_ref
    if revision:
        from check_knowledge_targets import baseline_matches
        if not baseline_matches(root,pointer(root,workflow,b["baseline"]),controls):
            reject("Sealed delivery recovery requires exact original baseline restoration")
        diagnostic.update(delivery_revision=revision,return_unavailable_reason=reason,
                          restored_baseline=b["baseline"])
    infrastructure=request.get("infrastructure_evidence")
    if "infrastructure_evidence" in request:
        from workflow_definition import b3_profile
        from knowledge_infrastructure_evidence import verify
        if not b3_profile(k) or not infrastructure or partial or revision:
            reject("Infrastructure exemption requires B3 and no partial mutation or delivery")
        candidate={"boundary":active,"claim":claim,"dispatch_id":b["dispatch_id"],
                   "outcome":"interrupted","return_disposition":"not_delivered",
                   "native_lifecycle":status["native_lifecycle"],"infrastructure_evidence":infrastructure}
        verify(root,workflow,k,b,candidate,live=True,controls=controls)
        diagnostic["infrastructure_evidence"]=infrastructure
    if "diagnostic" not in request:
        return {"diagnostic":diagnostic,"transition_authorized":False}
    if pointer(root,workflow,request["diagnostic"])!=diagnostic:
        reject("Interrupted diagnostic differs from actual native lifecycle")
    resolution={"contract":RESOLUTION,"workflow_id":workflow,"dispatch_id":b["dispatch_id"],
                "boundary":active,"outcome":"interrupted","diagnostic":request["diagnostic"],
                "receipt":None,"return":None,"acceptance":None,"claim":claim,
                "native_lifecycle":status["native_lifecycle"]}
    if partial:
        resolution["partial_recovery"]=partial
    if retained_ref:
        resolution["retained_disposition"]=retained_ref
    if infrastructure:
        resolution["infrastructure_evidence"]=infrastructure
    if b2_profile(k):
        from knowledge_return_rejection import RESOLUTION_V2
        resolution.update(contract=RESOLUTION_V2,return_disposition="not_delivered")
        if revision:
            resolution["delivery_revision"]=revision
    return {"diagnostic":diagnostic,"resolution":resolution,"transition_authorized":False}


def commit_interrupted(root,state,request):
    proposal=interrupted(root,state,request)
    k,_,workflow=context(root,state)
    if pointer(root,workflow,request["resolution"])!=proposal["resolution"]:
        reject("Interrupted resolution differs from current evidence")
    updated=copy.deepcopy(k)
    updated.setdefault("boundary_history",[]).append(request["resolution"])
    updated["outstanding_boundary"]=updated["expected_review"]=None
    updated["review"]=updated["completion"]=None
    updated.pop("dispatch_claim",None)
    updated.pop("partial_recovery",None)
    closed(root,workflow,updated)
    return {"outcome":"resolved","project_knowledge":updated,"ordinary_success":False}


def committed_owner(root, state, boundary):
    """Read a previously committed boundary without worktree lease authority."""
    k, _, workflow = context(root, state)
    if k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim"):
        reject("Outstanding boundary or claim remains unresolved")
    records = closed(root, workflow, k)
    if not records or records[-1][1]["boundary"] != boundary:
        reject("No matching latest committed resolution")
    return {"outcome":"lease_already_released","project_knowledge":copy.deepcopy(k)}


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
    from knowledge_core import logical_slot
    stage_state={**state,"history":history[:entry],"current_state":stage}
    from knowledge_execution_units import slot_arguments
    if logical_slot(stage_state,boundary["intent_digest"],**slot_arguments(boundary))!=boundary["slot_id"]:
        reject("Historical slot differs from ordinary stage entry")
    approval=boundary.get("approval_snapshot")
    if (not isinstance(approval,dict) or approval.get("knowledge_approval_ref")!=intent["approval_ref"]
            or approval.get("status") not in ("approved","granted")):
        reject("Historical dispatch lacks recorded approval identity")
    from knowledge_core import approved_scope
    if approved_scope({"approval":approval})!=set(intent["planned_paths"]):
        reject("Historical approval scope differs from intent")
    if boundary.get("artifact_allocation") is not None:
        from knowledge_core import dispatch_artifact_allocation
        if boundary["artifact_allocation"]!=dispatch_artifact_allocation(
                workflow,boundary["dispatch_id"],stage,role):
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
            from knowledge_staging_schedule import post_writer_assessment
            issue = pending_reservation_issue(schedule,readiness,boundary["dispatch_id"],stage,boundary=boundary)
            issue = issue or writer_scope_issue(schedule,readiness,boundary["dispatch_id"],stage,
                                                boundary["allowed_paths"],boundary=boundary)
            if not issue and pending and s_profile(k):
                # Retained facts only: the recorded preflight, never a live reassessment.
                stop = post_writer_assessment(schedule,boundary,prior_records,
                                              {"phase":"preflight","status":"pending","pending":readiness["pending"],
                                               "findings":[],"error":None})
                issue = stop and stop["diagnostic"]
            if issue:
                reject("Historical logical preflight violates approved authority: "+issue)
        elif pending:
            reject("Historical logical review has outstanding debt")
    from knowledge_return_rejection import is_rejected,verify
    if is_rejected(resolution):
        verify(root,workflow,boundary,resolution,historical=True)
    if resolution["outcome"] in ("not_started", "interrupted", "uncorrectable_return") or is_rejected(resolution):
        outputs=state.get("metadata",{}).get("raw_context",{}).get("agent_outputs",[])
        if not isinstance(outputs,list):
            reject("Historical recovery contradicts ordinary result index")
        matches = [e for e in outputs if isinstance(e,dict) and e.get("dispatch_id")==boundary["dispatch_id"]]
        indexed = None
        if resolution["outcome"] == "uncorrectable_return":
            from knowledge_return_correction import verify_uncorrectable_index
            indexed = verify_uncorrectable_index(root,workflow,boundary,read(resolution["diagnostic"]),historical=True)
        if matches != ([indexed] if indexed is not None else []):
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
                                         migration=logical_migration(plan),prior_records=prior_records,
                                         s=s_profile(k))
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
        from knowledge_execution_units import handover_checkpoint, verify_unit_edits
        handover_checkpoint(root,plan,boundary,receipt,changed,historical=True)
        verify_unit_edits(root,stage_state,boundary,receipt,changed,prior_records,historical=True)
        if not set(receipt.get("changed_paths",[]))<=set(intent["planned_paths"]):
            reject("Historical aggregate mutation exceeds intent")
    elif resolution.get("receipt") is not None and resolution["receipt"]!=boundary["readiness"]:
        reject("Historical review receipt differs from readiness")
    if resolution.get("review_report"):
        from knowledge_stage_evidence import verify_review_report
        snapshot=next(p["snapshot"] for p in resolution["artifact_snapshots"] if p["original"]==resolution["review_report"])
        verify_review_report(read(snapshot,json=False),payload["result"])
    if (boundary["contract"]==MUTATION and boundary.get("tester_plan") and resolution["outcome"]=="accepted"
            and (not receipt.get("tester_delivery") or receipt.get("tester_plan")!=boundary["tester_plan"] or not receipt.get("stage_dependencies"))):
        reject("Historical accepted tester lacks exact plan, delivery or dependencies")
    if boundary["contract"]==MUTATION and receipt.get("tester_delivery"):
        snapshots={p["original"]["ref"]:p["snapshot"] for p in resolution["artifact_snapshots"]}
        raw_report=read(snapshots[receipt["tester_delivery"]["ref"]],json=False)
        if stage=="TESTING":
            data=strict_json(raw_report,receipt["tester_delivery"]["ref"],"core_recovery_invalid")
            projected=payload["result"]["test_report"]
            from workflow_definition import flex_profile
            if flex_profile(k) and projected.get("cycle_token") != boundary.get("tester_cycle_token"):
                reject("Historical F tester return differs from allocated cycle")
            if data.get("status")!=projected["status"] or data.get("cycle_token")!=projected["cycle_token"]:
                reject("Historical final test report differs from accepted return")
        elif stage=="PRE_IMPLEMENT_TESTING":
            from knowledge_stage_evidence import pre_projection
            data=pre_projection(raw_report)
            projected=payload["result"]["pre_test_report"]
            from workflow_definition import flex_profile
            if flex_profile(k) and projected.get("cycle_token") != boundary.get("tester_cycle_token"):
                reject("Historical F PRE return differs from allocated cycle")
            if data.get("status")!=projected["status"] or data.get("cycle_token")!=projected["cycle_token"] or data.get("manifest_ref")!=projected["manifest_ref"]:
                reject("Historical PRE report differs from accepted return")


def historical(root, state):
    """Read retained core resolution graph without Git replay.

    This is a staged audit, not full terminal/runtime validation or certification.
    """
    if not requires_default(state) or state.get("current_state") not in TERMINAL:
        reject("Historical audit requires terminal v6 delivery candidate")
    if state.get("execution",{}).get("project_knowledge",{}).get("plan_control_window"):
        reject("Terminal history cannot contain an unresolved planner window")
    if state.get("status")!={"COMPLETED":"completed","DEFERRED":"deferred","CANCELLED":"cancelled"}[state["current_state"]]:
        reject("Historical terminal state/status differ")
    verify_default_policy(root, state)
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    if "native_guard" in k or "native_adoption_ref" in k:
        reject("Native history uses separate verification")
    if any(k.get(field) for field in ("outstanding_boundary", "expected_review", "dispatch_claim",
                                      "partial_recovery", "correction_boundary", "correction_claim")):
        reject("Terminal candidate retains unresolved boundary, claim or partial mutation")
    from knowledge_native import journal
    journal(root,state)
    records = closed(root, workflow, k, historical=True)
    from tester_stage import validate_abandonments
    validate_abandonments(root,state,records,historical=True)
    retained=[e for _,e in records if e.get("retained_disposition")]
    if retained and (state["current_state"]!="CANCELLED" or len(retained)!=1 or
                     records[-1][1]!=retained[0]):
        reject("Retained partial mutation requires final cancellation; never complete or defer")
    if k.get("recovery_authority") or k.get("owner_transfers"):
        from knowledge_owner_recovery import verify_historical_owner_epochs
        verify_historical_owner_epochs(root,state,records)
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
    from workflow_definition import b3_profile
    for boundary, resolution in records:
        digest=boundary["intent_digest"]
        if digest not in intents or rank[digest]<last_rank:
            reject("Historical dispatch references unknown or superseded intent")
        last_rank=rank[digest]
        prior=by_slot.setdefault(boundary["slot_id"],[])
        from knowledge_core import check_retry_predecessor, check_dispatch_schedule
        check_retry_predecessor(k, boundary, prior, historical=True)
        entry=boundary.get("entry_sequence")
        if type(entry) is not int or entry<last_entry:
            reject("Historical stage entry order differs")
        last_entry=entry
        from workflow_definition import flex_profile
        if b3_profile(k) or harness_profile(k) or flex_profile(k):
            from knowledge_core import logical_slot
            from knowledge_execution_units import slot_arguments
            # Unit boundaries derive their slot from the unit identity, like transition history.
            if (not 0<entry<=len(state["history"]) or
                    logical_slot({**state,"current_state":boundary["state"],
                                  "history":state["history"][:entry]},digest,
                                 **slot_arguments(boundary))!=boundary["slot_id"]):
                profile = "S" if s_profile(k) else "harness" if harness_profile(k) else "B3"
                reject("Historical " + profile + " allocation differs from derived logical slot")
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
        from knowledge_core import s_deferred_gate
        if (not review or not completion or not records or records[-1][0]["contract"] != REVIEW
                or not (records[-1][1]["outcome"] == "accepted" or s_deferred_gate(root, state, *records[-1], historical=True))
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


ADMISSION_CODES = frozenset(("slot_attempts_exhausted", "retry_predecessor_invalid", "retry_not_eligible",
    "earlier_after_writer_deadline", "schedule_order_violation", "writer_role_invalid",
    "scope_exceeds_approval", "pending_schedule_missing", "pending_writer_scope_incomplete", "worktree_identity_mismatch"))
ADMISSION_STAGES = frozenset(("PREPARE_CODEBASE", "PRE_IMPLEMENT_TESTING", "IMPLEMENTATION", "TESTING"))

def admission_codes_for_stage(k, stage):
    """Select refusal authority from the pinned profile, not caller evidence.

    W01a: the default unprofiled v6 implementation can prove the same
    pre-spawn retry refusal as the staged harness profile. This is a narrow
    stop-only route; it does not enable the profile or authorize another try.
    """
    from workflow_definition import core_contract_profile, harness_profile, flex_profile
    if stage not in ADMISSION_STAGES:
        return frozenset()
    if harness_profile(k):
        return ADMISSION_CODES
    if core_contract_profile(k) is None or flex_profile(k):
        if stage == "IMPLEMENTATION":
            return frozenset(("retry_predecessor_invalid", "slot_attempts_exhausted", "pending_writer_scope_incomplete"))
        if stage in ("PREPARE_CODEBASE","PRE_IMPLEMENT_TESTING","TESTING"):
            return frozenset(("pending_schedule_missing",))
    return frozenset()


def flex_idle_evidence(root, state, *, own_lock=None, guard=None):
    """An idle proof admits only exact closed authority, never absence of telemetry."""
    from check_knowledge_targets import ignored_runtime_ref, read_optional_bytes
    from knowledge_finalization import verify_committed, journal_ref, require_unprepared
    from knowledge_lifecycle import current_binding, inspect_lifecycle
    from runtime_state_publication import lock_path
    from workflow_definition import flex_profile
    k = state["execution"]["project_knowledge"]
    if not flex_profile(k):
        return
    workflow = state["workflow_id"]
    require_unfenced(root, workflow)
    require_unprepared(root, state, "F idle proof")
    binding = current_binding(root, workflow)
    if not binding:
        reject("F idle proof requires original durable binding")
    records = closed(root, workflow, k)
    known = {}
    claims = {}
    journals = {}
    boundaries = {}
    def remember(pin):
        if pin:
            known[pin["ref"]] = pin["sha256"]
    for boundary, resolution in records:
        pin = resolution["boundary"]
        boundaries[pin["ref"]] = pin["sha256"]
        claim = resolution.get("claim")
        if claim:
            claims[claim["sha256"]] = (boundary, resolution)
            remember(claim)
        chain = inspect_lifecycle(root, workflow, resolution["boundary"], boundary, claim,
                                  owner=boundary.get("native_owner"))
        if resolution.get("native_lifecycle") is not None and chain != resolution["native_lifecycle"]:
            reject("Closed native lifecycle differs during F idle proof")
        if chain["status"] not in ("unclaimed", "completed", "failed", "aborted", "vetoed"):
            reject("Unsettled historical native lifecycle")
        for name in ("admission", "started", "terminal", "veto"):
            remember(chain.get(name))
        if resolution.get("finalization_journal"):
            value = verify_committed(root, workflow, boundary, resolution)
            pin = resolution["finalization_journal"]
            if value.get("contract_profile") != k["contract_profile"] or pin["ref"] != journal_ref(workflow, resolution["boundary"]):
                reject("Historical journal differs from F profile")
            journals[pin["ref"]] = pin["sha256"]
    prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
    files = {}
    directory = root / prefix
    for path in directory.rglob("*"):
        info = path.lstat()
        if path.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            reject("Unsafe link in F authority evidence")
        if path.is_dir():
            continue
        ref = path.relative_to(root).as_posix()
        ignored_runtime_ref(root, workflow, ref)
        raw = evidence_bytes(root, ref)
        authority_name = path.name.startswith(("core-lifecycle-", "core-finalization-journal-", "core-writer-", "core-parent-", "core-delegated-", "core-claim-"))
        try:
            value = strict_json(raw, ref, "core_admission_uncertain")
        except CheckError:
            if authority_name:
                reject("Malformed F authority evidence")
            continue
        contract = value.get("contract", "") if isinstance(value, dict) else ""
        if not isinstance(contract, str):
            reject("Malformed authority contract")
        files[ref] = (raw, value, contract, authority_name)
    terminals = {}
    reservations = {}
    for ref, (raw, value, contract, authority_name) in files.items():
        sha = digest_bytes(raw)
        if "finalization-journal" in contract or "/core-finalization-journal-" in ref:
            if journals.get(ref) != sha:
                reject("Unlinked, duplicate or prepared finalization journal blocks F idle proof")
        elif (contract in ("knowledge-core-boundary/v1", "knowledge-core-review-boundary/v1")
              and any(name in value for name in ("preflight", "baseline", "readiness"))):
            # Prepare proposals have no embedded pins; even partial arm pins retain authority.
            if boundaries.get(ref) != sha:
                reject("Orphan or aliased armed boundary blocks F idle proof")
        elif contract == "knowledge-core-delegated-writer/v1":
            if set(value) != {"contract", "workflow_id", "parent_id", "child_id", "parent_tool_call_id", "claim", "allowed_paths"}:
                reject("Malformed writer reservation")
            expected_ref = prefix + "core-writer-" + digest_bytes(value["child_id"].encode()) + ".json"
            pair = claims.get(value.get("claim", {}).get("sha256"))
            if ref != expected_ref or value.get("workflow_id") != workflow or not pair or pair[1].get("claim") != value["claim"]:
                reject("Orphan delegated writer reservation")
            chain = pair[1].get("native_lifecycle") or {}
            start = pointer(root, workflow, chain["started"]) if chain.get("started") else None
            if (not start or start["child_id"] != value["parent_id"]
                    or not set(value["allowed_paths"]) <= set(pair[0].get("allowed_paths", []))):
                reject("Delegated reservation differs from closed parent")
            reservations[sha] = (ref, value)
        elif contract == "knowledge-core-writer-terminal/v1":
            marker = value.get("marker", {})
            if (ref != prefix + "core-writer-terminal-" + marker.get("sha256", "") + ".json"
                    or value.get("workflow_id") != workflow or value.get("status") not in ("completed", "failed", "aborted")
                    or set(value) != {"contract", "workflow_id", "marker", "reservation", "status"}):
                reject("Malformed delegated terminal")
            terminals[marker["sha256"]] = value
        elif contract.startswith("knowledge-core-native-") or contract == "knowledge-core-dispatch-claim/v1":
            if known.get(ref) != sha:
                reject("Orphan or aliased native/claim authority blocks F idle proof")
        elif (authority_name or contract in ("knowledge-core-parent/v1", "knowledge-core-claim-rejection/v1",
                                             "knowledge-core-lifecycle-rejection/v1", "knowledge-core-partial/v1")):
            reject("Unresolved F execution evidence")
    if set(reservations) != set(terminals):
        reject("Unterminated reservation or unmatched writer terminal")
    for sha, (ref, reservation) in reservations.items():
        terminal = terminals[sha]
        if terminal["marker"] != {"ref": ref, "sha256": sha} or terminal["reservation"] != reservation:
            reject("Writer terminal does not match exact reservation")
    lock_ref = lock_path(root / f".agents/orchestration/runtime/{workflow}.json").relative_to(root).as_posix()
    raw = read_optional_bytes(root, lock_ref)
    if raw is not None:
        value = strict_json(raw, lock_ref, "core_admission_uncertain")
        if (own_lock is None or raw != own_lock or value.get("guard_token") != guard
                or value.get("operation") not in ("tester-stage", "transition-publish")
                or value.get("state_name") != workflow + ".json"
                or value.get("expected_state_sha256") != digest_bytes(evidence_bytes(root, f".agents/orchestration/runtime/{workflow}.json"))):
            reject("Retained publication lock blocks F idle proof")


def admission_observation(root, state, did, *, excluded=(), own_lock=None, guard=None):
    """Observe uncertainty before reproducing an error; an error is not no-start proof."""
    from check_knowledge_targets import canonical_digest, capture_v2_baseline, read_optional_bytes
    from knowledge_worktree import occupant_pointer
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
    excluded = {(p["ref"], p["sha256"]) for p in excluded}
    files = {}
    for path in (root / prefix).rglob("*"):
        if path.is_symlink():
            raise CheckError("core_admission_uncertain", "Symlink evidence is uncertain; retain bytes for partial or quarantine-successor recovery")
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
            "knowledge-core-publication-rejection/v1", "knowledge-core-partial/v1",
            "knowledge-core-interrupted/v1", "knowledge-core-admission-refusal/v1"))
        if ((uncertain and bound(value, {ref})) or (value is None and (did in ref or did.encode() in raw))):
            records.append(pin)
    markers = {}
    for ref in (prefix + "core-parent-live.json", prefix + "core-delegated-writer-live.json",
                f".agents/orchestration/runtime/{workflow}-bootstrap.lock"):
        raw = read_optional_bytes(root, ref)
        markers[ref] = None if raw is None else digest_bytes(raw)
    lock_ref = f".agents/orchestration/runtime/{workflow}-core-update.lock"
    raw_lock = read_optional_bytes(root, lock_ref)
    if raw_lock is not None and own_lock is not None and raw_lock == own_lock:
        lock = strict_json(raw_lock, lock_ref, "core_admission_uncertain")
        if (lock.get("operation") == "transition-publish" and isinstance(guard, str)
                and lock.get("guard_token") == guard
                and lock.get("state_name") == workflow + ".json"
                and lock.get("expected_state_sha256") == digest_bytes(evidence_bytes(root, f".agents/orchestration/runtime/{workflow}.json"))):
            raw_lock = None
    closed_ids = [pointer(root, workflow, pointer(root, workflow, p)["boundary"])["dispatch_id"]
                  for p in k.get("boundary_history", [])]
    identity = k.get("worktree_identity")
    identity_digest = None if identity is None else digest_bytes(evidence_bytes(root, identity["ref"]))
    return {"outstanding_boundary": k.get("outstanding_boundary"), "expected_review": k.get("expected_review"),
            "claim": k.get("dispatch_claim"), "closed_dispatch_ids": closed_ids,
            "result_index": [row for row in state.get("metadata", {}).get("raw_context", {}).get("agent_outputs", [])
                             if isinstance(row, dict) and row.get("dispatch_id") == did],
            "records": records, "markers": markers,
            "publication_lock": None if raw_lock is None else digest_bytes(raw_lock),
            "orphan_arm": [ref for ref in files if "orphan-arm" in ref],
            "identity_sha256": identity_digest, "occupant": occupant_pointer(root),
            "workspace_digest": canonical_digest(capture_v2_baseline(root))}


def admission_certain(observation, did):
    return not (observation["outstanding_boundary"] or observation["expected_review"] or observation["claim"]
                or did in observation["closed_dispatch_ids"] or observation["result_index"]
                or observation["records"] or any(observation["markers"].values())
                or observation["publication_lock"] or observation["orphan_arm"])


def admission_refusal(root, state, request, *, excluded=(), own_lock=None, guard=None):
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
    observation = admission_observation(root, state, did, excluded=excluded, own_lock=own_lock, guard=guard)
    if not admission_certain(observation, did):
        raise CheckError("core_admission_uncertain", "Execution uncertain; retain bytes and use no-start/interrupted/partial recovery")
    try:
        from knowledge_core import prepare
        prepare(root, state, request)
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


def verify_admission_refusal(root, state, ref, decision, *, own_lock=None, guard=None, decision_pointer=None):
    workflow = state["workflow_id"]
    saved = pointer(root, workflow, ref)
    exclusions = [ref] + ([decision_pointer] if decision_pointer is not None else [])
    observation_ref = saved.get("observation_pointer")
    if observation_ref:
        if pointer(root, workflow, observation_ref).get("observation") != saved["observation"]:
            reject("Admission refusal observation pointer differs")
        exclusions.append(observation_ref)
    actual = admission_refusal(root, state, saved["request"], excluded=exclusions, own_lock=own_lock, guard=guard)
    comparable = {key: value for key, value in saved.items() if key != "observation_pointer"}
    if comparable != actual:
        raise CheckError("core_admission_uncertain", "Admission observation mismatch; retain bytes and use no-start/interrupted/partial recovery")
    return saved
