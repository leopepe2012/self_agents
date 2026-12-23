"""Candidate ordinary publication: orchestrator owns semantic guard decisions.

State-model topology and mechanically verifiable core/ordinary evidence are
checked under one CAS lock. Natural-language business predicates remain the
orchestrator's responsibility; a declared decision is not authenticated approval.
"""
import copy
from datetime import datetime, timezone

from check_knowledge_targets import CheckError, digest_bytes, evidence_bytes, ignored_runtime_ref, strict_json
from knowledge_bootstrap import canonical_bytes, _temporary, _sync_dir
from knowledge_candidate_validation import candidate_errors
from knowledge_core import (context, closed, pointer, logical_slot, ROLES, PASS, complete, same_reconciliation,
                            require_progress, quarantine_scope, QUARANTINED, current_delivery)
from workflow_definition import (requires_default, TERMINAL, default_live_enabled, reject_retired_knowledge,
                                 state_model_name, state_model_states, state_model_edges)
from runtime_state_publication import (state_lock, replace_locked, read_expected_state,
                                       StateConflictError, observe_state_commit)
import knowledge_worktree as worktree


CORE = set(ROLES) | {"CODE_REVIEW"}


def reject(message):
    raise CheckError("candidate_transition_invalid", message)


def model(root, name):
    text = evidence_bytes(root, f".agents/orchestration/{name}/state-model.md").decode("utf-8-sig").replace("\r\n", "\n")
    states = state_model_states(text)
    edges = state_model_edges(text)
    if state_model_name(text) != name or not states or not edges:
        reject("Authoritative workflow topology unavailable")
    return states, edges


def validate(root, value, source_path, *, knowledge=True, quarantined=()):
    # Reuse the actual structural validator, not the test-only smoke harness.
    import validate_runtime_state as validator
    validator.configure_root(root)
    schema_path = validator.workflow_schema_path(value["workflow_name"])
    schema = validator.load_schema(schema_path)
    name, states, _ = validator.parse_state_model(root / ".agents/orchestration" / value["workflow_name"] / "state-model.md")
    if schema is None or name != value["workflow_name"]:
        reject("Workflow schema/model unavailable")
    validator.validate_value(value, schema, schema_path, "$")
    if knowledge:
        with quarantine_scope(quarantined):
            validator.validate_semantics(value, name, states, source_path, persisted=True, candidate_v6=True)
    else:
        # Schema, identity and definition policy only; the caller verifies its own knowledge evidence.
        validator._validate_semantics(value, name, states, source_path, persisted=True, model_only=True)
    # A quarantined payload is never verified: a candidate check that stops at it is not a failure.
    stopped = {f"$.execution.project_knowledge: {QUARANTINED}: {ref}" for ref in quarantined}
    errors = [item for item in validator.errors if not any(item.endswith(end) for end in stopped)]
    if errors:
        reject("; ".join(errors))


def current_return(root, state, event, *, advisor_route=False):
    k, _, workflow = context(root, state)
    records = closed(root, workflow, k)
    if not records:
        reject("Transition requires actual reconciled dispatch")
    boundary, resolution = records[-1]
    from knowledge_execution_units import slot_arguments
    if (boundary["slot_id"] != logical_slot(state, k["intent"]["sha256"], **slot_arguments(boundary))
            or boundary["state"] != state["current_state"]
            or boundary["intent_digest"] != k["intent"]["sha256"]
            or resolution["outcome"] in ("not_started","interrupted") or resolution.get("return_disposition")=="rejected"
            or not current_delivery(root, state, records)):
        reject("Latest resolution does not belong to current stage slot")
    from knowledge_result_lineage import committed_pointer, committed_payload
    payload, issues = committed_payload(root,workflow,boundary,resolution)
    report = pointer(root, workflow, committed_pointer(root,workflow,boundary,resolution,"acceptance"))
    matches_event = payload.get("proposed_event") == event or (
        advisor_route and state["current_state"] == "CODE_REVIEW" and event == "findings_found"
        and payload.get("proposed_event") == "review_accepted" and resolution["outcome"] == "accepted")
    if (issues or not matches_event or payload.get("dispatch_id") != boundary["dispatch_id"]
            or report["schema"]["outcome"] != "valid" or report["dispatch_boundary"]["outcome"] != "verified"
            or report["transition"]["in_allowed_events"] is not True):
        reject("Ordinary accepted return differs from proposed event")
    return boundary, resolution, payload


def delivered_report(root, state, payload):
    phase = state["current_state"]
    result = payload["result"]["pre_test_report" if phase == "PRE_IMPLEMENT_TESTING" else "test_report"]
    block = state["execution"].get("dispatch_return") or {}
    clock = state["execution"].get("stage_clock") or {}
    ref = block.get("delivered_report")
    if (block.get("last_verdict") != "delivered" or not clock.get("returned_at") or clock.get("state") != phase
            or block.get("cycle_token") != result["cycle_token"] or not ref or ref.get("ref") != result["report_ref"]):
        reject("Current tester stage has not closed with matching report evidence")
    raw = pointer(root, state["workflow_id"], ref, json=False)
    from knowledge_stage_evidence import validate_tester_delivery
    validate_tester_delivery(root,state,raw,result=result,event=payload["proposed_event"])
    return ref


def final_test(root, state):
    k, _, workflow = context(root, state)
    records = closed(root, workflow, k)
    mutations = [(b, e) for b,e in records if b["state"] != "CODE_REVIEW"]
    if not mutations or mutations[-1][0]["state"] != "TESTING":
        reject("Completion requires current successful final test before reviewer")
    test = mutations[-1][1]
    from knowledge_result_lineage import committed_payload
    payload, issues = committed_payload(root,workflow,mutations[-1][0],test)
    if test["outcome"] != "accepted" or issues or payload.get("proposed_event") != "tests_passed":
        reject("Completion requires actual final test pass")
    raw_event = payload["proposed_event"]
    report = state["execution"].get("dispatch_return", {}).get("delivered_report")
    if not report or report["ref"] != state["artifacts"].get("test_report"):
        reject("Completion requires the current delivered final report")
    test_receipt = pointer(root, workflow, test["receipt"])
    if test_receipt.get("tester_delivery") != report:
        reject("Final report is not the one pinned in accepted testing resolution")
    data = pointer(root, workflow, report)
    projected = payload["result"]["test_report"]
    expected_last = "passed" if raw_event == "tests_passed" else "blocked" if raw_event == "testing_blocked" else "failed"
    if (data.get("status") != projected["status"] or data.get("status") != "passed"
            or data.get("cycle_token") != projected["cycle_token"]
            or report["ref"] != projected["report_ref"] or state["testing"].get("last_result") != expected_last):
        reject("Final tester evidence does not support completion")
    # Existing normal testing guards remain authoritative for semantic validity
    # of individual executed/reused cases. Reject explicit failure contradictions.
    conclusion = data.get("conclusion") or {}
    if conclusion.get("result") != "passed" or conclusion.get("blocking_failures") or data.get("failures"):
        reject("Final test conclusion does not support completion")
    from knowledge_stage_evidence import artifact_pointer, verify_final_report
    plan_ref = artifact_pointer(root,state,"test_execution_plan")
    if test_receipt.get("tester_plan") != plan_ref:
        reject("Final execution plan differs from accepted testing resolution")
    verify_final_report(root,state,pointer(root,workflow,plan_ref),data,require_success=True)
    from knowledge_stage_evidence import dependent_evidence,validate_tester_delivery
    if "delivery_dependencies" in state["execution"]["dispatch_return"]:
        # Validation view only: the workflow is still in CODE_REVIEW.
        test_state={**state,"current_state":"TESTING"}
        dependencies=validate_tester_delivery(root,test_state,pointer(root,workflow,report,json=False),
                                              result=projected,event=raw_event)
    else:
        dependencies=dependent_evidence(root,state,payload,phase="TESTING")
    if test_receipt.get("stage_dependencies")!=dependencies:
        reject("Final test dependencies differ from accepted resolution")


def verify_advisor_after_review(root,state,*,allow_outstanding):
    # Reuse the existing read-only CLI: never collect, decide or synthesize
    # an acknowledgement here. The current CODE_REVIEW state is persisted.
    mode=(state["execution"].get("advisor_reconciliation") or {}).get("mode")
    if mode!="checkpoint":
        return
    import subprocess
    import json
    script=root/".agents/scripts/advisor-reconcile.mjs"
    try:
        result=subprocess.run(["node",str(script),"check","--root",str(root),"--workflow-id",state["workflow_id"]],
            cwd=root,capture_output=True,text=True,encoding="utf-8",timeout=20,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        report=json.loads(result.stdout)
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
        reject("Advisor checkpoint check unavailable: "+str(exc))
    allowed={"pass","needs_resolution"} if allow_outstanding else {"pass"}
    if (report.get("workflow_id")!=state["workflow_id"] or report.get("status") not in allowed
            or report.get("problems")!=[] or (report.get("status")=="pass" and result.returncode!=0)):
        reject("Current advisor checkpoint is not acknowledged or valid")
    return report


def advisor_routing(root,state,decision):
    """Require an explicit immutable routing decision matching a fresh check.
    Scope/classification of the actual concerns remains the ordinary guard's job.
    """
    report=verify_advisor_after_review(root,state,allow_outstanding=True)
    if not report or report.get("status")!="needs_resolution":
        reject("Advisor-only remediation requires current material concerns")
    ids=report.get("outstanding")
    if not isinstance(ids,list) or not ids or any(not isinstance(x,str) or not x for x in ids) or len(ids)!=len(set(ids)):
        reject("Invalid advisor concern identity")
    ref=decision.get("advisor_check")
    if not ref or ref not in decision["evidence"]:
        reject("Advisor routing requires immutable checkpoint evidence")
    pinned=pointer(root,state["workflow_id"],ref)
    if (pinned.get("workflow_id")!=state["workflow_id"] or pinned.get("status")!="needs_resolution"
            or pinned.get("problems")!=[] or pinned.get("outstanding")!=ids or pinned.get("mode")!=report.get("mode")):
        reject("Advisor routing evidence differs from current checkpoint")
    if decision.get("advisor_concern_ids")!=ids:
        reject("Advisor routing must account for all current material concerns")
    return report


def transition_edge(root,state,event,target):
    """Select exactly one edge from the authoritative model, never caller guard text."""
    states,edges=model(root,state["workflow_name"])
    matches=[edge for edge in edges if (edge[0],edge[1],edge[3])==(state["current_state"],event,target)]
    if len(matches)!=1:
        reject("Event/target not uniquely defined in authoritative state model")
    return states,matches[0][2]


def build_decision(root,state,event,target,fields):
    """Return a draft from explicit orchestrator evidence; no semantic decision or approval."""
    if not requires_default(state) or state["current_state"] in TERMINAL:
        reject("Decision draft requires a live staged v6 delivery workflow")
    _retired_refusal(state["execution"]["project_knowledge"])
    _,guard=transition_edge(root,state,event,target)
    allowed={"rationale","evidence","plan_check","approval_ref","advisor_check",
             "advisor_concern_ids","advisor_decision","recovery_resolution","admission_refusal","entry_sequence","cancel_confirmation","operational_blocker","failure_scope"}
    if not isinstance(fields,dict) or set(fields)-allowed:
        reject("Decision draft requires explicit ordinary fields, not identity or completion overrides")
    if "advisor_decision" in fields and (state["execution"].get("advisor_reconciliation") or {}).get("completion_profile")!="advisor-completion/v1":
        reject("Advisor completion decision requires fresh creation-pinned A enrollment")
    decision={**copy.deepcopy(fields),"contract":"orchestrator-transition-decision/v1",
              "workflow_id":state["workflow_id"],"from_state":state["current_state"],
              "event":event,"to_state":target,"guard":guard}
    from knowledge_transition_history import validate_decision
    validate_decision(decision,state["workflow_id"],decision,
                      strict=default_live_enabled(),new_write=True)
    for ref in decision["evidence"]:
        pointer(root,state["workflow_id"],ref,json=False)
    if "explicit_user" in guard:
        ref_key,status_key={"DESIGN_REVIEW":("design_approval_ref","status"),
                            "REMEDIATION_APPROVAL":("remediation_approval_ref","remediation_status")
                           }.get(state["current_state"],("knowledge_approval_ref","status"))
        approval=state["approval"]
        if (approval.get(status_key) not in ("approved","granted") or not decision.get("approval_ref")
                or decision["approval_ref"]!=approval.get(ref_key)):
            reject("Decision draft requires caller-supplied recorded approval identity")
        if state["current_state"] in ("PLAN_REVIEW","REMEDIATION_APPROVAL") and event=="approved":
            check=state["execution"]["project_knowledge"].get("plan_check")
            if not check or check not in decision["evidence"]:
                reject("Decision draft requires explicit bound plan-check evidence")
    return decision


def _retired_refusal(k):
    try:
        reject_retired_knowledge(k)
    except ValueError as exc:
        reject(str(exc))


def settled_frontier(root,state):
    """Shared idle-stop precondition; never settle, redispatch or release here."""
    from check_knowledge_targets import optional_regular_path
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    if any(k.get(key) for key in ("outstanding_boundary","expected_review","dispatch_claim","partial_recovery")):
        reject("Idle stop requires settled core work")
    worktree.require_parent_idle(root,workflow)
    if optional_regular_path(root,f".agents/orchestration/runtime/{workflow}-bootstrap.lock") is not None:
        reject("Idle stop requires no retained bootstrap lock")
    closed(root,workflow,k)
    return digest_bytes(evidence_bytes(root,f".agents/orchestration/runtime/{workflow}.json"))


def implementation_exit_aggregate(root,state):
    """Live mandatory-unit and logical debt gate for implementation exit."""
    from knowledge_execution_units import aggregate, current_projection, reuse_only_paths
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    plan=current_projection(root,state)
    proof=aggregate(root,state,plan,closed(root,workflow,k),k["intent"]["sha256"])
    if proof is not None and ("knowledge_writer_receipt" in proof or reuse_only_paths(plan)):
        from knowledge_core import reconcile
        current_k,intent,current_workflow=context(root,state)
        preflight=reconcile(root,current_workflow,current_k,intent,"preflight",state=state)
        if preflight.get("pending") != []:
            reject("Implementation exit has live outstanding logical knowledge debt")
    return proof


def proposal(root, state, request, *, audit=None):
    if audit is None:
        audit={}
    if not requires_default(state) or state["current_state"] in TERMINAL:
        reject("Only live staged v6 delivery can publish")
    k = state["execution"]["project_knowledge"]
    _retired_refusal(k)
    workflow = state["workflow_id"]
    from advisor_reconciliation_runtime import enrollment_errors
    advisor_issues = enrollment_errors(root, state)
    if advisor_issues:
        reject("; ".join(advisor_issues))
    if any(k.get(key) for key in ("outstanding_boundary", "expected_review", "dispatch_claim")):
        reject("Resolve outstanding core work before transition")
    worktree.require_parent_idle(root,workflow)
    source = state["current_state"]
    from knowledge_request_validation import validate_request
    validate_request("transition-publish",request)
    event, target = request["event"], request["target"]
    from knowledge_recovery import stop_fence_status
    if stop_fence_status(root,workflow) is not None and target not in ("BLOCKED","CANCELLED"):
        reject("Durable stop fence prohibits success, resume or further stage progression")
    if target not in ("BLOCKED","CANCELLED"):
        # Design §4.4: debt or a pending integrated return blocks every forward move, so a
        # direct or preflight proposal never approves what the publisher refuses.
        require_progress(root,state)
    if target == "BLOCKED" and (not isinstance(state["execution"].get("blocker"), dict)
            or state["execution"]["blocker"].get("resume_target") != source):
        reject("Record execution.blocker with ordinary-publish before BLOCKED publication")
    states,guard=transition_edge(root,state,event,target)
    decision = pointer(root, workflow, request["decision"])
    # A decision is the actual orchestrator's recorded ordinary evaluation,
    # never a result-checker pass or a generic guard_satisfied boolean.
    from knowledge_transition_history import validate_decision
    validate_decision(decision,workflow,
                      {"from_state":source,"event":event,"to_state":target,"guard":guard},
                      strict=default_live_enabled(),new_write=True)
    if "advisor_decision" in decision and (state["execution"].get("advisor_reconciliation") or {}).get("completion_profile")!="advisor-completion/v1":
        reject("Advisor completion decision cannot grant new legacy authority")
    for ref in decision["evidence"]:
        pointer(root, workflow, ref, json=False)
    if default_live_enabled() and target=="PLAN_REVIEW":
        # The user must see the exact reviewed declaration/scope, not a
        # prospective check produced after their approval.
        from knowledge_activation import plan_check
        reviewed=decision.get("plan_check")
        if not reviewed or reviewed not in decision["evidence"]:
            reject("Entering PLAN_REVIEW requires the successful preapproval plan check")
        receipt=pointer(root,workflow,reviewed)
        from knowledge_plan_contract import plan_request
        actual=plan_check(root,state,plan_request(receipt),retained_receipt=receipt)
        if (receipt!=actual or receipt.get("findings")!=[] or receipt.get("outcome") not in PASS
                or receipt.get("plan_ref")!=state["artifacts"].get("implementation_plan")):
            reject("Preapproval plan check differs from current reviewed plan")
        audit["review_plan_check"]=reviewed
    if default_live_enabled() and source=="PLAN_REVIEW" and event=="approved":
        last=state.get("history",[])[-1:]
        if not last or last[0].get("to_state")!="PLAN_REVIEW":
            reject("Approval requires an actual checked plan-review entry")
        # A successor rewind into review cites no checked plan: its basis went stale (§5.4).
        if not last[0].get("ordinary_decision"):
            reject("Approval after a successor rewind requires a freshly checked plan-review entry")
        original=pointer(root,workflow,last[0]["ordinary_decision"])
        if original.get("plan_check")!=k.get("plan_check") or not k.get("plan_check"):
            reject("Bound approval must use the exact plan check presented for review")
    if source in ("PLAN_REVIEW","REMEDIATION_APPROVAL") and event=="approved" and k.get("intent"):
        # A baseline first published in this phase is withdrawn without a rewind.
        from knowledge_activation import require_effective_baseline
        intent=pointer(root,workflow,k["intent"])
        require_effective_baseline(root,state,{"ref":intent["baseline_ref"],"sha256":intent["baseline_digest"]})
    if "explicit_user" in guard:
        approval = state["approval"]
        ref_key, status_key = {
            "DESIGN_REVIEW": ("design_approval_ref","status"),
            "PLAN_REVIEW": ("knowledge_approval_ref","status"),
            "REMEDIATION_APPROVAL": ("remediation_approval_ref","remediation_status"),
        }.get(source, ("knowledge_approval_ref","status"))
        if (approval.get(status_key) not in ("approved","granted")
                or not decision.get("approval_ref") or decision["approval_ref"] != approval.get(ref_key)):
            reject("Recorded stage-specific approval identity must match ordinary decision")
        if source in ("PLAN_REVIEW","REMEDIATION_APPROVAL") and event=="approved" and k.get("plan_check") not in decision["evidence"]:
            reject("Ordinary approval must reference the bound plan check")
    if source == "BLOCKED" and event.startswith("resume_"):
        blocker = state["execution"].get("blocker")
        if not isinstance(blocker, dict) or blocker.get("resume_target") != target:
            reject("Resume must match recorded blocker resume_target")
    if source == "TESTING" and event == "production_failure":
        expected_target = {"IMPLEMENTATION":"IMPLEMENTATION","REMEDIATION":"REMEDIATION",
                           "TEST_REMEDIATION":"REMEDIATION"}.get(state["testing"].get("source_state"))
        if target != expected_target:
            reject("Production failure route differs from testing source")
    if target in CORE:
        context(root, state)
    if source == "TESTING" and event == "production_failure":
        checked = pointer(root, workflow, k["plan_check"])
        if target == "IMPLEMENTATION" and checked.get("execution_unit_projection"):
            # Explicit units: only main's declared direct scope may reopen work (contract effective-work).
            if "failure_scope" not in decision:
                reject("Declare failure_scope: name the units the verified failure directly affects, or clarify first")
            from knowledge_transition_history import verify_failure_scope
            verify_failure_scope(root,state,len(state["history"]),decision,
                                 (k.get("boundary_history") or [None])[-1],k["intent"],checked)
        elif "failure_scope" in decision:
            reject("Failure scope requires explicit execution units; a default target already names its one work")
    if source=="PLAN_REVIEW" and event=="approved":
        from knowledge_stage_evidence import preparation_targets
        targets=preparation_targets(root,state)
        if bool(targets)!=(target=="PREPARE_CODEBASE"):
            reject("Approval route differs from current preparation declaration")
    pending_revision=k.get("direct_revision")
    if event=="plan_revision_ready" and target=="PRE_IMPLEMENT_TESTING":
        from knowledge_stage_evidence import preparation_targets
        if preparation_targets(root,state):
            reject("Direct revision cannot bypass required preparation")
        if pending_revision != {"decision":request["decision"],"intent":k["intent"],
                                "entry_sequence":len(state["history"])}:
            reject("Direct revision transition requires the exact decision used for rebind")
    elif pending_revision and target in CORE:
        reject("Pending direct revision cannot authorize another core entry")
    if source == "REMEDIATION_APPROVAL" and event == "approved":
        if target=="TESTING":
            from knowledge_core import reconcile
            current_k,intent,current_workflow=context(root,state)
            preflight=reconcile(root,current_workflow,current_k,intent,"preflight",state=state)
            if preflight.get("pending"):
                reject("Test-only remediation cannot bypass outstanding knowledge writer obligations")
        approval=state["approval"]
        if approval.get("remediation_status") not in ("approved", "granted"):
            reject("Recorded remediation approval required")
        if default_live_enabled() and (not approval.get("remediation_plan_check")
                or approval["remediation_plan_check"]!=k.get("plan_check")
                or approval.get("remediation_approval_ref")!=approval.get("knowledge_approval_ref")):
            reject("Remediation approval must use the exact presented plan check")
    # CANCELLED is refused by request validation: only the host `cancel` action reaches it.
    if decision.get("operational_blocker") is not None:
        from knowledge_transition_history import verify_operational_blocker
        source_sha=settled_frontier(root,state)
        verify_operational_blocker(root,workflow,decision,state["history"],k.get("intent"),
                                   k.get("boundary_history",[]),source_sha,state["execution"].get("blocker"))
        audit["operational_blocker"]=decision["operational_blocker"]
        audit["source_state_sha256"]=source_sha
        audit["operational_resolution_count"]=len(k.get("boundary_history",[]))
    elif source in CORE and decision.get("admission_refusal") is not None:
        from knowledge_artifact_history import verify_blocked_route
        from knowledge_recovery import verify_admission_refusal
        if decision.get("recovery_resolution") is not None or decision["admission_refusal"] not in decision["evidence"]:
            reject("Admission refusal cannot mix with recovery resolution and must be decision evidence")
        verify_blocked_route(source,event,target,state["execution"].get("blocker"))
        lock = audit.pop("publication_lock", None)
        held_guard = audit.pop("publication_guard", None)
        audit["admission_refusal"] = decision["admission_refusal"]
        refusal = verify_admission_refusal(root,state,decision["admission_refusal"],decision,
                                 own_lock=lock,guard=held_guard,decision_pointer=request["decision"])
        audit["source_state_sha256"] = refusal["state_sha256"]
    elif source in CORE:
        advisor_route=source=="CODE_REVIEW" and event=="findings_found" and "advisor_check" in decision
        if advisor_route:
            audit["advisor"]=advisor_routing(root,state,decision)
        recovery_ref=decision.get("recovery_resolution")
        if recovery_ref is not None:
            # A recovered attempt is not an ordinary agent return. Only the
            # existing stage-specific BLOCKED edge may consume this evidence.
            if target!="BLOCKED" or recovery_ref not in decision["evidence"] or not k.get("boundary_history") or recovery_ref!=k["boundary_history"][-1]:
                reject("Recovery decision requires latest resolved attempt and original BLOCKED edge")
            records=closed(root,workflow,k)
            b,resolution=records[-1]
            from knowledge_artifact_history import rejected_return,verify_blocked_route
            rejected=rejected_return(resolution)
            if rejected:
                verify_blocked_route(source,event,target,state["execution"].get("blocker"))
            from knowledge_execution_units import slot_arguments
            if ((not rejected and resolution["outcome"] not in ("not_started","interrupted")) or b["state"]!=source
                    or b["intent_digest"]!=k["intent"]["sha256"] or b["slot_id"]!=logical_slot(state,k["intent"]["sha256"],**slot_arguments(b))
                    or state["execution"].get("blocker",{}).get("resume_target")!=source):
                reject("Recovery BLOCKED decision differs from original logical slot or blocker")
            payload=None
        else:
            _, resolution, payload = current_return(root, state, event, advisor_route=advisor_route)
        audit["resolution"]=k["boundary_history"][-1]
        if source=="IMPLEMENTATION" and target=="TESTING":
            proof=implementation_exit_aggregate(root,state)
            if proof is not None:
                audit["execution_unit_aggregate"]=proof
        if source=="PREPARE_CODEBASE" and event=="codebase_prepared":
            from knowledge_stage_evidence import verify_preparation
            dependencies=verify_preparation(root,state,payload)
            receipt=pointer(root,workflow,resolution["receipt"])
            if receipt.get("stage_dependencies")!=dependencies:
                reject("Preparation dependencies changed since resolution")
        advisor_profile=(state["execution"].get("advisor_reconciliation") or {}).get("completion_profile")
        if source=="CODE_REVIEW" and event in ("review_accepted","findings_found") and not advisor_route:
            if not (advisor_profile=="advisor-completion/v1" and event=="review_accepted" and target=="COMPLETED"):
                audit["advisor"]=verify_advisor_after_review(root,state,allow_outstanding=event=="findings_found")
        if source=="CODE_REVIEW" and event=="blocked" and "completed_review_cycle" in resolution:
            audit["advisor"]=verify_advisor_after_review(root,state,allow_outstanding=True)
        if payload is not None and source in ("PRE_IMPLEMENT_TESTING","TESTING"):
            receipt=pointer(root,workflow,resolution["receipt"])
            if resolution["outcome"]=="accepted" or receipt.get("tester_delivery"):
                delivered=delivered_report(root,state,payload)
                from knowledge_stage_evidence import tester_plan,dependent_evidence,validate_tester_delivery
                if (resolution["outcome"]=="accepted"
                        and "delivery_dependencies" not in state["execution"]["dispatch_return"]):
                    dependencies=dependent_evidence(root,state,payload)
                else:
                    projection=payload["result"]["pre_test_report" if source=="PRE_IMPLEMENT_TESTING" else "test_report"]
                    dependencies=validate_tester_delivery(root,state,pointer(root,workflow,delivered,json=False),
                        result=projection,event=event)
                if (receipt.get("tester_delivery")!=delivered or receipt.get("tester_plan")!=tester_plan(root,state)
                        or receipt.get("stage_dependencies")!=dependencies):
                    reject("Tester evidence differs from accepted resolution")
        if target == "COMPLETED" and resolution["outcome"] != "accepted":
            reject("Failed resolution cannot authorize completion")
    elif decision.get("recovery_resolution") is not None:
        reject("Only an original core stage may consume recovery resolution")
    result = copy.deepcopy(state)
    if event=="plan_revision_ready" and target=="PRE_IMPLEMENT_TESTING":
        result["execution"]["project_knowledge"].pop("direct_revision",None)
    if target == "COMPLETED":
        settled_frontier(root,state)
        final_test(root,state)
        receipt = complete(root,state)
        if not same_reconciliation(receipt, pointer(root,workflow,request["completion"])) or receipt.get("outcome") not in PASS:
            reject("Current completion evidence differs or is not successful")
        result["execution"]["project_knowledge"]["completion"] = request["completion"]
        if (state["execution"].get("advisor_reconciliation") or {}).get("completion_profile")=="advisor-completion/v1":
            from advisor_reconciliation_runtime import prepare_completion
            projection, observed = prepare_completion(root,state,decision)
            result["execution"]["advisor_reconciliation"].update(projection)
            audit["advisor"] = observed["raw_verdict"]
            audit["advisor_completion"] = projection["terminal_assessment"]
            audit["advisor_assessment"] = observed
    elif "completion" in request:
        reject("Completion evidence applies only to terminal completion")
    agent, approval_required, terminal = states[target]
    result.update(previous_state=source,current_state=target,active_agent=agent,
                  status={"COMPLETED":"completed","CANCELLED":"cancelled","DEFERRED":"deferred","BLOCKED":"blocked"}.get(target,"running"))
    result["approval"]["required"] = approval_required
    if approval_required:
        if target=="REMEDIATION_APPROVAL":
            result["approval"]["remediation_status"]="pending"
            if default_live_enabled():
                result["approval"].pop("remediation_plan_check",None)
        else:
            result["approval"]["status"]="pending"
    if target == "PRE_IMPLEMENT_TESTING" and source != "BLOCKED":
        result["testing"]["pre_implementation"].update(status="not_started",source_state="implementation")
    if target=="BLOCKED":
        blocker=state["execution"].get("blocker")
        if not isinstance(blocker,dict) or not blocker.get("resume_target"):
            reject("Blocked transition requires recorded blocker and resume_target")
    if source == "BLOCKED" and event.startswith("resume_"):
        result["execution"]["blocker"] = None
    if source == "PRE_IMPLEMENT_TESTING" and event == "pre_testing_blocked":
        result["testing"]["pre_implementation"]["status"] = "blocked"
    if source == "PRE_IMPLEMENT_TESTING" and event == "baseline_ready":
        from knowledge_execution_units import require_pre_aggregate, pre_exit_proof
        require_pre_aggregate(root, state)
        proof = pre_exit_proof(root, state)
        if proof is not None:
            audit["pre_unit_aggregate"] = proof
        result["testing"]["pre_implementation"]["status"] = "baseline_ready"
    if target == "TESTING" and source in ("IMPLEMENTATION","REMEDIATION"):
        result["testing"]["source_state"] = source
    elif target == "TESTING" and source in ("CODE_REVIEW","REMEDIATION_APPROVAL"):
        result["testing"]["source_state"] = "TEST_REMEDIATION"
    if target=="TESTING" and source!="BLOCKED":
        if result["testing"]["cycle"]>=result["testing"]["max_cycles"]:
            reject("Testing cycle limit exhausted")
        result["testing"]["cycle"]+=1
    if source == "TESTING" and event!="cancelled":
        result["testing"]["last_result"] = "passed" if event == "tests_passed" else (
            "blocked" if event == "testing_blocked" else "failed")
    stamp = datetime.now(timezone.utc).isoformat()
    result["metadata"]["updated_at"] = stamp
    result["history"].append({"sequence":len(result["history"])+1,"from_state":source,"event":event,
        "guard":guard,"to_state":target,"at":stamp,"ordinary_decision":request["decision"]})
    return result


def successor_rewind(root, state, target, successor, *, quarantined=()):
    """Host `successor-rewind` (design §5.4): move `state` in place to `target` for one correction.

    Only the successor handler calls this, under its state lock and after it proved the frontier
    closed. The entry cites the successor record instead of an ordinary decision, so history
    replay verifies it through that record (`knowledge_transition_history.verify_rewind`). An
    approval phase returns to pending because its basis went stale; nothing is redispatched.
    `quarantined` names the damaged business refs this correction quarantines; candidate checks
    stop at them instead of reading their bytes, and every other check stays strict.
    """
    from knowledge_transition_history import REWIND_EVENT
    states,_=model(root,state["workflow_name"])
    if target not in states or target in TERMINAL or state["current_state"] in TERMINAL:
        reject("Successor rewind needs a live workflow and a non-terminal model phase")
    source=state["current_state"]
    agent,approval_required,_=states[target]
    state.update(previous_state=source,current_state=target,active_agent=agent,status="running")
    state["approval"]["required"]=approval_required
    if approval_required:
        if target=="REMEDIATION_APPROVAL":
            state["approval"]["remediation_status"]="pending"
        else:
            state["approval"]["status"]="pending"
    if target=="PRE_IMPLEMENT_TESTING":
        state["testing"]["pre_implementation"].update(status="not_started",source_state="implementation")
    stamp=datetime.now(timezone.utc).isoformat()
    state["metadata"]["updated_at"]=stamp
    state["history"].append({"sequence":len(state["history"])+1,"from_state":source,"event":REWIND_EVENT,
                             "guard":"host","to_state":target,"at":stamp,"successor":dict(successor)})
    validate(root,state,root/f".agents/orchestration/runtime/{state['workflow_id']}.json",quarantined=quarantined)


def host_cancel(root, state, record):
    """Host `cancel` (contract host-cancel-action): move `state` in place to CANCELLED.

    Only the host `cancel` handler calls this, under its state lock, after consent and the
    exact retirement. The entry uses the model's own `cancelled` guard and cites the cancel
    record instead of an ordinary decision; replay verifies it through that record
    (`knowledge_transition_history.verify_host_cancel`), which must already be published,
    so the caller runs `validate_host_cancel` after linking the publication, before the CAS.
    """
    from knowledge_transition_history import HOST_CANCEL_EVENT
    if state["current_state"] in TERMINAL:
        reject("Cancellation needs a live workflow")
    states,guard=transition_edge(root,state,HOST_CANCEL_EVENT,"CANCELLED")
    source=state["current_state"]
    agent,approval_required,_=states["CANCELLED"]
    state.update(previous_state=source,current_state="CANCELLED",active_agent=agent,status="cancelled")
    state["approval"]["required"]=approval_required
    stamp=datetime.now(timezone.utc).isoformat()
    state["metadata"]["updated_at"]=stamp
    state["history"].append({"sequence":len(state["history"])+1,"from_state":source,"event":HOST_CANCEL_EVENT,
                             "guard":guard,"to_state":"CANCELLED","at":stamp,"cancel":dict(record)})


def validate_host_cancel(root, state):
    """Validate a host-cancelled candidate whose publication group is already linked.

    Cancel needs no policy, intent or approval (design §6.1). With a null policy the
    knowledge reader (which starts from the canonical policy pointer) cannot run, so that
    candidate gets structural validation plus the exact check of its host cancel entry.
    The same holds when the correction log does not verify: cancel stays the way out, and
    every later authorization or audit still refuses that log.
    """
    from knowledge_core import verify_corrections
    from knowledge_transition_history import verify_host_cancel
    target=root/f".agents/orchestration/runtime/{state['workflow_id']}.json"
    readable=state["execution"]["project_knowledge"].get("policy") is not None
    if readable:
        try:
            verify_corrections(root,state)
        except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError):
            readable=False
    if not readable:
        validate(root,state,target,knowledge=False)
        verify_host_cancel(root,state,len(state["history"])-1,historical=False)
    else:
        validate(root,state,target)


def decision_facts(root, state, request):
    """Publication facts of a transition: its request pointers, then the evidence its decision cites.

    The decision record is the first publication to recognize evidence sealed outside the log
    (design §4.5), so a later reference of the same pointer is a use the cutoff can stale.
    """
    from knowledge_projection import request_facts
    decision=pointer(root,state["workflow_id"],request["decision"])
    return request_facts(request)+request_facts(decision)


def ordinary_update(root,state,request):
    """Same-state ordinary evidence publication, not a transition escape hatch."""
    if not requires_default(state) or state["current_state"] in TERMINAL:
        reject("Only live staged v6 delivery can update ordinary evidence")
    workflow=state["workflow_id"]
    from knowledge_request_validation import validate_request
    validate_request("ordinary-publish",request)
    updated=pointer(root,workflow,request["candidate"])
    if state["current_state"] in ("PLAN_REVIEW", "REMEDIATION_APPROVAL"):
        from knowledge_plan_controls import PLAN_SLOTS
        if any(state["artifacts"].get(slot) != updated["artifacts"].get(slot) for slot in PLAN_SLOTS):
            reject("Present a new planning package for review before changing its artifact slots")
    allowed={"request","artifacts","approval","testing","execution","metadata",
             "quick_update","bug","design","analysis","planning"}
    if any(state.get(key)!=updated.get(key) for key in set(state)|set(updated) if key not in allowed):
        reject("Ordinary update cannot change runtime identity, state, status, or history")
    if state.get("planning")!=updated.get("planning") and (state["workflow_name"]!="wf_bug_resolving"
            or state["current_state"] not in ("COMPLEXITY_ASSESSMENT","QUICK_FIX_PLANNING","FIX_PLANNING")):
        reject("Bug planning classification may change only in its planning states")
    old=state["execution"]
    new=updated["execution"]
    for key in ("project_knowledge","stage_clock","dispatch_return","advisor_reconciliation","review_cycle","max_review_cycles","retry_count"):
        if old.get(key)!=new.get(key):
            reject("Ordinary update cannot replace independently owned execution block: "+key)
    for key in ("cycle","max_cycles"):
        if state["testing"].get(key)!=updated["testing"].get(key):
            reject("Ordinary update cannot change testing cycle or budget")
    k=old["project_knowledge"]
    _retired_refusal(k)
    active=k.get("outstanding_boundary") or k.get("expected_review")
    if active:
        from knowledge_finalization import read_prepared
        if read_prepared(root,workflow,active):
            reject("Prepared finalization holds ordinary publication; reconcile exact original input")
        boundary=pointer(root,workflow,active)
        from knowledge_finalization import supports_finalization
        if supports_finalization(boundary):
            from knowledge_result_lineage import matches
            previous=matches(state,boundary["dispatch_id"])
            if previous and matches(updated,boundary["dispatch_id"])!=previous:
                reject("Existing indexed ordinary return must be retained for original reconciliation")
        if state.get("artifacts")!=updated.get("artifacts"):
            from knowledge_stage_evidence import verify_stage_artifact_update
            verify_stage_artifact_update(root,state,updated,pointer(root,workflow,active))
        for key in ("approval","testing","request","planning"):
            if state.get(key)!=updated.get(key):
                reject("Outstanding dispatch prevents changing "+key)
        if old!=new:
            reject("Outstanding dispatch prevents ordinary execution mutation")
    # Updating approval outside plan/approval states would rewrite current authority.
    if state["approval"]!=updated["approval"] and state["current_state"] not in (
            "PLAN_REVIEW","PLANNING","QUICK_PLANNING","QUICK_FIX_PLANNING","FIX_PLANNING",
            "REMEDIATION_APPROVAL","DESIGN_REVIEW"):
        reject("Approval change outside planning/approval stage")
    if default_live_enabled():
        old_approval,new_approval=state["approval"],updated["approval"]
        old_check=old_approval.get("remediation_plan_check")
        new_check=new_approval.get("remediation_plan_check")
        in_remediation=state["current_state"]=="REMEDIATION_APPROVAL"
        if old_check!=new_check:
            if (not in_remediation or old_approval.get("remediation_status")!="pending"
                    or new_approval.get("remediation_status")!="pending" or not new_check):
                reject("Record the remediation plan check while approval is pending")
            verify_remediation_plan(root,updated,new_check)
        if in_remediation and new_approval.get("remediation_status") in ("approved","granted"):
            if (not old_check or old_check!=new_check
                    or not new_approval.get("remediation_approval_ref")
                    or new_approval["remediation_approval_ref"]!=new_approval.get("knowledge_approval_ref")):
                reject("Remediation approval requires a previously presented plan check and matching approval identity")
            # Check against the old intent only before its replacement is bound.
            if new_approval!=old_approval:
                verify_remediation_plan(root,updated,new_check)
    return updated


def verify_remediation_plan(root,state,ref):
    from knowledge_activation import plan_check
    receipt=pointer(root,state["workflow_id"],ref)
    from knowledge_plan_contract import plan_request
    actual=plan_check(root,state,plan_request(receipt),retained_receipt=receipt)
    if (receipt!=actual or receipt.get("findings")!=[] or receipt.get("outcome") not in PASS
            or receipt.get("plan_ref")!=state["artifacts"].get("implementation_plan")):
        reject("Presented remediation plan check differs from current plan")


def _retry_preimage(root, ref, original, seen, conflict, *, update):
    """Conservative same-invocation equivalence; never merge arbitrary state."""
    latest=evidence_bytes(root,ref)
    sha=digest_bytes(latest)
    if sha in seen or sha!=conflict.observed_state_sha256:
        conflict.publication_retry_stop="no_progress_or_unobserved_change"
        raise conflict
    before=strict_json(original,ref,"candidate_transition_invalid")
    after=strict_json(latest,ref,"candidate_transition_invalid")
    # Only transition regenerates its own timestamp. An ordinary candidate
    # is immutable, so even a timestamp-only concurrent change must hold.
    if not update and isinstance(before.get("metadata"),dict) and isinstance(after.get("metadata"),dict):
        if "updated_at" in before["metadata"] and "updated_at" in after["metadata"]:
            before["metadata"]["updated_at"]=after["metadata"]["updated_at"]
    if canonical_bytes(before)!=canonical_bytes(after):
        conflict.publication_retry_stop="operation_preimage_changed"
        raise conflict
    return sha


def publish(root, ref, expected, request, *, update=False, _source_raw=None, _request_snapshot=None):
    """One publication attempt; classify CAS refusal without minting retry credit.

    C02's preimage check remains useful, but the existing immutable publication
    rejection records do not bind an exact logical operation and all attempts
    across calls/crashes. Even an equivalent fresh preimage cannot establish
    remaining budget or previous commit status. Hold until durable proof is
    available; no new persisted identity, automatic rebase, or dispatch.
    """
    from knowledge_operations import require_publication
    require_publication(root, ref, expected, "ordinary-publish" if update else "transition-publish", request)
    try:
        try:
            original=read_expected_state(root,ref,expected) if _source_raw is None else _source_raw
        except StateConflictError as conflict:
            conflict.publication_retry_stop="original_preimage_unavailable"
            raise
        if digest_bytes(original)!=expected:
            reject("Publication preimage does not match expected state digest")
        request=copy.deepcopy(request)
        try:
            return _publish(root,ref,expected,request,update=update)
        except StateConflictError as conflict:
            if getattr(conflict,"committed_state_sha256",None) or not getattr(conflict,"publication_precommit",False):
                conflict.publication_retry_stop="unproved_precommit"
                raise
            if _request_snapshot is not None:
                evidence_bytes(root,*_request_snapshot)
            # No-progress and semantic-drift checks are read-only, and retain
            # the original refusal. Never advance expected from this result.
            _retry_preimage(root,ref,original,{expected},conflict,update=update)
            conflict.publication_retry_stop="durable_retry_budget_unverified"
            raise
    except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as error:
        # Invocation-local telemetry, not a reset of the logical operation's
        # durable retry accounting or an assertion of unused retry credit.
        error.publication_retry_count=0
        from knowledge_recovery import attach_publication_failure
        attach_publication_failure(root,ref,expected,"ordinary-publish" if update else "transition-publish",error)
        raise


@observe_state_commit
def _publish(root, ref, expected, request, *, update=False):
    from knowledge_operations import require_publication
    require_publication(root, ref, expected, "ordinary-publish" if update else "transition-publish", request)
    boundary="read"
    try:
        state = strict_json(read_expected_state(root,ref,expected),ref,"candidate_transition_invalid")
        workflow = state["workflow_id"]
        if ref != f".agents/orchestration/runtime/{workflow}.json":
            reject("Expected canonical runtime state")
        ignored_runtime_ref(root,workflow,ref)
        target = root / ref
        boundary="lock"
        from advisor_reconciliation_runtime import completion_fence
        with state_lock(target,expected,operation="ordinary-publish" if update else "transition-publish") as guard, completion_fence(root,state,request,update=update):
            boundary="validation"
            validate(root,state,target)
            from runtime_state_publication import lock_path
            audit={"publication_lock":lock_path(target).read_bytes(),"publication_guard":guard}
            updated = ordinary_update(root,state,request) if update else proposal(root,state,request,audit=audit)
            if not update:
                from knowledge_transition_history import capture, verify_appended
                proof=capture(root,state,updated,request,audit)
                updated["execution"]["project_knowledge"].setdefault("transition_provenance",[]).append(proof)
                if default_live_enabled():
                    verify_appended(root,state,updated,request,audit,proof,strict=True)
            validate(root,updated,target)
            from knowledge_operations import link_result
            if updated["current_state"] == "COMPLETED":
                from knowledge_recovery import historical
                historical(root, updated)
            result = {"outcome": "ordinary_updated" if update else "transition_published",
                      "current_state": updated["current_state"], "transition_authorized": False}
            if update and updated["approval"] != state["approval"]:
                from knowledge_operations import publish_approval
                expected = publish_approval(root, updated, expected, result)
            link_result(root, updated, result, facts=None if update else decision_facts(root, state, request))
            committed_bytes=canonical_bytes(updated)
            staged = _temporary(target.parent,committed_bytes)
            try:
                # RT32: state CAS alone cannot detect live unit evidence drift.
                # Revalidate the original stage against the exact staged proof
                # under the existing publication lock, before state replacement.
                aggregate_proof=audit.get("execution_unit_aggregate")
                if aggregate_proof is not None:
                    worktree.require_parent_idle(root,workflow)
                    if implementation_exit_aggregate(root,state)!=aggregate_proof:
                        reject("Implementation exit aggregate changed before CAS")
                if audit.get("advisor_completion"):
                    from advisor_reconciliation_runtime import verify_live_completion
                    verify_live_completion(root,state,updated["execution"]["advisor_reconciliation"],audit["advisor_assessment"])
                boundary="replace"
                replace_locked(staged,target,expected)
                boundary="cleanup"
                _sync_dir(target.parent)
            finally:
                staged.unlink(missing_ok=True)
            return {"outcome":"ordinary_updated" if update else "transition_published","current_state":updated["current_state"],
                    "state_sha256":digest_bytes(committed_bytes),"publication_status":"committed",
                    "transition_authorized":False}
    except StateConflictError as conflict:
        # Only the shared CAS checks at read, lock entry or pre-replacement
        # may establish a pre-commit refusal. A validator or cleanup error
        # never enables replay. Cleanup failure masks the conflict and holds.
        conflict.publication_precommit=(boundary in ("read","lock","replace")
                                       and conflict.expected_state_sha256==expected)
        raise
